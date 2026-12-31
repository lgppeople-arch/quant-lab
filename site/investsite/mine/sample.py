"""가짜 계좌. 회사, 수량, 금액, 시세 모두 지어낸 값이고 응답 모양만 토스와 같다."""

from __future__ import annotations

import math
import random
from datetime import date, timedelta

from ..stocks_sample import sample_stocks
from .account import Account
from .fundamentals import fundamentals

#         코드      이름               나라   통화    수량   평단     지금     어제    최근 40일 하루 흐름
FAKE = [("900001", "가나반도체", "KR", "KRW", 120, 65_500, 59_200, 59_400, -0.007),
        ("900002", "다라플랫폼", "KR", "KRW", 25, 199_900, 241_400, 239_200, 0.004),
        ("900003", "마바화학", "KR", "KRW", 21, 152_300, 114_500, 115_300, -0.010),
        ("900004", "사아식품", "KR", "KRW", 52, 100_900, 110_800, 108_800, 0.001),
        ("XAJA", "자차소프트", "US", "USD", 22, 171.2, 246.8, 243.1, 0.007),
        ("XKTA", "카타칩", "US", "USD", 40, 88.4, 102.3, 105.9, -0.005),
        ("XPHA", "파하 500 ETF", "US", "USD", 9, 402.0, 487.5, 485.6, 0.001)]
FX = 1_400.0
END = date(2026, 12, 29)
LEVEL = {"KOSPI": (3_000.0, 0.0006), "SPY": (600.0, 0.0008), "SOXX": (280.0, -0.001)}


def walk(seed: str, days: int, last: float, recent: float) -> list[dict]:
    """마지막 값이 last 가 되도록 거꾸로 만든 무작위 걸음(평일만). recent 는 최근 40일의 하루 평균 등락."""
    rng, out, close, d = random.Random(seed), [], last, END
    while len(out) < days:
        if d.weekday() < 5:
            wide, start = abs(rng.gauss(0, 0.012)), close * math.exp(rng.gauss(0, 0.008))
            out.append({"date": d.isoformat(), "open": round(start, 2), "high": round(max(start, close) * (1 + wide), 2), "low": round(min(start, close) * (1 - wide), 2),
                        "close": round(close, 2), "volume": float(int(rng.uniform(5e5, 3e6)))})
            close /= math.exp(rng.gauss(recent if len(out) <= 40 else 0.0007, 0.017))
        d -= timedelta(days=1)
    return out[::-1]


class SampleClient:
    sample = True

    def usd_krw(self) -> float:
        return FX

    def holdings(self) -> dict:
        items, tot = [], {"KRW": [0.0] * 3, "USD": [0.0] * 3}
        for sym, name, country, cur, qty, avg, last, prev, _ in FAKE:
            buy, val, day = qty * avg, qty * last, qty * (last - prev)
            tot[cur] = [a + b for a, b in zip(tot[cur], (buy, val, day), strict=True)]
            items.append({"symbol": sym, "name": name, "marketCountry": country, "currency": cur, "quantity": str(qty), "lastPrice": str(last), "averagePurchasePrice": str(avg),
                          "marketValue": {"amount": str(val)}, "profitLoss": {"amount": str(val - buy), "rate": str(val / buy - 1)}, "dailyProfitLoss": {"amount": str(day), "rate": str(last / prev - 1)}})
        buy, val, day = (tot["KRW"][i] + tot["USD"][i] * FX for i in range(3))
        pair = lambda i: {"krw": str(tot["KRW"][i]), "usd": str(tot["USD"][i])}
        return {"totalPurchaseAmount": pair(0), "marketValue": {"amount": pair(1)}, "items": items,
                "profitLoss": {"amount": {"krw": str(tot["KRW"][1] - tot["KRW"][0]), "usd": str(tot["USD"][1] - tot["USD"][0])}, "rate": str(val / buy - 1)},
                "dailyProfitLoss": {"amount": pair(2), "rate": str(day / (val - day))}}

    def candles(self, symbol: str, days: int) -> list[dict]:
        last, recent = next(((r[6], r[8]) for r in FAKE if r[0] == symbol), LEVEL.get(symbol, (100.0, 0.0)))
        return walk(symbol, days, last, recent)

    index_candles = candles

    def _days(self, symbol: str, days: int) -> list[str]:
        return [c["date"] for c in walk(symbol, days, 1.0, 0.0)]

    def flows(self, symbol: str, days: int = 60) -> list[dict]:
        rng = random.Random("flow" + symbol)
        return [{"date": d, "foreigner": round(rng.gauss(-20_000 if i < days - 15 else 30_000, 60_000)), "institution": round(rng.gauss(5_000, 40_000))}
                for i, d in enumerate(self._days(symbol, days))]

    def market_flows(self, symbol: str = "KOSPI", days: int = 60) -> list[dict]:
        rng = random.Random("market" + symbol)
        return [{"date": d, "foreignNet": rng.gauss(-1e11, 4e11)} for d in self._days(symbol, days)]

    def credit(self, symbol: str, days: int = 60) -> list[dict]:
        rng, rate, out = random.Random("credit" + symbol), 0.012, []
        for d in self._days(symbol, days):
            rate = max(0.001, rate + rng.gauss(0.0001, 0.0004))
            out.append({"date": d, "value": round(rate, 5)})
        return out

    def short(self, symbol: str, days: int = 60) -> list[dict]:
        rng = random.Random("short" + symbol)
        return [{"date": d, "value": round(max(0.0, rng.gauss(0.04, 0.02)), 5)} for d in self._days(symbol, days)]


def sample_fred() -> dict:
    #        시작값, 하루 변동, 주간 자료인지, 최솟값
    spec = {"WALCL": (6_900_000, 4_000, True, 6e6), "WTREGEN": (850_000, 15_000, True, 5e5), "RRPONTSYD": (5.0, 0.3, False, 0.0), "DGS10": (4.4, 0.04, False, 3.0),
            "T10Y2Y": (0.4, 0.02, False, -1.0), "BAMLH0A0HYM2": (3.0, 0.04, False, 2.5), "VIXCLS": (16.0, 0.9, False, 10.0), "DTWEXBGS": (120.0, 0.3, False, 100.0), "DEXKOUS": (1_400.0, 5.0, False, 1_200.0)}
    out = {}
    for sid, (base, step, weekly, floor) in spec.items():
        rng, v, rows, d = random.Random(sid), base, [], END - timedelta(days=760)
        while d <= END:
            if (d.weekday() == 2) if weekly else (d.weekday() < 5):
                rows.append({"date": d.isoformat(), "value": round(v, 3)})
                v = max(floor, v + (base - v) * 0.03 + rng.gauss(0, step) * (2 if weekly else 1))
            d += timedelta(days=1)
        out[sid] = rows
    return out


PLANS = {"900001": {"thesis": "예시: 메모리 가격이 바닥을 지나 이익이 다시 늘어날 것으로 본다.", "breakConditions": "예시: 두 분기 연속 영업이익이 줄면 다시 판단한다.", "updatedAt": "2026-12-20 09:00",
                    "levels": [{"price": 59_500, "amount": 2_000_000, "note": "1차", "done": False}, {"price": 52_000, "amount": 3_000_000, "note": "2차", "done": False}]},
         "XAJA": {"thesis": "예시: 구독 매출 비중이 커지고 있다.", "breakConditions": "", "levels": [], "updatedAt": "2026-12-18 21:10"}}


def sample_account() -> dict:
    data = {d.code: d for d in sample_stocks()}
    fin = lambda code, price: fundamentals(data[code].fin, data[code].shares, data[code].splits, price) if code in data else None
    return {**Account(SampleClient(), lambda: PLANS, fin, sample_fred).full(), "at": "2026-12-29 16:00"}
