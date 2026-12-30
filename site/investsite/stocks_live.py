"""실제 자료 받기: DART(재무제표, 주식 수), Yahoo(주가), 한국거래소 KIND(업종). 인터넷과 DART 인증키가 필요하다."""

from __future__ import annotations

import html
import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
import requests
from qdata import cache, dart

from .health import ITEMS, ratios
from .stocks import StockData

KIND_URL = "https://kind.krx.co.kr/corpgeneral/corpList.do?method=download&searchType=13"
REPORTS = ["FY", "Q1", "H1", "Q3"]
HISTORY = 7  # 올해 포함. PER·PBR 5년 범위의 첫날에 필요한 '최근 4개 분기' 값까지 만들 수 있는 길이


def parse_kind(text: str) -> pd.DataFrame:
    """KIND 상장법인목록(HTML 표) → code, name, market, industry, fiscal."""
    rows = [[html.unescape(re.sub(r"<[^>]+>", "", c)).strip() for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.DOTALL)]
            for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", text, re.DOTALL)]
    if len(rows) < 2 or not {"회사명", "종목코드", "업종"} <= set(rows[0]):
        raise ValueError("KIND 상장법인목록의 형식이 바뀌었습니다.")
    df = pd.DataFrame([r for r in rows[1:] if len(r) == len(rows[0])], columns=rows[0])
    return pd.DataFrame({"code": df["종목코드"].str.zfill(6), "name": df["회사명"], "market": df.get("시장구분", ""),
                         "industry": df["업종"], "fiscal": df.get("결산월", "12월")})


def load_kind() -> pd.DataFrame:
    """업종 목록. 받지 못하면 지난번에 받은 목록을 쓴다."""
    try:
        res = requests.get(KIND_URL, timeout=60)
        res.raise_for_status()
        df = parse_kind(res.content.decode("euc-kr", errors="replace"))
        cache.write("site", "kind", df)
        return df
    except (requests.RequestException, ValueError) as e:
        old = cache.read("site", "kind")
        if old is None:
            raise
        print(f"[주의] 업종 목록을 새로 받지 못해 지난번 목록을 씁니다({type(e).__name__}).")
        return old


def last_closed_day(now: datetime) -> date:
    """한국 장이 끝나기 전이면 오늘 값은 종가가 아니므로 어제까지만 쓴다."""
    kst = now.astimezone(ZoneInfo("Asia/Seoul"))
    return (kst if kst.hour >= 16 else kst - timedelta(days=1)).date()


def load_prices(code: str, market: str, start: str, last: date) -> tuple[pd.Series, pd.Series]:
    import yfinance as yf

    df = yf.Ticker(code + (".KQ" if market == "코스닥" else ".KS")).history(start=start, end=f"{last + timedelta(days=1)}", auto_adjust=False, actions=True)
    if df.empty:
        return pd.Series(dtype=float), pd.Series(dtype=float)
    df.index = pd.DatetimeIndex(df.index).tz_localize(None).normalize()
    splits = df["Stock Splits"]
    return df["Close"].dropna(), splits[splits > 0]


def fetch_all_reports(corp: str, years: range, today: date) -> pd.DataFrame:
    """여러 해의 분기·연간 재무제표. 연결이 없으면 별도로 통째로 바꾼다(둘을 섞지 않는다)."""
    end = {"Q1": (3, 31), "H1": (6, 30), "Q3": (9, 30), "FY": (12, 31)}
    due = [(y, r) for y in years for r in REPORTS if date(y, *end[r]) < today]  # 아직 끝나지 않은 분기는 묻지 않는다
    for fs in ("CFS", "OFS"):
        frames = [f for f in (dart.fetch_financials(corp, y, r, fs) for y, r in due) if not f.empty]
        if frames:
            return pd.concat(frames, ignore_index=True)
    return pd.DataFrame(columns=dart.FIN_COLUMNS)


def load_peers(codes: list[str], corp_of: dict[str, str], year: int, today: date) -> pd.DataFrame:
    """비교 회사들의 체력 비율 표. 회사마다 사업보고서를 한 번만 받고 결과를 저장해 둔다."""
    key = f"peers_{year}"
    old = cache.read("site", key)
    done = {} if old is None else {r["code"]: r for r in old.to_dict("records")}
    todo = [c for c in codes if c not in done and c in corp_of]
    settled = today > date(year + 1, 5, 31)  # 제출 기한이 지났으면 '보고서 없음'도 저장한다
    for i, code in enumerate(todo, 1):
        fin = dart.fetch_financials(corp_of[code], year, "FY", "CFS")
        if fin.empty:
            fin = dart.fetch_financials(corp_of[code], year, "FY", "OFS")
        if not fin.empty or settled:
            done[code] = {"code": code, **ratios(fin)}
        if i % 50 == 0 or i == len(todo):
            print(f"[비교 회사] {i}/{len(todo)}")
            if done:
                cache.write("site", key, pd.DataFrame(done.values()))
    rows = [done[c] for c in codes if c in done]
    return pd.DataFrame(rows, columns=["code", *ITEMS]).set_index("code")


def load_stocks(cfg: dict, now: datetime) -> list[StockData]:
    today = now.astimezone(ZoneInfo("Asia/Seoul")).date()
    last, years = last_closed_day(now), range(today.year - HISTORY + 1, today.year + 1)
    kind, corps = load_kind(), dart.load_corp_codes()
    listed = corps[corps["stock_code"] != ""]
    corp_of = dict(zip(listed["stock_code"], listed["corp_code"], strict=True))
    info = kind.set_index("code")
    out = []
    for s in cfg["stocks"]:
        code = s["code"]
        if code not in corp_of or code not in info.index:
            raise SystemExit(f"{s['name']}({code})을 상장사 목록에서 찾지 못했습니다. config/stocks.yaml 을 확인해 주세요.")
        fin = fetch_all_reports(corp_of[code], years, today)
        # 주식 수는 반기·사업보고서에만 적혀 있다
        have = {(int(y), r) for y, r in fin[["bsns_year", "report"]].drop_duplicates().itertuples(index=False)}
        counts = [f for f in (dart.fetch_shares(corp_of[code], y, r) for y, r in sorted(have) if r in ("H1", "FY")) if not f.empty]
        shares = pd.concat(counts, ignore_index=True) if counts else pd.DataFrame(columns=dart.SHARE_COLUMNS)
        close, splits = load_prices(code, info.loc[code, "market"], f"{years[0]}-01-01", last)
        annual = [y for y, r in have if r == "FY"]
        names = s.get("peers") or [info.loc[code, "industry"]]
        table = None
        if annual:
            same = kind[kind["industry"].isin(names) & (kind["fiscal"] == "12월") & (kind["market"] != "코넥스")]
            table = load_peers(sorted({*same["code"], code}), corp_of, max(annual), today)
        order = {r: i for i, r in enumerate(["Q1", "H1", "Q3", "FY"])}
        newest = max(have, key=lambda x: (x[0], order[x[1]]), default=None)
        fs = fin["fs_div"].iloc[0] if len(fin) else "CFS"
        keys = [(y, r, dart.fetch_key_accounts(corp_of[code], y, r, fs)) for y, r in sorted({(max(annual), "FY"), newest})] if annual else []
        out.append(StockData(code, s["name"], fin, shares, close, splits, info.loc[code, "industry"], s.get("peers") or [], table, keys))
        print(f"[종목] {s['name']}: 보고서 {len(have)}개, 주가 {len(close)}일, 비교 회사 {0 if table is None else len(table)}곳")
    return out
