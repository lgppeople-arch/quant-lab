"""샘플(합성) 데이터 읽기. 테스트와 `qdata value --sample` 에서 쓴다."""

from __future__ import annotations

import json

import pandas as pd

from . import dart, krx
from .config import SAMPLE_DIR

SAMPLE_STOCK_CODE = "999999"


def corp_codes() -> pd.DataFrame:
    return dart.parse_corp_codes((SAMPLE_DIR / "dart_corpcode.xml").read_bytes())


def dart_payload(year: int, report: str = "FY", fs_div: str = "CFS") -> dict:
    path = SAMPLE_DIR / f"dart_fnltt_{year}_{report}_{fs_div}.json"
    if not path.exists():
        return {"status": dart.NO_DATA, "message": "조회된 데이타가 없습니다."}
    return json.loads(path.read_text(encoding="utf-8"))


def financials(years=range(2020, 2025)) -> pd.DataFrame:
    frames = [dart.parse_financials(dart_payload(y)) for y in years]
    return pd.concat([f for f in frames if not f.empty], ignore_index=True)


def krx_raw() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """pykrx 가 돌려주는 모양(인덱스=날짜, 한글 컬럼) 그대로."""
    read = lambda name: pd.read_csv(SAMPLE_DIR / name, index_col="날짜", parse_dates=["날짜"])
    return read("krx_ohlcv.csv"), read("krx_cap.csv"), read("krx_fundamental.csv")


def daily() -> pd.DataFrame:
    return krx.combine(SAMPLE_STOCK_CODE, *krx_raw())


def json_file(name: str) -> dict:
    return json.loads((SAMPLE_DIR / name).read_text(encoding="utf-8"))
