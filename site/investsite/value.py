"""종목 가치평가 계산. 네트워크를 쓰지 않는 순수 계산만 둔다.

화면에서 할인율을 바꾸면 같은 식을 web/value.js 가 다시 계산한다. 두 결과가 같은지는 tests 가 확인한다.
"""

from __future__ import annotations

import pandas as pd

DCF_YEARS = 10
FADES = (0.8, 0.9, 1.0)     # RIM: 초과이익이 매년 얼마나 남는지(약세, 기준, 강세)
STEP = 0.05                 # DCF: 약세와 강세는 기준 성장률에서 ±5%p
GROWTH_RANGE = (0.0, 0.15)  # 과거 매출 성장률을 그대로 10년 이어 쓰지 않도록 0~15%로 자른다


def dcf_ev(fcf: float, g: float, r: float, gt: float) -> float:
    """EV = Σ FCF(1+g)^t/(1+r)^t (t=1..10) + 11년째부터의 가치. 설계안의 식과 같다."""
    q = (1 + g) / (1 + r)
    pv = sum(fcf * q**t for t in range(1, DCF_YEARS + 1))
    return pv + fcf * q**DCF_YEARS * (1 + gt) / (r - gt)


def implied_growth(ev: float, fcf: float, r: float, gt: float) -> float | None:
    """지금 기업가치가 맞으려면 현금흐름이 10년간 매년 몇 % 늘어야 하나. 구할 수 없으면 None."""
    if not (fcf > 0 and ev > 0 and r > gt):
        return None
    lo, hi = -0.9, 2.0
    if not dcf_ev(fcf, lo, r, gt) < ev < dcf_ev(fcf, hi, r, gt):
        return None
    for _ in range(80):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if dcf_ev(fcf, mid, r, gt) < ev else (lo, mid)
    return (lo + hi) / 2


def rim_value(bps: float, roe: float, r: float, fade: float) -> float:
    """주당가치 = 주당순자산 + 초과이익의 현재가치. 초과이익은 매년 fade 배로 줄어든다."""
    return bps + bps * (roe - r) / (1 + r - fade)


def unlevered_fcf(m: pd.Series, tax: float) -> float:
    """이자를 내기 전 잉여현금흐름 = 영업현금흐름 - 유형·무형자산 취득 + (낸 이자 - 받은 이자) × (1 - 세율)."""
    zero = lambda k: 0.0 if pd.isna(m[k]) else float(m[k])
    return float(m["cfo"] - m["capex"]) - zero("capex_intangible") + (zero("interest_paid") - zero("interest_received")) * (1 - tax)


def adjust_shares(shares: float, as_of: pd.Timestamp, splits: pd.Series) -> float:
    """Yahoo 과거 주가는 액면분할을 소급 반영한 값이라, 그 뒤의 분할만큼 옛 주식 수도 늘려 맞춘다."""
    later = splits if splits.empty else splits[splits.index > as_of]
    return float(shares * later.prod())


def multiples(close: pd.Series, ttm: pd.DataFrame) -> pd.DataFrame:
    """날마다의 PER, PBR. 각 날짜에는 그 전날까지 공시된 최신 보고서만 쓴다(공시 다음 날부터 반영)."""
    left = pd.DataFrame({"date": close.index, "close": close.values}).sort_values("date")
    right = ttm[["disclosed_at", "period_end", "net_income_parent", "equity_parent", "shares"]].sort_values(["disclosed_at", "period_end"])
    # 옛 보고서가 나중에 정정 공시돼도 이미 나온 더 새로운 보고서를 덮지 않게 한다
    right = right[right["period_end"] >= right["period_end"].cummax()]
    m = pd.merge_asof(left, right, left_on="date", right_on="disclosed_at", allow_exact_matches=False)
    cap = m["close"] * m["shares"]
    out = pd.DataFrame({"per": (cap / m["net_income_parent"]).values, "pbr": (cap / m["equity_parent"]).values}, index=close.index)
    return out.where(out > 0)


def band(series: pd.Series) -> dict | None:
    """과거 범위: 아래 10%, 가운데, 위 10% 지점. 적자로 배수가 튄 날에 끌려가지 않게 최저·최고 대신 쓴다."""
    s = series.dropna()
    if len(s) < 250:
        return None
    lo, mid, hi = (float(s.quantile(q)) for q in (0.1, 0.5, 0.9))
    return {"lo": lo, "mid": mid, "hi": hi, "days": len(s), "since": f"{s.index[0]:%Y-%m}"}


def cagr(first: float, last: float, years: float) -> float | None:
    return float((last / first) ** (1 / years) - 1) if first > 0 and last > 0 and years > 0 else None
