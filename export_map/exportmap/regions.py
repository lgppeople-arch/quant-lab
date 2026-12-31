"""관세청 지역 이름("경기도 수원시 영통구")을 지도에서 쓰는 지역 하나("경기 수원시")로 맞춘다.

- 도 지역은 시·군 단위까지만 쓴다(일반구는 시로 합친다).
- 2026-07-01 개편 전후의 전년 대비를 비교하려고 이름이 바뀐 곳을 같은 지역으로 묶는다.
  - 인천: 중구·동구 → 제물포구·영종구, 서구 → 서해구·검단구. 경계가 서로 섞여 있어 두 권역으로 합친다.
  - 광주광역시·전라남도 → 전남광주통합특별시. 구는 광주, 시·군은 전남으로 되돌린다.
"""

import re

SIDO = {
    "서울특별시": "서울", "부산광역시": "부산", "대구광역시": "대구", "인천광역시": "인천", "광주광역시": "광주",
    "대전광역시": "대전", "울산광역시": "울산", "세종특별자치시": "세종", "경기도": "경기",
    "강원도": "강원", "강원특별자치도": "강원", "충청북도": "충북", "충청남도": "충남",
    "전라북도": "전북", "전북특별자치도": "전북", "전라남도": "전남", "경상북도": "경북", "경상남도": "경남",
    "제주도": "제주", "제주특별자치도": "제주",
}  # fmt: skip
MERGED = "전남광주통합특별시"
METRO = {"서울", "부산", "대구", "인천", "광주", "대전", "울산"}
INCHEON = {
    "중구": "중·동구권", "동구": "중·동구권", "제물포구": "중·동구권", "영종구": "중·동구권",
    "서구": "서구권", "서해구": "서구권", "검단구": "서구권",
}  # fmt: skip


def region_id(name: str) -> str | None:
    """지역 id. 시도 합계 행이나 모르는 이름이면 None."""
    parts = (name or "").split()
    if not parts:
        return None
    head, rest = parts[0], "".join(parts[1:])
    if head == MERGED:
        sido = "광주" if rest.endswith("구") else "전남"
    else:
        sido = SIDO.get(head)
    if sido is None:
        return None
    if sido == "세종":
        return "세종 세종시"
    if not rest:
        return None
    if sido in METRO:
        if not re.fullmatch(r".+[구군]", rest):
            return None
        return f"{sido} {INCHEON.get(rest, rest) if sido == '인천' else rest}"
    m = re.match(r".+?[시군](?=$|.+구$)", rest)
    return f"{sido} {m.group()}" if m else None


def region_label(rid: str) -> str:
    """지도에 쓰는 짧은 이름."""
    sido, name = rid.split(" ", 1)
    if sido == "세종":
        return "세종"
    if sido in METRO or name == "고성군":  # 고성군은 강원과 경남에 하나씩 있다
        return f"{sido} {name.removesuffix('군') if name == '고성군' else name}"
    return name[:-1]
