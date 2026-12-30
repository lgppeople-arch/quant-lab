"""신호 계산: FRONT-3(시장 내부) + BACK-3(매크로) → 경고 점수 → 목표 비중.

모든 계산은 t일 종가까지(매크로는 t일까지 '발표된' 값)만 쓴다.
신호 결과(목표 비중)는 엔진이 execution_lag_days 뒤에 체결한다.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .data import MarketData, asof, usd_returns

SIGNALS = ["ma", "putcall", "vix", "rates", "hy", "liquidity"]
ASSETS = ["QQQ", "PSQ", "SGOV", "KOSPI_INV2X"]


# ------------------------------------------------------------------ FRONT-3
def ma_flag(close: pd.Series, window: int, consecutive: int, buffer: float) -> pd.Series:
    """종가가 이동평균 × (1-버퍼) 아래에 N일 연속 있으면 1."""
    sma = close.rolling(window, min_periods=window).mean()
    below = (close < sma * (1 - buffer)) & sma.notna()
    run = below.astype(int).groupby((~below).cumsum()).cumsum()
    return (run >= consecutive).astype(float)


def vix_flag(vix: pd.Series, p: dict) -> pd.Series:
    if p["mode"] == "fixed":
        # 기존: 고정 기준값. VIX ≤ 12 (과열) 또는 ≥ 25 (공포)
        flag = (vix <= p["complacency"]) | (vix >= p["stress"])
    elif p["mode"] == "adaptive":
        # 보완: 과거 1년 분포의 분위수 + 단기 급등률
        lb = p["lookback"]
        hi = vix.rolling(lb, min_periods=lb // 2).quantile(p["q_high"])
        roc = vix / vix.shift(p["roc_window"]) - 1
        flag = (vix >= hi) | (roc >= p["roc_threshold"])
        # 절대 하한: 위기가 길어지면 1년 분위수 기준선도 같이 올라가 경고가 꺼지는 것을 막는다
        if p.get("stress_floor") is not None:
            flag = flag | (vix >= p["stress_floor"])
        # 과열(낮은 VIX) 경고는 선택 사항. q_low 가 없으면 쓰지 않는다
        if p.get("q_low") is not None:
            lo = vix.rolling(lb, min_periods=lb // 2).quantile(p["q_low"])
            flag = flag | (vix <= lo)
    else:
        raise ValueError(f"알 수 없는 VIX 모드: {p['mode']}")
    return flag.fillna(False).astype(float)


def putcall_flag(putcall: pd.Series | None, index: pd.DatetimeIndex, p: dict) -> pd.Series:
    if putcall is None:  # 자료 없음 → 신호 끔
        return pd.Series(0.0, index=index)
    avg = putcall.rolling(p["window"], min_periods=p["window"]).mean()
    return (avg > p["threshold"]).astype(float)


# ------------------------------------------------------------------ BACK-3
def _change_bp(s: pd.Series, window: int) -> pd.Series:
    return (s - s.shift(window)) * 100  # %p → bp


def rates_flags(data: MarketData, index: pd.DatetimeIndex, p: dict) -> pd.DataFrame:
    """금리 급등 경고. decomposed 모드에서는 실질금리·기대인플레를 따로 판단한다."""
    w = p["window"]
    nominal = _change_bp(asof(data.macro["DGS10"], index), w)
    real = _change_bp(asof(data.macro["DFII10"], index), w)
    infl = _change_bp(asof(data.macro["T10YIE"], index), w)
    out = pd.DataFrame({"nominal_bp": nominal, "real_bp": real, "inflation_bp": infl}, index=index)
    if p["mode"] == "nominal":
        out["flag"] = (nominal >= p["nominal_bp"]).astype(float)
        out["real_flag"] = np.nan
        out["inflation_flag"] = np.nan
    elif p["mode"] == "decomposed":
        out["real_flag"] = (real >= p["real_bp"]).astype(float)
        out["inflation_flag"] = (infl >= p["inflation_bp"]).astype(float) * p["inflation_weight"]
        out["flag"] = out[["real_flag", "inflation_flag"]].max(axis=1)
    else:
        raise ValueError(f"알 수 없는 금리 모드: {p['mode']}")
    return out


def hy_flag(data: MarketData, index: pd.DatetimeIndex, p: dict) -> pd.Series:
    """신용 스프레드 급등. 하이일드(BAMLH0A0HYM2)는 FRED 가 최근 3년치만 줘서 1990년 이전부터 있는 BAA10Y 를 쓴다."""
    spread = asof(data.macro["BAA10Y"], index)
    # round: 1.95-1.70 이 24.999…bp 로 계산돼 기준에 딱 걸린 날을 놓치는 것을 막는다
    return (_change_bp(spread, p["window"]).round(6) >= p["change_bp"]).astype(float)


def liquidity_flag(data: MarketData, index: pd.DatetimeIndex, p: dict) -> pd.Series:
    """연준 총자산이 window_weeks 주 전보다 줄었으면 1 (발표된 값 기준)."""
    walcl = asof(data.macro["WALCL"], index)
    lag = p["window_weeks"] * 5
    return ((walcl - walcl.shift(lag)) < 0).astype(float)


# ------------------------------------------------------------------ 점수 → 비중
def compute_signals(data: MarketData, params: dict) -> pd.DataFrame:
    idx = data.prices.index
    rates = rates_flags(data, idx, params["rates"])
    return pd.DataFrame(
        {
            "ma": ma_flag(data.prices["QQQ"], **params["ma"]),
            "putcall": putcall_flag(data.putcall, idx, params["putcall"]),
            "vix": vix_flag(data.vix, params["vix"]),
            "rates": rates["flag"],
            "hy": hy_flag(data, idx, params["hy"]),
            "liquidity": liquidity_flag(data, idx, params["liquidity"]),
            "rates_real": rates["real_flag"],
            "rates_inflation": rates["inflation_flag"],
        },
        index=idx,
    )


def score(signals: pd.DataFrame, weights: dict) -> pd.Series:
    return sum(signals[k].fillna(0.0) * float(weights.get(k, 1.0)) for k in SIGNALS)


def qqq_weight(sc: pd.Series, weight_map: list[dict]) -> pd.Series:
    bounds = sorted(weight_map, key=lambda r: r["max_score"])
    out = pd.Series(bounds[-1]["qqq"], index=sc.index, dtype=float)
    for row in reversed(bounds):
        out[sc < row["max_score"]] = row["qqq"]
    return out


def inverse_state(sc: pd.Series, sleeve_ret: pd.Series, trigger: float, exit_cfg: dict) -> pd.DataFrame:
    """인버스(Short-Satellite) 보유 여부를 날짜 순서대로 결정한다. 모두 t일 종가까지의 정보만 쓴다.

    none : score ≥ trigger 면 진입, score 가 0 이 될 때까지 계속 보유(청산 규칙 없음)
    rules: 신호 소멸(score < trigger) / 최대 보유일 / 손절(진입 후 누적 -stop_loss) 중 먼저 오는 것
           보유일·손절로 나간 뒤에는 신호가 한 번 꺼졌다 다시 켜져야 재진입
    """
    mode = exit_cfg["mode"]
    n = len(sc)
    active = np.zeros(n, dtype=bool)
    reason = np.array([""] * n, dtype=object)
    holding, armed, days, value = False, True, 0, 1.0
    s = sc.to_numpy()
    r = sleeve_ret.reindex(sc.index).fillna(0.0).to_numpy()
    for i in range(n):
        if holding:
            days += 1
            value *= 1 + r[i]
            if mode == "none":
                if s[i] <= 1e-12:
                    holding, reason[i] = False, "signal_off"
            else:
                if s[i] < trigger:
                    holding, reason[i] = False, "signal_off"
                elif days >= exit_cfg["max_hold_days"]:
                    holding, armed, reason[i] = False, False, "max_hold"
                elif value - 1 <= -exit_cfg["stop_loss"]:
                    holding, armed, reason[i] = False, False, "stop_loss"
        else:
            if s[i] < trigger:
                armed = True
            elif armed:
                holding, days, value, reason[i] = True, 0, 1.0, "enter"
        active[i] = holding
    return pd.DataFrame({"active": active, "event": reason}, index=sc.index)


def target_weights(data: MarketData, cfg: dict, params: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    """목표 비중(t일 종가 기준 결정)과 진단표(신호·점수·인버스 상태)를 돌려준다."""
    sig = compute_signals(data, params)
    sc = score(sig, cfg["signal_weights"])
    w_qqq = qqq_weight(sc, cfg["weight_map"])
    ss = cfg["short_satellite"]
    rets, _, _ = usd_returns(data.prices)
    gross = ss["psq"] + ss["kospi_inv2x"]
    sleeve = (rets["PSQ"] * ss["psq"] + rets["KOSPI_INV2X"] * ss["kospi_inv2x"]) / gross if gross else rets["PSQ"] * 0
    inv = inverse_state(sc, sleeve, ss["trigger_score"], params["inverse_exit"])
    on = inv["active"].astype(float)
    w = pd.DataFrame(
        {"QQQ": w_qqq, "PSQ": on * ss["psq"], "KOSPI_INV2X": on * ss["kospi_inv2x"]}, index=sc.index
    )
    over = (w.sum(axis=1) - 1).clip(lower=0)
    w["QQQ"] = w["QQQ"] - over  # 합이 1 을 넘으면 QQQ 에서 줄인다
    w["SGOV"] = 1 - w[["QQQ", "PSQ", "KOSPI_INV2X"]].sum(axis=1)
    diag = sig.assign(score=sc, inverse_active=inv["active"], inverse_event=inv["event"])
    return w[ASSETS], diag
