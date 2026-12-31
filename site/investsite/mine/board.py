"""전략 보드: 종목마다 정해 둔 규칙을 대 보고 지금 어느 칸에 들어가는지와 그 근거를 만든다.

대상 투자 방식: 떨어질 때 나눠 사고 오래 보유.
규칙은 모두 이 파일에 있고 화면의 '판단 기준'에도 그대로 적는다. 매수 추천이 아니라 내가 정한 규칙의 점검표다.
"""

from __future__ import annotations

WEIGHT_LIMIT = 0.25  # 한 종목 비중 상한

ACTIONS = {
    "buy": ("분할매수 구간", "충분히 떨어졌고 하락이 둔해졌습니다. 미리 정한 다음 차수를 검토할 조건이 갖춰졌습니다."),
    "wait": ("분할매수 준비", "많이 떨어졌지만 하락이 아직 멈추지 않았습니다. 반등 신호(MACD 개선, 20일선 회복)는 나오지 않았습니다."),
    "hold": ("보유·관망", "규칙에 걸리는 신호가 없습니다. 정해 둔 매수선에 닿는지만 보면 됩니다."),
    "hot": ("추가매수 보류", "단기 과열 기준을 넘었습니다. 새로 사는 규칙에는 해당하지 않습니다."),
}
ORDER = {"buy": 0, "wait": 1, "hold": 2, "hot": 3}


def _pct(x: float) -> str:
    return f"{x * 100:+.1f}%"


def dip_checks(stats: dict) -> list[dict]:
    """얼마나 싸졌나: 다섯 조건 중 몇 개를 채웠는지가 하락 점수(0~5). 보드와 종목 상세가 같은 기준을 쓴다."""
    fh, rsi, vs, pb = (stats.get(k) for k in ("fromHigh52", "rsi", "vsMa200", "percentB"))
    row = lambda name, v, ok, now: {"name": name, "ok": None if v is None else bool(ok), "now": "자료 없음" if v is None else now}
    return [
        row("52주 고점보다 20% 이상 낮음", fh, fh is not None and fh <= -0.2, _pct(fh or 0)),
        row("52주 고점보다 35% 이상 낮음", fh, fh is not None and fh <= -0.35, _pct(fh or 0)),
        row("RSI 35 이하", rsi, rsi is not None and rsi <= 35, f"{rsi or 0:.0f}"),
        row("200일선 아래", vs, vs is not None and vs < 0, _pct(vs or 0)),
        row("볼린저 밴드 아래쪽 20% 안", pb, pb is not None and pb <= 0.2, f"{(pb or 0) * 100:.0f}%"),
    ]


def turning_signs(stats: dict, series: dict) -> list[str]:
    """하락이 멈추는 신호. 하나라도 있으면 '멈춤'으로 본다."""
    out = []
    hist = [h for h in series.get("macdHist", []) if h is not None]
    ma20 = (series.get("ma20") or [None])[-1]
    if len(hist) >= 3 and hist[-1] < 0 and hist[-1] > hist[-2] > hist[-3]:
        out.append("MACD 막대가 2일 연속 올라오는 중")
    elif len(hist) >= 2 and hist[-1] >= 0 > hist[-2]:
        out.append("MACD가 상승으로 바뀜")
    if ma20 and stats["last"] > ma20 and (stats.get("fromHigh52") or 0) <= -0.1:
        out.append("20일선 회복")
    dv = stats.get("divergence")
    if dv and dv.get("found"):
        out.append(f"RSI 상승 다이버전스({dv['first']['date'][5:]}과 {dv['second']['date'][5:]}: 주가 저점은 낮아졌는데 RSI 저점은 높아짐)")
    return out


def evaluate(stats: dict, series: dict, flows: list | None, fin: dict | None, holding: dict | None, strategy: dict | None,
             weight_limit: float = WEIGHT_LIMIT) -> dict:
    """한 종목 평가. series 는 오래된 순 리스트(macdHist, ma20 의 끝부분이면 된다)."""
    last, fin, strategy = stats["last"], fin or {}, strategy or {}
    checks = dip_checks(stats)
    dip = sum(c["ok"] is True for c in checks)
    signs = turning_signs(stats, series)
    plus = [f"{c['name']} (지금 {c['now']})" for c in checks if c["ok"]] + signs
    minus, info = [], []
    hist = [h for h in series.get("macdHist", []) if h is not None]
    if len(hist) >= 2 and hist[-1] < 0 and hist[-1] < hist[-2]:
        minus.append("MACD 막대가 더 내려가는 중")

    # 거래량, 빚투, 공매도 (국내 종목)
    if stats.get("obvTrend") == "accumulation":
        plus.append("OBV 매집: 주가는 내렸는데 거래량 누적은 늘어남")
    elif stats.get("obvTrend") == "distribution":
        minus.append("OBV 분산: 주가는 올랐는데 거래량 누적은 줄어듦")
    cr = stats.get("credit")
    if cr:
        if cr["rate"] >= 0.05:
            minus.append(f"신용잔고율 {cr['rate'] * 100:.1f}%로 높음: 하락하면 반대매매로 낙폭이 커질 수 있음")
        elif cr["change20"] >= 0.003:
            minus.append(f"신용잔고율이 20일 새 {cr['change20'] * 100:+.1f}%p: 빚내서 사는 매수가 늘어남")
        elif cr["change20"] <= -0.003:
            plus.append(f"신용잔고율이 20일 새 {cr['change20'] * 100:+.1f}%p: 반대매매 부담이 줄어듦")
    sh = stats.get("short")
    if sh and sh["avg20"] >= 0.1:
        info.append(f"공매도 비중 20일 평균 {sh['avg20'] * 100:.1f}%로 높음")

    # 가치 (DART 공시. 증권사 목표가와 추정치는 쓰지 않는다)
    value, bps, eps = 0, fin.get("bps"), fin.get("eps_hist") or []
    if bps and bps > 0:
        if last <= bps * 1.1:
            value += 1
            plus.append(f"PBR {last / bps:.2f}배: 주당 순자산 {bps:,.0f}원 근처")
        else:
            info.append(f"PBR {last / bps:.1f}배, 1배 가격({bps:,.0f}원)까지 {_pct(bps / last - 1)}")
    if eps and fin.get("eps_ttm") is not None and eps[-1] > 0:
        g = fin["eps_ttm"] / eps[-1] - 1
        if g >= 0.1:
            value += 1
            plus.append(f"최근 4개 분기 EPS가 지난 사업연도보다 {_pct(g)}")
        elif g <= -0.1:
            minus.append(f"최근 4개 분기 EPS가 지난 사업연도보다 {_pct(g)}")

    if flows:
        net5 = sum((r.get("foreigner") or 0) + (r.get("institution") or 0) for r in flows[-5:])
        (plus if net5 > 0 else minus).append(f"최근 5일 외국인+기관 {'순매수' if net5 > 0 else '순매도'} {net5:+,.0f}주")

    hot = []
    if stats.get("rsi") is not None and stats["rsi"] >= 70:
        hot.append(f"RSI {stats['rsi']:.0f}: 과매수")
    if stats.get("vsMa200") is not None and stats["vsMa200"] >= 0.3:
        hot.append(f"200일선보다 {_pct(stats['vsMa200'])}")
    minus += hot

    weight = (holding or {}).get("weight")
    over = weight is not None and weight > weight_limit
    if over:
        minus.append(f"비중 {weight * 100:.1f}%: 상한 {weight_limit * 100:.0f}%를 넘음")
    waiting = [lv for lv in strategy.get("levels", []) if not lv.get("done")]
    nxt = None
    if waiting:
        price = max(lv["price"] for lv in waiting)
        nxt = {"price": price, "gap": price / last - 1, "reached": last <= price}
        (plus if nxt["reached"] else info).append(f"다음 매수선({price:,.0f})에 닿음" if nxt["reached"] else f"다음 매수선({price:,.0f})까지 {_pct(nxt['gap'])}")
    else:
        info.append("분할매수 계획 없음")
    if not strategy.get("thesis"):
        info.append("투자 논리를 적지 않음")

    code = "hot" if hot else "buy" if dip >= 3 and signs else "wait" if dip >= 3 else "hold"
    label, summary = ACTIONS[code]
    if code in ("buy", "wait") and over:
        summary += " 다만 비중이 이미 상한을 넘었습니다."
    if code == "hold" and value >= 2:
        summary += " 가치 조건 두 개는 모두 채웠습니다."
    return {"action": {"code": code, "label": label, "summary": summary}, "dips": checks, "dipScore": dip, "valueScore": value,
            "turning": signs, "overWeight": over, "nextLevel": nxt, "reasons": {"plus": plus, "minus": minus, "info": info}}


def portfolio_summary(rows: list[dict], weight_limit: float = WEIGHT_LIMIT) -> dict:
    counts = dict.fromkeys(ACTIONS, 0)
    for r in rows:
        counts[r["eval"]["action"]["code"]] += 1
    notes, down = [], counts["buy"] + counts["wait"]
    if rows and down / len(rows) >= 0.5:
        notes.append(f"보유 {len(rows)}종목 중 {down}종목이 하락 점수 3점 이상입니다. 한꺼번에 떨어진 상태라 나눠 살 돈의 순서를 먼저 정해야 합니다.")
    if counts["wait"] >= 2 and counts["wait"] > counts["buy"]:
        notes.append("하락이 아직 멈추지 않은 종목이 더 많습니다.")
    if counts["hot"]:
        notes.append(f"과열 기준을 넘은 종목이 {counts['hot']}개 있습니다.")
    over = [r["name"] for r in rows if r["eval"]["overWeight"]]
    if over:
        notes.append(f"비중 상한 {weight_limit * 100:.0f}%를 넘은 종목: {', '.join(over)}")
    no_plan = [r["name"] for r in rows if r["eval"]["nextLevel"] is None]
    if no_plan:
        notes.append(f"분할매수 계획이 없는 종목: {', '.join(no_plan)}")
    return {"counts": counts, "notes": notes or ["규칙에 걸리는 신호가 없습니다."], "weightLimit": weight_limit}
