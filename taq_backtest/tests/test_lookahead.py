"""미래정보 사용이 없는지 검증한다."""

import numpy as np
import pandas as pd
import pytest

from taq.config import version_params
from taq.data import asof
from taq.engine import simulate
from taq.signals import target_weights


@pytest.mark.parametrize("version", ["legacy", "improved"])
def test_truncation_gives_same_decision(market, cfg, version):
    """t 시점까지 알 수 있던 데이터만으로 다시 계산해도 t일 목표비중·점수가 같아야 한다."""
    params = version_params(cfg, version)
    full_w, full_d = target_weights(market, cfg, params)
    rng = np.random.default_rng(0)
    idx = market.prices.index
    for i in rng.choice(np.arange(300, len(idx) - 1), size=15, replace=False):
        t = idx[i]
        w, d = target_weights(market.truncate(t), cfg, params)
        np.testing.assert_allclose(w.loc[t].values, full_w.loc[t].values, err_msg=f"{version} {t:%Y-%m-%d}")
        assert d.loc[t, "score"] == pytest.approx(full_d.loc[t, "score"])


@pytest.mark.parametrize("version", ["legacy", "improved"])
def test_future_shock_does_not_change_past(market, cfg, version):
    """t 이후 가격·매크로를 크게 바꿔도 t 이전 결정은 그대로여야 한다."""
    params = version_params(cfg, version)
    t = pd.Timestamp("2015-06-30")
    base_w, _ = target_weights(market, cfg, params)
    shocked = market.truncate(market.prices.index[-1])
    shocked.prices = market.prices.copy()
    shocked.prices.loc[shocked.prices.index > t, "QQQ"] *= 0.3
    shocked.vix = market.vix.copy()
    shocked.vix[shocked.vix.index > t] = 80.0
    shocked.macro = {k: v.copy() for k, v in market.macro.items()}
    m = shocked.macro["DFII10"]
    m.loc[m["date"] > t, "value"] += 3.0
    new_w, _ = target_weights(shocked, cfg, params)
    pd.testing.assert_frame_equal(base_w.loc[:t], new_w.loc[:t])
    assert not base_w.loc[t:].equals(new_w.loc[t:])  # 충격 이후에는 실제로 바뀐다


def test_macro_used_only_after_release():
    idx = pd.bdate_range("2024-01-01", "2024-01-12")
    macro = pd.DataFrame({"date": pd.to_datetime(["2024-01-03"]), "value": [5.0],
                          "release_date": pd.to_datetime(["2024-01-08"])})
    s = asof(macro, idx)
    assert s.loc[:"2024-01-05"].isna().all()   # 관측일(1/3)엔 아직 모름
    assert (s.loc["2024-01-08":] == 5.0).all()  # 발표일부터 사용


def test_execution_is_next_day(market):
    """t일 목표 변경 → t+1일 종가 체결 → t+2일 수익부터 반영."""
    idx = market.prices.index[:40]
    m = market.truncate(idx[-1])
    target = pd.DataFrame(0.0, index=idx, columns=["QQQ", "PSQ", "SGOV", "KOSPI_INV2X"])
    target["SGOV"] = 1.0
    target.loc[idx[20]:, ["QQQ", "SGOV"]] = [1.0, 0.0]
    res = simulate(m, target, cost_bps=0.0, lag=1)
    assert res.weights["QQQ"].iloc[21] == 0.0      # t+1: 아직 SGOV 보유(그날 종가에 매매)
    assert res.weights["QQQ"].iloc[22] == pytest.approx(1.0)
    assert res.turnover.iloc[21] == pytest.approx(2.0, abs=1e-6)
