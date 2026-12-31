"""관세청 OpenAPI 호출과 응답 해석. 금액은 모두 '천 달러'로 맞춰서 돌려준다."""

import re
import threading
import time
import xml.etree.ElementTree as ET
from urllib.parse import unquote

import requests

from .regions import region_id

BASE = "https://apis.data.go.kr/1220000"
APIS = {
    "world": (f"{BASE}/Itemtrade/getItemtradeList", "https://www.data.go.kr/data/15101609/openapi.do"),
    "country": (f"{BASE}/nitemtrade/getNitemtradeList", "https://www.data.go.kr/data/15100475/openapi.do"),
    "sgg": (f"{BASE}/sigunguperprlstperacrs/getSigunguPerPrlstPerAcrs", "https://www.data.go.kr/data/15134343/openapi.do"),
}  # fmt: skip
RETRY_CODES = {"01", "04", "05", "23"}  # 서버 오류·시간 초과·초당 한도: 잠시 뒤 다시 시도
KEY_CODES = {"20", "30", "31"}


class ApiError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def parse_items(xml: str) -> list[dict[str, str]]:
    """응답 XML → 행 목록. 오류 응답이면 ApiError."""
    try:
        root = ET.fromstring(xml.strip())
    except ET.ParseError:
        raise ApiError("04", f"XML이 아닌 응답: {xml.strip()[:80]!r}") from None
    code = (root.findtext(".//returnReasonCode") or root.findtext(".//resultCode") or "").strip()
    message = (root.findtext(".//returnAuthMsg") or root.findtext(".//resultMsg") or "").strip()
    if code == "03":  # 자료 없음
        return []
    if code not in {"00", "0"}:
        raise ApiError(code or "?", message or "결과코드가 없는 응답")
    return [{el.tag: (el.text or "").strip() for el in item} for item in root.iter("item")]


def _amount(text: str | None) -> float:
    text = (text or "").replace(",", "").strip()
    return float(text) if text and text != "-" else 0.0


def _month(text: str | None) -> str | None:
    """'2026.11' → '2026-11'. '총계'처럼 월이 아닌 행은 None."""
    m = re.fullmatch(r"(\d{4})[.\-]?(\d{2})", (text or "").strip())
    return f"{m[1]}-{m[2]}" if m else None


def monthly_by_item(rows: list[dict], hs: str) -> dict[str, float]:
    """월 → 수출액(천 달러). 상위 코드와 하위 코드 행이 같이 와도 한 번만 더한다."""
    data = []
    for r in rows:
        month, code = _month(r.get("year")), r.get("hsCd") or r.get("hsCode") or ""
        if month and code.startswith(hs):
            data.append((month, code, _amount(r.get("expDlr"))))
    out: dict[str, float] = {}
    for month in {m for m, _, _ in data}:
        found = [(c, v) for m, c, v in data if m == month]
        exact = [v for c, v in found if c == hs]
        longest = max(len(c) for c, _ in found)
        out[month] = sum(exact or [v for c, v in found if len(c) == longest]) / 1000
    return out


def monthly_by_region(rows: list[dict]) -> tuple[dict[tuple[str, str], float], dict[str, float]]:
    """(지역, 월) → 수출액(천 달러). 이름을 해석하지 못한 지역은 두 번째 값으로 따로 돌려준다."""
    out: dict[tuple[str, str], float] = {}
    unknown: dict[str, float] = {}
    for r in rows:
        month = _month(r.get("priodTitle"))
        if not month:
            continue
        name, value = r.get("sggNm", ""), _amount(r.get("expUsdAmt"))  # 이 API만 원래 단위가 천 달러
        rid = region_id(name)
        if rid:
            out[rid, month] = out.get((rid, month), 0) + value
        elif value:
            unknown[name] = unknown.get(name, 0) + value
    return out, unknown


class Client:
    def __init__(self, key: str, min_interval: float = 0.05, retries: int = 4, session=None):
        self._key = unquote(key.strip())  # Encoding 키를 넣어도 두 번 인코딩되지 않게
        self._interval, self._retries = min_interval, retries
        self._session = session or requests.Session()
        self._lock, self._next = threading.Lock(), 0.0

    def fetch(self, kind: str, start: str, end: str, hs: str, area: str = "") -> list[dict[str, str]]:
        """start, end 는 '202612' 꼴이고 최대 12개월."""
        url, page = APIS[kind]
        params = {"serviceKey": self._key, "strtYymm": start, "endYymm": end}
        params["HsSgn" if kind == "sgg" else "hsSgn"] = hs
        if kind == "country":
            params["cntyCd"] = area
        elif kind == "sgg":
            params["sidoCd"] = area
        error = ApiError("?", "호출하지 못했습니다")
        for attempt in range(self._retries):
            if attempt:
                time.sleep(2**attempt * self._interval * 10)
            try:
                return self._once(url, params)
            except ApiError as e:
                error = e
                if e.code not in RETRY_CODES:
                    break
        if error.code in KEY_CODES:
            raise ApiError(error.code, f"인증키가 거절됐습니다({error}). 이 API의 활용신청을 했는지 확인하세요: {page}")
        if error.code == "22":
            raise ApiError("22", "오늘 호출 한도를 다 썼습니다. 내일 같은 명령을 다시 실행하면 이어서 받습니다.")
        raise ApiError(error.code, f"{kind} 품목 {hs} 지역 {area or '-'}: {error}")

    def _once(self, url: str, params: dict) -> list[dict[str, str]]:
        with self._lock:
            wait = self._next - time.monotonic()
            self._next = max(self._next, time.monotonic()) + self._interval
        if wait > 0:
            time.sleep(wait)
        try:
            res = self._session.get(url, params=params, timeout=40)
        except requests.RequestException as e:
            # requests 의 오류 문구에는 인증키가 든 주소가 들어 있어서 그대로 보여주지 않는다
            raise ApiError("05", f"연결 실패({type(e).__name__})") from None
        if res.status_code in (401, 403):
            raise ApiError("20", f"HTTP {res.status_code}")
        if res.status_code == 429:
            raise ApiError("23", "HTTP 429")
        if res.status_code >= 400 and "<" not in res.text[:20]:
            raise ApiError("04", f"HTTP {res.status_code}")
        res.encoding = "utf-8"
        return parse_items(res.text)
