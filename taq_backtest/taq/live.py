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
              "KOSPI200": "^KS200", "USDKRW": "KRW=X", "VIX": "^VIX"}
# FRED 빈티지를 쓰지 않을 때의 발표 시차 가정. (data_pipeline 의 fred 모듈은 ALFRED 최초 발표일을 쓴다)
RELEASE_LAG = {"WALCL": pd.Timedelta("1D"), "DTWEXBGS": pd.Timedelta("7D")}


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


def load_live(start: str = "2005-01-01", end: str | None = None) -> MarketData:
    load_dotenv(PROJECT_DIR / ".env")
    key = os.environ.get("FRED_API_KEY", "").strip()
    if not key:
        raise SystemExit("FRED_API_KEY 가 없습니다. taq_backtest/.env 에 적어 주세요(.env.example 참고).")
    raw = _yf_close(list(YF_TICKERS.values()), start, end)
    raw = raw.rename(columns={v: k for k, v in YF_TICKERS.items()})
    us_days = raw["QQQ"].dropna().index
    px = raw.reindex(us_days).ffill()

    qqq_r = px["QQQ"].pct_change()
    k200_r = px["KOSPI200"].pct_change()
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
