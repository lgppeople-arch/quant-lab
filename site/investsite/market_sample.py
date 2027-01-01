"""가짜 회사 수백 곳의 주가와 실적. 실제 회사도, 실제 숫자도 아니다. 실제 자료와 같은 모양의 표를 만들어 같은 계산을 거치게 한다."""

from __future__ import annotations

import numpy as np
import pandas as pd
import yaml

from .market import PX_COLUMNS, SECTORS, Sectors, earn_payload, heat_payload, load_sectors, make_events, make_prices

START, END = "2025-09-30", "2026-12-30"
HEAD = "가람 겨루 고을 구름 그린 나루 너울 노을 누리 다솔 다온 단비 도담 두레 라온 마루 모아 물결 미르 바로 벼리 보라 비단 빛솔 산들 새길 새빛 샛별 소담 솔찬 시내 아람 아라 여울 온새 우솔 윤슬 은가람 이든 자람 잔별 조아 차오름 참빛 초록 큰솔 타래 푸름 하람 한결 한별 해솔 해온 햇살 혜윰 흰별 가온누리 꽃담 늘봄 달빛 돋을 두루 들꽃 마중 물빛 밀물 바람결 봄내 샘터 소리 솔바람 아침 여명 옹달 이슬 하늬".split()
TAIL = {"은행": "뱅크", "보험": "보험", "증권": "증권", "제약": "제약", "바이오": "바이오", "의료기기": "메디컬", "완성차": "자동차", "자동차 부품": "모빌리티", "조선": "중공업", "게임": "게임즈", "식품": "식품", "건설": "건설", "철강": "철강", "화학": "케미칼", "통신": "텔레콤", "해운": "해운", "항공": "항공"}
WIDE = "테크 솔루션 시스템 산업 홀딩스 에너지 랩스 소재 정밀 파트너스 원 전자 이노텍 글로벌 코리아 인더스 웍스 플러스 네트웍스 머티리얼즈".split()
SCALE = {"반도체": 60, "금융": 9, "바이오·제약": 7, "지주·상사": 9, "자동차": 9, "2차전지": 8, "전력·원전": 6, "조선": 6, "방산·우주": 5}   # 업종마다 1위 회사의 크기(조 원)
BIG = {"반도체": [1150e12, 905e12]}


def sample_companies(rng: np.random.Generator) -> tuple[pd.DataFrame, Sectors]:
    real = load_sectors()
    used = {name for subs in yaml.safe_load(SECTORS.read_text(encoding="utf-8"))["sectors"].values() for v in subs.values() for _, name in v}      # 실제 회사와 같은 이름은 쓰지 않는다
    rows, pool = [], lambda b: [w for h in HEAD for t in ([TAIL[b]] if b in TAIL else WIDE) if (w := h + t) not in used] or [w for h in HEAD for t in WIDE if (w := h + t) not in used]
    for a, subs in real.names.items():
        if a == real.other[0]:
            continue
        for j, b in enumerate(subs):
            count = int(rng.integers(16, 46) * (1.9 if a in BIG else 1) / (1 + .25 * len(subs)) * 1.25)
            top = SCALE.get(a, 2.4) * 1e12 * (1 if j == 0 else .5) * (5 if a not in BIG else .25)
            for k in range(count):
                word = str(rng.choice(pool(b if rng.random() < .6 else "")))
                used.add(word)
                cap = BIG[a][k] if a in BIG and j == 0 and k < 2 else top * np.exp(-.55 * k ** .72) * rng.uniform(.7, 1.3)
                rows.append([f"{90000 + len(rows)}0", word, "KOSPI" if cap > 2e12 or rng.random() < .3 else "KOSDAQ", a, b, max(cap, 2e10)])
    df = pd.DataFrame(rows, columns=["code", "name", "market", "sector", "sub", "cap"])
    cfg = {"sectors": {a: {b: d[["code", "name"]].values.tolist() for b, d in g.groupby("sub", sort=False)} for a, g in df.groupby("sector", sort=False)}, "rules": [], "other": ["기타", "기타"]}
    return df, Sectors(cfg)


QUARTERS = [(2024, 4), (2025, 1), (2025, 2), (2025, 3), (2025, 4), (2026, 1), (2026, 2), (2026, 3)]
SEASON = {1: ("04-07", "05-15"), 2: ("07-07", "08-14"), 3: ("10-08", "11-14"), 4: ("01-08", "03-20")}


def sample_earnings(co: pd.DataFrame, rng: np.random.Generator) -> tuple[pd.DataFrame, pd.DataFrame]:
    """분기 숫자를 먼저 만들고, DART 처럼 연초부터의 누적 표와 공시 목록으로 바꾼다."""
    acc, rel, n = [], [], 0
    for c in co.itertuples(index=False):
        rev = c.cap * rng.uniform(.06, .3)
        margin, drift, q_rev, q_oi = rng.normal(.09, .07), rng.normal(.06, .12), {}, {}
        for i, (y, q) in enumerate([(y, q) for y in (2024, 2025, 2026) for q in (1, 2, 3, 4)]):
            drift, margin = drift * .8 + rng.normal(.02, .06), margin * .9 + rng.normal(.009, .02)
            q_rev[y, q] = rev * (1 + drift) ** (i / 4) * (1 + .05 * np.sin(q * 1.7)) * rng.lognormal(0, .05)
            q_oi[y, q] = q_rev[y, q] * margin
        for y in (2025, 2026):
            for q, rep in ((1, "Q1"), (2, "H1"), (3, "Q3"), (4, "FY")):
                if (y, q) <= (2026, 3):
                    s = lambda d, yy: round(sum(d[yy, k] for k in range(1, q + 1)))
                    acc.append([c.code, "CFS", y, rep, s(q_rev, y), s(q_oi, y), s(q_rev, y - 1), s(q_oi, y - 1)])
        early = c.cap > 1e12 or rng.random() < .25      # 큰 회사일수록 잠정실적을 먼저 낸다
        for y, q in QUARTERS[3:]:
            first, last = (pd.Timestamp(f"{y + (q == 4)}-{d}") for d in SEASON[q])
            kind = "report"
            if early:
                day, kind = first + pd.DateOffset(days=int(np.clip(rng.gamma(6, 4.2), 0, (last - first).days - 2))), "prelim"
            elif q == 4 and rng.random() < .5:
                day, kind = first + pd.DateOffset(days=int(rng.integers(25, 60))), "change"
            else:
                day = last - pd.DateOffset(days=int(rng.exponential(1.6)))
            day = pd.offsets.BDay().rollforward(min(day, last))
            n += 1
            four = {"revenue": q_rev[y, q], "revenue_prev": q_rev[y - 1, q], "oi": q_oi[y, q], "oi_prev": q_oi[y - 1, q]}
            rel.append({"code": c.code, "year": y, "q": q, "filed": day, "kind": kind, "fs": "CFS", "time": str(rng.choice(["09:00", "14:00", "16:00"])) if kind == "prelim" else "", "rcept": f"{day:%Y%m%d}9{n:05d}", **four})
    return pd.DataFrame(rel), pd.DataFrame(acc, columns=["code", "fs", "year", "report", "revenue", "oi", "revenue_prev", "oi_prev"])


def sample_prices(co: pd.DataFrame, rel: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    days = pd.bdate_range(START, END)
    beta = pd.Series({a: rng.normal(1, .25) for a in co["sector"].unique()})
    sec = pd.DataFrame(rng.normal(.0002, .010, (len(days), len(beta))), index=days, columns=beta.index)
    mkt = rng.normal(.0006, .009, len(days))
    sec.iloc[-1], mkt[-1] = rng.normal(.004, .013, len(beta)), .011
    ret = np.array([mkt * beta[s] + sec[s].to_numpy() for s in co["sector"]]).T + rng.standard_t(4, (len(days), len(co))) * .013
    big = (co["cap"] > 5e14).to_numpy()      # 초대형주는 덜 출렁이게
    ret[:, big] = mkt[:, None] * 1.1 + rng.normal(.0004, .009, (len(days), big.sum()))
    at = {c: i for i, c in enumerate(co["code"])}
    for r in rel.itertuples(index=False):      # 공시 다음 거래일에 크게 움직이게 한다
        i = days.searchsorted(r.filed, side="right")
        if i < len(days):
            good = r.oi > r.oi_prev
            ret[i, at[r.code]] += rng.normal(.012 if good else -.012, .045)
    ret = np.clip(ret, -.29, .29)
    level = np.exp(np.log1p(ret).cumsum(axis=0))
    shares = np.round(co["cap"].to_numpy() / rng.choice([8e3, 2.4e4, 6e4, 1.5e5, 4e5], len(co)))
    close = np.maximum(np.round(co["cap"].to_numpy() / shares * level / level[-1]), 100)
    base = np.vstack([close[0] / (1 + ret[0]), close[:-1]])
    return pd.DataFrame({
        "date": np.repeat(days, len(co)), "code": np.tile(co["code"], len(days)), "name": np.tile(co["name"], len(days)), "market": np.tile(co["market"], len(days)),
        "close": close.ravel(), "base": base.ravel(), "cap": (close * shares).ravel(), "volume": 1000.0,
    })[PX_COLUMNS]


def sample_market() -> tuple[dict, dict]:
    rng = np.random.default_rng(4)
    co, sectors = sample_companies(rng)
    rel, acc = sample_earnings(co, rng)
    p = make_prices(sample_prices(co, rel, rng))
    return heat_payload(p, pd.Series(dtype=str), sectors, sample=True), earn_payload(make_events(rel, acc, p), p, sample=True)
