"""종목별 주요 지표 요약표: 값 → 상태(과매도·과매수·상승·하락·특이) → 한 줄 해석.

판정 기준은 DEFS에 모여 있고, 화면의 '지표 설명'도 같은 DEFS를 쓴다.
상태 코드: oversold(과매도) overbought(과매수) bull(상승) bear(하락) special(특이) neutral(중립) na(데이터 없음)
"""

from . import indicators as ind

DEFS = [
    # key, 그룹, 이름, 기준 설명
    ("rsi", "과매수·과매도", "RSI (14)", "최근 14일 상승폭과 하락폭의 비율. 30 이하 과매도, 70 이상 과매수"),
    (
        "stoch",
        "과매수·과매도",
        "스토캐스틱 (14,3,3)",
        "최근 14일 가격 범위에서 종가 위치. 20 이하 과매도, 80 이상 과매수. %K가 %D를 위로 뚫으면 반등 신호",
    ),
    ("willr", "과매수·과매도", "윌리엄스 %R (14)", "스토캐스틱과 비슷하나 0~−100. −80 이하 과매도, −20 이상 과매수"),
    ("cci", "과매수·과매도", "CCI (20)", "평균 가격에서 얼마나 벗어났는지. −100 이하 과매도, +100 이상 과매수"),
    ("mfi", "과매수·과매도", "MFI (14)", "거래대금을 반영한 RSI. 20 이하 과매도, 80 이상 과매수"),
    ("pctb", "과매수·과매도", "볼린저 %B", "볼린저 밴드 안 위치. 0 이하 하단 이탈(과매도), 1 이상 상단 돌파(과매수)"),
    ("disparity", "과매수·과매도", "이격도 (20일)", "주가 ÷ 20일선 × 100. 92 이하 과매도, 108 이상 과매수"),
    (
        "macd",
        "추세",
        "MACD (12,26,9)",
        "MACD선이 시그널선 위면 상승 모멘텀, 아래면 하락 모멘텀. 0선 위·아래로 큰 추세 판단",
    ),
    ("adx", "추세", "ADX (14)", "추세의 세기. 25 이상 뚜렷한 추세, 20 이하 횡보. 방향은 +DI와 −DI 중 큰 쪽"),
    ("maalign", "추세", "이동평균 배열", "20일 > 60일 > 120일이면 정배열(상승), 반대면 역배열(하락)"),
    ("ma200", "추세", "200일선", "장기 추세 기준선. 위면 장기 상승, 아래면 장기 하락"),
    ("atrpct", "변동성", "ATR %", "하루 평균 변동폭 ÷ 주가. 5% 이상이면 변동성이 큰 종목"),
    (
        "bbwidth",
        "변동성",
        "볼린저 밴드폭",
        "밴드 폭이 최근 6개월 중 하위 10%면 '수축': 곧 큰 움직임이 나올 수 있음(방향은 알 수 없음)",
    ),
    (
        "volratio",
        "거래량",
        "거래량 비율 (5일/20일)",
        "최근 5일 평균 거래량 ÷ 20일 평균. 1.5배 이상 급증, 0.7배 이하 감소",
    ),
    (
        "obv",
        "거래량",
        "OBV 신호",
        "최근 20일 주가와 거래량 누적(OBV)의 방향 비교. 주가 하락 중 OBV 상승은 매집, 반대는 분산",
    ),
    ("high52", "위치", "52주 고점 대비", "고점에서 얼마나 내려왔는지"),
    ("range52", "위치", "52주 범위 내 위치", "52주 최저가 0% ~ 최고가 100% 사이 어디에 있는지"),
]
GROUPS = ["과매수·과매도", "추세", "변동성", "거래량", "위치"]
STATE_LABEL = {
    "oversold": "과매도",
    "overbought": "과매수",
    "bull": "상승",
    "bear": "하락",
    "special": "특이",
    "neutral": "중립",
    "na": "-",
}


def _last(xs):
    return xs[-1] if xs else None


def _band(v, lo, hi):
    if v is None:
        return "na"
    return "oversold" if v <= lo else "overbought" if v >= hi else "neutral"


def build(candles: list[dict], obv_trend: str | None = None) -> dict:
    """candles: 오래된 순 [{date, open, high, low, close, volume}]"""
    c = [x["close"] for x in candles]
    h = [x["high"] for x in candles]
    lo = [x["low"] for x in candles]
    v = [x["volume"] for x in candles]
    last = c[-1]

    rsi = ind.rsi(c)
    st = ind.stochastic(h, lo, c)
    wr = ind.williams_r(h, lo, c)
    cc = ind.cci(h, lo, c)
    mf = ind.mfi(h, lo, c, v)
    bb = ind.bollinger(c)
    md = ind.macd(c)
    ad = ind.adx(h, lo, c)
    at = ind.atr(h, lo, c)
    ma = {n: ind.sma(c, n) for n in (20, 60, 120, 200)}

    items = {}

    def put(key, value, display, state, note):
        items[key] = {"value": value, "display": display, "state": state, "label": STATE_LABEL[state], "note": note}

    # 과매수·과매도
    r = _last(rsi)
    put(
        "rsi",
        r,
        f"{r:.0f}" if r is not None else "-",
        _band(r, 30, 70),
        "과매도권" if r is not None and r <= 30 else "과매수권" if r is not None and r >= 70 else "보통",
    )
    k, d = _last(st["k"]), _last(st["d"])
    kp, dp = (st["k"][-2], st["d"][-2]) if len(c) > 1 else (None, None)
    cross_up = None not in (k, d, kp, dp) and kp <= dp and k > d
    cross_dn = None not in (k, d, kp, dp) and kp >= dp and k < d
    put(
        "stoch",
        k,
        f"{k:.0f} / {d:.0f}" if k is not None and d is not None else "-",
        _band(k, 20, 80),
        "%K가 %D 상향 돌파: 반등 신호" if cross_up else "%K가 %D 하향 돌파: 하락 신호" if cross_dn else "%K / %D",
    )
    w = _last(wr)
    put("willr", w, f"{w:.0f}" if w is not None else "-", _band(w, -80, -20), "0에 가까울수록 최근 고점 부근")
    ci = _last(cc)
    put("cci", ci, f"{ci:.0f}" if ci is not None else "-", _band(ci, -100, 100), "평균 대비 이탈 정도")
    m = _last(mf)
    put("mfi", m, f"{m:.0f}" if m is not None else "-", _band(m, 20, 80), "거래대금 기준 매수·매도 압력")
    up, lw = _last(bb["upper"]), _last(bb["lower"])
    pb = (last - lw) / (up - lw) if up is not None and lw is not None and up != lw else None
    put("pctb", pb, f"{pb * 100:.0f}%" if pb is not None else "-", _band(pb, 0, 1), "0% 하단 · 100% 상단")
    m20 = _last(ma[20])
    disp = last / m20 * 100 if m20 else None
    put("disparity", disp, f"{disp:.1f}" if disp is not None else "-", _band(disp, 92, 108), "100 = 20일선과 같음")

    # 추세
    ml, sg, hs = _last(md["macd"]), _last(md["signal"]), md["hist"]
    if ml is None or sg is None:
        put("macd", None, "-", "na", "데이터 부족")
    else:
        rising = len(hs) > 1 and hs[-2] is not None and hs[-1] > hs[-2]
        put(
            "macd",
            ml - sg,
            ("시그널 위" if ml > sg else "시그널 아래") + (" · 0선 위" if ml > 0 else " · 0선 아래"),
            "bull" if ml > sg else "bear",
            ("막대가 위로 올라오는 중" if rising else "막대가 아래로 내려가는 중")
            + (": 하락 둔화" if ml < sg and rising else ": 상승 둔화" if ml > sg and not rising else ""),
        )
    a, p, n_ = _last(ad["adx"]), _last(ad["pdi"]), _last(ad["mdi"])
    if a is None:
        put("adx", None, "-", "na", "데이터 부족")
    elif a < 20:
        put("adx", a, f"{a:.0f}", "neutral", f"추세 약함(횡보) · +DI {p:.0f} / −DI {n_:.0f}")
    else:
        put(
            "adx",
            a,
            f"{a:.0f}",
            "bull" if p > n_ else "bear",
            f"{'뚜렷한' if a >= 25 else '약한'} {'상승' if p > n_ else '하락'} 추세 · +DI {p:.0f} / −DI {n_:.0f}",
        )
    a20, a60, a120 = m20, _last(ma[60]), _last(ma[120])
    if None in (a20, a60, a120):
        put("maalign", None, "-", "na", "데이터 부족")
    elif a20 > a60 > a120:
        put("maalign", 1, "정배열", "bull", "20 > 60 > 120일선")
    elif a20 < a60 < a120:
        put("maalign", -1, "역배열", "bear", "20 < 60 < 120일선")
    else:
        put("maalign", 0, "혼조", "neutral", "이동평균이 엉켜 있음: 추세 전환 구간일 수 있음")
    m200 = _last(ma[200])
    g = last / m200 - 1 if m200 else None
    put(
        "ma200",
        g,
        f"{g * 100:+.1f}%" if g is not None else "-",
        "na" if g is None else "bull" if g > 0 else "bear",
        "200일선 대비" if g is not None else "200일 이상 데이터 필요",
    )

    # 변동성
    atp = _last(at) / last if _last(at) else None
    put(
        "atrpct",
        atp,
        f"{atp * 100:.1f}%" if atp is not None else "-",
        "na" if atp is None else "special" if atp >= 0.05 else "neutral",
        "변동성 큰 종목: 분할 간격을 넓게" if atp is not None and atp >= 0.05 else "하루 평균 변동폭",
    )
    widths = [
        (u - lw2) / mid if u is not None and lw2 is not None and mid else None
        for u, lw2, mid in zip(bb["upper"], bb["lower"], bb["mid"], strict=True)
    ]
    recent = [x for x in widths[-126:] if x is not None]
    bw = _last(widths)
    if bw is None or len(recent) < 60:
        put("bbwidth", bw, "-", "na", "데이터 부족")
    else:
        pct_rank = sum(x <= bw for x in recent) / len(recent)
        squeeze = pct_rank <= 0.1
        put(
            "bbwidth",
            bw,
            f"{bw * 100:.1f}%",
            "special" if squeeze else "neutral",
            "변동성 수축: 큰 움직임이 나올 수 있음"
            if squeeze
            else "변동성 확대: 6개월 중 가장 넓은 편"
            if pct_rank >= 0.9
            else f"6개월 범위 중 {pct_rank * 100:.0f}% 위치 (0%=가장 좁음)",
        )

    # 거래량
    if len(v) >= 20 and sum(v[-20:]):
        vr = (sum(v[-5:]) / 5) / (sum(v[-20:]) / 20)
        put(
            "volratio",
            vr,
            f"{vr:.2f}배",
            "special" if vr >= 1.5 or vr <= 0.7 else "neutral",
            "거래량 급증: 주가 방향과 함께 보세요"
            if vr >= 1.5
            else "거래량 감소: 관심이 줄어드는 중"
            if vr <= 0.7
            else "보통",
        )
    else:
        put("volratio", None, "-", "na", "데이터 부족")
    put(
        "obv",
        None,
        {"accumulation": "매집", "distribution": "분산", "aligned": "같은 방향"}.get(obv_trend, "-"),
        {"accumulation": "oversold", "distribution": "overbought"}.get(obv_trend, "neutral" if obv_trend else "na"),
        {
            "accumulation": "주가는 내렸는데 거래량 누적은 증가",
            "distribution": "주가는 올랐는데 거래량 누적은 감소",
            "aligned": "거래량 누적이 주가와 같은 방향",
        }.get(obv_trend, "데이터 부족"),
    )

    # 위치
    year = c[-252:]
    hi52, lo52 = max(year), min(year)
    fh = last / hi52 - 1
    put(
        "high52",
        fh,
        f"{fh * 100:+.1f}%",
        "oversold" if fh <= -0.3 else "neutral",
        "고점 대비 30% 이상 하락" if fh <= -0.3 else "고점 대비",
    )
    pos = (last - lo52) / (hi52 - lo52) if hi52 > lo52 else None
    put(
        "range52",
        pos,
        f"{pos * 100:.0f}%" if pos is not None else "-",
        "na" if pos is None else "oversold" if pos <= 0.15 else "overbought" if pos >= 0.9 else "neutral",
        "52주 최저가 근처"
        if pos is not None and pos <= 0.15
        else "52주 최고가 근처"
        if pos is not None and pos >= 0.9
        else "0% 최저 ~ 100% 최고",
    )

    osc = [items[k]["state"] for k, grp, *_ in DEFS if grp == "과매수·과매도"]
    trend = [items[k]["state"] for k, grp, *_ in DEFS if grp == "추세"]
    bull, bear = trend.count("bull"), trend.count("bear")
    summary = {
        "oversold": osc.count("oversold"),
        "overbought": osc.count("overbought"),
        "oscTotal": sum(s != "na" for s in osc),
        "bull": bull,
        "bear": bear,
        "trend": "상승" if bull >= 3 else "하락" if bear >= 3 else "혼조",
    }
    summary["comment"] = _comment(summary)

    out = [{"key": k, "group": grp, "name": name, "def": desc, **items[k]} for k, grp, name, desc in DEFS]
    series = {
        "stochK": st["k"],
        "stochD": st["d"],
        "willr": wr,
        "cci": cc,
        "mfi": mf,
        "adx": ad["adx"],
        "pdi": ad["pdi"],
        "mdi": ad["mdi"],
    }
    return {
        "items": out,
        "summary": summary,
        "series": {k: [round(x, 2) if x is not None else None for x in s] for k, s in series.items()},
    }


def _comment(s: dict) -> str:
    if s["oversold"] >= 4 and s["trend"] == "하락":
        return "과매도 지표가 많지만 추세는 아직 하락입니다. 싸졌지만 바닥은 확인되지 않았습니다."
    if s["oversold"] >= 4:
        return "과매도 지표가 많고 추세 하락은 약해졌습니다. 나눠 사는 방식에서 관심 있게 볼 구간입니다."
    if s["overbought"] >= 4:
        return "과매수 지표가 많습니다. 단기 과열: 추가매수를 서두를 이유가 없는 구간입니다."
    if s["trend"] == "상승":
        return "추세 지표 대부분이 상승입니다. 과매도·과매수 신호는 뚜렷하지 않습니다."
    if s["trend"] == "하락":
        return "추세 지표 대부분이 하락입니다. 과매도 신호가 더 쌓이는지 지켜보세요."
    return "지표가 엇갈립니다. 뚜렷한 신호가 없는 구간입니다."
