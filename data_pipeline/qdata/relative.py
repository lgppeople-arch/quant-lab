"""상대가치: PER·PBR·EV/EBITDA 의 과거 밴드(최저·중앙·최고) 대비 현재 위치."""

from __future__ import annotations

import pandas as pd

METRIC_NAMES = {"per": "PER", "pbr": "PBR", "ev_ebitda": "EV/EBITDA"}


def ev_ebitda_series(daily: pd.DataFrame, metrics: pd.DataFrame) -> pd.Series:
    """일별 EV/EBITDA. 각 날짜에는 그날까지 '공시된' 최신 재무만 쓴다(미래정보 차단).

    daily: date, market_cap 컬럼
    metrics: financials.annual_metrics() 결과 (disclosed_at, net_debt, ebitda)
    """
    left = daily[["date", "market_cap"]].dropna().sort_values("date")
    right = (
        metrics.reset_index()[["disclosed_at", "net_debt", "ebitda"]]
        .dropna(subset=["disclosed_at"])
        .sort_values("disclosed_at")
    )
    merged = pd.merge_asof(left, right, left_on="date", right_on="disclosed_at", direction="backward")
    ev = merged["market_cap"] + merged["net_debt"]
    ratio = ev / merged["ebitda"]
    ratio[(merged["ebitda"] <= 0) | (ratio <= 0)] = float("nan")
    return pd.Series(ratio.values, index=pd.DatetimeIndex(merged["date"]), name="ev_ebitda")


def band(series: pd.Series, current: float | None = None) -> dict:
    """양수 값만으로 밴드를 계산한다(적자 PER 등 제외)."""
    s = series.dropna()
    s = s[s > 0]
    if s.empty:
        return {"최저": float("nan"), "중앙": float("nan"), "최고": float("nan"), "현재": float("nan"),
                "백분위": float("nan"), "밴드위치": float("nan"), "관측수": 0}
    cur = float(s.iloc[-1]) if current is None else float(current)
    lo, mid, hi = float(s.min()), float(s.median()), float(s.max())
    return {
        "최저": lo, "중앙": mid, "최고": hi, "현재": cur,
        "백분위": float((s <= cur).mean()),  # 과거 중 현재 이하였던 날의 비율
        "밴드위치": (cur - lo) / (hi - lo) if hi > lo else float("nan"),  # 0=최저, 1=최고
        "관측수": len(s),
    }


def band_table(df: pd.DataFrame, columns=("per", "pbr", "ev_ebitda"), years: int = 5,
               as_of: str | pd.Timestamp | None = None) -> pd.DataFrame:
    """df: date 컬럼 + 지표 컬럼. as_of 까지의 최근 years 년으로 밴드를 계산한다."""
    data = df.copy()
    data["date"] = pd.to_datetime(data["date"])
    end = pd.Timestamp(as_of) if as_of is not None else data["date"].max()
    data = data[(data["date"] <= end) & (data["date"] > end - pd.DateOffset(years=years))].sort_values("date")
    rows = {}
    for col in columns:
        if col in data:
            rows[METRIC_NAMES.get(col, col)] = band(data.set_index("date")[col])
    return pd.DataFrame(rows).T
