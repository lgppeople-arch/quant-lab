"""데이터 인터페이스.

백테스트 엔진은 MarketData 하나만 받는다. 데이터를 어디서 가져오든(합성, yfinance·FRED,
나중에 data_pipeline) MarketData.from_frames(...) 로 같은 모양을 만들어 넘기면 된다.

가격(prices) 컬럼
  QQQ, PSQ, SGOV            : 달러 가격(배당 포함 수정주가)
  KOSPI_INV2X               : 원화 가격 (코스피200 선물 인버스 2X)
  USDKRW                    : 원/달러 환율 (1달러당 원)
매크로(macro): 이름 → DataFrame[date, value, release_date]
  DGS10, DFII10, T10YIE, BAA10Y, WALCL, DTWEXBGS
  release_date = 그 값을 처음 알 수 있게 된 날. 엔진은 release_date ≤ t 인 값만 t일에 쓴다.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

PRICE_COLUMNS = ["QQQ", "PSQ", "SGOV", "KOSPI_INV2X", "USDKRW"]
MACRO_SERIES = ["DGS10", "DFII10", "T10YIE", "BAA10Y", "WALCL", "DTWEXBGS"]

# 실제 상장일. 이전 구간은 일간 수익률로 합성한다.
LISTING_DATES = {"PSQ": "2006-06-21", "KOSPI_INV2X": "2016-09-22", "SGOV": "2020-05-26"}


@dataclass
class MarketData:
    prices: pd.DataFrame
    vix: pd.Series
    putcall: pd.Series | None
    macro: dict[str, pd.DataFrame]
    synthetic_mask: pd.DataFrame = field(default=None)  # True = 상장 전 합성 구간
    source: str = "unknown"

    @classmethod
    def from_frames(cls, prices, vix, putcall, macro, synthetic_mask=None, source="custom") -> MarketData:
        prices = prices.sort_index()
        missing = [c for c in PRICE_COLUMNS if c not in prices]
        if missing:
            raise ValueError(f"가격 컬럼이 없습니다: {missing}")
        for name in MACRO_SERIES:
            if name not in macro:
                raise ValueError(f"매크로 시계열이 없습니다: {name}")
            df = macro[name]
            if not {"date", "value", "release_date"} <= set(df.columns):
                raise ValueError(f"{name}: date, value, release_date 컬럼이 필요합니다")
            if (pd.to_datetime(df["release_date"]) < pd.to_datetime(df["date"])).any():
                raise ValueError(f"{name}: 발표일이 관측일보다 빠른 행이 있습니다")
        idx = prices.index
        mask = synthetic_mask if synthetic_mask is not None else pd.DataFrame(False, index=idx, columns=PRICE_COLUMNS)
        return cls(
            prices=prices[PRICE_COLUMNS].ffill(),
            vix=vix.reindex(idx).ffill(),
            putcall=None if putcall is None else putcall.reindex(idx).ffill(),
            macro={k: macro[k].copy() for k in MACRO_SERIES},
            synthetic_mask=mask.reindex(idx).fillna(False),
            source=source,
        )

    def truncate(self, end) -> MarketData:
        """end 시점에 실제로 알 수 있었던 데이터만 남긴다(누설 테스트용)."""
        end = pd.Timestamp(end)
        return MarketData(
            prices=self.prices.loc[:end],
            vix=self.vix.loc[:end],
            putcall=None if self.putcall is None else self.putcall.loc[:end],
            macro={k: v[pd.to_datetime(v["release_date"]) <= end] for k, v in self.macro.items()},
            synthetic_mask=self.synthetic_mask.loc[:end],
            source=self.source,
        )


# ------------------------------------------------------------------ 공통 도구
def asof(macro: pd.DataFrame, index: pd.DatetimeIndex) -> pd.Series:
    """각 거래일 t 에 release_date ≤ t 인 최신 값을 붙인다(발표 시차 반영)."""
    right = macro[["release_date", "value"]].copy()
    right["release_date"] = pd.to_datetime(right["release_date"])
    right = right.dropna().sort_values("release_date")
    left = pd.DataFrame({"date": index})
    merged = pd.merge_asof(left, right, left_on="date", right_on="release_date", direction="backward")
    return pd.Series(merged["value"].values, index=index, name=None)


def synthesize_leveraged(underlying_ret: pd.Series, leverage: float, fee_annual: float) -> pd.Series:
    """일일 리밸런싱 레버리지·인버스 ETF 의 일간 수익률 = 배수 × 기초 일간 수익률 - 일할 보수.
    매일 복리로 쌓이므로 변동성이 크면 '배수 × 기간수익률'보다 나빠진다(감가)."""
    return leverage * underlying_ret - fee_annual / 252.0


def splice(actual: pd.Series, synthetic_ret: pd.Series, listing: str) -> tuple[pd.Series, pd.Series]:
    """상장일 이전은 합성 수익률로 거꾸로 이어 붙인 가격을 만든다. (가격, 합성여부)를 돌려준다."""
    listing_ts = pd.Timestamp(listing)
    idx = synthetic_ret.index
    actual = actual.reindex(idx)
    first_actual = actual.loc[listing_ts:].first_valid_index()
    if first_actual is None:  # 실제 데이터가 전혀 없으면 전부 합성
        price = 100 * (1 + synthetic_ret.fillna(0)).cumprod()
        return price, pd.Series(True, index=idx)
    out = actual.copy()
    pre = idx < first_actual
    if pre.any():
        # P_t = P_first / Π_{s ∈ (t, first]} (1 + r_s)
        growth = (1 + synthetic_ret.fillna(0.0)).loc[:first_actual]
        tail = growth.iloc[::-1].cumprod().iloc[::-1].shift(-1).fillna(1.0)
        out.loc[pre] = actual.loc[first_actual] / tail.loc[idx[pre]].values
    return out.ffill(), pd.Series(idx < first_actual, index=idx)


def usd_returns(prices: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series, pd.Series]:
    """자산별 달러 수익률. 코스피 인버스는 (원화 수익률, 환율 수익률)도 따로 돌려준다."""
    p = prices
    local = p["KOSPI_INV2X"].pct_change()
    fx = p["USDKRW"].shift(1) / p["USDKRW"] - 1  # 원화 1단위의 달러 가치 변화
    rets = pd.DataFrame(
        {
            "QQQ": p["QQQ"].pct_change(),
            "PSQ": p["PSQ"].pct_change(),
            "SGOV": p["SGOV"].pct_change(),
            "KOSPI_INV2X": (1 + local) * (1 + fx) - 1,
        }
    )
    return rets.fillna(0.0), local.fillna(0.0), fx.fillna(0.0)


# ------------------------------------------------------------------ 합성 데이터
def _anchor_path(index: pd.DatetimeIndex, anchors: list[tuple[str, float]], noise: float, rng) -> pd.Series:
    pts = pd.Series({pd.Timestamp(d): v for d, v in anchors}).sort_index()
    base = pts.reindex(index.union(pts.index)).interpolate("time").reindex(index).ffill().bfill()
    ou = np.zeros(len(index))
    for i in range(1, len(index)):
        ou[i] = 0.97 * ou[i - 1] + rng.normal(0, noise)
    return base + ou


def synthetic_market(start: str = "2005-01-03", end: str = "2025-06-30", seed: int = 7) -> MarketData:
    """실제가 아닌 합성 시장 데이터. 위기·달러약세 국면의 '모양'만 흉내 낸다(수준은 실제와 다름)."""
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range(start, end)
    n = len(idx)

    mu = np.full(n, 0.0008)
    sig = np.full(n, 0.012)

    def regime(a, b, m, s):
        sel = (idx >= a) & (idx <= b)
        mu[sel], sig[sel] = m, s

    regime("2007-10-09", "2008-08-31", -0.0008, 0.018)
    regime("2008-09-01", "2009-03-09", -0.0040, 0.034)
    regime("2009-03-10", "2009-09-30", 0.0025, 0.020)
    regime("2018-10-01", "2018-12-24", -0.0022, 0.020)
    regime("2020-02-20", "2020-03-23", -0.0120, 0.050)
    regime("2020-03-24", "2020-06-30", 0.0055, 0.025)
    regime("2022-01-03", "2022-10-14", -0.0018, 0.020)  # 느린 하락장
    regime("2025-02-20", "2025-04-08", -0.0030, 0.028)
    qqq_r = pd.Series(mu + sig * rng.standard_normal(n), index=idx)
    qqq_r.iloc[0] = 0.0

    rv = qqq_r.rolling(20, min_periods=5).std().bfill() * np.sqrt(252) * 100
    vix = np.empty(n)
    vix[0] = 14
    for i in range(1, n):
        target = 0.95 * rv.iloc[i] + 2
        vix[i] = max(9.0, 0.85 * vix[i - 1] + 0.15 * target + rng.normal(0, 0.5) + 25 * max(-qqq_r.iloc[i], 0.0))
    vix = pd.Series(vix, index=idx)

    pc5 = qqq_r.rolling(5, min_periods=1).sum()
    putcall = (0.85 - 2.5 * pc5 + rng.normal(0, 0.07, n)).clip(0.4, 2.0)

    # 달러지수: 약세·강세 국면
    dmu = np.zeros(n)
    for a, b, m in [("2006-03-01", "2008-04-30", -0.00030), ("2008-08-01", "2009-03-09", 0.00060),
                    ("2017-01-03", "2018-01-31", -0.00040), ("2020-04-01", "2021-01-06", -0.00045),
                    ("2022-01-03", "2022-09-30", 0.00045), ("2025-01-15", "2025-06-30", -0.00050)]:
        dmu[(idx >= a) & (idx <= b)] = m
    dxy_r = dmu + 0.0030 * rng.standard_normal(n) - 0.05 * qqq_r.values
    dxy = pd.Series(100 * np.exp(np.cumsum(dxy_r)), index=idx)
    usdkrw = pd.Series(1100 * np.exp(np.cumsum(0.8 * dxy_r + 0.003 * rng.standard_normal(n))), index=idx)

    kospi_r = 0.6 * qqq_r + 0.009 * rng.standard_normal(n)

    real = _anchor_path(idx, [("2005-01-03", 1.8), ("2008-01-02", 1.5), ("2008-11-20", 3.0), ("2009-06-01", 1.7),
                              ("2012-12-31", -0.8), ("2013-12-31", 0.8), ("2019-12-31", 0.1), ("2020-08-03", -1.1),
                              ("2021-12-31", -1.0), ("2022-03-01", -0.8), ("2022-06-14", 0.7), ("2022-08-01", 0.1),
                              ("2022-10-20", 1.7), ("2023-10-19", 2.5), ("2025-06-30", 2.1)],
                        0.045, rng)
    bei = _anchor_path(idx, [("2005-01-03", 2.5), ("2008-06-30", 2.6), ("2008-12-15", 0.2), ("2010-01-04", 2.2),
                             ("2015-12-31", 1.6), ("2020-03-19", 0.9), ("2021-05-17", 2.5), ("2022-04-21", 3.0),
                             ("2023-06-30", 2.3), ("2025-06-30", 2.3)], 0.02, rng)
    hy = _anchor_path(idx, [("2005-01-03", 3.2), ("2007-06-01", 2.5), ("2008-12-15", 19.0), ("2009-12-31", 6.5),
                            ("2014-06-30", 3.3), ("2016-02-11", 8.0), ("2018-10-01", 3.2), ("2018-12-24", 5.3),
                            ("2020-02-19", 3.5), ("2020-03-23", 10.8), ("2021-06-30", 3.0), ("2022-07-05", 5.9),
                            ("2023-12-29", 3.4), ("2025-04-08", 4.5), ("2025-06-30", 3.0)], 0.04, rng).clip(lower=1.5)
    tbill = _anchor_path(idx, [("2005-01-03", 2.3), ("2007-06-29", 5.0), ("2008-12-31", 0.05), ("2015-12-15", 0.1),
                               ("2018-12-31", 2.4), ("2020-04-01", 0.1), ("2022-02-28", 0.3), ("2023-08-01", 5.4),
                               ("2025-06-30", 4.3)], 0.005, rng).clip(lower=0.0)
    wed = pd.date_range(start, end, freq="W-WED")
    walcl = _anchor_path(wed, [("2005-01-05", 800), ("2008-08-27", 900), ("2008-12-17", 2250), ("2014-10-29", 4500),
                               ("2017-10-25", 4450), ("2019-08-28", 3750), ("2020-06-10", 7100), ("2022-04-13", 8950),
                               ("2025-06-25", 6700)], 5.0, rng)

    # 상품 가격 (상장 전은 합성, 이후도 이 데이터에선 합성 + 소량의 추적오차)
    sgov_r = tbill / 100 / 252 - 0.0009 / 252
    psq_r = synthesize_leveraged(qqq_r, -1.0, 0.0095) + 0.0003 * rng.standard_normal(n)
    kinv_r = synthesize_leveraged(kospi_r, -2.0, 0.0064) + 0.0004 * rng.standard_normal(n)
    to_price = lambda r, p0: p0 * (1 + r).cumprod()
    prices = pd.DataFrame(
        {"QQQ": to_price(qqq_r, 40.0), "PSQ": to_price(psq_r, 60.0), "SGOV": to_price(sgov_r, 100.0),
         "KOSPI_INV2X": to_price(kinv_r, 10000.0), "USDKRW": usdkrw},
        index=idx,
    )
    mask = pd.DataFrame(False, index=idx, columns=PRICE_COLUMNS)
    for col, d in LISTING_DATES.items():
        mask[col] = idx < pd.Timestamp(d)

    def daily_macro(series: pd.Series) -> pd.DataFrame:
        return pd.DataFrame({"date": series.index, "value": series.values,
                             "release_date": series.index + pd.offsets.BDay(1)})

    macro = {
        "DFII10": daily_macro(real.round(2)),
        "T10YIE": daily_macro(bei.round(2)),
        "DGS10": daily_macro((real + bei).round(2)),
        "BAA10Y": daily_macro((hy / 3).round(2)),  # Baa 스프레드는 하이일드의 약 1/3 폭으로 움직인다
        # 수요일 값 → 목요일 발표
        "WALCL": pd.DataFrame({"date": wed, "value": walcl.values, "release_date": wed + pd.Timedelta("1D")}),
        # 주간 발표(다음 월요일)
        "DTWEXBGS": pd.DataFrame({"date": idx, "value": dxy.values,
                                  "release_date": idx + pd.offsets.Week(weekday=0)}),
    }
    return MarketData.from_frames(prices, vix, putcall, macro, mask, source="synthetic")
