import pandas as pd

from qdata import krx, sample


class FakeStock:
    def __init__(self):
        self.ohlcv, self.cap, self.fund = sample.krx_raw()
        self.calls = []

    def _slice(self, df, s, e):
        return df.loc[pd.Timestamp(s):pd.Timestamp(e)]

    def get_market_ohlcv(self, s, e, t):
        self.calls.append(("ohlcv", s, e))
        return self._slice(self.ohlcv, s, e)

    def get_market_cap(self, s, e, t):
        return self._slice(self.cap, s, e)

    def get_market_fundamental(self, s, e, t):
        return self._slice(self.fund, s, e)


def test_combine_renames_and_cleans():
    ohlcv, cap, fund = sample.krx_raw()
    fund = fund.copy()
    fund.iloc[0, fund.columns.get_loc("PER")] = 0  # pykrx: 계산 불가 PER = 0
    df = krx.combine("999999", ohlcv, cap, fund)
    assert list(df.columns) == krx.COLUMNS
    assert pd.isna(df.loc[0, "per"])
    assert (df["available_date"] == df["date"]).all()
    assert df["market_cap"].iloc[-1] == df["close"].iloc[-1] * df["shares"].iloc[-1]


def test_fetch_daily_incremental(monkeypatch):
    fake = FakeStock()
    monkeypatch.setattr(krx, "_pykrx_stock", lambda: fake)
    a = krx.fetch_daily("999999", "2024-01-02", "2024-03-29")
    assert a["date"].min() == pd.Timestamp("2024-01-02")
    krx.fetch_daily("999999", "2024-01-02", "2024-03-29")
    assert len(fake.calls) == 1  # 두 번째는 캐시
    b = krx.fetch_daily("999999", "2024-01-02", "2024-04-30")
    assert fake.calls[-1] == ("ohlcv", "20240330", "20240430")
    assert b["date"].is_unique and len(b) > len(a)
