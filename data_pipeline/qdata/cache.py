"""parquet 캐시. 이미 받은 기간은 다시 받지 않는다.

시계열 캐시 규칙
- 데이터: <cache>/<source>/<key>.parquet
- 메타:   <cache>/<source>/<key>.meta.json  {"covered_start": "YYYY-MM-DD"}
- 앞쪽: 요청 시작일이 covered_start 보다 이르면 그 구간만 받는다.
- 뒤쪽: 캐시에 있는 마지막 날짜 다음 날부터만 받는다(아직 발표 안 된 날은 다음에 다시 시도).
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from .config import cache_dir

Fetcher = Callable[[date, date], pd.DataFrame]


def _safe(key: str) -> str:
    return re.sub(r"[^0-9A-Za-z_.-]", "_", key)


def path_for(source: str, key: str) -> Path:
    folder = cache_dir() / _safe(source)
    folder.mkdir(parents=True, exist_ok=True)
    return folder / f"{_safe(key)}.parquet"


def read(source: str, key: str) -> pd.DataFrame | None:
    path = path_for(source, key)
    return pd.read_parquet(path) if path.exists() else None


def write(source: str, key: str, df: pd.DataFrame) -> Path:
    path = path_for(source, key)
    df.to_parquet(path, index=False)
    return path


def _meta_path(source: str, key: str) -> Path:
    return path_for(source, key).with_suffix(".meta.json")


def _read_meta(source: str, key: str) -> dict:
    p = _meta_path(source, key)
    return json.loads(p.read_text()) if p.exists() else {}


def _write_meta(source: str, key: str, meta: dict) -> None:
    _meta_path(source, key).write_text(json.dumps(meta))


def to_date(value: str | date | pd.Timestamp | None, default: date | None = None) -> date:
    if value is None:
        if default is None:
            raise ValueError("날짜가 필요합니다")
        return default
    return pd.Timestamp(value).date()


def update_timeseries(
    source: str,
    key: str,
    fetch: Fetcher,
    start: str | date,
    end: str | date | None = None,
    *,
    date_col: str = "date",
    refresh: bool = False,
) -> pd.DataFrame:
    """캐시에 없는 기간만 fetch(start, end) 로 받아 합치고, [start, end] 구간을 돌려준다."""
    start_d = to_date(start)
    end_d = to_date(end, default=date.today())
    if start_d > end_d:
        raise ValueError(f"시작일 {start_d} 이 종료일 {end_d} 보다 늦습니다")

    cached = None if refresh else read(source, key)
    meta = {} if refresh else _read_meta(source, key)
    parts: list[pd.DataFrame] = []
    covered_start = start_d

    if cached is None or cached.empty:
        parts.append(fetch(start_d, end_d))
        cached = None
    else:
        cached[date_col] = pd.to_datetime(cached[date_col])
        parts.append(cached)
        prev_start = to_date(meta.get("covered_start"), default=cached[date_col].min().date())
        covered_start = min(prev_start, start_d)
        last = cached[date_col].max().date()
        if start_d < prev_start:
            parts.append(fetch(start_d, prev_start - timedelta(days=1)))
        if end_d > last:
            parts.append(fetch(max(last + timedelta(days=1), start_d), end_d))

    non_empty = [p for p in parts if p is not None and not p.empty]
    if non_empty:
        df = pd.concat(non_empty, ignore_index=True)
        df[date_col] = pd.to_datetime(df[date_col])
        df = df.drop_duplicates(subset=[date_col], keep="last").sort_values(date_col).reset_index(drop=True)
    else:
        df = parts[0] if parts and parts[0] is not None else pd.DataFrame(columns=[date_col])

    if non_empty and (cached is None or len(df) != len(cached) or len(parts) > 1):
        write(source, key, df)
    if non_empty:
        _write_meta(source, key, {"covered_start": covered_start.isoformat()})

    if df.empty:
        return df
    mask = (df[date_col].dt.date >= start_d) & (df[date_col].dt.date <= end_d)
    return df.loc[mask].reset_index(drop=True)
