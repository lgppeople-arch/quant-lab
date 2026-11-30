"""DART 긴 표에서 밸류에이션에 필요한 핵심 계정을 뽑는다(연간 사업보고서 기준).

계정은 표준계정ID(account_id)로 먼저 찾고, 없으면 계정명(account_nm)으로 찾는다.
회사마다 계정 이름이 달라 못 찾는 값은 NaN 으로 남긴다(지어내지 않음).
"""

from __future__ import annotations

import pandas as pd

IS = ("IS", "CIS")
BS = ("BS",)
CF = ("CF",)

# 지표: (재무제표 구분, 표준계정ID 후보, 계정명 후보)
SINGLE = {
    "revenue": (IS, ["ifrs-full_Revenue"], ["매출액", "수익(매출액)", "영업수익", "매출"]),
    "operating_income": (IS, ["dart_OperatingIncomeLoss"], ["영업이익", "영업이익(손실)"]),
    "pretax_income": (IS, ["ifrs-full_ProfitLossBeforeTax"], ["법인세비용차감전순이익", "법인세비용차감전순이익(손실)"]),
    "income_tax": (IS, ["ifrs-full_IncomeTaxExpenseContinuingOperations"], ["법인세비용", "법인세비용(수익)"]),
    "net_income": (IS, ["ifrs-full_ProfitLoss"], ["당기순이익", "당기순이익(손실)"]),
    "net_income_parent": (IS, ["ifrs-full_ProfitLossAttributableToOwnersOfParent"], ["지배기업의 소유주에게 귀속되는 당기순이익"]),
    "total_equity": (BS, ["ifrs-full_Equity"], ["자본총계"]),
    "equity_parent": (BS, ["ifrs-full_EquityAttributableToOwnersOfParent"], ["지배기업의 소유주에게 귀속되는 자본", "지배기업 소유주지분"]),
    "cash": (BS, ["ifrs-full_CashAndCashEquivalents"], ["현금및현금성자산"]),
    "current_assets": (BS, ["ifrs-full_CurrentAssets"], ["유동자산"]),
    "current_liabilities": (BS, ["ifrs-full_CurrentLiabilities"], ["유동부채"]),
    "depreciation": (CF, ["ifrs-full_AdjustmentsForDepreciationExpense", "ifrs-full_DepreciationExpense"], ["감가상각비"]),
    "amortisation": (CF, ["ifrs-full_AdjustmentsForAmortisationExpense", "ifrs-full_AmortisationExpense"], ["무형자산상각비"]),
    "capex": (CF, ["ifrs-full_PurchaseOfPropertyPlantAndEquipment"], ["유형자산의 취득", "유형자산의취득"]),
}
# 이자부부채: 해당하는 계정을 모두 더한다(리스부채는 제외 — 가정).
DEBT = (
    BS,
    ["ifrs-full_ShorttermBorrowings", "ifrs-full_CurrentPortionOfLongtermBorrowings",
     "ifrs-full_LongtermBorrowings", "ifrs-full_BondsIssued", "ifrs-full_CurrentPortionOfBondsIssued"],
    ["단기차입금", "유동성장기부채", "유동성장기차입금", "장기차입금", "사채", "유동성사채"],
)
SHORT_DEBT_IDS = {"ifrs-full_ShorttermBorrowings", "ifrs-full_CurrentPortionOfLongtermBorrowings",
                  "ifrs-full_CurrentPortionOfBondsIssued"}
SHORT_DEBT_NAMES = {"단기차입금", "유동성장기부채", "유동성장기차입금", "유동성사채"}


def _rows(df: pd.DataFrame, sj: tuple[str, ...]) -> pd.DataFrame:
    sub = df[df["sj_div"].isin(sj)]
    return sub[sub["account_detail"].fillna("-").isin(["-", ""])]


def _pick(df: pd.DataFrame, sj, ids, names) -> float:
    sub = _rows(df, sj)
    for aid in ids:
        hit = sub[sub["account_id"] == aid]
        if not hit.empty and pd.notna(hit.iloc[0]["amount"]):
            return float(hit.iloc[0]["amount"])
    for nm in names:
        hit = sub[sub["account_nm"].str.replace(" ", "") == nm.replace(" ", "")]
        if not hit.empty and pd.notna(hit.iloc[0]["amount"]):
            return float(hit.iloc[0]["amount"])
    return float("nan")


def _sum_debt(df: pd.DataFrame) -> tuple[float, float]:
    sj, ids, names = DEBT
    sub = _rows(df, sj)
    by_id = sub[sub["account_id"].isin(ids)].drop_duplicates("account_id")
    if not by_id.empty:
        total = by_id["amount"].sum()
        short = by_id[by_id["account_id"].isin(SHORT_DEBT_IDS)]["amount"].sum()
        return float(total), float(short)
    clean = sub["account_nm"].str.replace(" ", "")
    by_nm = sub[clean.isin(names)].drop_duplicates("account_nm")
    if by_nm.empty:
        return 0.0, 0.0  # 차입금 계정이 아예 없으면 무차입으로 본다
    short = by_nm[by_nm["account_nm"].str.replace(" ", "").isin(SHORT_DEBT_NAMES)]["amount"].sum()
    return float(by_nm["amount"].sum()), float(short)


def annual_metrics(fin: pd.DataFrame) -> pd.DataFrame:
    """사업보고서(FY) 행만 써서 연도별 핵심 지표 표를 만든다. 단위: 원."""
    fy = fin[fin["report"] == "FY"]
    rows = []
    for year, g in fy.groupby("bsns_year"):
        m = {name: _pick(g, *spec) for name, spec in SINGLE.items()}
        debt, short_debt = _sum_debt(g)
        m["fiscal_year"] = int(year)
        m["disclosed_at"] = g["disclosed_at"].max()
        m["debt"] = debt
        m["net_debt"] = debt - (m["cash"] if pd.notna(m["cash"]) else 0.0)
        da = pd.Series([m["depreciation"], m["amortisation"]]).abs()
        m["da"] = float(da.sum()) if da.notna().any() else float("nan")
        m["ebitda"] = m["operating_income"] + m["da"] if pd.notna(m["da"]) else float("nan")
        m["capex"] = abs(m["capex"]) if pd.notna(m["capex"]) else float("nan")
        # 영업용 순운전자본 ≈ (유동자산 - 현금) - (유동부채 - 단기성 차입금)
        m["nwc"] = (m["current_assets"] - m["cash"]) - (m["current_liabilities"] - short_debt)
        rows.append(m)
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows).set_index("fiscal_year").sort_index()
