"""한국은행 ECOS 수집: 기준금리, 국고채 3년·10년, 원/달러 환율(일별).

발표일(available_date) 가정: ECOS 는 시계열별 발표일을 주지 않는다.
일별 시장금리·환율은 당일 장 마감 후 집계되므로 보수적으로 "다음 영업일"부터 사용 가능하다고 본다.

통계코드는 ECOS '통계코드검색'(StatisticItemList)으로 확인한 값을 쓰되,
코드가 바뀌면 SERIES 만 고치면 된다. (README 의 확인 방법 참고)
"""

from __future__ import annotations

from datetime import date

import pandas as pd
from pandas.tseries.offsets import BDay

from . import cache, http
from .config import get_api_key

BASE_URL = "https://ecos.bok.or.kr/api"
PAGE_SIZE = 10000

SERIES = {
    "base_rate": {"stat": "722Y001", "cycle": "D", "item": "0101000", "name": "한국은행 기준금리"},
    "ktb_3y": {"stat": "817Y002", "cycle": "D", "item": "010200000", "name": "국고채(3년)"},
    "ktb_10y": {"stat": "817Y002", "cycle": "D", "item": "010210000", "name": "국고채(10년)"},
    "usdkrw": {"stat": "731Y001", "cycle": "D", "item": "0000001", "name": "원/미국달러(매매기준율)"},
}
COLUMNS = ["date", "series", "value", "unit", "available_date", "release_date_source"]

_limiter = http.RateLimiter(0.5)


class EcosError(RuntimeError):
    pass


def _request(url: str):
    return http.get(url, source="ecos", limiter=_limiter)


def parse(payload: dict, series: str) -> pd.DataFrame:
    """StatisticSearch JSON → 표. '데이터 없음'(INFO-200)은 빈 표."""
    if "StatisticSearch" not in payload:
        result = payload.get("RESULT", {})
        code = result.get("CODE", "")
        if code == "INFO-200":
            return pd.DataFrame(columns=COLUMNS)
        raise EcosError(f"ECOS 오류 {code}: {result.get('MESSAGE', '')}")
    rows = payload["StatisticSearch"].get("row", [])
    if not rows:
        return pd.DataFrame(columns=COLUMNS)
    df = pd.DataFrame(rows)
    out = pd.DataFrame(
        {
            "date": pd.to_datetime(df["TIME"], format="%Y%m%d"),
            "series": series,
            "value": pd.to_numeric(df["DATA_VALUE"], errors="coerce"),
            "unit": df.get("UNIT_NAME"),
        }
    )
    out["available_date"] = out["date"] + BDay(1)
    out["release_date_source"] = "estimated_next_bday"
    return out.dropna(subset=["value"]).sort_values("date").reset_index(drop=True)[COLUMNS]


def _download(series: str, start: date, end: date) -> pd.DataFrame:
    spec = SERIES[series]
    key = get_api_key("ECOS_API_KEY")
    frames, first = [], 1
    while True:
        last = first + PAGE_SIZE - 1
        url = (
            f"{BASE_URL}/StatisticSearch/{key}/json/kr/{first}/{last}/"
            f"{spec['stat']}/{spec['cycle']}/{start:%Y%m%d}/{end:%Y%m%d}/{spec['item']}"
        )
        page = parse(_request(url).json(), series)
        frames.append(page)
        if len(page) < PAGE_SIZE:
            break
        first = last + 1
    frames = [f for f in frames if not f.empty]
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=COLUMNS)


def fetch_series(series: str, start: str | date, end: str | date | None = None, *, refresh: bool = False) -> pd.DataFrame:
    """series: base_rate / ktb_3y / ktb_10y / usdkrw"""
    if series not in SERIES:
        raise KeyError(f"알 수 없는 ECOS 시계열 {series}. 가능: {list(SERIES)}")
    return cache.update_timeseries("ecos", series, lambda s, e: _download(series, s, e), start, end, refresh=refresh)


def fetch_all(start: str | date, end: str | date | None = None) -> dict[str, pd.DataFrame]:
    return {name: fetch_series(name, start, end) for name in SERIES}
