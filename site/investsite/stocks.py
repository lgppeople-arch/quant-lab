"""회사 하나의 재무·주가 자료 → 종목 화면이 읽는 데이터 묶음."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd
import yaml
from qdata.dart import KEY_ACCOUNTS
from qdata.financials import annual_metrics, report_metrics, ttm_metrics

from .health import MIN_PEERS, score
from .value import GROWTH_RANGE, adjust_shares, band, cagr, implied_growth, multiples, unlevered_fcf

CONFIG = Path(__file__).resolve().parent.parent / "config" / "stocks.yaml"
REPORT_KO = {"Q1": "1분기보고서", "H1": "반기보고서", "Q3": "3분기보고서", "FY": "사업보고서"}
ACCOUNT_KO = {"revenue": "매출", "operating_income": "영업이익", "net_income": "순이익", "total_assets": "자산", "total_liabilities": "부채",
              "total_equity": "자본", "current_assets": "유동자산", "current_liabilities": "유동부채"}


@dataclass
class StockData:
    code: str
    name: str
    fin: pd.DataFrame                 # qdata.dart 재무제표(여러 해, 여러 보고서)
    shares: pd.DataFrame              # qdata.dart 유통주식 수(as_of, common, preferred)
    close: pd.Series                  # 액면분할이 반영된 종가
    splits: pd.Series                 # 날짜 → 분할 비율
    industry: str = ""                # KIND 업종
    peers: list[str] = field(default_factory=list)             # 비교 업종 이름
    peer_table: pd.DataFrame | None = None                     # health.ratios 를 모은 표
    key_accounts: list[tuple[int, str, dict]] = field(default_factory=list)  # (연도, 보고서, DART 주요계정)


def load_stock_config(path: Path = CONFIG) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def dart_url(rcept_no: str) -> str:
    return f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={rcept_no}"


def _num(v) -> float | None:
    return None if v is None or pd.isna(v) else float(v)


def compare_accounts(fin: pd.DataFrame, keys: list[tuple[int, str, dict]]) -> list[dict]:
    """전체 재무제표에서 고른 숫자와 DART 주요계정(다른 창구)의 숫자를 원 단위까지 대조한다."""
    out = []
    for year, rep, theirs in keys:
        mine = report_metrics(fin, year, rep)
        if mine is None:
            continue
        for k in KEY_ACCOUNTS:
            if k in theirs:
                out.append({"report": f"{year}년 {REPORT_KO[rep]}", "name": ACCOUNT_KO[k], "ours": _num(mine[k]), "dart": theirs[k],
                            "same": bool(pd.notna(mine[k]) and abs(mine[k] - theirs[k]) < 1)})
    return out


def stock_payload(d: StockData, cfg: dict) -> dict:
    """계산할 수 없는 부분은 빈칸(None)과 이유로 남긴다. 숫자를 지어내지 않는다."""
    ttm, years = ttm_metrics(d.fin), annual_metrics(d.fin)
    if ttm.empty or years.empty or d.close.empty:
        return {"code": d.code, "name": d.name, "error": "재무제표나 주가를 받지 못했습니다."}
    # 주식 수는 반기·사업보고서에만 있다. 보고서마다 그 시점까지의 가장 최근 값을 쓴다
    counts = d.shares.assign(shares=[adjust_shares(c + (0 if pd.isna(p) else p), t, d.splits) for c, p, t in
                                     zip(d.shares["common"], d.shares["preferred"], d.shares["as_of"], strict=True)])
    ttm = pd.merge_asof(ttm, counts[["as_of", "shares"]].sort_values("as_of"), left_on="period_end", right_on="as_of")
    tax = cfg["tax_rate"]
    last, price, day = ttm.iloc[-1], float(d.close.iloc[-1]), d.close.index[-1]
    if pd.isna(last["shares"]) or pd.isna(last["equity_parent"]):
        return {"code": d.code, "name": d.name, "error": "주식 수나 자기자본을 재무제표에서 찾지 못했습니다."}

    fcf_years = years.apply(lambda m: unlevered_fcf(m, tax), axis=1)
    eq = years["equity_parent"]
    roe_years = years["net_income_parent"] / ((eq + eq.shift()) / 2)
    recent = years.index[-3:]
    year_ago = ttm[ttm["period_end"] == last["period_end"] - pd.DateOffset(years=1)]
    eq_ttm = (last["equity_parent"] + year_ago["equity_parent"].iloc[0]) / 2 if len(year_ago) else last["equity_parent"]
    full3 = len(recent) == 3
    base = {
        "ttm": {"fcf": _num(unlevered_fcf(last, tax)), "ni": _num(last["net_income_parent"]), "roe": _num(last["net_income_parent"] / eq_ttm)},
        "avg": {"fcf": _num(fcf_years[recent].mean(skipna=False)) if full3 else None,
                "ni": _num(years["net_income_parent"][recent].mean(skipna=False)) if full3 else None,
                "roe": _num(roe_years[recent].mean(skipna=False)) if full3 else None},
    }
    # 과거 매출 성장률: 가장 오래된 연간과 가장 최근 연간(보통 5년 간격)
    sales = years["revenue"].dropna()
    past = cagr(sales.iloc[0], sales.iloc[-1], sales.index[-1] - sales.index[0]) if len(sales) >= 4 else None

    cap = price * last["shares"]
    nci = _num(last["total_equity"] - last["equity_parent"]) or 0.0
    ev = cap + last["net_debt"] + nci
    block = None
    if pd.isna(last["current_assets"]) or pd.isna(last["cfo"]) or pd.isna(last["capex"]):
        block = "금융회사이거나 현금흐름 항목을 찾지 못해 계산하지 않았습니다."
    elif last["net_debt"] > last["equity_parent"]:
        block = "순차입금이 자기자본보다 많습니다. 할부금융처럼 돈을 빌려 주는 사업이 섞인 회사는 이 방법이 맞지 않아 계산하지 않았습니다."
    elif not any((base[k]["fcf"] or 0) > 0 for k in base):
        block = "최근 4개 분기와 3년 평균 잉여현금흐름이 모두 적자라 계산하지 않았습니다."
    elif ev <= 0:
        block = "가진 현금이 시가총액보다 많아 계산하지 않았습니다."

    m = multiples(d.close, ttm)
    recent_m = m[m.index > day - pd.DateOffset(years=cfg["years"])]
    checks = compare_accounts(d.fin, d.key_accounts)
    health = score(d.code, d.peer_table) if d.peer_table is not None else None
    r, gt = cfg["discount_rate"], cfg["terminal_growth"]
    week = d.close.dropna().iloc[::-1].iloc[::5].iloc[::-1]          # 마지막 날부터 5거래일 간격. 작은 차트용
    week = week[week.index > day - pd.DateOffset(years=cfg["years"])]
    row = lambda x, label, fcf: {"label": label, "revenue": _num(x["revenue"]), "oi": _num(x["operating_income"]),
                                 "ni": _num(x["net_income_parent"]), "fcf": _num(fcf), "disclosed": f"{x['disclosed_at']:%Y-%m-%d}", "url": dart_url(x["rcept_no"])}
    return {
        "code": d.code, "name": d.name, "industry": d.industry,
        "chart": {"days": [f"{t:%Y-%m-%d}" for t in week.index], "close": [round(float(v), 2) for v in week]},
        "price": price, "day": f"{day:%Y-%m-%d}", "prev": _num(d.close.iloc[-2]) if len(d.close) > 1 else None,
        "shares": float(last["shares"]), "cap": float(cap), "ev": float(ev),
        "debt": float(last["debt"]), "cash": _num(last["cash"]), "liquid": float(last["liquid_assets"]), "deposits": float(last["customer_deposits"]), "netDebt": float(last["net_debt"]), "nci": nci,
        "debtProxy": bool(last["debt_proxy"]), "sharesAsOf": f"{last['as_of']:%Y-%m-%d}",
        "report": f"{int(last['year'])}년 {REPORT_KO[last['report']]}", "disclosed": f"{last['disclosed_at']:%Y-%m-%d}", "url": dart_url(last["rcept_no"]),
        "bps": float(last["equity_parent"] / last["shares"]), "base": base, "avgYears": [int(y) for y in recent],
        "past": past, "pastYears": [int(sales.index[0]), int(sales.index[-1])] if past is not None else None,
        "growth": None if past is None else round(min(max(past, GROWTH_RANGE[0]), GROWTH_RANGE[1]), 3),
        "block": block, "lender": bool(last["net_debt"] > last["equity_parent"]),
        "implied": {k: None if block or not base[k]["fcf"] else implied_growth(ev, base[k]["fcf"], r, gt) for k in base},
        "per": band(recent_m["per"]), "pbr": band(recent_m["pbr"]), "perNow": _num(m["per"].iloc[-1]), "pbrNow": _num(m["pbr"].iloc[-1]),
        "years": [row(x, f"{y}년", fcf_years[y]) for y, x in years.iterrows()] + [row(last, "최근 4개 분기", base["ttm"]["fcf"])],
        "checks": checks,
        "health": None if health is None else {**health, "peers": d.peers or [d.industry], "custom": bool(d.peers), "year": int(years.index[-1])},
        "healthWhy": None if health else f"비교할 회사가 {MIN_PEERS}곳이 안 되거나 필요한 숫자를 찾지 못해 점수를 매기지 않았습니다.",
    }


def stocks_payload(items: list[StockData], cfg: dict, *, sample: bool) -> dict:
    return {"sample": sample, "r": cfg["discount_rate"], "gt": cfg["terminal_growth"], "tax": cfg["tax_rate"], "bandYears": cfg["years"],
            "items": [stock_payload(d, cfg) for d in items]}
