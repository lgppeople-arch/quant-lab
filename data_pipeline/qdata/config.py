"""설정: .env 에서 API 키와 캐시 위치를 읽는다."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

PACKAGE_DIR = Path(__file__).resolve().parent
PROJECT_DIR = PACKAGE_DIR.parent  # data_pipeline/
SAMPLE_DIR = PACKAGE_DIR / "sample_data"


class MissingApiKeyError(RuntimeError):
    """필요한 API 키가 .env 에 없을 때."""


def load_env() -> None:
    # 이미 환경변수에 있는 값은 덮어쓰지 않는다.
    load_dotenv(PROJECT_DIR / ".env", override=False)


def get_api_key(name: str) -> str:
    load_env()
    value = os.environ.get(name, "").strip()
    if not value:
        raise MissingApiKeyError(
            f"{name} 가 설정되지 않았습니다. data_pipeline/.env.example 을 복사해 "
            f"data_pipeline/.env 를 만들고 {name}=발급받은키 를 적어 주세요."
        )
    return value


def cache_dir() -> Path:
    load_env()
    raw = os.environ.get("QDATA_CACHE_DIR", "").strip()
    path = Path(raw).expanduser() if raw else PROJECT_DIR / "data" / "cache"
    path.mkdir(parents=True, exist_ok=True)
    return path
