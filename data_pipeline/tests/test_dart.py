import io
import zipfile

import pandas as pd
import pytest
from conftest import FakeResponse

from qdata import dart, sample
from qdata.config import SAMPLE_DIR


def test_parse_corp_codes_from_zip():
    xml = (SAMPLE_DIR / "dart_corpcode.xml").read_bytes()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("CORPCODE.xml", xml)
    df = dart.parse_corp_codes(buf.getvalue())
    assert list(df.columns) == ["corp_code", "corp_name", "stock_code", "modify_date"]
    assert dart.find_corp_code("999999", df) == "99999999"
    with pytest.raises(KeyError):
        dart.find_corp_code("123456", df)


def test_parse_financials_amounts_and_disclosure_date():
    df = dart.parse_financials(sample.dart_payload(2024))
    rev = df[df["account_id"] == "ifrs-full_Revenue"].iloc[0]
    assert rev["amount"] == round(1e12 * 1.06**4)
    assert rev["report"] == "FY" and rev["bsns_year"] == 2024
    # 접수번호 앞 8자리 = 공시일
    assert rev["disclosed_at"] == pd.Timestamp("2025-03-14")
    capex = df[df["account_id"] == "ifrs-full_PurchaseOfPropertyPlantAndEquipment"].iloc[0]
    assert capex["amount"] < 0


def test_parse_financials_no_data_and_error():
    assert dart.parse_financials({"status": "013", "message": "조회된 데이타가 없습니다."}).empty
    with pytest.raises(dart.DartError):
        dart.parse_financials({"status": "020", "message": "요청 제한을 초과하였습니다."})


def test_fetch_financials_uses_cache(monkeypatch):
    calls = []

    def fake_request(path, params):
        calls.append(params)
        return FakeResponse(200, sample.dart_payload(int(params["bsns_year"])))

    monkeypatch.setattr(dart, "_request", fake_request)
    a = dart.fetch_financials("99999999", 2023)
    b = dart.fetch_financials("99999999", 2023)
    assert len(calls) == 1
    assert calls[0]["reprt_code"] == "11011" and calls[0]["fs_div"] == "CFS"
    pd.testing.assert_frame_equal(a, b)


def test_unpublished_report_is_not_cached(monkeypatch):
    calls = []

    def fake_request(path, params):
        calls.append(params)
        return FakeResponse(200, {"status": "013", "message": "없음"})

    monkeypatch.setattr(dart, "_request", fake_request)
    assert dart.fetch_financials("99999999", 2030, "Q1").empty
    dart.fetch_financials("99999999", 2030, "Q1")
    assert len(calls) == 2  # 나중에 공시되면 받아야 하므로 캐시하지 않음
