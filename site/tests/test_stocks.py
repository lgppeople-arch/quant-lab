import json
import shutil
import subprocess
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest
from investsite import cli
from investsite.build import WEB, build_html
from investsite.health import ITEMS, score
from investsite.stocks import load_stock_config, stock_payload, stocks_payload
from investsite.stocks_live import last_closed_day, parse_kind
from investsite.stocks_sample import sample_stocks
from investsite.value import adjust_shares, dcf_ev, implied_growth, multiples, rim_value, unlevered_fcf

KST = ZoneInfo("Asia/Seoul")


@pytest.fixture(scope="module")
def cfg():
    return load_stock_config()


@pytest.fixture(scope="module")
def items():
    return sample_stocks()


@pytest.fixture(scope="module")
def payload(items, cfg):
    return stocks_payload(items, cfg, sample=True)


def test_dcf_matches_hand_calculation():
    # 성장률 = 할인율이면 매년 현재가치가 FCF 와 같다: 10년 × 100 + 100 × 1.01 / 0.07
    assert dcf_ev(100, 0.08, 0.08, 0.01) == pytest.approx(1000 + 101 / 0.07)


@pytest.mark.parametrize("g", [-0.2, 0.0, 0.05, 0.3])
def test_implied_growth_reverses_dcf(g):
    assert implied_growth(dcf_ev(50, g, 0.09, 0.02), 50, 0.09, 0.02) == pytest.approx(g, abs=1e-9)


def test_implied_growth_refuses_bad_input():
    assert implied_growth(100, -5, 0.08, 0.01) is None      # 현금흐름 적자
    assert implied_growth(-100, 5, 0.08, 0.01) is None      # 현금이 시가총액보다 많음
    assert implied_growth(100, 5, 0.01, 0.01) is None       # 할인율이 영구 성장률 이하


def test_rim_equals_book_when_roe_equals_required_return():
    assert rim_value(10_000, 0.08, 0.08, 0.9) == pytest.approx(10_000)
    assert rim_value(10_000, 0.12, 0.08, 1.0) == pytest.approx(10_000 * 0.12 / 0.08)  # 초과이익이 영원하면 이익/할인율


@pytest.mark.skipif(not shutil.which("node"), reason="node 없음")
def test_screen_formula_equals_python():
    """할인율을 바꾸면 화면(자바스크립트)이 다시 계산한다. 파이썬과 같은 답이어야 한다."""
    cases = [(120.0, 7.0, r, gt) for r in (0.06, 0.08, 0.12) for gt in (0.0, 0.01, 0.03)]
    js = (WEB / "value.js").read_text(encoding="utf-8") + f"console.log(JSON.stringify({json.dumps(cases)}.map(c => [Value.implied(...c), Value.ev(c[1], .07, c[2], c[3]), Value.rim(100, .11, c[2], .9)])))"
    got = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)
    want = [[implied_growth(*c), dcf_ev(c[1], 0.07, c[2], c[3]), rim_value(100, 0.11, c[2], 0.9)] for c in cases]
    assert np.allclose(np.array(got, float), np.array(want, float), rtol=1e-10)


def test_fcf_adds_back_interest_only_when_it_was_in_operating_cash():
    m = pd.Series({"cfo": 100.0, "capex": 30.0, "capex_intangible": np.nan, "interest_paid": 10.0, "interest_received": np.nan})
    assert unlevered_fcf(m, 0.2) == pytest.approx(78)
    m["interest_paid"] = np.nan  # 이자를 재무활동으로 분류한 회사
    assert unlevered_fcf(m, 0.2) == pytest.approx(70)


def test_shares_follow_later_splits_only():
    splits = pd.Series([5.0, 1.05], index=pd.to_datetime(["2021-04-15", "2026-06-04"]))
    assert adjust_shares(100, pd.Timestamp("2020-12-31"), splits) == pytest.approx(525)
    assert adjust_shares(100, pd.Timestamp("2026-06-30"), splits) == 100


def test_multiples_use_report_from_the_day_after_disclosure():
    days = pd.bdate_range("2026-03-10", periods=8)
    ttm = pd.DataFrame({"disclosed_at": pd.to_datetime(["2025-11-14", "2026-03-12"]), "period_end": pd.to_datetime(["2025-09-30", "2025-12-31"]),
                        "net_income_parent": [100.0, 200.0], "equity_parent": [1000.0, 1000.0], "shares": [10.0, 10.0]})
    per = multiples(pd.Series(100.0, index=days), ttm)["per"]
    assert per[pd.Timestamp("2026-03-12")] == 10   # 공시 당일은 아직 옛 숫자
    assert per[pd.Timestamp("2026-03-13")] == 5


def test_later_correction_of_old_report_does_not_replace_newer_one():
    ttm = pd.DataFrame({"disclosed_at": pd.to_datetime(["2026-03-12", "2026-04-01"]), "period_end": pd.to_datetime(["2025-12-31", "2024-12-31"]),
                        "net_income_parent": [200.0, 50.0], "equity_parent": [1.0, 1.0], "shares": [10.0, 10.0]})
    per = multiples(pd.Series(100.0, index=pd.bdate_range("2026-04-06", periods=3)), ttm)["per"]
    assert (per == 5).all()


def test_health_score_ranks_within_peers():
    n = 11
    table = pd.DataFrame({k: np.arange(n, dtype=float) for k in ITEMS}, index=[f"{i:06d}" for i in range(n)])
    best = score("000010", table)
    items = {i["key"]: i for c in best["cats"] for i in c["items"]}
    assert items["margin"]["rank"] == 1 and items["margin"]["score"] == 100
    assert items["debt_ratio"]["rank"] == n and items["debt_ratio"]["score"] == 0   # 부채비율은 낮을수록 좋다
    assert score("000010", table.head(9)) is None and score("999999", table) is None
    assert score("000005", table.iloc[2:9]) is None                               # 비교 회사가 10곳 미만


def test_payload_values_add_up(payload):
    s = payload["items"][0]
    assert s["cap"] == pytest.approx(s["price"] * s["shares"])
    assert s["ev"] == pytest.approx(s["cap"] + s["debt"] - s["cash"] - s["liquid"] + s["nci"])
    assert dcf_ev(s["base"]["ttm"]["fcf"], s["implied"]["ttm"], payload["r"], payload["gt"]) == pytest.approx(s["ev"], rel=1e-6)
    assert s["perNow"] == pytest.approx(s["cap"] / s["base"]["ttm"]["ni"])
    assert all(c["same"] for c in s["checks"]) and s["checks"]


def test_cash_burning_company_is_hidden_with_reason(payload):
    s = next(x for x in payload["items"] if x["name"] == "마바화학")
    assert "적자" in s["block"] and s["implied"] == {"ttm": None, "avg": None}


def test_heavily_indebted_company_is_hidden(items, cfg):
    d = items[0]
    fin = d.fin.copy()
    fin.loc[fin["account_nm"] == "장기차입금", "amount"] = 1e15   # 할부금융을 가진 회사처럼
    s = stock_payload(type(d)(**{**vars(d), "fin": fin}), cfg)
    assert "자기자본보다 많습니다" in s["block"]


def test_mismatch_with_dart_is_reported(items, cfg):
    d = items[0]
    y, r, keys = d.key_accounts[0]
    s = stock_payload(type(d)(**{**vars(d), "key_accounts": [(y, r, {**keys, "revenue": keys["revenue"] + 1_000_000})]}), cfg)
    assert [c["name"] for c in s["checks"] if not c["same"]] == ["매출"]


def test_future_reports_do_not_change_past_multiples(items, cfg):
    """나중에 나온 보고서를 지워도 그 전 날짜의 PER 은 그대로다(미래정보 없음)."""
    from qdata.financials import ttm_metrics

    d, cut = items[0], pd.Timestamp("2024-06-28")
    close = d.close[:cut]
    full, past = (multiples(close, ttm_metrics(f).assign(shares=1.0)) for f in (d.fin, d.fin[d.fin["disclosed_at"] < cut]))
    pd.testing.assert_frame_equal(full, past)


def test_kind_table_keeps_letters_in_codes():
    text = ("<table><tr><th>회사명</th><th>시장구분</th><th>종목코드</th><th>업종</th><th>결산월</th></tr>"
            "<tr><td>칼선</td><td>코넥스</td><td style='x'>0271H0</td><td>전구 및 조명장치 제조업</td><td>12월</td></tr>"
            "<tr><td>에이&amp;비</td><td>유가</td><td>5930</td><td>반도체 제조업</td><td>12월</td></tr></table>")
    df = parse_kind(text)
    assert df["code"].tolist() == ["0271H0", "005930"] and df["name"][1] == "에이&비"
    with pytest.raises(ValueError):
        parse_kind("<html>점검 중</html>")


def test_price_is_not_taken_before_korean_close():
    assert str(last_closed_day(datetime(2026, 12, 30, 15, 0, tzinfo=KST))) == "2026-12-29"
    assert str(last_closed_day(datetime(2026, 12, 30, 16, 5, tzinfo=KST))) == "2026-12-30"


def test_missing_key_leaves_reason_instead_of_crashing(monkeypatch, capsys):
    from qdata.config import MissingApiKeyError

    def boom(*_):
        raise MissingApiKeyError("DART_API_KEY 없음")

    monkeypatch.setattr("investsite.stocks_live.load_stocks", boom)
    out = cli.build_stocks(datetime(2026, 12, 30, tzinfo=KST))
    assert "DART_API_KEY" in out["error"]
    cli.print_stocks(out)


def test_small_chart_ends_at_the_price(payload):
    for x in payload["items"]:
        assert x["chart"]["close"][-1] == x["price"] and x["chart"]["days"][-1] == x["day"]
        assert len(x["chart"]["days"]) == len(set(x["chart"]["days"])) == len(x["chart"]["close"]) > 200


def test_page_contains_stock_screen(payload):
    page = build_html({"stocks": payload})
    assert "/*STOCK*/" not in page and "가나반도체" in page and Path(WEB / "stock.js").read_text(encoding="utf-8")[:60] in page
