import copy
from datetime import date

import pytest
import yaml

from investsite.fabs import CONFIG, fabs_payload, load_fabs

TODAY = date(2027, 1, 1)


@pytest.fixture
def cfg():
    return yaml.safe_load(CONFIG.read_text(encoding="utf-8"))


def test_numbers_equal_the_picture(cfg):
    """그림에서 눈으로 읽은 값. 설정 파일을 고치다 바뀌면 알 수 있게 따로 적어 둔다."""
    x = fabs_payload(cfg, TODAY)
    samsung, hynix = x["companies"]
    assert [v for _, v in samsung["yearly"]] == [16000, 16700, 19600, 23200, 27500] and samsung["rise"] == 11500
    assert [v for _, v in hynix["yearly"]] == [11200, 12000, 13300, 15500, 19800] and hynix["rise"] == 8600
    assert samsung["final"] == {"year": 2036, "max": 49000} and hynix["final"] == {"year": 2033, "max": 28500}
    assert {f["id"]: f["max"] for f in x["fabs"]} == {"p5-1": 300, "p5-2": 360, "yongin-1": 360, "yongin-2": None, "y1-1": 180, "y1-2": 180, "y1-f2": 360}


def test_yearly_numbers_are_per_year_and_fabs_per_month(cfg):
    """단위 추정의 근거: 새 공장 월 최대 × 12 가 그림의 증가량과 10% 안에서 같다."""
    for c in fabs_payload(cfg, TODAY)["companies"]:
        assert c["newMonthly"] * 12 == pytest.approx(c["rise"], rel=.1)


def test_today_position(cfg):
    assert fabs_payload(cfg, date(2026, 1, 1))["now"] == 0
    assert fabs_payload(cfg, TODAY)["now"] == 4
    assert fabs_payload(cfg, date(2028, 7, 1))["now"] == pytest.approx(10, abs=.05)


@pytest.mark.parametrize("breakit, word", [
    (lambda c: c["companies"]["samsung"]["yearly"].update({2028: 19700}), "증가량"),
    (lambda c: c["companies"]["hynix"]["increase"].update({"total": 8700}), "총 증가량"),
    (lambda c: c["fabs"][0].update(setup=[6.0, 8.0]), "기간 순서"),
    (lambda c: c["fabs"][0]["check"][0].pop("src"), "대조 결과"),
    (lambda c: c["missing"][0].update(src="nowhere"), "출처 목록"),
])
def test_typing_mistakes_are_caught(cfg, tmp_path, breakit, word):
    bad = copy.deepcopy(cfg)
    breakit(bad)
    (tmp_path / "f.yaml").write_text(yaml.safe_dump(bad, allow_unicode=True), encoding="utf-8")
    assert word in load_fabs(TODAY, tmp_path / "f.yaml")["error"]


def test_broken_or_missing_file_gives_a_reason(tmp_path):
    assert "error" in load_fabs(TODAY, tmp_path / "none.yaml")
    (tmp_path / "f.yaml").write_text("fabs: [", encoding="utf-8")
    assert "형식" in load_fabs(TODAY, tmp_path / "f.yaml")["error"]
