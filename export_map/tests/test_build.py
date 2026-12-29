import json
import re

from exportmap import cli
from exportmap.build import build_html
from exportmap.collect import check
from exportmap.sample import make_sample


def test_sample_page_is_marked_and_complete():
    html = build_html(make_sample(), True, "2026-12-29")
    data = json.loads(re.search(r"const DATA=(\{.*?\});const WORLD=", html, re.DOTALL)[1])
    assert data["sample"] is True and len(data["months"]) == 24
    assert "예시 데이터입니다" in html and "/*DATA*/" not in html
    check(make_sample())


def test_text_from_data_cannot_close_the_script_tag():
    data = make_sample()
    data["sgg"]["854232"]["</script><b>"] = [1] * 24
    assert "</script><b>" not in build_html(data, False, "2026-12-29")


def test_update_without_key_explains(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    monkeypatch.delenv("DATA_GO_KR_KEY", raising=False)
    assert cli.main(["update"]) == 2
    assert "README" in capsys.readouterr().err
