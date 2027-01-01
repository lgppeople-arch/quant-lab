// ---------------------------------------------------------------- 산업: 업종 히트맵
// 산업 메뉴 안의 네 화면을 오가는 단추. industry.js, earn.js, fabs.js 도 쓴다
const SUBS = [["heat", "업종 히트맵"], ["earn", "실적 반응"], ["world", "수출 지도"], ["fabs", "반도체 증설"]];
function subnav(now) { return h("div.seg.subnav", { role: "navigation", "aria-label": "산업 화면" }, SUBS.map(([k, n]) => h("a", { href: "#industry/" + k, "aria-current": k === now && "page" }, n))); }
const notyet = (tab, name, why) => view.replaceChildren(h("div.minehead", { style: "padding:0 14px" }, subnav(tab)), h("div.soonbox", null, h("h1", null, `${name}${/[가-힣]$/.test(name) && (name.charCodeAt(name.length - 1) - 0xac00) % 28 ? "을" : "를"} 아직 볼 수 없습니다`), h("p.sub", null, why)));

const { heat, heatTargets, FIRM } = (() => {
const X = D.heat || { error: "시장 자료가 없는 화면입니다." }, FIRM = new Map();
if (!X.stocks) return { FIRM, heatTargets: () => [], heat: () => notyet("heat", "업종 히트맵", X.error) };

const FULL = { d: .03, w: .07, m: .15, y: .4 }, MK = { all: "전체", KOSPI: "코스피", KOSDAQ: "코스닥" }, MKS = ["KOSPI", "KOSDAQ"];
const ALL = X.stocks.map(([code, name, mk, sec, sub, cap, close, ...r]) => ({ code, name, mk: MKS[mk], sec, sub, cap, close, r: r.map(v => v === null ? null : v / 1e4) }));
for (const x of ALL) FIRM.set(x.code, Object.assign(x, { sector: X.sectors[x.sec].name, part: X.sectors[x.sec].subs[x.sub] }));
const S = { mk: "all", k: 0, sec: null, code: null };
const period = () => X.periods[S.k], full = () => FULL[period().key];
const rate = x => x.r[S.k], group = list => Value.group(list.map(x => [x.cap, rate(x)]));
const pool = () => S.mk === "all" ? ALL : ALL.filter(x => x.mk === S.mk);
const whole = () => { const v = X.market[S.mk][S.k]; return v === null ? null : v / 1e4; };
const won = c => c >= 1e6 ? (c / 1e4).toLocaleString("ko-KR", { maximumFractionDigits: 0 }) + "조" : c >= 1e4 ? (c / 1e4).toFixed(1) + "조" : Math.round(c).toLocaleString("ko-KR") + "억";
const pp = v => v === null ? "" : (v > 0 ? "+" : "") + (v * 100).toFixed(1).replace(/^-0\.0$/, "0.0") + "%p";
const byCap = (a, b) => b.cap - a.cap;
function split(list, key) {      // 묶음마다 [키, 종목들, 시가총액]. 큰 것부터, '기타'는 맨 뒤
  const m = new Map(); for (const x of list) (m.get(x[key]) || m.set(x[key], []).get(x[key])).push(x);
  return [...m].map(([k, l]) => ({ k, list: l, cap: l.reduce((t, x) => t + x.cap, 0), r: group(l) })).sort((a, b) => (key === "sec" && (X.sectors[a.k].name === "기타") - (X.sectors[b.k].name === "기타")) || b.cap - a.cap);
}

// ---------- 네모 지도 ----------
// 밝기는 기간마다 정한 폭(하루 3%)에 가까울수록 진하다. 0 이면 회색
const mix = v => `color-mix(in srgb,var(--${v < 0 ? "down" : "up"}) ${v ? Math.round(20 + Math.min(1, Math.abs(v) / full()) * 70) : 0}%,${v > 0 ? "#26202a" : v < 0 ? "#1c2436" : "#2b2f3b"})`;
function paint(v, soft) {
  const col = mix(v || 0);
  return soft ? `radial-gradient(130% 120% at 82% 100%,color-mix(in srgb,${col} 92%,#fff),${col} 38%,color-mix(in srgb,${col} 72%,#07080d))` : col;
}
const width = new Map(), textW = t => { if (!width.has(t)) width.set(t, textWidth(t)); return width.get(t); };
let shown = [];
function tile(x, rect) {
  const [l, t, w, ht] = rect, i = shown.push(x) - 1, v = x.rest ? x.r : rate(x), inner = w - 9, big = Math.min(w, ht * 1.3);
  const thin = w < 27 || ht < 17, at = `left:${l.toFixed(1)}px;top:${t.toFixed(1)}px;width:${Math.max(w - 1.6, 1).toFixed(1)}px;height:${Math.max(ht - 1.6, 1).toFixed(1)}px;background:${paint(v, w > 26 && ht > 26)}${thin ? ";padding:0;border-radius:3px" : ""}`;
  const cls = "i.cellbox" + (big > 190 ? ".xl" : ""), put = (...kids) => h(cls, { "data-i": i, "aria-selected": x.code && x.code === S.code ? "true" : null, style: at }, ...kids);
  if (x.rest) return put(w > 30 && ht > 18 ? h("b", { style: "font-size:11px;font-weight:600;opacity:.9" }, `외 ${x.list.length}`) : null);
  if (thin) return put();
  const one = Math.min(33, big * .155 + 2, (big > 190 ? inner - 14 : inner) / textW(x.name)), two = one < 12 && ht > 32 ? Math.min(13.5, inner / (Math.ceil(x.name.length / 2) * .98), (ht - 8) / 2.4) : 0, size = Math.max(Math.min(one, (ht - 5) / 1.2), two);
  if (size < 9.4) return put();
  const sm = Math.max(10.5, size * .74), lines = two > one ? 2 : 1, left = ht - 8 - size * 1.2 * lines;
  return put(h("b", { style: `font-size:${size.toFixed(1)}px${lines > 1 ? ";white-space:normal;word-break:break-all" : ""}` }, x.name),
    left > sm * 1.1 && inner > sm * 3.5 && v !== null ? h("span", { style: `font-size:${sm.toFixed(1)}px` }, signed(v, 2)) : null,
    left > sm * 2.9 && w > 62 && ht > 74 ? h("em", { style: `font-size:${Math.min(15, Math.max(11, size * .5)).toFixed(1)}px` }, won(x.cap)) : null);
}
const head = (text, v, rect, cls, act) => h("button." + cls, { type: "button", tabindex: act ? null : -1, title: text, onclick: act || null, style: `left:${rect[0] + 3}px;top:${rect[1]}px;width:${rect[2] - 5}px` }, h("b", null, text), rect[2] > textW(text) * 12 + 62 ? h("span" + (tone(v) ? "." + tone(v) : ""), null, signed(v, 2)) : null);
function cells(list, [l, t, w, ht]) {
  if (w < 3 || ht < 3) return [];
  const sorted = [...list].sort(byCap), total = sorted.reduce((a, x) => a + x.cap, 0), px = w * ht / total;
  let n = sorted.findIndex(x => x.cap * px < 64); if (n < 0) n = sorted.length;      // 너무 작아 보이지 않는 종목은 '외 N'으로 묶는다
  const rest = sorted.slice(n), items = rest.length > 1 ? [...sorted.slice(0, n), { rest: true, list: rest, cap: rest.reduce((a, x) => a + x.cap, 0), r: group(rest) }].sort(byCap) : sorted;
  return squares(items.map(x => x.cap), w, ht).map(([a, b, c, d], i) => tile(items[i], [l + a, t + b, c, d]));
}
function draw(map) {
  const W = map.clientWidth, H = map.clientHeight; if (!W || !H) return;
  shown = [];
  const list = S.sec === null ? pool() : pool().filter(x => x.sec === S.sec), out = [];
  if (!list.length) return map.replaceChildren(h("p.sub", { style: "padding:20px" }, "이 시장에는 이 업종의 종목이 없습니다."));
  const subs = (items, rect) => {
    const g = split(items, "sub"), names = X.sectors[items[0].sec].subs, [l, t] = rect;
    squares(g.map(x => x.cap), rect[2], rect[3]).forEach(([a, b, w, ht], i) => {
      const big = S.sec !== null, top = g.length > 1 || big ? (big ? 21 : w > 44 && ht > 46 ? 15 : 0) : 0, box = [l + a, t + b, w, ht];
      if (top) out.push(head(names[g[i].k], g[i].r, box, big ? "hsec.still" : "hsub"));
      out.push(...cells(g[i].list, [box[0] + 1, box[1] + top, w - 2, ht - top - 1]));
    });
  };
  if (S.sec !== null) subs(list, [0, 0, W, H]);
  else {
    const g = split(list, "sec");
    squares(g.map(x => x.cap), W, H).forEach(([a, b, w, ht], i) => {
      const top = ht > 40 && w > 30 ? 20 : 0;
      out.push(h("i.secbox", { style: `left:${a + 1.5}px;top:${b + 1.5}px;width:${w - 3}px;height:${ht - 3}px` }));
      if (top) out.push(head(X.sectors[g[i].k].name, g[i].r, [a + 1, b + 2, w - 2], "hsec", () => go(g[i].k)));
      subs(g[i].list, [a + 3, b + top + 2, w - 6, ht - top - 5]);
    });
  }
  map.replaceChildren(...out);
}
function tell(x) {
  if (x.rest) return [`작은 종목 ${x.list.length}개`, `합쳐서 ${won(x.cap)}, ${signed(x.r, 2)}`, x.list.slice(0, 4).map(a => a.name).join(", ") + " 등"];
  const v = rate(x), m = whole();
  return [x.name, `${x.sector} · ${x.part}`, v === null ? `${period().name} 수익률 없음(상장한 지 얼마 안 됨)` : `${period().name} ${signed(v, 2)} (시장보다 ${pp(v - m)})`, `시가총액 ${won(x.cap)}원 · ${x.close.toLocaleString("ko-KR")}원`];
}

// ---------- 오른쪽 판 ----------
const bar = (v, max) => h("div.dv", null, h("i", { style: `width:${Math.min(Math.abs(v || 0) / max, 1) * 50}%;${v < 0 ? "right" : "left"}:50%;background:var(--${v < 0 ? "down" : "up"})` }));
const upShare = list => { const ok = list.filter(x => rate(x) !== null); return [ok.filter(x => rate(x) > 0).length, ok.length]; };
function side(box) {
  const m = whole(), kids = [], list = pool();
  if (S.code) {
    const x = FIRM.get(S.code), has = ((D.stocks && D.stocks.items) || []).some(a => a.code === x.code), e = lastEvent(x.code);
    kids.push(h("div.bar", { style: "flex-wrap:nowrap" }, h("div.who", null, badge(x.name, x.sec), h("span", null, h("b", null, x.name), h("span.sub", null, `${x.sector} · ${x.part}`))), h("button.tag", { type: "button", "aria-label": "종목 닫기", onclick: () => pick(null) }, "닫기 ✕")),
      h("div.mega", { style: "margin-top:12px" }, move("span", rate(x), 2)), h("div.sub", null, `${period().name} · 시장보다 ${pp(rate(x) === null ? null : rate(x) - m) || "비교 안 함"}`),
      h("div.strip", null, X.periods.map((p, i) => h("div", null, h("span", null, p.name), x.r[i] === null ? h("b", null, "없음") : h("b." + (tone(x.r[i]) || "flat"), { style: "font-size:14px" }, signed(x.r[i]))))),
      h("div.line", null, h("span", null, "종가"), h("b", null, x.close.toLocaleString("ko-KR") + "원")), h("div.line", null, h("span", null, "시가총액"), h("b", null, won(x.cap) + "원")),
      e ? h("div.line", null, h("span", null, `${e.quarter} 실적`), h("b", null, e.y.day1 === null ? "반응 집계 전" : ["다음 거래일 ", colored(pp(e.y.day1), e.y.day1)])) : null,
      e ? h("a.cta", { href: "#industry/earn/" + x.code }, "실적 반응 보기") : null, has ? h("a.more", { href: "#stock/" + x.code, style: "text-align:center;text-decoration:none;color:var(--ink)" }, "가치평가 보기") : null, h("h3", null, "업종 강약"));
  }
  if (S.sec === null) {
    const g = split(list, "sec").filter(x => x.r !== null).sort((a, b) => b.r - a.r), max = Math.max(.005, ...g.map(x => Math.abs(x.r - m)));
    if (!S.code) kids.push(h("h2", null, "업종 강약", h("span.sub", null, `${period().name}, 시장보다`)));
    kids.push(...g.map(x => { const [u, n] = upShare(x.list), d = x.r - m; return h("button.srow", { type: "button", onclick: () => go(x.k) },
      h("span.nm", null, h("b", null, X.sectors[x.k].name), h("span.sub", null, `${n}곳 중 ${u}곳 오름`)), spark(X.sectors[x.k].line, { w: 46, h: 24, color: `var(--${x.r < 0 ? "down" : "up"})`, area: false }), bar(d, max), h("span.v", null, colored(pp(d), Math.abs(d) < .0005 ? 0 : d, "b"), h("span.sub", null, signed(x.r, 1)))); }),
      h("p.sub", null, "가운데 막대와 굵은 숫자는 시장 전체보다 얼마나 더 올랐는지입니다. 작은 선은 최근 60거래일이고 코스피와 코스닥을 합친 값입니다."));
  } else {
    const mine = list.filter(x => x.sec === S.sec), r = group(mine), [u, n] = upShare(mine), subs = split(mine, "sub"), ranked = mine.filter(x => rate(x) !== null).sort(byCap), names = X.sectors[S.sec].subs;
    if (!S.code) kids.push(h("h2", null, X.sectors[S.sec].name, h("span.sub", null, `${mine.length}개 종목`)), h("div.mega", null, move("span", r, 2)), h("div.sub", null, `${period().name} · 시장보다 ${r === null ? "" : pp(r - m)} · ${n}곳 중 ${u}곳 오름`), h("div", { style: "margin:12px 0 4px" }, spark(X.sectors[S.sec].line, { w: 284, h: 74, color: `var(--${r < 0 ? "down" : "up"})` })), h("div.bar.sub", null, h("span", null, "60거래일 전"), h("span", null, X.day)));
    if (subs.length > 1) kids.push(h("h3", null, "세부 업종"), ...subs.map(x => h("div.line", { style: "padding:6px 0" }, h("b", { style: "font-weight:600" }, names[x.k]), h("span", null, h("span.sub", null, won(x.cap) + "  "), colored(signed(x.r, 2), x.r, "b")))));
    kids.push(h("h3", null, "시가총액이 큰 종목"), ...ranked.slice(0, 40).map(x => h("button.srow.co", { type: "button", "aria-pressed": String(x.code === S.code), onclick: () => pick(x.code) }, h("span.nm", null, h("b", null, x.name)), h("span.sub", null, won(x.cap)), h("span.v", null, colored(signed(rate(x), 2), rate(x), "b")))));
  }
  box.replaceChildren(...kids.filter(Boolean), h("footer", null,
    h("div", null, X.sample ? "출처: 가짜 데이터" : "출처: 금융위원회 주식시세정보(공공데이터포털), 업종 이름은 KIND와 직접 나눈 목록"), h("div", null, `기준일 ${X.day} 종가. 보통주만 싣고 우선주, 스팩, 코넥스는 뺐습니다. 배당은 들어 있지 않습니다.`),
    h("div", null, "시장과 업종 수익률은 지금 상장된 종목의 시가총액으로 직접 가중한 값이라 거래소 지수와 조금 다를 수 있습니다."), X.other ? h("div", null, `업종을 정하지 못한 종목 ${X.other}개는 '기타'에 모았습니다.`) : null));
}

let ui = null;
function update() {
  const arg = S.code || (S.sec === null ? null : encodeURIComponent(X.sectors[S.sec].name)), now = ["industry", "heat", arg].filter(Boolean).join("/");
  if (location.hash.slice(1) !== now) history.replaceState(null, "", "#" + now);
  const m = whole(), g = split(pool(), "sec").filter(x => x.r !== null && X.sectors[x.k].name !== "기타").sort((a, b) => b.r - a.r), best = g[0], worst = g[g.length - 1], name = x => X.sectors[x.k].name;
  ui.h1.textContent = `${period().key === "y" ? "올해" : period().name + " 동안"} 가장 강한 업종은 ${name(best)}(${signed(best.r, 1)}), 가장 약한 업종은 ${name(worst)}(${signed(worst.r, 1)})입니다`;
  ui.mk.replaceChildren(...Object.entries(MK).map(([k, n]) => h("button", { type: "button", "aria-pressed": String(k === S.mk), onclick: () => { S.mk = k; update(); } }, n + " ", colored(signed(X.market[k][S.k] === null ? null : X.market[k][S.k] / 1e4, 2), X.market[k][S.k]))));
  ui.path.replaceChildren(...(S.sec === null ? [] : [h("button", { type: "button", onclick: () => go(null) }, "‹ 전체 업종"), h("b", null, X.sectors[S.sec].name)])); ui.path.hidden = S.sec === null;
  ui.key.replaceChildren(h("span", null, `−${full() * 100}%`), h("i", { style: `background:linear-gradient(90deg,${[-1, -.5, 0, .5, 1].map(t => mix(t * full())).join(",")})` }), h("span", null, `+${full() * 100}%`));
  side(ui.side); draw(ui.map);
}
function go(k) { S.sec = k; S.code = null; ui.side.scrollTop = 0; update(); }
function pick(code) { S.code = code; ui.side.scrollTop = 0; update(); }

function heat(arg) {
  let key; try { key = decodeURIComponent(arg || ""); } catch { key = ""; }
  const at = X.sectors.findIndex(x => x.name === key);
  S.code = FIRM.has(key) ? key : null; S.sec = at >= 0 ? at : null;
  if (S.code && S.mk !== "all") S.mk = "all";
  view.className = "heatpage";
  const [line, note] = title("", ["넓이는 시가총액이고, 색은 오르고 내린 폭입니다. 빨강이 진할수록 많이 올랐고 파랑이 진할수록 많이 내렸습니다.", "업종 이름을 누르면 그 업종 안으로 들어가고, 종목을 누르면 오른쪽에 자세한 값이 나옵니다. 작은 종목은 '외 몇'으로 묶었습니다."]);
  ui = { h1: line.querySelector("h1"), mk: h("div.seg", { role: "group", "aria-label": "시장" }), path: h("div.crumb"), key: h("div.hkey", { "aria-hidden": "true" }), map: h("div.heatmapbox", { role: "img", "aria-label": "업종 네모 지도. 같은 숫자가 옆 목록에 있습니다" }), side: h("aside.card.scrolls", { id: "right" }) };
  const over = e => { const c = e.target.closest("[data-i]"); return c ? shown[c.dataset.i] : null; };
  ui.map.addEventListener("pointermove", e => {
    const x = e.pointerType === "touch" ? null : over(e); tip.hidden = !x; if (!x) return;
    const [a, ...b] = tell(x); tip.replaceChildren(h("b", null, a), ...b.map(t => h("div", null, t)));
    tip.style.left = Math.min(e.clientX + 14, innerWidth - tip.offsetWidth - 8) + "px"; tip.style.top = Math.min(e.clientY + 14, innerHeight - tip.offsetHeight - 8) + "px";
  });
  ui.map.addEventListener("pointerleave", () => { tip.hidden = true; });
  ui.map.addEventListener("click", e => { const x = over(e); if (!x) return; tip.hidden = true; x.rest ? S.sec === null && go(x.list[0].sec) : pick(S.code === x.code ? null : x.code); });
  view.replaceChildren(h("div.heathead", null, subnav("heat"), h("div.grow", null, line, note), ui.mk, seg(X.periods.map((p, i) => [String(i), p.name]), String(S.k), k => { S.k = +k; update(); }, "기간")),
    h("main", null, h("div.bar", { style: "flex-wrap:nowrap" }, ui.path, X.note ? h("span.tag.on", null, "주가를 새로 받지 못해 지난 자료입니다") : null, h("span.sub.from", null, `${X.day} 종가 기준`), ui.key), ui.map), ui.side);
  update();
  const mine = ui; new ResizeObserver(() => requestAnimationFrame(() => mine.map.isConnected && draw(mine.map))).observe(ui.map);
  if (document.fonts) document.fonts.ready.then(() => { width.clear(); if (mine.map.isConnected) draw(mine.map); });
}
const heatTargets = () => [...X.sectors.map(x => ({ name: x.name, sub: "업종", go: "industry/heat/" + encodeURIComponent(x.name), pic: h("span.logo.s", { style: "background:#7a2a3b" }, "업") })),
  ...ALL.map(x => ({ name: x.name, sub: x.code, go: "industry/heat/" + x.code, get pic() { return badge(x.name, x.sec, "s"); } }))];
return { heat, heatTargets, FIRM };
})();
const colored = (t, v, tag = "span") => h(tag + (tone(v) ? "." + tone(v) : ""), null, t);
