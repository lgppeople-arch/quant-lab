"""OpenDART 수집: 기업 고유번호 매핑, 단일회사 전체 재무제표.

- 고유번호:  corpCode.xml (ZIP 안에 CORPCODE.xml)
- 재무제표:  fnlttSinglAcntAll.json (연간·분기, 연결 CFS / 별도 OFS)
- 공시일:    접수번호(rcept_no) 앞 8자리 = 공시 접수일 → disclosed_at 컬럼
"""

from __future__ import annotations

import io
import xml.etree.ElementTree as ET
import zipfile
from collections.abc import Iterable
from datetime import date

import pandas as pd

from . import cache, http
from .config import get_api_key

BASE_URL = "https://opendart.fss.or.kr/api"

# 보고서 코드: 1분기, 반기, 3분기, 사업보고서(연간)
REPORT_CODES = {"Q1": "11013", "H1": "11012", "Q3": "11014", "FY": "11011"}
REPORT_NAMES = {v: k for k, v in REPORT_CODES.items()}
FS_DIVS = {"CFS": "연결", "OFS": "별도"}

OK = "000"
NO_DATA = "013"

# OpenDART 는 일 20,000건 한도. 초당 약 5건 이하로 호출한다.
_limiter = http.RateLimiter(0.2)


class DartError(RuntimeError):
    """OpenDART 가 status 000/013 이외의 값을 돌려줬을 때."""


def _request(path: str, params: dict):
    full = {"crtfc_key": get_api_key("DART_API_KEY"), **params}
    return http.get(f"{BASE_URL}/{path}", full, source="dart", limiter=_limiter)


# ---------------------------------------------------------------- 고유번호
def parse_corp_codes(raw: bytes) -> pd.DataFrame:
    """corpCode.xml 응답(ZIP 바이트 또는 XML 바이트)을 표로 바꾼다."""
    if raw[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            raw = zf.read(zf.namelist()[0])
    root = ET.fromstring(raw)
    if root.tag == "result" and root.findtext("status") not in (None, OK):
        raise DartError(f"corpCode 오류 {root.findtext('status')}: {root.findtext('message')}")
    rows = [
        {
            "corp_code": (item.findtext("corp_code") or "").strip(),
            "corp_name": (item.findtext("corp_name") or "").strip(),
            "stock_code": (item.findtext("stock_code") or "").strip(),
            "modify_date": (item.findtext("modify_date") or "").strip(),
        }
        for item in root.iter("list")
    ]
    return pd.DataFrame(rows, columns=["corp_code", "corp_name", "stock_code", "modify_date"])


def load_corp_codes(refresh: bool = False) -> pd.DataFrame:
    """전체 회사 고유번호 표. 처음 한 번만 내려받고 이후엔 캐시를 쓴다."""
    if not refresh:
        cached = cache.read("dart", "corp_codes")
        if cached is not None and not cached.empty:
            return cached
    df = parse_corp_codes(_request("corpCode.xml", {}).content)
    cache.write("dart", "corp_codes", df)
    return df


def find_corp_code(stock_code: str, corp_codes: pd.DataFrame | None = None) -> str:
    """종목코드(예: '005930') → DART 고유번호(8자리)."""
    table = corp_codes if corp_codes is not None else load_corp_codes()
    hit = table[table["stock_code"] == str(stock_code).zfill(6)]
    if hit.empty:
        raise KeyError(f"종목코드 {stock_code} 를 DART 고유번호 목록에서 찾지 못했습니다(상장사인지 확인).")
    return str(hit.iloc[0]["corp_code"])


def corp_name(corp_code: str, corp_codes: pd.DataFrame | None = None) -> str:
    table = corp_codes if corp_codes is not None else load_corp_codes()
    hit = table[table["corp_code"] == corp_code]
    return str(hit.iloc[0]["corp_name"]) if not hit.empty else corp_code


# ---------------------------------------------------------------- 재무제표
FIN_COLUMNS = [
    "corp_code", "bsns_year", "report", "reprt_code", "fs_div", "sj_div", "sj_nm",
    "account_id", "account_nm", "account_detail", "thstrm_nm",
    "amount", "add_amount", "prev_amount", "currency", "rcept_no", "disclosed_at",
]


def _to_number(value) -> float:
    if value is None:
        return float("nan")
    text = str(value).replace(",", "").strip()
    if text in ("", "-"):
        return float("nan")
    try:
        return float(text)
    except ValueError:
        return float("nan")


def parse_financials(payload: dict, fs_div: str = "CFS") -> pd.DataFrame:
    """fnlttSinglAcntAll.json 응답 → 긴 표(계정 한 줄 = 한 행). 금액 단위는 원."""
    status = str(payload.get("status", ""))
    if status == NO_DATA:
        return pd.DataFrame(columns=FIN_COLUMNS)
    if status != OK:
        raise DartError(f"재무제표 조회 오류 {status}: {payload.get('message', '')}")
    df = pd.DataFrame(payload.get("list", []))
    if df.empty:
        return pd.DataFrame(columns=FIN_COLUMNS)
    for col in ["account_detail", "thstrm_add_amount", "frmtrm_amount", "currency", "sj_nm"]:
        if col not in df:
            df[col] = None
    out = pd.DataFrame(
        {
            "corp_code": df["corp_code"],
            "bsns_year": df["bsns_year"].astype(int),
            "report": df["reprt_code"].map(REPORT_NAMES),
            "reprt_code": df["reprt_code"],
            "fs_div": fs_div,
            "sj_div": df["sj_div"],
            "sj_nm": df["sj_nm"],
            "account_id": df["account_id"].fillna("").str.strip(),
            "account_nm": df["account_nm"].fillna("").str.strip(),
            "account_detail": df["account_detail"].fillna("-"),
            "thstrm_nm": df.get("thstrm_nm"),
            "amount": df["thstrm_amount"].map(_to_number),
            "add_amount": df["thstrm_add_amount"].map(_to_number),
            "prev_amount": df["frmtrm_amount"].map(_to_number),
            "currency": df["currency"],
            "rcept_no": df["rcept_no"].astype(str),
            # 접수번호 앞 8자리가 공시 접수일. 백테스트는 이 날짜 이후에만 이 숫자를 쓸 수 있다.
            "disclosed_at": pd.to_datetime(df["rcept_no"].astype(str).str[:8], format="%Y%m%d"),
        }
    )
    return out[FIN_COLUMNS]


def fetch_financials(
    corp_code: str, year: int, report: str = "FY", fs_div: str = "CFS", *, refresh: bool = False
) -> pd.DataFrame:
    """단일회사 전체 재무제표. report: FY(사업보고서)/Q1/H1/Q3, fs_div: CFS(연결)/OFS(별도).

    한 번 받은 (회사, 연도, 보고서, 연결/별도) 조합은 캐시에서 읽는다.
    아직 공시되지 않은 보고서(status 013)는 빈 표를 돌려주고 캐시하지 않는다.
    """
    if report not in REPORT_CODES:
        raise ValueError(f"report 는 {list(REPORT_CODES)} 중 하나")
    if fs_div not in FS_DIVS:
        raise ValueError(f"fs_div 는 {list(FS_DIVS)} 중 하나")
    key = f"fin_{corp_code}_{year}_{report}_{fs_div}"
    if not refresh:
        cached = cache.read("dart", key)
        if cached is not None:
            return cached
    payload = _request(
        "fnlttSinglAcntAll.json",
        {"corp_code": corp_code, "bsns_year": str(year), "reprt_code": REPORT_CODES[report], "fs_div": fs_div},
    ).json()
    df = parse_financials(payload, fs_div)
    if not df.empty:
        cache.write("dart", key, df)
    return df


def fetch_financials_range(
    stock_code: str,
    years: Iterable[int],
    reports: Iterable[str] = ("FY",),
    fs_div: str = "CFS",
) -> pd.DataFrame:
    """종목코드로 여러 해·여러 보고서를 한 번에 받는다."""
    corp_code = find_corp_code(stock_code)
    frames = [fetch_financials(corp_code, y, r, fs_div) for y in years for r in reports]
    frames = [f for f in frames if not f.empty]
    if not frames:
        return pd.DataFrame(columns=FIN_COLUMNS)
    return pd.concat(frames, ignore_index=True)


def default_years(n: int = 5, today: date | None = None) -> list[int]:
    """최근 n개 사업연도(올해 제외)."""
    t = today or date.today()
    return list(range(t.year - n, t.year))
