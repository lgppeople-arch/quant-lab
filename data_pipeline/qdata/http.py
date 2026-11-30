"""HTTP 호출: 재시도(지수 백오프)와 호출 간격 제한.

에러 메시지에 URL(=API 키 포함 가능)을 넣지 않는다.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

import requests

RETRY_STATUS = {429, 500, 502, 503, 504}


class HttpError(RuntimeError):
    """재시도 후에도 실패했거나, 재시도해도 소용없는 응답(4xx)."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


class RateLimiter:
    """연속 호출 사이에 최소 min_interval 초를 둔다."""

    def __init__(self, min_interval: float, clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], None] = time.sleep):
        self.min_interval = min_interval
        self._clock = clock
        self._sleep = sleep
        self._last: float | None = None

    def wait(self) -> None:
        now = self._clock()
        if self._last is not None:
            remaining = self.min_interval - (now - self._last)
            if remaining > 0:
                self._sleep(remaining)
                now = self._clock()
        self._last = now


def get(
    url: str,
    params: dict[str, Any] | None = None,
    *,
    source: str = "api",
    limiter: RateLimiter | None = None,
    retries: int = 3,
    backoff: float = 1.0,
    timeout: float = 30.0,
    session: Any = None,
    sleep: Callable[[float], None] = time.sleep,
) -> requests.Response:
    """GET 요청. 네트워크 오류·429·5xx 는 retries 번까지 다시 시도한다."""
    sess = session or requests
    last_reason = ""
    last_status: int | None = None
    for attempt in range(retries + 1):
        if limiter is not None:
            limiter.wait()
        try:
            resp = sess.get(url, params=params, timeout=timeout)
        except (requests.ConnectionError, requests.Timeout) as exc:
            last_reason, last_status = type(exc).__name__, None
        else:
            if resp.status_code in RETRY_STATUS:
                last_reason, last_status = f"HTTP {resp.status_code}", resp.status_code
            elif resp.status_code >= 400:
                raise HttpError(f"[{source}] HTTP {resp.status_code} 응답(재시도 안 함)", resp.status_code)
            else:
                return resp
        if attempt < retries:
            sleep(backoff * (2**attempt))
    raise HttpError(f"[{source}] {retries + 1}회 시도 모두 실패: {last_reason}", last_status)


def get_json(url: str, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
    return get(url, params, **kwargs).json()


def call_with_retry(
    fn: Callable[[], Any],
    *,
    source: str = "api",
    retries: int = 3,
    backoff: float = 1.0,
    exceptions: tuple[type[BaseException], ...] = (Exception,),
    sleep: Callable[[float], None] = time.sleep,
) -> Any:
    """HTTP 가 아닌 라이브러리 호출(pykrx 등)에 재시도를 붙인다."""
    last: BaseException | None = None
    for attempt in range(retries + 1):
        try:
            return fn()
        except exceptions as exc:
            last = exc
            if attempt < retries:
                sleep(backoff * (2**attempt))
    raise HttpError(f"[{source}] {retries + 1}회 시도 모두 실패: {type(last).__name__}: {last}")
