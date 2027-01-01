"""종목 찾기의 실제 자료 받기.

- 한국: 시세와 상장 목록은 한국거래소 자료(FinanceData 가 매일 모아 둔 CSV), 재무는 OpenDART
- 미국: 시세는 Yahoo Finance, 재무는 미국 증권거래위원회(SEC) XBRL frames
- 업종: 두 나라 모두 Yahoo Finance 분류

재무와 업종(collect)은 분기에 한 번이면 되고 오래 걸린다. 시세(load_screen)는 화면을 만들 때마다 새로 받는다.
"""

from __future__ import annotations

import io
import os
from datetime import date, datetime, timedelta
from functools import partial
from zoneinfo import ZoneInfo

import pandas as pd
import requests
from dotenv import load_dotenv
from qdata import cache, dart, http
from qdata.financials import SINGLE, _pick

from .industries import LOOKUP, plain
from .screen import BASE_COLUMNS, PRICE_COLUMNS, _near, korean_ttm, latest_ttm, screen_payload, split_quarters, ttm_at

LISTING = "https://raw.githubusercontent.com/FinanceData/fdr_krx_data_cache/refs/heads/master/data/listing/krx/{}.csv"
FRAMES = "https://data.sec.gov/api/xbrl/frames/us-gaap/{}/USD/{}.json"
TICKERS = "https://www.sec.gov/files/company_tickers.json"
AGENT = "quant-lab-investsite (personal, non-commercial)"
MISSING = "전체 종목 자료를 아직 받지 않았습니다. site 폴더의 '종목 자료 받기.command'를 더블클릭해 주세요."
US_MARKETS = {"NMS": "나스닥", "NGM": "나스닥", "NCM": "나스닥", "NYQ": "뉴욕", "ASE": "아메리칸"}
KR_MARKETS = {"KOSPI": "코스피", "KOSDAQ": "코스닥", "KOSDAQ GLOBAL": "코스닥"}
STALE = 220            # 마지막 실적이 이보다 오래됐으면(일) 지표를 내지 않는다
_sec = http.RateLimiter(0.15)   # SEC 는 초당 10번까지 허용
_yahoo = http.RateLimiter(0.4)


# ---------------------------------------------------------------- 한국: 시세
def parse_listing(text: str) -> pd.DataFrame:
    """거래소 목록 CSV → 시세 표. 보통주만 남기고, 시가총액에는 같은 회사의 우선주를 더한다.
    스팩과 외국회사(재무제표가 원화가 아닐 수 있음)는 뺀다."""
    df = pd.read_csv(io.StringIO(text), dtype={"Code": str})
    df = df[df["Market"].isin(KR_MARKETS)].copy()
    dept = df["Dept"].fillna("")
    df["group"] = df["Code"].str[:5]
    whole = df.groupby("group")["Marcap"].sum(min_count=1)
    keep = df["Code"].str.endswith("0") & ~df["Code"].str.startswith("9") & ~dept.str.contains("SPAC|외국기업") & ~df["Name"].str.contains("스팩")
    return pd.DataFrame({
        "id": df["Code"], "name": df["Name"], "country": "KR", "market": df["Market"].map(KR_MARKETS), "price": pd.to_numeric(df["Close"], errors="coerce"),
        "change": pd.to_numeric(df["ChagesRatio"], errors="coerce") / 100, "cap": df["group"].map(whole), "warned": dept.str.contains("관리종목|투자주의"),
    })[keep].reset_index(drop=True)


def korean_prices(last: date) -> tuple[pd.DataFrame, str]:
    """last 이전의 가장 가까운 거래일. 쉬는 날 파일은 시가총액이 비어 있다."""
    for back in range(12):
        day = last - timedelta(days=back)
        if day.weekday() > 4:
            continue
        try:
            df = parse_listing(http.get(LISTING.format(day), source="krx").content.decode("utf-8-sig"))
        except http.HttpError as e:
            if e.status != 404:
                raise
            continue
        if df["cap"].notna().mean() > 0.5:
            return df, str(day)
    raise ValueError("한국 시세 파일을 찾지 못했습니다.")


# ---------------------------------------------------------------- 한국: 재무
def newest_report(today: date) -> tuple[int, str]:
    """제출 기한이 지난 가장 최근 보고서(12월 결산 회사)."""
    y = today.year
    for start, rep in (((11, 15), (y, "Q3")), ((8, 15), (y, "H1")), ((5, 16), (y, "Q1")), ((4, 1), (y - 1, "FY"))):
        if today >= date(y, *start):
            return rep
    return y - 1, "Q3"


NAMES = {"revenue": {"매출액", "수익", "영업수익"}, "op": {"영업이익"}, "ni": {"당기순이익"}, "total_equity": {"자본총계"}, "liabilities": {"부채총계"}}
FLOW = ("revenue", "op", "ni")


def parse_multi(payload: dict, report: str) -> dict[str, dict[str, dict[str, float | None]]]:
    """다중회사 주요계정 → {종목코드: {연결/별도: {계정: 누적 값, 계정+'0': 1년 전 누적 값}}}."""
    status = str(payload.get("status", ""))
    if status == dart.NO_DATA:
        return {}
    if status != dart.OK:
        raise dart.DartError(f"주요계정 조회 오류 {status}: {payload.get('message', '')}")
    out: dict = {}
    for row in payload.get("list", []):
        if (row.get("currency") or "KRW") != "KRW":
            continue
        name = str(row.get("account_nm") or "").replace(" ", "").split("(")[0]
        key = next((k for k, names in NAMES.items() if name in names), None)
        if key is None:
            continue
        box = out.setdefault(row["stock_code"], {}).setdefault(row["fs_div"], {})
        for suffix, term in (("", "thstrm"), ("0", "frmtrm")):
            value = dart._to_number(row.get(f"{term}_add_amount")) if key in FLOW and report != "FY" else float("nan")
            if pd.isna(value) and (key not in FLOW or report in ("FY", "Q1")):   # 반기·3분기 손익에 누적이 없으면 3개월 값을 쓰지 않는다
                value = dart._to_number(row.get(f"{term}_amount"))
            if pd.notna(value):
                box.setdefault(key + suffix, value)
    return out


def fetch_multi(corps: list[str], year: int, report: str) -> dict:
    out: dict = {}
    for i in range(0, len(corps), 100):
        params = {"corp_code": ",".join(corps[i:i + 100]), "bsns_year": str(year), "reprt_code": dart.REPORT_CODES[report]}
        out.update(parse_multi(dart._request("fnlttMultiAcnt.json", params).json(), report))
    return out


def parent_share(payload: dict, report: str) -> dict[str, float]:
    """전체 재무제표에서 지배주주 몫만: 자본, 순이익(누적), 1년 전 순이익(누적)."""
    status = str(payload.get("status", ""))
    if status not in (dart.OK, dart.NO_DATA):
        raise dart.DartError(f"재무제표 조회 오류 {status}: {payload.get('message', '')}")
    single = report in ("FY", "Q1")     # 반기·3분기 손익은 누적 칸만 쓴다. 3개월 값과 섞으면 안 된다
    rows = []
    for r in payload.get("list", []):
        flow = r.get("sj_div") in ("IS", "CIS")
        pick = lambda *keys, r=r: next((v for v in (dart._to_number(r.get(k)) for k in keys) if pd.notna(v)), float("nan"))
        now = ["thstrm_add_amount"] * flow + ["thstrm_amount"] * (not flow or single)
        before = ["frmtrm_add_amount"] * flow + ["frmtrm_q_amount", "frmtrm_amount"] * (not flow or single)
        rows.append({"sj_div": r.get("sj_div"), "account_id": (r.get("account_id") or "").strip(), "account_nm": (r.get("account_nm") or "").strip(),
                     "account_detail": r.get("account_detail") or "-", "amount": pick(*now), "prev_amount": pick(*before)})
    fin = pd.DataFrame(rows, columns=["sj_div", "account_id", "account_nm", "account_detail", "amount", "prev_amount"]).astype({"account_nm": str})
    get = lambda key, col="amount": _pick(fin, *SINGLE[key], col=col)
    return {"equity": get("equity_parent"), "ni": get("net_income_parent"), "ni0": get("net_income_parent", "prev_amount")}


def fetch_parents(corp_of: dict[str, str], codes: list[str], year: int, report: str) -> dict[str, dict]:
    """연결 재무제표를 내는 회사마다 한 번씩 부른다. 중간에 멈춰도 받은 데까지 저장해 다음에 이어 받는다."""
    key = f"parents_{year}_{report}"
    old = cache.read("site", key)
    done = {} if old is None else {r["code"]: r for r in old.to_dict("records")}
    todo = [c for c in codes if c not in done]
    try:
        for i, code in enumerate(todo, 1):
            params = {"corp_code": corp_of[code], "bsns_year": str(year), "reprt_code": dart.REPORT_CODES[report], "fs_div": "CFS"}
            done[code] = {"code": code, **parent_share(dart._request("fnlttSinglAcntAll.json", params).json(), report)}
            if i % 200 == 0:
                print(f"[지배주주 몫] {year} {report} {i:,}/{len(todo):,}", flush=True)
                cache.write("site", key, pd.DataFrame(done.values()))
    finally:
        if done:
            cache.write("site", key, pd.DataFrame(done.values()))
    return done


def korean_rows(now: dict, year: dict, before: dict, parents: tuple[dict, dict], report: tuple[int, str]) -> pd.DataFrame:
    """보고서 세 개(최근, 작년 사업보고서, 작년 같은 분기) → 최근 4개 분기 표. 연결과 별도를 섞지 않는다."""
    y, rep = report
    period = f"{y}-{ {'Q1': '03', 'H1': '06', 'Q3': '09', 'FY': '12'}[rep] }"
    out = []
    for code, kinds in now.items():
        fs = "CFS" if "CFS" in kinds else "OFS"
        a = kinds.get(fs, {})
        b, c = (a, {}) if rep == "FY" else (year.get(code, {}).get(fs), before.get(code, {}).get(fs, {}))
        if not b:
            continue
        row = {"id": code, "period": period, "total_equity": a.get("total_equity"), "liabilities": a.get("liabilities"), "equity": a.get("total_equity"), "whole": False}
        for k in FLOW:
            if rep == "FY":
                row[k], row[k + "0"] = a.get(k), a.get(k + "0")
            else:
                row[k] = korean_ttm(a.get(k), b.get(k), a.get(k + "0"))
                row[k + "0"] = korean_ttm(a.get(k + "0"), b.get(k + "0"), c.get(k + "0"))
        if fs == "CFS":   # 자회사의 다른 주주 몫을 뺀다
            p, q = parents[0].get(code, {}), parents[1].get(code, {})
            good = lambda *v: all(x is not None and pd.notna(x) for x in v)
            mine = p.get("ni") if rep == "FY" else korean_ttm(p["ni"], q["ni"], p["ni0"]) if good(p.get("ni"), q.get("ni"), p.get("ni0")) else None
            if good(mine, p.get("equity")):
                row["ni"], row["equity"] = mine, p["equity"]
            else:   # 지배주주 자본이 총자본과 같으면 다른 주주가 없다는 뜻이라 전체 순이익이 곧 지배주주 몫이다(S-Oil 등)
                row["whole"] = not (good(p.get("equity"), a.get("total_equity")) and abs(p["equity"] - a["total_equity"]) <= 1e-4 * abs(a["total_equity"]))
        out.append(row)
    return pd.DataFrame(out, columns=BASE_COLUMNS)


def korean_base(prices: pd.DataFrame, kind: pd.DataFrame, today: date) -> pd.DataFrame:
    corps = dart.load_corp_codes()
    listed = corps[corps["stock_code"] != ""]
    december = set(kind.loc[kind["fiscal"] == "12월", "code"])   # 결산월이 다르면 분기가 어긋난다
    corp_of = {s: c for s, c in zip(listed["stock_code"], listed["corp_code"], strict=True) if s in december and s in set(prices["id"])}
    ids = list(corp_of.values())
    y, rep = newest_report(today)
    now = fetch_multi(ids, y, rep)
    year, before = ({}, {}) if rep == "FY" else (fetch_multi(ids, y - 1, "FY"), fetch_multi(ids, y - 1, rep))
    print(f"[한국] {y} {rep} 보고서 {len(now):,}곳. 이제 지배주주 몫을 받습니다(처음에는 20분쯤).", flush=True)
    group = [c for c in now if "CFS" in now[c] and c in corp_of]
    parents = (fetch_parents(corp_of, group, y, rep), {} if rep == "FY" else fetch_parents(corp_of, group, y - 1, "FY"))
    return korean_rows(now, year, before, parents, (y, rep))


# ---------------------------------------------------------------- 미국: SEC 재무
TAGS = {
    "revenue": ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "RevenueFromContractWithCustomerIncludingAssessedTax"],
    "op": ["OperatingIncomeLoss"],
    "ni": ["NetIncomeLoss", "ProfitLoss"],
}
POINTS = {
    "equity": ["StockholdersEquity"],
    "total_equity": ["StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest", "StockholdersEquity"],
    "liabilities": ["Liabilities"], "assets": ["Assets"],
}


class SecRefused(ValueError):
    """SEC 가 연락처 없는 요청을 거절했다."""


def sec_session() -> requests.Session:
    s = requests.Session()
    s.headers.update({"User-Agent": os.environ.get("SEC_USER_AGENT", "").strip() or AGENT, "Accept-Encoding": "gzip, deflate"})
    return s


def sec_json(session, url: str) -> dict | None:
    """없는 기간(404)은 None. 거절(403)이면 무엇을 적어야 하는지 알려 준다."""
    try:
        return http.get(url, source="sec", limiter=_sec, session=session, timeout=90).json()
    except http.HttpError as e:
        if e.status == 404:
            return None
        if e.status == 403:
            raise SecRefused("SEC 가 요청을 거절했습니다. site/.env 에 SEC_USER_AGENT=이름 이메일 형식으로 연락처를 적어 주세요.") from None
        raise


def sec_periods(today: date) -> tuple[list[str], list[str]]:
    """최근 1년과 그 전 1년을 만드는 데 필요한 (흐름, 시점) 기간 이름."""
    first = (today - timedelta(days=200)).year - 2
    quarters = [f"CY{y}Q{q}" for y in range(first, today.year + 1) for q in (1, 2, 3, 4) if date(y, 3 * q, 1) <= today]
    return [*quarters, *(f"CY{y}" for y in range(first, today.year + 1))], [f"{q}I" for q in quarters[-4:]]


def american_rows(flows: dict[str, dict[int, list]], points: dict[str, dict[int, dict[date, float]]], ticker_of: dict[int, str], today: date) -> pd.DataFrame:
    """태그별 사실 목록 → 회사별 최근 4개 분기 표."""
    out = []
    for cik, ticker in ticker_of.items():
        anchors = {t: latest_ttm(flows[t][cik]) for tags in TAGS.values() for t in tags if cik in flows.get(t, {})}
        nis = [(anchors[t], t) for t in TAGS["ni"] if anchors.get(t)]
        if not nis:
            continue
        (end, ni, _), tag = max(nis, key=lambda x: (x[0][0], x[1] == "NetIncomeLoss"))
        if (today - end).days > STALE:
            continue

        def at(name: str, end=end, cik=cik):
            best = (None, None)
            for t in TAGS[name]:
                if cik not in flows.get(t, {}):
                    continue
                quarters, years = split_quarters(flows[t][cik])
                before = [e for e in {*quarters, *years} if _near(e, end - timedelta(days=365), 12)]
                pair = (ttm_at(end, quarters, years), ttm_at(before[0], quarters, years) if before else None)
                if pair[0] is not None and (best[0] is None or (pair[1] is not None, pair[0]) > (best[1] is not None, best[0])):
                    best = pair
            return best

        def point(name: str, end=end, cik=cik):
            for t in POINTS[name]:
                for e, v in points.get(t, {}).get(cik, {}).items():
                    if _near(e, end):
                        return v
            return None

        rev, rev0 = at("revenue")
        op, op0 = at("op")
        total, debt, assets = point("total_equity"), point("liabilities"), point("assets")
        if debt is None and assets is not None and total is not None:
            debt = assets - total
        out.append({"id": ticker, "period": f"{end:%Y-%m}", "revenue": rev, "revenue0": rev0, "op": op, "op0": op0, "ni": ni,
                    "equity": point("equity"), "total_equity": total, "liabilities": debt, "whole": tag == "ProfitLoss"})
    return pd.DataFrame(out, columns=BASE_COLUMNS)


def american_base(prices: pd.DataFrame, today: date) -> pd.DataFrame:
    session = sec_session()
    book = sec_json(session, TICKERS) or {}
    have, ticker_of = set(prices["id"]), {}
    for row in book.values():     # 시가총액 순서라 같은 회사의 여러 주식 가운데 대표가 먼저 나온다
        if row["ticker"] in have:
            ticker_of.setdefault(int(row["cik_str"]), row["ticker"])
    flow_names, point_names = sec_periods(today)
    flows: dict = {}
    for t in dict.fromkeys(t for tags in TAGS.values() for t in tags):
        box = flows.setdefault(t, {})
        for p in flow_names:
            for r in (sec_json(session, FRAMES.format(t, p)) or {}).get("data", []):
                box.setdefault(r["cik"], []).append((date.fromisoformat(r["start"]), date.fromisoformat(r["end"]), float(r["val"])))
        print(f"[미국] {t} {len(box):,}곳", flush=True)
    points: dict = {}
    for t in dict.fromkeys(t for tags in POINTS.values() for t in tags):
        box = points.setdefault(t, {})
        for p in point_names:
            for r in (sec_json(session, FRAMES.format(t, p)) or {}).get("data", []):
                box.setdefault(r["cik"], {})[date.fromisoformat(r["end"])] = float(r["val"])
    return american_rows(flows, points, ticker_of, today)


# ---------------------------------------------------------------- Yahoo: 미국 시세, 두 나라 업종
def yahoo_pages(query) -> list[dict]:
    import yfinance as yf

    out: list[dict] = []
    while True:
        _yahoo.wait()
        res = http.call_with_retry(partial(yf.screen, query, offset=len(out), size=250, sortField="ticker", sortAsc=True), source="yahoo")
        quotes = res.get("quotes") or []
        out += quotes
        if not quotes or len(out) >= int(res.get("total") or 0):
            return out


def parse_quotes(quotes: list[dict]) -> pd.DataFrame:
    rows = [{"id": q["symbol"], "name": q.get("shortName") or q.get("longName") or q["symbol"], "country": "US", "market": US_MARKETS[q["exchange"]],
             "price": q.get("regularMarketPrice"), "change": None if q.get("regularMarketChangePercent") is None else q["regularMarketChangePercent"] / 100,
             "cap": q.get("marketCap"), "warned": False, "time": q.get("regularMarketTime")} for q in quotes if q.get("exchange") in US_MARKETS]
    return pd.DataFrame(rows, columns=[*PRICE_COLUMNS, "time"]).drop_duplicates("id").astype({"price": float, "change": float, "cap": float})


def american_prices() -> tuple[pd.DataFrame, str]:
    from yfinance import EquityQuery as Q

    df = parse_quotes([q for ex in US_MARKETS for q in yahoo_pages(Q("eq", ["exchange", ex]))])
    if df["cap"].notna().sum() < 1000:
        raise ValueError("미국 시세가 너무 적게 왔습니다.")
    day = datetime.fromtimestamp(int(df["time"].dropna().median()), ZoneInfo("America/New_York")).date()
    return df[PRICE_COLUMNS], str(day)


def yahoo_industries() -> pd.DataFrame:
    """업종마다 그 업종의 회사를 물어 {회사: 업종}을 만든다. Yahoo 가 계산한 PER, PBR 도 대조용으로 같이 둔다."""
    from yfinance import EquityQuery as Q
    from yfinance.const import SECTOR_INDUSTY_MAPPING

    places, rows = ["KSC", "KOE", *US_MARKETS], []
    names = [n for group in SECTOR_INDUSTY_MAPPING.values() for n in sorted(group) if plain(n) in LOOKUP]
    for i, name in enumerate(names, 1):
        for q in yahoo_pages(Q("and", [Q("eq", ["industry", name]), Q("is-in", ["exchange", *places])])):
            korean = q.get("exchange") in ("KSC", "KOE")
            rows.append({"id": q["symbol"][:6] if korean else q["symbol"], "industry": plain(name), "per": q.get("trailingPE"), "pbr": q.get("priceToBook")})
        if i % 30 == 0:
            print(f"[업종] {i}/{len(names)}, 회사 {len(rows):,}곳", flush=True)
    return pd.DataFrame(rows, columns=["id", "industry", "per", "pbr"]).drop_duplicates("id").astype({"per": float, "pbr": float})


# ---------------------------------------------------------------- 명령
def compare(payload: dict, yahoo: pd.DataFrame) -> list[str]:
    """우리가 계산한 PER, PBR 과 Yahoo 값의 차이. 크게 다르면 계산이 틀렸을 수 있으므로 매번 출력한다."""
    df = pd.DataFrame(payload["rows"], columns=payload["fields"]).merge(yahoo, on="id", suffixes=("", "_y"))
    out = []
    for country, name in (("KR", "한국"), ("US", "미국")):
        seen = len(out)
        for k in ("per", "pbr"):
            d = df[df["country"] == country][[k, f"{k}_y"]].apply(pd.to_numeric, errors="coerce").dropna()
            d = d[d[f"{k}_y"] > 0]
            if len(d):
                gap = (d[k] / d[f"{k}_y"] - 1).abs()
                out.append(f"{name} {k.upper()}: {len(d):,}곳 비교, 차이의 가운데값 {gap.median():.1%}, 10% 안에 드는 회사 {(gap <= .1).mean():.0%}")
        if len(out) == seen and (df["country"] == country).any():
            out.append(f"{name}: Yahoo 목록에 PER, PBR 값이 없어 대조하지 못했습니다")
    return out


def fresh_prices(name: str, fetch) -> tuple[pd.DataFrame, str]:
    """시세를 받아 저장한다. 못 받으면 지난번 시세와 그 날짜를 쓴다."""
    try:
        df, day = fetch()
        cache.write("site", f"screen_prices_{name}", df.assign(day=day))
        return df, day
    except Exception as e:   # yfinance 는 오류 종류가 정해져 있지 않다
        old = cache.read("site", f"screen_prices_{name}")
        if old is None:
            raise
        print(f"[주의] {name} 시세를 새로 받지 못해 {old['day'].iloc[0]} 시세를 씁니다({type(e).__name__}).")
        return old[PRICE_COLUMNS], old["day"].iloc[0]


def exchange_rate() -> float:
    import yfinance as yf

    return float(yf.Ticker("KRW=X").history(period="5d")["Close"].dropna().iloc[-1])


def today_prices(now: datetime) -> tuple[pd.DataFrame, dict[str, str], float]:
    from .stocks_live import last_closed_day

    kr, kr_day = fresh_prices("KR", lambda: korean_prices(last_closed_day(now)))
    us, us_day = fresh_prices("US", american_prices)
    fx, _ = fresh_prices("FX", lambda: (pd.DataFrame([dict.fromkeys(PRICE_COLUMNS) | {"id": "USDKRW", "price": exchange_rate()}]), str(now.date())))
    return pd.concat([kr, us], ignore_index=True), {"KR": kr_day, "US": us_day}, float(fx["price"].iloc[0])


def make(now: datetime, prices: pd.DataFrame, days: dict[str, str], fx: float) -> dict:
    from .stocks_live import load_kind

    base, industry = cache.read("site", "screen_base"), cache.read("site", "screen_industry")
    return screen_payload(base, prices, dict(zip(industry["id"], industry["industry"], strict=True)), load_kind().set_index("code")["industry"].to_dict(), fx, days,
                          "한국거래소(FinanceData), OpenDART, Yahoo Finance, 미국 증권거래위원회(SEC)")


def stored_base(prices: pd.DataFrame) -> pd.DataFrame:
    """지난번에 저장한 재무 가운데 이 시세 표에 있는 회사."""
    old = cache.read("site", "screen_base")
    return pd.DataFrame(columns=BASE_COLUMNS) if old is None else old[old["id"].isin(prices["id"])]


def collect(now: datetime) -> dict:
    """재무와 업종을 새로 받아 저장하고, 오늘 시세로 계산해 본다."""
    from .mine.live import KEYS
    from .stocks_live import load_kind

    for f in KEYS:   # DART 키는 taq_backtest/.env, SEC 연락처(선택)는 site/.env
        load_dotenv(f, override=False)
    today = now.astimezone(ZoneInfo("Asia/Seoul")).date()
    prices, days, fx = today_prices(now)
    print(f"[시세] 한국 {days['KR']}, 미국 {days['US']}, 상장사 {len(prices):,}곳", flush=True)
    cache.write("site", "screen_industry", yahoo_industries())
    kr = korean_base(prices[prices["country"] == "KR"], load_kind(), today)
    american = prices[prices["country"] == "US"]
    us = stored_base(american)
    cache.write("site", "screen_base", pd.concat([x for x in (kr, us) if len(x)], ignore_index=True))   # 미국이 실패해도 한국은 남는다
    try:
        us = american_base(american, today)
        cache.write("site", "screen_base", pd.concat([kr, us], ignore_index=True))
    except SecRefused as e:
        print(f"[주의] {e} 미국은 {'지난번에 받은 숫자를 씁니다.' if len(us) else '비워 두고 한국만 만듭니다.'}", flush=True)
    payload = make(now, prices, days, fx)
    print(f"[계산] 한국 {sum(r[2] == 'KR' for r in payload['rows']):,}곳, 미국 {sum(r[2] == 'US' for r in payload['rows']):,}곳")
    for line in compare(payload, cache.read("site", "screen_industry")):
        print(f"[Yahoo 와 대조] {line}")
    return payload


def load_screen(now: datetime) -> dict:
    """화면 자료. 재무는 저장된 것을 쓰고 시세만 새로 받는다. 안 되면 이유만 남겨 다른 화면은 그대로 나오게 한다."""
    if cache.read("site", "screen_base") is None or cache.read("site", "screen_industry") is None:
        return {"error": MISSING}
    try:
        return make(now, *today_prices(now))
    except Exception as e:  # noqa: BLE001  시세 출처가 셋이라 어느 쪽이 실패해도 시장 화면은 나와야 한다
        print(f"[주의] 종목 찾기 자료를 만들지 못했습니다({type(e).__name__}).")
        return {"error": f"종목 찾기 자료를 만들지 못했습니다({type(e).__name__}). 잠시 뒤 다시 실행해 주세요."}
