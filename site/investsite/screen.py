"""종목 찾기: 상장사 전체의 재무 숫자와 시가총액 → PER, PBR, 성장률 같은 지표 → 화면 자료.

여기서는 계산만 한다. 자료를 받는 일은 screen_live.py, 가짜 자료는 screen_sample.py 가 한다.
두 나라 모두 '최근 4개 분기 합계'와 '지배주주 몫'으로 계산해 같은 기준으로 비교한다.
"""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd

from .industries import FINANCE, LOOKUP, OTHER, SECTORS

# 재무 숫자 표의 열. 금액은 그 나라 돈(원, 달러). *0 은 1년 전 같은 기간의 값
BASE_COLUMNS = ["id", "period", "revenue", "revenue0", "op", "op0", "ni", "equity", "total_equity", "liabilities", "whole"]
# 시세 표의 열. cap 은 회사 전체(보통주 + 우선주)의 시가총액
PRICE_COLUMNS = ["id", "name", "country", "market", "price", "change", "cap", "warned"]

MIN_GROUP = 5          # 업종 가운데값을 낼 때 필요한 회사 수
ONE_OFF = 1.5          # 순이익이 영업이익의 이 배수를 넘으면 본업이 아닌 이익이 섞였다고 표시
WARNED, ONEOFF, WHOLE = 1, 2, 4   # 표시(flags) 값

FIELDS = ["id", "name", "country", "market", "sector", "industry", "price", "change", "cap", "won", "per", "pbr", "psr", "roe", "margin",
          "growth", "opgrowth", "debt", "rel", "flags", "period", "revenue", "op", "ni", "equity"]


# ---------------------------------------------------------------- 최근 4개 분기 합계
def korean_ttm(now: float | None, year: float | None, before: float | None) -> float | None:
    """올해 누적 + 작년 한 해 - 작년 같은 기간 누적."""
    return None if None in (now, year, before) else now + year - before


DAY = timedelta(days=1)


def _near(a: date, b: date, days: int = 10) -> bool:
    return abs((a - b).days) <= days


def split_quarters(facts: list[tuple[date, date, float]]) -> tuple[dict[date, float], dict[date, float]]:
    """(시작, 끝, 값) 목록 → (분기 값, 1년 값). 미국 회사는 4분기를 따로 내지 않으므로 1년 값에서 세 분기를 빼서 채운다."""
    quarters = {e: v for s, e, v in facts if 60 <= (e - s).days <= 125}
    starts = {e: s for s, e, v in facts if 60 <= (e - s).days <= 125}
    years = {e: (s, v) for s, e, v in facts if 340 <= (e - s).days <= 385}
    for e, (s, v) in years.items():
        inside = [q for q in quarters if starts.get(q, q) >= s - 10 * DAY and q <= e + 10 * DAY]
        if len(inside) == 3 and not any(_near(q, e) for q in inside) and (e - max(inside)).days <= 125:
            quarters[e] = v - sum(quarters[q] for q in inside)
            starts[e] = max(inside) + DAY
    return quarters, {e: v for e, (s, v) in years.items()}


def ttm_at(end: date, quarters: dict[date, float], years: dict[date, float]) -> float | None:
    """end 로 끝나는 1년의 합계. 회계연도가 그날 끝나면 그 값을, 아니면 이어진 네 분기를 더한다."""
    for e, v in years.items():
        if _near(e, end):
            return v
    chain = []
    for q in sorted((q for q in quarters if q <= end + 10 * DAY), reverse=True):
        if chain and not 70 <= (chain[-1] - q).days <= 125:
            return None
        chain.append(q)
        if len(chain) == 4:
            return sum(quarters[c] for c in chain) if _near(chain[0], end) else None
    return None


def latest_ttm(facts: list[tuple[date, date, float]]) -> tuple[date, float, float | None] | None:
    """가장 최근 1년의 (끝난 날, 합계, 그 전 1년 합계)."""
    quarters, years = split_quarters(facts)
    for end in sorted({*quarters, *years}, reverse=True):
        value = ttm_at(end, quarters, years)
        if value is not None:
            before = [e for e in {*quarters, *years} if _near(e, end - 365 * DAY, 12)]
            return end, value, ttm_at(before[0], quarters, years) if before else None
    return None


# ---------------------------------------------------------------- 지표
def _div(a, b) -> float | None:
    return None if pd.isna(a) or pd.isna(b) or b <= 0 else float(a) / float(b)


def metrics(r: dict, finance: bool) -> dict[str, float | None]:
    """회사 하나의 지표. 분모가 0 이하이거나 자료가 없으면 빈칸(None)이다. 적자 회사의 PER 도 빈칸이다.
    금융회사는 매출과 부채의 뜻이 달라 PSR, 이익률, 부채비율을 내지 않는다."""
    cap, rev, op, ni, eq = r["cap"], r["revenue"], r["op"], r["ni"], r["equity"]
    grow = lambda a, b: None if _div(a, b) is None else _div(a, b) - 1
    return {
        "per": _div(cap, ni), "pbr": _div(cap, eq), "roe": _div(ni, eq),
        "psr": None if finance else _div(cap, rev), "margin": None if finance else _div(op, rev),
        "growth": grow(rev, r["revenue0"]), "opgrowth": grow(op, r["op0"]),
        "debt": None if finance else _div(r["liabilities"], r["total_equity"]),
    }


def flags(r: dict, finance: bool) -> int:
    odd = not finance and pd.notna(r["ni"]) and pd.notna(r["op"]) and r["ni"] > 0 and r["ni"] > ONE_OFF * r["op"]
    return (WARNED if r["warned"] else 0) | (ONEOFF if odd else 0) | (WHOLE if r["whole"] else 0)


def _short(v: float | None, digits: int = 4) -> float | None:
    return None if v is None or pd.isna(v) else float(f"{v:.{digits}g}")


def build_rows(base: pd.DataFrame, prices: pd.DataFrame, industry: dict[str, str], fallback: dict[str, str], usdkrw: float) -> list[dict]:
    """재무 숫자와 시세가 모두 있는 회사만. industry 는 {id: Yahoo 업종}, fallback 은 거기 없을 때 쓸 이름."""
    rows = []
    for r in prices.merge(base, on="id", how="inner").to_dict("records"):
        if pd.isna(r["cap"]) or r["cap"] <= 0 or (pd.isna(r["ni"]) and pd.isna(r["equity"])):
            continue
        sector, name = LOOKUP.get(industry.get(r["id"], ""), (OTHER, fallback.get(r["id"]) or "분류 없음"))
        finance = sector == FINANCE
        rows.append({**{k: r[k] for k in ("id", "name", "country", "market", "price", "change", "cap", "period", "revenue", "op", "ni", "equity")},
                     "sector": sector, "industry": name, "won": r["cap"] * (usdkrw if r["country"] == "US" else 1),
                     "flags": flags(r, finance), **metrics(r, finance)})
    middle = pd.DataFrame(rows, columns=["country", "industry", "per"]).dropna().groupby(["country", "industry"])["per"].agg(["median", "size"])
    usable = middle[middle["size"] >= MIN_GROUP]["median"].to_dict()
    for r in rows:
        m = usable.get((r["country"], r["industry"]))
        r["rel"] = r["per"] / m - 1 if m and r["per"] is not None else None
    return sorted(rows, key=lambda r: -r["won"])


def screen_payload(base: pd.DataFrame, prices: pd.DataFrame, industry: dict[str, str], fallback: dict[str, str], usdkrw: float,
                   price_day: dict[str, str], source: str) -> dict:
    """화면 자료. 회사가 수천 개라 이름표(fields)를 한 번만 적고 값만 줄줄이 넣는다."""
    rows = build_rows(base, prices, industry, fallback, usdkrw)
    if not rows:
        raise ValueError("계산된 회사가 없습니다.")
    sectors = [s for s in [*SECTORS, OTHER] if any(r["sector"] == s for r in rows)]
    names = sorted({r["industry"] for r in rows})
    markets = list(dict.fromkeys(m for c in ("KR", "US") for m in sorted({r["market"] for r in rows if r["country"] == c})))
    where = {"sector": {s: i for i, s in enumerate(sectors)}, "industry": {s: i for i, s in enumerate(names)}, "market": {m: i for i, m in enumerate(markets)}}
    text = {"id", "name", "country", "period"}
    cell = lambda r, f: where[f][r[f]] if f in where else r[f] if f in text or f == "flags" else _short(r[f], 7 if f == "price" else 4)
    total = prices.groupby("country")["id"].count().to_dict()
    return {
        "fields": FIELDS, "rows": [[cell(r, f) for f in FIELDS] for r in rows], "sectors": sectors, "industries": names, "markets": markets,
        "total": {c: int(n) for c, n in total.items()}, "priceDay": price_day, "usdkrw": round(float(usdkrw), 1), "source": source,
    }
