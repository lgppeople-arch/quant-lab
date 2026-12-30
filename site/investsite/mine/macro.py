"""매크로 지표 11개: FRED(유동성, 금리, 신용, 환율)와 토스(지수, 반도체 ETF, 코스피 외국인 수급)를 정해진 기준으로 나눠 본다.

값을 받는 일은 하지 않는다(받기는 live.py). 기준은 화면의 '판단 기준'에 그대로 적는다.
"""

from __future__ import annotations

from datetime import date, timedelta

FRED_IDS = ["WALCL", "WTREGEN", "RRPONTSYD", "DGS10", "T10Y2Y", "BAMLH0A0HYM2", "VIXCLS", "DTWEXBGS", "DEXKOUS"]


# ---- 계산 도우미 -----------------------------------------------------------------------
def value_at(rows: list[dict], day: str) -> float | None:
    """day 당일 또는 그 이전 가장 최근 값."""
    best = None
    for r in rows:
        if r["date"] <= day:
            best = r["value"]
        else:
            break
    return best


def days_ago(rows: list[dict], days: int) -> float | None:
    if not rows:
        return None
    last = date.fromisoformat(rows[-1]["date"])
    return value_at(rows, (last - timedelta(days=days)).isoformat())


def net_liquidity(walcl: list[dict], tga: list[dict], rrp: list[dict]) -> list[dict]:
    """순유동성(조 달러) = 연준 총자산 − 재무부 일반계정(TGA) − 역레포.
    WALCL·WTREGEN은 백만 달러, RRPONTSYD는 십억 달러 단위라 맞춰서 계산한다."""
    out = []
    for w in walcl:
        t, r = value_at(tga, w["date"]), value_at(rrp, w["date"])
        if t is not None and r is not None:
            out.append({"date": w["date"], "value": round((w["value"] - t - r * 1000) / 1_000_000, 4)})
    return out


def _trend(closes: list[dict]) -> dict | None:
    """[{date, close}] → 200일선 위/아래, 200일선 방향."""
    c = [x["close"] for x in closes]
    if len(c) < 222:
        return None
    ma = sum(c[-200:]) / 200
    ma_prev = sum(c[-222:-22]) / 200
    return {"last": c[-1], "ma200": ma, "above": c[-1] > ma, "rising": ma > ma_prev, "vs": c[-1] / ma - 1}


def _tail(rows: list[dict], days: int = 400) -> list[dict]:
    if not rows:
        return []
    cut = (date.fromisoformat(rows[-1]["date"]) - timedelta(days=days)).isoformat()
    return [r for r in rows if r["date"] >= cut]


# ---- 판정 ---------------------------------------------------------------------------
STATUS_LABEL = {"good": "우호", "neutral": "중립", "bad": "비우호", "fear": "공포", "na": "자료 없음"}


def evaluate(fred: dict, market: dict, kospi_flows: list[dict] | None) -> dict:
    """fred: {id: rows}, market: {'KOSPI'|'SPY'|'SOXX': [{date, close}]}, kospi_flows: [{date, foreignNet}]"""
    items = []

    def add(key, group, name, unit, rows, status, now, why, value=None, change=None, chart_rows=None):
        last = rows[-1] if rows else None
        items.append(
            {
                "key": key,
                "group": group,
                "name": name,
                "unit": unit,
                "value": value if value is not None else (last["value"] if last else None),
                "date": last["date"] if last else None,
                "change": change,
                "status": status,
                "statusLabel": STATUS_LABEL[status],
                "now": now,
                "why": why,
                "series": _tail(chart_rows if chart_rows is not None else rows),
            }
        )

    # 1) 유동성
    nl = net_liquidity(fred.get("WALCL", []), fred.get("WTREGEN", []), fred.get("RRPONTSYD", []))
    if nl:
        prev = days_ago(nl, 91)
        ch = nl[-1]["value"] / prev - 1 if prev else None
        st = "na" if ch is None else "good" if ch >= 0.01 else "bad" if ch <= -0.01 else "neutral"
        now = {
            "good": "최근 3개월 유동성이 늘고 있어 위험자산에 우호적입니다.",
            "bad": "최근 3개월 유동성이 줄고 있어 위험자산에 부담입니다.",
            "neutral": "유동성이 큰 변화 없이 유지되고 있습니다.",
            "na": "비교할 과거 자료가 부족합니다.",
        }[st]
        add(
            "netliq",
            "유동성",
            "순유동성 (연준 자산 − TGA − 역레포)",
            "조 달러",
            nl,
            st,
            now,
            "시중에 풀린 달러의 양을 보는 대표 지표입니다. 기술주·반도체 같은 성장주는 유동성이 늘 때 강하고 줄 때 약한 경향이 있습니다.",
            change={"value": ch, "kind": "pct", "period": "3개월"} if ch is not None else None,
        )
    else:
        add(
            "netliq",
            "유동성",
            "순유동성 (연준 자산 − TGA − 역레포)",
            "조 달러",
            [],
            "na",
            "자료를 가져오지 못했습니다.",
            "",
        )

    # 2) 금리
    r10 = fred.get("DGS10", [])
    p10 = days_ago(r10, 91)
    d10 = r10[-1]["value"] - p10 if r10 and p10 is not None else None
    st = "na" if d10 is None else "bad" if d10 >= 0.5 else "good" if d10 <= -0.5 else "neutral"
    add(
        "dgs10",
        "금리",
        "미국 10년 국채금리",
        "%",
        r10,
        st,
        {
            "bad": "3개월 새 금리가 크게 올라 성장주 밸류에이션에 부담입니다.",
            "good": "3개월 새 금리가 크게 내려 성장주에 우호적입니다.",
            "neutral": "금리 변화가 크지 않습니다.",
            "na": "자료가 부족합니다.",
        }[st],
        "미래 이익의 현재 가치를 정하는 할인율입니다. 금리가 빠르게 오르면 이익이 먼 미래에 몰린 성장주가 가장 크게 흔들립니다.",
        change={"value": d10, "kind": "pp", "period": "3개월"} if d10 is not None else None,
    )

    curve = fred.get("T10Y2Y", [])
    if curve:
        now_v = curve[-1]["value"]
        recent_min = min((r["value"] for r in _tail(curve, 365)), default=now_v)
        if now_v < 0:
            st, now = "bad", "장단기 금리가 역전돼 있습니다. 과거 경기침체에 앞서 자주 나타난 신호입니다."
        elif recent_min < 0:
            st, now = (
                "bad",
                "1년 안에 역전됐다가 최근 풀렸습니다. 과거엔 역전이 풀리는 시점 전후로 침체와 증시 하락이 자주 왔습니다.",
            )
        else:
            st, now = "neutral", "금리 곡선이 정상(우상향)입니다."
    else:
        st, now = "na", "자료가 부족합니다."
    add(
        "t10y2y",
        "금리",
        "장단기 금리차 (10년 − 2년)",
        "%p",
        curve,
        st,
        now,
        "장기금리가 단기금리보다 낮아지는 '역전'은 경기침체의 대표적 선행 신호입니다.",
    )

    # 3) 신용·심리
    hy = fred.get("BAMLH0A0HYM2", [])
    ph = days_ago(hy, 91)
    dh = hy[-1]["value"] - ph if hy and ph is not None else None
    if not hy or dh is None:
        st = "na"
    elif hy[-1]["value"] >= 5 or dh >= 1.0:
        st = "bad"
    elif hy[-1]["value"] <= 3.5 and dh <= 0:
        st = "good"
    else:
        st = "neutral"
    add(
        "hy",
        "신용·심리",
        "하이일드 신용스프레드",
        "%",
        hy,
        st,
        {
            "bad": "신용 스프레드가 높거나 빠르게 벌어지고 있습니다. 위험 회피가 퍼지는 신호로, 주가 하락이 길어질 수 있습니다.",
            "good": "신용시장이 안정적입니다. 주가 조정이 금융 위기로 번질 위험은 낮아 보입니다.",
            "neutral": "신용 스프레드가 보통 수준입니다.",
            "na": "자료가 부족합니다.",
        }[st],
        "투기등급 회사채가 국채보다 얼마나 더 높은 금리를 줘야 팔리는지입니다. 주식보다 먼저 위험을 반영하는 경향이 있어 조기 경보로 씁니다.",
        change={"value": dh, "kind": "pp", "period": "3개월"} if dh is not None else None,
    )

    vix = fred.get("VIXCLS", [])
    vv = vix[-1]["value"] if vix else None
    st = "na" if vv is None else "fear" if vv >= 30 else "neutral" if vv >= 20 else "good"
    add(
        "vix",
        "신용·심리",
        "VIX (공포지수)",
        "",
        vix,
        st,
        {
            "fear": "공포 구간입니다. 위험 관리 관점에선 경계 구간이지만, 싸게 나눠 사려는 관점에선 눈여겨보는 구간입니다.",
            "neutral": "불안감이 있는 보통 구간입니다.",
            "good": "시장이 안정적입니다. 반대로 급락 기회는 드뭅니다.",
            "na": "자료가 부족합니다.",
        }[st],
        "S&P 500 옵션으로 계산한 향후 30일 예상 변동성입니다. 20 아래는 안정, 30 이상은 공포 구간으로 봅니다.",
    )

    # 4) 환율
    for key, sid, name, why, bad_note in (
        (
            "dxy",
            "DTWEXBGS",
            "달러 인덱스 (광의)",
            "달러가 강해지면 전 세계 자금이 미국으로 몰리고 신흥국·위험자산에서 빠지는 경향이 있습니다.",
            "달러가 빠르게 강해지고 있어 위험자산·신흥국에 부담입니다.",
        ),
        (
            "usdkrw",
            "DEXKOUS",
            "원/달러 환율",
            "원화가 약해지면 외국인 입장에서 한국 주식의 환차손이 커져 매도 압력이 생깁니다. 반대로 미국 주식 보유자는 원화 환산 이익이 늘어납니다.",
            "원화가 빠르게 약해지고 있어 외국인 매도 압력이 커질 수 있습니다.",
        ),
    ):
        rows = fred.get(sid, [])
        p = days_ago(rows, 91)
        ch = rows[-1]["value"] / p - 1 if rows and p else None
        st = "na" if ch is None else "bad" if ch >= 0.03 else "good" if ch <= -0.03 else "neutral"
        add(
            key,
            "환율",
            name,
            "원" if key == "usdkrw" else "",
            rows,
            st,
            {
                "bad": bad_note,
                "good": "3개월 새 달러가 약해져 위험자산·한국 증시에 우호적입니다.",
                "neutral": "큰 변화가 없습니다.",
                "na": "자료가 부족합니다.",
            }[st],
            why,
            change={"value": ch, "kind": "pct", "period": "3개월"} if ch is not None else None,
        )

    # 5) 업황·시장 추세 (토스 시세)
    for key, sym, name, why in (
        (
            "soxx",
            "SOXX",
            "반도체 업황 (SOXX ETF)",
            "미국 반도체 ETF의 추세로 반도체 사이클 위치를 봅니다. 200일선 위에서 200일선이 오르면 상승 사이클로 봅니다.",
        ),
        (
            "kospi",
            "KOSPI",
            "코스피 추세",
            "한국 시장 전체의 추세입니다. 200일선 아래·하락 중이면 개별 종목도 버티기 어렵습니다.",
        ),
        ("spx", "SPY", "S&P 500 추세 (SPY)", "미국 시장 전체의 추세입니다. 세계 위험자산 심리의 기준입니다."),
    ):
        closes = market.get(sym) or []
        t = _trend(closes)
        rows = [{"date": c["date"], "value": c["close"]} for c in closes]
        if not t:
            add(key, "업황·시장", name, "", rows, "na", "자료가 부족합니다.", why)
            continue
        st = "good" if t["above"] and t["rising"] else "bad" if not t["above"] and not t["rising"] else "neutral"
        now = {
            "good": "200일선 위에서 200일선도 오르는 상승 추세입니다.",
            "bad": "200일선 아래에서 200일선도 내리는 하락 추세입니다.",
            "neutral": "200일선 근처의 전환 구간입니다.",
        }[st]
        add(
            key,
            "업황·시장",
            name,
            "",
            rows,
            st,
            now,
            why,
            change={"value": t["vs"], "kind": "pct", "period": "200일선 대비"},
        )

    if kospi_flows:
        net20 = sum(r["foreignNet"] for r in kospi_flows[-20:])
        cum, acc = [], 0.0
        for r in kospi_flows:
            acc += r["foreignNet"]
            cum.append({"date": r["date"], "value": round(acc / 1e12, 3)})
        st = "good" if net20 > 0 else "bad"
        add(
            "kospi_foreign",
            "업황·시장",
            "코스피 외국인 순매수 (20일)",
            "조원",
            cum,
            st,
            f"최근 20거래일 외국인이 {abs(net20) / 1e12:.1f}조원 {'순매수' if net20 > 0 else '순매도'}했습니다.",
            "한국 증시, 특히 반도체 대형주의 방향을 가장 크게 좌우하는 주체가 외국인입니다. 차트는 누적 순매수입니다.",
            value=round(net20 / 1e12, 2),
        )
    else:
        add(
            "kospi_foreign",
            "업황·시장",
            "코스피 외국인 순매수 (20일)",
            "조원",
            [],
            "na",
            "자료를 가져오지 못했습니다.",
            "",
        )

    # 종합
    known = [i for i in items if i["status"] != "na"]
    good = sum(i["status"] == "good" for i in known)
    bad = sum(i["status"] in ("bad", "fear") for i in known)
    score = good - bad
    # 절반도 못 받았으면 '중립'으로 보이지 않게 판단하지 않는다
    regime = "na" if len(known) * 2 < len(items) else "good" if score >= 3 else "bad" if score <= -3 else "neutral"
    comment = {
        "good": "유동성·신용·추세가 대체로 받쳐 주는 환경입니다. 다만 개별 종목의 하락 위험까지 줄여 주지는 않습니다.",
        "neutral": "우호·비우호 신호가 섞여 있습니다. 비우호 신호가 늘어나는지 지켜볼 때입니다.",
        "bad": "비우호 신호가 우세합니다. 정해 둔 분할매수 계획의 간격과 남은 돈을 다시 확인할 때입니다.",
        "na": "지표를 절반도 받지 못해 판단하지 않았습니다.",
    }[regime]
    notes = []
    by = {i["key"]: i for i in items}
    if by["vix"]["status"] == "fear":
        notes.append(
            "VIX 공포 구간: 역발상 관점에선 기회지만, 신용 스프레드도 함께 급등 중이면 금융 불안으로 번질 수 있습니다."
            if by["hy"]["status"] == "bad"
            else "VIX 공포 구간인데 신용시장은 비교적 안정적입니다. 바닥을 확인해 주는 신호는 아닙니다."
        )
    if by["netliq"]["status"] == "bad" and by["soxx"]["status"] == "bad":
        notes.append(
            "유동성 감소와 반도체 하락 추세가 겹쳐 있습니다. 반도체 비중이 큰 계좌는 함께 흔들릴 수 있습니다."
        )
    if by["usdkrw"]["status"] == "bad" and by["kospi_foreign"]["status"] == "bad":
        notes.append(
            "원화 약세와 외국인 순매도가 함께 나타나고 있습니다. 국내 대형주에 수급 부담이 이어질 수 있습니다."
        )
    return {
        "items": items,
        "regime": {
            "code": regime,
            "label": STATUS_LABEL[regime],
            "good": good,
            "bad": bad,
            "known": len(known),
            "comment": comment,
            "notes": notes,
        },
        "forGurus": {
            "netliq": by["netliq"]["status"],
            "hy": by["hy"]["status"],
            "netliqChange": (by["netliq"]["change"] or {}).get("value"),
            "hyLevel": by["hy"]["value"],
        },
    }
