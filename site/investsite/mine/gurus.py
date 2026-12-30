"""투자 대가들의 '공개된 원칙'을 단순화한 규칙으로 종목·포트폴리오를 평가한다.

본인들의 실제 의견이 아니며, 발언을 인용하지 않는다. 각 기준은 널리 알려진 원칙을
가진 자료(토스 시세, DART 재무제표)로 확인 가능한 형태로 바꾼 것이다.
판단 불가(자료 없음)는 통과로도 탈락으로도 세지 않는다.
"""

import math
from itertools import pairwise

GURUS = [
    {
        "key": "buffett",
        "group": "가치·재무",
        "name": "버핏형",
        "motto": "우량 기업을 적정 가격에",
        "desc": "꾸준히 높은 자본수익률, 낮은 부채, 예측 가능한 이익, 가격 결정력을 가진 기업을 합리적인 가격에 오래 보유",
    },
    {
        "key": "graham",
        "group": "가치·재무",
        "name": "그레이엄형",
        "motto": "안전마진",
        "desc": "방어적 투자자 기준: 낮은 PER·PBR, 이익의 안정성, 배당, 재무 건전성. 내재가치보다 충분히 싸게",
    },
    {
        "key": "lynch",
        "group": "가치·재무",
        "name": "린치형",
        "motto": "성장 대비 싼 주식",
        "desc": "PEG(PER÷이익성장률)로 성장 대비 가격을 보고, 종목 유형(고성장·우량·경기순환)에 따라 다르게 접근. 보유 이유를 설명할 수 있어야 함",
    },
    {
        "key": "templeton",
        "group": "역발상",
        "name": "템플턴형",
        "motto": "비관이 극에 달할 때",
        "desc": "모두가 팔고 가격이 크게 무너졌을 때, 가치 대비 싸진 종목을 역발상으로 매수",
    },
    {
        "key": "druckenmiller",
        "group": "매크로·리스크",
        "name": "드러켄밀러형",
        "motto": "큰 흐름에 올라타고, 틀리면 빨리",
        "desc": "시장 국면과 유동성을 먼저 보고, 추세·상대강도·이익 모멘텀이 맞을 때 확신을 갖고 크게. 유동성은 연준 자산 기반 순유동성(매크로 화면)으로 반영",
    },
    {
        "key": "griffin",
        "group": "매크로·리스크",
        "name": "그리핀형",
        "motto": "수익보다 위험 관리 먼저",
        "desc": "한 포지션이 포트폴리오를 흔들지 않도록 변동성·위험 기여도·최대낙폭을 관리하고, 대응 규칙을 미리 정함. 시타델의 실제 전략을 흉내 내는 것은 아님",
    },
    {
        "key": "minervini",
        "group": "추세·돌파",
        "name": "미너비니형",
        "motto": "2단계 상승 추세에서만",
        "desc": "트렌드 템플릿: 이동평균 정배열, 200일선 상승, 52주 저점 대비 +30% 이상·고점 25% 이내, 시장 대비 강세. 조건을 다 갖춘 종목만 매수",
    },
    {
        "key": "oneil",
        "group": "추세·돌파",
        "name": "오닐형",
        "motto": "강한 주식을 강할 때",
        "desc": "CAN SLIM: 신고가 근처, 이익 급성장, 기관 매수. 손실이 -7~8%면 기계적으로 손절",
    },
    {
        "key": "weinstein",
        "group": "사이클",
        "name": "와인스타인형",
        "motto": "단계를 보고 산다",
        "desc": "30주 이동평균(약 150일선)으로 1단계(바닥)·2단계(상승)·3단계(천장)·4단계(하락)를 판정. 2단계에서 사고 4단계에선 절대 사지 않음",
    },
]
VERDICT_LABEL = {"like": "좋아할 종목", "neutral": "중립", "avoid": "피할 종목", "na": "판단 불가"}


# ---- 공통 도우미 -------------------------------------------------------------------
def _pct(x: float) -> str:
    return f"{x * 100:+.1f}%"


def _check(ok, text):
    return {"ok": ok, "text": text}  # ok: True / False / None(자료 없음)


def _sma(vals: list[float], n: int, offset: int = 0) -> float | None:
    end = len(vals) - offset
    if end < n:
        return None
    return sum(vals[end - n : end]) / n


def _ret(vals: list[float], n: int) -> float | None:
    return vals[-1] / vals[-1 - n] - 1 if len(vals) > n else None


def _vol(closes: list[float], n: int = 252) -> float | None:
    """일간 로그수익률 표준편차 × √252 (연 변동성)."""
    c = closes[-(n + 1) :]
    if len(c) < 60:
        return None
    r = [math.log(b / a) for a, b in pairwise(c)]
    m = sum(r) / len(r)
    return math.sqrt(sum((x - m) ** 2 for x in r) / (len(r) - 1)) * math.sqrt(252)


def _mdd(closes: list[float]) -> float:
    peak, worst = -math.inf, 0.0
    for c in closes:
        peak = max(peak, c)
        worst = min(worst, c / peak - 1)
    return worst


def _growth(f: dict) -> float | None:
    """EPS 의 연평균 성장률. 증권사 추정치는 쓰지 않고 공시된 값만 쓴다."""
    hist = f.get("eps_hist") or []
    if len(hist) >= 2 and hist[0] > 0 and hist[-1] > 0:
        return (hist[-1] / hist[0]) ** (1 / (len(hist) - 1)) - 1
    return None


def _cyclical(f: dict) -> bool | None:
    """이익 변동이 크면 경기순환주: 실제 EPS 최대/최소 3배 이상이거나 적자 연도 있음."""
    hist = f.get("eps_hist") or []
    if len(hist) < 3:
        return None
    return min(hist) <= 0 or max(hist) / min(hist) >= 3


def _verdict(checks: list[dict], like: float = 0.75, neutral: float = 0.4) -> tuple[str, float | None]:
    known = [c for c in checks if c["ok"] is not None]
    if len(known) < 2:
        return "na", None
    score = sum(c["ok"] for c in known) / len(known)
    return ("like" if score >= like else "neutral" if score >= neutral else "avoid"), score


def _num(v, fmt, unit=""):
    return format(v, fmt) + unit if v is not None else "자료 없음"


# ---- 종목 평가 ---------------------------------------------------------------------
def evaluate_stock(ctx: dict) -> list[dict]:
    """ctx: closes, volumes(오래된 순), index_closes, index_name, stats, flows, fin, holding, strategy."""
    closes, vols = ctx["closes"], ctx.get("volumes") or []
    idx = ctx.get("index_closes") or []
    st, f = ctx["stats"], ctx.get("fin") or {}
    mac = ctx.get("macro")
    last, flows = closes[-1], ctx.get("flows") or []
    strategy, holding = ctx.get("strategy") or {}, ctx.get("holding") or {}
    g, cyc = _growth(f), _cyclical(f)
    fh, rsi = st.get("fromHigh52"), st.get("rsi")
    ma50, ma150, ma200 = _sma(closes, 50), _sma(closes, 150), _sma(closes, 200)
    ma200_prev = _sma(closes, 200, 22)  # 약 1개월 전 200일선
    v200 = last / ma200 - 1 if ma200 else None
    year = closes[-252:]
    low52 = min(year)
    out: dict[str, dict] = {}

    def add(key, checks, comment, verdict=None, label=None, **extra):
        code, score = verdict or _verdict(checks)
        out[key] = {
            "checks": checks,
            "comment": comment,
            "verdict": code,
            "score": score,
            "label": label or VERDICT_LABEL[code],
            **extra,
        }

    # 버핏형
    roe, eps = f.get("roe_hist") or [], f.get("eps_hist") or []
    add(
        "buffett",
        [
            _check(
                min(roe) >= 15 if roe else None,
                f"ROE 최근 {len(roe)}년 모두 15% 이상 (최저 {min(roe):.1f}%)" if roe else "ROE 자료 없음",
            ),
            _check(
                f["debt"] <= 50 if f.get("debt") is not None else None,
                f"부채비율 50% 이하 (현재 {_num(f.get('debt'), '.0f', '%')})",
            ),
            _check(
                all(b > a for a, b in pairwise(eps)) if len(eps) >= 3 else None,
                "EPS가 매년 증가 (예측 가능한 이익)" if len(eps) >= 3 else "EPS 이력 부족",
            ),
            _check(
                f["opm"] >= 15 if f.get("opm") is not None else None,
                f"영업이익률 15% 이상 (현재 {_num(f.get('opm'), '.1f', '%')})",
            ),
            _check(f["per"] <= 20 if f.get("per") else None, f"PER 20배 이하 (현재 {_num(f.get('per'), '.1f', '배')})"),
        ],
        "이익 변동이 커서, 꾸준하고 예측 가능한 기업을 선호하는 관점과는 거리가 있습니다."
        if cyc
        else "이익의 질과 지속성을 가장 중시하는 관점입니다.",
    )

    # 그레이엄형
    if f.get("eps_ttm") and f.get("bps") and f["eps_ttm"] > 0 and f["bps"] > 0:
        gnum = math.sqrt(22.5 * f["eps_ttm"] * f["bps"])
        gcheck = _check(last <= gnum, f"그레이엄 적정가 {gnum:,.0f} 이하 (현재가 대비 {_pct(gnum / last - 1)})")
    else:
        gcheck = _check(None, "그레이엄 적정가 계산 불가 (EPS·BPS 없음 또는 적자)")
    pp = f["per"] * f["pbr"] if f.get("per") and f.get("pbr") else None
    add(
        "graham",
        [
            gcheck,
            _check(f["per"] <= 15 if f.get("per") else None, f"PER 15배 이하 (현재 {_num(f.get('per'), '.1f', '배')})"),
            _check(pp <= 22.5 if pp else None, f"PER×PBR 22.5 이하 (현재 {_num(pp, '.1f')})"),
            _check(min(eps) > 0 if eps else None, f"최근 {len(eps)}년 모두 흑자" if eps else "EPS 이력 없음"),
            _check(
                f["dps"] > 0 if f.get("dps") is not None else None,
                "배당 지급" if f.get("dps") else "배당 자료 없음" if f.get("dps") is None else "배당 없음",
            ),
            _check(
                f["quick"] >= 100 if f.get("quick") is not None else None,
                f"당좌비율 100% 이상 (현재 {_num(f.get('quick'), '.0f', '%')})",
            ),
        ],
        "가격이 내재가치보다 충분히 싼지(안전마진)를 봅니다. 성장성은 거의 반영하지 않습니다.",
    )

    # 린치형
    kind = (
        "경기순환주"
        if cyc
        else "분류 불가"
        if g is None
        else "고성장주"
        if g >= 0.2
        else "우량주(스톨워트)"
        if g >= 0.1
        else "저성장주"
    )
    peg = f["per"] / (g * 100) if f.get("per") and g and g > 0 else None
    ly = [
        _check(
            peg <= 1 if peg is not None else None,
            f"PEG 1 이하 (현재 {peg:.2f}, 이익성장 {_pct(g)})"
            if peg is not None
            else "PEG 계산 불가 (성장률·PER 없음)",
        ),
        _check(
            f["debt"] <= 80 if f.get("debt") is not None else None,
            f"부채비율 80% 이하 (현재 {_num(f.get('debt'), '.0f', '%')})",
        ),
        _check(
            bool(strategy.get("thesis")),
            "보유 이유(투자 논리)를 적어 둠" if strategy.get("thesis") else "보유 이유를 아직 적지 않음",
        ),
    ]
    if cyc and f.get("per"):
        ly.append(
            _check(
                f["per"] >= 8,
                f"경기순환주인데 PER {f['per']:.1f}배: 낮은 PER이 이익 고점 신호일 수 있음"
                if f["per"] < 8
                else f"경기순환주, PER {f['per']:.1f}배: 이익 고점 신호는 아님",
            )
        )
    add(
        "lynch",
        ly,
        {
            "경기순환주": "경기순환주로 분류됩니다. 이 유형은 PER이 가장 낮아 보일 때가 이익 고점일 수 있어, PER보다 업황 사이클 위치가 중요합니다.",
            "고성장주": "고성장주로 분류됩니다. 성장이 계속되는 한 PEG 기준으로 가격을 판단합니다.",
            "우량주(스톨워트)": "꾸준히 성장하는 우량주입니다. 큰 폭 하락 시 사서 적당한 수익에 정리하는 유형입니다.",
            "저성장주": "저성장주로 분류됩니다. 배당 매력이 없다면 이 관점에선 매력이 낮습니다.",
            "분류 불가": "실적 자료가 없어 유형을 분류할 수 없습니다 (미국 종목, ETF 등).",
        }[kind],
        kind=kind,
    )

    # 템플턴형
    net20 = sum((r.get("foreigner") or 0) + (r.get("institution") or 0) for r in flows[-20:]) if flows else None
    cheap = ((f.get("per") or 99) <= 12 or (f.get("pbr") or 99) <= 1.2) if (f.get("per") or f.get("pbr")) else None
    add(
        "templeton",
        [
            _check(
                fh <= -0.3 if fh is not None else None,
                f"52주 고점 대비 -30% 이상 하락 (현재 {_pct(fh)})" if fh is not None else "고점 자료 없음",
            ),
            _check(
                None
                if rsi is None and v200 is None
                else (rsi is not None and rsi <= 35) or (v200 is not None and v200 <= -0.15),
                "공포 구간: RSI 35 이하 또는 200일선 -15% 이하",
            ),
            _check(
                net20 < 0 if net20 is not None else None,
                f"외국인·기관이 팔고 있음 (20일 {net20:+,.0f}주)"
                if net20 is not None
                else "수급 자료 없음 (미국 종목)",
            ),
            _check(
                cheap,
                f"가치 대비 싸짐 (PER {_num(f.get('per'), '.1f', '배')} / PBR {_num(f.get('pbr'), '.2f', '배')})"
                if cheap is not None
                else "밸류에이션 자료 없음",
            ),
        ],
        "남들이 비관할 때 사는 역발상 관점입니다. 떨어질 때 나눠 사는 방식과 가장 가까운 관점입니다.",
    )

    # 드러켄밀러형
    iname = ctx.get("index_name", "지수")
    i200 = _sma(idx, 200)
    rs6, irs6 = _ret(closes, 126), _ret(idx, 126)
    add(
        "druckenmiller",
        [
            _check(
                idx[-1] > i200 if i200 else None,
                f"시장 국면 우호: {iname} 200일선 위" if i200 else f"{iname} 자료 부족",
            ),
            _check(
                v200 > 0 if v200 is not None else None,
                f"종목 추세: 200일선 위 ({_pct(v200)})" if v200 is not None else "200일선 자료 부족",
            ),
            _check(
                rs6 > irs6 if rs6 is not None and irs6 is not None else None,
                f"6개월 상대강도: 종목 {_pct(rs6)} vs {iname} {_pct(irs6)}"
                if rs6 is not None and irs6 is not None
                else "상대강도 계산 불가",
            ),
            _check(
                g >= 0.15 if g is not None else None,
                f"이익 모멘텀: 최근 연간 EPS가 매년 {_pct(g)} (15% 이상)" if g is not None else "이익 자료 없음",
            ),
            _check(
                {"good": True, "bad": False}.get((mac or {}).get("netliq")),
                {
                    "good": "유동성 증가 중 (순유동성 3개월 증가)",
                    "bad": "유동성 감소 중 (순유동성 3개월 감소)",
                    "neutral": "유동성 변화 미미: 판단 보류",
                }.get((mac or {}).get("netliq"), "유동성 자료 없음"),
            ),
            _check(
                {"good": True, "neutral": True, "bad": False}.get((mac or {}).get("hy")),
                {
                    "good": "신용시장 안정 (하이일드 스프레드)",
                    "neutral": "신용시장 보통 (하이일드 스프레드)",
                    "bad": "신용 스프레드 확대: 위험 회피 국면",
                }.get((mac or {}).get("hy"), "신용 스프레드 자료 없음"),
            ),
        ],
        "시장 흐름·추세·이익이 같은 방향일 때 크게 거는 관점입니다. 유동성과 신용 스프레드는 매크로 화면의 지표로 반영했습니다.",
    )

    # 그리핀형 (리스크 관리)
    vol, w = _vol(closes), holding.get("weight")
    risk = w * vol if w is not None and vol is not None else None
    mdd1y = _mdd(year)
    add(
        "griffin",
        [
            _check(
                vol <= 0.5 if vol is not None else None,
                f"연 변동성 50% 이하 (현재 {_num(vol * 100 if vol else None, '.0f', '%')})",
            ),
            _check(
                risk <= 0.08 if risk is not None else None,
                f"위험 기여 8% 이하: 비중 {w * 100:.1f}% × 변동성 = 포트폴리오 연 {risk * 100:.1f}% 흔듦"
                if risk is not None
                else "비중 정보 없음 (미보유)",
            ),
            _check(mdd1y >= -0.4, f"최근 1년 최대낙폭 -40% 이내 (현재 {_pct(mdd1y)})"),
            _check(
                bool(strategy.get("breakConditions")),
                "대응 규칙(판단을 다시 할 조건)을 정해 둠"
                if strategy.get("breakConditions")
                else "대응 규칙을 아직 정하지 않음",
            ),
        ],
        "수익보다 위험을 먼저 봅니다. 한 종목이 포트폴리오 전체를 크게 흔들지 않도록 비중을 변동성에 맞추라는 관점입니다.",
    )

    # 미너비니형 (트렌드 템플릿)
    rs12, irs12 = _ret(closes, 250), _ret(idx, 250)
    tt = [
        _check(last > ma150 and last > ma200 if ma150 and ma200 else None, "주가가 150일선·200일선 위"),
        _check(ma150 > ma200 if ma150 and ma200 else None, "150일선이 200일선 위"),
        _check(ma200 > ma200_prev if ma200 and ma200_prev else None, "200일선이 1개월 이상 상승 중"),
        _check(ma50 > ma150 and ma50 > ma200 if ma50 and ma150 and ma200 else None, "50일선이 150일선·200일선 위"),
        _check(last > ma50 if ma50 else None, "주가가 50일선 위"),
        _check(last >= low52 * 1.3, f"52주 저점 대비 +30% 이상 (현재 {_pct(last / low52 - 1)})"),
        _check(
            fh >= -0.25 if fh is not None else None,
            f"52주 고점 대비 25% 이내 (현재 {_pct(fh)})" if fh is not None else "고점 자료 없음",
        ),
        _check(
            rs12 > irs12 if rs12 is not None and irs12 is not None else None,
            f"1년 상대강도: 종목 {_pct(rs12)} vs {iname} {_pct(irs12)}"
            if rs12 is not None and irs12 is not None
            else "상대강도 계산 불가",
        ),
    ]
    passed = sum(c["ok"] is True for c in tt)
    add(
        "minervini",
        tt,
        f"트렌드 템플릿 {passed}/8 충족. 이 관점은 8개를 모두 갖춘 2단계 상승 추세 종목만 사고, 하락 중인 종목은 쳐다보지 않습니다.",
        verdict=_verdict(tt, like=0.875, neutral=0.5),
    )

    # 오닐형 (CAN SLIM)
    inst20 = sum(r.get("institution") or 0 for r in flows[-20:]) if flows else None
    pl = holding.get("plRate")
    on = [
        _check(
            fh >= -0.15 if fh is not None else None,
            f"52주 고점 대비 -15% 이내 (현재 {_pct(fh)})" if fh is not None else "고점 자료 없음",
        ),
        _check(
            g >= 0.25 if g is not None else None,
            f"이익 25% 이상 성장 (최근 연간 EPS 매년 {_pct(g)})" if g is not None else "이익 성장률 자료 없음",
        ),
        _check(
            inst20 > 0 if inst20 is not None else None,
            f"기관 순매수 (20일 {inst20:+,.0f}주)" if inst20 is not None else "기관 수급 자료 없음 (미국 종목)",
        ),
        _check(i200 is not None and idx[-1] > i200 if i200 else None, f"시장 방향(M): {iname} 상승 추세"),
    ]
    if pl is not None:
        on.append(
            _check(
                pl > -0.08,
                f"손실 -8% 이내 (내 수익률 {_pct(pl)})"
                if pl > -0.08
                else f"내 수익률 {_pct(pl)}: 이 관점에선 -7~8% 손절 대상",
            )
        )
    add(
        "oneil",
        on,
        "신고가 근처의 강한 주식만 사고 손실은 짧게 자르는 관점입니다. 떨어질 때 나눠 사는 방식과 반대라 균형을 잡는 용도로 보세요.",
    )

    # 와인스타인형 (4단계)
    ma150_prev = _sma(closes, 150, 20)
    if ma150 and ma150_prev:
        slope = ma150 / ma150_prev - 1
        trend = "rising" if slope > 0.005 else "falling" if slope < -0.005 else "flat"  # 20일 ±0.5% 이내면 평평
        above = last > ma150
        lo, hi = min(closes), max(closes)
        pos = (last - lo) / (hi - lo) if hi > lo else 0.5
        if above and trend == "rising":
            stage, code, label, note = 2, "like", "2단계 상승", "상승 단계입니다. 이 관점에선 매수·보유 구간입니다."
        elif not above and trend == "falling":
            stage, code, label, note = (
                4,
                "avoid",
                "4단계 하락",
                "하락 단계입니다. 이 관점에선 아무리 싸 보여도 사지 않는 구간입니다. 30주선이 평평해지는 1단계를 기다립니다.",
            )
        elif not above and trend == "rising":
            stage, code, label, note = (
                3,
                "neutral",
                "2단계 이탈 경고",
                "주가가 아직 상승 중인 30주선 아래로 내려왔습니다. 2단계 상승이 끝나고 천장(3단계)으로 넘어가는 경고 신호일 수 있어, 이 관점에선 신규 매수를 보류하고 30주선 회복 여부를 지켜봅니다.",
            )
        elif above and trend == "falling":
            stage, code, label, note = (
                1,
                "neutral",
                "1단계 돌파 시도",
                "주가가 아직 하락 중인 30주선 위로 올라왔습니다. 바닥(1단계)에서 벗어나려는 시도일 수 있지만, 30주선이 평평해지거나 오르기 시작해야 이 관점의 매수 신호(2단계 진입)가 됩니다.",
            )
        elif pos < 0.5:  # 평평한데 2년 가격 범위의 아래쪽 → 바닥, 위쪽 → 천장
            stage, code, label, note = (
                1,
                "neutral",
                "1단계 바닥 다지기",
                "하락이 멈추고 30주선이 평평해진 바닥 단계로 보입니다. 거래량을 동반해 30주선을 뚫는 순간이 이 관점의 매수 시점입니다.",
            )
        else:
            stage, code, label, note = (
                3,
                "neutral",
                "3단계 천장권",
                "상승 뒤 30주선이 평평해진 천장권으로 보입니다. 이 관점에선 신규 매수를 자제하고 보유분 관리에 집중합니다.",
            )
        v20, v50 = _sma(vols, 20), _sma(vols, 50)
        wc = [
            _check(above, f"주가가 30주선(150일선 {ma150:,.0f}) {'위' if above else '아래'}"),
            _check(
                trend == "rising",
                f"30주선 기울기 {_pct(slope)} / 20일 ({'상승' if trend == 'rising' else '하락' if trend == 'falling' else '횡보'})",
            ),
            _check(
                v20 > v50 if v20 and v50 else None,
                "최근 거래량 증가 (20일 평균 > 50일 평균)" if v20 and v50 else "거래량 자료 부족",
            ),
        ]
        add("weinstein", wc, note, verdict=(code, None), label=label, stage=stage)
    else:
        add(
            "weinstein",
            [_check(None, "150일 이상 자료 필요")],
            "자료가 부족해 단계를 판정할 수 없습니다.",
            verdict=("na", None),
        )

    return [{**{k: gdef[k] for k in ("key", "name", "group")}, **out[gdef["key"]]} for gdef in GURUS]


# ---- 포트폴리오 평가 -----------------------------------------------------------------
def evaluate_portfolio(rows: list[dict], strategies: dict) -> dict:
    """rows: [{symbol, name, weight, country, plRate, vol, gurus:[...]}]"""
    per_guru = []
    for gdef in GURUS:
        bucket = {"like": [], "neutral": [], "avoid": [], "na": []}
        for r in rows:
            v = next(x for x in r["gurus"] if x["key"] == gdef["key"])
            bucket[v["verdict"]].append(r["name"])
        per_guru.append(
            {**gdef, "counts": {k: len(v) for k, v in bucket.items()}, "like": bucket["like"], "avoid": bucket["avoid"]}
        )

    w = sorted((r["weight"] for r in rows), reverse=True)
    countries = {r["country"] for r in rows}
    sections = []

    sections.append(
        {
            "name": "달리오형: 분산",
            "checks": [
                _check(
                    w[0] <= 0.25 if w else None,
                    f"한 종목 비중 25% 이하 (최대 {w[0] * 100:.1f}%)" if w else "보유 종목 없음",
                ),
                _check(
                    sum(w[:3]) <= 0.6 if w else None,
                    f"상위 3종목 합계 60% 이하 (현재 {sum(w[:3]) * 100:.1f}%)" if w else "보유 종목 없음",
                ),
                _check(len(rows) >= 8, f"보유 종목 8개 이상 (현재 {len(rows)}개)"),
                _check(
                    len(countries) >= 2,
                    "국내·해외 분산" if len(countries) >= 2 else f"한 시장에만 투자 ({', '.join(countries) or '-'})",
                ),
            ],
            "comment": "서로 다르게 움직이는 자산에 나눠 담아 한 번의 충격에 무너지지 않게 합니다. 같은 업종(예: 반도체) 종목은 함께 움직이므로 종목 수가 많아도 실제 분산 효과는 작을 수 있습니다.",
        }
    )

    vols = [(r["weight"] * r["vol"], r["name"]) for r in rows if r.get("vol") is not None]
    if vols:
        worst = sum(v for v, _ in vols)
        top = max(vols)
        sections.append(
            {
                "name": "그리핀형: 포트폴리오 위험",
                "checks": [
                    _check(
                        worst <= 0.35, f"모든 종목이 함께 움직인다고 가정한 연 변동성 {worst * 100:.0f}% (35% 이하)"
                    ),
                    _check(
                        top[0] / worst <= 0.35,
                        f"가장 큰 위험원: {top[1]}: 전체 위험의 {top[0] / worst * 100:.0f}% (35% 이하)",
                    ),
                ],
                "comment": "반도체처럼 같은 방향으로 움직이는 종목이 많을수록 실제 변동성은 이 상한값에 가까워집니다.",
            }
        )

    winners = [r["weight"] for r in rows if (r.get("plRate") or 0) > 0]
    losers = [r["weight"] for r in rows if (r.get("plRate") or 0) < 0]
    if winners and losers:
        aw, al = sum(winners) / len(winners), sum(losers) / len(losers)
        sections.append(
            {
                "name": "드러켄밀러형: 확신과 비중",
                "checks": [
                    _check(aw >= al, f"수익 종목 평균 비중 {aw * 100:.1f}% vs 손실 종목 {al * 100:.1f}%"),
                ],
                "comment": "맞는 종목에 크게, 틀린 종목은 빨리 줄이라는 관점입니다. 떨어질 때 더 사면 손실 종목 비중이 커지므로, 이 관점과 충돌한다는 점을 의식하세요.",
            }
        )

    with_thesis = sum(1 for r in rows if (strategies.get(r["symbol"]) or {}).get("thesis"))
    sections.append(
        {
            "name": "린치형: 보유 이유",
            "checks": [
                _check(with_thesis == len(rows), f"투자 논리 작성 {with_thesis}/{len(rows)}종목"),
            ],
            "comment": "보유 이유를 2분 안에 설명할 수 없는 종목은 하락기에 버티기 어렵습니다.",
        }
    )

    conflicts = []
    for r in rows:
        likes = [x["name"] for x in r["gurus"] if x["verdict"] == "like"]
        avoids = [x["name"] for x in r["gurus"] if x["verdict"] == "avoid"]
        if len(likes) >= 2 and len(avoids) >= 2:
            conflicts.append({"name": r["name"], "like": likes, "avoid": avoids})

    return {"perGuru": per_guru, "sections": sections, "conflicts": conflicts}
