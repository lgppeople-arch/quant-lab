"""샘플(합성) 데이터 생성기. 실제 회사·실제 숫자가 아니다.

가상 회사 '가상전자(예시)' (종목코드 999999, DART 고유번호 99999999)의
API 응답 형식을 흉내 낸 JSON/CSV 를 qdata/sample_data/ 에 만든다.
실행:  uv run python tools/make_sample_data.py
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parents[1] / "qdata" / "sample_data"
CORP_CODE, STOCK_CODE, NAME = "99999999", "999999", "가상전자(예시)"
SHARES = 20_000_000
YEARS = [2020, 2021, 2022, 2023, 2024]
# 사업보고서 접수일(가상). 접수번호 앞 8자리가 접수일.
RCEPT = {y: f"{y + 1}0314{900000 + y:06d}" for y in YEARS}


def fiscal(year: int) -> dict[str, float]:
    k = year - 2020
    rev = 1_000_000_000_000 * 1.06**k
    oi = rev * (0.11 + 0.005 * k)
    dep, amort = rev * 0.045, rev * 0.008
    pretax = oi * 1.02
    ni = pretax * 0.77
    cash = 150_000_000_000 + 20_000_000_000 * k
    st, cur_lt, lt, bonds = 30e9, 10e9, 70e9 - 5e9 * k, 50e9
    ca, cl = rev * 0.45 + cash - 150e9, rev * 0.25
    equity = 600e9 + 60e9 * k
    return {
        "rev": rev, "oi": oi, "pretax": pretax, "tax": pretax - ni, "ni": ni, "ni_p": ni * 0.95, "dep": dep, "amort": amort,
        "capex": rev * 0.06, "cash": cash, "st": st, "cur_lt": cur_lt, "lt": lt, "bonds": bonds,
        "ca": ca, "cl": cl, "equity": equity, "equity_p": equity * 0.97,
    }


def dart_payload(year: int) -> dict:
    cur, prev = fiscal(year), fiscal(year - 1) if year > 2020 else fiscal(year)
    rows = [
        ("BS", "재무상태표", "ifrs-full_CurrentAssets", "유동자산", "ca"),
        ("BS", "재무상태표", "ifrs-full_CashAndCashEquivalents", "현금및현금성자산", "cash"),
        ("BS", "재무상태표", "ifrs-full_CurrentLiabilities", "유동부채", "cl"),
        ("BS", "재무상태표", "ifrs-full_ShorttermBorrowings", "단기차입금", "st"),
        ("BS", "재무상태표", "ifrs-full_CurrentPortionOfLongtermBorrowings", "유동성장기부채", "cur_lt"),
        ("BS", "재무상태표", "ifrs-full_LongtermBorrowings", "장기차입금", "lt"),
        ("BS", "재무상태표", "ifrs-full_BondsIssued", "사채", "bonds"),
        ("BS", "재무상태표", "ifrs-full_EquityAttributableToOwnersOfParent", "지배기업의 소유주에게 귀속되는 자본", "equity_p"),
        ("BS", "재무상태표", "ifrs-full_Equity", "자본총계", "equity"),
        ("CIS", "포괄손익계산서", "ifrs-full_Revenue", "매출액", "rev"),
        ("CIS", "포괄손익계산서", "dart_OperatingIncomeLoss", "영업이익", "oi"),
        ("CIS", "포괄손익계산서", "ifrs-full_ProfitLossBeforeTax", "법인세비용차감전순이익", "pretax"),
        ("CIS", "포괄손익계산서", "ifrs-full_IncomeTaxExpenseContinuingOperations", "법인세비용", "tax"),
        ("CIS", "포괄손익계산서", "ifrs-full_ProfitLoss", "당기순이익", "ni"),
        ("CIS", "포괄손익계산서", "ifrs-full_ProfitLossAttributableToOwnersOfParent", "지배기업의 소유주에게 귀속되는 당기순이익", "ni_p"),
        ("CF", "현금흐름표", "ifrs-full_AdjustmentsForDepreciationExpense", "감가상각비", "dep"),
        ("CF", "현금흐름표", "ifrs-full_AdjustmentsForAmortisationExpense", "무형자산상각비", "amort"),
        ("CF", "현금흐름표", "ifrs-full_PurchaseOfPropertyPlantAndEquipment", "유형자산의 취득", "capex"),
        # 자본변동표 행: 계정 추출 시 섞이면 안 되는 행(테스트용)
        ("SCE", "자본변동표", "ifrs-full_Equity", "기말자본", "equity"),
    ]
    items = []
    for i, (sj, sj_nm, aid, anm, key) in enumerate(rows, 1):
        sign = -1 if key == "capex" else 1
        items.append({
            "rcept_no": RCEPT[year], "reprt_code": "11011", "bsns_year": str(year), "corp_code": CORP_CODE,
            "sj_div": sj, "sj_nm": sj_nm, "account_id": aid, "account_nm": anm,
            "account_detail": "자본 [member]" if sj == "SCE" else "-",
            "thstrm_nm": f"제 {year - 1990} 기", "thstrm_amount": f"{sign * round(cur[key]):d}",
            "frmtrm_nm": f"제 {year - 1991} 기", "frmtrm_amount": f"{sign * round(prev[key]):d}",
            "ord": str(i), "currency": "KRW",
        })
    return {"status": "000", "message": "정상", "list": items}


def krx_frames() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    dates = pd.bdate_range("2021-04-01", "2025-06-30")
    rng = np.random.default_rng(20261130)
    close = 50_000 * np.exp(np.cumsum(rng.normal(0.0002, 0.015, len(dates))))
    close = np.round(close / 50) * 50
    open_ = np.round(close * (1 + rng.normal(0, 0.004, len(dates))) / 50) * 50
    high, low = np.maximum(open_, close) * 1.01, np.minimum(open_, close) * 0.99
    vol = rng.integers(100_000, 600_000, len(dates))
    idx = pd.Index(dates, name="날짜")
    ohlcv = pd.DataFrame({"시가": open_, "고가": np.round(high), "저가": np.round(low), "종가": close,
                          "거래량": vol, "거래대금": vol * close, "등락률": pd.Series(close).pct_change().fillna(0).values * 100},
                         index=idx)
    cap = pd.DataFrame({"시가총액": close * SHARES, "거래량": vol, "거래대금": vol * close, "상장주식수": SHARES}, index=idx)
    # 그날까지 공시된 최신 사업보고서 기준 EPS/BPS (KRX 방식과 유사한 단순화)
    eps = pd.Series(np.nan, index=dates)
    bps = pd.Series(np.nan, index=dates)
    for y in YEARS:
        d = pd.Timestamp(RCEPT[y][:8])
        f = fiscal(y)
        eps[dates >= d] = round(f["ni_p"] / SHARES)
        bps[dates >= d] = round(f["equity_p"] / SHARES)
    per = np.round(close / eps.values, 2)
    pbr = np.round(close / bps.values, 2)
    fund = pd.DataFrame({"BPS": bps.values, "PER": per, "PBR": pbr, "EPS": eps.values,
                         "DIV": 1.5, "DPS": 750}, index=idx)
    return ohlcv, cap, fund


def corp_xml() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n<result>\n'
        f"  <list><corp_code>{CORP_CODE}</corp_code><corp_name>{NAME}</corp_name>"
        f"<stock_code>{STOCK_CODE}</stock_code><modify_date>20250101</modify_date></list>\n"
        "  <list><corp_code>99999998</corp_code><corp_name>비상장예시</corp_name>"
        "<stock_code> </stock_code><modify_date>20250101</modify_date></list>\n"
        "</result>\n"
    )


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "dart_corpcode.xml").write_text(corp_xml(), encoding="utf-8")
    for y in YEARS:
        (OUT / f"dart_fnltt_{y}_FY_CFS.json").write_text(json.dumps(dart_payload(y), ensure_ascii=False, indent=1), encoding="utf-8")
    ohlcv, cap, fund = krx_frames()
    ohlcv.to_csv(OUT / "krx_ohlcv.csv")
    cap.to_csv(OUT / "krx_cap.csv")
    fund.to_csv(OUT / "krx_fundamental.csv")
    print(f"샘플 데이터 생성 완료: {OUT}")


if __name__ == "__main__":
    main()
