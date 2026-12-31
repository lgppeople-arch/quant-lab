import datetime as dt

import pytest

from exportmap import collect as C
from exportmap.config import COUNTRIES, INDUSTRIES, ITEMS
from exportmap.customs import ApiError


class FakeClient:
    """품목마다 매달 100만 달러: 중국 60만 + 미국 30만, 이천 50만 + 광주 광산구 40만."""

    def __init__(self, last="2026-11", sgg_scale=1):
        self.last, self.scale, self.count = last, sgg_scale, 0

    def fetch(self, kind, start, end, hs, area=""):
        self.count += 1
        ym = [m for m in C.month_range("2026-11") if start <= m.replace("-", "") <= end and m <= self.last]
        if kind == "world":
            return [{"year": m.replace("-", "."), "hsCode": hs, "expDlr": "1000000"} for m in ym]
        if kind == "country":
            v = {"CN": 600000, "US": 300000}.get(area, 0)
            return [{"year": m.replace("-", "."), "hsCd": hs, "expDlr": str(v)} for m in ym]
        if area == "42":
            raise ApiError("99", "존재하지 않는 시도코드입니다") if start >= "202512" else ApiError("10", "없어진 코드")
        rows = []
        for m in ym:
            name, v = None, 0
            if area == "41":
                name, v = "경기도 이천시", 500
            elif area == "29" and m < "2026-07":
                name, v = "광주광역시 광산구", 400
            elif area == "12" and m >= "2026-07":
                name, v = "전남광주통합특별시 광산구", 400
            elif area in {"52", "45"}:
                name, v = "전북특별자치도 군산시", 10  # 두 코드가 같은 값을 준다
            if name:
                rows.append({"priodTitle": m.replace("-", "."), "sggNm": name, "expUsdAmt": str(v * self.scale)})
        return rows


def test_month_helpers():
    assert C.month_add("2026-01", -1) == "2025-12"
    r = C.month_range("2026-11")
    assert (len(r), r[0], r[11], r[12], r[-1]) == (24, "2024-12", "2025-11", "2025-12", "2026-11")


def test_latest_month_follows_what_is_published():
    assert C.latest_month(FakeClient("2026-11"), dt.date(2026, 12, 29)) == "2026-11"
    assert C.latest_month(FakeClient("2026-10"), dt.date(2026, 12, 5)) == "2026-10"
    with pytest.raises(C.CheckError):
        C.latest_month(FakeClient("2025-01"), dt.date(2026, 12, 5))


def test_collect_end_to_end_and_resume(tmp_path):
    client = FakeClient()
    data = C.collect(client, "2026-11", tmp_path, log=lambda *_: None)
    hs = ITEMS[0]
    assert data["world"][hs] == [1000] * 24
    assert data["country"][hs] == {"CN": [600] * 24, "US": [300] * 24}
    # 행정구역 개편(2026-07)을 지나도 한 지역으로 이어지고, 같은 값을 주는 두 코드는 한 번만 센다
    assert data["sgg"][hs] == {"경기 이천시": [500] * 24, "광주 광산구": [400] * 24, "전북 군산시": [10] * 24}
    assert "90.0%" in C.check(data)[0] and "91.0%" in C.check(data)[1]
    before = client.count
    assert C.collect(client, "2026-11", tmp_path, log=lambda *_: None) == data
    assert client.count == before  # 두 번째는 저장해 둔 자료를 쓴다


def test_check_stops_when_unit_is_wrong(tmp_path):
    data = C.collect(FakeClient(sgg_scale=1000), "2026-11", tmp_path, log=lambda *_: None)
    with pytest.raises(C.CheckError, match="시군구별"):
        C.check(data)


def test_config_is_consistent():
    assert len(ITEMS) == len(set(ITEMS)) and all(len(c) == 6 and c.isdigit() for c in ITEMS)
    assert len({i["id"] for i in INDUSTRIES}) == len(INDUSTRIES)
    assert len({c[0] for c in COUNTRIES}) == len(COUNTRIES)
    assert all(-180 <= lon <= 180 and -90 <= lat <= 90 for _, _, lon, lat in COUNTRIES)


def test_other_errors_still_stop(tmp_path):
    class Broken(FakeClient):
        def fetch(self, kind, start, end, hs, area=""):
            if area == "42":
                raise ApiError("99", "알 수 없는 오류")
            return super().fetch(kind, start, end, hs, area)

    with pytest.raises(ApiError):
        C.collect(Broken(), "2026-11", tmp_path, log=lambda *_: None)
