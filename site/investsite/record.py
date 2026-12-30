"""실제 기록: update 를 돌린 날의 신호를 파일에 남기고, 그 뒤의 성과만 따로 계산한다.

백테스트는 언제든 다시 계산되지만 이 파일에 한 번 적힌 줄은 고치지 않는다.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pandas as pd
from taq.data import MarketData
from taq.engine import buy_and_hold, simulate
from taq.metrics import period_stats
from taq.signals import ASSETS

COLUMNS = ["date", "recorded_at", "score", *ASSETS]


def read_log(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame(columns=COLUMNS)
    log = pd.read_csv(path)
    if list(log.columns) != COLUMNS:
        raise ValueError(f"{path} 의 칸 이름이 다릅니다. 직접 고친 적이 있는지 확인해 주세요: {list(log.columns)}")
    return log


def append_signal(path: Path, target: pd.DataFrame, score: pd.Series, now: datetime) -> pd.DataFrame:
    """가장 최근 거래일의 신호를 한 줄 덧붙인다. 이미 적힌 날짜거나 더 오래된 날짜면 아무것도 하지 않는다."""
    log = read_log(path)
    day = f"{target.index[-1]:%Y-%m-%d}"
    if len(log) and day <= log["date"].max():
        return log
    row = {"date": day, "recorded_at": f"{now:%Y-%m-%d %H:%M}", "score": float(score.iloc[-1]),
           **{a: round(float(target[a].iloc[-1]), 6) for a in ASSETS}}
    log = pd.concat([log, pd.DataFrame([row])], ignore_index=True) if len(log) else pd.DataFrame([row])
    path.parent.mkdir(parents=True, exist_ok=True)
    log[COLUMNS].to_csv(path, index=False)
    return log


def live_result(data: MarketData, log: pd.DataFrame, cost_bps: float) -> dict | None:
    """기록된 비중대로 움직였을 때의 성과. 첫 신호가 체결된 다음 날부터 센다."""
    if log.empty:
        return None
    idx = data.prices.index
    target = log.assign(date=pd.to_datetime(log["date"])).set_index("date")[ASSETS].reindex(idx).ffill()
    out = {"since": log["date"].iloc[0], "signals": len(log), "days": 0}
    known = target["QQQ"].notna()
    first = idx.get_loc(known.idxmax()) + 2 if known.any() else len(idx)  # 신호일 → 다음 날 체결 → 그다음 날부터 수익
    if first >= len(idx):
        return out
    rows = {"taq": simulate(data, target, cost_bps, 1), "qqq": buy_and_hold(data)}
    out["days"] = len(idx) - first
    for k, r in rows.items():
        st = period_stats(r.returns, idx[first], idx[-1])
        out[k] = {"ret": float(st["수익률"]), "mdd": float(st["MDD"])}
    return out
