import json
from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest
from exportmap.config import INDUSTRIES
from exportmap.sample import make_sample

from investsite.build import build_html
from investsite.industry import industry_note, industry_payload, load_industry, newest_month


@pytest.fixture(scope="module")
def raw():
    return make_sample()


def test_numbers_are_passed_through_unchanged(raw):
    """받은 숫자를 화면이 바꾸지 않는다. 모든 품목이 어느 한 업종에만 속해 업종 합계 = 전체 합계다."""
    x = industry_payload(raw, sample=True, made_on="2026-12-31")
    assert x["world"] == raw["world"] and x["country"] == raw["country"] and x["sgg"] == raw["sgg"]
    codes = [c for ind in INDUSTRIES for c, _ in ind["items"]]
    assert len(codes) == len(set(codes)) and set(codes) == set(raw["world"])
    total = sum(v[-1] for v in raw["world"].values())
    assert x["share"]["country"] == pytest.approx(sum(l[-1] for t in raw["country"].values() for l in t.values()) / total, abs=1e-4)
    assert 0.9 < x["share"]["sgg"] <= 1


def test_latest_month_file_is_used(raw, tmp_path):
    for base in ("2026-09", "2026-11", "2026-10"):
        (tmp_path / f"export_{base}.json").write_text(json.dumps(make_sample(base)), encoding="utf-8")
    x = load_industry(tmp_path)
    assert x["months"][-1] == "2026-11" and "관세청" in x["source"]


def test_missing_or_broken_file_gives_a_reason_not_a_crash(tmp_path):
    assert "아직 받지 않았습니다" in load_industry(tmp_path)["error"]
    (tmp_path / "export_2026-11.json").write_text('{"months": [', encoding="utf-8")
    assert "읽지 못했습니다" in load_industry(tmp_path)["error"]
    (tmp_path / "export_2026-11.json").write_text('{"months": ["2026-11"], "world": {}}', encoding="utf-8")
    assert "읽지 못했습니다" in load_industry(tmp_path)["error"]


@pytest.mark.parametrize("day, month", [(date(2026, 12, 31), "2026-11"), (date(2026, 12, 15), "2026-10"), (date(2027, 1, 15), "2026-11"), (date(2027, 1, 16), "2026-12"), (date(2027, 2, 1), "2026-12")])
def test_newest_month(day, month):
    assert newest_month(day) == month


def test_note_only_when_a_new_month_is_due(raw):
    x = industry_payload(raw, sample=False, made_on="2026-12-31")   # 2026-11 까지
    at = lambda *d: datetime(*d, tzinfo=ZoneInfo("Asia/Seoul"))
    assert industry_note(x, at(2027, 1, 10)) is None
    assert "12월" in industry_note(x, at(2027, 1, 20))
    assert industry_note({"error": "없음"}, at(2027, 1, 20)) is None


def test_maps_go_in_only_with_data(raw):
    base = {"sample": True}
    assert "const MAPS=" in build_html({**base, "industry": industry_payload(raw, True, "2026-12-31")})
    assert "const MAPS=" not in build_html({**base, "industry": {"error": "없음"}})
