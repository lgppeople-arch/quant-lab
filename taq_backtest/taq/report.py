"""HTML 리포트: 요약, 누적수익·낙폭 차트(인라인 SVG), 국면별 결과, walk-forward, 가정."""

from __future__ import annotations

import html
from datetime import datetime

import numpy as np
import pandas as pd

from .metrics import drawdown

COLORS = ["#6b7280", "#d97706", "#2563eb", "#059669"]


def _fmt(v, kind="pct"):
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return "-"
    if isinstance(v, (bool, np.bool_)):
        return "예" if v else ""
    if isinstance(v, (int, np.integer)):
        return f"{v:,}"
    if kind == "pct":
        return f"{v:.1%}"
    return f"{v:,.2f}"


PCT_COLS = {"CAGR", "변동성", "MDD", "수익률", "달러 수익률", "원화 수익률", "원화 MDD", "원/달러 변화",
            "평균 QQQ 비중", "QQQ", "PSQ 실제", "-1×QQQ", "차이(실제-단순)", "QQQ 변동성",
            "달러 기준 기여", "원화 수익 기여", "환율 효과", "ma.buffer"}


def table(df: pd.DataFrame, index=True, pct_cols=PCT_COLS, highlight_neg=True) -> str:
    cols = list(df.columns)
    head = ("<th></th>" if index else "") + "".join(f"<th>{html.escape(str(c))}</th>" for c in cols)
    body = []
    for idx, row in df.iterrows():
        cells = f"<th>{html.escape(str(idx))}</th>" if index else ""
        for c in cols:
            v = row[c]
            if isinstance(v, str):
                txt, neg = html.escape(v), False
            else:
                kind = "pct" if c in pct_cols else "num"
                if c in ("일수", "보유일수", "검증연도", "횟수", "ma.consecutive"):
                    v = int(v) if pd.notna(v) else v
                txt = _fmt(v, kind)
                neg = highlight_neg and isinstance(v, (float, np.floating)) and v < 0
            cells += f'<td class="{"neg" if neg else ""}">{txt}</td>'
        body.append(f"<tr>{cells}</tr>")
    return f'<div class="tw"><table><thead><tr>{head}</tr></thead><tbody>{"".join(body)}</tbody></table></div>'


def svg_lines(series: dict[str, pd.Series], title: str, pct_axis: bool = False, log: bool = False,
              width=900, height=320) -> str:
    """간단한 선 그래프(SVG). 외부 라이브러리 없이 브라우저에서 바로 보인다."""
    pad_l, pad_r, pad_t, pad_b = 60, 16, 30, 28
    frames = {k: v.dropna() for k, v in series.items() if len(v.dropna())}
    allv = pd.concat(frames.values())
    x0, x1 = allv.index.min(), allv.index.max()
    vals = np.log(allv.clip(lower=1e-9)) if log else allv
    y0, y1 = float(vals.min()), float(vals.max())
    if y1 == y0:
        y1 = y0 + 1
    W, H = width - pad_l - pad_r, height - pad_t - pad_b

    def X(t):
        return pad_l + (t - x0).days / max((x1 - x0).days, 1) * W

    def Y(v):
        v = np.log(max(v, 1e-9)) if log else v
        return pad_t + (1 - (v - y0) / (y1 - y0)) * H

    parts = [f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="{html.escape(title)}">',
             f'<text x="{pad_l}" y="18" class="ct">{html.escape(title)}</text>']
    for k in range(5):
        v = y0 + (y1 - y0) * k / 4
        yy = pad_t + (1 - k / 4) * H
        label_v = np.exp(v) if log else v
        label = f"{label_v:.0%}" if pct_axis else f"{label_v:,.2f}"
        parts.append(f'<line x1="{pad_l}" x2="{width - pad_r}" y1="{yy:.1f}" y2="{yy:.1f}" class="grid"/>')
        parts.append(f'<text x="{pad_l - 6}" y="{yy + 4:.1f}" class="ax" text-anchor="end">{label}</text>')
    for year in range(x0.year + 1, x1.year + 1, max(1, (x1.year - x0.year) // 8)):
        xx = X(pd.Timestamp(f"{year}-01-01"))
        parts.append(f'<text x="{xx:.1f}" y="{height - 8}" class="ax" text-anchor="middle">{year}</text>')
    legend_x = pad_l + 14 + 13 * len(title)
    for i, (name, s) in enumerate(frames.items()):
        s = s.iloc[:: max(1, len(s) // 1500)]
        pts = " ".join(f"{X(t):.1f},{Y(v):.1f}" for t, v in s.items())
        color = COLORS[i % len(COLORS)]
        parts.append(f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="1.6"/>')
        parts.append(f'<rect x="{legend_x}" y="9" width="10" height="10" fill="{color}"/>'
                     f'<text x="{legend_x + 14}" y="18" class="lg">{html.escape(name)}</text>')
        legend_x += 30 + 11 * len(name)
    parts.append("</svg>")
    return "".join(parts)


CSS = """
:root{--bg:#fbfbfa;--fg:#1f2328;--mut:#5b6470;--line:#e3e5e8;--card:#fff;--neg:#b42318;--warn:#fff7e6}
@media (prefers-color-scheme:dark){:root{--bg:#15171a;--fg:#e8eaed;--mut:#a0a7b1;--line:#2c3036;--card:#1c1f23;--neg:#ff8a80;--warn:#2b2414}}
body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.55 -apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo","Noto Sans KR",sans-serif}
main{max-width:980px;margin:0 auto;padding:24px 16px 64px}
h1{font-size:24px;margin:0 0 4px}h2{font-size:18px;margin:36px 0 8px;border-bottom:1px solid var(--line);padding-bottom:6px}
p.mut,.mut{color:var(--mut)}.warn{background:var(--warn);border:1px solid var(--line);padding:10px 14px;border-radius:8px}
.tw{overflow-x:auto}table{border-collapse:collapse;font-variant-numeric:tabular-nums;font-size:13.5px;min-width:100%}
th,td{padding:5px 9px;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap}
thead th{color:var(--mut);font-weight:600}tbody th{text-align:left;font-weight:600}td.neg{color:var(--neg)}
svg{width:100%;height:auto;background:var(--card);border:1px solid var(--line);border-radius:8px;margin:8px 0}
svg .grid{stroke:var(--line)}svg .ax{fill:var(--mut);font-size:11px}svg .ct{fill:var(--fg);font-size:13px;font-weight:600}
svg .lg{fill:var(--fg);font-size:12px}ul{padding-left:20px}code{font-size:13px}
"""


def build_html(ctx: dict) -> str:
    res = ctx["results"]
    start = ctx["start"]
    eq = {r.name: (1 + r.returns.loc[start:]).cumprod() for r in res}
    dd = {r.name: drawdown(r.returns.loc[start:]) for r in res}
    s = []
    s.append(f"<h1>TAQ 3+3 백테스트 리포트</h1><p class='mut'>데이터: {html.escape(ctx['source'])} · 평가 구간 "
             f"{start:%Y-%m-%d} ~ {ctx['end']:%Y-%m-%d} · 생성 {datetime.now():%Y-%m-%d %H:%M}</p>")
    if ctx["source"] == "synthetic":
        s.append("<p class='warn'><b>합성 데이터입니다.</b> 위기·달러약세 국면의 모양만 흉내 낸 가짜 시장이라 "
                 "숫자 자체에는 의미가 없습니다. 엔진이 규칙대로 돌아가는지 확인하는 용도입니다.</p>")
    s.append("<h2>1. 요약 (비용 차감 후, 달러 기준)</h2>")
    s.append(table(ctx["summary"]))
    s.append("<p class='mut'>샤프·소르티노는 SGOV(초단기 국채) 수익률을 무위험수익률로 뺀 초과수익 기준. "
             "연회전율 = 1년간 매매한 비중 합의 절반. 신호는 t일 종가로 계산하고 t+1일 종가에 체결.</p>")
    s.append("<h2>2. 누적수익과 낙폭</h2>")
    s.append(svg_lines(eq, "누적수익 (시작=1, 로그 축)", log=True))
    s.append(svg_lines(dd, "낙폭 (고점 대비)", pct_axis=True))
    s.append("<h2>3. 스트레스 구간</h2>")
    st = ctx["stress"].pivot_table(index=["구간", "기간"], columns="전략", values=["수익률", "MDD"], sort=False)
    st.columns = [f"{b} {a}" for a, b in st.columns]
    st.index = [f"{a} ({b})" for a, b in st.index]
    s.append(table(st, pct_cols=set(st.columns)))
    s.append("<h2>4. 달러 약세 구간 — 헤지 안 된 꼬리 위험</h2>")
    s.append("<p class='mut'>달러 약세 구간은 광의 달러지수(DTWEXBGS) 126영업일 변화율 ≤ -5%가 20일 이상 이어진 때로 정의했습니다"
             "(사후 분석용 정의). 원화 투자자에게는 달러 자산 가치가 줄어드는 구간이라 달러 수익률과 원화 수익률을 나눠 봅니다.</p>")
    if len(ctx["dollar_weak"]):
        dw = ctx["dollar_weak"].copy()
        dw.index = dw["구간"] + " · " + dw["전략"]
        s.append(table(dw.drop(columns=["구간", "전략"])))
    else:
        s.append("<p>정의에 맞는 구간이 없습니다.</p>")
    s.append("<h2>5. 연도별 수익률</h2>")
    s.append(table(ctx["yearly"], pct_cols=set(ctx["yearly"].columns)))
    s.append("<h2>6. Walk-forward (과적합 점검)</h2>")
    s.append(f"<p class='mut'>보완 버전 파라미터 {ctx['wf'].n_combos}개 조합 중, 직전 {ctx['wf_cfg']['train_years']}년 샤프가 "
             f"가장 높은 조합을 다음 {ctx['wf_cfg']['test_years']}년에 적용해 이어 붙였습니다. 학습 샤프 대비 검증 샤프가 "
             "크게 떨어지면 과적합 신호입니다. 시도한 조합 수: " + str(ctx["wf"].n_combos) + "개.</p>")
    s.append(table(ctx["wf"].choices.set_index("검증연도"), pct_cols={"ma.buffer"}))
    s.append(table(ctx["wf_summary"]))
    s.append("<h2>7. 인버스 ETF</h2>")
    s.append("<p class='mut'>인버스 ETF는 매일 -1배·-2배를 맞추므로 1년 수익률이 '-배수 × 기초자산 1년 수익률'과 다릅니다(변동성 감가). "
             "상장 전 구간은 '배수 × 기초 일간수익률 - 일할 보수'로 합성했습니다.</p>")
    s.append(table(ctx["decay"]))
    s.append("<p class='mut'>코스피 인버스 2X 기여(보완 버전) — 원화 수익과 환율 효과 분리</p>")
    s.append(table(ctx["fx"]) if len(ctx["fx"]) else "<p>보유 기간이 없습니다.</p>")
    s.append("<p class='mut'>인버스 청산 사유 횟수(보완 버전)</p>")
    s.append(table(ctx["exit_counts"]))
    s.append("<h2>8. 가정과 한계</h2><ul>" + "".join(f"<li>{html.escape(a)}</li>" for a in ctx["assumptions"]) + "</ul>")
    return (f"<!doctype html><html lang='ko'><head><meta charset='utf-8'><meta name='viewport' "
            f"content='width=device-width,initial-scale=1'><title>TAQ 3+3 백테스트</title><style>{CSS}</style></head>"
            f"<body><main>{''.join(s)}</main></body></html>")
