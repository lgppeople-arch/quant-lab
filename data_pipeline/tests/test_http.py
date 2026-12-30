import pytest
import requests
from conftest import FakeResponse

from qdata import http


class FakeSession:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = 0

    def get(self, url, params=None, timeout=None):
        self.calls += 1
        out = self.outcomes.pop(0)
        if isinstance(out, Exception):
            raise out
        return out


def test_rate_limiter_waits_between_calls():
    t = [0.0]
    slept = []
    lim = http.RateLimiter(1.0, clock=lambda: t[0], sleep=lambda s: (slept.append(s), t.__setitem__(0, t[0] + s)))
    lim.wait()
    t[0] += 0.3
    lim.wait()
    assert slept == [pytest.approx(0.7)]


def test_retry_then_success():
    sess = FakeSession([FakeResponse(503), requests.ConnectionError("down"), FakeResponse(200, {"ok": 1})])
    sleeps = []
    r = http.get("https://x", session=sess, sleep=sleeps.append, backoff=1.0)
    assert r.json() == {"ok": 1}
    assert sess.calls == 3
    assert sleeps == [1.0, 2.0]  # 지수 백오프


def test_client_error_is_not_retried():
    sess = FakeSession([FakeResponse(404)])
    with pytest.raises(http.HttpError) as e:
        http.get("https://x", session=sess, sleep=lambda s: None)
    assert sess.calls == 1 and e.value.status == 404


def test_error_message_does_not_leak_key():
    secret = "SECRET-KEY-123"
    sess = FakeSession([requests.ConnectionError(f"https://x?api_key={secret}")] * 4)
    with pytest.raises(http.HttpError) as e:
        http.get(f"https://x/{secret}", {"api_key": secret}, session=sess, sleep=lambda s: None)
    assert secret not in str(e.value)
    assert sess.calls == 4


def test_call_with_retry():
    n = {"i": 0}

    def flaky():
        n["i"] += 1
        if n["i"] < 3:
            raise ValueError("temporary")
        return "ok"

    assert http.call_with_retry(flaky, sleep=lambda s: None) == "ok"
