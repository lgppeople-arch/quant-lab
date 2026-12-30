"""명령줄 도구.

    uv run taq report --synthetic                 # 합성 데이터로 리포트 (네트워크 불필요)
    uv run taq report --live --start 2005-01-01   # 실제 데이터 (yfinance + FRED, Mac 에서)
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

from . import analysis as A
from .config import PROJECT_DIR, load_config
from .engine import buy_and_hold
from .report import build_html

ASSUMPTIONS = [
    "t일 종가로 계산한 신호는 t+1일 종가에 체결하고, 그 다음 날 수익부터 반영합니다.",
    "매크로 지표는 발표일(release_date)이 지난 값만 씁니다. 합성 데이터: 일별 금리·스프레드는 다음 영업일, "
    "연준 총자산(WALCL)은 수요일 값을 목요일, 달러지수는 다음 월요일 발표로 가정했습니다.",
    "비용: 편도 수수료 2bp + 슬리피지 3bp를 매매한 비중에 곱해 차감합니다(설정 파일에서 변경).",
    "목표 비중이 바뀐 날에만 매매하고, 그 사이에는 가격 변화에 따라 비중이 흘러가도록 두었습니다.",
    "인버스 ETF는 일간 수익률을 매일 복리로 쌓아 변동성 감가를 반영합니다. 상장 전(PSQ 2006-06, KODEX 인버스2X 2016-09, "
    "SGOV 2020-05)은 일간 수익률로 합성합니다. 보수는 예시값 — 최신 운용보고서로 갱신 필요.",
    "포트폴리오 기준통화는 달러입니다. 코스피 인버스(원화 자산)는 원화 수익과 환율 효과를 나눠 표시합니다. "
    "한국 휴장일은 직전 가격을 유지합니다. 한국 장 마감이 미국 장보다 먼저라 같은 날짜 기준으로 체결한다고 단순화했습니다.",
    "기존 버전의 VIX 규칙을 'VIX ≤ 12(과열) 또는 ≥ 25(공포)면 경고'로 해석했습니다. 원래 규칙이 다르면 설정 파일 legacy.vix 를 고치세요.",
    "기존 버전의 인버스는 청산 규칙이 없으므로 '경고 점수가 0이 될 때까지 보유'로 해석했습니다.",
    "금리 분해: 10년 명목금리 변화 ≈ 실질금리(DFII10) 변화 + 기대인플레이션(T10YIE) 변화. 실질금리 급등은 경고 1, "
    "기대인플레 급등은 경고 0.5로 따로 판단합니다.",
    "신용 스프레드 경고는 하이일드(FRED 가 최근 3년만 제공) 대신 Baa 회사채 스프레드(BAA10Y) 20영업일 +25bp로 판단합니다. "
    "상장 전 코스피 인버스는 KODEX 200과 코스피 지수로 합성합니다. 근거: docs/data_replacement_note.md",
    "풋/콜 비율은 무료 공개 API가 없어 실제 데이터 모드에서는 CSV를 직접 넣어야 하며, 없으면 이 신호는 꺼집니다.",
    "달러 약세 구간 정의는 결과 분석용이며 매매 신호에는 쓰지 않습니다.",
    "세금·환전 수수료는 넣지 않았습니다. 첫 1년(약 260영업일)은 분위수 계산 준비 구간이라 평가에서 뺐습니다.",
]


def make_context(data, cfg) -> dict:
    leg = A.run_version(data, cfg, "legacy", "기존")
    imp = A.run_version(data, cfg, "improved", "보완")
    bh = buy_and_hold(data)
    results = [bh, leg, imp]
    start = A.eval_start(data)
    wf = A.walk_forward(data, cfg)
    wf_start = wf.oos.returns.index[0]
    wf_results = [bh, leg, imp, wf.oos]
    exit_counts = imp.diag["inverse_event"].replace("", pd.NA).dropna().value_counts().rename_axis("사유").to_frame("횟수")
    exit_counts.index = exit_counts.index.map({"enter": "진입", "signal_off": "신호 소멸", "max_hold": "최대 보유기간",
                                               "stop_loss": "손절"}.get)
    dw_periods = A.dollar_weak_periods(data, **cfg["dollar_weak"])
    return {
        "source": data.source,
        "start": start,
        "end": data.prices.index[-1],
        "results": results,
        "summary": A.summary_table(results, data, start),
        "stress": A.stress_table(results, cfg["stress_periods"]),
        "dollar_weak": A.dollar_weak_table(results, data, dw_periods),
        "yearly": A.yearly_returns(results, start),
        "wf": wf,
        "wf_cfg": cfg["walk_forward"],
        "wf_summary": A.summary_table(wf_results, data, wf_start).rename(
            index=lambda x: f"{x} ({wf_start:%Y}~)"),
        "decay": A.inverse_decay_table(data, cfg),
        "fx": A.fx_attribution(imp, start),
        "exit_counts": exit_counts,
        "assumptions": ASSUMPTIONS + ([] if data.putcall is not None else ["※ 이번 실행에는 풋/콜 비율 데이터가 없어 해당 신호가 꺼져 있습니다."]),
    }


def cmd_report(args) -> int:
    cfg = load_config(args.config)
    if args.live:
        from .live import load_live

        data = load_live(args.start, args.end)
    else:
        from .data import synthetic_market

        data = synthetic_market(seed=args.seed)
    ctx = make_context(data, cfg)
    out = Path(args.out) if args.out else PROJECT_DIR / "reports" / f"taq_report_{data.source.split()[0]}.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(build_html(ctx), encoding="utf-8")
    pd.set_option("display.width", 160)
    fmt = ctx["summary"].copy()
    for c in ["CAGR", "변동성", "MDD", "평균 QQQ 비중"]:
        fmt[c] = fmt[c].map(lambda v: f"{v:.1%}")
    for c in ["샤프", "소르티노", "칼마", "연회전율"]:
        fmt[c] = fmt[c].map(lambda v: f"{v:.2f}")
    fmt["일수"] = fmt["일수"].astype(int)
    print(f"[데이터] {data.source}  {ctx['start']:%Y-%m-%d} ~ {ctx['end']:%Y-%m-%d}")
    print(fmt.to_string())
    print(f"\n[walk-forward] 조합 {ctx['wf'].n_combos}개, 검증 {len(ctx['wf'].choices)}개 연도")
    print(f"[리포트] {out}")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="taq", description="TAQ 3+3 백테스트")
    sub = p.add_subparsers(dest="command", required=True)
    r = sub.add_parser("report", help="백테스트를 돌리고 HTML 리포트를 만든다")
    g = r.add_mutually_exclusive_group()
    g.add_argument("--synthetic", action="store_true", help="합성 데이터(기본)")
    g.add_argument("--live", action="store_true", help="실제 데이터(yfinance + FRED)")
    r.add_argument("--start", default="2005-01-01")
    r.add_argument("--end", default=None)
    r.add_argument("--seed", type=int, default=7, help="합성 데이터 시드")
    r.add_argument("--config", default=None, help="설정 파일 경로(기본 config/default.yaml)")
    r.add_argument("--out", default=None, help="리포트 저장 경로")
    r.set_defaults(func=cmd_report)
    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
