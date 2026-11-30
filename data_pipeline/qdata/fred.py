"""FRED 수집: DGS10, DFII10, T10YIE, BAMLH0A0HYM2, VIXCLS, WALCL, DTWEXBGS.

발표일(release_date):
- ALFRED(빈티지) 기능으로 각 관측치의 '최초 발표값'과 그 발표일(realtime_start)을 받는다
  (output_type=4: Initial Release Only). 백테스트는 release_date 이후에만 그 값을 쓸 수 있다.
- FRED 가 빈티지를 기록하기 전의 오래된 관측치는 realtime_start 가 실제 발표일보다 훨씬 늦게 찍힌다.
  관측일과 30일 넘게 차이 나면 시리즈별 통상 시차로 추정하고 release_date_source='estimated' 로 표시한다.
"""

from __future__ import annotations

from datetime import date

import pandas as pd
from pandas.tseries.offsets import BDay

from . import cache, http
from .config import get_api_key

BASE_URL = "https://api.stlouisfed.org/fred/series/observations"
SERIES = {
    "DGS10": "미 국채 10년 금리",
    "DFII10": "미 10년 실질금리(TIPS)",
    "T10YIE": "미 10년 기대인플레이션(BEI)",
    "BAMLH0A0HYM2": "미 하이일드 스프레드(ICE BofA)",
    "VIXCLS": "VIX 종가",
    "WALCL": "연준 총자산(주간, 수요일 기준)",
    "DTWEXBGS": "명목 광의 달러지수",
}
# 빈티지가 없을 때 쓰는 통상 발표 시차(가정). WALCL: 수요일 값 → 목요일 발표.
# DTWEXBGS: H.10 주간 발표라 최대 1주 지연 → 7일로 보수적으로.
FALLBACK_LAG = {"WALCL": pd.Timedelta("1D"), "DTWEXBGS": pd.Timedelta("7D")}
DEFAULT_LAG = BDay(1)
MAX_PLAUSIBLE_GAP_DAYS = 30
PAGE_LIMIT = 100000
COLUMNS = ["date", "series", "value", "release_date", "release_date_source"]

_limiter = http.RateLimiter(0.6)  # FRED 한도: 분당 120회


def _request(params: dict) -> dict:
    full = {"api_key": get_api_key("FRED_API_KEY"), "file_type": "json", **params}
    return http.get(BASE_URL, full, source="fred", limiter=_limiter).json()


def _fallback_release(series: str, dates: pd.Series) -> pd.Series:
    lag = FALLBACK_LAG.get(series, DEFAULT_LAG)
    return dates + lag


def parse(payload: dict, series: str) -> pd.DataFrame:
    obs = payload.get("observations", [])
    if not obs:
        return pd.DataFrame(columns=COLUMNS)
    df = pd.DataFrame(obs)
    out = pd.DataFrame(
        {
            "date": pd.to_datetime(df["date"]),
            "series": series,
            "value": pd.to_numeric(df["value"], errors="coerce"),  # '.' = 결측
        }
    )
    if "realtime_start" in df:
        rt = pd.to_datetime(df["realtime_start"], errors="coerce")
    else:
        rt = pd.Series(pd.NaT, index=df.index)
    gap = (rt - out["date"]).dt.days
    ok = rt.notna() & (gap >= 0) & (gap <= MAX_PLAUSIBLE_GAP_DAYS)
    out["release_date"] = rt.where(ok, _fallback_release(series, out["date"]))
    out["release_date_source"] = ok.map({True: "alfred", False: "estimated"})
    out = out.dropna(subset=["value"])
    # 최초 발표값만 남긴다(같은 날짜가 여러 줄이면 가장 이른 발표).
    out = out.sort_values(["date", "release_date"]).drop_duplicates("date", keep="first")
    return out.reset_index(drop=True)[COLUMNS]


def _download(series: str, start: date, end: date) -> pd.DataFrame:
    base = {
        "series_id": series,
        "observation_start": start.isoformat(),
        "observation_end": end.isoformat(),
        "limit": PAGE_LIMIT,
    }
    vintage = {"realtime_start": "1776-07-04", "realtime_end": "9999-12-31", "output_type": 4}
    frames, offset = [], 0
    while True:
        try:
            payload = _request({**base, **vintage, "offset": offset})
        except http.HttpError as exc:
            if exc.status != 400 or not vintage:
                raise
            vintage = {}  # 빈티지 조회가 안 되는 시리즈 → 현재값 + 추정 발표일
            continue
        frames.append(parse(payload, series))
        count = len(payload.get("observations", []))
        if count < PAGE_LIMIT:
            break
        offset += PAGE_LIMIT
    frames = [f for f in frames if not f.empty]
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=COLUMNS)


def fetch_series(series: str, start: str | date, end: str | date | None = None, *, refresh: bool = False) -> pd.DataFrame:
    if series not in SERIES:
        raise KeyError(f"수집 대상이 아닌 FRED 시리즈 {series}. 가능: {list(SERIES)}")
    return cache.update_timeseries("fred", series, lambda s, e: _download(series, s, e), start, end, refresh=refresh)


def fetch_all(start: str | date, end: str | date | None = None) -> dict[str, pd.DataFrame]:
    return {s: fetch_series(s, start, end) for s in SERIES}
