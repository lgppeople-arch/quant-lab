"""종목마다 직접 적은 전략(투자 논리, 다시 판단할 조건, 분할매수 계획). 이 PC 의 파일 하나에만 저장한다."""

from __future__ import annotations

import json
import math
import re
import threading
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

SYMBOL = re.compile(r"^[A-Za-z0-9.\-]{1,12}$")


def clean(body: dict) -> dict:
    """화면에서 온 값을 검사한다. 이상한 값이면 ValueError."""
    if not isinstance(body, dict) or not isinstance(body.get("levels", []), list) or len(body.get("levels", [])) > 10:
        raise ValueError("매수선은 10개까지입니다.")
    text = lambda v, n: str(v or "")[:n]
    levels = []
    for lv in body.get("levels", []):
        price, amount = float(lv["price"]), float(lv.get("amount") or 0)
        if not (math.isfinite(price) and math.isfinite(amount) and price > 0 and amount >= 0):
            raise ValueError("가격은 0보다 크고 금액은 0 이상이어야 합니다.")
        levels.append({"price": price, "amount": amount, "note": text(lv.get("note"), 200), "done": bool(lv.get("done"))})
    levels.sort(key=lambda lv: -lv["price"])   # 높은 가격(1차)부터
    return {"thesis": text(body.get("thesis"), 3000), "breakConditions": text(body.get("breakConditions"), 3000), "levels": levels}


class Strategies:
    def __init__(self, path: Path):
        self.path, self._lock = path, threading.Lock()

    def all(self) -> dict:
        return json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else {}

    def save(self, symbol: str, body: dict) -> dict:
        if not SYMBOL.match(symbol):
            raise ValueError("종목 코드가 이상합니다.")
        row = {**clean(body), "updatedAt": f"{datetime.now(ZoneInfo('Asia/Seoul')):%Y-%m-%d %H:%M}"}
        with self._lock:
            data = {**self.all(), symbol: row}
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")   # 쓰다가 꺼져도 기존 파일이 깨지지 않게
            tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
            tmp.replace(self.path)
        return row
