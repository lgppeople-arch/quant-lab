"""포트폴리오 시뮬레이션.

- t일 목표 비중은 execution_lag_days(기본 1) 뒤 종가에 체결 → 그 다음 날 수익부터 반영
- 목표가 바뀐 날에만 매매하고, 그 사이에는 비중이 가격 변화에 따라 흘러간다(drift)
- 비용 = 회전율(매매한 비중 합) × (수수료 + 슬리피지) bp
- 코스피 인버스는 원화 자산: 원화 수익과 환율 효과를 나눠 기록한다
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .data import MarketData, usd_returns
from .signals import ASSETS


@dataclass
class BacktestResult:
    name: str
    returns: pd.Series          # 비용 차감 후 일간 수익률(달러)
    weights: pd.DataFrame       # 그날 수익을 낸 보유 비중(장 시작 기준)
    turnover: pd.Series         # 그날 매매한 비중 합(편도 합계)
    cost: pd.Series
    contrib: pd.DataFrame       # 자산별 기여(+ KOSPI 원화/환율 분해)
    target: pd.DataFrame | None = None
    diag: pd.DataFrame | None = None

    @property
    def equity(self) -> pd.Series:
        return (1 + self.returns).cumprod()


def simulate(data: MarketData, target: pd.DataFrame, cost_bps: float, lag: int = 1, name: str = "") -> BacktestResult:
    rets, kr_local, fx = usd_returns(data.prices)
    rets = rets[ASSETS]
    tgt = target[ASSETS].shift(lag)  # t일 결정 → t+lag 일 종가 체결
    R = rets.to_numpy()
    T = tgt.to_numpy()
    n, k = R.shape
    w = np.zeros(k)
    held = np.zeros((n, k))
    port = np.zeros(n)
    turn = np.zeros(n)
    cost = np.zeros(n)
    prev_t = None
    for i in range(n):
        held[i] = w
        gross = float(w @ R[i])
        port[i] = gross
        if 1 + gross != 0:
            w = w * (1 + R[i]) / (1 + gross)
        t_i = T[i]
        if not np.isnan(t_i).any() and (prev_t is None or not np.allclose(t_i, prev_t)):
            turn[i] = float(np.abs(t_i - w).sum())
            cost[i] = turn[i] * cost_bps / 1e4
            w = t_i.copy()
            prev_t = t_i
        port[i] -= cost[i]
    idx = rets.index
    weights = pd.DataFrame(held, index=idx, columns=ASSETS)
    contrib = weights * rets
    contrib["KOSPI_local"] = weights["KOSPI_INV2X"] * kr_local
    contrib["KOSPI_fx"] = contrib["KOSPI_INV2X"] - contrib["KOSPI_local"]
    return BacktestResult(
        name=name, returns=pd.Series(port, index=idx), weights=weights,
        turnover=pd.Series(turn, index=idx), cost=pd.Series(cost, index=idx), contrib=contrib, target=target,
    )


def buy_and_hold(data: MarketData, asset: str = "QQQ", name: str = "QQQ 보유") -> BacktestResult:
    target = pd.DataFrame(0.0, index=data.prices.index, columns=ASSETS)
    target[asset] = 1.0
    return simulate(data, target, cost_bps=0.0, lag=0, name=name)
