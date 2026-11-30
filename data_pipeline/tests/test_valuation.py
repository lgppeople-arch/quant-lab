import math

import pandas as pd
import pytest

from qdata import cli, sample
from qdata.dcf import DCFInputs, run_dcf, sensitivity
from qdata.financials import annual_metrics
from qdata.relative import band, ev_ebitda_series
from qdata.valuation import value_company


def simple_inputs(**kw):
    base = dict(revenue=100.0, revenue_growth=0.0, ebit_margin=0.2, tax_rate=0.0, capex_pct=0.05,
                da_pct=0.05, nwc_pct=0.0, wacc=0.10, terminal_growth=0.0, net_debt=50.0, shares=10.0)
    return DCFInputs(**{**base, **kw})


def test_dcf_matches_hand_calculation():
    # FCFF 가 매년 20 으로 일정, g=0 → EV = 20 / 0.10 = 200 (영구연금)
    r = run_dcf(simple_inputs())
    assert r.projection["FCFF"].tolist() == pytest.approx([20.0] * 5)
    assert r.enterprise_value == pytest.approx(200.0)
    assert r.equity_value == pytest.approx(150.0)
    assert r.per_share == pytest.approx(15.0)


def test_dcf_with_growth_and_working_capital():
    inp = simple_inputs(revenue_growth=0.10, nwc_pct=0.10, tax_rate=0.25, years=1)
    r = run_dcf(inp)
    rev = 110.0
    fcff = rev * 0.2 * 0.75 + rev * 0.05 - rev * 0.05 - (rev * 0.1 - 100 * 0.1)
    assert r.projection["FCFF"].iloc[0] == pytest.approx(fcff)
    tv = fcff / 0.10
    assert r.enterprise_value == pytest.approx((fcff + tv) / 1.10)


def test_dcf_rejects_wacc_below_growth():
    with pytest.raises(ValueError):
        run_dcf(simple_inputs(wacc=0.02, terminal_growth=0.03))


def test_sensitivity_table():
    t = sensitivity(simple_inputs(terminal_growth=0.01), waccs=[0.01, 0.08, 0.10, 0.12], growths=[0.0, 0.01, 0.02])
    assert t.shape == (4, 3)
    assert math.isnan(t.loc[0.01, 0.01])            # WACC ≤ g
    assert t.loc[0.08, 0.01] > t.loc[0.10, 0.01] > t.loc[0.12, 0.01]  # WACC↑ → 가치↓
    assert t.loc[0.10, 0.02] > t.loc[0.10, 0.0]      # g↑ → 가치↑


def test_band_position():
    b = band(pd.Series([10, 20, 30, -5, None, 15.0]))
    assert (b["최저"], b["중앙"], b["최고"], b["현재"]) == (10, 17.5, 30, 15)
    assert b["밴드위치"] == pytest.approx(0.25)
    assert b["백분위"] == pytest.approx(0.5)


def test_annual_metrics_from_sample():
    m = annual_metrics(sample.financials())
    assert list(m.index) == [2020, 2021, 2022, 2023, 2024]
    last = m.loc[2024]
    assert last["revenue"] == round(1e12 * 1.06**4)
    assert last["capex"] > 0                       # 현금유출 부호 → 양수 Capex
    assert last["debt"] == 30e9 + 10e9 + 50e9 + 50e9  # 단기+유동성+장기+사채
    assert last["net_debt"] == pytest.approx(last["debt"] - last["cash"])
    assert last["ebitda"] == pytest.approx(last["operating_income"] + last["da"])


def test_ev_ebitda_uses_only_disclosed_financials():
    m = annual_metrics(sample.financials())
    daily = sample.daily()
    ev = ev_ebitda_series(daily, m)
    before = pd.Timestamp("2025-03-13")   # FY2024 공시 전날 → FY2023 값 사용
    after = pd.Timestamp("2025-03-14")
    cap_b = daily.set_index("date").loc[before, "market_cap"]
    assert ev.loc[before] == pytest.approx((cap_b + m.loc[2023, "net_debt"]) / m.loc[2023, "ebitda"])
    cap_a = daily.set_index("date").loc[after, "market_cap"]
    assert ev.loc[after] == pytest.approx((cap_a + m.loc[2024, "net_debt"]) / m.loc[2024, "ebitda"])


def test_value_company_as_of_ignores_future_filing():
    rep = value_company("999999", sample=True, as_of="2025-03-13")
    assert rep.history.index.max() == 2023
    rep2 = value_company("999999", sample=True)
    assert rep2.history.index.max() == 2024


def test_cli_prints_summary(capsys):
    assert cli.main(["value", "--sample", "--wacc", "0.09", "--g", "0.015"]) == 0
    out = capsys.readouterr().out
    for word in ["DCF 가정", "추정 현금흐름", "주당가치", "민감도", "PER", "EV/EBITDA", "합성 샘플"]:
        assert word in out
    assert "9.0%" in out and "사용자 지정" in out
