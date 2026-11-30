import pandas as pd

from qdata import fred, http, sample


def test_parse_initial_release_dates():
    df = fred.parse(sample.json_file("fred_walcl.json"), "WALCL").set_index("date")
    # '.' 결측은 제외
    assert pd.Timestamp("2024-01-10") not in df.index
    # 정상 빈티지: 2024-01-03(수) 값은 2024-01-04(목) 발표
    row = df.loc[pd.Timestamp("2024-01-03")]
    assert row["release_date"] == pd.Timestamp("2024-01-04") and row["release_date_source"] == "alfred"
    # 빈티지 기록 이전 관측치: 6년 뒤 날짜 대신 통상 시차(WALCL +1일)로 추정
    old = df.loc[pd.Timestamp("2002-12-18")]
    assert old["release_date"] == pd.Timestamp("2002-12-19") and old["release_date_source"] == "estimated"
    assert (df["release_date"] >= df.index).all()


def test_fetch_requests_initial_release_and_falls_back(monkeypatch):
    seen = []

    def fake_request(params):
        seen.append(params)
        if "output_type" in params:
            raise http.HttpError("bad", 400)
        return {"observations": [{"date": "2024-01-02", "value": "4.0"}]}

    monkeypatch.setattr(fred, "_request", fake_request)
    df = fred.fetch_series("DGS10", "2024-01-01", "2024-01-05")
    assert seen[0]["output_type"] == 4 and seen[0]["realtime_start"] == "1776-07-04"
    assert len(seen) == 2 and "output_type" not in seen[1]
    assert df.iloc[0]["release_date"] == pd.Timestamp("2024-01-03")  # 다음 영업일 추정
    assert df.iloc[0]["release_date_source"] == "estimated"
