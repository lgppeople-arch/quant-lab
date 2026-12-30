"""토스증권 Open API 조회 전용 창구. 주문, 정정, 취소는 일부러 만들지 않았다.

스펙: https://developers.tossinvest.com/docs
키와 계좌번호는 어디에도 출력하지 않는다. 오류 글에도 넣지 않는다.
"""

from __future__ import annotations

import threading
import time

import requests

BASE_URL = "https://openapi.tossinvest.com"
TOKEN_HINT = {
    403: "허용되지 않은 IP입니다. 토스증권 WTS의 설정 > Open API > 허용 IP 관리에 지금 쓰는 인터넷의 IP를 등록해 주세요.",
    400: "토스 키가 맞는지 site/.env 를 확인해 주세요.",
    401: "토스 키가 맞는지 site/.env 를 확인해 주세요.",
}


class TossError(RuntimeError):
    """화면에 그대로 보여 줘도 되는 글만 담는다."""


def _num(x) -> float:
    return float(x) if x is not None else 0.0


class TossClient:
    sample = False

    def __init__(self, client_id: str, client_secret: str, account_seq: str = "", session=None, sleep=time.sleep):
        self._id, self._secret, self._account = client_id, client_secret, account_seq
        self._http, self._sleep = session or requests.Session(), sleep
        self._token, self._until, self._lock = "", 0.0, threading.Lock()

    def _get_token(self) -> str:
        # 새로 받으면 이전 토큰이 무효가 되므로 만료 1분 전까지는 같은 토큰을 쓴다
        with self._lock:
            if self._token and time.time() < self._until - 60:
                return self._token
            r = self._call("post", "/oauth2/token", data={"grant_type": "client_credentials", "client_id": self._id, "client_secret": self._secret})
            if r.status_code != 200:
                raise TossError(TOKEN_HINT.get(r.status_code, f"토스 로그인에 실패했습니다(HTTP {r.status_code})."))
            body = r.json()
            self._token, self._until = body["access_token"], time.time() + int(body.get("expires_in", 3600))
            return self._token

    def _call(self, method: str, path: str, **kw):
        try:
            return self._http.request(method, BASE_URL + path, timeout=15, **kw)
        except requests.RequestException as e:
            raise TossError(f"토스에 연결하지 못했습니다({type(e).__name__}).") from None

    def _get(self, path: str, params: dict | None = None, account: bool = False):
        for attempt in range(4):
            headers = {"Authorization": f"Bearer {self._get_token()}"}
            if account:
                headers["X-Tossinvest-Account"] = self._account_seq()
            r = self._call("get", path, params=params, headers=headers)
            if r.status_code == 401 and attempt == 0:   # 다른 프로그램이 새 토큰을 받아 이전 것이 무효가 된 경우
                self._token = ""
                continue
            if r.status_code != 429:
                break
            wait = r.headers.get("Retry-After", "")
            self._sleep(min(float(wait) if wait.replace(".", "", 1).isdigit() else 2**attempt, 8))
        if r.status_code != 200:
            raise TossError(f"토스가 자료를 주지 않았습니다(HTTP {r.status_code}).")
        return r.json()["result"]

    def _account_seq(self) -> str:
        if not self._account:
            accounts = self._get("/api/v1/accounts")
            if not accounts:
                raise TossError("종합매매 계좌가 없습니다.")
            self._account = str(accounts[0]["accountSeq"])
        return self._account

    def holdings(self) -> dict:
        return self._get("/api/v1/holdings", account=True)

    def usd_krw(self) -> float:
        return float(self._get("/api/v1/exchange-rate", {"baseCurrency": "USD", "quoteCurrency": "KRW"})["midRate"])

    def candles(self, symbol: str, days: int) -> list[dict]:
        """종목 일봉. 오래된 순. 한 번에 200개까지라 이어서 받는다."""
        return self._candles("/api/v1/candles", {"symbol": symbol}, days)

    def index_candles(self, symbol: str, days: int) -> list[dict]:
        return self._candles(f"/api/v1/market-indicators/{symbol}/candles", {}, days)

    def _candles(self, path: str, base: dict, days: int) -> list[dict]:
        out, before = [], None
        while len(out) < days:
            page = self._get(path, {**base, "interval": "1d", "count": min(200, days - len(out)), **({"before": before} if before else {})})
            rows, before = page.get("candles") or [], page.get("nextBefore")
            out += [{"date": c["timestamp"][:10], "open": float(c["openPrice"]), "high": float(c["highPrice"]), "low": float(c["lowPrice"]),
                     "close": float(c["closePrice"]), "volume": _num(c.get("volume"))} for c in rows]
            if not rows or not before:
                break
        return sorted({c["date"]: c for c in out}.values(), key=lambda c: c["date"])   # 이어 받은 자리에서 겹친 날은 하나만

    def _records(self, path: str, days: int, **extra) -> list[dict]:
        rows = self._get(path, {**extra, "count": min(days, 100)}).get("records") or []
        return sorted(rows, key=lambda r: r["date"])

    def flows(self, symbol: str, days: int = 60) -> list[dict]:
        """국내 종목의 투자자별 순매수(주). 장중에는 비어 있는 값이 있을 수 있다."""
        net = lambda x: float(x["netBuyVolume"]) if x and x.get("netBuyVolume") is not None else None
        return [{"date": r["date"], "foreigner": net(r.get("foreigner")), "institution": net(r.get("institution"))}
                for r in self._records(f"/api/v1/stocks/{symbol}/investor-trading", days)]

    def market_flows(self, symbol: str = "KOSPI", days: int = 60) -> list[dict]:
        """코스피 외국인 순매수(원)."""
        net = lambda x: float(x["buyAmount"]) - float(x["sellAmount"]) if x else 0.0
        return [{"date": r["date"], "foreignNet": net(r.get("foreigner"))}
                for r in self._records(f"/api/v1/market-indicators/{symbol}/investor-trading", days, interval="1d")]

    def credit(self, symbol: str, days: int = 60) -> list[dict]:
        """신용융자 잔고가 상장주식에서 차지하는 비율. 다음 영업일에 반영된다."""
        return [{"date": r["date"], "value": float(r["marginLoan"]["balanceRate"])}
                for r in self._records(f"/api/v1/stocks/{symbol}/credit-trades", days) if r.get("marginLoan")]

    def short(self, symbol: str, days: int = 60) -> list[dict]:
        """그날 거래량 중 공매도 비중."""
        return [{"date": r["date"], "value": float(r["shortSellingVolumeRate"])}
                for r in self._records(f"/api/v1/stocks/{symbol}/short-selling", days) if r.get("shortSellingVolumeRate") is not None]
