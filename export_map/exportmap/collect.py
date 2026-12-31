"""최근 24개월 자료를 모아 화면이 쓰는 형태로 만든다."""

import datetime as dt
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import customs
from .config import COUNTRIES, ITEMS, SIDO_ALIASES, SIDO_CODES

PROBE_ITEM = "854232"  # 매달 수출이 있는 품목(메모리 반도체)으로 최신 월을 확인한다


class CheckError(Exception):
    """받은 숫자가 서로 맞지 않을 때."""


def month_add(ym: str, n: int) -> str:
    y, m = map(int, ym.split("-"))
    k = y * 12 + m - 1 + n
    return f"{k // 12}-{k % 12 + 1:02d}"


def month_range(base: str) -> list[str]:
    return [month_add(base, i - 23) for i in range(24)]


def latest_month(client, today: dt.date) -> str:
    """관세청은 매월 15일경 전월 자료를 올린다. 실제로 값이 있는 마지막 달을 찾는다."""
    end = month_add(f"{today.year}-{today.month:02d}", -1)
    start = month_add(end, -3)
    rows = client.fetch("world", start.replace("-", ""), end.replace("-", ""), PROBE_ITEM)
    got = [m for m, v in customs.monthly_by_item(rows, PROBE_ITEM).items() if v > 0]
    if not got:
        raise CheckError(f"{start}~{end} 자료가 비어 있습니다.")
    return max(got)


def collect(client, base: str, cache_dir: Path, workers: int = 4, log=print) -> dict:
    months = month_range(base)
    windows = [(months[0], months[11]), (months[12], months[23])]
    jobs = [("world", hs, "") for hs in ITEMS]
    jobs += [("country", hs, c[0]) for hs in ITEMS for c in COUNTRIES]
    jobs += [("sgg", hs, s) for hs in ITEMS for s in SIDO_CODES]
    jobs = [(kind, hs, area, s.replace("-", ""), e.replace("-", "")) for kind, hs, area in jobs for s, e in windows]
    folder = cache_dir / base
    folder.mkdir(parents=True, exist_ok=True)

    def run(job):
        kind, hs, area, start, end = job
        path = folder / f"{kind}_{hs}_{area or 'ALL'}_{start}.json"
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
        try:
            rows = client.fetch(kind, start, end, hs, area)
        except customs.ApiError as e:
            gone = e.code == "10" or "시도코드" in str(e)  # 실제 응답은 99 "존재하지 않는 시도코드입니다"(2026-12-31 확인)
            if not (kind == "sgg" and area in SIDO_ALIASES and gone):
                raise
            rows = []  # 없어진 시도 코드는 거절될 수 있다. 빠진 값은 check() 의 합계 비교에서 드러난다
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)
        return rows

    log(f"{months[0]}~{base} 자료 {len(jobs):,}건을 받습니다. 중간에 멈춰도 다시 실행하면 이어서 받습니다.")
    results = []
    pool = ThreadPoolExecutor(workers)
    try:
        for i, rows in enumerate(pool.map(run, jobs), 1):
            results.append(rows)
            if i % 500 == 0:
                log(f"  {i:,}/{len(jobs):,}")
    finally:
        pool.shutdown(cancel_futures=True)
    return assemble(months, jobs, results)


def assemble(months: list[str], jobs: list, results: list) -> dict:
    pos = {m: i for i, m in enumerate(months)}
    world: dict = {}
    country: dict = {}
    sgg: dict = {}
    unknown: dict[str, float] = {}
    for (kind, hs, area, *_), rows in zip(jobs, results, strict=True):
        if kind == "sgg":
            values, bad = customs.monthly_by_region(rows)
            for name, v in bad.items():
                unknown[name] = unknown.get(name, 0) + v
            seen = sgg.setdefault(hs, {})
            for (rid, month), v in values.items():
                if month in pos:
                    line = seen.setdefault(rid, [None] * 24)
                    if line[pos[month]] is None:  # 옛 코드와 새 코드가 같은 값을 주면 한 번만 쓴다
                        line[pos[month]] = v
        else:
            line = world.setdefault(hs, [0] * 24) if kind == "world" else country.setdefault(hs, {}).setdefault(area, [0] * 24)
            for month, v in customs.monthly_by_item(rows, hs).items():
                if month in pos:
                    line[pos[month]] = v
    return {
        "months": months,
        "world": {hs: [round(v) for v in line] for hs, line in world.items()},
        "country": {hs: _pack(lines) for hs, lines in country.items()},
        "sgg": {hs: _pack(lines) for hs, lines in sgg.items()},
        "unknown_regions": {k: round(v) for k, v in unknown.items()},
    }


def _pack(lines: dict) -> dict:
    packed = {k: [round(v or 0) for v in line] for k, line in lines.items()}
    return {k: line for k, line in packed.items() if any(line)}


def check(data: dict) -> list[str]:
    """합계끼리 비교한다. 단위나 형식이 바뀌었으면 여기서 멈춘다."""
    total = sum(sum(line) for line in data["world"].values())
    if total <= 0:
        raise CheckError("전체 수출액이 0입니다.")
    by_country = sum(sum(line) for lines in data["country"].values() for line in lines.values()) / total
    by_region = sum(sum(line) for lines in data["sgg"].values() for line in lines.values()) / total
    if by_country > 1.01 or by_country < 0.5:
        raise CheckError(f"나라별 합계가 전체의 {by_country:.0%}입니다. 단위나 응답 형식이 바뀐 것 같습니다.")
    if by_region > 1.1 or by_region < 0.5:
        raise CheckError(f"시군구별 합계가 전체의 {by_region:.0%}입니다. 단위나 응답 형식이 바뀐 것 같습니다.")
    notes = [f"나라별 합계 = 전체의 {by_country:.1%} (나머지는 목록에 없는 나라)", f"시군구별 합계 = 전체의 {by_region:.1%}"]
    empty = [hs for hs, line in data["world"].items() if not any(line)]
    if empty:
        notes.append(f"24개월 내내 0인 품목: {', '.join(empty)}")
    if data["unknown_regions"]:
        notes.append(f"지도에 넣지 못한 지역 이름: {', '.join(data['unknown_regions'])}")
    return notes
