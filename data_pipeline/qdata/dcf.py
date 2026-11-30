"""DCF(FCFF) 밸류에이션.

FCFF = EBIT × (1 - 세율) + 감가상각 - Capex - 순운전자본 증가
기업가치 = Σ FCFF_t / (1+WACC)^t + 잔존가치 / (1+WACC)^N
잔존가치 = FCFF_N × (1+g) / (WACC - g)
주주가치 = 기업가치 - 순차입금,  주당가치 = 주주가치 / 주식수
(기간 말 할인, 연 단위. 단위는 입력과 같다 — 보통 원)
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

import numpy as np
import pandas as pd


def _path(value: float | Sequence[float], years: int, name: str) -> list[float]:
    if isinstance(value, (int, float)):
        return [float(value)] * years
    vals = [float(v) for v in value]
    if len(vals) != years:
        raise ValueError(f"{name} 는 숫자 하나 또는 길이 {years} 목록이어야 합니다")
    return vals


@dataclass
class DCFInputs:
    revenue: float                              # 기준연도 매출
    revenue_growth: float | Sequence[float]     # 연 성장률 (0.05 = 5%)
    ebit_margin: float | Sequence[float]        # 영업이익률
    tax_rate: float
    capex_pct: float                            # 매출 대비 Capex
    da_pct: float                               # 매출 대비 감가상각
    nwc_pct: float                              # 매출 대비 순운전자본
    wacc: float
    terminal_growth: float
    net_debt: float
    shares: float
    years: int = 5
    base_nwc: float | None = None               # 기준연도 순운전자본(없으면 nwc_pct × 매출)


@dataclass
class DCFResult:
    projection: pd.DataFrame
    pv_fcff: float
    terminal_value: float
    pv_terminal: float
    enterprise_value: float
    net_debt: float
    equity_value: float
    per_share: float
    inputs: DCFInputs = field(repr=False)

    @property
    def terminal_share(self) -> float:
        """기업가치 중 잔존가치 비중."""
        return self.pv_terminal / self.enterprise_value if self.enterprise_value else float("nan")

    def summary(self) -> pd.Series:
        return pd.Series(
            {
                "PV(FCFF 합계)": self.pv_fcff,
                "PV(잔존가치)": self.pv_terminal,
                "기업가치(EV)": self.enterprise_value,
                "순차입금": self.net_debt,
                "주주가치": self.equity_value,
                "주당가치": self.per_share,
                "잔존가치 비중": self.terminal_share,
            }
        )


def run_dcf(inp: DCFInputs) -> DCFResult:
    if inp.wacc <= inp.terminal_growth:
        raise ValueError(f"WACC({inp.wacc:.2%})가 영구성장률({inp.terminal_growth:.2%})보다 커야 합니다")
    if inp.shares <= 0:
        raise ValueError("주식수는 0보다 커야 합니다")
    n = inp.years
    growth = _path(inp.revenue_growth, n, "revenue_growth")
    margin = _path(inp.ebit_margin, n, "ebit_margin")

    revenue = inp.revenue * np.cumprod([1 + g for g in growth])
    prev_rev = np.concatenate([[inp.revenue], revenue[:-1]])
    ebit = revenue * np.array(margin)
    nopat = ebit * (1 - inp.tax_rate)
    da = revenue * inp.da_pct
    capex = revenue * inp.capex_pct
    nwc = revenue * inp.nwc_pct
    base_nwc = inp.base_nwc if inp.base_nwc is not None else inp.revenue * inp.nwc_pct
    d_nwc = nwc - np.concatenate([[base_nwc], nwc[:-1]])
    fcff = nopat + da - capex - d_nwc
    t = np.arange(1, n + 1)
    discount = 1 / (1 + inp.wacc) ** t
    pv = fcff * discount

    projection = pd.DataFrame(
        {
            "매출": revenue, "성장률": revenue / prev_rev - 1, "EBIT": ebit, "NOPAT": nopat,
            "감가상각": da, "Capex": capex, "순운전자본증가": d_nwc, "FCFF": fcff,
            "할인계수": discount, "PV(FCFF)": pv,
        },
        index=pd.Index(t, name="연차"),
    )
    tv = fcff[-1] * (1 + inp.terminal_growth) / (inp.wacc - inp.terminal_growth)
    pv_tv = tv * discount[-1]
    ev = float(pv.sum() + pv_tv)
    equity = ev - inp.net_debt
    return DCFResult(
        projection=projection, pv_fcff=float(pv.sum()), terminal_value=float(tv), pv_terminal=float(pv_tv),
        enterprise_value=ev, net_debt=float(inp.net_debt), equity_value=float(equity),
        per_share=float(equity / inp.shares), inputs=inp,
    )


def sensitivity(
    inp: DCFInputs,
    waccs: Sequence[float] | None = None,
    growths: Sequence[float] | None = None,
    step: float = 0.005,
) -> pd.DataFrame:
    """주당가치 민감도 표. 행=WACC, 열=영구성장률. WACC ≤ g 인 칸은 NaN."""
    waccs = list(waccs) if waccs is not None else [round(inp.wacc + k * step, 6) for k in range(-2, 3)]
    growths = list(growths) if growths is not None else [round(inp.terminal_growth + k * step, 6) for k in range(-2, 3)]
    table = pd.DataFrame(index=pd.Index(waccs, name="WACC"), columns=pd.Index(growths, name="g"), dtype=float)
    base = vars(inp).copy()
    for w in waccs:
        for g in growths:
            if w <= g:
                continue
            table.loc[w, g] = run_dcf(DCFInputs(**{**base, "wacc": w, "terminal_growth": g})).per_share
    return table
