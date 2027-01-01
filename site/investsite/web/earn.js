// ---------------------------------------------------------------- 산업: 실적 반응 지도
const { earn, lastEvent } = (() => {
const X = D.earn || { error: "실적 자료가 없는 화면입니다." };
if (!X.events || !FIRM.size) return { lastEvent: () => null, earn: () => notyet("earn", "실적 반응 지도", X.error || "주가 자료가 없습니다.") };

const KIND = ["잠정실적", "손익구조 변동", "정기보고서"], at = Object.fromEntries(X.fields.map((k, i) => [k, i])), rate = v => v === null ? null : v / 1e4;
const ALL = X.events.map(v => ({
  code: v[at.code], co: FIRM.get(v[at.code]), quarter: X.quarters[v[at.quarter]], filed: v[at.filed], kind: KIND[v[at.kind]], time: v[at.time], rcept: v[at.rcept], final: v[at.final], turn: v[at.turn],
  oi: v[at.oi], oiPrev: v[at.oiPrev], rev: v[at.revenue], revPrev: v[at.revenuePrev],
  x: { oi_speed: rate(v[at.oi_speed]), oi_growth: rate(v[at.oi_growth]), revenue_speed: rate(v[at.revenue_speed]), revenue_growth: rate(v[at.revenue_growth]) },
  y: { day1: rate(v[at.day1]), day5: rate(v[at.day5]), day0: rate(v[at.day0]) }, after: { day1: rate(v[at.after1]), day5: rate(v[at.after5]), day0: rate(v[at.after0]) },
})).filter(e => e.co);
const lastEvent = code => ALL.findLast(e => e.code === code) || null;

const XS = { oi_speed: ["이익 가속", "가속", "둔화", "영업이익 증가율이 직전 분기보다 얼마나 빨라졌나"], oi_growth: ["이익 성장", "증가", "감소", "영업이익이 작년 같은 분기보다 얼마나 늘었나"], revenue_speed: ["매출 가속", "가속", "둔화", "매출 증가율이 직전 분기보다 얼마나 빨라졌나"], revenue_growth: ["매출 성장", "증가", "감소", "매출이 작년 같은 분기보다 얼마나 늘었나"] };
const YS = { day1: ["다음 거래일", "공시 다음 거래일"], day5: ["5거래일", "공시 뒤 5거래일"], day0: ["공시 당일", "공시 당일"] };
const DAYS = X.tradingDays, END = X.day, S = { x: "oi_speed", y: "day1", a: "", b: "", chip: "all", q: "", sort: "cap", down: true, code: null, limit: 40 };
const won = v => v === null ? "" : Math.abs(v) >= 1e4 ? (v / 1e4).toFixed(1) + "조" : Math.round(v).toLocaleString("ko-KR") + "억", cap = c => c >= 1e6 ? Math.round(c / 1e4).toLocaleString("ko-KR") + "조" : won(c);
const pp = (v, d = 1) => v === null ? "" : (v > 0 ? "+" : "") + (v * 100).toFixed(Math.abs(v) >= 1 ? 0 : d).replace(/^-(0(\.0+)?)$/, "$1") + "%p";
const big = v => v === null ? "" : Math.abs(v) >= 9.995 ? (v > 0 ? "+" : "−") + "999%↑" : signed(v, Math.abs(v) >= 1 ? 0 : 1);
const X0 = e => e.x[S.x], Y0 = e => e.y[S.y], onMap = e => X0(e) !== null && Y0(e) !== null;
const quad = e => !onMap(e) ? "" : (X0(e) >= 0 ? "g" : "b") + (Y0(e) >= 0 ? "u" : "d");
const QUADS = ["gu", "gd", "bu", "bd"], quadName = q => `${XS[S.x][q[0] === "g" ? 1 : 2]} · ${q[1] === "u" ? "상승" : "하락"}`;
const CHIPS = () => [["all", "전체", () => true], ...QUADS.map(q => [q, quadName(q), e => quad(e) === q]), ["up", "흑자 전환", e => e.turn === "흑자 전환"], ["down", "적자 전환", e => e.turn === "적자 전환"]];
const inRange = () => ALL.filter(e => e.filed >= S.a && e.filed <= S.b), short = d => `${+d.slice(5, 7)}.${d.slice(8)}`;
const shift = (d, n) => { const t = new Date(d + "T00:00:00Z"); t.setUTCDate(t.getUTCDate() + n); return t.toISOString().slice(0, 10); };
const FIRST = ALL[0].filed, LASTF = ALL[ALL.length - 1].filed, TOP = LASTF > END ? LASTF : END;
const season = qn => { const l = ALL.filter(e => e.quarter === qn).map(e => e.filed).sort(); return [l[0], l[l.length - 1]]; };
const RANGES = [["7", "최근 7일"], ["30", "30일"], ["90", "90일"], ...X.quarters.slice(-3).reverse().map(k => [k, `${k.slice(2, 4)}년 ${k[5]}분기`]), ["all", "전체"]];
const setRange = k => { [S.a, S.b] = k === "all" ? [FIRST, TOP] : X.quarters.includes(k) ? season(k) : [shift(TOP, 1 - k), TOP]; S.limit = 40; };
const median = a => { const v = [...a].sort((p, r) => p - r), m = v.length >> 1; return v.length ? v.length % 2 ? v[m] : (v[m - 1] + v[m]) / 2 : null; };

let ui = null;
// ---------- 위: 발표가 몰린 날과 기간 창 ----------
const CAL = []; for (let d = FIRST; d <= TOP; d = shift(d, 1)) if (![0, 6].includes(new Date(d + "T00:00:00Z").getUTCDay())) CAL.push(d);
const count = new Map(); for (const e of ALL) count.set(e.filed, (count.get(e.filed) || 0) + 1);
const spot = d => { let i = CAL.findIndex(c => c >= d); return i < 0 ? CAL.length : i; };
function timeline() {
  const n = CAL.length, top = Math.sqrt(Math.max(...count.values())), win = h("div.win", { "aria-hidden": "true" }, h("i"), h("i"));
  const box = h("div.box", null, s("svg", { viewBox: `0 0 ${n * 10} 64`, preserveAspectRatio: "none", "aria-hidden": "true" }, CAL.map((d, i) => { const c = count.get(d) || 0, H = c ? Math.max(2.5, Math.sqrt(c) / top * 60) : 1; return s("rect", { x: i * 10 + 1.2, width: 7.6, y: 64 - H, height: H, "data-d": d }); })), win);
  const months = CAL.map((d, i) => [d, i]).filter(([d, i]) => i && d.slice(0, 7) !== CAL[i - 1].slice(0, 7)), skip = innerWidth < 700 ? 4 : innerWidth < 1200 ? 2 : 1;
  box.addEventListener("pointerdown", e => {
    const where = ev => { const r = box.getBoundingClientRect(); return Math.max(0, Math.min(n - 1, Math.floor((ev.clientX - r.left) / r.width * n))); };
    const i0 = where(e), a = spot(S.a), b = Math.max(a, spot(shift(S.b, 1)) - 1), side = e.target === win.children[0] ? 0 : e.target === win.children[1] ? 1 : e.target === win && b - a < n - 2 ? 2 : 3;
    e.preventDefault(); box.setPointerCapture(e.pointerId);
    const go = ev => {
      const i = where(ev); let p = a, q = b;
      if (side === 0) p = Math.min(i, b); else if (side === 1) q = Math.max(i, a); else if (side === 2) { const d = Math.max(-a, Math.min(n - 1 - b, i - i0)); p = a + d; q = b + d; } else { p = Math.min(i, i0); q = Math.max(i, i0); }
      S.a = CAL[p]; S.b = CAL[q]; S.limit = 40; ui.range.mark(""); paint();
    };
    if (side === 3) go(e);
    box.addEventListener("pointermove", go);
    const stop = () => box.removeEventListener("pointermove", go);
    box.addEventListener("pointerup", stop, { once: true }); box.addEventListener("pointercancel", stop, { once: true });
  });
  box.addEventListener("pointermove", e => { if (e.buttons || e.pointerType === "touch") return; const r = box.getBoundingClientRect(), d = CAL[Math.max(0, Math.min(n - 1, Math.floor((e.clientX - r.left) / r.width * n)))]; tip.replaceChildren(h("b", null, d), h("div", null, `${(count.get(d) || 0).toLocaleString()}곳 발표`)); tip.hidden = false; tip.style.left = Math.min(e.clientX + 14, innerWidth - 150) + "px"; tip.style.top = e.clientY + 14 + "px"; });
  box.addEventListener("pointerleave", () => { tip.hidden = true; });
  ui.win = win; ui.bars = box;
  return [box, h("div.years", { "aria-hidden": "true" }, months.filter((_, i) => i % skip === 0).map(([d, i]) => h("span", { style: `left:${i / n * 100}%` }, +d.slice(5, 7) === 1 ? `’${d.slice(2, 4)}` : `${+d.slice(5, 7)}월`)))];
}

// ---------- 오른쪽: 반응 지도 ----------
// 가로는 0 근처를 넓게 보이도록 늘린 눈금, 세로는 그대로
const KX = { oi_speed: [.1, 3], oi_growth: [.1, 3], revenue_speed: [.05, 1], revenue_growth: [.05, 1] }, KY = { day1: .2, day5: .3, day0: .2 };
const bend = v => { const [k, m] = KX[S.x]; return Math.sign(v) * Math.min(1, Math.asinh(Math.abs(v) / k) / Math.asinh(m / k)); };
let dots = [];
function scatter(list, lit) {
  const cv = ui.cv, W = cv.clientWidth, H = cv.clientHeight, Q = Math.min(2, devicePixelRatio || 1); if (!W || !H) return;
  cv.width = W * Q; cv.height = H * Q;
  const g = cv.getContext("2d"), L = 44, R = 12, T = 10, B = 26, cx = L + (W - L - R) / 2, cy = T + (H - T - B) / 2, hx = (W - L - R) / 2 - 5, hy = (H - T - B) / 2 - 5, my = KY[S.y], up = css("--up"), down = css("--down");
  const px = v => cx + bend(v) * hx, py = v => cy - Math.max(-1, Math.min(1, v / my)) * hy;
  g.scale(Q, Q); g.font = `12px ${getComputedStyle(document.body).fontFamily}`; g.textBaseline = "middle";
  for (const [x, y, c] of [[cx, T, up], [cx, cy, down]]) { const f = g.createRadialGradient(W - R, y === T ? T : H - B, 0, W - R, y === T ? T : H - B, W * .5); f.addColorStop(0, c); f.addColorStop(1, "transparent"); g.globalAlpha = .13; g.fillStyle = f; g.fillRect(x, y, W - R - cx, cy - T); } g.globalAlpha = 1;
  g.strokeStyle = "rgba(255,255,255,.07)"; g.setLineDash([3, 4]); g.fillStyle = "#98a1b3";
  for (const v of [-1, -.5, .5, 1].map(t => t * my)) { g.beginPath(); g.moveTo(L, py(v)); g.lineTo(W - R, py(v)); g.stroke(); g.textAlign = "right"; g.fillText(`${v > 0 ? "+" : "−"}${Math.round(Math.abs(v) * 100)}%`, L - 6, py(v)); }
  const ticks = { .1: [.1, .5, 3], .05: [.05, .2, 1] }[KX[S.x][0]];
  g.textAlign = "center"; for (const v of [...ticks.map(t => -t), 0, ...ticks]) { if (v) { g.beginPath(); g.moveTo(px(v), T); g.lineTo(px(v), H - B); g.stroke(); } g.fillText(v ? `${v > 0 ? "+" : "−"}${Math.abs(v) * 100}%` + (S.x.endsWith("speed") ? "p" : "") : "0", Math.min(px(v), W - 26), H - B + 14); }
  g.setLineDash([]); g.strokeStyle = "rgba(255,255,255,.34)"; g.beginPath(); g.moveTo(L, cy); g.lineTo(W - R, cy); g.moveTo(cx, T); g.lineTo(cx, H - B); g.stroke();
  const shownList = list.filter(onMap).sort((a, b) => lit(b) - lit(a) || b.co.cap - a.co.cap), many = shownList.length, small = many > 900 ? 1.9 : many > 300 ? 2.4 : 3.2, tops = new Set(), picked = S.code && lastPicked();
  dots = shownList.map(e => ({ e, x: px(X0(e)), y: py(Y0(e)), r: small + Math.min(3, e.co.cap / 4e4) }));
  const placed = [];      // 큰 회사 일곱 곳은 머리글자로 그린다. 자리를 옮기면 다른 칸에 들어갈 수 있어, 겹치면 점으로 둔다
  for (const d of [...dots.filter(a => a.e === picked), ...dots.slice(0, 24).filter(a => lit(a.e))]) if (placed.length < 7 && !tops.has(d.e) && !placed.some(o => Math.hypot(d.x - o.x, d.y - o.y) < 25)) { tops.add(d.e); placed.push(d); }
  for (const d of [...dots].reverse()) if (!tops.has(d.e)) { g.globalAlpha = !lit(d.e) ? .13 : many > 900 ? .6 : .82; g.fillStyle = Y0(d.e) >= 0 ? up : down; g.beginPath(); g.arc(d.x, d.y, d.r, 0, 7); g.fill(); }
  g.globalAlpha = 1;
  for (const d of [...placed].reverse()) {
    d.r = 12;
    const on = d.e === picked; g.shadowColor = on ? "#fff" : Y0(d.e) >= 0 ? up : down; g.shadowBlur = 14; g.fillStyle = LOGO[d.e.co.sec % LOGO.length]; g.beginPath(); g.arc(d.x, d.y, 12, 0, 7); g.fill(); g.shadowBlur = 0; g.strokeStyle = on ? "#fff" : Y0(d.e) >= 0 ? up : down; g.lineWidth = on ? 2.4 : 1.4; g.stroke();
    g.fillStyle = "#fff"; g.textAlign = "center"; g.font = `800 12px ${getComputedStyle(document.body).fontFamily}`; g.fillText(d.e.co.name[0], d.x, d.y + .5);
  }
  const taken = placed.map(d => [d.x - 13, d.y - 13, 26, 26]);
  for (const d of placed) {      // 이름은 겹치지 않는 쪽에만 쓴다
    g.font = `600 12px ${getComputedStyle(document.body).fontFamily}`; const w = g.measureText(d.e.co.name).width;
    const side = [d.x + 16, d.x - 16 - w].find(x => x > L && x + w < W - R && !taken.some(t => x < t[0] + t[2] && t[0] < x + w && d.y - 8 < t[1] + t[3] && t[1] < d.y + 8));
    if (side === undefined) continue;
    taken.push([side, d.y - 8, w, 16]); g.textAlign = "left"; g.lineWidth = 3.5; g.strokeStyle = "rgba(10,12,20,.9)"; g.strokeText(d.e.co.name, side, d.y); g.fillStyle = "#eef2fa"; g.fillText(d.e.co.name, side, d.y);
  }
  const n = Object.fromEntries(QUADS.map(q => [q, 0])); for (const e of shownList) n[quad(e)]++;
  ui.quads.replaceChildren(...QUADS.map(q => h("span." + q, null, quadName(q) + " ", h("b", null, n[q].toLocaleString()))));
  ui.out.textContent = list.length > many ? `지도에 없음 ${(list.length - many).toLocaleString()}` : ""; ui.out.title = "작년이 적자였거나 직전 분기를 비교할 수 없어 증가율이 없는 회사, 아직 반응 기간이 지나지 않은 회사입니다";
}
const lastPicked = () => inRange().findLast(e => e.code === S.code) || lastEvent(S.code);

// ---------- 왼쪽: 목록 ----------
const margin = e => e.oi === null || !e.rev ? null : e.oi / e.rev;
const COLS = [["name", "기업", e => e.co.name], ["filed", "발표", e => e.filed], ["rev", "매출 전년비", e => e.x.revenue_growth], ["oi", "영업이익 전년비", e => e.x.oi_growth], ["margin", "영업이익률", margin], ["x", null, X0], ["y", null, Y0], ["cap", "시총", e => e.co.cap]];
function rows(list) {
  const get = COLS.find(c => c[0] === S.sort)[2], dir = S.down ? -1 : 1;
  list.sort((a, b) => { const p = get(a), r = get(b); return p === null ? (r === null ? 0 : 1) : r === null ? -1 : (p < r ? -1 : p > r ? 1 : 0) * dir || b.co.cap - a.co.cap; });
  const head = h("tr", null, COLS.map(([k, n]) => h("th", { "aria-sort": S.sort === k ? (S.down ? "descending" : "ascending") : null }, h("button", { type: "button", onclick: () => { S.down = S.sort === k ? !S.down : k !== "name"; S.sort = k; paint(); } }, n || (k === "x" ? XS[S.x][0] : "주가 반응"), S.sort === k ? (S.down ? " ↓" : " ↑") : ""))));
  const mini = (v, max, t) => h("div.mini", null, diverge(v, max), h("b" + (tone(v) ? "." + tone(v) : ""), null, t));
  const body = list.slice(0, S.limit).map(e => h("tr.go", { "aria-selected": String(e.code === S.code), tabindex: 0, onclick: () => pick(e), onkeydown: k => { if (k.key === "Enter") pick(e); } },
    h("td", null, h("div.who", null, badge(e.co.name, e.co.sec), h("span", null, h("b", null, e.co.name), h("span.sub", null, `${e.co.sector} · ${e.quarter.slice(5)}`)))),
    h("td", null, short(e.filed), h("div.sub", null, e.kind === "손익구조 변동" ? "30% 변동" : e.kind)), h("td", null, big(e.x.revenue_growth)),
    h("td", null, e.turn ? h("span.tag" + (e.turn === "흑자 전환" ? ".win" : ".lose"), null, e.turn) : big(e.x.oi_growth)), h("td", null, margin(e) === null ? "" : Math.abs(margin(e)) > 9.99 ? "" : pct(margin(e))),
    h("td", null, X0(e) === null ? h("span.sub", null, "비교 안 됨") : mini(X0(e), KX[S.x][1] / 3, S.x.endsWith("speed") ? pp(X0(e)) : big(X0(e)))), h("td", null, Y0(e) === null ? h("span.sub", null, "집계 전") : mini(Y0(e), .1, pp(Y0(e)))), h("td", null, h("b", null, cap(e.co.cap)))));
  ui.list.replaceChildren(h("div.scroll", null, h("table.big.etable", null, h("thead", null, head), h("tbody", null, body))), ...(list.length ? [] : [h("p.sub", { style: "padding:14px" }, "조건에 맞는 발표가 없습니다. 위에서 기간을 넓혀 보세요.")]), ...(list.length > S.limit ? [h("button.more", { type: "button", onclick: () => { S.limit += 100; paint(); } }, `더 보기 (${(list.length - S.limit).toLocaleString()}개 남음)`)] : []));
}

// ---------- 오른쪽 아래: 고른 회사, 성적표 ----------
function detail() {
  const e = S.code && lastPicked(); ui.one.hidden = !e; if (!e) return;
  const past = ALL.filter(a => a.code === e.code).reverse(), two = (n, v, p, t) => h("div.line", null, h("span", null, n), h("span", null, h("b", null, won(v) || "없음"), h("span.sub", null, `  작년 ${won(p) || "없음"}  `), t));
  ui.one.replaceChildren(h("div.bar", { style: "flex-wrap:nowrap" }, h("div.who", null, badge(e.co.name, e.co.sec), h("span", null, h("b", null, e.co.name), h("span.sub", null, `${e.quarter} · ${e.filed} ${e.kind}${e.time ? " " + e.time : ""}`))), h("button.tag", { type: "button", "aria-label": "회사 닫기", onclick: () => pick(null) }, "닫기 ✕")),
    h("div.strip", null, ...[["공시 당일", e.y.day0], ["다음 거래일", e.y.day1], ["5거래일", e.y.day5], [`그 뒤 ${X.afterDays}일`, e.after.day1]].map(([n, v]) => h("div", null, h("span", null, n), v === null ? h("b.sub", { style: "font-size:14px" }, "없음") : colored(pp(v), v, "b")))),
    two("매출", e.rev, e.revPrev, colored(big(e.x.revenue_growth), e.x.revenue_growth)), two("영업이익", e.oi, e.oiPrev, e.turn ? h("span.tag" + (e.turn === "흑자 전환" ? ".win" : ".lose"), null, e.turn) : colored(big(e.x.oi_growth), e.x.oi_growth)),
    h("h3", null, "지난 발표와 반응"), table(["분기", "발표", "영업이익 전년비", "다음 거래일"], past.map(a => h("tr", null, h("td", null, a.quarter), h("td", null, short(a.filed)), h("td", null, a.turn || big(a.x.oi_growth)), h("td", null, a.y.day1 === null ? "없음" : colored(pp(a.y.day1), a.y.day1, "b"))))),
    h("p.sub", null, e.final ? "숫자는 정기보고서의 값입니다. " : "숫자는 이날 낸 공시에 적힌 값이라 나중에 나온 정기보고서와 조금 다를 수 있습니다. ", X.sample ? null : h("a", { href: "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=" + e.rcept, target: "_blank", rel: "noopener" }, "DART 공시 보기")));
}
function scorecard() {
  const ok = ALL.filter(e => onMap(e) && e.after[S.y] !== null), g = QUADS.map(q => { const v = ok.filter(e => quad(e) === q).map(e => e.after[S.y]); return { q, n: v.length, mean: v.length ? v.reduce((a, b) => a + b, 0) / v.length : null, mid: median(v), win: v.length ? v.filter(a => a > 0).length / v.length : null }; });
  const all = ok.map(e => e.after[S.y]), mid = median(all), max = Math.max(.01, ...g.map(x => Math.abs(x.mid || 0)));
  ui.score.replaceChildren(h("h2", null, "이 지도의 성적표", h("span.sub", null, `그 뒤 ${X.afterDays}거래일, 시장과 비교`)),
    h("div.erow.ehead", null, h("span", null, "칸"), h("span"), h("span", null, "가운데 값"), h("span", null, "평균"), h("span", null, "이긴 비율")),
    ...g.map(x => h("div.erow", null, h("span", null, h("b", null, quadName(x.q)), h("span.sub", null, `${x.n.toLocaleString()}번`)), diverge(x.mid, max), colored(pp(x.mid) || "없음", x.mid, "b"), colored(pp(x.mean) || "", x.mean), h("span", null, x.win === null ? "" : pct(x.win, 0)))),
    h("div.erow.eall", null, h("span", null, h("b", null, "모든 발표"), h("span.sub", null, `${all.length.toLocaleString()}번`)), diverge(mid, max), colored(pp(mid) || "없음", mid, "b"), colored(all.length ? pp(all.reduce((a, b) => a + b, 0) / all.length) : "", all.length ? all.reduce((a, b) => a + b, 0) : 0), h("span", null, all.length ? pct(all.filter(a => a > 0).length / all.length, 0) : "")),
    h("p.sub", null, `${X.quarters[0]}부터 ${X.quarters[X.quarters.length - 1]}까지 모든 발표를 셉니다. ${YS[S.y][1]} 종가로 칸을 확인한 뒤 그 종가부터 ${X.afterDays}거래일 동안 시장보다 얼마나 더 벌었는지입니다. '모든 발표' 줄과 비슷한 칸은 신호로 쓸모가 없다는 뜻입니다.`),
    h("p.sub", null, "발표가 며칠에 몰려 있어 서로 독립된 시험이 아니고, 지금 상장된 회사만 들어 있습니다. 매매 비용은 빼지 않았습니다."));
}

function paint() {
  const base = inRange(), t = S.q.trim().toLowerCase(), chips = CHIPS(), lit = chips.find(c => c[0] === S.chip)[2], hit = base.filter(e => !t || (e.co.name + e.code + e.co.sector).toLowerCase().includes(t)), list = hit.filter(lit);
  const a = spot(S.a), b = spot(shift(S.b, 1)), n = CAL.length;
  ui.dates.textContent = `${short(S.a)} – ${short(S.b)}`; ui.n.textContent = `${S.a.slice(0, 4)}년 · ${base.length.toLocaleString()}개 발표`;
  ui.from.value = S.a; ui.to.value = S.b; ui.win.style.left = a / n * 100 + "%"; ui.win.style.width = Math.max(b - a, 1) / n * 100 + "%";
  for (const r of ui.bars.querySelectorAll("rect")) r.classList.toggle("in", r.dataset.d >= S.a && r.dataset.d <= S.b);
  ui.chips.replaceChildren(...chips.map(([k, name, f]) => h("button", { type: "button", "aria-pressed": String(k === S.chip), onclick: () => { S.chip = k; S.limit = 40; paint(); } }, name + " ", h("span", null, base.filter(f).length.toLocaleString()))));
  ui.total.replaceChildren(list.length.toLocaleString(), h("small", null, "개")); ui.why.textContent = `가로: ${XS[S.x][3]} · 세로: ${YS[S.y][1]} 주가 − 시장`;
  rows(list); scatter(hit, lit); detail(); scorecard();
}
function pick(e) {
  S.code = e && e.code !== S.code ? e.code : null; const now = "industry/earn" + (S.code ? "/" + S.code : "");
  history.replaceState(null, "", "#" + now); paint();
  if (S.code && small()) ui.one.scrollIntoView({ block: "nearest" });
}

function earn(arg) {
  const e = lastEvent(arg), newest = X.quarters[X.quarters.length - 1], start = e ? e.quarter : newest;
  S.code = e ? e.code : null; S.q = ""; S.chip = "all"; setRange(start);
  const date = (name, k) => h("input", { type: "date", "aria-label": name, min: FIRST, max: TOP, onchange: ev => { if (!ev.target.value) return; S[k] = ev.target.value; if (S.a > S.b) [S.a, S.b] = [S.b, S.a]; ui.range.mark(""); paint(); } });
  const [line, note] = title("실적은 좋은데 주가가 빠진 칸(오른쪽 아래)과 나쁜데 오른 칸(왼쪽 위)을 먼저 보세요", [
    "가로는 실적이 얼마나 좋아졌는지입니다. 기본값 '이익 가속'은 영업이익 증가율이 직전 분기보다 얼마나 빨라졌는지입니다. 증권사 예상치와 비교한 값이 아닙니다.",
    "세로는 공시일 종가부터 다음 거래일 종가까지의 수익률에서 같은 시장(코스피나 코스닥)의 수익률을 뺀 값입니다. 장이 열리기 전이나 장중에 발표하면 반응이 그날 먼저 나오므로 '공시 당일'도 함께 보세요."]);
  ui = { dates: h("div.edates"), n: h("div.sub"), from: date("시작일", "a"), to: date("마지막 날", "b"), range: seg(RANGES, start, k => { setRange(k); paint(); }, "기간"), chips: h("div.echips", { role: "group", "aria-label": "거르기" }), total: h("div.mega"), list: h("div"), cv: h("canvas", { role: "img", "aria-label": "반응 지도. 같은 숫자가 목록에 있습니다" }), quads: h("div.equads"), out: h("span.sub"), why: h("p.sub"), one: h("section.card"), score: h("section.card") };
  const near = ev => { const r = ui.cv.getBoundingClientRect(), x = ev.clientX - r.left, y = ev.clientY - r.top; let best = null, d0 = ev.pointerType === "touch" ? 22 : 10; for (const d of dots) { const q = Math.hypot(d.x - x, d.y - y) - d.r; if (q < d0) { d0 = q; best = d.e; } } return best; };
  ui.cv.addEventListener("pointermove", ev => { const e1 = ev.pointerType === "touch" ? null : near(ev); tip.hidden = !e1; ui.cv.style.cursor = e1 ? "pointer" : ""; if (!e1) return;
    tip.replaceChildren(h("b", null, e1.co.name), h("div", null, `${e1.quarter} · ${e1.filed} ${e1.kind}`), h("div", null, `${XS[S.x][0]} ${S.x.endsWith("speed") ? pp(X0(e1)) : big(X0(e1))}`), h("div", null, `${YS[S.y][1]} 시장보다 ${pp(Y0(e1))}`)); tip.style.left = Math.min(ev.clientX + 14, innerWidth - tip.offsetWidth - 8) + "px"; tip.style.top = Math.min(ev.clientY + 14, innerHeight - tip.offsetHeight - 8) + "px"; });
  ui.cv.addEventListener("pointerleave", () => { tip.hidden = true; });
  ui.cv.addEventListener("click", ev => { const e1 = near(ev); if (e1) { tip.hidden = true; pick(e1); } });
  const find = h("input", { type: "search", placeholder: "이 목록에서 찾기", "aria-label": "이 목록에서 회사나 업종 찾기", oninput: ev => { S.q = ev.target.value; S.limit = 40; paint(); } });
  const pickX = seg(Object.entries(XS).map(([k, v]) => [k, v[0]]), S.x, k => { S.x = k; paint(); }, "가로축"), pickY = seg(Object.entries(YS).map(([k, v]) => [k, v[0]]), S.y, k => { S.y = k; paint(); }, "세로축");
  view.className = "earnpage";
  view.replaceChildren(h("div.heathead", null, subnav("earn"), h("div.grow", null, line, note), h("span.sub.from", null, `주가 ${X.day} 종가까지`)),
    h("section.card.etime", null, h("div.bar", null, h("div", null, ui.dates, ui.n), h("div.epick", null, ui.from, h("span.sub", null, "~"), ui.to, ui.range)), timeline()),
    h("div.bar.efilter", null, ui.chips, h("label.efind", null, find)),
    h("section.card.elist", null, h("div.bar.etop", null, ui.total, h("span.sub", null, "제목을 누르면 그 순서로 정렬됩니다")), ui.list),
    h("div.stack.eright", null, h("section.card", null, h("div.bar", null, h("h2", { style: "margin:0" }, "반응 지도", ui.out), pickX), h("div.emap", null, ui.cv, ui.quads), h("div.bar", null, pickY), ui.why), ui.one, ui.score,
      h("footer", { style: "margin:0 6px" }, h("div", null, X.sample ? "출처: 가짜 데이터" : "출처: 금융감독원 OpenDART(잠정실적, 손익구조 변동, 정기보고서), 금융위원회 주식시세정보"), h("div", null, "분기마다 가장 먼저 나온 공시 하나만 셉니다. 12월 결산 회사만 들어 있고, 정정 공시와 자회사 공시는 뺐습니다. 작년이 적자였던 회사는 증가율이 뜻이 없어 지도에 넣지 않고 흑자 전환으로 따로 셉니다."))));
  paint();
  const mine = ui; new ResizeObserver(() => requestAnimationFrame(() => mine.cv.isConnected && ui === mine && paint())).observe(ui.cv);
  if (document.fonts) document.fonts.ready.then(() => mine.cv.isConnected && ui === mine && paint());
}
return { earn, lastEvent };
})();
// 산업 메뉴: 히트맵, 실적 반응, 수출 지도, 반도체 증설. 주소에 화면 이름이 없으면 자료가 있는 첫 화면을 연다
function industryHome(mode, ...arg) {
  const want = ["heat", "earn", "world", "korea", "fabs"].includes(mode) ? mode : D.heat && D.heat.stocks ? "heat" : D.industry && D.industry.months ? "world" : "heat";
  return want === "heat" ? heat(...arg) : want === "earn" ? earn(...arg) : want === "fabs" ? fabs(...arg) : industry(want, ...arg);
}
