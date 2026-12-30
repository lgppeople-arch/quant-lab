"""성과 지표. 정의대로 계산한다."""

from __future__ import annotations

import numpy as np
import pandas as pd

PERIODS = 252


def drawdown(returns: pd.Series) -> pd.Series:
    eq = (1 + returns).cumprod()
    return eq / eq.cummax() - 1


def perf_metrics(r: pd.Series, rf: pd.Series | float = 0.0, turnover: pd.Series | None = None,
                 exposure: pd.Series | None = None) -> dict:
    """r: 일간 수익률. rf: 같은 날의 무위험수익률(SGOV 수익률). turnover: 일간 매매 비중 합."""
    r = r.dropna()
    n = len(r)
    if n < 2:
        return {}
    rf_s = rf.reindex(r.index).fillna(0.0) if isinstance(rf, pd.Series) else pd.Series(rf, index=r.index)
    eq = (1 + r).cumprod()
    cagr = eq.iloc[-1] ** (PERIODS / n) - 1
    excess = r - rf_s
    sd = excess.std(ddof=1)
    sharpe = excess.mean() / sd * np.sqrt(PERIODS) if sd > 0 else np.nan
    downside = np.minimum(excess, 0.0)  # 모든 날 포함, 양수 날은 0
    dd_dev = np.sqrt((downside**2).mean()) * np.sqrt(PERIODS)
    sortino = excess.mean() * PERIODS / dd_dev if dd_dev > 0 else np.nan
    mdd = float(drawdown(r).min())
    out = {
        "CAGR": cagr,
        "변동성": r.std(ddof=1) * np.sqrt(PERIODS),
        "샤프": sharpe,
        "소르티노": sortino,
        "MDD": mdd,
        "칼마": cagr / abs(mdd) if mdd < 0 else np.nan,
    }
    if turnover is not None:
        # 연간 회전율(편도): 매매한 비중 합의 절반을 1년 단위로
        out["연회전율"] = turnover.reindex(r.index).fillna(0).sum() / 2 / (n / PERIODS)
    if exposure is not None:
        out["평균 QQQ 비중"] = exposure.reindex(r.index).mean()
    out["일수"] = n
    return out


def period_stats(r: pd.Series, start, end) -> dict:
    s = r.loc[start:end].dropna()
    if s.empty:
        return {"수익률": np.nan, "MDD": np.nan}
    return {"수익률": (1 + s).prod() - 1, "MDD": float(drawdown(s).min())}
