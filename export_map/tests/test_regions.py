import json
from pathlib import Path

import pytest

import exportmap
from exportmap.regions import region_id, region_label
from exportmap.sample import SHAPE

KOREA = json.loads((Path(exportmap.__file__).parent / "web" / "korea.json").read_text(encoding="utf-8"))
MAP_IDS = {g["properties"]["id"] for g in next(iter(KOREA["objects"].values()))["geometries"]}


@pytest.mark.parametrize(
    ("name", "rid"),
    [
        ("경기도 수원시 영통구", "경기 수원시"), ("경기도 시흥시", "경기 시흥시"), ("전북특별자치도 군산시", "전북 군산시"),
        ("전라북도 군산시", "전북 군산시"), ("강원도 고성군", "강원 고성군"), ("경상남도 고성군", "경남 고성군"),
        ("대구광역시 군위군", "대구 군위군"), ("세종특별자치시", "세종 세종시"), ("세종특별자치시 세종시", "세종 세종시"),
        # 2026-07-01 개편 앞뒤 이름이 같은 지역이 된다
        ("인천광역시 중구", "인천 중·동구권"), ("인천광역시 영종구", "인천 중·동구권"), ("인천광역시 서구", "인천 서구권"),
        ("인천광역시 검단구", "인천 서구권"), ("광주광역시 광산구", "광주 광산구"), ("전남광주통합특별시 광산구", "광주 광산구"),
        ("전라남도 여수시", "전남 여수시"), ("전남광주통합특별시 여수시", "전남 여수시"),
    ],
)  # fmt: skip
def test_region_id_is_on_the_map(name, rid):
    assert region_id(name) == rid
    assert rid in MAP_IDS


@pytest.mark.parametrize("name", ["", "경기도", "없는도 어디시", "합계"])
def test_unknown_or_total_names(name):
    assert region_id(name) is None


def test_labels_and_sample_places():
    assert region_label("경기 이천시") == "이천"
    assert region_label("대전 유성구") == "대전 유성구"
    assert region_label("강원 고성군") == "강원 고성"
    assert {p for _, _, places in SHAPE.values() for p in places} <= MAP_IDS
