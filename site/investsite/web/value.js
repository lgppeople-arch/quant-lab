// 종목 가치평가 식과 업종 수익률 식. investsite/value.py, market.py 와 같은 계산이다(같은지는 tests/test_stocks.py, test_market.py 가 확인).
const Value = {
  YEARS: 10, FADES: [0.8, 0.9, 1], STEP: 0.05,
  ev(fcf, g, r, gt) {
    const q = (1 + g) / (1 + r);
    let pv = 0;
    for (let t = 1; t <= this.YEARS; t++) pv += fcf * q ** t;
    return pv + fcf * q ** this.YEARS * (1 + gt) / (r - gt);
  },
  implied(ev, fcf, r, gt) {
    if (!(fcf > 0 && ev > 0 && r > gt)) return null;
    let lo = -0.9, hi = 2;
    if (!(this.ev(fcf, lo, r, gt) < ev && ev < this.ev(fcf, hi, r, gt))) return null;
    for (let i = 0; i < 80; i++) { const mid = (lo + hi) / 2; this.ev(fcf, mid, r, gt) < ev ? lo = mid : hi = mid; }
    return (lo + hi) / 2;
  },
  rim: (bps, roe, r, fade) => bps + bps * (roe - r) / (1 + r - fade),
  // 시가총액 가중 수익률. rows: [[지금 시가총액, 수익률 또는 null], ...]
  group(rows) {
    let now = 0, before = 0;
    for (const [cap, r] of rows) if (r !== null) { now += cap; before += cap / (1 + r); }
    return before ? now / before - 1 : null;
  },
};
