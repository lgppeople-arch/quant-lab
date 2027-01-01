"""산업 메뉴 '반도체 증설' 화면의 자료. config/fabs.yaml 을 읽고, 옮겨 적다 틀린 곳이 없는지 검사한다."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import yaml

CONFIG = Path(__file__).resolve().parent.parent / "config" / "fabs.yaml"
STATES = {"same", "diff", "none"}


def _check(cfg: dict) -> None:
    for c in cfg["companies"].values():
        years, rise = sorted(c["yearly"]), c["increase"]
        for a, b in zip(years, years[1:]):
            if c["yearly"][b] - c["yearly"][a] != rise[b]:
                raise ValueError(f"{c['name']} {b}년 증가량이 연도별 숫자와 다릅니다")
        if c["yearly"][years[-1]] - c["yearly"][years[0]] != rise["total"]:
            raise ValueError(f"{c['name']} 총 증가량이 연도별 숫자와 다릅니다")
    end = 4 * len(next(iter(cfg["companies"].values()))["yearly"])
    for f in cfg["fabs"]:
        line = f["build"] + (f["setup"] or [])
        if line != sorted(line) or line[0] < 0 or line[-1] > end:
            raise ValueError(f"{f['name']} 의 기간 순서가 맞지 않습니다")
        if f["company"] not in cfg["companies"]:
            raise ValueError(f"{f['name']} 의 회사를 알 수 없습니다")
    for row in [*(r for f in cfg["fabs"] for r in f["check"]), *cfg["final_check"]]:
        if row["state"] not in STATES or (row["state"] != "none" and "src" not in row):
            raise ValueError(f"대조 결과가 맞지 않습니다: {row['what']} {row['mine']}")
    for row in [*(r for f in cfg["fabs"] for r in f["check"]), *cfg["final_check"], *cfg["missing"]]:
        if "src" in row and row["src"] not in cfg["sources"]:
            raise ValueError(f"출처 목록에 없는 이름입니다: {row['src']}")


def fabs_payload(cfg: dict, today: date) -> dict:
    """화면 자료. now 는 일정표의 '오늘' 위치(분기 단위)."""
    _check(cfg)
    days = (date(today.year + 1, 1, 1) - date(today.year, 1, 1)).days
    now = (today.year - cfg["start_year"]) * 4 + (today - date(today.year, 1, 1)).days / days * 4
    companies = []
    for key, c in cfg["companies"].items():
        mine = [f["max"] for f in cfg["fabs"] if f["company"] == key and f["max"]]
        companies.append({
            "key": key, "name": c["name"], "code": c["code"], "final": c["final"],
            "yearly": [[y, v] for y, v in sorted(c["yearly"].items())],
            "rise": c["increase"]["total"],
            "unknown": [f["name"] for f in cfg["fabs"] if f["company"] == key and not f["max"]],
            "newMonthly": sum(mine),          # 그림에 최대 생산량이 적힌 새 공장의 합(월, 천 장)
        })
    return {
        "source": cfg["source"], "added": str(cfg["added"]), "checked": str(cfg["checked"]),
        "startYear": cfg["start_year"], "now": round(now, 3), "companies": companies, "fabs": cfg["fabs"],
        "finalCheck": cfg["final_check"], "missing": cfg["missing"],
        "sources": {k: [n, str(d), url] for k, (n, d, url) in cfg["sources"].items()},
    }


def load_fabs(today: date, path: Path = CONFIG) -> dict:
    """파일을 고치다 틀렸으면 이유만 남겨 다른 화면은 그대로 나오게 한다."""
    try:
        return fabs_payload(yaml.safe_load(path.read_text(encoding="utf-8")), today)
    except yaml.YAMLError:
        return {"error": "config/fabs.yaml 의 형식이 깨졌습니다. 마지막에 고친 줄의 띄어쓰기와 따옴표를 확인해 주세요."}
    except (OSError, ValueError, KeyError, TypeError) as e:
        return {"error": f"config/fabs.yaml 을 읽지 못했습니다: {e}"}
