"""회사 하나의 밸류에이션 요약을 만든다: 자료 → 가정 → DCF → 민감도 → 상대가치.

AI 에이전트가 쓸 때:  from qdata.valuation import value_company
                      rep = value_company("005930")      # 표(DataFrame)들을 담은 객체
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import pandas as pd

from . import dart, krx
from .dcf import DCFInputs, DCFResult, run_dcf, sensitivity
from .financials import annual_metrics
from .relative import band_table, ev_ebitda_series

# 자료로 계산할 수 없는 값의 기본 가정. 모두 CLI 옵션으로 바꿀 수 있다.
DEFAULT_WACC = 0.08
DEFAULT_TERMINAL_GROWTH = 0.01
DEFAULT_TAX_RATE = 0.22
LOOKBACK_YEARS = 3


@dataclass
class ValuationReport:
    stock_code: str
    corp_name: str
    as_of: pd.Timestamp
    price: float
    assumptions: pd.DataFrame     # 항목, 값, 근거
    history: pd.DataFrame         # 연도별 핵심 지표(원)
    dcf: DCFResult
    sensitivity: pd.DataFrame     # 주당가치, 행=WACC 열=g
    bands: pd.DataFrame           # PER/PBR/EV/EBITDA 밴드
    sample: bool = False

    @property
    def upside(self) -> float:
        return self.dcf.per_share / self.price - 1 if self.price else float("nan")


def _avg(series: pd.Series) -> float:
    s = series.dropna()
    return float(s.mean()) if not s.empty else float("nan")


def derive_inputs(metrics: pd.DataFrame, shares: float, overrides: dict | None = None) -> tuple[DCFInputs, pd.DataFrame]:
    """과거 재무에서 DCF 입력값을 만든다. 근거(자료/가정)를 함께 돌려준다."""
    o = {k: v for k, v in (overrides or {}).items() if v is not None}
    recent = metrics.tail(LOOKBACK_YEARS)
    last = metrics.iloc[-1]
    span = f"FY{recent.index.min()}~FY{recent.index.max()}"
    rows: list[tuple[str, float, str]] = []

    def pick(key: str, label: str, computed: float, basis: str, fallback: float | None = None) -> float:
        if key in o:
            rows.append((label, float(o[key]), "사용자 지정"))
            return float(o[key])
        if pd.notna(computed):
            rows.append((label, computed, basis))
            return computed
        if fallback is None:
            raise ValueError(f"{label} 을(를) 재무자료에서 계산할 수 없습니다. 옵션으로 직접 넣어 주세요.")
        rows.append((label, fallback, "가정(자료 없음 → 기본값)"))
        return fallback

    first, n = metrics["revenue"].tail(LOOKBACK_YEARS + 1).iloc[0], min(LOOKBACK_YEARS, len(metrics) - 1)
    cagr = (last["revenue"] / first) ** (1 / n) - 1 if n > 0 and first > 0 else float("nan")
    tax_series = recent["income_tax"] / recent["pretax_income"]
    tax = _avg(tax_series.where((tax_series > 0) & (tax_series < 0.5)))

    revenue = float(last["revenue"])
    rows.append(("기준 매출(원)", revenue, f"DART FY{metrics.index[-1]} 사업보고서"))
    inp = DCFInputs(
        revenue=revenue,
        revenue_growth=pick("growth", "매출 성장률", cagr, f"{span} 매출 연평균 성장률"),
        ebit_margin=pick("margin", "영업이익률", _avg(recent["operating_income"] / recent["revenue"]), f"{span} 평균"),
        tax_rate=pick("tax", "법인세율", tax, f"{span} 유효세율 평균", DEFAULT_TAX_RATE),
        capex_pct=pick("capex", "Capex/매출", _avg(recent["capex"] / recent["revenue"]), f"{span} 평균"),
        da_pct=pick("da", "감가상각/매출", _avg(recent["da"] / recent["revenue"]), f"{span} 평균"),
        nwc_pct=pick("nwc", "순운전자본/매출", float(last["nwc"] / last["revenue"]), f"FY{metrics.index[-1]}"),
        wacc=pick("wacc", "WACC", float("nan"), "", DEFAULT_WACC),
        terminal_growth=pick("g", "영구성장률", float("nan"), "", DEFAULT_TERMINAL_GROWTH),
        net_debt=float(last["net_debt"]),
        shares=float(shares),
        years=int(o.get("years", 5)),
        base_nwc=float(last["nwc"]) if pd.notna(last["nwc"]) else None,
    )
    rows.append(("순차입금(원)", inp.net_debt, f"DART FY{metrics.index[-1]} (차입금+사채-현금-단기금융자산, 리스부채 제외)"))
    rows.append(("주식수", inp.shares, "KRX 상장주식수(기준일)"))
    table = pd.DataFrame(rows, columns=["항목", "값", "근거"])
    return inp, table


def build_report(stock_code: str, corp_name: str, fin: pd.DataFrame, daily: pd.DataFrame,
                 overrides: dict | None = None, as_of: str | None = None, sample: bool = False) -> ValuationReport:
    daily = daily.sort_values("date")
    as_of_ts = pd.Timestamp(as_of) if as_of else daily["date"].max()
    daily = daily[daily["date"] <= as_of_ts]
    if daily.empty:
        raise ValueError("기준일까지의 주가 데이터가 없습니다")
    # 기준일까지 공시된 재무만 쓴다
    fin = fin[fin["disclosed_at"] <= as_of_ts]
    metrics = annual_metrics(fin)
    if metrics.empty:
        raise ValueError("기준일까지 공시된 사업보고서 재무가 없습니다")
    last_row = daily.iloc[-1]
    inp, assumptions = derive_inputs(metrics, float(last_row["shares"]), overrides)
    result = run_dcf(inp)
    sens = sensitivity(inp)
    hist = daily[["date", "per", "pbr"]].copy()
    ev = ev_ebitda_series(daily, metrics)
    hist["ev_ebitda"] = ev.reindex(pd.DatetimeIndex(hist["date"])).values
    bands = band_table(hist, years=5, as_of=as_of_ts)
    return ValuationReport(
        stock_code=stock_code, corp_name=corp_name, as_of=as_of_ts, price=float(last_row["close"]),
        assumptions=assumptions, history=metrics, dcf=result, sensitivity=sens, bands=bands, sample=sample,
    )


def value_company(stock_code: str, *, sample: bool = False, overrides: dict | None = None,
                  as_of: str | None = None) -> ValuationReport:
    """종목코드 하나로 밸류에이션. sample=True 면 네트워크 없이 합성 데이터를 쓴다."""
    if sample:
        from . import sample as sm

        codes = sm.corp_codes()
        code = stock_code or sm.SAMPLE_STOCK_CODE
        corp_code = dart.find_corp_code(code, codes)
        return build_report(code, dart.corp_name(corp_code, codes), sm.financials(), sm.daily(),
                            overrides, as_of, sample=True)
    codes = dart.load_corp_codes()
    corp_code = dart.find_corp_code(stock_code, codes)
    fin = dart.fetch_financials_range(stock_code, dart.default_years(6))
    end = pd.Timestamp(as_of).date() if as_of else date.today()
    daily = krx.fetch_daily(stock_code, (pd.Timestamp(end) - pd.DateOffset(years=5)).date(), end)
    return build_report(stock_code, dart.corp_name(corp_code, codes), fin, daily, overrides, as_of)
