"""신호등 화면에 필요한 값: 신호별 현재 숫자와 기준, 추세 국면, 신호 뒤에 실제로 어떻게 됐는지."""

from __future__ import annotations

import numpy as np
import pandas as pd
from taq.data import MarketData, asof

STATES = ["상승 추세", "상승 둔화", "조정", "반등 시도"]
FORWARD_DAYS = 20
SPARK_DAYS = 252     # 신호 옆 작은 차트에 그릴 기간(거래일)


def trend_state(close: pd.Series, short: int = 20, long: int = 200) -> pd.Series:
    """200일선 위/아래와 20일선 위/아래로 나눈 네 국면(STATES 의 번호). 참고용이며 비중 계산에는 쓰지 않는다."""
    s = close.rolling(short, min_periods=short).mean()
    l = close.rolling(long, min_periods=long).mean()
    up_long, up_short = close >= l, close >= s
    out = pd.Series(np.select([up_long & up_short, up_long, ~up_short], [0, 1, 2], default=3), index=close.index)
    return out.where(l.notna())


def _last_macro_date(data: MarketData, name: str, end: pd.Timestamp) -> str:
    """end 까지 발표된 값 중 가장 최근 관측일."""
    m = data.macro[name]
    known = m[pd.to_datetime(m["release_date"]) <= end]
    return f"{pd.to_datetime(known['date']).max():%Y-%m-%d}" if len(known) else ""


def signal_details(data: MarketData, params: dict, diag: pd.DataFrame) -> list[dict]:
    """신호마다 이름, 지금 숫자와 기준선, 출처와 기준일. rows 는 [항목, 지금 값, 기준, 기준을 넘었나] 이고
    앞의 셋은 화면에 그대로 찍는 문장이다."""
    idx = data.prices.index
    end = idx[-1]
    close, vix = data.prices["QQQ"], data.vix
    ma, vp, rp, hp, lp, pp = (params[k] for k in ("ma", "vix", "rates", "hy", "liquidity", "putcall"))

    gap = close.iloc[-1] / close.rolling(ma["window"]).mean().iloc[-1] - 1
    q_hi = vix.rolling(vp["lookback"], min_periods=vp["lookback"] // 2).quantile(vp["q_high"]).iloc[-1]
    roc = vix.iloc[-1] / vix.iloc[-1 - vp["roc_window"]] - 1

    def change(name: str, lag: int) -> float:
        s = asof(data.macro[name], idx)
        return float(s.iloc[-1] - s.iloc[-1 - lag])

    real, infl = change("DFII10", rp["window"]) * 100, change("T10YIE", rp["window"]) * 100
    hy = change("BAA10Y", hp["window"]) * 100
    walcl = asof(data.macro["WALCL"], idx)
    assets = walcl.iloc[-1] / walcl.iloc[-1 - lp["window_weeks"] * 5] - 1
    day = f"{end:%Y-%m-%d}"

    out = [
        {"key": "vix", "name": "VIX", "asof": day, "source": "Yahoo Finance ^VIX",
         "help": "공포지수라고도 부르며, 미국 주식시장이 앞으로 한 달 동안 얼마나 흔들릴지 예상한 값입니다. 세 기준 중 하나라도 넘으면 경고입니다.",
         "rows": [["지금 VIX", f"{vix.iloc[-1]:.1f}", f"{vp['stress_floor']} 이상", vix.iloc[-1] >= vp["stress_floor"]],
                  [f"최근 1년 상위 {1 - vp['q_high']:.0%} 선", f"{vix.iloc[-1]:.1f}", f"{q_hi:.1f} 이상", vix.iloc[-1] >= q_hi],
                  [f"{vp['roc_window']}일 변화", f"{roc:+.0%}", f"{vp['roc_threshold']:+.0%} 이상", roc >= vp["roc_threshold"]]]},
        {"key": "ma", "name": "가격 추세", "asof": day, "source": "Yahoo Finance QQQ",
         "help": f"QQQ 종가가 최근 {ma['window']}일 평균보다 {ma['buffer']:.0%} 넘게 낮은 날이 {ma['consecutive']}일 이어지면 경고입니다.",
         "rows": [[f"{ma['window']}일 평균과의 차이", f"{gap:+.1%}", f"{-ma['buffer']:.0%} 아래로 {ma['consecutive']}일",
                   diag["ma"].iloc[-1] > 0]]},
        {"key": "rates", "name": "금리 급등", "asof": _last_macro_date(data, "DFII10", end), "source": "FRED DFII10, T10YIE",
         "help": "10년 금리를 실질금리와 기대인플레이션으로 나눠 봅니다. 실질금리 급등은 1점, 기대인플레이션 급등은 "
                 f"{rp['inflation_weight']}점입니다.",
         "rows": [[f"실질금리 {rp['window']}일 변화", f"{real:+.0f}bp", f"+{rp['real_bp']}bp 이상",
                   diag["rates_real"].iloc[-1] > 0],
                  [f"기대인플레이션 {rp['window']}일 변화", f"{infl:+.0f}bp", f"+{rp['inflation_bp']}bp 이상",
                   diag["rates_inflation"].iloc[-1] > 0]]},
        {"key": "hy", "name": "신용 스프레드", "asof": _last_macro_date(data, "BAA10Y", end),
         "source": "FRED BAA10Y",
         "help": "신용등급 Baa 회사가 10년 국채보다 얼마나 더 비싼 이자를 내는지입니다. 갑자기 벌어지면 돈이 위험을 피한다는 뜻입니다.",
         "rows": [[f"{hp['window']}일 변화", f"{hy:+.0f}bp", f"+{hp['change_bp']}bp 이상", diag["hy"].iloc[-1] > 0]]},
        {"key": "liquidity", "name": "연준 유동성", "asof": _last_macro_date(data, "WALCL", end), "source": "FRED WALCL",
         "help": "미국 중앙은행이 가진 자산 총액입니다. 줄어들면 시중에서 돈을 거둬들이는 중입니다.",
         "rows": [[f"{lp['window_weeks']}주 변화", f"{assets:+.1%}", "0% 아래",
                   diag["liquidity"].iloc[-1] > 0]]},
    ]
    pc = {"key": "putcall", "name": "풋/콜 비율", "asof": "", "source": "",
          "help": "하락에 거는 옵션이 상승에 거는 옵션보다 많은지 봅니다."}
    if data.putcall is None:
        out.append({**pc, "off": True, "rows": [], "help": pc["help"] + " 무료 공개 자료가 없어 계산에서 빠져 있습니다."})
    else:
        avg = data.putcall.iloc[-pp["window"]:].mean()
        out.append({**pc, "asof": day, "source": "직접 넣은 CSV",
                    "rows": [[f"{pp['window']}일 평균", f"{avg:.2f}", f"{pp['threshold']} 초과", diag["putcall"].iloc[-1] > 0]]})
    first = {"rates": "DFII10", "hy": "BAA10Y", "liquidity": "WALCL"}
    for s in out:
        m = first.get(s["key"])
        known = pd.to_datetime(data.macro[m]["release_date"]) if m else idx
        s["since"] = f"{known.min():%Y-%m-%d}"
        s["rows"] = [[*r[:3], bool(r[3])] for r in s["rows"]]
    return out


def signal_sparks(data: MarketData, params: dict) -> dict[str, dict]:
    """신호마다 최근 1년의 값과 경고 기준선. 마지막 값은 signal_details 의 첫 줄 숫자와 같다."""
    idx = data.prices.index
    close = data.prices["QQQ"]
    ma, vp, rp, hp, lp, pp = (params[k] for k in ("ma", "vix", "rates", "hy", "liquidity", "putcall"))
    macro = lambda name: asof(data.macro[name], idx)
    walcl = macro("WALCL")
    out = {
        "vix": (data.vix, vp["stress_floor"], "공포지수", "", 1),
        "ma": ((close / close.rolling(ma["window"]).mean() - 1) * 100, -ma["buffer"] * 100, f"{ma['window']}일 평균과의 차이", "%", 1),
        "rates": (macro("DFII10").diff(rp["window"]) * 100, rp["real_bp"], f"실질금리 {rp['window']}일 변화", "bp", 0),
        "hy": (macro("BAA10Y").diff(hp["window"]) * 100, hp["change_bp"], f"{hp['window']}일 변화", "bp", 0),
        "liquidity": ((walcl / walcl.shift(lp["window_weeks"] * 5) - 1) * 100, 0.0, f"{lp['window_weeks']}주 변화", "%", 1),
    }
    if data.putcall is not None:
        out["putcall"] = (data.putcall.rolling(pp["window"]).mean(), pp["threshold"], f"{pp['window']}일 평균", "", 2)
    sparks = {}
    for key, (s, limit, label, unit, digits) in out.items():
        s = s.dropna().iloc[-SPARK_DAYS:]
        sparks[key] = {"label": label, "unit": unit, "digits": digits, "limit": float(limit), "from": f"{s.index[0]:%Y-%m-%d}" if len(s) else "",
                       "values": [round(float(v), 3) for v in s]}
    return sparks


def after_event(close: pd.Series, days: pd.Series, start) -> dict:
    """days 가 True 인 날의 종가로 신호가 나면, 다음 거래일 종가부터 20거래일 동안 QQQ 가 얼마나 움직였나."""
    fwd = close.shift(-1 - FORWARD_DAYS) / close.shift(-1) - 1
    r = fwd[days.reindex(close.index).fillna(False).astype(bool)].loc[start:].dropna()
    if r.empty:
        return {"n": 0, "mean": None, "down": None}
    return {"n": len(r), "mean": float(r.mean()), "down": float((r < 0).mean())}
