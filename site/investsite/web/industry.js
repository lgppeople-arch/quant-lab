// ---------------------------------------------------------------- 산업: 수출 지도(지구본과 한국 지도)
const { industry, industryTargets } = (() => {
const X = D.industry || { error: "산업 자료가 없는 화면입니다." };
if (!X.months) return { industryTargets: () => [], industry: () => view.replaceChildren(h("div.soonbox", null, h("h1", null, "수출 지도를 아직 볼 수 없습니다"), h("p.sub", null, X.error))) };

const BLUE = "#9db8ff", GOLD = "#ffbe55", LOST = "#5b6785", SEOUL = [126.98, 37.57], HOME = [-158, -40];
const FONT = '"Pretendard Variable",Pretendard,"Apple SD Gothic Neo","Noto Sans KR",sans-serif';
const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
const clamp = (v, a, b) => Math.max(a, Math.min(b, v)), rad = Math.PI / 180;

// ---------- 자료 ----------
const itemName = {}, itemInd = {}, indItems = {}, indName = {}, nation = {}, nationAt = {};
for (const x of X.industries) { indName[x.id] = x.name; indItems[x.id] = x.items.map(([c, n]) => (itemName[c] = n, itemInd[c] = x.id, c)); }
for (const [c, n, lon, lat] of X.countries) { nation[c] = n; nationAt[c] = [lon, lat]; }
const ALL = Object.keys(itemName), EX = ALL.filter(c => itemInd[c] !== "semi"), last = X.months.length - 1;
const S = { view: "world", sel: "all", country: null, region: null, m: last, sort: "amount" };
const itemsOf = k => k === "all" ? ALL : k === "ex" ? EX : indItems[k] || [k];
const nameOf = k => k === "all" ? "전체" : k === "ex" ? "반도체 제외" : indName[k] || itemName[k];
const world = () => S.view === "world", place = () => world() ? S.country : S.region, book = () => world() ? X.country : X.sgg;
const placeName = k => world() ? nation[k] || k : X.regionLabels[k] || k;
const add = lines => { const t = Array(last + 1).fill(0); for (const l of lines) if (l) l.forEach((v, i) => { t[i] += v; }); return t; };
const series = (k, p = place()) => add(itemsOf(k).map(c => p ? (book()[c] || {})[p] : X.world[c]));
const byPlace = k => {
  const out = {};
  for (const c of itemsOf(k)) for (const [p, l] of Object.entries(book()[c] || {})) (out[p] = out[p] || []).push(l);
  return Object.entries(out).map(([p, ls]) => { const line = add(ls); return { k: p, line, cur: line[S.m], prev: line[S.m - 12] }; }).filter(o => o.cur || o.prev);
};
// 자료의 단위는 천 달러, 화면은 억 달러
const eok = v => { const x = v / 1e5, a = Math.abs(x), d = a < 100 ? 2 : 1; return !x ? "0" : a < .005 ? "0.01 미만" : x.toLocaleString("ko-KR", { minimumFractionDigits: d, maximumFractionDigits: d }); };
const yoy = (c, p) => !p ? (c ? "신규" : "-") : c / p > 10.99 ? "999%↑" : (c >= p ? "+" : "−") + Math.abs((c / p - 1) * 100).toFixed(Math.abs(c / p - 1) < 1 ? 1 : 0) + "%";
const plusEok = d => (d > 0 ? "+" : d < 0 ? "−" : "") + eok(Math.abs(d));
const colored = (t, d, tag = "span") => h(tag + (tone(d) ? "." + tone(d) : ""), null, t);
const mon = i => { const [y, m] = X.months[i].split("-"); return { y, m: +m }; };
const rand = n => { const x = Math.sin(n * 127.1 + 3.7) * 43758.5453; return x - Math.floor(x); };

// ---------- 양옆 판 ----------
// 금색: 최근 12개월, 파랑: 그 전 12개월. 모양을 보는 작은 선이라 바닥은 0이 아니다
function duo(line, w, H, big) {
  const now = line.slice(S.m - 11, S.m + 1), old = line.slice(Math.max(0, S.m - 23), S.m - 11), all = [...now, ...old], hi = Math.max(...all, 1), lo = Math.min(...all), base = big ? lo * .72 : lo, e = big ? 6 : 4, id = "g" + ++gid;
  const at = (a, off) => a.map((v, i) => [e + (i + off) / 11 * (w - 2 * e), H - e - (v - base) / (hi - base || 1) * (H - 2 * e)]), d = p => p.map(([x, y], i) => `${i ? "L" : "M"}${x.toFixed(1)} ${y.toFixed(1)}`).join("");
  const p = at(now, 0), end = p[p.length - 1];
  return s("svg", { class: "spark", width: big ? "100%" : w, height: H, viewBox: `0 0 ${w} ${H}`, style: "--c:var(--gold)", "aria-hidden": "true" },
    s("defs", null, s("linearGradient", { id, x1: 0, x2: 0, y1: 0, y2: 1 }, s("stop", { offset: 0, "stop-color": "#e6a53c", "stop-opacity": big ? .5 : .3 }), s("stop", { offset: 1, "stop-color": "#e6a53c", "stop-opacity": 0 }))),
    s("path", { d: d(p) + `L${end[0]} ${H}L${e} ${H}Z`, fill: `url(#${id})` }),
    old.length > 1 ? s("path", { d: d(at(old, 12 - old.length)), fill: "none", stroke: "#6d8ff0", "stroke-width": big ? 1.6 : 1.1, "stroke-opacity": .85 }) : null,
    s("path", { class: "l", d: d(p), fill: "none", stroke: "#ffc163", "stroke-width": big ? 2.2 : 1.6, "stroke-linejoin": "round" }),
    s("circle", { cx: end[0], cy: end[1], r: big ? 7 : 4.5, fill: "#ffb84a", "fill-opacity": .3 }), s("circle", { cx: end[0], cy: end[1], r: big ? 3.4 : 2.2, fill: "#ffd894" }));
}
const xrow = (name, line, on, act, cls = "") => h("button.xrow" + cls, { type: "button", "aria-pressed": String(on), title: name, onclick: act },
  h("span.nm", null, name), cls ? null : duo(line, 42, 20), h("b", null, eok(line[S.m])), colored(yoy(line[S.m], line[S.m - 12]), line[S.m] - line[S.m - 12]));
function drawLeft(box) {
  const line = series(S.sel), c = line[S.m], p = line[S.m - 12], { y, m } = mon(S.m), base = S.sel === "ex" ? "ex" : "all", open = itemInd[S.sel] || S.sel;
  const what = [place() && placeName(place()), S.sel === "all" ? "주요 품목 합계" : nameOf(S.sel)].filter(Boolean).join(" · ");
  const rows = [xrow(nameOf(base), series(base), S.sel === base, () => pick(base))];
  for (const x of X.industries) {
    if (base === "ex" && x.id === "semi") continue;
    rows.push(xrow(x.name, series(x.id), S.sel === x.id, () => pick(x.id)));
    if (open === x.id) for (const it of indItems[x.id]) rows.push(xrow(itemName[it], series(it), S.sel === it, () => pick(it), ".item"));
  }
  const top = box.scrollTop, a = mon(S.m - 11);
  box.replaceChildren(h("div.xmonth", null, h("span", null, `${m}월`), h("div", null, h("div", null, `${y}년`), h("div", null, what))),
    h("div.xsum", null, h("b", null, eok(c)), h("span.sub", null, "억 달러"), colored(yoy(c, p), c - p, "strong")), duo(line, 250, 74, true),
    h("div.legend.xspan", null, h("span", null, `${a.y}.${a.m}`), h("span", null, h("i", { style: "background:#ffc163" }), "12개월"), h("span", null, h("i", { style: "background:#6d8ff0" }), "그 전 12개월"), h("span", null, `${y}.${m}`)),
    seg([["all", "전체"], ["ex", "반도체 제외"]], base, k => pick(k, true), "품목 범위"),
    h("div.xhead", null, h("span", null, "업종"), h("span"), h("span", null, "수출액"), h("span", null, "전년비")), ...rows,
    h("footer", null, h("div", null, `출처: ${X.source}, ${X.months[last]}까지, ${X.madeOn} 받음`),
      h("div", null, `고른 품목 ${ALL.length}개를 더한 값이라 우리나라 전체 수출액이 아닙니다. ${mon(last).m}월은 목록의 나라를 더하면 ${pct(X.share.country)}, 지역을 더하면 ${pct(X.share.sgg)}입니다. 지역은 만든 공장의 주소 기준입니다.`),
      h("div", null, "지도: Natural Earth, NASA, 통계청 SGIS, vuski/admdongkor(CC BY 4.0)")));
  box.scrollTop = top;
}
function drawRight(box) {
  const list = byPlace(S.sel), its = itemsOf(S.sel), total = series(S.sel, null)[S.m], key = { amount: o => -o.cur, up: o => o.prev - o.cur, down: o => o.cur - o.prev }[S.sort];
  list.sort((a, b) => key(a) - key(b));
  const lead = k => its.length < 2 ? "" : itemName[its.reduce((a, b) => ((book()[b] || {})[k] || [])[S.m] > (((book()[a] || {})[k] || [])[S.m] || 0) ? b : a)];
  const two = (name, sub, line, a, b, c, d, on, act) => h("button.xtwo", { type: "button", "aria-pressed": String(on), title: sub ? `${name} · ${sub}` : name, onclick: act },
    h("span.nm", null, h("b", null, name), h("span.sub", null, sub)), duo(line, 50, 30), h("span.v", null, a, h("span.sub", null, b)), h("span.v", null, c, h("span.sub", null, d)));
  const rows = list.slice(0, 30).map(o => two(placeName(o.k), lead(o.k), o.line, h("b", null, eok(o.cur)), total ? pct(o.cur / total) : "", colored(yoy(o.cur, o.prev), o.cur - o.prev, "b"), plusEok(o.cur - o.prev), place() === o.k, () => { goPlace(o.k); update(); }));
  const rest = total - list.reduce((t, o) => t + o.cur, 0);
  const moved = itemsOf(S.sel === "ex" ? "ex" : "all").map(c => { const line = series(c); return { c, line, d: line[S.m] - line[S.m - 12] }; }).filter(o => o.d).sort((a, b) => b.d - a.d);
  const big = [...moved.filter(o => o.d > 0).slice(0, 5), ...moved.filter(o => o.d < 0).slice(-3).reverse()], top = box.scrollTop;
  box.replaceChildren(h("div.bar", null, h("h2", { style: "margin:0" }, world() ? "나라" : "지역"), seg([["amount", "금액순"], ["up", "늘어난 순"], ["down", "줄어든 순"]], S.sort, k => { S.sort = k; box.scrollTop = 0; drawRight(box); }, "정렬")),
    h("div.xhead.r", null, h("span", null, "이끈 품목"), h("span"), h("span", null, "수출액, 비중"), h("span", null, "전년비, 증감")), ...rows,
    ...(rows.length ? [] : [h("p.sub", null, "이 품목은 자료가 없습니다.")]),
    ...(rest > total * .0005 ? [h("p.sub", { style: "padding:4px 8px" }, `${world() ? "목록에 없는 나라" : "지역을 알 수 없는 금액"} ${eok(rest)}억 달러`)] : []),
    h("div.xhead.m", null, h("b", null, "크게 달라진 품목"), h("span"), h("span", null, "증감"), h("span", null, "전년비")),
    ...big.map(o => h("button.xrow", { type: "button", "aria-pressed": String(S.sel === o.c), title: itemName[o.c], onclick: () => pick(o.c) }, h("span.nm", null, itemName[o.c]), duo(o.line, 46, 22), colored(plusEok(o.d), o.d), colored(yoy(o.line[S.m], o.line[S.m - 12]), o.d))));
  box.scrollTop = top;
}
function drawMonths(box) {
  const line = series(S.sel), hi = Math.max(...line.slice(last - 11), ...line.slice(last - 23, last - 11), 1), px = v => (v / hi * 62).toFixed(1);
  box.replaceChildren(...Array.from({ length: 12 }, (_, k) => {
    const i = last - 11 + k, c = line[i], p = line[i - 12], { y, m } = mon(i);
    return hint(h("button", { type: "button", "aria-pressed": String(S.m === i), "aria-label": `${y}년 ${m}월 ${eok(c)}억 달러 ${yoy(c, p)}`, onclick: () => { S.m = i; update(); } },
      h("i", { style: `height:${px(Math.abs(c - p))}px;background:${c >= p ? "linear-gradient(#e2a144,#a87428)" : "#3a4259"}` }), h("i", { style: `height:${px(Math.min(c, p))}px;background:linear-gradient(#6a86d6,#44599c)` }),
      h("span", null, m === 1 || !k ? `${y.slice(2)}.${m}` : m + "월")), () => [`${y}년 ${m}월`, `${eok(c)}억 달러 (${yoy(c, p)})`, `작년 같은 달 ${eok(p)}억 달러`]);
  }));
}

// ---------- 지도 공통 ----------
let ui = null, W = 0, H = 0, Q = 1, box = { x: 0, y: 0, w: 1, h: 1 }, rot = [...HOME], zoom = 1, hits = [], dirty = true, unit = 1;
const UNITS = [1, 2, 5].flatMap(a => [1, 10, 100, 1e3, 1e4, 1e5, 1e6].map(b => a * b)).sort((a, b) => a - b);   // 천 달러
const unitFor = (v, dots) => UNITS.find(u => v / u <= dots) || UNITS[UNITS.length - 1];
const unitText = u => u >= 1e5 ? (u / 1e5).toLocaleString() + "억 달러" : u >= 10 ? (u / 10).toLocaleString() + "만 달러" : (u * 1000).toLocaleString() + " 달러";
const split = o => { const b = Math.min(o.cur, o.prev), n = v => v > 0 ? Math.max(1, Math.round(v / unit)) : 0; return [n(b), n(o.cur - b), n(o.prev - b)]; };
const shuffled = n => { const a = Array.from({ length: n }, (_, i) => i); for (let i = n - 1; i > 0; i--) { const j = Math.floor(rand(i) * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; } return a; };   // 색을 고루 섞되 개수는 그대로
const canvas = (w, h2) => { const c = document.createElement("canvas"); c.width = Math.max(1, Math.round(w)); c.height = Math.max(1, Math.round(h2)); return c; };
const pen = c => { const g = c.getContext("2d"); g.setTransform(Q, 0, 0, Q, 0, 0); g.clearRect(0, 0, W, H); return g; };
const overlap = (a, b, gap) => a[0] < b[0] + b[2] + gap && b[0] < a[0] + a[2] + gap && a[1] < b[1] + b[3] + gap && b[1] < a[1] + a[3] + gap;
// 이름표. 둘레의 여러 자리 가운데 가깝고, 다른 점 뭉치를 덜 가리고, 잇는 선이 덜 엉키는 곳을 고른다
const cross = (a, b, c, d) => { const t = (p, q, r) => Math.sign((q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])); return t(a, b, c) !== t(a, b, d) && t(c, d, a) !== t(c, d, b); };
const through = (a, b, [x, y, w, hh]) => cross(a, b, [x, y], [x + w, y + hh]) || cross(a, b, [x + w, y], [x, y + hh]);
const covered = ([ax, ay, aw, ah], [bx, by, bw, bh]) => Math.max(0, Math.min(ax + aw, bx + bw) - Math.max(ax, bx)) * Math.max(0, Math.min(ay + ah, by + bh) - Math.max(ay, by)) / (bw * bh);
function label(g, o, x, y, rx, ry, { tags, solids, lines, own, boxed, far, limit }) {
  const n = placeName(o.k), a = eok(o.cur) + " ", r = yoy(o.cur, o.prev);
  g.font = `600 13px ${FONT}`; const w1 = g.measureText(n).width; g.font = `500 12.5px ${FONT}`; const wa = g.measureText(a).width, pad = boxed ? 8 : 2, w = Math.max(w1, wa + g.measureText(r).width) + pad * 2, hh = boxed ? 39 : 33;
  let best = null;
  for (const gap of [0, 14, 30, 50, 74, 102, 136, 175]) {
    if (gap > far || (best && best.cost < gap)) break;
    for (let q = 0; q < 24; q++) {
      const c = Math.cos(q * Math.PI / 12), e = Math.sin(q * Math.PI / 12), bx = x + c * (rx + 5 + gap + w / 2) - w / 2, by = y + e * (ry + 5 + gap + hh / 2) - hh / 2, me = [bx, by, w, hh];
      if (bx < box.x + 2 || by < box.y + 2 || bx + w > box.x + box.w - 2 || by + hh > box.y + box.h - 2 || tags.some(t => overlap(me, t, 3))) continue;
      const end = [clamp(x, bx, bx + w), clamp(y, by, by + hh)], line = gap > 5 ? [[x, y], end] : null; let cost = gap + 7 * Math.abs(e);
      for (const t of solids) { if (t === own) continue; const f = covered(me, t); if (f) cost += 26 + 80 * f; if (line && through(...line, t)) cost += 22; }
      for (const l of lines) { if (line && cross(...line, ...l)) cost += 60; if (through(...l, me)) cost += 45; }
      if (line) for (const t of tags) if (through(...line, t)) cost += 90;
      if (cost < limit && (!best || cost < best.cost)) best = { cost, me, line, right: !boxed && c < -.3 };
    }
  }
  if (!best) return;
  const [bx, by] = best.me; tags.push(best.me);
  if (best.line) { lines.push(best.line); g.beginPath(); g.moveTo(x, y); g.lineTo(...best.line[1]); g.strokeStyle = "rgba(5,7,14,.8)"; g.lineWidth = 3.4; g.stroke(); g.strokeStyle = "rgba(226,234,255,.92)"; g.lineWidth = 1.2; g.stroke(); g.fillStyle = "#fff"; g.beginPath(); g.arc(x, y, 2.6, 0, 7); g.fill(); }      // 떨어진 이름표는 어디 것인지 흰 점과 선으로 잇는다
  const on = place() === o.k;
  if (boxed) { g.fillStyle = "rgba(13,16,24,.82)"; g.strokeStyle = on ? "#ffcf7d" : "rgba(255,255,255,.10)"; g.lineWidth = 1; g.beginPath(); g.roundRect(bx, by, w, hh, 8); g.fill(); g.stroke(); }
  const right = best.right, tx = right ? bx + w - pad : bx + pad, t1 = by + hh / 2 - 8, t2 = by + hh / 2 + 8;
  g.textBaseline = "middle"; g.lineJoin = "round";
  const put = (t, px, py, f, c, al) => { g.font = f; g.textAlign = al; if (!boxed) { g.strokeStyle = "rgba(5,7,14,.85)"; g.lineWidth = 3.5; g.strokeText(t, px, py); } g.fillStyle = c; g.fillText(t, px, py); };
  put(n, tx, t1, `600 13px ${FONT}`, on ? "#ffdf9e" : "#f3f5fa", right ? "right" : "left");
  const x2 = right ? bx + w - pad  : tx, f = `500 12.5px ${FONT}`; g.font = f; const wr = g.measureText(r).width, sx = right ? x2 - wr - wa : tx;
  put(a, sx, t2, f, "#d5dbe8", "left"); put(r, sx + wa, t2, f, o.cur > o.prev ? css("--up") : o.cur < o.prev ? css("--down") : "#a0a8b8", "left");
  hits.push({ o, box: best.me });
}
const reserved = () => ui.hold.map(e => { const r = e.getBoundingClientRect(), v = ui.fx.getBoundingClientRect(); return [r.left - v.left, r.top - v.top, r.width, r.height]; }).filter(r => r[2]);

// ---------- 지구본 바닥(WebGL) ----------
const FRAG = `precision highp float;uniform sampler2D earth,land;uniform vec2 c;uniform float R,lam,del,H,px;
void main(){vec2 p=(vec2(gl_FragCoord.x,H-gl_FragCoord.y)-c)/R;p.y=-p.y;float r=length(p),side=clamp(.5-.62*p.x+.16*p.y,0.,1.);vec3 col=vec3(0.);float a=0.;
float ring=pow(side,1.7);
if(r>=1.){float d=r-1.;float g=exp(-d*34.)*.95+exp(-d*9.)*.42+exp(-d*3.4)*.12;col=mix(vec3(.10,.24,.80),vec3(.38,.60,1.),exp(-d*30.))*g*(.10+1.25*ring);a=max(col.r,max(col.g,col.b));}
else{float z=sqrt(1.-r*r),f=z*cos(del)+p.y*sin(del),u=p.y*cos(del)-z*sin(del);float lat=asin(clamp(u,-1.,1.)),lon=atan(p.x,f)-lam;
vec2 t=vec2(fract(lon/6.2831853+.5),.5-lat/3.14159265);float relief=texture2D(earth,vec2(t.x,t.y*.4995)).r,city=texture2D(earth,vec2(t.x,.5005+t.y*.4995)).r;vec4 m=texture2D(land,t);
float lit=smoothstep(-.25,.95,dot(vec3(p,z),normalize(vec3(-.86,.10,.32))));
vec3 ground=mix(vec3(.055,.060,.082),vec3(.115,.112,.120),relief)+mix(vec3(.10,.075,.05),vec3(.92,.70,.46),pow(relief,1.15))*lit*.72;
ground+=vec3(1.,.70,.32)*pow(city,1.25)*(1.15-.45*lit)+vec3(.30,.36,.50)*m.g*.22;
vec3 sea=vec3(.012,.018,.040)+vec3(.03,.06,.15)*lit*.8+vec3(.02,.04,.10)*relief;
col=mix(sea,ground,m.r);float edge=pow(1.-z,2.6);col*=1.-.45*edge*(1.-side);
col+=vec3(.16,.36,1.)*edge*(.10+1.55*ring)+vec3(.55,.75,1.)*pow(1.-z,9.)*ring*.95;a=1.;
float aa=smoothstep(1.,1.-1.5*px/R,r);col=mix(vec3(.38,.60,1.)*(.10+1.25*ring),col,aa);}
gl_FragColor=vec4(col,a);}`;
let geo = null;
const lands = () => geo || (geo = {
  world: topojson.feature(MAPS.world, MAPS.world.objects.countries), rim: topojson.mesh(MAPS.world, MAPS.world.objects.countries, (a, b) => a !== b),
  kobj: Object.values(MAPS.korea.objects)[0], korea: topojson.feature(MAPS.korea, Object.values(MAPS.korea.objects)[0]),
});
function makeGlobe(cv) {
  const gl = cv.getContext("webgl", { premultipliedAlpha: true, antialias: false });
  if (!gl) return null;
  const sh = (t, src) => { const x = gl.createShader(t); gl.shaderSource(x, src); gl.compileShader(x); if (!gl.getShaderParameter(x, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(x)); return x; };
  const pr = gl.createProgram(); gl.attachShader(pr, sh(gl.VERTEX_SHADER, "attribute vec2 a;void main(){gl_Position=vec4(a,0.,1.);}")); gl.attachShader(pr, sh(gl.FRAGMENT_SHADER, FRAG)); gl.linkProgram(pr); gl.useProgram(pr);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW); gl.enableVertexAttribArray(0); gl.bindAttribLocation(pr, 0, "a"); gl.vertexAttribPointer(gl.getAttribLocation(pr, "a"), 2, gl.FLOAT, false, 0, 0);
  const tex = (n, src) => { gl.activeTexture(gl.TEXTURE0 + n); gl.bindTexture(gl.TEXTURE_2D, gl.createTexture()); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, src); for (const k of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, k, gl.CLAMP_TO_EDGE); for (const k of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, k, gl.LINEAR); };
  const mw = Math.min(4096, gl.getParameter(gl.MAX_TEXTURE_SIZE)), mask = canvas(mw, mw / 2), g = mask.getContext("2d"), path = d3.geoPath(d3.geoEquirectangular().scale(mw / 2 / Math.PI).translate([mw / 2, mw / 4]), g);
  g.fillStyle = "#000"; g.fillRect(0, 0, mw, mw / 2); g.fillStyle = "#f00"; g.beginPath(); path(lands().world); g.fill();
  g.globalCompositeOperation = "lighter"; g.strokeStyle = "#0f0"; g.lineWidth = 1.3; g.beginPath(); path(lands().rim); g.stroke();
  tex(0, canvas(1, 1)); tex(1, mask);
  const at = n => gl.getUniformLocation(pr, n); gl.uniform1i(at("earth"), 0); gl.uniform1i(at("land"), 1);
  const img = new Image(); img.onload = () => { if (cv.isConnected) { tex(0, img); dirty = true; } }; img.src = MAPS.earth;
  return { draw(cx, cy, R) { gl.viewport(0, 0, cv.width, cv.height); gl.uniform2f(at("c"), cx * Q, cy * Q); gl.uniform1f(at("R"), R * Q); gl.uniform1f(at("lam"), rot[0] * rad); gl.uniform1f(at("del"), rot[1] * rad); gl.uniform1f(at("H"), cv.height); gl.uniform1f(at("px"), 1); gl.drawArrays(gl.TRIANGLES, 0, 3); },
    drop() { const x = gl.getExtension("WEBGL_lose_context"); if (x) x.loseContext(); } };
}

// ---------- 지구본 위: 빛줄기, 점 뭉치, 이름표 ----------
let nodes = [], arcs = [], moving = [];
const baseR = () => Math.min(box.w * .47, box.h * .485), globeR = () => baseR() * zoom, centre = () => [box.x + box.w / 2, box.y + box.h / 2];
const vec = ([lon, lat]) => { const c = Math.cos(lat * rad); return [c * Math.cos(lon * rad), c * Math.sin(lon * rad), Math.sin(lat * rad)]; };
function turn(cx, cy, R) {      // d3 의 회전과 같은 계산. 빛줄기 점이 많아 미리 구한 벡터에 바로 곱한다
  const cl = Math.cos(rot[0] * rad), sl = Math.sin(rot[0] * rad), cd = Math.cos(rot[1] * rad), sd = Math.sin(rot[1] * rad);
  return (v, k = 1) => { const x = v[0] * cl - v[1] * sl, y = v[0] * sl + v[1] * cl; return [cx + R * k * y, cy - R * k * (v[2] * cd + x * sd), x * cd - v[2] * sd]; };
}
function prepWorld() {
  const list = byPlace(S.sel).filter(o => nationAt[o.k]).sort((a, b) => b.cur - a.cur), top = Math.max(...list.map(o => o.cur), 1);
  unit = unitFor(list.reduce((t, o) => t + Math.max(o.cur, o.prev), 0), 6500);
  nodes = list.map(o => ({ ...o, dots: split(o), v: vec(nationAt[o.k]), w: Math.sqrt(o.cur / top) }));
  for (const n of nodes) n.mix = shuffled(n.dots[0] + n.dots[1] + n.dots[2]);
  arcs = nodes.flatMap((n, i) => {
    const mid = d3.geoInterpolate(SEOUL, nationAt[n.k]), far = d3.geoDistance(SEOUL, nationAt[n.k]) / Math.PI, many = Math.max(1, Math.round(n.w * 12));
    const [ax, ay, az] = vec(SEOUL), [bx, by, bz] = n.v, cross = [ay * bz - az * by, az * bx - ax * bz, ax * by - ay * bx], len = Math.hypot(...cross) || 1;
    return Array.from({ length: many }, (_, j) => {
      const f = many > 1 ? j / (many - 1) - .5 : 0, lift = (.05 + .42 * far) * (1 + f * .75), sway = f * Math.min(.16, .05 + far * .2) * (j % 2 ? 1 : -1), pts = [];
      for (let q = 0; q <= 40; q++) { const u = q / 40, b = Math.sin(Math.PI * u), v = vec(mid(u)).map((a, z) => a + cross[z] / len * sway * b), k = Math.hypot(...v); pts.push([v[0] / k, v[1] / k, v[2] / k, 1 + lift * b]); }
      return { pts, gold: j % 3 !== 1, w: n.w, seed: rand(i * 31 + j), k: n.k };
    });
  });
}
function drawWorld() {
  let g = pen(ui.cv); const R = globeR(), [cx, cy] = centre(), at = turn(cx, cy, R), seen = p => p[2] > 0 || Math.hypot(p[0] - cx, p[1] - cy) > R;
  if (ui.globe) ui.globe.draw(cx, cy, R);
  else { const path = d3.geoPath(d3.geoOrthographic().scale(R).translate([cx, cy]).rotate(rot).clipAngle(90), g); g.fillStyle = "#0a1022"; g.beginPath(); path({ type: "Sphere" }); g.fill(); g.fillStyle = "#2b2e3a"; g.beginPath(); path(lands().world); g.fill(); }
  g.globalCompositeOperation = "lighter"; g.lineCap = "round"; moving = [];
  for (const a of arcs) {
    const on = place() ? (a.k === place() ? 1.35 : .3) : 1, p = a.pts.map(q => at(q, q[3])), line = new Path2D(); let down = false;
    for (const q of p) { if (seen(q)) { down ? line.lineTo(q[0], q[1]) : line.moveTo(q[0], q[1]); down = true; } else down = false; }
    g.strokeStyle = a.gold ? "#f0a848" : "#c9d8ff";
    g.globalAlpha = Math.min(1, (.05 + .06 * a.w) * on); g.lineWidth = 3.6; g.stroke(line);
    g.globalAlpha = Math.min(1, (.2 + .34 * a.w) * on); g.lineWidth = .85; g.stroke(line);
    if (on > .5) moving.push({ p, seed: a.seed, gold: a.gold });
  }
  g = pen(ui.top);
  const dot = 1.32 * clamp(baseR() / 330, .62, 1.15) * clamp(Math.sqrt(zoom), .85, 1.6);
  const vis = nodes.map(n => { const [x, y, z] = at(n.v); return { n, x, y, z, ax: x, ay: y, r: 1.6 + Math.sqrt(n.dots[0] + n.dots[1] + n.dots[2]) * dot }; }).filter(q => q.z > .03);
  for (let k = 0; k < 30; k++) for (let i = 0; i < vis.length; i++) {      // 겹치는 뭉치를 조금씩 밀어낸다
    const a = vis[i];
    for (let j = i + 1; j < vis.length; j++) {
      const b = vis[j], dx = b.x - a.x || .1, dy = b.y - a.y || .1, d = Math.hypot(dx, dy), need = a.r + b.r + 2;
      if (d < need) { const q = (need - d) / 2 / d, wa = b.r / (a.r + b.r) * 2, wb = 2 - wa; a.x -= dx * q * wa; a.y -= dy * q * wa; b.x += dx * q * wb; b.y += dy * q * wb; }
    }
    a.x += (a.ax - a.x) * .04; a.y += (a.ay - a.y) * .04;
  }
  for (const q of vis) {
    const [b, up, lost] = q.n.dots, all = b + up + lost, dim = place() && place() !== q.n.k ? .45 : 1, body = g.createRadialGradient(q.x - q.r * .35, q.y - q.r * .35, 0, q.x, q.y, q.r + 1);
    body.addColorStop(0, "rgba(40,48,74,.88)"); body.addColorStop(1, "rgba(8,10,20,.86)"); g.fillStyle = body; g.beginPath(); g.arc(q.x, q.y, q.r + 1, 0, 7); g.fill();
    for (let i = 0; i < all; i++) {      // 공의 앞면에 고르게 찍는다. 점 하나가 정해진 금액이다
      const z = 1 - (i + .5) / all, e = Math.sqrt(1 - z * z) * q.r, a = i * 2.39996, t = q.n.mix[i];
      g.globalAlpha = dim * (.45 + .55 * z); g.fillStyle = t < b ? "#d3dfff" : up ? GOLD : LOST;
      const d = dot * (.72 + .5 * z); g.fillRect(q.x + e * Math.cos(a) - d / 2, q.y + e * Math.sin(a) - d / 2, d, d);
    }
    g.globalAlpha = 1;
    if (place() === q.n.k) { g.strokeStyle = "#ffcf7d"; g.lineWidth = 1.6; g.beginPath(); g.arc(q.x, q.y, q.r + 4, 0, 7); g.stroke(); }
    hits.push({ o: q.n, x: q.x, y: q.y, r: Math.max(q.r, 9) });
  }
  const s0 = at(vec(SEOUL));
  if (s0[2] > 0) { g.globalCompositeOperation = "lighter"; for (const [r, c] of [[34, "rgba(255,190,100,.35)"], [13, "rgba(255,240,210,.95)"]]) { const q = g.createRadialGradient(s0[0], s0[1], 0, s0[0], s0[1], r); q.addColorStop(0, c); q.addColorStop(1, "rgba(255,190,90,0)"); g.fillStyle = q; g.beginPath(); g.arc(s0[0], s0[1], r, 0, 7); g.fill(); } g.globalCompositeOperation = "source-over"; }
  const solids = vis.map(q => q.solid = [q.x - q.r * .8, q.y - q.r * .8, q.r * 1.6, q.r * 1.6]), first = nodes.slice(0, small() ? 8 : 18), tags = reserved(), lines = [];
  tags.push([s0[0] - 9, s0[1] - 9, 18, 18]);
  for (const q of vis.filter(a => first.includes(a.n) || a.n.k === place()).sort((a, b) => (b.n.k === place()) - (a.n.k === place()) || b.n.cur - a.n.cur))
    label(g, q.n, q.x, q.y, q.r * .85, q.r * .85, { tags, solids, lines, own: q.solid, boxed: true, far: 175, limit: nodes.indexOf(q.n) < 10 || q.n.k === place() ? 200 : 40 });
}
function sparkle(t) {
  const g = pen(ui.fx);
  if (!world()) return;
  g.globalCompositeOperation = "lighter";
  const [cx, cy] = centre(), R = globeR();
  for (const a of moving) for (let k = 0; k < 2; k++) {
    const u = (t / 5200 + a.seed + k * .5) % 1, f = u * 40, i = Math.min(39, Math.floor(f)), p = a.p[i], n = a.p[i + 1], x = p[0] + (n[0] - p[0]) * (f - i), y = p[1] + (n[1] - p[1]) * (f - i);
    if (p[2] <= 0 && Math.hypot(x - cx, y - cy) <= R) continue;
    const s1 = Math.sin(Math.PI * u); g.fillStyle = a.gold ? "#ffcf7d" : "#e6eeff"; g.globalAlpha = .22 * s1; g.fillRect(x - 2.2, y - 2.2, 4.4, 4.4); g.globalAlpha = .95 * s1; g.fillRect(x - .9, y - .9, 1.8, 1.8);
  }
}

// ---------- 한국 지도 ----------
const CAP = id => /^(서울|경기|인천) /.test(id), ISLE = ["인천 옹진군", "경북 울릉군"];
let kr = [], land = null;
function prepKorea() {
  const list = byPlace(S.sel), val = Object.fromEntries(list.map(o => [o.k, o])), top = Math.max(...list.map(o => Math.max(o.cur, o.prev)), 1), inset = box.w > 640, { korea, kobj } = lands();
  unit = unitFor(top, 900); kr = []; land = canvas(W * Q, H * Q);
  const c = land.getContext("2d"), set = f => ({ type: "FeatureCollection", features: korea.features.filter(f) }), id = f => f.properties.id; c.scale(Q, Q);
  const lines = (f, inner) => topojson.mesh(MAPS.korea, kobj, (a, b) => inner ? a !== b && f(id(a)) && f(id(b)) : (a === b ? f(id(a)) : f(id(a)) !== f(id(b))));
  const dots = canvas(6, 6), dg = dots.getContext("2d"); dg.fillStyle = "rgba(130,165,255,.20)"; dg.fillRect(2, 2, 1, 1); const grain = c.createPattern(dots, "repeat");
  const at = (x, y) => [box.x + box.w * x, box.y + box.h * y], frames = [];
  if (inset) frames.push([CAP, [at(.01, .37), at(.4, .985)], CAP], [() => true, [at(.39, .09), at(.9, .985)], k => !CAP(k)]);
  else frames.push([() => true, [at(.04, .13), at(.96, .985)], () => true]);
  let capBox = null;
  for (const [has, ext, owns] of frames) {
    const shape = set(f => has(id(f))), proj = d3.geoMercator().fitExtent(ext, set(f => has(id(f)) && !ISLE.includes(id(f)))), path = d3.geoPath(proj, c), draw = g => { c.beginPath(); path(g); };
    if (inset && has === CAP) capBox = d3.geoPath(proj).bounds(set(f => CAP(id(f)) && !ISLE.includes(id(f))));
    else if (capBox) {      // 수도권을 떼어 확대했다는 빛줄기
      const b = d3.geoPath(proj).bounds(set(f => CAP(id(f)) && !ISLE.includes(id(f)))), gr = c.createLinearGradient(capBox[1][0] - 60, 0, b[1][0], 0);
      gr.addColorStop(0, "rgba(70,100,190,0)"); gr.addColorStop(1, "rgba(96,130,235,.42)"); c.fillStyle = gr; c.strokeStyle = "rgba(140,170,255,.22)"; c.lineWidth = 1;
      const mx = (capBox[0][0] + capBox[1][0]) / 2; c.beginPath(); c.moveTo(mx, capBox[0][1]); c.lineTo(b[0][0], b[0][1]); c.lineTo(b[0][0], b[1][1]); c.lineTo(capBox[1][0], capBox[0][1] * .4 + capBox[1][1] * .6); c.closePath(); c.fill(); c.stroke();
    }
    const deep = inset ? 11 : 7;
    c.save(); c.shadowColor = "rgba(58,104,255,.95)"; c.shadowBlur = 34 * Q; c.shadowOffsetY = 7 * Q; c.fillStyle = "#0b1a46"; draw(shape); c.fill(); c.restore();
    for (let k = deep; k > 0; k -= 1) { c.save(); c.translate(0, k); c.fillStyle = k > deep - 2 ? "#3558b8" : "#0e1f52"; draw(shape); c.fill(); c.restore(); }
    const [[, y0], [, y1]] = path.bounds(shape), skin = c.createLinearGradient(0, y0, 0, y1); skin.addColorStop(0, "#111a34"); skin.addColorStop(1, "#0b1226");
    c.fillStyle = skin; draw(shape); c.fill(); c.fillStyle = grain; draw(shape); c.fill();
    for (const f of shape.features) {
      const k = id(f), o = val[k];
      if (!owns(k)) { draw(f); c.fillStyle = "#04060d"; c.fill(); continue; }
      if (o) { draw(f); c.fillStyle = `rgba(74,112,226,${(.13 + .3 * Math.sqrt(Math.max(o.cur, o.prev) / top)).toFixed(3)})`; c.fill(); }
      const [x, y] = path.centroid(f); kr.push({ k, o: o || { k, cur: 0, prev: 0 }, x, y, f, proj, has: !!o });
    }
    c.strokeStyle = "rgba(96,130,220,.30)"; c.lineWidth = .7; draw(lines(owns, true)); c.stroke();
    for (const s1 of kr.filter(q => q.proj === proj && q.has)) { c.strokeStyle = "rgba(140,172,255,.42)"; c.lineWidth = .9; draw(s1.f); c.stroke(); }
    c.save(); c.shadowColor = "#6f98ff"; c.shadowBlur = 9 * Q; c.strokeStyle = "rgba(150,182,255,.95)"; c.lineWidth = 1.15; c.lineJoin = "round"; draw(lines(owns, false)); c.stroke(); c.restore();
    const on = kr.find(q => q.proj === proj && q.k === S.region); if (on) { c.strokeStyle = "#ffcf7d"; c.lineWidth = 1.8; draw(on.f); c.stroke(); }
  }
  const per = inset ? 13 : 9, tall = box.h * (inset ? .3 : .24), step = Math.min(2.4, tall / (Math.max(top / unit, 1) / per));
  for (const q of kr) Object.assign(q, { dots: split(q.o), per, step, wide: inset ? 25 : 17 });
}
function drawKorea() {
  const g = pen(ui.cv), cols = kr.filter(q => q.has).sort((a, b) => a.y - b.y), placed = reserved();
  g.save(); g.beginPath(); g.rect(box.x - 6, 0, box.w + 12, H); g.clip(); g.drawImage(land, 0, 0, W, H); g.restore();      // 먼 섬이 양옆 판 뒤로 비치지 않게
  g.globalCompositeOperation = "lighter";
  for (const q of cols) { const big = Math.sqrt((q.dots[0] + q.dots[1]) / 900), r = 15 + 44 * big; g.save(); g.translate(q.x, q.y); g.scale(1, .42); const w = g.createRadialGradient(0, 0, 0, 0, 0, r); w.addColorStop(0, "rgba(150,182,255,.85)"); w.addColorStop(.35, "rgba(84,124,255,.42)"); w.addColorStop(1, "rgba(60,100,255,0)"); g.fillStyle = w; g.beginPath(); g.arc(0, 0, r, 0, 7); g.fill(); g.restore(); }
  g.globalCompositeOperation = "source-over";
  for (const q of cols) {
    const [b, up, lost] = q.dots, all = b + up + lost, w = q.wide, tall = all / q.per * q.step, dim = S.region && S.region !== q.k ? .4 : 1;
    for (let i = 0; i < all; i++) {      // 원기둥처럼 가장자리로 갈수록 촘촘하고 어둡게
      const a = rand(i * 1.7 + q.x) * Math.PI, x = Math.cos(a) * w / 2, y = (i + rand(i * 3 + q.y) * 1.4) / q.per * q.step - Math.sin(a) * 2.2;
      g.globalAlpha = dim * (.5 + .5 * Math.sin(a)); g.fillStyle = i < b ? BLUE : up ? GOLD : LOST; g.fillRect(q.x + x - .8, q.y - y - .8, 1.7, 1.7);
    }
    g.globalAlpha = dim; g.fillStyle = "#fff"; g.beginPath(); g.moveTo(q.x, q.y + 3); g.lineTo(q.x + 3, q.y + 6.5); g.lineTo(q.x, q.y + 10); g.lineTo(q.x - 3, q.y + 6.5); g.fill(); g.globalAlpha = 1;
    q.tall = tall; const bar = [q.x - w / 2, q.y - tall - 3, w, tall + 13]; hits.push({ o: q.o, box: bar }); q.bar = tall > 8 ? bar : [q.x - 4, q.y + 1, 8, 10];
  }
  const order = [...cols].sort((a, b) => (b.k === S.region) - (a.k === S.region) || b.o.cur - a.o.cur).slice(0, small() ? 9 : 18), solids = order.map(q => q.bar), lines = [];
  for (const q of order) label(g, q.o, q.x, q.y - Math.min(q.tall * .5, 60), q.wide / 2, Math.min(q.tall * .5, 60) + 5, { tags: placed, solids, lines, own: q.bar, boxed: false, far: 102, limit: order.indexOf(q) < 12 ? 200 : 60 });
}

// ---------- 진행 ----------
function prep() { if (!W) return; world() ? prepWorld() : prepKorea(); ui.unit.textContent = `점 하나 ${unitText(unit)}`; dirty = true; }
function measure() {
  if (!ui || !ui.root.isConnected) return;
  const v = ui.fx.getBoundingClientRect(), m = ui.map.getBoundingClientRect(); Q = Math.min(2, devicePixelRatio || 1); W = v.width; H = v.height;
  box = { x: m.left - v.left, y: m.top - v.top, w: Math.max(m.width, 60), h: Math.max(m.height, 60) };
  for (const c of [ui.gl, ui.cv, ui.fx, ui.top]) { c.width = Math.round(W * Q); c.height = Math.round(H * Q); }
  prep();
}
function frame(mine) {
  return t => {
    if (ui !== mine || !mine.root.isConnected) return;      // 다른 화면으로 옮겼으면 멈춘다
    if (W && dirty) { dirty = false; hits = []; pen(ui.top); world() ? drawWorld() : drawKorea(); if (still || !world()) pen(ui.fx); }
    if (W && world() && !still && !document.hidden) sparkle(t);
    requestAnimationFrame(frame(mine));
  };
}
function update() {
  const now = ["industry", S.view, S.sel, place()].filter(Boolean).join("/");
  if (location.hash.slice(1) !== now) history.replaceState(null, "", "#" + now);
  drawLeft(ui.left); drawRight(ui.right); drawMonths(ui.months);
  ui.gl.hidden = !world(); ui.zoom.hidden = !world();
  ui.picked.replaceChildren(...[S.sel !== "all" && [nameOf(S.sel), () => pick("all", true)], place() && [placeName(place()), () => { goPlace(null); update(); }]].filter(Boolean).map(([n, f]) => h("button.tag", { type: "button", "aria-label": `${n} 선택 풀기`, onclick: f }, n + " ✕")));
  prep();
}
function pick(k, keep) { S.sel = !keep && S.sel === k && k !== "ex" ? itemInd[k] || "all" : k; update(); }
function goPlace(k) {
  const key = world() ? "country" : "region"; S[key] = S[key] === k ? null : k;
  if (world() && S.country) { const [a, b] = d3.geoInterpolate(SEOUL, nationAt[k])(.5); rot = [-a, -clamp(b, -55, 55)]; }
}
const find = (x, y) => {
  for (const q of [...hits].reverse()) if (q.box ? x >= q.box[0] && x <= q.box[0] + q.box[2] && y >= q.box[1] && y <= q.box[1] + q.box[3] : Math.hypot(x - q.x, y - q.y) <= q.r) return q.o;
  if (world()) return null;
  const q = [...kr].reverse().find(a => d3.geoContains(a.f, a.proj.invert([x, y])));
  return q ? q.o : null;
};
function drive(cv) {
  const down = new Map(); let drag = null;
  const spot = e => { const r = cv.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; }, turnTo = z => { zoom = clamp(z, .7, 5); dirty = true; };
  cv.addEventListener("pointerdown", e => { const [x, y] = spot(e); down.set(e.pointerId, [x, y]); cv.setPointerCapture(e.pointerId); drag = { x, y, rot: [...rot], moved: false, gap: 0 }; });
  cv.addEventListener("pointermove", e => {
    const [x, y] = spot(e); if (down.has(e.pointerId)) down.set(e.pointerId, [x, y]);
    if (drag && world()) {
      if (down.size === 2) { const [a, b] = [...down.values()], gap = Math.hypot(a[0] - b[0], a[1] - b[1]); if (drag.gap) turnTo(zoom * gap / drag.gap); drag.gap = gap; drag.moved = true; return; }
      if (Math.hypot(x - drag.x, y - drag.y) > 4) drag.moved = true;
      if (drag.moved) { const k = 57 / globeR(); rot = [drag.rot[0] + (x - drag.x) * k, clamp(drag.rot[1] - (y - drag.y) * k, -80, 80)]; dirty = true; tip.hidden = true; return; }
    }
    const o = find(x, y); cv.style.cursor = o ? "pointer" : world() ? "grab" : ""; tip.hidden = !o;
    if (o) { tip.replaceChildren(h("b", null, placeName(o.k)), o.cur || o.prev ? h("div", null, `${eok(o.cur)}억 달러 `, colored(yoy(o.cur, o.prev), o.cur - o.prev)) : h("div", null, "이 품목 수출 없음"), h("div.sub", null, `작년 같은 달 ${eok(o.prev)}억 달러`)); tip.style.left = Math.min(e.clientX + 14, innerWidth - tip.offsetWidth - 8) + "px"; tip.style.top = Math.min(e.clientY + 14, innerHeight - tip.offsetHeight - 8) + "px"; }
  });
  const up = e => { down.delete(e.pointerId); if (e.type === "pointerup" && drag && !drag.moved) { const o = find(...spot(e)); if (o && (o.cur || o.prev)) { goPlace(o.k); update(); } } if (!down.size) drag = null; };
  cv.addEventListener("pointerup", up); cv.addEventListener("pointercancel", up); cv.addEventListener("pointerleave", () => { tip.hidden = true; });
  cv.addEventListener("wheel", e => { if (world() && !small()) { e.preventDefault(); turnTo(zoom * Math.exp(-e.deltaY * .0015)); } }, { passive: false });
  return turnTo;
}

let sizer = null;
function industry(mode, sel, spot) {
  S.view = mode === "korea" ? "korea" : "world"; S.sel = itemsOf(sel || "all").every(c => itemName[c]) ? sel || "all" : "all";
  let key; try { key = decodeURIComponent(spot || ""); } catch { key = ""; }      // 주소를 손으로 고치다 깨진 경우
  S.country = S.region = null;
  if (key && (world() ? nation[key] : X.regionLabels[key])) goPlace(key);
  if (sizer) sizer.disconnect();
  if (ui && ui.globe) ui.globe.drop();
  view.className = "industry";
  const cv = k => h("canvas." + k, { "aria-hidden": "true" }), zoomBtn = (t, n, f) => h("button", { type: "button", "aria-label": n, onclick: f }, t);
  const me = ui = { gl: cv("gl"), cv: cv("cv"), fx: cv("fx"), top: h("canvas.top", { role: "img", "aria-label": "수출 지도. 같은 숫자가 양옆 목록에 있습니다" }), left: h("aside.card.scrolls.xleft"), right: h("aside.card.scrolls.xright"), months: h("div.xmonths"), map: h("div.xmap"), picked: h("div.xpicked"), unit: h("span") };
  const turnTo = drive(me.top);
  me.zoom = h("div.xzoom", null, zoomBtn("+", "확대", () => turnTo(zoom * 1.35)), zoomBtn("−", "축소", () => turnTo(zoom / 1.35)), zoomBtn("⟲", "처음 자리", () => { rot = [...HOME]; turnTo(1); }));
  const top = h("div.xtop", null, seg([["world", "세계"], ["korea", "한국"]], S.view, k => { S.view = k; update(); }, "지도"), me.picked, X.note ? h("span.tag.on", null, X.note) : null);
  const keyBox = h("div.xkey", null, h("span", null, h("i", { style: `background:${BLUE}` }), "작년 금액"), h("span", null, h("i", { style: `background:${GOLD}` }), "늘어난 금액"), h("span", null, h("i", { style: `background:${LOST}` }), "줄어든 금액"), me.unit);
  me.hold = [top, me.zoom, keyBox];
  me.root = h("div.xstage", null, me.gl, me.cv, me.fx, me.top, h("div.xmid", null, me.map, top, me.zoom, keyBox, me.months));
  view.replaceChildren(me.root, me.left, me.right);
  try { me.globe = makeGlobe(me.gl); } catch { me.globe = null; }      // WebGL 이 없는 브라우저는 단순한 지구본으로 그린다
  update();
  sizer = new ResizeObserver(measure); sizer.observe(me.map); sizer.observe(me.fx);
  if (document.fonts) document.fonts.ready.then(() => { dirty = true; });
  requestAnimationFrame(frame(me));
}
const mark = (t, c) => h("span.logo.s", { style: `background:${c}` }, t);
const industryTargets = () => [...X.industries.map(x => ({ name: x.name, sub: "업종 수출", go: "industry/world/" + x.id, pic: mark("업", "#6b4a17") })), ...X.countries.map(([c, n]) => ({ name: n, sub: "나라별 수출", go: "industry/world/all/" + c, pic: mark("국", "#28508f") })),
  ...ALL.map(c => ({ name: itemName[c], sub: "품목 수출", go: "industry/world/" + c, pic: mark("품", "#6b4a17") })), ...Object.entries(X.regionLabels).map(([k, n]) => ({ name: n, sub: "지역별 수출", go: "industry/korea/all/" + encodeURIComponent(k), pic: mark("지", "#1f6b5c") }))];
return { industry, industryTargets };
})();
