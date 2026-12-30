"""비교·국면 분석·walk-forward·인버스 감가·환율 분해."""

from __future__ import annotations

import itertools
from dataclasses import dataclass

import numpy as np
import pandas as pd

from .config import set_path, version_params
from .data import MarketData, asof, usd_returns
from .engine import BacktestResult, simulate
from .metrics import perf_metrics, period_stats
from .signals import target_weights

WARMUP_DAYS = 260  # 1년 분위수 계산에 필요한 초기 구간은 평가에서 제외


def cost_bps(cfg: dict) -> float:
    return float(cfg["costs"]["commission_bps"] + cfg["costs"]["slippage_bps"])


def run_version(data: MarketData, cfg: dict, version: str, name: str | None = None) -> BacktestResult:
    params = version_params(cfg, version)
    tgt, diag = target_weights(data, cfg, params)
    res = simulate(data, tgt, cost_bps(cfg), cfg.get("execution_lag_days", 1), name or version)
    res.diag = diag
    return res


def eval_start(data: MarketData) -> pd.Timestamp:
    return data.prices.index[min(WARMUP_DAYS, len(data.prices) - 1)]


def summary_table(results: list[BacktestResult], data: MarketData, start=None, end=None) -> pd.DataFrame:
    start = start or eval_start(data)
    rets, _, _ = usd_returns(data.prices)
    rf = rets["SGOV"]
    rows = {}
    for res in results:
        r = res.returns.loc[start:end]
        rows[res.name] = perf_metrics(r, rf, res.turnover, res.weights["QQQ"])
    return pd.DataFrame(rows).T


def stress_table(results: list[BacktestResult], periods: list[dict]) -> pd.DataFrame:
    rows = []
    for p in periods:
        for res in results:
            st = period_stats(res.returns, p["start"], p["end"])
            rows.append({"구간": p["name"], "기간": f"{p['start']} ~ {p['end']}", "전략": res.name, **st})
    return pd.DataFrame(rows)


def dollar_weak_periods(data: MarketData, window: int, threshold: float, min_days: int) -> list[dict]:
    """광의 달러지수 window 영업일 변화율 ≤ threshold 인 날이 min_days 이상 이어진 구간(사후 분석용)."""
    dxy = asof(data.macro["DTWEXBGS"].assign(release_date=data.macro["DTWEXBGS"]["date"]), data.prices.index)
    chg = dxy / dxy.shift(window) - 1
    weak = (chg <= threshold).fillna(False)
    periods = []
    grp = (weak != weak.shift()).cumsum()
    for _, block in weak.groupby(grp):
        if block.iloc[0] and len(block) >= min_days:
            # 하락이 시작된 시점(window 영업일 전)부터 구간이 끝날 때까지
            i0 = max(data.prices.index.get_loc(block.index[0]) - window, 0)
            periods.append({"name": f"달러약세 {data.prices.index[i0]:%Y-%m}~{block.index[-1]:%Y-%m}",
                            "start": f"{data.prices.index[i0]:%Y-%m-%d}", "end": f"{block.index[-1]:%Y-%m-%d}"})
    return periods


def krw_returns(res: BacktestResult, data: MarketData) -> pd.Series:
    """원화 투자자 관점 수익률: 달러 수익률 × 원/달러 변화."""
    usdkrw = data.prices["USDKRW"]
    fx = usdkrw / usdkrw.shift(1) - 1
    return (1 + res.returns) * (1 + fx.fillna(0)) - 1


def dollar_weak_table(results: list[BacktestResult], data: MarketData, periods: list[dict]) -> pd.DataFrame:
    rows = []
    for p in periods:
        krw_fx = data.prices["USDKRW"].loc[p["start"]:p["end"]]
        fx_chg = krw_fx.iloc[-1] / krw_fx.iloc[0] - 1 if len(krw_fx) > 1 else np.nan
        for res in results:
            usd = period_stats(res.returns, p["start"], p["end"])
            krw = period_stats(krw_returns(res, data), p["start"], p["end"])
            rows.append({"구간": p["name"], "전략": res.name, "달러 수익률": usd["수익률"], "원화 수익률": krw["수익률"],
                         "원화 MDD": krw["MDD"], "원/달러 변화": fx_chg})
    return pd.DataFrame(rows)


def fx_attribution(res: BacktestResult, start=None) -> pd.DataFrame:
    """코스피 인버스 기여를 원화 수익과 환율 효과로 나눈다(단순 합산, 연도별)."""
    c = res.contrib.loc[start:, ["KOSPI_INV2X", "KOSPI_local", "KOSPI_fx"]]
    held = res.weights.loc[start:, "KOSPI_INV2X"] > 0
    out = c.groupby(c.index.year).sum()
    out["보유일수"] = held.groupby(held.index.year).sum()
    out.columns = ["달러 기준 기여", "원화 수익 기여", "환율 효과", "보유일수"]
    return out[out["보유일수"] > 0]


def inverse_decay_table(data: MarketData, cfg: dict) -> pd.DataFrame:
    """연도별: 인버스 ETF 실제(일일 복리) 수익률 vs '배수 × 기초자산 연수익률'. 차이 = 변동성 감가 + 보수."""
    p = data.prices
    rets, kr_local, _ = usd_returns(p)
    # 코스피200 기초 수익률은 원화 인버스 가격에서 역산할 수 없어 합성·실제 가격 모두 ETF 자체만 비교한다.
    rows = []
    for year, g in p.groupby(p.index.year):
        if len(g) < 100:
            continue
        q = g["QQQ"].iloc[-1] / g["QQQ"].iloc[0] - 1
        psq = g["PSQ"].iloc[-1] / g["PSQ"].iloc[0] - 1
        vol = rets["QQQ"].loc[g.index].std() * np.sqrt(252)
        rows.append({"연도": year, "QQQ": q, "PSQ 실제": psq, "-1×QQQ": -q, "차이(실제-단순)": psq - (-q),
                     "QQQ 변동성": vol, "PSQ 합성구간": bool(data.synthetic_mask["PSQ"].loc[g.index].any())})
    return pd.DataFrame(rows).set_index("연도")


def yearly_returns(results: list[BacktestResult], start=None) -> pd.DataFrame:
    df = pd.DataFrame({r.name: r.returns.loc[start:] for r in results})
    return df.groupby(df.index.year).apply(lambda g: (1 + g).prod() - 1)


# ------------------------------------------------------------------ walk-forward
@dataclass
class WalkForwardResult:
    oos: BacktestResult
    choices: pd.DataFrame       # 검증 연도별 선택된 파라미터와 학습·검증 샤프
    n_combos: int


def _grid(cfg: dict) -> list[dict]:
    grid = cfg["walk_forward"]["grid"]
    keys = list(grid)
    return [dict(zip(keys, vals)) for vals in itertools.product(*(grid[k] for k in keys))]


def walk_forward(data: MarketData, cfg: dict) -> WalkForwardResult:
    """보완 버전 파라미터를 과거 train_years 년 샤프로 고르고, 다음 test_years 년에 적용해 이어 붙인다.
    신호는 과거 데이터만 쓰므로(누설 테스트로 확인) 조합별 전체 기간 목표비중을 한 번 계산해 연도별로 잘라 쓴다."""
    wf = cfg["walk_forward"]
    combos = _grid(cfg)
    rets, _, _ = usd_returns(data.prices)
    rf = rets["SGOV"]
    targets, results = [], []
    for combo in combos:
        c = cfg
        for k, v in combo.items():
            c = set_path(c, f"improved.{k}", v)
        params = version_params(c, "improved")
        tgt, _ = target_weights(data, c, params)
        targets.append(tgt)
        results.append(simulate(data, tgt, cost_bps(cfg), cfg.get("execution_lag_days", 1)))

    first_year = eval_start(data).year + (1 if eval_start(data).month > 1 else 0)
    last_year = data.prices.index[-1].year
    stitched = pd.DataFrame(index=data.prices.index, columns=targets[0].columns, dtype=float)
    rows = []
    for test_year in range(first_year + wf["train_years"], last_year + 1, wf["test_years"]):
        tr = (f"{test_year - wf['train_years']}-01-01", f"{test_year - 1}-12-31")
        te = (f"{test_year}-01-01", f"{test_year + wf['test_years'] - 1}-12-31")
        sharpes = [perf_metrics(r.returns.loc[tr[0]:tr[1]], rf).get("샤프", np.nan) for r in results]
        best = int(np.nanargmax(sharpes))
        stitched.loc[te[0]:te[1]] = targets[best].loc[te[0]:te[1]].values
        oos_sh = perf_metrics(results[best].returns.loc[te[0]:te[1]], rf).get("샤프", np.nan)
        rows.append({"검증연도": test_year, **combos[best], "학습 샤프": sharpes[best], "검증 샤프": oos_sh})
    start = f"{first_year + wf['train_years']}-01-01"
    stitched = stitched.loc[start:]
    full_idx = data.prices.index
    stitched = stitched.reindex(full_idx)
    oos = simulate(data, stitched, cost_bps(cfg), cfg.get("execution_lag_days", 1), "보완(walk-forward)")
    oos.returns = oos.returns.loc[start:]
    return WalkForwardResult(oos=oos, choices=pd.DataFrame(rows), n_combos=len(combos))
