from datetime import date

import pandas as pd

from qdata import cache


def make_fetcher(calls):
    def fetch(start, end):
        calls.append((start, end))
        days = pd.bdate_range(start, end)
        return pd.DataFrame({"date": days, "value": range(len(days))})

    return fetch


def test_only_missing_period_is_fetched():
    calls = []
    f = make_fetcher(calls)
    a = cache.update_timeseries("t", "s", f, "2024-01-01", "2024-01-31")
    assert len(calls) == 1 and len(a) == 23
    # 같은 기간 → 다시 받지 않음
    cache.update_timeseries("t", "s", f, "2024-01-01", "2024-01-31")
    assert len(calls) == 1
    # 뒤로 연장 → 마지막 날짜 다음 날부터만
    b = cache.update_timeseries("t", "s", f, "2024-01-01", "2024-02-15")
    assert calls[-1] == (date(2024, 2, 1), date(2024, 2, 15))
    assert b["date"].is_monotonic_increasing and b["date"].is_unique
    # 앞으로 연장 → 그 앞 구간만
    cache.update_timeseries("t", "s", f, "2023-12-01", "2024-02-15")
    assert calls[-1] == (date(2023, 12, 1), date(2023, 12, 31))
    # 이미 받은 앞 구간은 데이터가 없어도 다시 받지 않음
    n = len(calls)
    cache.update_timeseries("t", "s", f, "2023-12-01", "2024-01-10")
    assert len(calls) == n


def test_refresh_refetches_everything():
    calls = []
    f = make_fetcher(calls)
    cache.update_timeseries("t", "s", f, "2024-01-01", "2024-01-10")
    cache.update_timeseries("t", "s", f, "2024-01-01", "2024-01-10", refresh=True)
    assert len(calls) == 2
