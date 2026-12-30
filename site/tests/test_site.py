import json
import re
from datetime import datetime
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest
from taq.analysis import run_version
from taq.cli import make_context
from taq.config import load_config, version_params
from taq.data import synthetic_market
from taq.metrics import period_stats
from taq.report import build_html as taq_report

from investsite.build import build_html
from investsite.cli import last_closed_end, main
from investsite.payload import build_payload
from investsite.record import append_signal, live_result, read_log
from investsite.signals import after_event, signal_details, signal_sparks, trend_state

KST = ZoneInfo("Asia/Seoul")


@pytest.fixture(scope="module")
def cfg():
    return load_config()


@pytest.fixture(scope="module")
def market():
    return synthetic_market(start="2005-01-03", end="2013-12-31", seed=3)


@pytest.fixture(scope="module")
def payload(market, cfg):
    return build_payload(market, cfg, "2026-01-01 00:00")


def test_numbers_equal_taq_report(market, cfg, payload):
    """완료 기준: 화면의 수익률과 낙폭이 TAQ 리포트 HTML 에 찍힌 글자와 같다."""
    page = taq_report(make_context(market, cfg))
    summary = page.split("<h2>1. 요약")[1].split("</table>")[0]
    for name, m in payload["summary"].items():
        cells = re.findall(r"<td[^>]*>([^<]*)</td>", re.search(rf"<th>{name}</th>(.*?)</tr>", summary)[1])
        assert cells[:8] == [f"{m[c]:.1%}" if c in ("CAGR", "변동성", "MDD", "평균 QQQ 비중") else f"{m[c]:,.2f}" for c in m]


def test_curves_agree_with_summary(payload):
    for name, m in payload["summary"].items():
        nav, dd = payload["nav"][name], payload["dd"][name]
        assert len(nav) == len(dd) == len(payload["days"]) == len(payload["weight"]) == len(payload["state"])
        assert nav[-1] ** (252 / len(nav)) - 1 == pytest.approx(m["CAGR"], abs=1e-4)
        assert min(dd) == pytest.approx(m["MDD"], abs=1e-4)


def test_history_adds_up_to_total(payload):
    """이력의 모든 줄을 이어 곱하면 전체 수익률이 된다. 빠지거나 겹친 날이 없다는 뜻."""
    h = payload["history"]
    for key, name in [("taq", "보완"), ("qqq", "QQQ 보유")]:
        total = np.prod([1 + r[key] for r in h if r[key] is not None])
        assert total == pytest.approx(payload["nav"][name][-1], rel=1e-4)
    assert sum(r["days"] for r in h) == len(payload["days"])
    assert [r["open"] for r in h] == [False] * (len(h) - 1) + [True]


@pytest.mark.parametrize("end", ["2008-10-15", "2009-06-01", "2011-08-10", "2013-12-31"])
def test_reasons_match_flags(market, cfg, end):
    """'기준을 넘었나' 표시와 TAQ 가 실제로 매긴 경고가 같다."""
    data = market.truncate(end)
    diag = run_version(data, cfg, "improved").diag
    for s in signal_details(data, version_params(cfg, "improved"), diag):
        assert any(r[3] for r in s["rows"]) == (diag[s["key"]].iloc[-1] > 0), s["key"]


@pytest.mark.parametrize("end", ["2009-06-01", "2013-12-31"])
def test_sparks_end_at_the_shown_number(market, cfg, end):
    """작은 차트의 마지막 값과 옆에 찍힌 숫자가 같다."""
    data, params = market.truncate(end), version_params(cfg, "improved")
    rows = {s["key"]: s["rows"] for s in signal_details(data, params, run_version(data, cfg, "improved").diag)}
    for key, p in signal_sparks(data, params).items():
        shown = float(rows[key][0][1].rstrip("%bp"))
        assert round(p["values"][-1], p["digits"]) == pytest.approx(shown, abs=1.01 * 10 ** -p["digits"] / 10), key
        assert len(p["values"]) == 252


def test_past_does_not_change_with_new_data(market, cfg, payload):
    """나중 자료를 잘라내도 그 전 날짜의 비중, 점수, 국면이 그대로다(미래정보 사용 없음)."""
    cut = build_payload(market.truncate("2012-06-29"), cfg, "x")
    n = len(cut["days"])
    for k in ("days", "weight", "score", "state"):
        assert cut[k] == payload[k][:n]


def test_trend_state():
    up = pd.Series(np.arange(1.0, 301), index=pd.bdate_range("2020-01-01", periods=300))
    assert trend_state(up).iloc[-1] == 0 and trend_state(up).iloc[:199].isna().all()
    dip = up.copy(); dip.iloc[-1] = 250
    assert trend_state(dip).iloc[-1] == 1
    down = up.iloc[::-1].set_axis(up.index)
    assert trend_state(down).iloc[-1] == 2
    bounce = down.copy(); bounce.iloc[-1] = 60
    assert trend_state(bounce).iloc[-1] == 3


def test_after_event_starts_at_next_close():
    close = pd.Series([100.0, 200, *[220.0] * 30], index=pd.bdate_range("2020-01-01", periods=32))
    days = pd.Series(False, index=close.index); days.iloc[0] = True
    assert after_event(close, days, close.index[0]) == {"n": 1, "mean": pytest.approx(0.1), "down": 0.0}
    days[:] = False; days.iloc[-1] = True  # 20일이 지나지 않은 신호는 세지 않는다
    assert after_event(close, days, close.index[0])["n"] == 0


def test_log_keeps_first_record(tmp_path, market, cfg):
    path, now = tmp_path / "log.csv", datetime(2013, 12, 31, 20, tzinfo=KST)
    res = run_version(market, cfg, "improved")
    log = append_signal(path, res.target.loc[:"2013-10-01"], res.diag["score"].loc[:"2013-10-01"], now)
    changed = res.target.loc[:"2013-10-01"] * 0
    append_signal(path, changed, res.diag["score"].loc[:"2013-10-01"], now)  # 같은 날 다시 계산해도 덮어쓰지 않는다
    append_signal(path, changed.loc[:"2013-09-02"], res.diag["score"].loc[:"2013-09-02"], now)
    pd.testing.assert_frame_equal(read_log(path), log, check_dtype=False)
    assert len(append_signal(path, res.target, res.diag["score"], now)) == 2


def test_live_result_counts_only_after_execution(tmp_path, market, cfg):
    path, res = tmp_path / "log.csv", run_version(market, cfg, "improved")
    assert live_result(market, read_log(path), 5) is None
    log = append_signal(path, res.target, res.diag["score"], datetime(2014, 1, 1, tzinfo=KST))
    assert live_result(market, log, 5)["days"] == 0  # 오늘 낸 신호는 아직 성과가 없다
    log = append_signal(tmp_path / "b.csv", res.target.loc[:"2013-12-02"], res.diag["score"].loc[:"2013-12-02"], datetime(2013, 12, 3, tzinfo=KST))
    out = live_result(market, log, 5)
    r = market.prices["QQQ"].pct_change().iloc[-out["days"]:]
    assert market.prices.index[-out["days"]] == pd.Timestamp("2013-12-04")  # 2일 신호, 3일 체결, 4일부터 수익
    assert out["qqq"]["ret"] == pytest.approx(period_stats(r, r.index[0], r.index[-1])["수익률"])


def test_open_market_day_is_excluded():
    ny = ZoneInfo("America/New_York")
    assert last_closed_end(datetime(2026, 12, 29, 11, tzinfo=ny)) == "2026-12-29"  # 장중: 28일까지만
    assert last_closed_end(datetime(2026, 12, 29, 18, tzinfo=ny)) == "2026-12-30"  # 마감 뒤: 29일 포함
    assert last_closed_end(datetime(2026, 12, 30, 8, tzinfo=KST)) == "2026-12-30"


def test_late_data_is_flagged(market, cfg):
    """자료가 늦게 시작하는 신호(예: FRED 가 최근 몇 년만 주는 시계열)는 시작일을 알려 준다."""
    m = market.truncate(market.prices.index[-1])
    hy = m.macro["BAA10Y"]
    m.macro["BAA10Y"] = hy[hy["date"] >= "2011-01-03"]
    late = {s["key"]: s["late"] for s in build_payload(m, cfg, "x")["signals"]}
    assert late.pop("hy") == "2011-01-04" and not any(late.values())


def test_missing_kospi_index_is_reported(market, cfg):
    """코스피200 을 못 받으면 상장 전 인버스 수익률이 조용히 0 이 된다. 성적표에 알려야 한다."""
    m = market.truncate(market.prices.index[-1])
    assert build_payload(m, cfg, "x")["gaps"] == []
    m.prices = m.prices.assign(KOSPI_INV2X=10000.0)
    gaps = build_payload(m, cfg, "x")["gaps"]
    assert len(gaps) == 1 and "코스피200" in gaps[0] and "TAQ 기존" in gaps[0]


def test_page_builds_and_rejects_nan(payload):
    html = build_html(payload)
    assert "/*DATA*/" not in html and "</script><script>alert" not in build_html({**payload, "source": "</script><script>alert"})
    with pytest.raises(ValueError):
        build_html({**payload, "qqq": [float("nan")]})


def test_cli_sample(tmp_path, capsys):
    assert main(["--out", str(tmp_path), "sample"]) == 0
    saved = json.loads((tmp_path / "site_sample.json").read_text(encoding="utf-8"))
    assert saved["sample"] is True and saved["live"] is None
    assert "가짜" in (tmp_path / "site_sample.html").read_text(encoding="utf-8")
    assert "보완" in capsys.readouterr().out
