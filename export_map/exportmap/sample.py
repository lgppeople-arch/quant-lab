"""화면 확인용 가짜 자료. 실제 수출액이 아니다. 화면에도 '예시 데이터'라고 크게 표시된다."""

import math
import random

from .collect import month_range
from .config import COUNTRIES, INDUSTRIES

# 업종별 (월 규모, 전년 대비 배율, 주요 지역). 모양을 보기 위해 임의로 정한 값이다.
SHAPE = {
    "semi": (120, 1.6, ["경기 이천시", "경기 화성시", "경기 평택시", "경기 용인시", "충북 청주시", "충남 아산시", "충남 천안시", "경북 구미시", "인천 중·동구권", "대전 유성구"]),
    "display": (38, 1.1, ["충남 아산시", "경기 파주시", "경북 구미시", "경기 수원시", "경기 화성시"]),
    "beauty": (11, 1.3, ["인천 남동구", "경기 화성시", "충북 청주시", "충북 음성군", "서울 강서구", "경기 오산시"]),
    "food": (7, 1.2, ["경남 밀양시", "강원 원주시", "전남 목포시", "전북 익산시", "충남 홍성군", "전남 신안군", "대전 대덕구"]),
    "power": (8, 1.5, ["울산 동구", "경남 창원시", "충북 청주시", "충남 홍성군", "부산 강서구"]),
    "battery": (12, 0.8, ["충북 청주시", "경북 포항시", "울산 울주군", "대구 달성군", "전북 익산시"]),
    "bio": (14, 1.1, ["인천 연수구", "강원 춘천시", "충북 청주시", "경기 화성시", "대전 유성구"]),
    "defense": (6, 1.4, ["경남 창원시", "경남 사천시", "경북 구미시", "대전 유성구", "충북 보은군"]),
    "ship": (24, 1.2, ["울산 동구", "경남 거제시", "전남 영암군", "부산 영도구"]),
    "auto": (68, 0.97, ["울산 북구", "충남 아산시", "경기 화성시", "경기 광명시", "광주 서구", "인천 부평구", "대구 달성군", "경남 창원시"]),
    "chem": (52, 0.9, ["울산 남구", "전남 여수시", "충남 서산시", "울산 울주군", "인천 서구권"]),
    "steel": (16, 0.92, ["경북 포항시", "전남 광양시", "충남 당진시", "전남 순천시"]),
    "machine": (13, 1.15, ["경기 화성시", "경기 평택시", "충남 천안시", "경남 창원시", "인천 중·동구권", "전북 군산시"]),
    "metal": (13, 1.25, ["울산 울주군", "경북 봉화군", "전북 군산시", "경북 영주시", "충남 아산시"]),
    "life": (2, 1.05, ["경기 파주시", "경기 고양시", "서울 성동구", "경기 김포시"]),
}  # fmt: skip


def make_sample(base: str = "2026-11") -> dict:
    rnd = random.Random(20261229)
    months = month_range(base)
    world, country, sgg = {}, {}, {}
    for ind in INDUSTRIES:
        size, growth, places = SHAPE[ind["id"]]
        weights = [rnd.uniform(0.4, 1) / (i + 1) for i in range(len(ind["items"]))]
        for (hs, _), w in zip(ind["items"], weights, strict=True):
            level = size * w / sum(weights) * 1e5  # 억 달러 → 천 달러
            slope = growth * rnd.uniform(0.75, 1.3)
            line = [level * slope ** (i / 12) * (1 + 0.05 * math.sin(i * 1.3)) * rnd.uniform(0.9, 1.1) for i in range(24)]
            world[hs] = [round(v) for v in line]
            country[hs] = _split(rnd, line, [c[0] for c in COUNTRIES], 0.93)
            sgg[hs] = _split(rnd, line, places, 0.97)
    return {"months": months, "world": world, "country": country, "sgg": sgg, "unknown_regions": {}}


def _split(rnd: random.Random, line: list[float], keys: list[str], share: float) -> dict[str, list[int]]:
    parts = {}
    for i, k in enumerate(keys):
        start = rnd.uniform(0.2, 1) / (i + 1) ** 1.1
        end = start * rnd.uniform(0.6, 1.7)
        parts[k] = [start + (end - start) * t / 23 for t in range(24)]
    totals = [sum(p[t] for p in parts.values()) for t in range(24)]
    return {k: [int(line[t] * share * p[t] / totals[t]) for t in range(24)] for k, p in parts.items()}
