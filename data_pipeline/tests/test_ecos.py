import pandas as pd
import pytest
from conftest import FakeResponse

from qdata import ecos, sample


def test_parse_sample():
    df = ecos.parse(sample.json_file("ecos_ktb_10y.json"), "ktb_10y")
    assert list(df["value"]) == [3.0, 3.05, 3.1]
    # 2024-01-05(금) 값 → 다음 영업일 2024-01-08(월)부터 사용 가능
    assert df.iloc[-1]["available_date"] == pd.Timestamp("2024-01-08")
    assert (df["available_date"] > df["date"]).all()


def test_no_data_and_error():
    assert ecos.parse(sample.json_file("ecos_nodata.json"), "ktb_10y").empty
    with pytest.raises(ecos.EcosError):
        ecos.parse({"RESULT": {"CODE": "INFO-100", "MESSAGE": "인증키가 유효하지 않습니다."}}, "ktb_10y")


def test_fetch_series_builds_url_and_caches(monkeypatch):
    urls = []

    def fake_request(url):
        urls.append(url)
        return FakeResponse(200, sample.json_file("ecos_ktb_10y.json"))

    monkeypatch.setattr(ecos, "_request", fake_request)
    df = ecos.fetch_series("ktb_10y", "2024-01-01", "2024-01-05")
    assert len(df) == 3
    assert "/817Y002/D/20240101/20240105/010210000" in urls[0]
    ecos.fetch_series("ktb_10y", "2024-01-01", "2024-01-05")
    assert len(urls) == 1
