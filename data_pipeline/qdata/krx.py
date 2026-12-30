"""KRX 수집(pykrx): 주가·시가총액·상장주식수·PER·PBR 일별 데이터.

- KRX 정보데이터시스템이 로그인을 요구하게 바뀌어, pykrx 1.2+ 는 환경변수 KRX_ID / KRX_PW 로 로그인한다.
  (.env 에 적어 두면 된다. 없으면 pykrx 가 "KRX 로그인 실패"를 출력하고 데이터가 비어 올 수 있다.)

- available_date: KRX 일별 데이터는 장 마감 후 확정되므로 그날 종가 이후 사용 가능(= date).
  백테스트에서는 t일 값을 t+1일 체결에 쓰면 된다.
"""

from __future__ import annotations

from datetime import date

import pandas as pd

from . import cache, http
from .config import load_env

_limiter = http.RateLimiter(1.0)  # KRX 서버 부담을 줄이려 1초 간격

RENAME = {
    "시가": "open", "고가": "high", "저가": "low", "종가": "close", "거래량": "volume",
    "거래대금": "trading_value", "등락률": "change_pct",
    "시가총액": "market_cap", "상장주식수": "shares",
    "BPS": "bps", "PER": "per", "PBR": "pbr", "EPS": "eps", "DIV": "div_yield", "DPS": "dps",
}
COLUMNS = [
    "date", "ticker", "open", "high", "low", "close", "volume", "trading_value",
    "market_cap", "shares", "bps", "per", "pbr", "eps", "div_yield", "dps", "available_date",
]


def _pykrx_stock():
    """pykrx 를 불러온다. pykrx 1.2+ 는 import 할 때 .env 의 KRX_ID/KRX_PW 로 KRX 에 로그인한다."""
    import warnings

    load_env()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        from pykrx import stock
    return stock


def combine(ticker: str, ohlcv: pd.DataFrame, cap: pd.DataFrame, fundamental: pd.DataFrame) -> pd.DataFrame:
    """pykrx 의 세 표(인덱스=날짜, 한글 컬럼)를 하나로 합친다."""
    frames = []
    for raw in (ohlcv, cap, fundamental):
        if raw is None or raw.empty:
            continue
        f = raw.rename(columns=RENAME).copy()
        f.index = pd.to_datetime(f.index)
        f.index.name = "date"
        frames.append(f)
    if not frames:
        return pd.DataFrame(columns=COLUMNS)
    merged = frames[0]
    for f in frames[1:]:
        merged = merged.join(f[[c for c in f.columns if c not in merged.columns]], how="outer")
    merged = merged.reset_index()
    merged["ticker"] = ticker
    for col in COLUMNS:
        if col not in merged:
            merged[col] = float("nan")
    # pykrx 는 적자 등으로 계산 불가한 PER/PBR 을 0 으로 준다 → 결측 처리
    for col in ("per", "pbr"):
        merged.loc[merged[col] <= 0, col] = float("nan")
    merged["available_date"] = merged["date"]
    return merged[COLUMNS].sort_values("date").reset_index(drop=True)


def _download(ticker: str, start: date, end: date) -> pd.DataFrame:
    stock = _pykrx_stock()
    s, e = start.strftime("%Y%m%d"), end.strftime("%Y%m%d")

    def call(fn):
        def once():
            _limiter.wait()
            return fn(s, e, ticker)

        return http.call_with_retry(once, source="krx")

    ohlcv = call(stock.get_market_ohlcv)
    cap = call(stock.get_market_cap)
    fundamental = call(stock.get_market_fundamental)
    return combine(ticker, ohlcv, cap, fundamental)


def fetch_daily(ticker: str, start: str | date, end: str | date | None = None, *, refresh: bool = False) -> pd.DataFrame:
    """종목 하나의 일별 데이터. 이미 받은 기간은 캐시에서 읽는다."""
    ticker = str(ticker).zfill(6)
    return cache.update_timeseries(
        "krx", f"daily_{ticker}", lambda s, e: _download(ticker, s, e), start, end, refresh=refresh
    )
