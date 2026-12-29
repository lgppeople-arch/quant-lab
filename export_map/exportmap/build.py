"""모은 자료 + 화면 틀 → HTML 파일 하나."""

import json
from pathlib import Path

from .config import COUNTRIES, INDUSTRIES
from .regions import region_label

WEB = Path(__file__).parent / "web"


def _js(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")


def build_html(data: dict, sample: bool, made_on: str) -> str:
    korea = json.loads((WEB / "korea.json").read_text(encoding="utf-8"))
    world = json.loads((WEB / "world.json").read_text(encoding="utf-8"))
    geoms = next(iter(korea["objects"].values()))["geometries"]
    payload = {
        "sample": sample,
        "madeOn": made_on,
        "industries": INDUSTRIES,
        "countries": COUNTRIES,
        "regionLabels": {g["properties"]["id"]: region_label(g["properties"]["id"]) for g in geoms},
        **{k: data[k] for k in ("months", "world", "country", "sgg")},
    }
    html = (WEB / "template.html").read_text(encoding="utf-8")
    parts = {
        "/*VENDOR*/": (WEB / "vendor.js").read_text(encoding="utf-8"),
        "/*APP*/": (WEB / "app.js").read_text(encoding="utf-8"),
        "/*DATA*/": f"const DATA={_js(payload)};const WORLD={_js(world)};const KOREA={_js(korea)};",
    }
    for mark, text in parts.items():
        if html.count(mark) != 1:
            raise ValueError(f"template.html 에 {mark} 자리가 하나 있어야 합니다.")
        html = html.replace(mark, text)
    return html
