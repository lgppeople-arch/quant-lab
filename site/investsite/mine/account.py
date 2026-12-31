"""토스 계좌와 시세 → '내 투자' 화면이 읽는 데이터 묶음.

실제 계좌 값은 이 PC 의 메모리에만 두고 파일로 쓰지 않는다(직접 적은 전략만 data/strategies.json 에 저장).
"""

from __future__ import annotations

import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from zoneinfo import ZoneInfo

from . import board, gurus, macro, panel
from . import indicators as ind
from .toss import TossError, _num

DAYS = 520                                   # 200일선을 계산할 여유까지 약 2년
SHOWN = 500                                  # 화면에 보낼 거래일
INDEX = {"KR": ("KOSPI", "코스피"), "US": ("SPY", "S&P 500")}


def short(values, digits: int = 6) -> list:
    """차트용으로 유효숫자만 남긴다."""
    return [None if v is None else float(f"{v:.{digits}g}") for v in values]


def portfolio(raw: dict, fx: float) -> dict:
    """토스 잔고 응답 → 합계와 종목 줄(평가금액이 큰 순). 달러 자산은 지금 환율로 원화로 바꾼다."""
    krw = lambda p: _num((p or {}).get("krw")) + _num((p or {}).get("usd")) * fx
    items = []
    for it in raw["items"]:
        rate = fx if it["currency"] == "USD" else 1.0
        items.append({"symbol": it["symbol"], "name": it["name"], "country": it["marketCountry"], "currency": it["currency"],
                      "quantity": _num(it["quantity"]), "avgPrice": _num(it["averagePurchasePrice"]), "lastPrice": _num(it["lastPrice"]),
                      "valueKrw": _num(it["marketValue"]["amount"]) * rate, "plKrw": _num(it["profitLoss"]["amount"]) * rate,
                      "plRate": _num(it["profitLoss"]["rate"]), "dailyRate": _num(it["dailyProfitLoss"]["rate"])})
    total = sum(i["valueKrw"] for i in items)
    for i in items:
        i["weight"] = i["valueKrw"] / total if total else 0.0
    items.sort(key=lambda i: -i["valueKrw"])
    buy, value, pl, daily = (krw(p) for p in (raw["totalPurchaseAmount"], raw["marketValue"]["amount"], raw["profitLoss"]["amount"], raw["dailyProfitLoss"]["amount"]))
    # 합계의 비율은 토스가 준 값 대신 바로 옆에 보이는 원화 금액으로 계산한다. 토스 값은 환율 기준이 달라 금액과 어긋난다
    return {"fx": fx, "items": items, "totals": {"purchase": buy, "value": value, "pl": pl, "plRate": pl / buy if buy else 0.0,
                                                 "daily": daily, "dailyRate": daily / (value - daily) if value != daily else 0.0}}


def relative(candles: list[dict], index: list[dict]) -> list[float | None]:
    """지수 대비 상대강도. 첫 공통 거래일을 100 으로 둔다. 오르면 시장보다 강한 것."""
    level = {p["date"]: p["close"] for p in index}
    base, out = None, []
    for c in candles:
        x = level.get(c["date"])
        if x and base is None:
            base = c["close"] / x
        out.append(c["close"] / x / base * 100 if x else None)
    return out


def analyse(candles: list[dict], index: list[dict], index_name: str, credit: list[dict] | None, short_sales: list[dict] | None) -> dict:
    """일봉 하나 → 지표, 요약 숫자, 차트 선."""
    close, high, low, vol = ([c[k] for c in candles] for k in ("close", "high", "low", "volume"))
    bb, macd, rsi = ind.bollinger(close), ind.macd(close), ind.rsi(close)
    ma = {n: ind.sma(close, n) for n in (20, 60, 120, 200)}
    atr, obv, rs = ind.atr(high, low, close), ind.obv(close, vol), relative(candles, index)
    last, year, up, lo = close[-1], close[-252:], bb["upper"][-1], bb["lower"][-1]
    div = ind.rsi_bull_divergence(close, rsi)
    for k in ("first", "second") if div else ():
        div[k]["date"] = candles[div[k]["index"]]["date"]
    trend = None
    if len(close) > 21:
        p, o = last / close[-21] - 1, obv[-1] - obv[-21]
        trend = "accumulation" if p < -0.03 and o > 0 else "distribution" if p > 0.03 and o < 0 else "aligned"
    known = [v for v in rs if v is not None]
    stats = {"last": last, "high52": max(year), "low52": min(year), "fromHigh52": last / max(year) - 1, "ma200": ma[200][-1],
             "vsMa200": last / ma[200][-1] - 1 if ma[200][-1] else None, "rsi": rsi[-1],
             "percentB": (last - lo) / (up - lo) if up is not None and lo is not None and up != lo else None, "bbLower": lo,
             "mdd": ind.max_drawdown(close), "since": candles[0]["date"], "atr": atr[-1], "atrPct": atr[-1] / last if atr[-1] else None,
             "divergence": div, "obvTrend": trend, "rs6": known[-1] / known[-127] - 1 if len(known) > 127 else None, "index": index_name,
             "credit": {"rate": credit[-1]["value"], "date": credit[-1]["date"], "change20": credit[-1]["value"] - credit[-21 if len(credit) > 20 else 0]["value"]} if credit else None,
             "short": {"avg20": sum(r["value"] for r in short_sales[-20:]) / len(short_sales[-20:]), "date": short_sales[-1]["date"]} if short_sales else None}
    p = panel.build(candles, trend)
    lines = {"ma20": ma[20], "ma60": ma[60], "ma120": ma[120], "ma200": ma[200], "bbUpper": bb["upper"], "bbLower": bb["lower"], "rsi": rsi,
             "macd": macd["macd"], "signal": macd["signal"], "hist": macd["hist"], "obv": obv, "rs": rs, **p["series"]}
    return {"stats": stats, "panel": {"items": [{k: i[k] for k in ("key", "display", "state", "label", "note")} for i in p["items"]], "summary": p["summary"]},
            "days": [c["date"] for c in candles[-SHOWN:]], "close": short(close[-SHOWN:]), "volume": short(vol[-SHOWN:], 4),
            "lines": {k: short(v[-SHOWN:], 5) for k, v in lines.items()}, "tail": {"macdHist": macd["hist"][-5:], "ma20": ma[20][-1:]}}


def history(items: list[dict], closes: dict[str, list[dict]], fx: float, index: dict[str, list[dict]], days: int = 252) -> dict | None:
    """지금 가진 종목과 수량을 그때도 그대로 들고 있었다면(환율은 지금 값). 실제 계좌의 과거 수익이 아니다."""
    axis = [p["date"] for p in index["KR"][-days - 1:]]
    if len(axis) < 2:
        return None

    def on_axis(rows):
        level, i, out = None, 0, []
        for d in axis:
            while i < len(rows) and rows[i]["date"] <= d:
                level, i = rows[i]["close"], i + 1
            out.append(level)
        return out
    total, left = [0.0] * len(axis), []
    for it in items:
        line = on_axis(closes.get(it["symbol"], []))
        if line[0] is None:
            left.append(it["name"])
            continue
        rate = it["quantity"] * (fx if it["currency"] == "USD" else 1)
        total = [t + v * rate for t, v in zip(total, line, strict=True)]
    grow = lambda v: short([x / v[0] * 100 for x in v]) if v[0] else None
    return {"days": axis, "mine": grow(total), "kospi": grow(on_axis(index["KR"])), "spy": grow(on_axis(index["US"])) if index["US"] and on_axis(index["US"])[0] else None, "left": left}


class Account:
    """필요할 때 받아 잠깐 기억해 두는 창구. fin(코드, 주가) 과 fred() 는 밖에서 넣어 준다."""

    def __init__(self, client, strategies: Callable[[], dict], fin: Callable[[str, float], dict | None], fred: Callable[[], dict]):
        self.client, self.strategies, self.fin, self.fred = client, strategies, fin, fred
        self._memo: dict[str, tuple[float, object]] = {}

    def _keep(self, key: str, seconds: int, make):
        hit = self._memo.get(key)
        if hit and hit[0] > time.time():
            return hit[1]
        value = make()
        self._memo[key] = (time.time() + seconds, value)
        return value

    def _extra(self, key: str, make):
        """부가 자료는 실패해도 화면이 나와야 하므로 없음으로 둔다."""
        try:
            return self._keep(key, 3600, make)
        except (TossError, KeyError, TypeError, ValueError) as e:
            print(f"[내 투자] 부가 자료 하나를 받지 못했습니다({type(e).__name__}).")
            return None

    def _now(self) -> str:
        return f"{datetime.now(ZoneInfo('Asia/Seoul')):%Y-%m-%d %H:%M}"

    def summary(self) -> dict:
        c = self.client
        p = portfolio(self._keep("holdings", 30, c.holdings), self._keep("fx", 60, c.usd_krw))
        return {"sample": c.sample, "at": self._now(), **p}

    def full(self) -> dict:
        c, base = self.client, self.summary()
        candles = lambda s: self._keep("c" + s, 600, lambda: c.candles(s, DAYS))
        index = {k: self._extra("i" + s, lambda s=s, k=k: (c.index_candles if k == "KR" else c.candles)(s, DAYS)) or [] for k, (s, _) in INDEX.items()}
        market = {"KOSPI": index["KR"], "SPY": index["US"], "SOXX": self._extra("iSOXX", lambda: c.candles("SOXX", 300)) or []}
        mac = macro.evaluate(self.fred(), market, self._extra("mf", lambda: c.market_flows("KOSPI", 60)))
        plans, raw = self.strategies(), {}

        def one(it: dict) -> dict:
            s, kr = it["symbol"], it["country"] == "KR"
            try:
                rows = candles(s)
            except TossError as e:
                return {"error": str(e)}
            if len(rows) < 30:
                return {"error": "시세가 30일이 안 돼 지표를 계산하지 않았습니다."}
            raw[s] = rows
            get = lambda k, f: self._extra(k + s, lambda: f(s, 60)) if kr else None
            flow, credit, short_sales = get("f", c.flows), get("cr", c.credit), get("sh", c.short)
            name = INDEX["KR" if kr else "US"]
            d = analyse(rows, index["KR" if kr else "US"], name[1], credit, short_sales)
            fin = self.fin(s, d["stats"]["last"]) if kr else None
            plan = plans.get(s)
            tail = d.pop("tail")
            closes = [x["close"] for x in rows]
            return {**d, "fin": fin, "flows": flow and flow[-30:], "credit": credit, "short": short_sales, "plan": plan,
                    "flowSums": flow and {k: sum(r[k] or 0 for r in flow[-20:]) for k in ("foreigner", "institution")},
                    "eval": board.evaluate(d["stats"], tail, flow, fin, it, plan), "vol": gurus._vol(closes),
                    "gurus": gurus.evaluate_stock({"closes": closes, "volumes": [x["volume"] for x in rows], "index_closes": [x["close"] for x in index["KR" if kr else "US"]],
                                                   "index_name": name[1], "stats": d["stats"], "flows": flow, "fin": fin, "holding": it, "strategy": plan, "macro": mac["forGurus"]})}
        with ThreadPoolExecutor(3) as pool:    # 토스 호출 한도를 넘지 않게 세 종목씩
            detail = dict(zip([i["symbol"] for i in base["items"]], pool.map(one, base["items"]), strict=True))
        ok = [{**i, **detail[i["symbol"]]} for i in base["items"] if "error" not in detail[i["symbol"]]]
        return {**base, "detail": detail, "board": board.portfolio_summary(ok), "gurus": gurus.GURUS, "guruSummary": gurus.evaluate_portfolio(ok, plans),
                "macro": {k: mac[k] for k in ("items", "regime")}, "defs": [dict(zip(("key", "group", "name", "def"), d, strict=True)) for d in panel.DEFS],
                "history": history(base["items"], raw, base["fx"], index),
                "pending": bool(getattr(self.fin, "pending", bool)())}
