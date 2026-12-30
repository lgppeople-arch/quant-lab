import numpy as np
import pandas as pd
import pytest

from taq import live


@pytest.fixture
def fake_sources(monkeypatch):
    """yfinance·FRED 응답 흉내. 네트워크 없이 load_live 를 끝까지 돌린다."""
    days = pd.bdate_range("2008-01-01", "2010-12-31")
    rng = np.random.default_rng(1)
    raw = pd.DataFrame({t: 100 * (1 + rng.normal(0, 0.01, len(days))).cumprod() for t in live.YF_TICKERS.values()}, index=days)
    raw.loc[:"2009-04-16", ["069500.KS"]] = np.nan
    raw["252670.KS"] = np.nan
    raw["SGOV"] = np.nan
    raw.loc[days[-30]:, ["252670.KS", "SGOV"]] = 50.0
    monkeypatch.setattr(live, "_yf_close", lambda *a: raw)
    monkeypatch.setattr(live, "_fred", lambda name, *a: pd.DataFrame({"date": days, "value": 2.0, "release_date": days + pd.offsets.BDay(1)}))
    monkeypatch.setenv("FRED_API_KEY", "test")
    return raw


def test_kospi200_level_fills_gaps_with_kospi():
    d = pd.bdate_range("2020-01-01", periods=6)
    kospi = pd.Series([100, 110, 121, 133.1, 146.41, 161.051], index=d)  # 매일 +10%
    kodex = pd.Series([np.nan, 50, 51, np.nan, 60, 66], index=d)
    r = live.kospi200_level(kodex, kospi).pct_change().iloc[1:]
    # 1일째: ETF 어제 값 없음 → 코스피, 2일째: ETF +2%, 3·4일째: 빈 값이 끼어 코스피, 5일째: ETF +10%
    assert r.round(6).tolist() == [0.1, 0.02, 0.1, 0.1, 0.1]


def test_inverse_moves_before_listing(fake_sources):
    data = live.load_live("2008-01-01")
    pre = data.prices["KOSPI_INV2X"].loc["2008-02-01":"2009-03-31"].pct_change().dropna()
    kospi = fake_sources["^KS11"].pct_change().reindex(pre.index)
    assert pre.std() > 0.01
    assert np.allclose(pre, -2 * kospi - 0.0064 / 252)


@pytest.mark.parametrize("ticker", ["^KS11", "QQQ", "069500.KS"])
def test_missing_price_stops(fake_sources, ticker):
    """값이 한 줄뿐이거나 비어 있으면 0 으로 계산하지 않고 멈춘다(^KS200 이 조용히 빠졌던 문제)."""
    fake_sources.loc[fake_sources.index[:-1], ticker] = np.nan
    with pytest.raises(SystemExit, match=ticker.replace("^", r"\^")):
        live.load_live("2008-01-01")
