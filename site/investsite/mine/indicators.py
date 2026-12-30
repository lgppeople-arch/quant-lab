"""보조지표 계산. 입력은 오래된 순 가격 리스트, 출력은 같은 길이 리스트(계산 불가 구간은 None)."""

import math


def sma(values: list[float], n: int) -> list[float | None]:
    out: list[float | None] = [None] * len(values)
    s = 0.0
    for i, v in enumerate(values):
        s += v
        if i >= n:
            s -= values[i - n]
        if i >= n - 1:
            out[i] = s / n
    return out


def ema(values: list[float], n: int) -> list[float | None]:
    """첫 값은 처음 n개의 단순평균으로 시작하는 표준 EMA."""
    out: list[float | None] = [None] * len(values)
    if len(values) < n:
        return out
    k = 2 / (n + 1)
    prev = sum(values[:n]) / n
    out[n - 1] = prev
    for i in range(n, len(values)):
        prev = values[i] * k + prev * (1 - k)
        out[i] = prev
    return out


def rsi(closes: list[float], n: int = 14) -> list[float | None]:
    """Wilder 방식 RSI. 30 이하 과매도, 70 이상 과매수로 흔히 해석한다."""
    out: list[float | None] = [None] * len(closes)
    if len(closes) <= n:
        return out
    gains = [max(closes[i] - closes[i - 1], 0.0) for i in range(1, len(closes))]
    losses = [max(closes[i - 1] - closes[i], 0.0) for i in range(1, len(closes))]
    avg_g = sum(gains[:n]) / n
    avg_l = sum(losses[:n]) / n
    out[n] = _rsi_value(avg_g, avg_l)
    for i in range(n, len(gains)):
        avg_g = (avg_g * (n - 1) + gains[i]) / n
        avg_l = (avg_l * (n - 1) + losses[i]) / n
        out[i + 1] = _rsi_value(avg_g, avg_l)
    return out


def _rsi_value(avg_gain: float, avg_loss: float) -> float:
    if avg_loss == 0:
        return 100.0
    return 100 - 100 / (1 + avg_gain / avg_loss)


def bollinger(closes: list[float], n: int = 20, k: float = 2.0) -> dict[str, list[float | None]]:
    mid = sma(closes, n)
    upper: list[float | None] = [None] * len(closes)
    lower: list[float | None] = [None] * len(closes)
    for i in range(n - 1, len(closes)):
        window = closes[i - n + 1 : i + 1]
        m = mid[i]
        sd = math.sqrt(sum((x - m) ** 2 for x in window) / n)  # 모표준편차(관례)
        upper[i] = m + k * sd
        lower[i] = m - k * sd
    return {"mid": mid, "upper": upper, "lower": lower}


def macd(closes: list[float], fast: int = 12, slow: int = 26, signal: int = 9) -> dict:
    ef, es = ema(closes, fast), ema(closes, slow)
    line = [f - s if f is not None and s is not None else None for f, s in zip(ef, es, strict=True)]
    start = next((i for i, v in enumerate(line) if v is not None), len(line))
    sig_part = ema([v for v in line[start:] if v is not None], signal)
    sig: list[float | None] = [None] * start + sig_part
    hist = [m - s if m is not None and s is not None else None for m, s in zip(line, sig, strict=True)]
    return {"macd": line, "signal": sig, "hist": hist}


def max_drawdown(closes: list[float]) -> float:
    """기간 중 고점 대비 최대 하락률(음수). 예: -0.35 = -35%."""
    peak, worst = -math.inf, 0.0
    for c in closes:
        peak = max(peak, c)
        worst = min(worst, c / peak - 1)
    return worst


def atr(highs: list[float], lows: list[float], closes: list[float], n: int = 14) -> list[float | None]:
    """평균 실제 변동폭(Wilder). 하루에 보통 얼마나 움직이는지: 분할매수 간격·손절폭의 기준."""
    out: list[float | None] = [None] * len(closes)
    if len(closes) <= n:
        return out
    tr = [highs[0] - lows[0]] + [
        max(highs[i] - lows[i], abs(highs[i] - closes[i - 1]), abs(lows[i] - closes[i - 1]))
        for i in range(1, len(closes))
    ]
    prev = sum(tr[1 : n + 1]) / n
    out[n] = prev
    for i in range(n + 1, len(closes)):
        prev = (prev * (n - 1) + tr[i]) / n
        out[i] = prev
    return out


def obv(closes: list[float], volumes: list[float]) -> list[float]:
    """On-Balance Volume: 오른 날 거래량은 더하고 내린 날은 뺀 누적값. 주가와 반대로 움직이면 매집·분산 신호."""
    out, total = [0.0], 0.0
    for i in range(1, len(closes)):
        if closes[i] > closes[i - 1]:
            total += volumes[i]
        elif closes[i] < closes[i - 1]:
            total -= volumes[i]
        out.append(total)
    return out


def swing_lows(values: list[float], window: int = 5) -> list[int]:
    """좌우 window일 안에서 가장 낮은 지점(저점)의 위치들."""
    return [i for i in range(window, len(values) - window) if values[i] == min(values[i - window : i + window + 1])]


def rsi_bull_divergence(
    closes: list[float], rsi_vals: list[float | None], lookback: int = 60, window: int = 5
) -> dict | None:
    """최근 lookback일 안의 마지막 두 저점에서 주가는 더 낮은데 RSI는 더 높으면 상승 다이버전스(바닥 신호).
    마지막 저점은 확정되려면 오른쪽 window일이 필요해서, 최근 window일 이내의 저점은 판단에서 빠진다."""
    start = max(0, len(closes) - lookback)
    lows = [i for i in swing_lows(closes, window) if i >= start and rsi_vals[i] is not None]
    if len(lows) < 2:
        return None
    a, b = lows[-2], lows[-1]
    return {
        "found": closes[b] < closes[a] and rsi_vals[b] > rsi_vals[a],
        "first": {"index": a, "price": closes[a], "rsi": rsi_vals[a]},
        "second": {"index": b, "price": closes[b], "rsi": rsi_vals[b]},
    }


def _rolling(values: list[float], n: int, fn) -> list[float | None]:
    return [fn(values[i - n + 1 : i + 1]) if i >= n - 1 else None for i in range(len(values))]


def _sma_opt(values: list[float | None], n: int) -> list[float | None]:
    """None이 섞인 리스트의 단순이동평균 (최근 n개가 모두 있을 때만)."""
    out: list[float | None] = [None] * len(values)
    for i in range(n - 1, len(values)):
        w = values[i - n + 1 : i + 1]
        if all(v is not None for v in w):
            out[i] = sum(w) / n
    return out


def stochastic(highs, lows, closes, n: int = 14, k: int = 3, d: int = 3) -> dict:
    """스토캐스틱 슬로우: 최근 n일 범위에서 종가 위치(%K)를 k일 평균, 그걸 다시 d일 평균한 %D."""
    hh, ll = _rolling(highs, n, max), _rolling(lows, n, min)
    fast = [
        (c - lo) / (hi - lo) * 100 if hi is not None and hi != lo else (50.0 if hi is not None else None)
        for c, hi, lo in zip(closes, hh, ll, strict=True)
    ]
    slow_k = _sma_opt(fast, k)
    return {"k": slow_k, "d": _sma_opt(slow_k, d)}


def williams_r(highs, lows, closes, n: int = 14) -> list[float | None]:
    """윌리엄스 %R: 0(최근 n일 최고가) ~ -100(최저가)."""
    hh, ll = _rolling(highs, n, max), _rolling(lows, n, min)
    return [
        (hi - c) / (hi - lo) * -100 if hi is not None and hi != lo else (-50.0 if hi is not None else None)
        for c, hi, lo in zip(closes, hh, ll, strict=True)
    ]


def cci(highs, lows, closes, n: int = 20) -> list[float | None]:
    """CCI: (대표가 − n일 평균) / (0.015 × 평균절대편차)."""
    tp = [(h + lo + c) / 3 for h, lo, c in zip(highs, lows, closes, strict=True)]
    out: list[float | None] = [None] * len(tp)
    for i in range(n - 1, len(tp)):
        w = tp[i - n + 1 : i + 1]
        m = sum(w) / n
        mad = sum(abs(x - m) for x in w) / n
        out[i] = (tp[i] - m) / (0.015 * mad) if mad else 0.0
    return out


def mfi(highs, lows, closes, volumes, n: int = 14) -> list[float | None]:
    """MFI: 거래대금(대표가×거래량)으로 계산한 RSI."""
    tp = [(h + lo + c) / 3 for h, lo, c in zip(highs, lows, closes, strict=True)]
    pos = [0.0] + [tp[i] * volumes[i] if tp[i] > tp[i - 1] else 0.0 for i in range(1, len(tp))]
    neg = [0.0] + [tp[i] * volumes[i] if tp[i] < tp[i - 1] else 0.0 for i in range(1, len(tp))]
    out: list[float | None] = [None] * len(tp)
    for i in range(n, len(tp)):
        p, q = sum(pos[i - n + 1 : i + 1]), sum(neg[i - n + 1 : i + 1])
        out[i] = 100.0 if q == 0 else 100 - 100 / (1 + p / q)
    return out


def adx(highs, lows, closes, n: int = 14) -> dict:
    """Wilder ADX와 +DI/-DI. ADX는 추세의 '세기'(방향 아님), 방향은 +DI와 -DI 중 큰 쪽."""
    size = len(closes)
    pdi: list[float | None] = [None] * size
    mdi: list[float | None] = [None] * size
    adx_out: list[float | None] = [None] * size
    if size <= 2 * n:
        return {"adx": adx_out, "pdi": pdi, "mdi": mdi}
    tr, pdm, mdm = [0.0], [0.0], [0.0]
    for i in range(1, size):
        up, down = highs[i] - highs[i - 1], lows[i - 1] - lows[i]
        tr.append(max(highs[i] - lows[i], abs(highs[i] - closes[i - 1]), abs(lows[i] - closes[i - 1])))
        pdm.append(up if up > down and up > 0 else 0.0)
        mdm.append(down if down > up and down > 0 else 0.0)
    s_tr, s_p, s_m = sum(tr[1 : n + 1]), sum(pdm[1 : n + 1]), sum(mdm[1 : n + 1])
    dx = []
    for i in range(n, size):
        if i > n:
            s_tr, s_p, s_m = s_tr - s_tr / n + tr[i], s_p - s_p / n + pdm[i], s_m - s_m / n + mdm[i]
        p, m = (100 * s_p / s_tr, 100 * s_m / s_tr) if s_tr else (0.0, 0.0)
        pdi[i], mdi[i] = p, m
        dx.append(100 * abs(p - m) / (p + m) if p + m else 0.0)
    a = sum(dx[:n]) / n
    adx_out[2 * n - 1] = a
    for j in range(n, len(dx)):
        a = (a * (n - 1) + dx[j]) / n
        adx_out[n + j] = a
    return {"adx": adx_out, "pdi": pdi, "mdi": mdi}
