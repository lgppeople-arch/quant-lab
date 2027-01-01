"""히트맵과 실적 반응 지도의 실제 자료 받기.

- 주가: 금융위원회 주식시세정보(공공데이터포털 15094808). 하루치를 한 번에 받고, 다음 영업일 오후 1시 뒤에 올라온다.
- 실적: OpenDART 공시목록(list), 잠정실적 원문(document), 여러 회사 주요계정(fnlttMultiAcnt).
받은 것은 data_pipeline/data/cache 에 저장해 다시 받지 않는다. 중간에 멈춰도 이어서 받는다.
"""

from __future__ import annotations

import html
import io
import os
import re
import time
import zipfile
from calendar import monthrange
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import unquote
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import requests
from dotenv import load_dotenv
from qdata import cache, dart

from .market import PX_COLUMNS, QUARTERS_KEPT, earn_payload, heat_payload, load_sectors, make_events, make_prices, step
from .stocks_live import load_kind

ROOT = Path(__file__).resolve().parents[2]
PAGE = "https://www.data.go.kr/data/15094808/openapi.do"
BASE = "https://apis.data.go.kr/1160100/GetStockSecuritiesInfoService_V3"
PATHS = ("getStockPriceInfo_V3", "getStockPriceInfo")      # 안내 페이지에 기능 주소가 적혀 있지 않아, 되는 쪽을 쓴다
ROWS = 5000
MISSING = "시장 자료를 아직 받지 않았습니다. site 폴더의 '시장 자료 받기.command'를 더블클릭해 주세요."
DAYS_NEEDED = 200      # 이만큼도 없으면 '처음 받기'가 끝나지 않은 것으로 본다
DEADLINE = {"Q1": 45, "H1": 45, "Q3": 45, "FY": 90}
END = {"Q1": (3, 31), "H1": (6, 30), "Q3": (9, 30), "FY": (12, 31)}
QUARTER = {"Q1": 1, "H1": 2, "Q3": 3, "FY": 4}


class MarketError(RuntimeError):
    """사용자에게 그대로 보여 줘도 되는 안내. 인증키가 든 주소는 넣지 않는다."""


def today_kst(now: datetime) -> date:
    return now.astimezone(ZoneInfo("Asia/Seoul")).date()


def save(source: str, key: str, df: pd.DataFrame) -> None:
    """다 쓴 다음에 이름을 바꾼다. 받는 도중에 창을 닫아도 반쯤 쓴 파일이 남지 않는다."""
    to = cache.path_for(source, key)
    part = to.with_suffix(".part")
    df.to_parquet(part, index=False)
    part.replace(to)


# ---------------------------------------------------------------- 주가
def parse_prices(payload: dict) -> tuple[pd.DataFrame, int]:
    """응답 JSON → (표, 전체 줄 수)."""
    if "response" not in payload:
        head = (payload.get("OpenAPI_ServiceResponse") or {}).get("cmmMsgHeader") or {}
        raise MarketError(f"{head.get('returnReasonCode', '?')}|{head.get('returnAuthMsg') or head.get('errMsg') or '알 수 없는 응답'}")
    head, body = payload["response"]["header"], payload["response"].get("body") or {}
    if str(head.get("resultCode")) not in ("00", "0"):
        raise MarketError(f"{head.get('resultCode')}|{head.get('resultMsg')}")
    items = body.get("items") or {}
    rows = items.get("item", []) if isinstance(items, dict) else []
    rows = [rows] if isinstance(rows, dict) else rows
    if not rows:
        return pd.DataFrame(columns=PX_COLUMNS), 0
    d = pd.DataFrame(rows)
    n = lambda c: pd.to_numeric(d[c], errors="coerce").astype(float)
    return pd.DataFrame({
        "date": pd.to_datetime(d["basDt"], format="%Y%m%d"), "code": d["srtnCd"].str.strip().str[-6:], "name": d["itmsNm"].str.strip(), "market": d["mrktCtg"].str.strip(),
        "close": n("clpr"), "base": n("clpr") - n("vs"), "cap": n("mrktTotAmt"), "volume": n("trqu"),
    }), int(body.get("totalCount") or 0)


class PriceClient:
    def __init__(self, key: str, session=None, sleep=time.sleep):
        self._key, self._session, self._sleep = unquote(key.strip()), session or requests.Session(), sleep
        self._paths = list(PATHS)

    def _once(self, path: str, day: date, page: int) -> tuple[pd.DataFrame, int]:
        params = {"serviceKey": self._key, "resultType": "json", "numOfRows": ROWS, "pageNo": page, "basDt": f"{day:%Y%m%d}"}
        try:
            res = self._session.get(f"{BASE}/{path}", params=params, timeout=60)
            return parse_prices(res.json())
        except requests.exceptions.JSONDecodeError:
            raise MarketError(f"05|HTTP {res.status_code}") from None
        except requests.RequestException as e:      # 오류 글에 인증키가 든 주소가 있어 종류만 남긴다
            raise MarketError(f"05|연결 실패({type(e).__name__})") from None

    def _page(self, day: date, page: int) -> tuple[pd.DataFrame, int]:
        code, text = "", ""
        for path in list(self._paths):
            for attempt in range(4):
                try:
                    out = self._once(path, day, page)
                    self._paths = [path]
                    return out
                except MarketError as e:
                    code, _, text = str(e).partition("|")
                if code not in ("01", "02", "04", "05", "23"):
                    break
                self._sleep(2**attempt)
            if code != "12":      # 12: 그런 기능 주소가 없음
                break
        if code in ("20", "30", "31", "32"):
            raise MarketError(f"공공데이터포털이 인증키를 거절했습니다({text}). '금융위원회_주식시세정보'의 활용신청을 했는지 확인해 주세요: {PAGE}")
        if code == "22":
            raise MarketError("오늘 부를 수 있는 횟수를 다 썼습니다. 내일 다시 실행하면 이어서 받습니다.")
        raise MarketError(f"주가를 받지 못했습니다({text}). 잠시 뒤 다시 실행하면 이어서 받습니다.")

    def day(self, day: date) -> pd.DataFrame:
        df, total = self._page(day, 1)
        parts = [df]
        while sum(map(len, parts)) < total:
            more, _ = self._page(day, len(parts) + 1)
            if more.empty:
                raise MarketError(f"{day} 주가가 중간에 끊겼습니다. 다시 실행해 주세요.")
            parts.append(more)
        return pd.concat(parts, ignore_index=True)


def price_key() -> str:
    load_dotenv(ROOT / "export_map" / ".env", override=False)
    key = os.environ.get("DATA_GO_KR_KEY", "").strip()
    if not key:
        raise MarketError("DATA_GO_KR_KEY 가 없습니다. export_map/.env 에 공공데이터포털 인증키를 적어 주세요.")
    return key


def price_days(start: date, today: date) -> list[date]:
    return [d.date() for d in pd.bdate_range(start, today - timedelta(days=1))]


def update_prices(start: date, today: date, client: PriceClient | None = None) -> None:
    """저장되지 않은 날만 받는다. 자료가 없는 날은 일주일이 지나면 쉬는 날로 적어 둔다."""
    todo = [d for d in price_days(start, today) if not cache.path_for("fsc", f"px_{d:%Y%m%d}").exists()]
    if not todo:
        return
    client = client or PriceClient(price_key())

    def one(d: date) -> None:
        df = client.day(d)
        if len(df) or d < today - timedelta(days=7):
            save("fsc", f"px_{d:%Y%m%d}", df)

    one(todo[-1])      # 주소와 인증키를 먼저 확인하고 나서 여러 개를 함께 받는다
    with ThreadPoolExecutor(4) as pool:
        for i, _ in enumerate(pool.map(one, todo[:-1]), 1):
            if i % 50 == 0 or i == len(todo) - 1:
                print(f"[주가] {i + 1}/{len(todo)}일")


def stored_prices(start: date, today: date) -> pd.DataFrame:
    frames = [f for d in price_days(start, today) if (f := cache.read("fsc", f"px_{d:%Y%m%d}")) is not None and len(f)]
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=PX_COLUMNS)


# ---------------------------------------------------------------- 공시 목록
def dart_json(path: str, params: dict) -> dict:
    data = dart._request(path, params).json()
    if data.get("status") not in (dart.OK, dart.NO_DATA):
        raise dart.DartError(f"{path} 오류 {data.get('status')}: {data.get('message', '')}")
    return data


def _made_on(source: str, key: str) -> date | None:
    f = cache.path_for(source, key)
    return datetime.fromtimestamp(f.stat().st_mtime, ZoneInfo("Asia/Seoul")).date() if f.exists() else None


LIST_COLUMNS = ["corp_code", "stock_code", "report_nm", "rcept_no", "rcept_dt"]


def month_list(year: int, month: int, kind: dict, tag: str, today: date) -> pd.DataFrame:
    """한 달 공시 목록. 그달이 끝난 뒤에 받은 것은 다시 받지 않는다."""
    last, key = date(year, month, monthrange(year, month)[1]), f"list_{tag}_{year}{month:02d}"
    made = _made_on("dart", key)
    if made and made > last:
        return cache.read("dart", key)
    rows, page, pages = [], 1, 1
    while page <= pages:
        data = dart_json("list.json", {"bgn_de": f"{year}{month:02d}01", "end_de": f"{min(last, today):%Y%m%d}", "last_reprt_at": "N", "page_no": page, "page_count": 100, **kind})
        rows += data.get("list", [])
        pages, page = int(data.get("total_page") or 1), page + 1
    df = pd.DataFrame(rows, columns=LIST_COLUMNS).astype(str)
    df["report_nm"] = df["report_nm"].str.strip()
    save("dart", key, df)
    return df


PERIODIC = re.compile(r"^(분기보고서|반기보고서|사업보고서) \((\d{4})\.(\d{2})\)$")
PRELIM = re.compile(r"^(연결재무제표기준)?영업\(잠정\)실적\(공정공시\)$")
CHANGE = re.compile(r"^매출액또는손익구조30%.*(변동|변경)$")


def sort_filings(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """공시 목록 → (정기보고서의 첫 제출, 원문을 읽어야 하는 공시). 정정과 자회사 공시는 뺀다. 12월 결산 회사를 가정한다."""
    reports, docs = [], []
    for r in df.itertuples(index=False):
        name = re.sub(r"\s+", " ", r.report_nm)
        flat = name.replace(" ", "")
        if m := PERIODIC.match(name):
            q = {"03": 1, "06": 2, "09": 3, "12": 4}.get(m[3])
            if q:
                reports.append({"code": r.stock_code, "year": int(m[2]), "q": q, "filed": pd.Timestamp(r.rcept_dt), "kind": "report", "fs": "", "time": "", "rcept": r.rcept_no})
        elif PRELIM.match(flat) or CHANGE.match(flat):
            docs.append({"code": r.stock_code, "filed": pd.Timestamp(r.rcept_dt), "kind": "change" if CHANGE.match(flat) else "prelim", "rcept": r.rcept_no})
    return pd.DataFrame(reports), pd.DataFrame(docs)


# ---------------------------------------------------------------- 잠정실적 원문
UNITS = {"원": 1, "천원": 1e3, "만원": 1e4, "십만원": 1e5, "백만원": 1e6, "천만원": 1e7, "억원": 1e8, "십억원": 1e9, "백억원": 1e10, "조원": 1e12}
DAY = re.compile(r"(\d{4})[-.]\s*(\d{1,2})[-.]\s*(\d{1,2})")


def doc_rows(text: str) -> list[list[str]]:
    clean = lambda c: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", c))).strip()
    return [[clean(c) for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S | re.I)] for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", text, re.S | re.I)]


def _span(cells: list[str]) -> tuple[date, date] | None:
    found = [date(*map(int, m)) for m in DAY.findall(" ".join(cells))]
    return (found[0], found[1]) if len(found) == 2 else None


def _values(cells: list[str]) -> list[float]:
    return [dart._to_number(c) for c in cells]


def parse_release(text: str, kind: str) -> dict:
    """잠정실적이나 손익구조 변동 공시 원문 → 분기와 숫자(원). 분기를 확인하지 못하면 year 가 None.

    월별 매출만 내는 회사도 같은 이름으로 공시하므로, 원문의 실적기간이 정확히 한 분기(또는 한 해)일 때만 쓴다.
    """
    rows, flat = doc_rows(text), re.sub(r"\s+", "", html.unescape(re.sub(r"<[^>]+>", "", text)))
    out = {"year": None, "q": None, "fs": "CFS", "time": "", **dict.fromkeys(("revenue", "revenue_prev", "oi", "oi_prev"), np.nan)}
    unit = next((UNITS[u] for u in re.findall(r"단위:?([가-힣]+)", flat) if u in UNITS), None)
    if kind == "change":
        out["fs"] = "CFS" if "재무제표의종류연결" in flat else "OFS"
        begin, end = (next((DAY.search(" ".join(r)) for r in rows if r and w in r[0].replace(" ", "")), None) for w in ("시작일", "종료일"))
        span = (date(*map(int, begin.groups())), date(*map(int, end.groups()))) if begin and end else None
        cols = (0, 1)
    else:
        out["fs"] = "CFS" if re.search(r"연결재무제표기준영업\(잠정\)|연결실적내용", flat) else "OFS"
        span = next((_span(r[1:]) for r in rows if r and r[0].replace(" ", "") == "당기실적" and len(r) >= 3), None)
        cols = (0, 4)      # 당기, 전기, 증감율, 전환 여부, 전년동기
        clock = next((re.search(r"(오전|오후)?\s*(\d{1,2})\s*(?::|시)\s*(\d{2})?", r[-1]) for r in rows if len(r) >= 2 and "정보제공(예정)시간" in "".join(r[:-1]).replace(" ", "")), None)
        if clock and int(clock[2]) < 24:
            out["time"] = f"{int(clock[2]) + (12 if clock[1] == '오후' and int(clock[2]) < 12 else 0):02d}:{clock[3] or '00'}"
    if span:
        months = (span[1].year - span[0].year) * 12 + span[1].month - span[0].month + 1
        whole = span[0].day == 1 and span[1].day == monthrange(span[1].year, span[1].month)[1]
        if whole and span[1].month % 3 == 0 and (months == 12 and span[1].month == 12 if kind == "change" else months == 3):
            out["year"], out["q"] = span[1].year, span[1].month // 3
    if unit:
        for key, word in (("revenue", "매출액"), ("oi", "영업이익")):
            for r in rows:
                name = r[0].replace(" ", "").lstrip("-") if r else ""
                if name != word or (kind == "prelim" and (len(r) < 7 or r[1].replace(" ", "") != "당해실적")):
                    continue
                v = _values(r[2:] if kind == "prelim" else r[1:])
                if len(v) > cols[1]:
                    out[key], out[key + "_prev"] = v[cols[0]] * unit, v[cols[1]] * unit
                break
    return out


def fetch_document(rcept: str) -> str:
    raw = dart._request("document.xml", {"rcept_no": rcept}).content
    if raw[:2] != b"PK":      # 오류는 ZIP 이 아니라 짧은 XML 로 온다
        m = re.search(rb"<status>(\d+)</status>", raw)
        code = m[1].decode() if m else "?"
        if code in ("013", "014"):      # 원문 파일이 없음
            return ""
        raise dart.DartError(f"document.xml 오류 {code}")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        data = z.read(next((n for n in z.namelist() if rcept in n), z.namelist()[0]))
    for enc in ("utf-8", "cp949"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", "replace")


def read_releases(docs: pd.DataFrame) -> pd.DataFrame:
    """원문을 읽어 분기와 숫자를 붙인다. 읽은 결과를 저장해 두고 새 공시만 읽는다."""
    old = cache.read("dart", "releases")
    done = {} if old is None else {r["rcept"]: r for r in old.to_dict("records")}
    todo = [r for r in docs.itertuples(index=False) if r.rcept not in done]
    keep = lambda: save("dart", "releases", pd.DataFrame(done.values()))
    try:
        for i, r in enumerate(todo, 1):
            done[r.rcept] = {"rcept": r.rcept, **parse_release(fetch_document(r.rcept), r.kind)}
            if i % 100 == 0 or i == len(todo):
                print(f"[잠정실적 원문] {i}/{len(todo)}")
            if i % 300 == 0:
                keep()
    finally:
        if todo and done:
            keep()
    if docs.empty:
        return pd.DataFrame()
    return docs.merge(pd.DataFrame([done[r] for r in docs["rcept"]]), on="rcept")


# ---------------------------------------------------------------- 여러 회사 주요계정
ACC_COLUMNS = ["code", "fs", "year", "report", "revenue", "oi", "revenue_prev", "oi_prev"]


def parse_accounts(rows: list[dict], year: int, report: str) -> pd.DataFrame:
    """fnlttMultiAcnt 의 줄들 → 회사와 연결/별도마다 한 줄. 금액은 연초부터의 누적(원)."""
    out: dict[tuple, dict] = {}
    for r in rows:
        name = str(r.get("account_nm") or "").replace(" ", "").split("(")[0]
        key = next((to for to, src in (("revenue", "revenue"), ("oi", "operating_income")) if name in dart.KEY_ACCOUNTS[src]), None)
        if key is None or str(r.get("sj_div")) != "IS" or str(r.get("currency") or "KRW").strip() != "KRW":
            continue
        d = out.setdefault((r["stock_code"], r["fs_div"]), {})
        now, add = dart._to_number(r.get("thstrm_amount")), dart._to_number(r.get("thstrm_add_amount"))
        prev, prev_add = dart._to_number(r.get("frmtrm_amount")), dart._to_number(r.get("frmtrm_add_amount"))
        middle = report in ("H1", "Q3")      # 반기와 3분기는 3개월 값과 누적 값이 따로 온다. 누적이 없으면 빈칸
        d.setdefault(key, add if middle else now)
        d.setdefault(key + "_prev", prev_add if middle else prev)
    blank = dict.fromkeys(ACC_COLUMNS[4:], np.nan)
    return pd.DataFrame([{"code": c, "fs": f, "year": year, "report": report, **blank, **d} for (c, f), d in out.items()], columns=ACC_COLUMNS)


def fetch_accounts(corp_of: dict[str, str], year: int, report: str, today: date) -> pd.DataFrame:
    """분기 하나의 전 종목 주요계정. 제출 기한이 20일 넘게 지난 뒤 받은 것은 다시 받지 않는다."""
    key, settled = f"multi_{year}_{report}", date(year, *END[report]) + timedelta(days=DEADLINE[report] + 20)
    made = _made_on("dart", key)
    if made and (made > settled or made == today):
        return cache.read("dart", key)
    rows, codes = [], sorted(set(corp_of.values()))
    for i in range(0, len(codes), 100):
        rows += dart_json("fnlttMultiAcnt.json", {"corp_code": ",".join(codes[i:i + 100]), "bsns_year": str(year), "reprt_code": dart.REPORT_CODES[report]}).get("list", [])
    df = parse_accounts(rows, year, report)
    print(f"[주요계정] {year}년 {report}: {df['code'].nunique()}곳")
    if len(df):
        save("dart", key, df)
    return df


# ---------------------------------------------------------------- 묶기
def span_of(today: date) -> tuple[list[tuple[int, str]], date]:
    """받을 보고서들과 주가의 첫 날. 가장 최근에 끝난 분기부터 QUARTERS_KEPT 개를 싣는다."""
    y, q = step(today.year, (today.month - 1) // 3 + 1, -1)
    fy, fq = step(y, q, -(QUARTERS_KEPT - 1))
    py, _ = step(fy, fq, -1)      # 직전 분기 증가율을 구하려면 그해 1분기부터의 누적이 필요하다
    reports = [(a, r) for a in range(py, y + 1) for r in END if (a, QUARTER[r]) <= (y, q)]
    begin = date(fy, *END[next(r for r, k in QUARTER.items() if k == fq)])
    return reports, min(begin, date(today.year - (today.month == 1), 1, 1))


def load_market(now: datetime, *, first: bool = False) -> tuple[dict, dict]:
    """(히트맵, 실적 반응 지도). 한쪽이 안 되면 이유만 남기고 다른 쪽은 그대로 보여 준다.

    first 가 아니면 이미 받아 둔 자료가 있을 때만 새 날짜를 이어 받는다(화면을 열 때 오래 기다리지 않도록).
    """
    today = today_kst(now)
    reports, start = span_of(today)
    have = sum(cache.path_for("fsc", f"px_{d:%Y%m%d}").exists() for d in price_days(start, today))
    if not first and have < DAYS_NEEDED:
        return {"error": MISSING}, {"error": MISSING}
    stale = ""
    try:
        update_prices(start, today)
    except MarketError as e:
        if first:
            raise
        stale = str(e)
        print(f"[주의] {stale}")
    kind = load_kind()
    kind = kind[kind["market"].isin(["유가증권시장", "유가증권", "유가", "코스피", "코스닥"]) & ~kind["name"].str.contains("스팩")].drop_duplicates("code").set_index("code")
    p = make_prices(stored_prices(start, today), set(kind.index))
    heat = heat_payload(p, kind["industry"], load_sectors(), sample=False)
    heat["note"] = stale
    try:
        earn = load_earnings(p, kind[kind["fiscal"] == "12월"], reports, start, today, first=first)
    except (requests.RequestException, dart.DartError, RuntimeError, ValueError) as e:
        if first:
            raise
        print(f"[주의] 실적 공시를 받지 못했습니다({type(e).__name__}).")
        earn = {"error": f"실적 공시를 받지 못했습니다({type(e).__name__}). 잠시 뒤 다시 실행해 주세요."}
    return heat, earn


def load_earnings(p, kind: pd.DataFrame, reports: list, start: date, today: date, *, first: bool) -> dict:
    load_dotenv(ROOT / "taq_backtest" / ".env", override=False)
    made = _made_on("dart", "corp_codes")
    corps = dart.load_corp_codes(refresh=bool(made and made < today - timedelta(days=60)))      # 새로 상장한 회사가 들어오도록
    corp_of = {s: c for s, c in zip(corps["stock_code"], corps["corp_code"], strict=True) if s in kind.index}
    lists, m = [], pd.Period(start, "M")
    while m <= pd.Period(today, "M"):
        lists.append(month_list(m.year, m.month, {"pblntf_ty": "A"}, "A", today))
        lists.append(month_list(m.year, m.month, {"pblntf_detail_ty": "I002"}, "I002", today))
        if m.month <= 3:      # 손익구조 변동 공시는 결산 뒤인 1~3월에 나온다
            lists.append(month_list(m.year, m.month, {"pblntf_detail_ty": "I001"}, "I001", today))
        m += 1
    filings = pd.concat(lists, ignore_index=True)
    filings = filings[filings["stock_code"].isin(corp_of)]
    filed, docs = sort_filings(filings)
    old = cache.read("dart", "releases")
    waiting = len(docs) - (0 if old is None else docs["rcept"].isin(old["rcept"]).sum())
    if not first and waiting > 1500:
        return {"error": MISSING}
    read = read_releases(docs)
    known = read[read["year"].notna()] if len(read) else read
    print(f"[실적 공시] 정기보고서 {len(filed):,}건, 잠정실적과 손익구조 변동 {len(read):,}건 중 분기를 확인한 것 {len(known):,}건")
    acc = pd.concat([fetch_accounts(corp_of, y, r, today) for y, r in reports], ignore_index=True)
    releases = pd.concat([filed, known], ignore_index=True).astype({"year": int, "q": int})
    releases = releases[releases["year"] * 4 + releases["q"] <= reports[-1][0] * 4 + QUARTER[reports[-1][1]]]
    return earn_payload(make_events(releases, acc, p), p, sample=False)
