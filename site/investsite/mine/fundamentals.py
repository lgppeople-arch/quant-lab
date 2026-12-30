"""DART 재무제표 → 규칙과 투자 대가 관점이 쓰는 재무 숫자. 증권사 목표가와 추정치는 없다."""

from __future__ import annotations

import pandas as pd
from qdata.financials import BS, IS, SINGLE, _clean, _pick, _rows, annual_metrics, ttm_metrics

from ..value import adjust_shares

PARENT_INCOME = SINGLE["net_income_parent"][1][0]


def tag_parent_income(fin: pd.DataFrame) -> pd.DataFrame:
    """지배주주 순이익을 표준 이름 없이 적은 보고서에 표준 계정 ID 를 단 줄을 덧붙인다(원래 줄은 그대로 둔다).

    '지배기업의 소유주'처럼 총포괄손익에도 쓰는 이름이 있어, 비지배 몫과 더해 당기순이익이 되는 줄만 고른다.
    그런 줄이 없어도 재무상태표에 비지배지분이 없으면 당기순이익이 곧 지배주주 순이익이다."""
    out, found = fin.reset_index(drop=True), []
    for _, g in out.groupby(["bsns_year", "report"]):
        sub, total = _rows(g, IS), _pick(g, *SINGLE["net_income"])
        if (sub["account_id"] == PARENT_INCOME).any() or pd.isna(total):
            continue
        name = _clean(sub["account_nm"])
        rows = lambda hit, sub=sub, name=name: sub.loc[hit & ~name.str.contains("포괄"), "amount"].dropna()
        outside = [0.0, *rows(name.str.contains("비지배"))]
        near = max(abs(total) * 1e-5, 2e6)      # 백만원 단위로 적은 보고서의 반올림 차이
        hit = next((i for i, v in rows(name.str.contains("지배") & ~name.str.contains("비지배")).items() if any(abs(v + w - total) <= near for w in outside)), None)
        if hit is None and _no_minority(g):
            hit = next((i for i, v in rows(name.str.contains("순")).items() if v == total), None)
        if hit is not None:
            found.append(out.loc[[hit]].assign(account_id=PARENT_INCOME))
    return pd.concat([out, *found], ignore_index=True) if found else out


def _no_minority(g: pd.DataFrame) -> bool:
    """재무상태표에 비지배지분이 없거나 0 이고, 지배주주 자본이 따로 적혀 있으면 자본총계와 같은지."""
    sheet = _rows(g, BS)
    minority = sheet.loc[_clean(sheet["account_nm"]).str.contains("비지배"), "amount"].fillna(0)
    parent, whole = _pick(g, *SINGLE["equity_parent"]), _pick(g, *SINGLE["total_equity"])
    return bool(pd.notna(whole) and (minority == 0).all() and (pd.isna(parent) or abs(parent - whole) <= max(abs(whole) * 1e-5, 2e6)))


def fundamentals(fin: pd.DataFrame, shares: pd.DataFrame, splits: pd.Series, price: float) -> dict | None:
    """못 구한 숫자는 None. 주당 값은 보통주와 우선주를 합한 유통주식 수로 나눈다(종목 화면과 같은 기준)."""
    fin = tag_parent_income(fin)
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
