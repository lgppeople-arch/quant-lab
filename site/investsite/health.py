"""종목 체력 점수: 성장성, 수익성, 안전성, 현금창출력을 비교 업종 안의 순위로 매긴다.

회사 하나의 사업보고서 한 개(올해 값과 작년 값이 함께 있음)만 쓴다.
"""

from __future__ import annotations

import pandas as pd
from qdata.financials import SINGLE, _pick

MIN_PEERS = 10
# 항목: (분류, 이름, 높을수록 좋은가)
ITEMS = {
    "sales_growth": ("성장성", "매출 증가율", True),
    "profit_growth": ("성장성", "영업이익 증가폭(작년 매출 대비)", True),
    "margin": ("수익성", "영업이익률", True),
    "roe": ("수익성", "ROE(자기자본 대비 순이익)", True),
    "debt_ratio": ("안전성", "부채비율", False),
    "current_ratio": ("안전성", "유동비율", True),
    "cfo_margin": ("현금창출력", "영업현금흐름 / 매출", True),
    "fcf_margin": ("현금창출력", "잉여현금흐름 / 매출", True),
}
CATS = ["성장성", "수익성", "안전성", "현금창출력"]


def ratios(fin: pd.DataFrame) -> dict[str, float]:
    """사업보고서 표 하나 → 항목별 비율. 계산할 수 없는 항목은 NaN."""
    nan = float("nan")
    if fin.empty:
        return dict.fromkeys(ITEMS, nan)
    now = {k: _pick(fin, *SINGLE[k]) for k in SINGLE}
    prev = {k: _pick(fin, *SINGLE[k], col="prev_amount") for k in SINGLE}
    div = lambda a, b: a / b if pd.notna(a) and pd.notna(b) and b > 0 else nan
    parent = pd.notna(now["equity_parent"]) and pd.notna(now["net_income_parent"])
    eq, ni = ("equity_parent", "net_income_parent") if parent else ("total_equity", "net_income")
    avg_eq = (now[eq] + prev[eq]) / 2 if pd.notna(prev[eq]) else now[eq]
    intangible = 0.0 if pd.isna(now["capex_intangible"]) else abs(now["capex_intangible"])
    return {
        "sales_growth": div(now["revenue"] - prev["revenue"], prev["revenue"]),
        "profit_growth": div(now["operating_income"] - prev["operating_income"], prev["revenue"]),
        "margin": div(now["operating_income"], now["revenue"]),
        "roe": div(now[ni], avg_eq),
        "debt_ratio": div(now["total_liabilities"], now["total_equity"]),
        "current_ratio": div(now["current_assets"], now["current_liabilities"]),
        "cfo_margin": div(now["cfo"], now["revenue"]),
        "fcf_margin": div(now["cfo"] - abs(now["capex"]) - intangible, now["revenue"]),
    }


def score(code: str, table: pd.DataFrame) -> dict | None:
    """table: 행=종목코드, 열=ITEMS. 1등이면 100점, 꼴찌면 0점. 비교할 회사가 적으면 None."""
    if code not in table.index:
        return None
    cats: dict[str, list] = {c: [] for c in CATS}
    for key, (cat, name, high) in ITEMS.items():
        col = table[key].dropna()
        if code not in col.index or len(col) < MIN_PEERS:
            continue
        mine = col[code]
        ahead = int((col > mine).sum() if high else (col < mine).sum())
        ties = int((col == mine).sum()) - 1
        cats[cat].append({"key": key, "name": name, "high": high, "value": float(mine), "median": float(col.median()),
                          "rank": ahead + 1, "n": len(col), "score": round(100 * (1 - (ahead + ties / 2) / (len(col) - 1)), 1)})
    if any(not items for items in cats.values()):
        return None
    rows = [{"name": c, "score": round(sum(i["score"] for i in items) / len(items), 1), "items": items} for c, items in cats.items()]
    return {"total": round(sum(r["score"] for r in rows) / len(rows), 1), "cats": rows}
