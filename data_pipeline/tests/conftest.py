import pytest


@pytest.fixture(autouse=True)
def isolated_env(tmp_path, monkeypatch):
    """테스트마다 빈 캐시 폴더와 가짜 키를 쓴다. 네트워크는 쓰지 않는다."""
    monkeypatch.setenv("QDATA_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("DART_API_KEY", "test-dart-key")
    monkeypatch.setenv("ECOS_API_KEY", "test-ecos-key")
    monkeypatch.setenv("FRED_API_KEY", "test-fred-key")

    def no_network(*args, **kwargs):
        raise AssertionError("테스트에서 실제 네트워크 호출이 일어났습니다")

    monkeypatch.setattr("requests.get", no_network)
    # 호출 간격 제한이 테스트를 느리게 하지 않게
    from qdata import dart, ecos, fred, krx

    for mod in (dart, ecos, fred, krx):
        monkeypatch.setattr(mod._limiter, "min_interval", 0.0)
    yield


class FakeResponse:
    def __init__(self, status_code=200, json_data=None, content=b""):
        self.status_code = status_code
        self._json = json_data
        self.content = content

    def json(self):
        return self._json
