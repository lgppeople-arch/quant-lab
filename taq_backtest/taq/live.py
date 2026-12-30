"""실제 데이터 로더: yfinance(가격) + FRED(매크로). 사용자 Mac 에서 실행한다.

나중에 quant-lab 의 data_pipeline(qdata)으로 바꿀 때는 이 파일 대신
MarketData.from_frames(prices, vix, putcall, macro) 에 같은 모양의 표를 넘기면 된다.
(qdata.fred.fetch_series 는 이미 date/value/release_date 컬럼을 준다.)
"""

from __future__ import annotations

import os
from datetime import date

import pandas as pd
import requests
from dotenv import load_dotenv

from .config import PROJECT_DIR
from .data import LISTING_DATES, MACRO_SERIES, MarketData, splice, synthesize_leveraged

YF_TICKERS = {"QQQ": "QQQ", "PSQ": "PSQ", "SGOV": "SGOV", "KOSPI_INV2X": "252670.KS",
              "KODEX200": "069500.KS", "KOSPI": "^KS11", "USDKRW": "KRW=X", "VIX": "^VIX"}
# FRED 빈티지를 쓰지 않을 때의 발표 시차 가정. (data_pipeline 의 fred 모듈은 ALFRED 최초 발표일을 쓴다)
RELEASE_LAG = {"WALCL": pd.Timedelta("1D"), "DTWEXBGS": pd.Timedelta("7D"),
               "BAA10Y": pd.offsets.BDay(2)}


def _yf_close(tickers: list[str], start: str, end: str | None) -> pd.DataFrame:
    import yfinance as yf

    df = yf.download(tickers, start=start, end=end, auto_adjust=True, progress=False)["Close"]
    return df if isinstance(df, pd.DataFrame) else df.to_frame(tickers[0])


def _fred(series: str, start: str, key: str) -> pd.DataFrame:
    r = requests.get("https://api.stlouisfed.org/fred/series/observations",
                     params={"series_id": series, "api_key": key, "file_type": "json", "observation_start": start},
                     timeout=30)
    r.raise_for_status()
    df = pd.DataFrame(r.json()["observations"])
    df["date"] = pd.to_datetime(df["date"])
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    df = df.dropna(subset=["value"])
    lag = RELEASE_LAG.get(series)
    df["release_date"] = df["date"] + lag if lag is not None else df["date"] + pd.offsets.BDay(1)
    return df[["date", "value", "release_date"]]


def kospi200_level(kodex200: pd.Series, kospi: pd.Series) -> pd.Series:
    """코스피200 대용 지수(한국 거래일 기준). KODEX 200 ETF 수익률을 쓰고, 없는 날은 코스피 지수로 메운다.
    Yahoo 의 ^KS200 은 과거 자료가 없고 KODEX 200 은 2009-04 부터 이어지므로 그 전은 코스피 지수가 대신한다."""
    ks = kospi.dropna()
    etf = kodex200.reindex(ks.index)
    ret = (etf / etf.shift(1) - 1).fillna(ks / ks.shift(1) - 1).fillna(0.0)  # 어제나 오늘 값이 비면 코스피로
    return (1 + ret).cumprod()


def load_live(start: str = "2005-01-01", end: str | None = None) -> MarketData:
    load_dotenv(PROJECT_DIR / ".env")
    key = os.environ.get("FRED_API_KEY", "").strip()
    if not key:
        raise SystemExit("FRED_API_KEY 가 없습니다. taq_backtest/.env 에 적어 주세요(.env.example 참고).")
    raw = _yf_close(list(YF_TICKERS.values()), start, end)
    raw = raw.rename(columns={v: k for k, v in YF_TICKERS.items()})
    empty = [YF_TICKERS[c] for c in YF_TICKERS if c not in raw or raw[c].notna().sum() < 2]
    if empty:  # 빈 자료를 수익률 0 으로 계산하고 지나가지 않도록 멈춘다
        raise SystemExit(f"Yahoo 에서 가격을 받지 못했습니다: {', '.join(empty)}. 잠시 뒤 다시 실행해 주세요.")
    us_days = raw["QQQ"].dropna().index
    px = raw.reindex(us_days).ffill()

    qqq_r = px["QQQ"].pct_change()
    k200_r = kospi200_level(raw["KODEX200"], raw["KOSPI"]).reindex(us_days, method="ffill").pct_change()
    tbill = _fred("DTB3", start, key)
    tb = tbill.set_index("date")["value"].reindex(us_days).ffill() / 100 / 252

    prices = pd.DataFrame(index=us_days)
    prices["QQQ"] = px["QQQ"]
    prices["USDKRW"] = px["USDKRW"]
    mask = pd.DataFrame(False, index=us_days, columns=["QQQ", "PSQ", "SGOV", "KOSPI_INV2X", "USDKRW"])
    for col, syn in [("PSQ", synthesize_leveraged(qqq_r, -1.0, 0.0095)),
                     ("KOSPI_INV2X", synthesize_leveraged(k200_r, -2.0, 0.0064)),
                     ("SGOV", tb - 0.0009 / 252)]:
        prices[col], mask[col] = splice(px[col], syn, LISTING_DATES[col])

    macro = {name: _fred(name, start, key) for name in MACRO_SERIES}
    putcall = None
    pc_path = os.environ.get("PUTCALL_CSV", "").strip()
    if pc_path:
        pc = pd.read_csv(pc_path, parse_dates=["date"]).set_index("date")["value"]
        putcall = pc
    return MarketData.from_frames(prices, px["VIX"], putcall, macro, mask, source=f"live {date.today():%Y-%m-%d}")
