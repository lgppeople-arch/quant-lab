"""가짜 회사 네 곳. 실제 회사도, 실제 숫자도 아니다. DART 가 주는 표와 같은 모양으로 만들어 같은 계산을 거치게 한다."""

from __future__ import annotations

import numpy as np
import pandas as pd
from qdata.dart import FIN_COLUMNS, SHARE_COLUMNS

from .health import ratios
from .stocks import StockData

QUARTERS = {"Q1": (1, "0515"), "H1": (2, "0814"), "Q3": (3, "1114"), "FY": (4, "0315")}
ROWS = [
    ("BS", "ifrs-full_Assets", "자산총계", "assets"), ("BS", "ifrs-full_CurrentAssets", "유동자산", "ca"),
    ("BS", "ifrs-full_CashAndCashEquivalents", "현금및현금성자산", "cash"),
    ("BS", "ifrs-full_ShorttermDepositsNotClassifiedAsCashEquivalents", "단기금융상품", "liquid"),
    ("BS", "ifrs-full_Liabilities", "부채총계", "liab"), ("BS", "ifrs-full_CurrentLiabilities", "유동부채", "cl"),
    ("BS", "-표준계정코드 미사용-", "단기차입금", "st"), ("BS", "ifrs-full_LongtermBorrowings", "장기차입금", "lt"),
    ("BS", "ifrs-full_Equity", "자본총계", "equity"), ("BS", "ifrs-full_EquityAttributableToOwnersOfParent", "지배기업 소유주지분", "eqp"),
    ("IS", "ifrs-full_Revenue", "매출액", "rev"), ("IS", "dart_OperatingIncomeLoss", "영업이익", "oi"),
    ("IS", "ifrs-full_ProfitLoss", "당기순이익", "ni"), ("IS", "ifrs-full_ProfitLossAttributableToOwnersOfParent", "지배기업 소유주지분", "nip"),
    ("CF", "ifrs-full_CashFlowsFromUsedInOperatingActivities", "영업활동현금흐름", "cfo"),
    ("CF", "ifrs-full_InterestPaidClassifiedAsOperatingActivities", "이자의 지급", "ip"),
    ("CF", "ifrs-full_PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities", "유형자산의 취득", "capex"),
    ("CF", "ifrs-full_PurchaseOfIntangibleAssetsClassifiedAsInvestingActivities", "무형자산의 취득", "capex_i"),
]


def year_numbers(rev0: float, growth: float, margin: float, capex: float, debt: float, y: int, swing: float = 0.0) -> dict[str, float]:
    k = y - 2020
    rev = rev0 * (1 + growth) ** k
    oi = rev * (margin + swing * np.sin(k * 1.3))
    ni, equity = oi * 0.75, rev0 * (0.8 + 0.05 * k)
    loans = rev * debt
    liab = loans + rev * 0.2
    return {"rev": rev, "oi": oi, "ni": ni, "nip": ni * 0.96, "cfo": oi * 0.8 + rev * 0.05, "ip": loans * 0.04, "capex": rev * capex, "capex_i": rev * 0.005,
            "assets": equity + liab, "ca": (equity + liab) * 0.45, "cash": rev * 0.12, "liquid": rev * 0.05, "liab": liab, "cl": rev * 0.2 + loans * 0.4,
            "st": loans * 0.4, "lt": loans * 0.6, "equity": equity, "eqp": equity * 0.97}


def make_fin(corp: str, numbers, years: range, last_report: str = "Q3") -> pd.DataFrame:
    """numbers(연도) → 숫자 묶음. 분기 손익과 현금흐름은 1년을 넷으로 나눈다."""
    out = []
    for y in years:
        cur, prev = numbers(y), numbers(y - 1)
        for rep, (q, md) in QUARTERS.items():
            if y == years[-1] and q > QUARTERS[last_report][0]:
                continue
            filed = f"{y + (rep == 'FY')}{md}"
            for sj, aid, name, key in ROWS:
                part = 1.0 if sj == "BS" else q / 4
                quarter_is = sj == "IS" and rep != "FY"
                out.append({"corp_code": corp, "bsns_year": y, "report": rep, "reprt_code": "", "fs_div": "CFS", "sj_div": sj, "sj_nm": "",
                            "account_id": aid, "account_nm": name, "account_detail": "-", "thstrm_nm": "",
                            "amount": round(cur[key] * (0.25 if quarter_is else part)), "add_amount": round(cur[key] * part) if quarter_is else float("nan"),
                            "prev_amount": round(prev[key] * part), "currency": "KRW", "rcept_no": f"{filed}000001", "disclosed_at": pd.Timestamp(filed)})
    return pd.DataFrame(out, columns=FIN_COLUMNS)


def sample_stocks(end: str = "2026-12-29") -> list[StockData]:
    rng = np.random.default_rng(7)
    years, days = range(2020, 2027), pd.bdate_range("2021-01-04", end)
    #        이름          코드      매출     성장   이익률  투자   빚    시작가  주식 수   흔들림
    specs = [("가나반도체", "900001", 20e12, 0.09, 0.18, 0.09, 0.10, 130_000, 5.0e8, 0.10),
             ("다라플랫폼", "900002", 4e12, 0.13, 0.14, 0.05, 0.02, 120_000, 6.0e7, 0.01),
             ("마바화학", "900003", 15e12, 0.03, 0.03, 0.13, 0.35, 250_000, 4.0e7, 0.03),
             ("사아식품", "900004", 3e12, 0.04, 0.10, 0.03, 0.15, 60_000, 4.0e7, 0.005)]
    peers = {}
    for i in range(24):
        g, m, c, d = rng.normal(0.06, 0.06), rng.normal(0.08, 0.05), rng.uniform(0.02, 0.1), rng.uniform(0, 0.4)
        peers[f"P{i:05d}"] = ratios(make_fin("P", lambda y, a=(g, m, c, d): year_numbers(1e12, *a, y), range(2025, 2026), "FY").query("report == 'FY'"))
    out = []
    for name, code, rev, g, m, cx, debt, p0, n, sw in specs:
        numbers = lambda y, a=(rev, g, m, cx, debt), sw=sw: year_numbers(*a, y, sw)
        fin = make_fin(code, numbers, years)
        close = pd.Series(np.round(p0 * np.exp(np.cumsum(rng.normal(0.0002, 0.018, len(days)))) / 100) * 100, index=days)
        shares = pd.DataFrame([{"corp_code": code, "bsns_year": y, "report": r, "common": n, "preferred": 0.0,
                                "as_of": pd.Timestamp(f"{y}-{'06-30' if r == 'H1' else '12-31'}"), "disclosed_at": pd.Timestamp(f"{y}-12-31")}
                               for y in years for r in ("H1", "FY") if (y, r) != (2026, "FY")], columns=SHARE_COLUMNS)
        table = pd.DataFrame({**peers, code: ratios(fin[(fin["bsns_year"] == 2025) & (fin["report"] == "FY")])}).T.astype(float)
        keys = [(2025, "FY", {"revenue": round(numbers(2025)["rev"]), "total_assets": round(numbers(2025)["assets"]), "operating_income": round(numbers(2025)["oi"])})]
        out.append(StockData(code, name, fin, shares, close, pd.Series(dtype=float), "가짜 업종", [], table, keys))
    return out
