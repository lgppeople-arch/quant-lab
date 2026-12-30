"""TAQ 계산 결과 → 화면이 읽는 데이터 묶음(JSON 으로 저장할 수 있는 dict).

성과 숫자는 taq 리포트를 만드는 make_context 의 결과를 그대로 옮긴다. 여기서 다시 계산하지 않는다.
"""

from __future__ import annotations

import pandas as pd
from taq.analysis import cost_bps
from taq.cli import make_context
from taq.config import version_params
from taq.data import MarketData
from taq.metrics import drawdown
from taq.signals import ASSETS, SIGNALS

from .record import live_result
from .signals import FORWARD_DAYS, STATES, after_event, signal_details, signal_sparks, trend_state

METRICS = ["CAGR", "변동성", "샤프", "소르티노", "MDD", "칼마", "연회전율", "평균 QQQ 비중"]


def _num(v) -> float | None:
    """자료가 없는 기간의 값은 NaN 대신 빈칸으로 넘긴다."""
    return None if pd.isna(v) else float(v)


def _records(df: pd.DataFrame) -> dict:
    return {str(i): {c: float(row[c]) for c in METRICS} for i, row in df.iterrows()}


def data_gaps(data: MarketData, signals: list[dict], results: list, start) -> list[str]:
    """성적 숫자를 그대로 믿으면 안 되는 자료 구멍. 성적표 맨 위에 보여 준다."""
    out = [f"{s['name']} 경고는 자료가 {s['late']}부터만 있어, 그 전 위기 때는 꺼진 채로 계산됐습니다." for s in signals if s["late"]]
    off = [s["name"] for s in signals if s.get("off")]
    if off:
        out.append(f"{', '.join(off)} 신호는 자료가 없어 전체 기간에서 빠져 있습니다.")
    pre = data.synthetic_mask["KOSPI_INV2X"]
    if pre.any() and data.prices["KOSPI_INV2X"][pre].nunique() == 1:  # 기초지수를 못 받으면 상장 전 가격이 한 값으로 멈춘다
        held = {r.name: int((r.weights["KOSPI_INV2X"][pre].loc[start:] > 0).sum()) for r in results}
        days = ", ".join(f"TAQ {n} {d}일" for n, d in held.items() if d)
        if days:
            out.append(f"코스피200 지수를 받지 못해 {pre[pre].index[-1]:%Y-%m-%d}까지의 코스피 인버스 수익률이 0으로 계산됐습니다. "
                       f"이 기간에 보유한 날: {days}. 그만큼 성적이 실제와 다를 수 있습니다.")
    return out


def signal_history(target: pd.DataFrame, diag: pd.DataFrame, taq: pd.Series, qqq: pd.Series, start) -> list[dict]:
    """목표 비중이 바뀔 때마다 한 줄. 체결 다음 날부터 다음 체결일까지의 QQQ 와 TAQ 수익률을 나란히 둔다."""
    idx = target.index
    changed = (target[ASSETS] - target[ASSETS].shift()).abs().max(axis=1) > 1e-9
    changed.iloc[0] = True
    pos = [i for i, c in enumerate(changed) if c]
    first = idx.get_loc(start)
    rows = []
    for k, i in enumerate(pos):
        nxt = pos[k + 1] if k + 1 < len(pos) else None
        a = max(i + 2, first)                                      # 수익이 시작되는 날
        b = min(nxt + 1, len(idx) - 1) if nxt is not None else len(idx) - 1  # 다음 신호가 체결되는 날까지
        if b < first or (a > b and nxt is not None):
            continue
        r_taq = float((1 + taq.iloc[a:b + 1]).prod() - 1) if a <= b else None
        r_qqq = float((1 + qqq.iloc[a:b + 1]).prod() - 1) if a <= b else None
        rows.append({
            "date": f"{idx[i]:%Y-%m-%d}",
            "from": None if i == 0 else round(float(target["QQQ"].iloc[i - 1]), 4),
            "to": round(float(target["QQQ"].iloc[i]), 4),
            "inverse": round(float(target[["PSQ", "KOSPI_INV2X"]].iloc[i].sum()), 4),
            "on": [s for s in SIGNALS if diag[s].iloc[i] > 0],
            "days": max(b - a + 1, 0), "taq": r_taq, "qqq": r_qqq, "open": nxt is None,
        })
    return rows


def build_payload(data: MarketData, cfg: dict, made_at: str, log: pd.DataFrame | None = None) -> dict:
    ctx = make_context(data, cfg)
    qqq, _, taq = ctx["results"]
    start, end = ctx["start"], ctx["end"]
    diag, target, close = taq.diag, taq.target, data.prices["QQQ"]
    state = trend_state(close)
    span = slice(start, None)
    stress = [{"name": n, "period": p, "rows": {r["전략"]: [_num(r["수익률"]), _num(r["MDD"])] for _, r in g.iterrows()}}
              for (n, p), g in ctx["stress"].groupby(["구간", "기간"], sort=False)]

    signals = signal_details(data, version_params(cfg, "improved"), diag)
    sparks = signal_sparks(data, version_params(cfg, "improved"))
    for s in signals:
        s["spark"] = sparks.get(s["key"])
        on = diag[s["key"]] > 0
        s["points"] = float(diag[s["key"]].iloc[-1]) * float(cfg["signal_weights"][s["key"]])
        s["after"] = after_event(close, on & ~on.shift(fill_value=False), start)  # 경고가 새로 켜진 날만 센다
        s["onDays"] = "".join("1" if v else "0" for v in on.loc[span])
        s["late"] = s["since"] if s["since"] > f"{start:%Y-%m-%d}" else ""  # 평가 시작보다 자료가 늦게 시작됨
        s["share"] = float(on.loc[span].mean())

    return {
        "sample": data.source == "synthetic", "source": data.source, "madeAt": made_at,
        "start": f"{start:%Y-%m-%d}", "end": f"{end:%Y-%m-%d}",
        "putcall": data.putcall is not None,
        "days": [f"{d:%Y-%m-%d}" for d in close.loc[span].index],
        "qqq": [round(float(v), 2) for v in close.loc[span]],
        "weight": [round(float(v), 2) for v in target["QQQ"].loc[span]],
        "score": [round(float(v), 2) for v in diag["score"].loc[span]],
        "inverse": round(float(target[["PSQ", "KOSPI_INV2X"]].iloc[-1].sum()), 4),
        "states": STATES, "state": [int(v) for v in state.loc[span]],
        "stateAfter": [after_event(close, state == i, start) for i in range(len(STATES))],
        "baseAfter": after_event(close, pd.Series(True, index=close.index), start),
        "forwardDays": FORWARD_DAYS,
        "weightMap": cfg["weight_map"], "signals": signals,
        "nav": {r.name: [round(float(v), 5) for v in (1 + r.returns.loc[span]).cumprod()] for r in ctx["results"]},
        "dd": {r.name: [round(float(v), 5) for v in drawdown(r.returns.loc[span])] for r in ctx["results"]},
        "summary": _records(ctx["summary"]), "stress": stress,
        "yearly": {str(y): {c: float(v) for c, v in row.items()} for y, row in ctx["yearly"].iterrows()},
        "walkForward": {"rows": _records(ctx["wf_summary"]), "combos": ctx["wf"].n_combos},
        "history": signal_history(target, diag, taq.returns, qqq.returns, start),
        "gaps": data_gaps(data, signals, ctx["results"], start),
        "live": None if log is None else live_result(data, log, cost_bps(cfg)),
        "assumptions": ctx["assumptions"],
    }
