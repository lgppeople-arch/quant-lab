"""데이터 묶음 + 화면 틀 → HTML 파일 하나."""

from __future__ import annotations

import json
from pathlib import Path

from .industry import MAP_WEB, map_script

WEB = Path(__file__).parent / "web"


def build_html(payload: dict) -> str:
    # allow_nan=False: 계산이 안 된 값(NaN)이 섞이면 화면을 만들지 않고 멈춘다
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")
    parts = {
        "/*VENDOR*/": (WEB / "vendor.js").read_text(encoding="utf-8") + "\n" + (MAP_WEB / "vendor.js").read_text(encoding="utf-8"),
        "/*VALUE*/": (WEB / "value.js").read_text(encoding="utf-8"),
        "/*APP*/": (WEB / "app.js").read_text(encoding="utf-8")
        .replace("/*STOCK*/", (WEB / "stock.js").read_text(encoding="utf-8"))
        .replace("/*HEAT*/", (WEB / "heat.js").read_text(encoding="utf-8"))
        .replace("/*EARN*/", (WEB / "earn.js").read_text(encoding="utf-8"))
        .replace("/*FABS*/", (WEB / "fabs.js").read_text(encoding="utf-8"))
        .replace("/*MINE*/", (WEB / "mine.js").read_text(encoding="utf-8"))
        .replace("/*INDUSTRY*/", (WEB / "industry.js").read_text(encoding="utf-8")),
        "/*DATA*/": f"const DATA={data};" + (map_script() if "months" in payload.get("industry", {}) else ""),
    }
    html = (WEB / "template.html").read_text(encoding="utf-8")
    for mark in parts:
        if html.count(mark) != 1:
            raise ValueError(f"template.html 에 {mark} 자리가 하나 있어야 합니다.")
    for mark, text in parts.items():
        html = html.replace(mark, text)
    return html
