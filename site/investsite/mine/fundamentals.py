"""DART 재무제표 → 규칙과 투자 대가 관점이 쓰는 재무 숫자. 증권사 목표가와 추정치는 없다."""

from __future__ import annotations

import pandas as pd
from qdata.financials import BS, _pick, annual_metrics, ttm_metrics

from ..value import adjust_shares


def fundamentals(fin: pd.DataFrame, shares: pd.DataFrame, splits: pd.Series, price: float) -> dict | None:
    """못 구한 숫자는 None. 주당 값은 보통주와 우선주를 합한 유통주식 수로 나눈다(종목 화면과 같은 기준)."""
    years, ttm = annual_metrics(fin), ttm_metrics(fin)
    if years.empty or ttm.empty or shares.empty:
        return None
    ok = lambda v: None if v is None or pd.isna(v) else float(v)
    div = lambda a, b: None if ok(a) is None or ok(b) is None or b <= 0 else float(a / b)
    counts = shares.assign(n=[adjust_shares(c + (0 if pd.isna(p) else p), t, splits) for c, p, t in
                              zip(shares["common"], shares["preferred"], shares["as_of"], strict=True)]).sort_values("as_of")
    at = lambda day: next((n for n, t in zip(counts["n"][::-1], counts["as_of"][::-1], strict=True) if t <= day and pd.notna(n)), None)
    last = ttm.iloc[-1]
    now = at(last["period_end"])
    eq, eps, roe = years["equity_parent"], [], []
    for y in years.index[-4:]:
        if (v := div(years.loc[y, "net_income_parent"], at(pd.Timestamp(f"{y}-12-31")))) is not None:
            eps.append(v)
        avg = (eq[y] + eq[y - 1]) / 2 if y - 1 in eq.index and pd.notna(eq[y - 1]) else eq[y]
        if (v := div(years.loc[y, "net_income_parent"], avg)) is not None:
            roe.append(v * 100)
    sheet = fin[(fin["bsns_year"] == last["year"]) & (fin["report"] == last["report"])]
    inventory = _pick(sheet, BS, ["ifrs-full_Inventories"], ["재고자산"])
    quick = div(last["current_assets"] - (0 if pd.isna(inventory) else inventory), last["current_liabilities"])
    eps_ttm, bps = div(last["net_income_parent"], now), div(last["equity_parent"], now)
    pct = lambda v: None if v is None else v * 100
    return {"eps_hist": eps, "roe_hist": roe[-3:], "eps_ttm": eps_ttm, "bps": bps,
            "per": price / eps_ttm if eps_ttm and eps_ttm > 0 else None, "pbr": price / bps if bps and bps > 0 else None,
            "opm": pct(div(last["operating_income"], last["revenue"])), "debt": pct(div(last["total_liabilities"], last["total_equity"])),
            "quick": pct(quick), "dps": None, "asOf": f"{last['period_end']:%Y-%m-%d}"}
