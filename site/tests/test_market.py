"""업종 히트맵과 실적 반응 지도. 숫자는 손으로 계산할 수 있는 작은 표로 확인한다."""

import io
import json
import shutil
import subprocess
import zipfile
from datetime import date, datetime
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from investsite import cli, market_live
from investsite.build import WEB, build_html
from investsite.market import (
    PX_COLUMNS,
    Sectors,
    chain,
    earn_payload,
    first_releases,
    group_return,
    growth,
    heat_payload,
    load_sectors,
    make_events,
    make_prices,
    quarter_table,
    reaction,
    since,
    turn,
)
from investsite.market_live import (
    MarketError,
    PriceClient,
    doc_rows,
    month_list,
    parse_accounts,
    parse_prices,
    parse_release,
    sort_filings,
    span_of,
)
from investsite.market_sample import sample_market

KST = ZoneInfo("Asia/Seoul")
DAYS = pd.bdate_range("2026-10-01", periods=40)


def px(rets: dict[str, list[float]], cap=1e12, market="KOSPI", days=DAYS, **change):
    """종목마다 하루 수익률을 주면 금융위 표 모양으로 만든다."""
    rows = []
    for code, r in rets.items():
        close = 10000.0
        for d, v in zip(days, r, strict=False):
            base, close = close, close * (1 + v)
            rows.append([d, code, "회사" + code, market, close, base, cap * close / 10000, 10])
    df = pd.DataFrame(rows, columns=PX_COLUMNS)
    for k, v in change.items():
        df[k] = v
    return df


def flat(**at):
    out = [0.0] * len(DAYS)
    for k, v in at.items():
        out[int(k[1:])] = v
    return out


# ---------------------------------------------------------------- 공시 다음 거래일 기준(4단계 완료 기준)
def test_reaction_starts_on_the_next_trading_day():
    p = make_prices(pd.concat([px({"000010": flat(d5=.03, d6=.10, d7=.02, d10=-.01)}, cap=1.0), px({"000020": flat(d5=.5, d6=.01, d7=.03)}, cap=1e15)]))
    r = reaction(p, "000010", DAYS[5])      # 시장은 거의 전부 000020
    assert r["day0"] == pytest.approx(.03 - .5, abs=1e-6)
    assert r["day1"] == pytest.approx(.10 - .01, abs=1e-6)
    assert r["day5"] == pytest.approx(1.10 * 1.02 * .99 - 1.01 * 1.03, abs=1e-6)
    assert r["after1"] == pytest.approx(1.02 * .99 - 1.03, abs=1e-6)      # 7일부터 26일까지. 6일의 반응은 들어가지 않는다


def test_weekend_filing_waits_for_monday():
    p = make_prices(pd.concat([px({"000010": flat(d1=.5, d2=.07)}, cap=1.0), px({"000020": flat()}, cap=1e15)]))
    saturday = pd.Timestamp("2026-10-03")
    assert DAYS[1] < saturday < DAYS[2]
    r = reaction(p, "000010", saturday)
    assert r["day0"] is None and r["day1"] == pytest.approx(.07, abs=1e-6)


def test_reaction_is_blank_until_the_days_have_passed():
    p = make_prices(px({"000010": flat(d39=.05), "000020": flat()}))
    last, before = reaction(p, "000010", DAYS[39]), reaction(p, "000010", DAYS[38])
    assert last["day1"] is None and last["after1"] is None
    assert before["day1"] is not None and before["day5"] is None and before["after1"] is None
    assert reaction(p, "없는종목", DAYS[3])["day1"] is None


def test_halted_stock_has_no_reaction():
    df = px({"000010": flat(d6=.05), "000020": flat()})
    df.loc[(df["code"] == "000010") & (df["date"] == DAYS[6]), "volume"] = 0
    assert reaction(make_prices(df), "000010", DAYS[5])["day1"] is None


def test_later_prices_do_not_change_an_old_reaction():
    rng = np.random.default_rng(1)
    full = px({c: rng.normal(0, .02, 40).tolist() for c in ("000010", "000020", "000030")})
    a, b = reaction(make_prices(full[full["date"] <= DAYS[20]]), "000010", DAYS[5]), reaction(make_prices(full), "000010", DAYS[5])
    assert [a[k] for k in ("day0", "day1", "day5")] == [b[k] for k in ("day0", "day1", "day5")]


def test_split_day_uses_the_adjusted_base_price():
    df = px({"000010": flat(), "000020": flat()})
    after = (df["code"] == "000010") & (df["date"] >= DAYS[6])
    df.loc[after, ["close", "base"]] /= 5      # 5대 1 액면분할. 거래소가 기준가도 5분의 1로 바꾼다
    assert reaction(make_prices(df), "000010", DAYS[5])["day1"] == pytest.approx(0)


def test_market_is_its_own_market_and_cap_weighted():
    p = make_prices(pd.concat([px({"000010": flat(d6=.10)}, cap=3e12), px({"000020": flat(d6=-.02)}, cap=1e12), px({"000030": flat(d6=.30)}, market="KOSDAQ")]))
    assert p.index.loc[DAYS[6], "KOSPI"] == pytest.approx((3 * .10 - 1 * .02) / 4)
    assert p.index.loc[DAYS[6], "KOSDAQ"] == pytest.approx(.30)


def test_only_common_shares_are_used():
    p = make_prices(pd.concat([px({"000010": flat(), "000015": flat(), "000020": flat()}), px({"000030": flat()}, market="KONEX")]), {"000010", "000015", "000030"})
    assert list(p.ret.columns) == ["000010"]


# ---------------------------------------------------------------- 분기 실적
def acc(rows):
    return pd.DataFrame(rows, columns=["code", "fs", "year", "report", "revenue", "oi", "revenue_prev", "oi_prev"])


CUM = acc([["000010", "CFS", 2026, "Q1", 100, 10, 90, 8], ["000010", "CFS", 2026, "H1", 220, 24, 190, 18], ["000010", "CFS", 2026, "Q3", 350, 42, 300, 30], ["000010", "CFS", 2026, "FY", 500, 50, 400, 40]])


def test_quarters_are_differences_of_cumulative_numbers():
    t = quarter_table(CUM)
    assert t["000010", "CFS", 2026, 1] == {"revenue": 100, "revenue_prev": 90, "oi": 10, "oi_prev": 8}
    assert t["000010", "CFS", 2026, 3] == {"revenue": 130, "revenue_prev": 110, "oi": 18, "oi_prev": 12}
    assert t["000010", "CFS", 2026, 4] == {"revenue": 150, "revenue_prev": 100, "oi": 8, "oi_prev": 10}
    assert ("000010", "CFS", 2026, 3) not in quarter_table(CUM[CUM["report"] != "H1"])      # 반기가 없으면 3분기를 만들지 않는다


def test_growth_from_a_loss_is_blank_and_turns_are_named():
    assert growth(5, -3) is None and growth(5, 0) is None and growth(6, 4) == pytest.approx(.5)
    assert [turn(1, -1), turn(-1, 1), turn(-1, -2), turn(2, 1)] == ["흑자 전환", "적자 전환", "적자 지속", ""]


def rel(**kw):
    base = {"code": "000010", "year": 2026, "q": 3, "filed": DAYS[5], "kind": "report", "fs": "", "time": "", "rcept": "1", "revenue": np.nan, "revenue_prev": np.nan, "oi": np.nan, "oi_prev": np.nan}
    return {**base, **kw}


def test_speed_is_change_of_growth_and_uses_numbers_known_that_day():
    p = make_prices(px({"000010": flat(), "000020": flat()}))
    e, = make_events(pd.DataFrame([rel()]), CUM, p)
    assert e["oi_growth"] == pytest.approx(18 / 12 - 1) and e["oi_speed"] == pytest.approx(18 / 12 - 14 / 10) and e["final"]
    said = rel(kind="prelim", fs="CFS", filed=DAYS[2], rcept="0", revenue=131, revenue_prev=110, oi=15, oi_prev=12)
    e, = make_events(pd.DataFrame([rel(), said]), CUM, p)      # 먼저 나온 잠정실적의 날짜와 숫자를 쓴다
    assert e["filed"] == DAYS[2] and e["oi"] == 15 and not e["final"]
    e, = make_events(pd.DataFrame([{**said, "revenue": 131000, "oi": 15000}]), CUM, p)      # 단위를 잘못 읽은 것 같으면 정기보고서
    assert e["oi"] == 18 and e["final"]


def test_annual_notice_becomes_fourth_quarter():
    p = make_prices(px({"000010": flat(), "000020": flat()}))
    r = rel(kind="change", q=4, fs="CFS", revenue=505, revenue_prev=400, oi=51, oi_prev=40)
    e, = make_events(pd.DataFrame([r]), CUM, p)
    assert (e["oi"], e["oi_prev"], e["revenue"]) == (9, 10, 155)
    e, = make_events(pd.DataFrame([r]), CUM[CUM["report"] == "Q1"], p)      # 앞 분기를 모르면 빈칸
    assert np.isnan(e["oi"]) and e["oi_speed"] is None


def test_first_release_prefers_consolidated_on_the_same_day():
    r = pd.DataFrame([rel(kind="report", rcept="1"), rel(kind="prelim", fs="OFS", rcept="2"), rel(kind="prelim", fs="CFS", rcept="3")])
    assert first_releases(r)["rcept"].tolist() == ["3"]


# ---------------------------------------------------------------- 업종
def test_sector_file_is_consistent():
    s = load_sectors()
    assert s.find("005930", "삼성전자", "") == ("반도체", s.names["반도체"][0])
    assert s.find("999990", "처음 보는 회사", "의약품 제조업")[0] == "바이오·제약"
    assert s.find("999990", "처음 보는 회사", "없는 업종") == ("기타", "기타")
    with pytest.raises(ValueError):
        Sectors({"sectors": {"가": {"나": []}}, "rules": [["x", "가", "다"]], "other": ["기타", "기타"]})


def small_heat():
    s = Sectors({"sectors": {"가": {"나": [["000010", ""]], "다": [["000020", ""]]}}, "rules": [], "other": ["기타", "기타"]})
    p = make_prices(pd.concat([px({"000010": flat(d38=.1, d39=.10)}, cap=3e12), px({"000020": flat(d39=-.05)}), px({"000030": [0.0] * 3}, days=DAYS[-3:])]))
    return p, heat_payload(p, pd.Series(dtype=str), s, sample=True)


def test_heat_numbers():
    p, h = small_heat()
    by = {r[0]: r for r in h["stocks"]}
    assert by["000010"][7:9] == [1000, 2100] and by["000020"][7] == -500
    assert by["000030"][7] == 0 and by["000030"][8] is None      # 상장한 지 사흘이라 1주 수익률은 빈칸
    assert h["market"]["KOSPI"][0] == round(p.index["KOSPI"].iloc[-1] * 1e4)      # 하루는 시장 계산과 같아야 한다
    assert h["other"] == 1 and [x["name"] for x in h["sectors"]] == ["가", "기타"]


def test_year_starts_on_its_first_trading_day():
    days = pd.DatetimeIndex(["2025-12-29", "2025-12-30", "2026-01-02", "2026-01-05"])
    assert since(days, None) == 2 and since(days, 1) == 3 and since(days, 99) == 0
    assert chain(pd.DataFrame({"a": [.1, .1], "b": [np.nan, .1]})).round(6).tolist()[0] == .21


@pytest.mark.skipif(not shutil.which("node"), reason="node 없음")
def test_screen_group_return_equals_python():
    rows = [[100.0, .1], [50.0, -.2], [30.0, None], [7.0, 0.0]]
    js = (WEB / "value.js").read_text(encoding="utf-8") + f"console.log(Value.group({json.dumps(rows)}))"
    got = float(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)
    assert got == pytest.approx(group_return(pd.Series([r[0] for r in rows]), pd.Series([r[1] for r in rows], dtype=float)), rel=1e-12)


# ---------------------------------------------------------------- 금융위 주가
def item(day, code="005930", **kw):
    return {"basDt": day, "srtnCd": code, "isinCd": "KR", "itmsNm": "회사", "mrktCtg": "KOSPI", "clpr": "110", "vs": "10", "fltRt": "10", "trqu": "5", "mrktTotAmt": "1000", **kw}


def ok(items, total):
    return {"response": {"header": {"resultCode": "00", "resultMsg": "NORMAL SERVICE."}, "body": {"totalCount": total, "items": {"item": items} if items else ""}}}


class Portal:
    """공공데이터포털 흉내. 부른 주소와 조건을 적어 둔다."""

    def __init__(self, answer):
        self.answer, self.calls = answer, []

    def get(self, url, params, timeout):
        self.calls.append((url.rsplit("/", 1)[1], params))
        return SimpleNamespace(status_code=200, json=lambda: self.answer(url, params))


def test_price_rows():
    df, total = parse_prices(ok([item("20261230", "A005930")], 1))
    assert total == 1 and df.iloc[0][["code", "close", "base", "cap"]].tolist() == ["005930", 110, 100, 1000]
    assert parse_prices(ok([], 0))[0].empty


def test_pages_are_joined():
    web = Portal(lambda u, p: ok([item(p["basDt"], f"00{p['pageNo']}000")], 3))
    assert PriceClient("k", web).day(date(2026, 12, 30))["code"].tolist() == ["001000", "002000", "003000"]


def test_old_address_is_replaced_and_errors_do_not_contain_the_key():
    gone = {"response": {"header": {"resultCode": "12", "resultMsg": "NO_OPENAPI_SERVICE_ERROR"}}}
    web = Portal(lambda u, p: gone if u.endswith("_V3") else ok([item(p["basDt"])], 1))
    c = PriceClient("비밀열쇠", web)
    c.day(date(2026, 12, 30)), c.day(date(2026, 12, 29))
    assert [n for n, _ in web.calls] == ["getStockPriceInfo_V3", "getStockPriceInfo", "getStockPriceInfo"]
    for code, word in (("30", "활용신청"), ("22", "내일"), ("99", "받지 못했습니다")):
        bad = {"OpenAPI_ServiceResponse": {"cmmMsgHeader": {"returnReasonCode": code, "returnAuthMsg": "X"}}}
        with pytest.raises(MarketError) as e:
            PriceClient("비밀열쇠", Portal(lambda u, p, bad=bad: bad), sleep=lambda s: None).day(date(2026, 12, 30))
        assert word in str(e.value) and "비밀열쇠" not in str(e.value)


# ---------------------------------------------------------------- DART 공시
def doc(title, rows, unit="억원"):
    cells = "".join("<tr>" + "".join(f"<td><span>{c}</span></td>" for c in r) + "</tr>" for r in rows)
    return f"<html><body><p>{title}</p><table><tr><td>1. 실적내용</td><td>단위 : {unit}, %</td></tr>{cells}</table></body></html>"


def prelim(a="2026-07-01", b="2026-09-30", title="연결재무제표기준영업(잠정)실적(공정공시)", **kw):
    return doc(title, [["실적기간", "당기실적", a, "~", b], ["당기실적", a, "~", b], ["전기실적", "2026-04-01", "~", "2026-06-30"],
                       ["매출액", "당해실적", "1,200", "1,100", "9.1", "-", "1,000", "20.0", "-"], ["누계실적", "3,300", "-", "-", "-", "2,900", "13.8", "-"],
                       ["영업이익", "당해실적", "-50", "10", "-", "적자전환", "80", "-", "적자전환"], ["정보제공(예정)시간", "2026년 10월 29일 오후 2:30"]], **kw)


def test_preliminary_results():
    r = parse_release(prelim(), "prelim")
    assert (r["year"], r["q"], r["fs"], r["time"]) == (2026, 3, "CFS", "14:30")
    assert (r["revenue"], r["revenue_prev"], r["oi"], r["oi_prev"]) == (1200e8, 1000e8, -50e8, 80e8)
    assert parse_release(prelim(unit="백만원", title="영업(잠정)실적(공정공시)"), "prelim")["oi"] == -50e6


@pytest.mark.parametrize("a, b", [("2026-09-01", "2026-09-30"), ("2026-07-01", "2026-08-31"), ("2026-01-01", "2026-09-30"), ("2026-06-01", "2026-08-31")])
def test_monthly_or_cumulative_release_is_not_a_quarter(a, b):
    assert parse_release(prelim(a, b), "prelim")["year"] is None


def test_annual_change_notice():
    text = doc("매출액또는손익구조30%(대규모법인은15%)이상변경", [["1. 재무제표의 종류", "연결"], ["- 시작일", "2026-01-01"], ["- 종료일", "2026-12-31"], ["- 매출액", "5,000", "4,000", "1,000", "25"], ["- 영업이익", "-", "300", "", ""]], "천원")
    r = parse_release(text, "change")
    assert (r["year"], r["q"], r["fs"], r["revenue"], r["revenue_prev"]) == (2026, 4, "CFS", 5e6, 4e6)
    assert np.isnan(r["oi"]) and r["oi_prev"] == 3e5      # '-' 는 0 이 아니라 빈칸
    assert doc_rows("<tr><td> a&nbsp;<b>b</b></td></tr>") == [["a b"]]


def test_filing_names():
    f = lambda name, n: {"corp_code": "1", "stock_code": "000010", "report_nm": name, "rcept_no": str(n), "rcept_dt": "20261114"}
    filed, docs = sort_filings(pd.DataFrame([
        f("분기보고서 (2026.09)", 1), f("[기재정정]분기보고서 (2026.09)", 2), f("반기보고서 (2026.06)", 3), f("사업보고서 (2025.12)", 4), f("연결재무제표기준영업(잠정)실적(공정공시)", 5), f("영업(잠정)실적(공정공시)", 6),
        f("[기재정정]영업(잠정)실적(공정공시)", 7), f("영업(잠정)실적(공정공시)(자회사의 주요경영사항)", 8), f("영업실적등에대한전망(공정공시)", 9), f("매출액또는손익구조30%(대규모법인은15%)이상변경", 10)]))
    assert filed[["rcept", "year", "q"]].values.tolist() == [["1", 2026, 3], ["3", 2026, 2], ["4", 2025, 4]]
    assert docs[["rcept", "kind"]].values.tolist() == [["5", "prelim"], ["6", "prelim"], ["10", "change"]]


def test_account_rows_keep_cumulative_numbers():
    r = lambda fs, name, **kw: {"stock_code": "000010", "fs_div": fs, "sj_div": "IS", "account_nm": name, "currency": "KRW", **kw}
    rows = [r("CFS", "매출액", thstrm_amount="130", thstrm_add_amount="350", frmtrm_amount="110", frmtrm_add_amount="300"), r("CFS", "영업이익(손실)", thstrm_amount="18", thstrm_add_amount="", frmtrm_amount="12", frmtrm_add_amount="30"),
            r("OFS", "영업이익", thstrm_amount="-7", thstrm_add_amount="-9")]
    d = parse_accounts(rows, 2026, "Q3").set_index("fs")
    assert d.loc["CFS", ["revenue", "revenue_prev", "oi_prev"]].tolist() == [350, 300, 30]
    assert np.isnan(d.loc["CFS", "oi"]) and d.loc["OFS", "oi"] == -9      # 누적 값이 비면 3개월 값으로 대신하지 않는다
    assert parse_accounts(rows[:1], 2026, "Q1").loc[0, "revenue"] == 130


@pytest.mark.parametrize("day, first, last", [(date(2027, 1, 1), (2025, "Q1"), (2026, "FY")), (date(2026, 11, 20), (2025, "Q1"), (2026, "Q3")), (date(2027, 5, 3), (2025, "Q1"), (2027, "Q1"))])
def test_range_of_reports(day, first, last):
    reports, start = span_of(day)
    assert reports[0] == first and reports[-1] == last and start <= date(day.year - (day.month == 1), 1, 1)


# ---------------------------------------------------------------- 처음부터 끝까지: 인터넷 대신 가짜 응답으로
NOW = datetime(2026, 11, 20, 20, 0, tzinfo=KST)


@pytest.fixture
def world(tmp_path, monkeypatch):
    """금융위와 DART 를 흉내 낸다. 000010 은 10월 29일에 잠정실적을, 000020 은 11월 13일에 분기보고서만 냈다."""
    monkeypatch.setenv("QDATA_CACHE_DIR", str(tmp_path)), monkeypatch.setenv("DATA_GO_KR_KEY", "k"), monkeypatch.setenv("DART_API_KEY", "k")
    monkeypatch.setattr(market_live, "load_kind", lambda: pd.DataFrame({"code": ["000010", "000020", "000030"], "name": ["가", "나", "다스팩"], "market": "유가증권시장", "industry": "반도체 제조업", "fiscal": "12월"}))
    monkeypatch.setattr(market_live, "_made_on", lambda s, k: NOW.date() if market_live.cache.path_for(s, k).exists() else None)      # 파일을 만든 날도 NOW 로
    web = Portal(lambda u, p: ok([] if p["basDt"] in ("20261005", "20261120") else [item(p["basDt"], c, clpr="110" if jump == p["basDt"] else "100", vs="10" if jump == p["basDt"] else "0", mrktTotAmt=cap) for c, jump, cap in (("000010", "20261030", "1000"), ("000020", "20261116", "3000"))], 2))
    monkeypatch.setattr(market_live, "PriceClient", lambda key: PriceClient(key, web))
    asked = []

    def dart_answer(path, params):
        asked.append((path, params))
        if path == "corpCode.xml":
            return SimpleNamespace(content="<result><list><corp_code>1</corp_code><stock_code>000010</stock_code></list><list><corp_code>2</corp_code><stock_code>000020</stock_code></list></result>".encode())
        if path == "document.xml":
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as z:
                z.writestr(params["rcept_no"] + ".xml", prelim())
            return SimpleNamespace(content=buf.getvalue())
        rows = []
        if path == "list.json":
            f = lambda c, name, no: {"corp_code": c, "stock_code": f"0000{c}0", "report_nm": name, "rcept_no": no, "rcept_dt": no[:8]}
            if params["bgn_de"] == "20261001" and params.get("pblntf_detail_ty") == "I002":
                rows = [f("1", "연결재무제표기준영업(잠정)실적(공정공시)   ", "20261029800001")]
            if params["bgn_de"] == "20261101" and params.get("pblntf_ty") == "A":
                rows = [f("1", "분기보고서 (2026.09)", "20261113000001"), f("2", "분기보고서 (2026.09)", "20261113000002")]
        else:
            n = {"11013": 1, "11012": 2, "11014": 3, "11011": 4}[params["reprt_code"]]
            for c in ("000010", "000020"):
                for name, v in (("매출액", 100_000_000_000), ("영업이익", 10_000_000_000)):
                    rows.append({"stock_code": c, "fs_div": "CFS", "sj_div": "IS", "account_nm": name, "currency": "KRW", "thstrm_amount": str(v * (n if n in (1, 4) else 1)), "thstrm_add_amount": str(v * n), "frmtrm_amount": str(v * (n if n in (1, 4) else 1)), "frmtrm_add_amount": str(v * n)})
        return SimpleNamespace(json=lambda: {"status": "000" if rows else "013", "list": rows, "total_page": 1})

    monkeypatch.setattr(market_live.dart, "_request", dart_answer)
    return SimpleNamespace(web=web, asked=asked)


def test_whole_download(world, capsys):
    heat, earn = market_live.load_market(NOW, first=True)
    assert heat["day"] == "2026-11-19" and {s[0] for s in heat["stocks"]} == {"000010", "000020"}
    e = {r[0]: dict(zip(earn["fields"], r, strict=True)) for r in earn["events"]}
    a, b = e["000010"], e["000020"]
    assert (a["filed"], a["kind"], a["time"], a["turn"], a["oi"]) == ("2026-10-29", 0, "14:30", "적자 전환", -50)
    assert a["day1"] == pytest.approx(1e4 * (.10 - .1 * (1000 / 1.1) / (1000 / 1.1 + 3000)), abs=1)      # 다음 거래일(10월 30일) 10%에서 시장을 뺀 값
    assert (b["filed"], b["kind"]) == ("2026-11-13", 2) and b["day1"] > 0      # 금요일 공시라 다음 거래일은 월요일(11월 16일)
    calls, asked = len(world.web.calls), len(world.asked)
    market_live.load_market(NOW)      # 다시 부르면 아직 안 올라온 날과 이번 달 목록만 새로 받는다
    assert len(world.web.calls) - calls <= 1
    assert {p for p, _ in world.asked[asked:]} == {"list.json"} and len(world.asked) - asked == 2


def test_opening_the_site_does_not_start_the_long_download(world):
    heat, earn = market_live.load_market(NOW)
    assert "시장 자료 받기" in heat["error"] and heat == earn and not world.web.calls and not world.asked


def test_earnings_failure_keeps_the_heatmap(world, monkeypatch):
    market_live.load_market(NOW, first=True)
    monkeypatch.setattr(market_live.dart, "_request", lambda *a: (_ for _ in ()).throw(market_live.dart.DartError("한도 초과")))
    heat, earn = market_live.load_market(NOW)
    assert heat["stocks"] and "DartError" in earn["error"]


def test_command_says_what_to_do_when_the_portal_refuses(world, monkeypatch, capsys):
    bad = {"OpenAPI_ServiceResponse": {"cmmMsgHeader": {"returnReasonCode": "30", "returnAuthMsg": "SERVICE_KEY_IS_NOT_REGISTERED_ERROR"}}}
    monkeypatch.setattr(market_live, "PriceClient", lambda key: PriceClient(key, Portal(lambda u, p: bad)))
    assert cli.main(["market"]) == 1
    assert "활용신청" in capsys.readouterr().out


# ---------------------------------------------------------------- 예시와 화면
@pytest.fixture(scope="module")
def sample():
    return sample_market()


def test_sample_is_fake_and_fills_every_quadrant(sample):
    heat, earn = sample
    real = {n for s in [load_sectors()] for n in s.by_name}
    assert heat["sample"] and earn["sample"] and not real & {s[1] for s in heat["stocks"]}
    x, y = earn["fields"].index("oi_speed"), earn["fields"].index("day1")
    on = [(r[x] >= 0, r[y] >= 0) for r in earn["events"] if r[x] is not None and r[y] is not None]
    assert len(set(on)) == 4 and len(earn["quarters"]) == 5
    days = set(earn["tradingDays"])
    assert all(r[2] in days for r in earn["events"])


def test_month_list_of_a_finished_month_is_not_fetched_again(world):
    month_list(2026, 9, {"pblntf_ty": "A"}, "A", date(2026, 11, 20))
    n = len(world.asked)
    month_list(2026, 9, {"pblntf_ty": "A"}, "A", date(2026, 11, 20))
    assert len(world.asked) == n


def test_empty_events_give_a_reason():
    p = make_prices(px({"000010": flat()}))
    assert "error" in earn_payload([], p, sample=True)


@pytest.mark.skipif(not shutil.which("node"), reason="node 없음")
def test_scripts_parse():
    page = build_html({"days": ["2026-01-02"]})
    assert "/*HEAT*/" not in page and "/*EARN*/" not in page
    app = page.split("<script>")[-1].split("</script>")[0]
    subprocess.run(["node", "--check", "-"], input=app, text=True, check=True, capture_output=True)
