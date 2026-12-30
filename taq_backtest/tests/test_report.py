import pandas as pd

from taq import analysis as A
from taq.cli import main, make_context
from taq.report import build_html


def test_walk_forward_uses_only_past(small_market, cfg):
    wf = A.walk_forward(small_market, cfg)
    assert wf.n_combos == 8
    years = wf.choices["검증연도"].tolist()
    assert years == list(range(years[0], 2014))
    # 마지막 해 가격을 바꿔도 그 이전 연도의 선택은 바뀌지 않아야 한다
    shocked = small_market.truncate(small_market.prices.index[-1])
    shocked.prices = small_market.prices.copy()
    shocked.prices.loc["2013-01-01":, "QQQ"] *= 0.5
    wf2 = A.walk_forward(shocked, cfg)
    pd.testing.assert_frame_equal(wf.choices.iloc[:-1], wf2.choices.iloc[:-1])


def test_report_html(small_market, cfg):
    ctx = make_context(small_market, cfg)
    page = build_html(ctx)
    for word in ["요약", "누적수익", "낙폭", "스트레스 구간", "2008 금융위기", "달러 약세", "Walk-forward",
                 "인버스 ETF", "가정과 한계", "합성 데이터입니다", "<svg"]:
        assert word in page
    assert set(ctx["summary"].index) == {"QQQ 보유", "기존", "보완"}
    for col in ["CAGR", "MDD", "샤프", "소르티노", "칼마", "연회전율"]:
        assert col in ctx["summary"].columns


def test_cli_writes_report(tmp_path, capsys):
    out = tmp_path / "r.html"
    assert main(["report", "--synthetic", "--out", str(out)]) == 0
    assert out.exists() and out.stat().st_size > 10_000
    assert "보완" in capsys.readouterr().out
