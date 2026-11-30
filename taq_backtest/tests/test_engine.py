import numpy as np
import pandas as pd
import pytest

from taq.data import splice, synthesize_leveraged, usd_returns
from taq.engine import simulate
from taq.metrics import drawdown, perf_metrics


def test_inverse_daily_rebalancing_decay():
    # 기초자산이 +10%, -9.09% 를 반복 → 제자리. 인버스(일일 -1배)는 손실
    r = pd.Series([0.10, -1 / 11] * 50)
    under = (1 + r).prod() - 1
    inv = (1 + synthesize_leveraged(r, -1.0, 0.0)).prod() - 1
    assert under == pytest.approx(0.0, abs=1e-9)
    assert inv < -0.3
    fee = (1 + synthesize_leveraged(pd.Series([0.0] * 252), -1.0, 0.01)).prod() - 1
    assert fee == pytest.approx(-0.01, abs=1e-3)


def test_splice_prelisting():
    idx = pd.bdate_range("2020-01-01", periods=10)
    syn = pd.Series(0.01, index=idx)
    actual = pd.Series([np.nan] * 5 + [100, 101, 102, 103, 104], index=idx, dtype=float)
    price, is_syn = splice(actual, syn, "2020-01-08")
    assert price.iloc[5:].tolist() == actual.iloc[5:].tolist()
    assert price.iloc[4] == pytest.approx(100 / 1.01)
    assert price.iloc[0] == pytest.approx(100 / 1.01**5)
    assert is_syn.tolist() == [True] * 5 + [False] * 5


def test_fx_split_of_kospi_inverse():
    idx = pd.bdate_range("2024-01-01", periods=3)
    prices = pd.DataFrame({"QQQ": 1.0, "PSQ": 1.0, "SGOV": 1.0, "KOSPI_INV2X": [100, 110, 110],
                           "USDKRW": [1000, 1000, 1100]}, index=idx)
    rets, local, fx = usd_returns(prices)
    assert rets["KOSPI_INV2X"].iloc[1] == pytest.approx(0.10)       # 원화 +10%, 환율 그대로
    assert rets["KOSPI_INV2X"].iloc[2] == pytest.approx(1000 / 1100 - 1)  # 원화 가격 그대로, 원화 약세
    assert fx.iloc[2] == pytest.approx(1000 / 1100 - 1)


def test_costs_and_drift(small_market):
    idx = small_market.prices.index
    tgt = pd.DataFrame({"QQQ": 0.5, "PSQ": 0.0, "SGOV": 0.5, "KOSPI_INV2X": 0.0}, index=idx)
    res = simulate(small_market, tgt, cost_bps=10, lag=1)
    assert (res.turnover > 0).sum() == 1             # 목표가 안 바뀌면 한 번만 매매
    assert res.cost.sum() == pytest.approx(1.0 * 10 / 1e4)
    assert res.weights["QQQ"].iloc[-1] != pytest.approx(0.5)  # 사이에는 비중이 흘러감
    np.testing.assert_allclose(res.weights.iloc[5:].sum(axis=1), 1.0)


def test_metrics_definitions():
    r = pd.Series([0.01] * 252)
    m = perf_metrics(r)
    assert m["CAGR"] == pytest.approx(1.01**252 - 1)
    assert np.isnan(m["샤프"]) and m["MDD"] == 0
    r2 = pd.Series([0.1, -0.5, 0.2, 0.1])
    assert drawdown(r2).min() == pytest.approx(-0.5)
    r3 = pd.Series([0.02, -0.01, 0.0, -0.02])
    m3 = perf_metrics(r3)
    down = np.sqrt(((np.minimum(r3, 0)) ** 2).mean()) * np.sqrt(252)
    assert m3["소르티노"] == pytest.approx(r3.mean() * 252 / down)
    assert m3["샤프"] == pytest.approx(r3.mean() / r3.std(ddof=1) * np.sqrt(252))
