"""업종 히트맵과 실적 반응 지도의 계산. 인터넷을 쓰지 않고 표만 받아서 계산한다(자료 받기는 market_live)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

SECTORS = Path(__file__).resolve().parent.parent / "config" / "sectors.yaml"
PX_COLUMNS = ["date", "code", "name", "market", "close", "base", "cap", "volume"]
MARKETS = ["KOSPI", "KOSDAQ"]
PERIODS = [("d", "1일", 1), ("w", "1주", 5), ("m", "1개월", 21), ("y", "올해", None)]   # 거래일 수. 올해는 그해 첫 거래일부터
LINE_DAYS = 60       # 업종 순위 옆 작은 선
AFTER_DAYS = 20      # 반응을 확인한 뒤 이어서 본 거래일
QUARTERS_KEPT = 5    # 화면에 싣는 분기 수
KINDS = {"prelim": 0, "change": 1, "report": 2}   # 잠정실적, 손익구조 30% 변동, 정기보고서. 같은 날이면 앞의 것을 쓴다
CUM = {1: "Q1", 2: "H1", 3: "Q3", 4: "FY"}


# ---------------------------------------------------------------- 업종
class Sectors:
    """회사 → (업종, 세부 업종). 직접 나눈 목록을 먼저 보고, 없으면 KIND 업종 이름으로 정한다."""

    def __init__(self, cfg: dict):
        self.names = {k: list(v) for k, v in cfg["sectors"].items()}
        self.names.setdefault(cfg["other"][0], [cfg["other"][1]])
        self.by_code, self.by_name = {}, {}
        for a, subs in cfg["sectors"].items():
            for b, rows in subs.items():
                for code, name in rows:
                    (self.by_code if code else self.by_name)[code or name] = (a, b)
        self.rules = [(re.compile(p), (a, b)) for p, a, b in cfg["rules"]]
        self.other = tuple(cfg["other"])
        for _, (a, b) in self.rules:
            if b not in self.names.get(a, []):
                raise ValueError(f"sectors.yaml 의 rules 에 없는 묶음이 있습니다: {a} / {b}")

    def find(self, code: str, name: str, kind: str) -> tuple[str, str]:
        hit = self.by_code.get(code) or self.by_name.get(name)
        return hit or next((to for p, to in self.rules if p.search(kind or "")), self.other)


def load_sectors(path: Path = SECTORS) -> Sectors:
    return Sectors(yaml.safe_load(path.read_text(encoding="utf-8")))


# ---------------------------------------------------------------- 주가
@dataclass
class Prices:
    """날짜 × 종목 표. 하루 수익률은 그날 기준가 대비라 액면분할과 권리락이 이미 빠져 있다."""
    ret: pd.DataFrame
    cap: pd.DataFrame
    close: pd.DataFrame
    traded: pd.DataFrame          # 거래가 있었는지(거래정지면 False)
    market: pd.Series             # 종목 → KOSPI/KOSDAQ
    name: pd.Series
    index: pd.DataFrame           # 시장별 하루 수익률(시가총액 가중)

    @property
    def days(self) -> pd.DatetimeIndex:
        return self.ret.index


def make_prices(px: pd.DataFrame, codes: set[str] | None = None) -> Prices:
    """보통주만 쓴다(종목코드 끝자리 0). codes 를 주면 그 안에 있는 종목만."""
    px = px[px["market"].isin(MARKETS) & px["code"].str.endswith("0") & (px["base"] > 0) & (px["close"] > 0)]
    if codes is not None:
        px = px[px["code"].isin(codes)]
    if px.empty:
        raise ValueError("쓸 수 있는 주가가 없습니다.")
    px = px.sort_values("date", ignore_index=True).assign(ret=lambda d: d["close"] / d["base"] - 1)
    wide = lambda c: px.pivot(index="date", columns="code", values=c)
    ret, cap = wide("ret"), wide("cap")
    last = px.drop_duplicates("code", keep="last").set_index("code")
    market = last["market"].reindex(ret.columns)
    before = cap / (1 + ret)      # 그날 움직이기 전의 시가총액
    index = pd.DataFrame({m: (before * ret).loc[:, market == m].sum(axis=1) / before.loc[:, market == m].sum(axis=1) for m in MARKETS})
    return Prices(ret, cap, wide("close"), wide("volume").fillna(0) > 0, market, last["name"].reindex(ret.columns), index)


def chain(ret: pd.DataFrame) -> pd.Series:
    """여러 날의 수익률을 이어 붙인다. 중간에 하루라도 비면(상장 전 등) 빈칸."""
    return (1 + ret).prod(skipna=False) - 1


def since(days: pd.DatetimeIndex, n: int | None) -> int:
    """기간의 첫 날 번호. n 이 없으면 마지막 날과 같은 해의 첫 거래일."""
    return max(len(days) - n, 0) if n else int(np.argmax(days.year == days[-1].year))


def _bp(v) -> int | None:
    return None if v is None or pd.isna(v) or np.isinf(v) else round(float(v) * 1e4)


def group_return(cap: pd.Series, r: pd.Series) -> float | None:
    """묶음의 수익률: 지금 구성 종목의 시가총액 가중 평균."""
    r = r.reindex(cap.index)
    ok = cap.notna() & r.notna()
    before = (cap[ok] / (1 + r[ok])).sum()
    return None if not before else float(cap[ok].sum() / before - 1)


def heat_payload(p: Prices, kind: pd.Series, sectors: Sectors, *, sample: bool) -> dict:
    """kind: 종목코드 → KIND 업종 이름. 수익률은 1만 분의 1 단위 정수."""
    day = p.days[-1]
    now = [c for c in p.ret.columns if pd.notna(p.close.at[day, c])]
    rets = {k: chain(p.ret[now].iloc[since(p.days, n):]) for k, _, n in PERIODS}
    cap = p.cap.loc[day, now]
    place = {c: sectors.find(c, p.name[c], kind.get(c, "")) for c in now}
    used = [a for a in sectors.names if any(v[0] == a for v in place.values())]
    subs = {a: [b for b in sectors.names[a] if (a, b) in set(place.values())] for a in used}
    stocks = [[c, p.name[c], MARKETS.index(p.market[c]), used.index(place[c][0]), subs[place[c][0]].index(place[c][1]), round(cap[c] / 1e8), round(p.close.at[day, c]),
               *(_bp(rets[k][c]) for k, _, _ in PERIODS)] for c in sorted(now, key=lambda c: -cap[c])]
    before, lines = p.cap[now] / (1 + p.ret[now]), []
    for a in used:
        cs = [c for c in now if place[c][0] == a]
        daily = ((before[cs] * p.ret[cs]).sum(axis=1) / before[cs].sum(axis=1)).iloc[-LINE_DAYS:]
        lines.append([round(float(v), 4) for v in (1 + daily.fillna(0)).cumprod()])
    whole = lambda m: [_bp(group_return(cap[[c for c in now if m in ("", p.market[c])]], rets[k])) for k, _, _ in PERIODS]
    return {
        "sample": sample, "day": f"{day:%Y-%m-%d}", "market": {"all": whole(""), **{m: whole(m) for m in MARKETS}},
        "periods": [{"key": k, "name": t, "from": f"{p.days[since(p.days, n)]:%Y-%m-%d}"} for k, t, n in PERIODS],
        "sectors": [{"name": a, "subs": subs[a], "line": ln} for a, ln in zip(used, lines, strict=True)],
        "stocks": stocks, "other": sum(v == sectors.other for v in place.values()),
    }


# ---------------------------------------------------------------- 분기 실적
def quarter_table(acc: pd.DataFrame) -> dict[tuple, dict]:
    """DART 주요계정(연초부터의 누적) → 분기 숫자. 키는 (종목코드, 연결/별도, 연도, 분기).

    2분기 = 반기 - 1분기처럼 누적끼리 뺀다. 작년 숫자는 같은 보고서에 적힌 작년 누적을 쓰고, 없으면 작년 보고서의 누적을 쓴다.
    """
    cum = {(r.code, r.fs, int(r.year), r.report): r for r in acc.itertuples(index=False)}
    num = lambda v: np.nan if v is None else float(v)
    out = {}
    for (code, fs, year, rep), r in cum.items():
        q = next(k for k, v in CUM.items() if v == rep)
        prev = cum.get((code, fs, year, CUM[q - 1])) if q > 1 else None
        if q > 1 and prev is None:
            continue
        row = {}
        for k in ("revenue", "oi"):
            a, b = num(getattr(r, k)), num(getattr(prev, k)) if q > 1 else 0.0
            row[k] = a - b
            ly = []
            for rr, rp in [(r, rep)] + ([(prev, CUM[q - 1])] if q > 1 else []):
                v, old = num(getattr(rr, k + "_prev")), cum.get((code, fs, year - 1, rp))
                ly.append(v if pd.notna(v) or old is None else num(getattr(old, k)))
            row[k + "_prev"] = ly[0] - (ly[1] if q > 1 else 0.0)
        out[code, fs, year, q] = row
    return out


def growth(now: float, before: float) -> float | None:
    """작년보다 얼마나 늘었나. 작년이 적자이거나 0이면 비율이 뜻이 없으므로 빈칸."""
    return None if pd.isna(now) or pd.isna(before) or before <= 0 else now / before - 1


def turn(now: float, before: float) -> str:
    if pd.isna(now) or pd.isna(before):
        return ""
    return "흑자 전환" if before <= 0 < now else "적자 전환" if now <= 0 < before else "적자 지속" if now <= 0 else ""


def step(year: int, q: int, k: int) -> tuple[int, int]:
    n = year * 4 + q - 1 + k
    return n // 4, n % 4 + 1


# ---------------------------------------------------------------- 공시 뒤 주가
def reaction(p: Prices, code: str, filed: pd.Timestamp) -> dict:
    """공시일 뒤의 시장 대비 수익률. DART 에는 접수 시각이 없어, 공시일 종가를 출발점으로 다음 거래일부터 센다.

    day0 공시 당일(장 전이나 장중에 낸 회사는 반응이 여기에 먼저 나온다), day1 다음 거래일, day5 다음 5거래일.
    after0/1/5 는 각각을 확인한 날의 종가부터 이어진 20거래일이다. 기간이 다 지나지 않았으면 빈칸.
    """
    out = dict.fromkeys(("day0", "day1", "day5", "after0", "after1", "after5"))
    if code not in p.ret.columns:
        return out
    i, n = int(p.days.searchsorted(filed, side="right")), len(p.days)      # i: 공시일 다음 첫 거래일
    r, m, live = p.ret[code].to_numpy(), p.index[p.market[code]].to_numpy(), p.traded[code].to_numpy()

    def excess(a: int, b: int) -> float | None:      # a 일부터 b 일까지(둘 다 포함)
        if a < 0 or b >= n or np.isnan(r[a:b + 1]).any():
            return None
        return float(np.prod(1 + r[a:b + 1]) - np.prod(1 + m[a:b + 1]))

    for key, a, b in (("0", i - 1, i - 1), ("1", i, i), ("5", i, i + 4)):
        if key == "0" and (i == 0 or p.days[i - 1] != filed):      # 쉬는 날 낸 공시는 당일 반응이 없다
            continue
        if a < n and not live[a]:      # 첫날 거래정지면 반응이라고 볼 수 없다
            continue
        out["day" + key] = excess(a, b)
        out["after" + key] = excess(b + 1, b + AFTER_DAYS) if out["day" + key] is not None else None
    return out


def far(said: dict, report: dict | None) -> bool:
    """공시에서 읽은 매출이 정기보고서와 두 배 넘게 다르면 단위를 잘못 읽은 것으로 본다."""
    if report is None or pd.isna(said["revenue"]) or pd.isna(report["revenue"]) or report["revenue"] <= 0:
        return False
    return not 0.5 <= said["revenue"] / report["revenue"] <= 2


def first_releases(releases: pd.DataFrame) -> pd.DataFrame:
    """회사와 분기마다 가장 먼저 나온 공시. 같은 날이면 잠정실적, 그중에서도 연결을 먼저 쓴다."""
    r = releases.assign(k=releases["kind"].map(KINDS), s=(releases["fs"] != "CFS").astype(int))
    return r.sort_values(["filed", "k", "s", "rcept"]).drop_duplicates(["code", "year", "q"])


def make_events(releases: pd.DataFrame, acc: pd.DataFrame, p: Prices) -> list[dict]:
    """releases: code, year, q, filed, kind, fs, time, rcept, revenue, revenue_prev, oi, oi_prev (손익구조 변동은 연간 숫자)."""
    table = quarter_table(acc)
    if releases.empty:
        return []
    top = max(releases["year"] * 4 + releases["q"] - 1)
    out = []
    for r in first_releases(releases).itertuples(index=False):
        if r.year * 4 + r.q - 1 <= top - QUARTERS_KEPT:
            continue
        fs = next((f for f in ("CFS", "OFS") if (r.code, f, r.year, r.q) in table), None)
        vals, final = table.get((r.code, fs, r.year, r.q)), True
        if r.kind != "report":      # 발표일에 알 수 있던 숫자를 쓴다. 나중에 나온 정기보고서는 읽지 못했을 때만 대신 쓴다
            said = {k: float(getattr(r, k)) for k in ("revenue", "revenue_prev", "oi", "oi_prev")}
            if r.kind == "change":      # 연간 숫자이므로 3분기 누적을 빼서 4분기로 바꾼다
                done = [table.get((r.code, r.fs, r.year, q)) for q in (1, 2, 3)]
                said = {k: said[k] - sum(d[k] for d in done) if all(done) else np.nan for k in said}
            if pd.notna(said["oi"]) and pd.notna(said["oi_prev"]) and not far(said, table.get((r.code, r.fs, r.year, r.q))):
                fs, vals, final = r.fs, said, False
        if vals is None:
            fs, vals, final = r.fs, dict.fromkeys(("revenue", "revenue_prev", "oi", "oi_prev"), np.nan), False
        before = table.get((r.code, fs, *step(r.year, r.q, -1)), {})
        g = lambda d, k: growth(d.get(k, np.nan), d.get(k + "_prev", np.nan))
        oi, oi0, rev, rev0 = g(vals, "oi"), g(before, "oi"), g(vals, "revenue"), g(before, "revenue")
        out.append({
            "code": r.code, "name": p.name.get(r.code, r.code), "quarter": f"{r.year}.{r.q}Q", "filed": r.filed, "kind": r.kind, "time": r.time or "", "rcept": r.rcept,
            "final": final, "oi": vals["oi"], "oi_prev": vals["oi_prev"], "revenue": vals["revenue"], "revenue_prev": vals["revenue_prev"], "turn": turn(vals["oi"], vals["oi_prev"]),
            "oi_growth": oi, "oi_speed": None if oi is None or oi0 is None else oi - oi0, "revenue_growth": rev, "revenue_speed": None if rev is None or rev0 is None else rev - rev0,
            **reaction(p, r.code, r.filed),
        })
    return out


EVENT_FIELDS = ["oi_speed", "oi_growth", "revenue_speed", "revenue_growth", "day0", "day1", "day5", "after0", "after1", "after5"]


def earn_payload(events: list[dict], p: Prices, *, sample: bool, note: str = "") -> dict:
    """마지막 날 주가가 있는 회사만 싣는다. 금액은 억 원(소수 한 자리), 비율은 1만 분의 1 단위 정수."""
    listed = set(p.close.columns[p.close.iloc[-1].notna()])
    events = sorted((e for e in events if e["code"] in listed), key=lambda e: (e["filed"], e["code"]))
    if not events:
        return {"error": "실적 공시를 찾지 못했습니다."}
    quarters = sorted({e["quarter"] for e in events})
    won = lambda v: None if pd.isna(v) else round(v / 1e8, 1)
    first = min(e["filed"] for e in events)
    return {
        "sample": sample, "day": f"{p.days[-1]:%Y-%m-%d}", "note": note, "afterDays": AFTER_DAYS, "quarters": quarters,
        "fields": ["code", "quarter", "filed", "kind", "time", "rcept", "final", "turn", "oi", "oiPrev", "revenue", "revenuePrev", *EVENT_FIELDS],
        "tradingDays": [f"{d:%Y-%m-%d}" for d in p.days if d >= first],
        "events": [[e["code"], quarters.index(e["quarter"]), f"{e['filed']:%Y-%m-%d}", KINDS[e["kind"]], e["time"], e["rcept"], int(e["final"]), e["turn"],
                    won(e["oi"]), won(e["oi_prev"]), won(e["revenue"]), won(e["revenue_prev"]), *(_bp(e[k]) for k in EVENT_FIELDS)] for e in events],
    }
