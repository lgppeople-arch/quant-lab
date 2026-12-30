"""분기 보고서, 실제 공시에서 본 계정 이름, 주식 수, 주요계정 대조. 숫자는 모두 가짜다."""

import pandas as pd
import pytest

from qdata import dart
from qdata.financials import annual_metrics, report_metrics, ttm_metrics


def make(year, report, rows, rcept):
    code = dart.REPORT_CODES[report]
    items = [{"rcept_no": rcept, "reprt_code": code, "bsns_year": str(year), "corp_code": "1", "sj_div": sj, "sj_nm": "", "account_id": aid,
              "account_nm": nm, "account_detail": "-", "thstrm_amount": amt, "thstrm_add_amount": add, "frmtrm_amount": "", "currency": "KRW"}
             for sj, aid, nm, amt, add in rows]
    return dart.parse_financials({"status": "000", "list": items})


X = "-표준계정코드 미사용-"
CFO = "ifrs-full_CashFlowsFromUsedInOperatingActivities"


def flows(rev_q, rev_ytd, cfo_ytd):
    return [("IS", "ifrs-full_Revenue", "매출액", rev_q, rev_ytd), ("CF", CFO, "영업활동현금흐름", cfo_ytd, "")]


def test_ttm_is_last_year_plus_this_year_minus_same_period():
    fin = pd.concat([make(2024, "Q3", flows("30", "80", "8"), "20241114000001"), make(2024, "FY", flows("120", "", "13"), "20250315000001"),
                     make(2025, "Q3", flows("50", "130", "20"), "20251114000001")])
    t = ttm_metrics(fin)
    row = t[t["period_end"] == "2025-09-30"].iloc[0]
    assert row["revenue"] == 120 + 130 - 80 and row["cfo"] == 13 + 20 - 8
    assert row["disclosed_at"] == pd.Timestamp("2025-11-14")
    assert len(t) == 2                                    # 2024년 3분기는 비교할 전년 자료가 없어 빠진다
    assert report_metrics(fin, 2025, "Q3")["revenue"] == 130   # 3개월 값(50)이 아니라 누적


def test_half_year_income_without_cumulative_value_stays_blank():
    fin = make(2025, "H1", [("IS", "ifrs-full_Revenue", "매출액", "50", "")], "20250814000001")
    assert pd.isna(report_metrics(fin, 2025, "H1")["revenue"])


@pytest.mark.parametrize("rows, debt, proxy", [
    ([(X, "단기차입금", 5), ("ifrs-full_CurrentPortionOfLongtermBorrowings", "유동성장기부채", 2),
      ("ifrs-full_NoncurrentPortionOfNoncurrentBondsIssued", "사채", 3)], 10, False),              # 표준ID 를 섞어 쓰는 회사
    ([("ifrs-full_CurrentBorrowingsAndCurrentPortionOfNoncurrentBorrowings", "차입금", 4), ("ifrs-full_LongtermBorrowings", "차입금", 6)], 10, False),
    ([(X, "유동성사채", 1), (X, "장기사채", 9), ("ifrs-full_CurrentLeaseLiabilities", "리스부채", 50)], 10, False),  # 리스부채는 뺀다
    ([("ifrs-full_OtherCurrentFinancialLiabilities", "단기금융부채", 7), ("ifrs-full_OtherNoncurrentFinancialLiabilities", "장기금융부채", 3)], 10, True),
    ([("ifrs-full_LongtermBorrowings", "장기차입금", 10), ("ifrs-full_OtherCurrentFinancialLiabilities", "기타금융부채", 99)], 10, False),
    ([("ifrs-full_CurrentLiabilities", "유동부채", 10)], 0, False),
])
def test_debt_is_found_under_different_labels(rows, debt, proxy):
    fin = make(2025, "FY", [("BS", a, n, str(v), "") for a, n, v in rows], "20260315000001")
    m = annual_metrics(fin).iloc[0]
    assert m["debt"] == debt and m["debt_proxy"] == proxy


def test_net_debt_subtracts_short_term_deposits():
    fin = make(2025, "FY", [("BS", "ifrs-full_LongtermBorrowings", "장기차입금", "100", ""), ("BS", "ifrs-full_CashAndCashEquivalents", "현금및현금성자산", "20", ""),
                            ("BS", "ifrs-full_ShorttermDepositsNotClassifiedAsCashEquivalents", "단기금융상품", "50", "")], "20260315000001")
    assert annual_metrics(fin).iloc[0]["net_debt"] == 30


def test_money_customers_left_is_not_company_cash():
    fin = make(2025, "FY", [("BS", "ifrs-full_CashAndCashEquivalents", "현금및현금성자산", "100", ""), ("BS", "dart_DueFromBanksAtAmortisedCost", "예치금", "10", ""),
                            ("BS", "ifrs-full_CurrentDepositsFromCustomers", "예수부채", "60", "")], "20260315000001")
    m = annual_metrics(fin).iloc[0]
    assert m["customer_deposits"] == 60 and m["net_debt"] == -50


def test_names_with_brackets_and_real_capex_id():
    fin = make(2025, "FY", [("CIS", X, "영업이익(손실)", "-7", ""), ("CF", "ifrs-full_PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities", "유형자산의 취득", "40", "")],
               "20260315000001")
    m = annual_metrics(fin).iloc[0]
    assert m["operating_income"] == -7 and m["capex"] == 40


def share_payload(rows):
    return {"status": "000", "list": [{"rcept_no": "20260814000001", "corp_code": "1", "se": se, "istc_totqy": i, "tesstk_co": t, "distb_stock_co": d, "stlm_dt": "2026-06-30"}
                                      for se, i, t, d in rows]}


def test_shares_common_and_preferred():
    df = dart.parse_shares(share_payload([("보통주", "1,000", "100", "900"), ("우선주", "200", "-", "-"), ("합계", "1,200", "100", "1,100"), ("비고", "-", "-", "-")]), 2026, "H1")
    assert df.loc[0, ["common", "preferred"]].tolist() == [900, 200] and df.loc[0, "as_of"] == pd.Timestamp("2026-06-30")


def test_shares_named_by_voting_right():
    df = dart.parse_shares(share_payload([("의결권 있는 주식", "500", "20", "480"), ("의결권 없는 주식", "-", "-", "-"), ("합계", "500", "20", "480")]), 2026, "H1")
    assert df.loc[0, ["common", "preferred"]].tolist() == [480, 0]


def test_third_quarter_report_has_no_share_count():
    assert dart.parse_shares(share_payload([("합계", "-", "-", "-"), ("비고", "-", "-", "-")]), 2026, "Q3").empty


def test_key_accounts_use_cumulative_and_requested_statement():
    row = lambda fs, nm, amt, add="": {"fs_div": fs, "account_nm": nm, "thstrm_amount": amt, "thstrm_add_amount": add}
    got = dart.parse_key_accounts({"status": "000", "list": [row("OFS", "매출액", "1", "2"), row("CFS", "매출액", "30", "80"), row("CFS", "당기순이익(손실)", "3", "9"),
                                                             row("CFS", "당기순이익(손실)", "3", "9"), row("CFS", "자산총계", "1,000")]})
    assert got == {"revenue": 80, "net_income": 9, "total_assets": 1000}
    assert dart.parse_key_accounts({"status": "013"}) == {}
