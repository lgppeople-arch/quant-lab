"""종목 찾기: 4개 분기 합계, 지배주주 몫, 우선주를 더한 시가총액, 자료 형식 읽기, 화면 자료."""

from datetime import date, timedelta

import pandas as pd
import pytest
from qdata.dart import DartError

from investsite import screen as sc
from investsite import screen_live as live
from investsite.industries import LOOKUP, plain
from investsite.screen_sample import sample_screen

D = date


def quarters(values: dict[str, float]) -> list:
    """{'2025Q1': 값} → (시작, 끝, 값)"""
    out = []
    for k, v in values.items():
        y, q = int(k[:4]), int(k[-1])
        end = (D(y + (q == 4), (3 * q) % 12 + 1, 1)) - timedelta(days=1)
        out.append((D(y, 3 * q - 2, 1), end, v))
    return out


def year(y: int, v: float) -> tuple:
    return D(y, 1, 1), D(y, 12, 31), v


# ------------------------------------------------ 4개 분기 합계
def test_fourth_quarter_is_year_minus_three_quarters():
    facts = [*quarters({"2024Q1": 1, "2024Q2": 2, "2024Q3": 3, "2025Q1": 10, "2025Q2": 20, "2025Q3": 30, "2026Q1": 11, "2026Q2": 21, "2026Q3": 31}), year(2024, 10), year(2025, 100)]
    end, now, before = sc.latest_ttm(facts)
    assert end == D(2026, 9, 30)
    assert now == 40 + 11 + 21 + 31      # 2025년 4분기 = 100 - 60
    assert before == 4 + 10 + 20 + 30    # 2024년 4분기 = 10 - 6


def test_year_end_uses_annual_value_and_odd_fiscal_year_works():
    assert sc.latest_ttm([*quarters({"2025Q1": 1, "2025Q2": 1, "2025Q3": 1}), year(2025, 9), year(2024, 7)]) == (D(2025, 12, 31), 9, 7)
    # 9월에 끝나는 회계연도, 52주 회계라 끝나는 날이 매년 조금 다르다
    fy = [(D(2024, 9, 29), D(2025, 9, 27), 100.0), (D(2024, 9, 29), D(2024, 12, 28), 40.0), (D(2024, 12, 29), D(2025, 3, 29), 20.0), (D(2025, 3, 30), D(2025, 6, 28), 15.0), (D(2025, 9, 28), D(2025, 12, 27), 44.0)]
    end, now, before = sc.latest_ttm(fy)
    assert (end, now, before) == (D(2025, 12, 27), 44 + 25 + 15 + 20, None)


def test_missing_quarter_gives_nothing_instead_of_wrong_sum():
    assert sc.latest_ttm(quarters({"2025Q3": 1, "2026Q1": 1, "2026Q2": 1, "2026Q3": 1})) is None


# ------------------------------------------------ 지표
ROW = {"cap": 1000.0, "revenue": 2000.0, "revenue0": 1600.0, "op": 200.0, "op0": -5.0, "ni": 100.0, "equity": 500.0, "total_equity": 600.0, "liabilities": 300.0, "warned": False, "whole": False}


def test_metrics_by_hand():
    m = sc.metrics(ROW, finance=False)
    assert m == {"per": 10, "pbr": 2, "roe": .2, "psr": .5, "margin": .1, "growth": .25, "opgrowth": None, "debt": .5}
    loss = sc.metrics({**ROW, "ni": -1.0, "equity": -3.0}, finance=False)
    assert loss["per"] is None and loss["pbr"] is None and loss["roe"] is None
    bank = sc.metrics(ROW, finance=True)
    assert bank["psr"] is None and bank["margin"] is None and bank["debt"] is None and bank["per"] == 10


def test_flags():
    assert sc.flags(ROW, False) == 0
    assert sc.flags({**ROW, "ni": 301.0}, False) == sc.ONEOFF
    assert sc.flags({**ROW, "ni": 301.0}, True) == 0
    assert sc.flags({**ROW, "ni": 10.0, "op": -20.0, "warned": True, "whole": True}, False) == sc.WARNED | sc.ONEOFF | sc.WHOLE


def test_peer_median_stays_inside_country_and_needs_five():
    prices = pd.DataFrame([{"id": f"{c}{i}", "name": "x", "country": c, "market": "m", "price": 1, "change": 0, "cap": 100.0 * (i + 1), "warned": False} for c, n in (("KR", 5), ("US", 4)) for i in range(n)])
    base = pd.DataFrame([{**dict.fromkeys(sc.BASE_COLUMNS), "id": i, "period": "2026-09", "ni": 10.0, "equity": 100.0, "whole": False} for i in prices["id"]])
    rows = {r["id"]: r for r in sc.build_rows(base, prices, dict.fromkeys(prices["id"], "Semiconductors"), {}, 1400)}
    assert rows["KR0"]["rel"] == pytest.approx(10 / 30 - 1) and rows["KR2"]["rel"] == 0
    assert rows["US0"]["rel"] is None
    assert rows["US0"]["won"] == 140_000 and rows["KR0"]["won"] == 100


# ------------------------------------------------ 한국 자료 읽기
LISTING = """,Code,ISU_CD,Name,Market,Dept,Close,ChangeCode,Changes,ChagesRatio,Open,High,Low,Volume,Amount,Marcap,Stocks,MarketId,lateInfoMsgCd
0,111110,K,가나,KOSPI,,1000,1,0,-2.5,1,1,1,1,1,900,1,STK,
1,111115,K,가나우,KOSPI,,500,1,0,0,1,1,1,1,1,100,1,STK,
2,222220,K,다라,KOSDAQ,관리종목(소속부없음),10,1,0,1,1,1,1,1,1,50,1,KSQ,
3,333330,K,마바스팩1호,KOSDAQ,SPAC(소속부없음),10,1,0,1,1,1,1,1,1,50,1,KSQ,
4,900110,K,외국,KOSDAQ,외국기업(소속부없음),10,1,0,1,1,1,1,1,1,50,1,KSQ,
5,444440,K,코넥,KONEX,,10,1,0,1,1,1,1,1,1,50,1,KNX,
"""


def test_listing_adds_preferred_to_common_and_drops_spac_and_foreign():
    df = live.parse_listing(LISTING).set_index("id")
    assert list(df.index) == ["111110", "222220"]
    assert df.loc["111110", "cap"] == 1000 and df.loc["111110", "change"] == pytest.approx(-.025)
    assert bool(df.loc["222220", "warned"]) and not bool(df.loc["111110", "warned"])


def test_newest_report_waits_for_deadline():
    assert live.newest_report(D(2027, 1, 1)) == (2026, "Q3")
    assert live.newest_report(D(2027, 3, 31)) == (2026, "Q3")
    assert live.newest_report(D(2027, 4, 1)) == (2026, "FY")
    assert live.newest_report(D(2027, 5, 15)) == (2026, "FY")
    assert live.newest_report(D(2027, 5, 16)) == (2027, "Q1")
    assert live.newest_report(D(2027, 8, 15)) == (2027, "H1")


def account(name, now, add=None, before=None, before_add=None, fs="CFS", code="111110"):
    return {"stock_code": code, "fs_div": fs, "account_nm": name, "thstrm_amount": now, "thstrm_add_amount": add, "frmtrm_amount": before, "frmtrm_add_amount": before_add}


def test_multi_uses_cumulative_and_never_three_month_value():
    rows = [account("매출액", "100", "3,000", "90", "2,500"), account("영업이익(손실)", "10"), account("자본총계", "800", None, "700"), account("부채총계", "400"), account("당기순이익(손실)", "5", "70", "4", "60")]
    got = live.parse_multi({"status": "000", "list": rows}, "Q3")["111110"]["CFS"]
    assert got == {"revenue": 3000, "revenue0": 2500, "total_equity": 800, "total_equity0": 700, "liabilities": 400, "ni": 70, "ni0": 60}
    assert live.parse_multi({"status": "000", "list": rows}, "Q1")["111110"]["CFS"]["op"] == 10
    assert live.parse_multi({"status": "013"}, "Q3") == {}
    with pytest.raises(DartError):
        live.parse_multi({"status": "020", "message": "한도 초과"}, "Q3")


def line(sj, aid, name, **v):
    return {"sj_div": sj, "account_id": aid, "account_nm": name, "account_detail": "-", **v}


def test_parent_share_reads_cumulative():
    rows = [line("BS", "ifrs-full_EquityAttributableToOwnersOfParent", "지배기업 소유주지분", thstrm_amount="700", frmtrm_amount="650"),
            line("IS", "ifrs-full_ProfitLossAttributableToOwnersOfParent", "지배", thstrm_amount="20", thstrm_add_amount="55", frmtrm_q_amount="18", frmtrm_add_amount="44")]
    assert live.parent_share({"status": "000", "list": rows}, "Q3") == {"equity": 700, "ni": 55, "ni0": 44}
    rows[1].pop("thstrm_add_amount")
    assert pd.isna(live.parent_share({"status": "000", "list": rows}, "Q3")["ni"])
    assert live.parent_share({"status": "000", "list": rows}, "Q1")["ni"] == 20
    assert pd.isna(live.parent_share({"status": "013"}, "Q3")["equity"])


def test_korean_rows_use_parent_share_and_mark_when_missing():
    full = {"revenue": 300.0, "revenue0": 240.0, "op": 30.0, "op0": 24.0, "ni": 20.0, "ni0": 15.0, "total_equity": 500.0, "liabilities": 100.0}
    now = {"A": {"CFS": full}, "B": {"CFS": full}, "C": {"OFS": full}, "D": {"CFS": full}}
    fy = {k: {"CFS": {"revenue": 330.0, "revenue0": 300.0, "op": 33.0, "op0": 30.0, "ni": 22.0, "ni0": 18.0}} for k in "AB"} | {"C": {"OFS": {"ni": 22.0}}, "D": {"OFS": {"ni": 1.0}}}
    before = {"A": {"CFS": {"revenue0": 210.0}}}
    parents = ({"A": {"equity": 400.0, "ni": 16.0, "ni0": 12.0}}, {"A": {"equity": 1.0, "ni": 18.0, "ni0": 0.0}})
    df = live.korean_rows(now, fy, before, parents, (2026, "Q3")).set_index("id")
    assert list(df.index) == ["A", "B", "C"]                     # D 는 연결과 별도가 섞여 있어 뺀다
    assert df.loc["A", ["revenue", "revenue0", "ni", "equity"]].tolist() == [300 + 330 - 240, 240 + 300 - 210, 16 + 18 - 12, 400]
    assert bool(df.loc["B", "whole"]) and df.loc["B", "ni"] == 20 + 22 - 15 and df.loc["B", "equity"] == 500
    assert not bool(df.loc["C", "whole"])
    assert df.loc["A", "period"] == "2026-09"
    alone = ({"B": {"equity": 500.0, "ni": float("nan"), "ni0": float("nan")}}, {})     # 지배주주 순이익 줄은 없지만 다른 주주도 없는 회사
    assert not bool(live.korean_rows(now, fy, before, alone, (2026, "Q3")).set_index("id").loc["B", "whole"])


def test_compare_says_when_yahoo_has_nothing():
    payload = {"fields": ["id", "country", "per", "pbr"], "rows": [["005930", "KR", 5.0, 1.0], ["AAPL", "US", 30.0, 9.0]]}
    lines = live.compare(payload, pd.DataFrame({"id": ["005930", "AAPL"], "per": [None, 30.0], "pbr": [None, 10.0]}))
    assert lines[0].startswith("한국: Yahoo 목록에") and "미국 PER: 1곳 비교" in lines[1] and len(lines) == 3


# ------------------------------------------------ 미국 자료 읽기
def test_american_rows():
    q = {"2024Q1": 1, "2024Q2": 1, "2024Q3": 1, "2025Q1": 2, "2025Q2": 2, "2025Q3": 2, "2026Q1": 3, "2026Q2": 3, "2026Q3": 3}
    facts = lambda k: [*((s, e, v * k) for s, e, v in quarters(q)), year(2024, 4 * k), year(2025, 8 * k)]
    flows = {"Revenues": {1: facts(10)}, "RevenueFromContractWithCustomerExcludingAssessedTax": {1: facts(7)}, "OperatingIncomeLoss": {1: facts(2)}, "NetIncomeLoss": {1: facts(1), 2: [year(2024, 5)]}}
    end = D(2026, 9, 30)
    points = {"StockholdersEquity": {1: {end: 50.0}}, "Assets": {1: {end: 90.0}}}
    df = live.american_rows(flows, points, {1: "AAA", 2: "OLD", 3: "NONE"}, D(2027, 1, 1))
    assert df["id"].tolist() == ["AAA"]           # 실적이 오래됐거나 없는 회사는 뺀다
    r = df.iloc[0]
    assert (r["ni"], r["revenue"], r["revenue0"], r["op"]) == (11, 110, 70, 22)
    assert (r["equity"], r["liabilities"], r["period"]) == (50, 40, "2026-09")


def test_sec_periods_cover_two_years():
    flow, point = live.sec_periods(D(2027, 1, 1))
    assert flow[0] == "CY2024Q1" and "CY2026Q3" in flow and "CY2024" in flow and "CY2026Q3I" in point


def test_quotes_keep_listed_markets_only():
    df = live.parse_quotes([{"symbol": "AAA", "exchange": "NMS", "shortName": "A", "regularMarketPrice": 3, "marketCap": 9, "regularMarketChangePercent": 5}, {"symbol": "OTC", "exchange": "PNK"}])
    assert df["id"].tolist() == ["AAA"] and df["change"].iloc[0] == .05 and df["market"].iloc[0] == "나스닥"


def test_every_yahoo_industry_has_korean_name():
    const = pytest.importorskip("yfinance.const")
    assert {plain(i) for g in const.SECTOR_INDUSTY_MAPPING.values() for i in g} == set(LOOKUP)


# ------------------------------------------------ 화면 자료
def test_sample_payload():
    p = sample_screen()
    df = pd.DataFrame(p["rows"], columns=p["fields"])
    assert p["fields"] == sc.FIELDS and len(df) > 1000 and df["id"].is_unique
    assert set(df["country"]) == {"KR", "US"} and p["total"]["KR"] + p["total"]["US"] > len(df)
    r = df[df["per"].notna()].iloc[0]
    assert float(r["per"]) == pytest.approx(r["cap"] / r["ni"], rel=2e-3)


def test_missing_data_only_blanks_this_page(monkeypatch):
    monkeypatch.setattr(live.cache, "read", lambda *a: None)
    assert live.load_screen(pd.Timestamp("2027-01-01", tz="Asia/Seoul")) == {"error": live.MISSING}


@pytest.mark.parametrize("before", [False, True])
def test_sec_refusal_keeps_korea_and_old_american_numbers(monkeypatch, before):
    """SEC 가 거절해도 한국은 저장하고, 전에 받은 미국 숫자는 지우지 않는다."""
    row = lambda i: dict.fromkeys(sc.BASE_COLUMNS) | {"id": i, "ni": 1.0, "equity": 1.0, "whole": False}
    table = lambda *ids: pd.DataFrame([row(i) for i in ids], columns=sc.BASE_COLUMNS)
    store = {"screen_base": table("005930", "AAPL")} if before else {}
    monkeypatch.setattr(live.cache, "read", lambda _, k: store.get(k))
    monkeypatch.setattr(live.cache, "write", lambda _, k, v: store.update({k: v}))
    prices = pd.DataFrame({"id": ["005930", "AAPL"], "country": ["KR", "US"]})
    monkeypatch.setattr(live, "today_prices", lambda now: (prices, {"KR": "-", "US": "-"}, 1.0))
    monkeypatch.setattr(live, "yahoo_industries", lambda: pd.DataFrame())
    monkeypatch.setattr("investsite.stocks_live.load_kind", lambda: None)
    monkeypatch.setattr(live, "korean_base", lambda *a: table("005930"))
    monkeypatch.setattr(live, "make", lambda *a: {"rows": []})
    monkeypatch.setattr(live, "compare", lambda *a: [])

    def refuse(*a, **k):
        raise live.http.HttpError("403", status=403)
    monkeypatch.setattr(live.http, "get", refuse)
    live.collect(pd.Timestamp("2027-01-01", tz="Asia/Seoul").to_pydatetime())
    assert list(store["screen_base"]["id"]) == (["005930", "AAPL"] if before else ["005930"])
