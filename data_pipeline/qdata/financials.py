"""DART 긴 표에서 밸류에이션에 필요한 핵심 계정을 뽑는다(연간 사업보고서 기준).

계정은 표준계정ID(account_id)로 먼저 찾고, 없으면 계정명(account_nm)으로 찾는다.
회사마다 계정 이름이 달라 못 찾는 값은 NaN 으로 남긴다(지어내지 않음).
"""

from __future__ import annotations

import re

import pandas as pd

IS = ("IS", "CIS")
BS = ("BS",)
CF = ("CF",)

# 지표: (재무제표 구분, 표준계정ID 후보, 계정명 후보)
# 계정명은 띄어쓰기와 뒤에 붙은 괄호('(손실)' 등)를 떼고 비교한다.
SINGLE = {
    "revenue": (IS, ["ifrs-full_Revenue"], ["매출액", "수익", "영업수익", "매출"]),
    "operating_income": (IS, ["dart_OperatingIncomeLoss"], ["영업이익", "영업손익", "영업손실"]),
    "pretax_income": (IS, ["ifrs-full_ProfitLossBeforeTax"], ["법인세비용차감전순이익"]),
    "income_tax": (IS, ["ifrs-full_IncomeTaxExpenseContinuingOperations"], ["법인세비용"]),
    "net_income": (IS, ["ifrs-full_ProfitLoss"], ["당기순이익", "분기순이익", "반기순이익", "당기순손실"]),
    "net_income_parent": (IS, ["ifrs-full_ProfitLossAttributableToOwnersOfParent"], ["지배기업의 소유주에게 귀속되는 당기순이익"]),
    "total_assets": (BS, ["ifrs-full_Assets"], ["자산총계"]),
    "total_liabilities": (BS, ["ifrs-full_Liabilities"], ["부채총계"]),
    "total_equity": (BS, ["ifrs-full_Equity"], ["자본총계"]),
    "equity_parent": (BS, ["ifrs-full_EquityAttributableToOwnersOfParent"],
                      ["지배기업의 소유주에게 귀속되는 자본", "지배기업 소유주지분"]),
    "cash": (BS, ["ifrs-full_CashAndCashEquivalents"], ["현금및현금성자산"]),
    "current_assets": (BS, ["ifrs-full_CurrentAssets"], ["유동자산"]),
    "current_liabilities": (BS, ["ifrs-full_CurrentLiabilities"], ["유동부채"]),
    "depreciation": (CF, ["ifrs-full_AdjustmentsForDepreciationExpense", "ifrs-full_DepreciationExpense"], ["감가상각비"]),
    "amortisation": (CF, ["ifrs-full_AdjustmentsForAmortisationExpense", "ifrs-full_AmortisationExpense"], ["무형자산상각비"]),
    "capex": (CF, ["ifrs-full_PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities",
                   "ifrs-full_PurchaseOfPropertyPlantAndEquipment"], ["유형자산의 취득"]),
    "capex_intangible": (CF, ["ifrs-full_PurchaseOfIntangibleAssetsClassifiedAsInvestingActivities"], ["무형자산의 취득"]),
    "cfo": (CF, ["ifrs-full_CashFlowsFromUsedInOperatingActivities"],
            ["영업활동현금흐름", "영업활동으로 인한 현금흐름", "영업활동 순현금흐름"]),
    # 영업활동으로 분류한 이자만. 재무·투자활동으로 분류한 회사는 영업현금흐름에 이자가 없으므로 빈칸이 맞다.
    "interest_paid": (CF, ["ifrs-full_InterestPaidClassifiedAsOperatingActivities"], []),
    "interest_received": (CF, ["ifrs-full_InterestReceivedClassifiedAsOperatingActivities"], []),
}
FLOWS = [k for k, (sj, _, _) in SINGLE.items() if sj != BS]

# 이자부부채: 해당하는 줄을 모두 더한다(리스부채는 제외 — 가정).
# 회사마다 표준계정ID 를 쓰기도, 안 쓰기도 하므로 ID 나 이름 중 하나라도 맞으면 센다.
DEBT_IDS = {
    "ifrs-full_ShorttermBorrowings", "ifrs-full_CurrentPortionOfLongtermBorrowings", "ifrs-full_LongtermBorrowings",
    "ifrs-full_BondsIssued", "ifrs-full_CurrentPortionOfBondsIssued",
    "ifrs-full_CurrentBorrowingsAndCurrentPortionOfNoncurrentBorrowings",
    "ifrs-full_CurrentBondsIssuedAndCurrentPortionOfNoncurrentBondsIssued",
    "ifrs-full_NoncurrentPortionOfNoncurrentBondsIssued", "ifrs-full_NoncurrentPortionOfNoncurrentLoansReceived",
    "dart_CurrentLoansReceived", "dart_CurrentPortionOfNoncurrentLoansReceived",
}
DEBT_NAME = re.compile(r"^(?!.*(투자|상각후|공정가치)).*(차입금|차입부채|사채|유동성장기부채)$")
SHORT_DEBT_IDS = {i for i in DEBT_IDS if i.split("_")[1].startswith(("Current", "Shortterm"))}
OTHER_FIN_LIABILITIES = ["ifrs-full_OtherCurrentFinancialLiabilities", "ifrs-full_OtherNoncurrentFinancialLiabilities"]
# 현금처럼 바로 쓸 수 있는 1년 이내 금융자산. '기타유동금융자산'에는 받을 돈이 섞인 회사도 있다(가정).
LIQUID_IDS = {
    "ifrs-full_ShorttermDepositsNotClassifiedAsCashEquivalents", "ifrs-full_CurrentFinancialAssetsAtAmortisedCost",
    "ifrs-full_CurrentFinancialAssetsAtFairValueThroughProfitOrLoss",
    "ifrs-full_CurrentFinancialAssetsAtFairValueThroughProfitOrLossMandatorilyMeasuredAtFairValue",
    "ifrs-full_CurrentFinancialAssetsAtFairValueThroughOtherComprehensiveIncome",
    "dart_CurrentFinancialAssetDesignationAsAtFairValueThroughProfitOrLoss",
    "ifrs-full_OtherCurrentFinancialAssets",
    "dart_DueFromBanksAtAmortisedCost",  # 예치금(고객 돈을 따로 맡겨 둔 것 포함)
}
LIQUID_NAMES = {"단기금융상품"}
# 고객이 맡긴 돈(간편결제 잔액 등). 현금에 섞여 있지만 돌려줘야 하므로 빚처럼 더한다.
CUSTOMER_IDS = {"ifrs-full_CurrentDepositsFromCustomers", "ifrs-full_DepositsFromCustomers"}


def _rows(df: pd.DataFrame, sj: tuple[str, ...]) -> pd.DataFrame:
    sub = df[df["sj_div"].isin(sj)]
    return sub[sub["account_detail"].fillna("-").isin(["-", ""])]


def _clean(names: pd.Series) -> pd.Series:
    return names.str.replace(r"\s", "", regex=True).str.replace(r"\([^()]*\)$", "", regex=True)


def _pick(df: pd.DataFrame, sj, ids, names, col: str = "amount") -> float:
    sub = _rows(df, sj)
    for aid in ids:
        hit = sub.loc[sub["account_id"] == aid, col].dropna()
        if not hit.empty:
            return float(hit.iloc[0])
    clean = _clean(sub["account_nm"])
    for nm in names:
        hit = sub.loc[clean == nm.replace(" ", ""), col].dropna()
        if not hit.empty:
            return float(hit.iloc[0])
    return float("nan")


def _sum_debt(df: pd.DataFrame) -> tuple[float, float, bool]:
    """(이자부부채 합계, 그중 1년 안에 갚을 것, 대신 쓴 값인지).

    차입금이나 사채 줄이 하나도 없으면 '금융부채' 줄을 대신 더한다(셀트리온처럼 차입금을 그 안에 묶어 적는 회사).
    그것도 없으면 무차입으로 본다."""
    sub = _rows(df, BS).drop_duplicates(["account_id", "account_nm", "amount"])
    name = _clean(sub["account_nm"])
    hit = sub["account_id"].isin(DEBT_IDS) | name.str.match(DEBT_NAME)
    short = sub["account_id"].isin(SHORT_DEBT_IDS) | name.str.startswith(("단기", "유동성"))
    proxy = not hit.any()
    if proxy:
        hit = sub["account_id"].isin(OTHER_FIN_LIABILITIES)
        short = sub["account_id"] == OTHER_FIN_LIABILITIES[0]
    return float(sub.loc[hit, "amount"].sum()), float(sub.loc[hit & short, "amount"].sum()), bool(proxy and hit.any())


def _sum_liquid(df: pd.DataFrame) -> float:
    sub = _rows(df, BS)
    hit = sub["account_id"].isin(LIQUID_IDS) | _clean(sub["account_nm"]).isin(LIQUID_NAMES)
    return float(sub.loc[hit, "amount"].sum())


def _sum_customer(df: pd.DataFrame) -> float:
    sub = _rows(df, BS)
    hit = sub["account_id"].isin(CUSTOMER_IDS) | (_clean(sub["account_nm"]) == "예수부채")
    return float(sub.loc[hit, "amount"].sum())


def _with_ytd(fin: pd.DataFrame) -> pd.DataFrame:
    """분기 손익계산서는 3개월 값(amount)과 누적 값(add_amount)이 따로 온다. 연초부터의 누적을 ytd 로 맞춘다.
    현금흐름표와 사업보고서는 amount 가 이미 누적이다. 반기·3분기 손익에 누적이 없으면 빈칸으로 둔다."""
    out = fin.copy()
    quarter_is = out["sj_div"].isin(IS) & out["report"].isin(["H1", "Q3"])
    out["ytd"] = out["add_amount"].where(quarter_is, out["add_amount"].fillna(out["amount"]))
    return out


def _metrics(g: pd.DataFrame) -> dict:
    m = {name: _pick(g, *spec, col="ytd" if name in FLOWS else "amount") for name, spec in SINGLE.items()}
    m["disclosed_at"], m["rcept_no"] = g["disclosed_at"].max(), g["rcept_no"].max()
    m["debt"], short_debt, m["debt_proxy"] = _sum_debt(g)
    m["liquid_assets"] = _sum_liquid(g)
    m["customer_deposits"] = _sum_customer(g)
    m["net_debt"] = m["debt"] + m["customer_deposits"] - (m["cash"] if pd.notna(m["cash"]) else 0.0) - m["liquid_assets"]
    da = pd.Series([m["depreciation"], m["amortisation"]]).abs()
    m["da"] = float(da.sum()) if da.notna().any() else float("nan")
    m["ebitda"] = m["operating_income"] + m["da"] if pd.notna(m["da"]) else float("nan")
    for k in ("capex", "capex_intangible", "interest_paid", "interest_received"):
        m[k] = abs(m[k])  # 회사마다 부호가 달라 절댓값으로 통일
    # 영업용 순운전자본 ≈ (유동자산 - 현금·금융자산) - (유동부채 - 단기성 차입금 - 고객이 맡긴 돈)
    m["nwc"] = (m["current_assets"] - m["cash"] - m["liquid_assets"]) - (m["current_liabilities"] - short_debt - m["customer_deposits"])
    return m


def report_metrics(fin: pd.DataFrame, year: int, report: str) -> dict | None:
    """보고서 하나의 숫자. 손익과 현금흐름은 연초부터의 누적, 재무상태표는 그 시점 값. 없으면 None."""
    part = fin[(fin["bsns_year"] == year) & (fin["report"] == report)]
    return None if part.empty else _metrics(_with_ytd(part))


def annual_metrics(fin: pd.DataFrame) -> pd.DataFrame:
    """사업보고서(FY) 행만 써서 연도별 핵심 지표 표를 만든다. 단위: 원."""
    fy = _with_ytd(fin[fin["report"] == "FY"])
    rows = [{"fiscal_year": int(year), **_metrics(g)} for year, g in fy.groupby("bsns_year")]
    return pd.DataFrame(rows).set_index("fiscal_year").sort_index() if rows else pd.DataFrame()


PERIOD_END = {"Q1": "-03-31", "H1": "-06-30", "Q3": "-09-30", "FY": "-12-31"}


def ttm_metrics(fin: pd.DataFrame) -> pd.DataFrame:
    """보고서가 나올 때마다 '최근 4개 분기' 지표를 한 줄씩 만든다(12월 결산 회사 기준). 단위: 원.

    최근 4개 분기 = 작년 연간 + 올해 누적 - 작년 같은 기간 누적. 셋 중 하나라도 없으면 그 보고서는 뺀다.
    disclosed_at 은 계산에 쓴 보고서 중 가장 늦은 공시일이다. 재무상태표 값은 그 보고서의 시점 값이다.
    """
    if fin.empty:
        return pd.DataFrame()
    by = {(int(y), r): _metrics(g) for (y, r), g in _with_ytd(fin).groupby(["bsns_year", "report"])}
    rows = []
    for (year, rep), m in by.items():
        row = {"year": year, "report": rep, "period_end": pd.Timestamp(f"{year}{PERIOD_END[rep]}"), **m}
        if rep != "FY":
            fy, prev = by.get((year - 1, "FY")), by.get((year - 1, rep))
            if fy is None or prev is None:
                continue
            for k in [*FLOWS, "da", "ebitda"]:
                row[k] = fy[k] + m[k] - prev[k]
            row["disclosed_at"] = max(m["disclosed_at"], fy["disclosed_at"], prev["disclosed_at"])
        rows.append(row)
    return pd.DataFrame(rows).sort_values("period_end").reset_index(drop=True) if rows else pd.DataFrame()
