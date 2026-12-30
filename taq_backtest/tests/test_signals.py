import numpy as np
import pandas as pd
import pytest

from taq.data import MarketData
from taq.signals import inverse_state, ma_flag, qqq_weight, rates_flags, vix_flag


def test_ma_consecutive_and_buffer():
    sma_window = 3
    close = pd.Series([10, 10, 10, 9.95, 9.95, 9.5, 9.5, 9.5, 11], dtype=float)
    legacy = ma_flag(close, sma_window, consecutive=1, buffer=0.0)
    assert legacy.iloc[3] == 1.0  # 하루만 살짝 이탈해도 경고
    improved = ma_flag(close, sma_window, consecutive=2, buffer=0.01)
    assert improved.iloc[3] == 0.0  # -0.5% 이탈은 버퍼 안
    assert improved.iloc[5] == 0.0 and improved.iloc[6] == 1.0  # 2일 연속부터
    assert improved.iloc[8] == 0.0


def test_adaptive_vix_catches_slow_bear_fixed_does_not():
    # 1년간 13 근처 → 이후 천천히 22 까지 상승(느린 약세장)
    calm = 13 + np.random.default_rng(1).normal(0, 0.5, 300)
    slow = np.linspace(14, 22, 120)
    vix = pd.Series(np.concatenate([calm, slow]))
    fixed = vix_flag(vix, {"mode": "fixed", "complacency": 12, "stress": 25})
    adaptive = vix_flag(vix, {"mode": "adaptive", "lookback": 252, "q_high": 0.8, "q_low": None,
                              "roc_window": 10, "roc_threshold": 0.3, "stress_floor": 25})
    assert fixed.iloc[300:].sum() == 0
    assert adaptive.iloc[320:].mean() > 0.9


def test_stress_floor_keeps_warning_in_long_crisis():
    # VIX 가 1년 넘게 40 근처에 머무는 장기 위기: 분위수 기준만 쓰면 기준선이 따라 올라가 경고가 꺼진다
    rng = np.random.default_rng(2)
    vix = pd.Series(np.concatenate([15 + rng.normal(0, 0.5, 260), 40 + rng.normal(0, 2, 400)]))
    base = {"mode": "adaptive", "lookback": 252, "q_high": 0.8, "q_low": None, "roc_window": 10, "roc_threshold": 0.3}
    only_q = vix_flag(vix, {**base, "stress_floor": None})
    with_floor = vix_flag(vix, {**base, "stress_floor": 25})
    assert only_q.iloc[560:].mean() < 0.5
    assert with_floor.iloc[260:].mean() == 1.0


def test_score_to_weight_mapping(cfg):
    sc = pd.Series([0, 0.5, 1, 2.5, 3.99, 4, 6])
    w = qqq_weight(sc, cfg["weight_map"])
    assert w.tolist() == [1.0, 1.0, 0.8, 0.6, 0.4, 0.2, 0.2]


def test_inverse_exit_rules():
    rules = {"mode": "rules", "max_hold_days": 3, "stop_loss": 0.05}
    # 신호 소멸
    sc = pd.Series([5, 5, 2, 2])
    st = inverse_state(sc, pd.Series(0.0, index=sc.index), 4, rules)
    assert st["active"].tolist() == [True, True, False, False]
    # 최대 보유기간 후 청산, 신호가 꺼졌다 켜져야 재진입
    sc = pd.Series([5, 5, 5, 5, 5, 5, 1, 5])
    st = inverse_state(sc, pd.Series(0.0, index=sc.index), 4, rules)
    assert st["active"].tolist() == [True, True, True, False, False, False, False, True]
    assert st["event"].iloc[3] == "max_hold"
    # 손절
    sc = pd.Series([5, 5, 5, 5])
    st = inverse_state(sc, pd.Series([0.0, -0.03, -0.03, 0.0]), 4, rules)
    assert st["event"].iloc[2] == "stop_loss" and not st["active"].iloc[2]
    # 기존: 점수가 0 이 될 때까지 보유
    st = inverse_state(pd.Series([5, 2, 1, 0, 0]), pd.Series(0.0, index=range(5)), 4, {"mode": "none"})
    assert st["active"].tolist() == [True, True, True, False, False]


def _rates_data(real_change, infl_change):
    idx = pd.bdate_range("2024-01-01", periods=60)
    def mk(vals):
        return pd.DataFrame({"date": idx, "value": vals, "release_date": idx})
    real = np.r_[np.zeros(30), np.full(30, real_change)] + 1.0
    infl = np.r_[np.zeros(30), np.full(30, infl_change)] + 2.0
    macro = {"DFII10": mk(real), "T10YIE": mk(infl), "DGS10": mk(real + infl)}
    return MarketData(prices=pd.DataFrame(index=idx), vix=None, putcall=None, macro=macro), idx


@pytest.mark.parametrize("real,infl,exp_nominal,exp_decomp", [
    (0.5, 0.0, 1.0, 1.0),    # 실질금리 50bp 급등 → 둘 다 경고
    (0.0, 0.6, 1.0, 0.5),    # 기대인플레 60bp → 기존은 경고 1, 보완은 0.5
    (0.3, 0.3, 1.0, 0.0),    # 각각 30bp: 합은 60bp 지만 원인별로는 기준 미달
])
def test_rate_decomposition(real, infl, exp_nominal, exp_decomp):
    data, idx = _rates_data(real, infl)
    nominal = rates_flags(data, idx, {"mode": "nominal", "window": 20, "nominal_bp": 50})
    decomp = rates_flags(data, idx, {"mode": "decomposed", "window": 20, "real_bp": 40, "inflation_bp": 50,
                                     "inflation_weight": 0.5})
    assert nominal["flag"].iloc[35] == exp_nominal
    assert decomp["flag"].iloc[35] == exp_decomp


def test_credit_spread_flag_catches_exact_threshold(small_market):
    """1.70 → 1.95 는 정확히 +25bp. 소수 오차로 놓치면 안 된다."""
    from taq.signals import hy_flag

    idx = small_market.prices.index[:41]
    m = small_market.truncate(idx[-1])
    m.macro["BAA10Y"] = pd.DataFrame({"date": idx, "value": [1.70] * 20 + [1.95] * 21, "release_date": idx})
    flag = hy_flag(m, idx, {"window": 20, "change_bp": 25})
    assert flag.iloc[20:40].eq(1).all() and flag.iloc[:20].eq(0).all() and flag.iloc[40] == 0
