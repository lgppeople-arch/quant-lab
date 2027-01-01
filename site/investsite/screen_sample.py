"""종목 찾기의 가짜 자료. 회사 이름도 숫자도 지어낸 것이고, 실제 자료와 같은 모양으로 만들어 같은 계산을 거친다."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .industries import FINANCE, SECTORS
from .screen import BASE_COLUMNS, PRICE_COLUMNS, screen_payload

KR_A = ["가온", "나래", "다솜", "라온", "마루", "바름", "사람", "아라", "자람", "차오름", "파란", "하늘", "누리", "도담", "미르", "보람", "새론", "여울", "이든", "한결"]
US_A = ["Alder", "Birch", "Cobalt", "Dune", "Ember", "Fjord", "Grove", "Harbor", "Iris", "Juniper", "Kestrel", "Lumen", "Maple", "Nimbus", "Orchard", "Pine", "Quarry", "Ridge", "Slate", "Tundra"]
US_B = ["Systems", "Holdings", "Works", "Group", "Labs", "Industries", "Partners", "Co"]
# 대분류별로 다른 값: 이익률, ROE, 시가총액/자본(가운데값)
TYPICAL = {"기술": (.12, .13, 2.6), "통신·미디어": (.11, .10, 1.7), "헬스케어": (.07, .06, 2.8), FINANCE: (.20, .09, .8), "부동산": (.25, .05, .9), "경기소비재": (.06, .09, 1.2),
           "필수소비재": (.07, .10, 1.4), "산업재": (.07, .10, 1.3), "소재": (.06, .07, .9), "에너지": (.10, .11, 1.1), "유틸리티": (.11, .07, .9)}


def sample_screen(n: int = 1400) -> dict:
    rng = np.random.default_rng(11)
    pool = [(s, en, ko) for s, group in SECTORS.items() for en, ko in list(group.items())[:9]]
    base, prices, industry, used = [], [], {}, set()
    for i in range(n):
        korean = i % 5 < 2
        sector, en, ko = pool[int(rng.integers(len(pool)))]
        if korean:
            name = f"{KR_A[int(rng.integers(20))]}{ko.split('·')[0].split('(')[0].replace(' ', '')}"
        else:
            name = f"{US_A[int(rng.integers(20))]} {US_A[int(rng.integers(20))]} {US_B[int(rng.integers(8))]}"
        if name in used:
            continue
        used.add(name)
        code = f"{910000 + i * 10}" if korean else f"ZZ{i:04d}"
        m, roe, mult = TYPICAL[sector]
        unit = 1.0 if korean else 1 / 1000
        eq = float(np.exp(rng.normal(26.2 if korean else 27.6, 1.5))) * unit
        quality = rng.normal(0, 1)
        ni = eq * (roe + .11 * quality + rng.normal(0, .05))
        op = ni * 1.28 if rng.random() > .08 else ni * float(rng.uniform(-.4, .5))     # 일부는 본업이 아닌 이익이 섞이게
        rev = abs(op) / max(.01, m * float(np.exp(rng.normal(0, .5))))
        growth = float(rng.normal(.06, .16) + .05 * quality)
        cap = eq * mult * float(np.exp(.38 * quality + rng.normal(0, .55)))
        base.append({"id": code, "period": "2026-09", "revenue": rev, "revenue0": rev / (1 + max(growth, -.7)), "op": op, "op0": op / float(np.exp(rng.normal(.06, .35))) if op > 0 else op * 1.1,
                     "ni": ni, "equity": eq, "total_equity": eq * 1.03, "liabilities": eq * float(np.exp(rng.normal(-.3, .7))), "whole": False})
        prices.append({"id": code, "name": name, "country": "KR" if korean else "US", "market": str(rng.choice(["코스피", "코스닥"] if korean else ["나스닥", "뉴욕", "아메리칸"], p=[.35, .65] if korean else [.55, .38, .07])),
                       "price": float(np.round(np.exp(rng.normal(9.7, 1)), -1)) if korean else round(float(np.exp(rng.normal(3.6, 1))), 2), "change": float(rng.normal(.001, .022)), "cap": cap, "warned": bool(korean and rng.random() < .04)})
        industry[code] = en
    # 재무를 계산할 수 없어 빠지는 회사도 조금 둔다
    return screen_payload(pd.DataFrame(base, columns=BASE_COLUMNS).iloc[: int(len(base) * .96)], pd.DataFrame(prices, columns=PRICE_COLUMNS), industry, {}, 1400.0,
                          {"KR": "2026-12-29", "US": "2026-12-29"}, "화면 확인용으로 만든 가짜 숫자")
