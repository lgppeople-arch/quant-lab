"""산업 화면(수출 지도)이 쓰는 자료. 숫자를 받는 일은 옆 폴더 export_map 이 하고, 여기서는 읽어서 넘기기만 한다."""

from __future__ import annotations

import base64
import json
from datetime import date, datetime
from pathlib import Path

from exportmap.build import WEB as MAP_WEB
from exportmap.config import COUNTRIES, INDUSTRIES
from exportmap.regions import region_label

EXPORT_DATA = Path(__file__).resolve().parents[2] / "export_map" / "data"
WEB = Path(__file__).parent / "web"
MISSING = "수출 자료를 아직 받지 않았습니다. site 폴더의 '수출 자료 받기.command'를 더블클릭해 주세요."


def _korea() -> dict:
    return json.loads((MAP_WEB / "korea.json").read_text(encoding="utf-8"))


def industry_payload(data: dict, sample: bool, made_on: str) -> dict:
    """export_map 이 모은 자료 → 화면 자료. 합계가 맞는지도 마지막 달 기준으로 같이 적는다."""
    total = sum(line[-1] for line in data["world"].values())
    if total <= 0:
        raise ValueError("마지막 달 수출액이 0입니다.")
    share = lambda table: sum(line[-1] for lines in data[table].values() for line in lines.values()) / total
    regions = [g["properties"]["id"] for g in next(iter(_korea()["objects"].values()))["geometries"]]
    return {
        "source": "화면 확인용으로 만든 가짜 숫자" if sample else "관세청 수출입실적(공공데이터포털)",
        "madeOn": made_on,
        "industries": INDUSTRIES,
        "countries": COUNTRIES,
        "regionLabels": {r: region_label(r) for r in regions},
        "share": {"country": round(share("country"), 4), "sgg": round(share("sgg"), 4)},
        **{k: data[k] for k in ("months", "world", "country", "sgg")},
    }


def load_industry(folder: Path = EXPORT_DATA) -> dict:
    """가장 최근 달의 자료. 없거나 깨졌으면 이유만 남겨 다른 화면은 그대로 나오게 한다."""
    files = sorted(folder.glob("export_????-??.json"))
    if not files:
        return {"error": MISSING}
    try:
        made = date.fromtimestamp(files[-1].stat().st_mtime).isoformat()
        return industry_payload(json.loads(files[-1].read_text(encoding="utf-8")), sample=False, made_on=made)
    except (ValueError, KeyError, TypeError) as e:
        return {"error": f"수출 자료를 읽지 못했습니다({type(e).__name__}). '수출 자료 받기.command'를 다시 실행해 주세요."}


def newest_month(today: date) -> str:
    """관세청이 이미 올렸을 마지막 달. 전월 자료는 매월 15일쯤 올라오므로 16일부터 새 달로 본다."""
    k = today.year * 12 + today.month - 1 - (1 if today.day >= 16 else 2)
    return f"{k // 12}-{k % 12 + 1:02d}"


def industry_note(industry: dict, now: datetime) -> str | None:
    """새 달 자료가 나왔을 때가 됐는데 아직 옛 자료면 알려 준다."""
    if "error" in industry or industry["months"][-1] >= newest_month(now.date()):
        return None
    y, m = newest_month(now.date()).split("-")
    return f"{y}년 {int(m)}월 수출 자료가 나왔을 수 있습니다. '수출 자료 받기.command'를 실행하면 바뀝니다."


def map_script() -> str:
    """지도 그림. 숫자가 아니라서 자료 파일(JSON)에는 넣지 않고 화면에만 넣는다."""
    maps = {
        "world": json.loads((MAP_WEB / "world.json").read_text(encoding="utf-8")),
        "korea": _korea(),
        "earth": "data:image/webp;base64," + base64.b64encode((WEB / "earth.webp").read_bytes()).decode(),
    }
    return "const MAPS=" + json.dumps(maps, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c") + ";"
