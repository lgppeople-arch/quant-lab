"use strict";
{
const D = DATA, LC = LightweightCharts, N = D.days.length, LAST = N - 1;
const view = document.getElementById("view"), tip = document.getElementById("tip");
const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const small = () => innerWidth <= 1080;

// ---------------------------------------------------------------- 공통 도구
// h("div.cls", {속성}, 자식...) : 글자는 항상 글자로만 넣는다(HTML 로 해석하지 않음). s(...) 는 SVG 용
function make(el, props, kids) {
  for (const [k, v] of Object.entries(props || {})) {
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "style") el.style.cssText = v;
    else if (v !== null && v !== undefined && v !== false) el.setAttribute(k, v === true ? "" : v);
  }
  el.append(...kids.flat().filter(k => k !== null && k !== undefined && k !== false));
  return el;
}
function h(tag, props, ...kids) {
  const [name, ...cls] = tag.split("."), el = document.createElement(name);
  if (cls.length) el.className = cls.join(" ");
  return make(el, props, kids);
}
const s = (tag, props, ...kids) => make(document.createElementNS("http://www.w3.org/2000/svg", tag), props, kids);
const pct = (v, d = 1) => v === null || v === undefined ? "" : (v * 100).toFixed(d) + "%";
const signed = (v, d = 1) => v === null || v === undefined ? "" : (v > 0 ? "+" : "") + pct(v, d).replace(/^-(0(\.0+)?%)$/, "$1");
const tone = v => v > 0 ? "up" : v < 0 ? "down" : "";
const wpct = w => Math.round(w * 100) + "%";
const move = (tag, v, d) => h(tag + (tone(v) ? "." + tone(v) : ""), null, signed(v, d));
const table = (head, rows, attrs) => h("div.scroll", null, h("table", attrs,
  head && h("thead", null, h("tr", null, head.map(t => h("th", null, t)))), h("tbody", null, rows)));
const seg = (items, now, pick, label) => {
  const box = h("div.seg", { role: "group", "aria-label": label }, items.map(([k, t]) => h("button", { type: "button", "data-k": k, "aria-pressed": String(k === now), onclick: () => { box.mark(k); pick(k); } }, t)));
  box.mark = k => { for (const b of box.children) b.setAttribute("aria-pressed", String(b.dataset.k === k)); };
  return box;
};
function title(text, help) {
  const note = h("div.helptext", { hidden: true }, help.map(t => h("div", null, t)));
  const btn = h("button.help", { type: "button", "aria-label": "읽는 법", "aria-expanded": "false", onclick: () => {
    note.hidden = !note.hidden; btn.setAttribute("aria-expanded", String(!note.hidden));
  } }, "i");
  return [h("div.title", null, h("h1", null, text), btn), note];
}
const credit = () => h("div", null, "차트: ", h("a", { href: "https://www.tradingview.com/", target: "_blank", rel: "noopener" }, "TradingView Lightweight Charts™"), " (c) 2026 TradingView, Inc.");
const footer = () => h("footer", null,
  h("div", null, `기준일 ${D.end} 종가 · 만든 시각 ${D.madeAt}`),
  h("div", null, D.sample ? "출처: 가짜 데이터" : "출처: Yahoo Finance(가격, VIX), FRED(금리, 스프레드, 연준 자산)"), credit());
// 마우스를 올리면 뜨는 작은 설명
function hint(el, lines) {
  const at = e => { tip.style.left = Math.min(e.clientX + 14, innerWidth - tip.offsetWidth - 8) + "px"; tip.style.top = Math.min(e.clientY + 14, innerHeight - tip.offsetHeight - 8) + "px"; };
  el.addEventListener("pointerenter", e => { const [a, ...b] = lines(); tip.replaceChildren(h("b", null, a), ...b.map(t => h("div", null, t))); tip.hidden = false; at(e); });
  el.addEventListener("pointermove", at);
  el.addEventListener("pointerleave", () => { tip.hidden = true; });
  return el;
}

// ---------------------------------------------------------------- 작은 그림
let gid = 0;
// 빛나는 작은 선. limit 가 있으면 경고 기준을 점선으로 같이 그린다
function spark(values, { w = 74, h: H = 30, color = "var(--gold)", limit = null, area = true, stretch = false } = {}) {
  if (!values || values.length < 2) return h("span");
  const step = Math.max(1, Math.floor(values.length / (w * .8))), v = values.filter((_, i) => (values.length - 1 - i) % step === 0);
  let lo = Math.min(...v), hi = Math.max(...v);
  if (limit !== null) { lo = Math.min(lo, limit); hi = Math.max(hi, limit); }
  const span = hi - lo || 1, x = i => 1 + i / (v.length - 1) * (w - 5), y = a => 3 + (1 - (a - lo) / span) * (H - 6);
  const d = v.map((a, i) => `${i ? "L" : "M"}${x(i).toFixed(1)} ${y(a).toFixed(1)}`).join(""), id = "g" + ++gid;
  return s("svg", { class: "spark", width: stretch ? "100%" : w, height: H, viewBox: `0 0 ${w} ${H}`, preserveAspectRatio: stretch ? "none" : null, style: `--c:${color}`, "aria-hidden": "true" },
    s("defs", null, s("linearGradient", { id, x1: 0, x2: 0, y1: 0, y2: 1 }, s("stop", { offset: 0, "stop-color": color, "stop-opacity": .38 }), s("stop", { offset: 1, "stop-color": color, "stop-opacity": 0 }))),
    area ? s("path", { d: d + `L${x(v.length - 1)} ${H}L1 ${H}Z`, fill: `url(#${id})` }) : null,
    limit !== null ? s("line", { x1: 0, x2: w, y1: y(limit), y2: y(limit), stroke: "#c9cfdb", "stroke-opacity": .55, "stroke-dasharray": "2 3", "vector-effect": "non-scaling-stroke" }) : null,
    s("path", { class: "l", d, fill: "none", stroke: color, "stroke-width": 1.7, "stroke-linejoin": "round", "stroke-linecap": "round", "vector-effect": "non-scaling-stroke" }),
    stretch ? null : s("circle", { cx: x(v.length - 1), cy: y(v[v.length - 1]), r: 2.4, fill: "#fff" }));
}
// 0 을 가운데 둔 막대
const diverge = (v, max) => { const w = Math.min(Math.abs(v || 0) / max, 1) * 50; return h("div.dv", null, h("i", { style: `width:${w}%;${v < 0 ? "right" : "left"}:50%;background:var(--${v < 0 ? "down" : "up"});box-shadow:0 0 9px var(--${v < 0 ? "down" : "up"})` })); };
const LOGO = ["#3563b8", "#b06a22", "#6c4bc0", "#1f8577", "#b0405a", "#4b6b9a", "#8a7a1e", "#9a4791", "#3a7d3f", "#a6532d"];
// 회사 로고 대신 이름 첫 글자를 쓴다
const badge = (name, i, size) => h("span.logo" + (size ? "." + size : ""), { style: `background:linear-gradient(150deg,${LOGO[i % LOGO.length]},#1a1f2c 140%)`, "aria-hidden": "true" }, name[0]);

// ---------------------------------------------------------------- 큰 차트
let chart = null;
function makeChart(box, log = true) {
  chart = LC.createChart(box, {
    autoSize: true,
    layout: { background: { color: "transparent" }, textColor: css("--dim"), attributionLogo: false, fontSize: 12, fontFamily: getComputedStyle(document.body).fontFamily,
              panes: { separatorColor: "rgba(255,255,255,.07)", enableResize: false } },
    grid: { vertLines: { visible: false }, horzLines: { color: "rgba(255,255,255,.035)" } },
    rightPriceScale: { borderVisible: false, mode: log ? LC.PriceScaleMode.Logarithmic : LC.PriceScaleMode.Normal },
    timeScale: { borderVisible: false, minBarSpacing: 0.02, fixLeftEdge: true, fixRightEdge: true },
    localization: { locale: "ko-KR", dateFormat: "yyyy-MM-dd" },
    crosshair: { mode: LC.CrosshairMode.Magnet, vertLine: { color: "#8fb4ee", labelBackgroundColor: "#2a3550" }, horzLine: { color: "#5a6785", labelBackgroundColor: "#2a3550" } },
    handleScroll: { vertTouchDrag: false, mouseWheel: false }, handleScale: { mouseWheel: false },
  });
  return chart;
}
const points = arr => arr.map((v, i) => ({ time: D.days[i], value: v }));
const indexOf = new Map(D.days.map((d, i) => [d, i]));
const RANGES = [["all", "전체"], ["10", "10년"], ["5", "5년"], ["1", "1년"]];
const between = (a, b) => chart.timeScale().setVisibleLogicalRange({ from: Math.max(0, a), to: Math.min(LAST, b) });
const zoom = years => years === "all" ? between(0, LAST) : between(N - 252 * Number(years), LAST);
// 화면에 보이는 [첫 날, 마지막 날] 번호
function shown() {
  const r = chart.timeScale().getVisibleLogicalRange();
  return r ? [Math.max(0, Math.round(r.from)), Math.min(LAST, Math.round(r.to))] : [0, LAST];
}
// 같은 값이 이어지는 날을 묶어 [시작, 끝, 값]
function runs(arr) {
  const out = [];
  arr.forEach((v, i) => { const p = out[out.length - 1]; p && p[2] === v ? p[1] = i : out.push([i, i, v]); });
  return out;
}
const layer = (z, draw) => ({ zOrder: () => z, renderer: () => ({ draw: t => t.useBitmapCoordinateSpace(draw) }) });
// 선 뒤의 빛 번짐과 아래쪽 그라데이션, 오른쪽 끝의 밝은 점
class Glow {
  constructor(values, color, area = .2) { this.v = values; this.color = color; this.area = area; this.width = 1; }
  attached(p) { this.p = p; }
  paneViews() { return [layer("bottom", c => this.draw(c)), layer("top", c => this.dot(c))]; }
  path(r, vr) {
    const ts = this.p.chart.timeScale(), q = ts.getVisibleLogicalRange();
    if (!q) return [];
    const a = Math.max(0, Math.floor(q.from)), b = Math.min(this.v.length - 1, Math.ceil(q.to)), step = Math.max(1, Math.floor((b - a) / ts.width() / 1.2)), out = [];
    for (let i = b; i >= a; i -= step) {
      const y = this.p.series.priceToCoordinate(this.v[i]);
      if (y !== null) out.push([ts.logicalToCoordinate(i) * r, y * vr]);
    }
    return out.reverse();
  }
  draw({ context: c, bitmapSize: size, horizontalPixelRatio: r, verticalPixelRatio: vr }) {
    const pts = this.path(r, vr);
    if (pts.length < 2) return;
    c.save(); c.beginPath(); pts.forEach(([x, y], i) => i ? c.lineTo(x, y) : c.moveTo(x, y));
    c.lineJoin = "round"; c.strokeStyle = c.shadowColor = this.color;
    for (const [w, blur, alpha] of [[9, 34, .16], [4, 14, .34]]) { c.lineWidth = w * r * this.width; c.shadowBlur = blur * r; c.globalAlpha = alpha; c.stroke(); }
    if (this.area) {
      c.shadowBlur = 0; c.lineTo(pts[pts.length - 1][0], size.height); c.lineTo(pts[0][0], size.height); c.closePath();
      const g = c.createLinearGradient(0, Math.min(...pts.map(p => p[1])), 0, size.height);
      g.addColorStop(0, this.color); g.addColorStop(1, "transparent"); c.globalAlpha = this.area; c.fillStyle = g; c.fill();
    }
    c.restore();
  }
  dot({ context: c, horizontalPixelRatio: r, verticalPixelRatio: vr }) {
    const ts = this.p.chart.timeScale(), q = ts.getVisibleLogicalRange();
    if (!q) return;
    const i = Math.min(this.v.length - 1, Math.round(q.to)), y = this.p.series.priceToCoordinate(this.v[i]);
    if (y === null) return;
    const x = Math.min(ts.logicalToCoordinate(i), ts.width() - 6) * r;
    c.save(); c.shadowColor = this.color; c.shadowBlur = 16 * r; c.fillStyle = this.color; c.beginPath(); c.arc(x, y * vr, 5 * r, 0, 7); c.fill(); c.fill();
    c.shadowBlur = 0; c.fillStyle = "#fff"; c.beginPath(); c.arc(x, y * vr, 2.4 * r, 0, 7); c.fill(); c.restore();
  }
}
// 비중을 줄였던 날(또는 경고가 켜진 날)에 아래에서 올라오는 빛 기둥
class Bands {
  constructor() { this.segs = []; }
  attached(p) { this.p = p; }
  set(segs) { this.segs = segs; this.p.requestUpdate(); }
  paneViews() { return [layer("bottom", c => this.draw(c))]; }
  draw({ context: c, bitmapSize: size, horizontalPixelRatio: r, verticalPixelRatio: vr }) {
    const ts = this.p.chart.timeScale(), half = ts.options().barSpacing / 2;
    for (const [a, b, color] of this.segs) {
      const x0 = Math.round((ts.logicalToCoordinate(a) - half) * r), w = Math.max(Math.round((ts.logicalToCoordinate(b) + half) * r) - x0, 1);
      if (x0 + w < 0 || x0 > size.width) continue;
      const g = c.createLinearGradient(0, 0, 0, size.height);
      g.addColorStop(0, "transparent"); g.addColorStop(1, color);
      c.globalAlpha = .62; c.fillStyle = g; c.fillRect(x0, 0, w, size.height);
      c.globalAlpha = 1; c.fillStyle = color; c.fillRect(x0, size.height - 5 * vr, w, 5 * vr);
    }
    c.globalAlpha = 1;
  }
}
function glowLine(values, color, { pane = 0, area = .2, format, days, side = "right" } = {}) {
  const line = chart.addSeries(LC.LineSeries, { color, lineWidth: 2, priceLineVisible: false, lastValueVisible: false, crosshairMarkerRadius: 5, priceScaleId: side, ...(format ? { priceFormat: { type: "custom", minMove: .0001, formatter: format } } : {}) }, pane);
  line.setData(days ? values.map((v, i) => ({ time: days[i], value: v })) : points(values));
  line.glow = new Glow(values, color, area); line.attachPrimitive(line.glow);
  return line;
}

// ---------------------------------------------------------------- 시장 신호등
const LEVELS = D.weightMap.map(r => r.qqq);
const LEVEL_COLOR = w => css(w >= 1 ? "--blue" : w >= .8 ? "--w80" : w >= .6 ? "--w60" : w >= .4 ? "--w40" : "--w20");
const BAND_LEVEL = w => LEVELS.reduce((a, b) => Math.abs(b - w) < Math.abs(a - w) ? b : a);
const sigName = k => D.signals.find(x => x.key === k).name;
const firedOn = i => D.signals.filter(x => x.onDays[i] === "1").map(x => x.name);
const unitText = (p, v) => (["%", "bp"].includes(p.unit) && Number(v.toFixed(p.digits)) > 0 ? "+" : "") + v.toFixed(p.digits).replace(/^-(0(\.0+)?)$/, "$1") + p.unit;

function market() {
  const w = D.weight[LAST], cash = 1 - w - D.inverse, state = D.states[D.state[LAST]];
  const last = D.history[D.history.length - 1], live = D.signals.filter(x => !x.off), on = live.filter(x => x.points > 0);
  const read = h("div", { id: "read" }), box = h("div", { id: "chart", role: "img", "aria-label": "QQQ 주가와 TAQ 비중. 같은 내용이 양옆 목록과 성적표 이력에 있습니다." });
  const legend = h("div.legend"), right = h("aside.card.scrolls", { id: "right" }), rows = h("div");
  const bands = new Bands();
  let picked = "all", mode = "now";

  function showDay(i) {
    const f = firedOn(i);
    read.replaceChildren(h("b", null, D.days[i]), ` · QQQ(배당 반영) ${D.qqq[i].toLocaleString("ko-KR", { minimumFractionDigits: 2 })}달러 · 비중 `, h("b", null, wpct(D.weight[i])), ` · ${D.states[D.state[i]]} · 경고 ${f.length ? f.join(", ") : "없음"}`);
  }
  function select(key) {
    picked = key;
    drawRows();
    if (key === "all") {
      bands.set(runs(D.weight.map(BAND_LEVEL)).filter(r => r[2] < 1).map(([a, b, v]) => [a, b, LEVEL_COLOR(v)]));
      legend.replaceChildren(h("span", null, "빛 기둥은 주식을 줄였던 때"), ...LEVELS.filter(v => v < 1).map(v => h("span", null, h("i", { style: `background:${LEVEL_COLOR(v)}` }), wpct(v))));
    } else {
      const x = D.signals.find(a => a.key === key);
      bands.set(runs([...x.onDays]).filter(r => r[2] === "1").map(([a, b]) => [a, b, css("--w40")]));
      legend.replaceChildren(h("span", null, h("i", { style: "background:var(--w40)" }), `${x.name} 경고가 켜진 날`));
    }
    right.replaceChildren(...(key === "all" ? overview() : detail(D.signals.find(x => x.key === key))).filter(Boolean), footer());
    right.scrollTop = 0;
  }

  // 왼쪽: 신호 목록
  const yearScore = D.score.slice(-252);
  const row = (key, name, sub, pic, v, below, cls) => h("button.pick", { type: "button", "aria-pressed": String(key === picked), onclick: () => select(key) },
    h("span.n", null, h("b", null, name), h("span.sub", null, sub)), pic, h("span.v", null, h("b" + (cls ? "." + cls : ""), null, v), below));
  function drawRows() {
    rows.replaceChildren(
      row("all", "종합 비중", "모든 신호를 더한 결과", spark(D.weight.slice(-252), { color: "var(--blue)" }), wpct(w), h("span.sub", null, `경고 ${D.score[LAST]}점`)),
      ...D.signals.map(x => {
        const p = x.spark;
        if (x.off || !p) return row(x.key, x.name, "공개된 자료가 없음", h("span"), "없음", h("span.sub", null, "계산 제외"));
        const pic = spark(p.values, { limit: p.limit, color: x.points > 0 ? "var(--gold)" : "var(--blue)" });
        if (mode === "after") return row(x.key, x.name, `경고 ${x.after.n}번 켜짐`, pic, x.after.n ? signed(x.after.mean) : "없음", h("span.sub", null, `${D.forwardDays}일 뒤`), tone(x.after.mean));
        return row(x.key, x.name, p.label, pic, unitText(p, p.values[p.values.length - 1]), h("span", { style: `color:var(--${x.points > 0 ? "gold" : "sub"})` }, x.points > 0 ? `경고 +${x.points}` : "정상"));
      }));
  }
  const left = h("aside.card.scrolls", { id: "left" },
    h("div.bar", { style: "flex-wrap:nowrap;align-items:flex-start" }, h("div", null, h("div.sub", null, `신호 ${live.length}개 중 켜진 것`), h("div.mega", null, `${on.length}개`)),
      h("div", { style: "text-align:right" }, h("div.sub", null, "최근 1년 경고 점수"), spark(yearScore, { w: 150, h: 42, color: "var(--gold)" }))),
    h("div", { style: "margin:12px 0 6px" }, seg([["now", "지금 값"], ["after", "경고 뒤 성적"]], "now", k => { mode = k; drawRows(); }, "목록에 보여 줄 값")),
    rows, h("p.sub", null, "작은 선은 최근 1년이고 점선은 경고 기준입니다. 신호를 누르면 과거에 경고가 켜졌던 날이 차트에 켜집니다."),
    h("h3", null, "경고 점수로 비중을 정하는 규칙"),
    h("div.step", null, D.weightMap.map((r, i) => {
      const lo = i ? D.weightMap[i - 1].max_score : 0, here = D.score[LAST] >= lo && D.score[LAST] < r.max_score;
      return h("div" + (here ? ".lit" : ""), null, h("i", { style: `background:${LEVEL_COLOR(r.qqq)};box-shadow:0 0 9px ${LEVEL_COLOR(r.qqq)}` }), h("b", null, wpct(r.qqq)), i === D.weightMap.length - 1 ? `${lo}점~` : i ? `${lo}점대` : "1점 미만");
    })));

  // 오른쪽
  const fwd = D.forwardDays;
  const bigMove = Math.max(.02, ...[...D.stateAfter, D.baseAfter].map(a => Math.abs(a.mean || 0)));
  const afterLine = (name, a, here) => h("div.line", here ? { style: "background:rgba(70,147,252,.14);border-radius:12px;padding-inline:10px;margin-inline:-10px" } : null,
    h("div", { style: "width:104px" }, h("b", null, name), h("div.sub", null, `${a.n.toLocaleString()}일`)), h("div", { style: "flex:1" }, diverge(a.mean, bigMove)),
    h("div", { style: "width:74px" }, a.n ? move("b", a.mean) : "", h("div.sub", null, a.n ? `${pct(a.down, 0)} 내림` : "")));

  function overview() {
    return [
      h("h2", null, "최근 비중 변경", h("span.sub", null, "신호일 기준")),
      ...D.history.slice(-5).reverse().map((r, i) => h("div.line", null,
        h("b", { style: "width:16px;color:var(--sub)" }, i + 1), h("div", null, h("b", null, r.date), h("div.sub", null, r.on.length ? r.on.map(sigName).join(", ") : "경고 없음")),
        h("div", null, h("b", { style: `color:${r.to >= 1 ? "#9cc4ff" : "#ffd48a"}` }, r.from === null ? wpct(r.to) : `${wpct(r.from)} → ${wpct(r.to)}`), h("div.sub", null, r.taq === null ? "진행 중" : `QQQ ${signed(r.qqq)}`)))),
      h("h3", null, `국면마다 ${fwd}거래일 뒤 QQQ는`),
      ...D.states.map((n, i) => afterLine(n, D.stateAfter[i], i === D.state[LAST])), afterLine("모든 날", D.baseAfter),
      h("p.sub", null, "각 날의 다음 거래일 종가부터 센 평균입니다. 이웃한 날끼리 기간이 겹치므로 대략의 경향으로만 보세요. 국면은 QQQ가 200일, 20일 평균보다 위인지로 나눈 참고 정보이며 비중 계산에는 쓰지 않습니다."),
    ];
  }
  function detail(x) {
    const p = x.spark;
    return [
      h("h2", null, x.name, x.off ? null : x.points > 0 ? h("span.tag.on", null, "경고") : h("span.tag.ok", null, "정상")),
      p ? h("div.mega", null, unitText(p, p.values[p.values.length - 1])) : null,
      p ? h("div.sub", null, `${p.label} · 점선은 경고 기준 ${unitText(p, p.limit)}`) : null,
      p ? h("div", { style: "margin:12px 0 4px" }, spark(p.values, { w: 298, h: 104, limit: p.limit, color: x.points > 0 ? "var(--gold)" : "var(--blue)" })) : null,
      p ? h("div.bar.sub", null, h("span", null, p.from), h("span", null, x.asof)) : null,
      x.off ? null : h("div.strip", null, h("div", null, h("span", null, "켜진 횟수"), h("b", null, `${x.after.n}번`)), h("div", null, h("span", null, `${fwd}일 뒤 평균`), x.after.n ? move("b", x.after.mean) : h("b", null, "없음")), h("div", null, h("span", null, "내린 비율"), h("b", null, x.after.n ? pct(x.after.down, 0) : "없음"))),
      x.off ? null : h("p.sub", null, `모든 날의 평균은 ${signed(D.baseAfter.mean)}입니다. 경고 뒤 평균이 이보다 낮아야 쓸모 있는 경고입니다.` + (x.after.n && x.after.n < 30 ? " 횟수가 30번이 안 돼 우연일 수 있습니다." : "")),
      ...x.rows.map(r => h("div.fact", r[3] ? { style: "box-shadow:inset 3px 0 0 var(--gold)" } : null, h("div.t", null, h("span", null, r[0]), h("span", null, r[1])), h("div.sub", null, `경고 기준 ${r[2]}${r[3] ? ", 지금 넘었습니다" : ""}`))),
      h("p", { style: "margin-top:14px" }, x.help),
      x.late ? h("div.warn", null, `이 신호의 자료는 ${x.late}부터 있습니다. 그 전 기간은 경고가 없던 것으로 계산됐습니다.`) : null,
      x.off ? null : h("p.sub", null, `전체 기간의 ${pct(x.share, 0)}에서 켜져 있었습니다. ` + (D.sample ? `기준일 ${x.asof} · 가짜 데이터` : `기준일 ${x.asof} · 출처 ${x.source}`)),
    ];
  }

  // 아래: 달마다 평균 비중. 파랑이 주식, 노랑이 줄인 몫
  const months = [];
  D.days.forEach((d, i) => { const m = d.slice(0, 7), p = months[months.length - 1]; if (p && p.m === m) { p.b = i; p.sum += D.weight[i]; } else months.push({ m, a: i, b: i, sum: D.weight[i] }); });
  const count = innerWidth < 600 ? 14 : innerWidth < 1360 ? 24 : 30, bars = h("div.row");
  const jump = m => { between(m.a - 126, m.b + 126 > LAST ? LAST : m.b + 126); range.mark(""); for (const b of bars.children) b.setAttribute("aria-pressed", String(b.dataset.m === m.m)); };
  bars.append(...months.slice(-count).map((m, i, all) => {
    const avg = m.sum / (m.b - m.a + 1), mm = Number(m.m.slice(5)), year = !i || mm === 1;
    return hint(h("button", { type: "button", "data-m": m.m, "aria-pressed": String(i === all.length - 1), "aria-label": `${m.m} 평균 비중 ${wpct(avg)}`, onclick: () => jump(m) },
      h("div.col", null, avg < .995 ? h("i", { style: `flex:${1 - avg};background:var(--gold);box-shadow:0 0 10px var(--gold)` }) : null, h("i", { style: `flex:${avg};background:linear-gradient(#5f9df5,#2b5087)` })),
      h("span" + (!year && count > 20 && mm % 3 !== 1 ? ".q" : ""), null, year ? `’${m.m.slice(2, 4)}` : mm)), () => [m.m.replace("-", "년 ") + "월", `평균 QQQ 비중 ${wpct(avg)}`, `QQQ ${signed(D.qqq[m.b] / D.qqq[Math.max(m.a - 1, 0)] - 1)}`]);
  }));

  const rest = [cash > .001 ? `초단기 미국채(SGOV) ${wpct(cash)}` : null, D.inverse > 0 ? `인버스 ${wpct(D.inverse)}` : null].filter(Boolean).join(", ");
  const range = seg(RANGES, "5", zoom, "차트 기간"), year = Math.max(0, LAST - 252);
  const main = h("main", null,
    title(`${state} 국면, TAQ 모델의 QQQ 비중은 ${wpct(w)}입니다`, [
      "빛 기둥이 밝은 때일수록 모델이 주식을 많이 줄였던 때입니다. 기둥이 없으면 100% 보유입니다.",
      "비중은 그날 종가로 정하고 다음 거래일 종가에 바꾸는 것으로 계산합니다. 매매 지시가 아니라 판단 자료입니다."]),
    h("div.stage" + (w < 1 ? ".cut" : ""), null,
      h("div.hero", null, String(Math.round(w * 100)), h("small", null, "%")),
      h("div.facts", null,
        h("div", null, h("span", null, "지난 변경"), h("b", null, last.from === null ? "없음" : `${last.date}, ${wpct(last.from)}에서 ${wpct(last.to)}로 ${last.to < last.from ? "줄임" : last.to > last.from ? "늘림" : "유지(인버스만 변경)"}`)),
        h("div", null, h("span", null, "QQQ 1년"), move("b", D.qqq[LAST] / D.qqq[year] - 1), h("span", null, "20일"), move("b", D.qqq[LAST] / D.qqq[LAST - 20] - 1)),
        rest ? h("div", null, h("span", null, "나머지"), h("b", null, rest)) : null)),
    h("div.bar", null, legend, range), read, box,
    h("div.card.months", null, h("div.bar", { style: "margin-bottom:4px" }, h("div.legend", null, h("span", null, "달마다 평균 비중"), h("span", null, h("i", { style: "background:var(--blue)" }), "주식(QQQ)"), h("span", null, h("i", { style: "background:var(--gold)" }), "줄인 몫")), h("span.sub", null, "달을 누르면 그때로 이동")), bars));

  view.className = "market";
  view.replaceChildren(left, main, right);
  makeChart(box);
  const line = glowLine(D.qqq, "#8fc0ff", { area: .16 });
  line.createPriceLine({ price: D.qqq[LAST], color: "#2b63c9", lineVisible: false, axisLabelVisible: true, title: "" });
  line.priceScale().applyOptions({ scaleMargins: { top: .06, bottom: .12 } });
  line.attachPrimitive(bands);
  chart.subscribeCrosshairMove(p => showDay(p.time ? indexOf.get(p.time) : LAST));
  showDay(LAST); select(D.signals.some(x => x.key === askedSignal) ? askedSignal : "all"); askedSignal = ""; zoom("5");
}
let askedSignal = "";   // 검색에서 고른 신호

// ---------------------------------------------------------------- 성적표
const STRATS = [["보완", "TAQ 보완", "--gold"], ["기존", "TAQ 기존", "--violet"], ["QQQ 보유", "QQQ 보유", "--gray"]];
const stratName = Object.fromEntries(STRATS.map(([k, n]) => [k, n]));
// 고른 기간의 연평균 수익률과 최대 낙폭. 전체 기간이면 TAQ 리포트의 숫자를 그대로 쓴다
function period(k, a, b) {
  if (a === 0 && b === LAST) return { cagr: D.summary[k].CAGR, mdd: D.summary[k].MDD };
  const nav = D.nav[k]; let top = nav[a], mdd = 0;
  for (let i = a; i <= b; i++) { top = Math.max(top, nav[i]); mdd = Math.min(mdd, nav[i] / top - 1); }
  return { cagr: (nav[b] / nav[a]) ** (252 / Math.max(b - a, 1)) - 1, mdd };
}

function score() {
  const S = D.summary, me = S["보완"], q = S["QQQ 보유"], lines = {};
  const read = h("div", { id: "read" }), box = h("div", { id: "chart", role: "img", "aria-label": "누적수익과 낙폭. 같은 숫자가 옆과 아래 표에 있습니다." });
  const wires = s("svg", { id: "wires", "aria-hidden": "true" }), rank = h("div.rank"), hero = h("div.stage", { style: "margin:0" });
  const better = (a, b) => Math.abs(a - b) < .0005 ? 0 : a > b ? 1 : -1;
  const fell = better(me.MDD, q.MDD), won = better(me.CAGR, q.CAGR);
  const head = `전체 기간 TAQ 보완은 QQQ보다 ${["더 크게 떨어졌고", "비슷하게 떨어졌고", won < 0 ? "덜 떨어졌지만" : "덜 떨어졌고"][fell + 1]} 수익은 ${["낮았습니다", "비슷했습니다", "높았습니다"][won + 1]}`;
  let chosen = "보완", span = [0, LAST];

  function showDay(i) {
    read.replaceChildren(h("b", null, D.days[i]), " · ", ...STRATS.flatMap(([k, n], j) => [j ? " · " : "", `${n} `, h("b", null, D.nav[k][i].toFixed(2) + "배"), ` (낙폭 ${pct(D.dd[k][i])})`]));
  }
  const COLOR = Object.fromEntries(STRATS.map(([k, , c]) => [k, c]));
  function wire() {   // 선 끝과 오른쪽 순위를 잇는 곡선
    const H = wires.clientHeight, W = wires.clientWidth, top = wires.getBoundingClientRect().top;
    wires.replaceChildren(...(H && W ? [...rank.children].map(b => {
      const k = b.dataset.key, y0 = lines[k][0].priceToCoordinate(D.nav[k][span[1]]), r = b.getBoundingClientRect(), y1 = r.top - top + r.height / 2;
      return y0 === null ? null : s("path", { d: `M0 ${y0}C${W * .55} ${y0} ${W * .45} ${y1} ${W} ${y1}`, fill: "none", stroke: `var(${COLOR[k]})`, "stroke-width": k === chosen ? 2.4 : 1.3, "stroke-opacity": k === chosen ? .95 : .55, style: k === chosen ? `filter:drop-shadow(0 0 6px var(${COLOR[k]}))` : "" });
    }) : []).filter(Boolean));
  }
  function paint() {
    const [a, b] = span, R = Object.fromEntries(STRATS.map(([k]) => [k, period(k, a, b)])), order = [...STRATS].sort((x, y) => D.nav[y[0]][b] - D.nav[x[0]][b]);
    const full = a === 0 && b === LAST, M = R[chosen];
    hero.replaceChildren(h("div.hero", { style: `color:color-mix(in srgb,var(${COLOR[chosen]}) 78%,#fff);text-shadow:0 0 34px color-mix(in srgb,var(${COLOR[chosen]}) 60%,transparent),0 0 90px color-mix(in srgb,var(${COLOR[chosen]}) 40%,transparent)` }, (M.cagr * 100).toFixed(1), h("small", null, "%")),
      h("div.facts", null, h("div", null, h("b", { style: "font-size:17px" }, `${stratName[chosen]} 연평균 수익률`)),
        h("div", null, h("span", null, "최대 낙폭"), h("b.down", null, pct(M.mdd)), ...(chosen === "QQQ 보유" ? [] : [h("span", null, "같은 기간 QQQ"), h("b", null, `${pct(R["QQQ 보유"].cagr)}, 낙폭 ${pct(R["QQQ 보유"].mdd)}`)])),
        h("div", null, h("span", null, "기간"), h("b", null, `${D.days[a]} ~ ${D.days[b]}`), full ? h("span.tag", null, "전체") : null)));
    rank.replaceChildren(...order.map(([k, n, c], i) => h("button", { type: "button", "data-key": k, "aria-pressed": String(k === chosen), onclick: () => { chosen = k; restyle(); paint(); } },
      h("span.no", null, i + 1), h("span.nm", null, h("i", { style: `display:inline-block;width:9px;height:9px;border-radius:9px;margin-right:8px;background:var(${c});box-shadow:0 0 10px var(${c})` }), n),
      h("span.vv", null, `${(R[k].cagr * 100).toFixed(1)}%`), h("span.sub", null, h("span", null, `낙폭 ${pct(R[k].mdd)}`), h("span", null, `1달러가 ${(D.nav[k][b] / (a ? D.nav[k][a] : 1)).toFixed(1)}달러`)))));
    wire();
  }
  const restyle = () => { for (const [k] of STRATS) for (const l of lines[k]) { l.applyOptions({ lineWidth: k === chosen ? 2 : 1 }); l.glow.width = k === chosen ? 1 : .45; l.glow.area = 0; } };

  // 기간 고르기: 달마다 수익률 막대 위에서 창을 움직인다
  const mon = [];
  D.days.forEach((d, i) => { const m = d.slice(0, 7), p = mon[mon.length - 1]; if (p && p.m === m) p.b = i; else mon.push({ m, a: i, b: i }); });
  const nav = D.nav["보완"], ret = mon.map((m, i) => nav[m.b] / (i ? nav[mon[i - 1].b] : 1) - 1), peak = Math.max(...ret.map(Math.abs));
  const win = h("div.win", { "aria-hidden": "true" }, h("i"), h("i"));
  const strip = h("div.box", null, s("svg", { viewBox: `0 0 ${N} 64`, preserveAspectRatio: "none", "aria-hidden": "true" }, mon.map((m, i) => {
    const H = Math.max(1.5, Math.sqrt(Math.abs(ret[i]) / peak) * 31), wide = m.b - m.a + 1;
    return s("rect", { x: m.a + wide * .14, width: wide * .72, y: ret[i] >= 0 ? 32 - H : 32, height: H, style: `fill:var(--${ret[i] >= 0 ? "up" : "down"})`, "fill-opacity": .72 });
  })), win);
  const place = () => { win.style.left = span[0] / LAST * 100 + "%"; win.style.width = (span[1] - span[0]) / LAST * 100 + "%"; };
  strip.addEventListener("pointerdown", e => {
    const at = ev => { const r = strip.getBoundingClientRect(); return Math.max(0, Math.min(LAST, Math.round((ev.clientX - r.left) / r.width * LAST))); };
    const [a, b] = span, x0 = at(e), side = e.target === win.children[0] ? 0 : e.target === win.children[1] ? 1 : e.target === win && !(a === 0 && b === LAST) ? 2 : 3, MIN = 60;
    e.preventDefault(); strip.setPointerCapture(e.pointerId); strip.classList.add("drag");
    const go = ev => {
      const x = at(ev);
      range.mark("");
      if (side === 0) between(Math.min(x, b - MIN), b);
      else if (side === 1) between(a, Math.max(x, a + MIN));
      else if (side === 2) { const d = Math.max(-a, Math.min(LAST - b, x - x0)); between(a + d, b + d); }
      else if (Math.abs(x - x0) >= MIN) between(Math.min(x, x0), Math.max(x, x0));
    };
    strip.addEventListener("pointermove", go);
    const stop = () => { strip.removeEventListener("pointermove", go); strip.classList.remove("drag"); };
    strip.addEventListener("pointerup", stop, { once: true }); strip.addEventListener("pointercancel", stop, { once: true });
  });
  const years = [...new Set(D.days.map(d => d.slice(0, 4)))].slice(1), skip = innerWidth < 600 ? 4 : 2;
  const range = seg(RANGES, "all", zoom, "차트 기간");
  const brush = h("div.card.brush", null, h("div.bar", { style: "margin-bottom:10px" }, h("div.legend", null, h("span", null, h("strong", { style: "color:var(--ink)" }, "기간 고르기")), h("span", null, "TAQ 보완의 달마다 수익률. 파란 창의 양 끝을 끌면 위 숫자가 그 기간으로 바뀝니다")), range), strip,
    h("div.years", { "aria-hidden": "true" }, years.filter((_, i) => i % skip === 0).map(y => h("span", { style: `left:${D.days.findIndex(d => d.startsWith(y)) / LAST * 100}%` }, y))));

  const flow = h("section.flow", null, h("div.cap", null, h("div", { style: "flex:1 1 420px" },
    title(head, ["큰 숫자와 오른쪽 순위는 아래에서 고른 기간의 값입니다. 전체를 고르면 TAQ 리포트의 숫자와 같습니다.", "위 차트는 1달러가 몇 달러가 됐는지, 아래 차트는 그때까지의 최고점에서 얼마나 떨어졌는지입니다."]), h("div", { style: "height:10px" }), hero), read),
    box, wires, rank, brush);

  // 신호 이력: 비중이 100% 미만인 구간만 성공/실패를 매긴다
  const cut = D.history.filter(r => r.to < 1 && !r.open && r.taq !== null), good = cut.filter(r => r.taq > r.qqq), bad = cut.filter(r => r.taq <= r.qqq);
  const gap = r => r.taq - r.qqq, avg = a => a.length ? a.reduce((t, r) => t + gap(r), 0) / a.length : null;
  const sizes = cut.map(r => Math.abs(gap(r))).sort((a, b) => a - b), wide = sizes[Math.floor(sizes.length * .9)] || .01;
  const list = h("div"), FILTER = { all: () => true, good: r => good.includes(r), bad: r => bad.includes(r) };
  function drawList(f, limit) {
    const rows = D.history.filter(FILTER[f]).reverse();
    list.replaceChildren(table(["신호일", "비중", "결과", "QQQ와의 차이", "", "TAQ", "QQQ", "거래일"], rows.slice(0, limit).map(r => h("tr", null,
      h("td.wide", null, h("b", null, r.date), h("div.sub", null, r.on.map(sigName).join(", ") || "경고 없음")),
      h("td", null, (r.from === null ? "" : `${wpct(r.from)} → `), h("b", { style: `color:${r.to >= 1 ? "#9cc4ff" : "#ffd48a"}` }, wpct(r.to)), r.inverse ? h("div.sub", null, `인버스 ${wpct(r.inverse)}`) : null),
      h("td", null, r.open ? h("span.tag", null, "진행 중") : r.to >= 1 ? h("span.tag", null, "100% 보유") : r.taq > r.qqq ? h("span.tag.win", null, "방어 성공") : h("span.tag.lose", null, "수익 놓침")),
      h("td", { style: "width:90px" }, r.taq === null || r.to >= 1 ? "" : diverge(gap(r), wide)), r.taq === null ? h("td") : h("td", null, move("b", gap(r))), move("td", r.taq), move("td", r.qqq), h("td", null, r.days))), { class: "big" }),
      rows.length > limit ? h("button.more", { type: "button", onclick: () => drawList(f, limit + 100) }, `더 보기 (${rows.length - limit}개 남음)`) : "");
  }
  drawList("all", 30);
  const hist = h("section.card.hist", null, h("h2", { style: "font-size:17px" }, "신호 전체 이력", h("span.sub", null, `비중을 줄인 ${cut.length}번 중 ${good.length}번(${pct(cut.length ? good.length / cut.length : 0, 0)})이 QQQ보다 나았습니다`)),
    h("div", { style: "margin-bottom:10px" }, seg([["all", `전체 ${D.history.length}`], ["good", `방어 성공 ${good.length}`], ["bad", `수익 놓침 ${bad.length}`]], "all", f => drawList(f, 30), "이력 거르기")), list,
    h("p.sub", null, "신호가 체결된 다음 날부터 다음 신호가 체결된 날까지를 한 줄로 셉니다. 매매 비용은 체결한 날에 들어갑니다."));

  // 신호 반응 지도: 가로는 그동안의 QQQ, 세로는 TAQ가 더 번 만큼
  const W = 400, H = 420, cap = arr => { const v = arr.map(Math.abs).sort((a, b) => a - b); return Math.max(v[Math.floor(v.length * .96)] || 0, .01); };
  const mx = cap(cut.map(r => r.qqq)), my = cap(cut.map(gap)), clamp = v => Math.max(-1, Math.min(1, v)), X = v => W / 2 + clamp(v / mx) * (W / 2 - 14), Y = v => H / 2 - clamp(v / my) * (H / 2 - 34);
  const map = h("section.card", null, h("h2", { style: "font-size:17px" }, "신호 반응 지도", h("span.sub", null, `${cut.length}번`)), h("p.sub", { style: "margin-top:-4px" }, "주식을 줄인 신호 하나가 점 하나입니다. 위쪽 점일수록 줄이길 잘한 신호입니다."),
    s("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": `방어 성공 ${good.length}번, 수익 놓침 ${bad.length}번. 같은 내용이 이력 표에 있습니다.` },
      s("rect", { x: 0, y: 0, width: W, height: H / 2, rx: 14, style: "fill:var(--up)", "fill-opacity": .05 }), s("rect", { x: 0, y: H / 2, width: W, height: H / 2, rx: 14, style: "fill:var(--down)", "fill-opacity": .06 }),
      s("path", { d: `M0 ${H / 2}H${W}M${W / 2} 0V${H}`, stroke: "#fff", "stroke-opacity": .2, "stroke-dasharray": "3 4" }),
      s("text", { class: "q", x: 12, y: 22, style: "fill:var(--up)" }, `내릴 때 잘 피함 ${good.filter(r => r.qqq < 0).length}`), s("text", { class: "q", x: W - 12, y: H - 12, "text-anchor": "end", style: "fill:var(--down)" }, `오를 때 놓침 ${bad.filter(r => r.qqq >= 0).length}`),
      s("text", { x: W - 12, y: 22, "text-anchor": "end" }, `올랐는데 더 벎 ${good.filter(r => r.qqq >= 0).length}`), s("text", { x: 12, y: H - 12 }, `내렸는데 더 잃음 ${bad.filter(r => r.qqq < 0).length}`),
      s("text", { x: W - 6, y: H / 2 - 7, "text-anchor": "end" }, `QQQ ${signed(mx, 0)}`), s("text", { x: 6, y: H / 2 - 7 }, `QQQ ${signed(-mx, 0)}`),
      s("g", { style: "filter:drop-shadow(0 0 5px #ff9aa855)" }, cut.map(r => hint(s("circle", { cx: X(r.qqq), cy: Y(gap(r)), r: 4 + (1 - r.to) * 5, style: `fill:var(--${gap(r) > 0 ? "up" : "down"})`, "fill-opacity": .62, stroke: "#0b0d14", "stroke-width": 1.2 }),
        () => [r.date, `비중 ${wpct(r.to)}, ${r.days}거래일`, `QQQ ${signed(r.qqq)}, TAQ ${signed(r.taq)}`, `차이 ${signed(gap(r))}p`])))),
    h("p.sub", null, `성공하면 평균 ${pct(Math.abs(avg(good)))}p 앞섰고, 놓치면 평균 ${pct(Math.abs(avg(bad)))}p 뒤졌습니다. 점이 클수록 많이 줄인 신호이고, 아주 큰 값은 가장자리에 그렸습니다.`));

  // 아래 카드들
  const L = D.live, wf = Object.entries(D.walkForward.rows), since = (wf[0][0].match(/\((\d{4})/) || [0, ""])[1];
  const top = Math.max(...D.stress.flatMap(x => ["보완", "QQQ 보유"].map(k => Math.abs(x.rows[k][0] || 0))), .01), ytop = Math.max(...Object.values(D.yearly).flatMap(r => [Math.abs(r["보완"]), Math.abs(r["QQQ 보유"])]));
  const pair = (name, sub, a, b, max) => h("div.duo", { style: "grid-template-columns:minmax(74px,auto) 1fr 58px" }, h("b", null, name, sub ? h("div.sub", { style: "font-weight:500" }, sub) : null), diverge(a, max), move("span.v", a), diverge(b, max), h("span.v.sub", null, signed(b)));
  const LABEL = { CAGR: "연평균 수익률", MDD: "최대 낙폭", 샤프: "샤프(위험 대비 수익)", 소르티노: "소르티노(하락 위험 대비)", 칼마: "칼마(낙폭 대비 수익)", 연회전율: "1년 회전율" }, P = new Set(["CAGR", "변동성", "MDD", "평균 QQQ 비중"]);
  const crisis = h("section.card", { style: "flex:1" }, h("h2", null, "위기 때", h("span.sub", null, "위 막대 TAQ 보완, 아래 QQQ")), D.stress.map(x => pair(x.name, `낙폭 ${pct(x.rows["보완"][1], 0)} / ${pct(x.rows["QQQ 보유"][1], 0)}`, x.rows["보완"][0], x.rows["QQQ 보유"][0], top)));
  const cards = [
    h("section.card.c4", null, h("h2", null, "연도별 수익률", h("span.sub", null, "위 막대 TAQ 보완, 아래 QQQ")), h("div.scrolls", { style: "max-height:430px;padding-right:6px" }, Object.entries(D.yearly).reverse().map(([y, r]) => pair(y, "", r["보완"], r["QQQ 보유"], ytop))), h("p.sub", null, "첫해와 마지막 해는 1년이 안 되는 기간일 수 있습니다.")),
    h("section.card.c4", null, h("h2", null, "전체 기간 지표"), table(["지표", ...STRATS.map(x => x[1])], Object.keys(me).map(m => h("tr", null, h("td", null, LABEL[m] || m), STRATS.map(([k]) => h("td", null, P.has(m) ? pct(S[k][m]) : S[k][m].toFixed(2)))))),
      h("p.sub", null, `${D.start} ~ ${D.end}, 달러 기준, 매매 비용 포함. 세금과 환전 수수료는 빠져 있습니다.`)),
    h("div.c4.stack", null, h("section.card", null, h("h2", null, "실제 기록", h("span.sub", null, "신호를 낸 뒤")),
      !L ? h("p.sub", null, "아직 없습니다. 실제 데이터로 화면을 처음 만든 날부터 신호를 저장하고, 여기에 따로 쌓습니다.")
        : !L.days ? h("p.sub", null, `${L.since}부터 기록을 시작했습니다. 첫 신호가 체결된 다음 거래일부터 성과가 나옵니다.`)
        : [table(["", "TAQ 보완", "QQQ"], [h("tr", null, h("td", null, "수익률"), move("td", L.taq.ret), move("td", L.qqq.ret)), h("tr", null, h("td", null, "최대 낙폭"), h("td", null, pct(L.taq.mdd)), h("td", null, pct(L.qqq.mdd)))]), h("p.sub", null, `${L.since} 신호부터 ${L.days}거래일, 저장된 신호 ${L.signals}개`)]),
    h("section.card", { style: "flex:1" }, h("h2", null, "끼워 맞춘 것은 아닌가?"), table([`${since}년 이후`, "연수익", "낙폭"], wf.map(([n, m]) => {
      const name = n.replace(/ \(\d{4}~\)$/, "");
      return h("tr" + (name.includes("walk") ? ".now-row" : ""), null, h("td", null, name.includes("walk") ? "그때까지의 자료로만 고른 보완" : stratName[name] || name), h("td", null, pct(m.CAGR)), h("td", null, pct(m.MDD)));
    })), h("p.sub", null, `설정 ${D.walkForward.combos}가지 중 하나를 매년 직전 5년 성적만 보고 골라 다음 1년에 적용한 결과입니다. TAQ 보완과 비슷하면 끼워 맞춤이 심하지 않다는 뜻입니다.`))),
    h("section.card", { style: "grid-column:1/-1" }, h("h2", null, "계산 가정"), h("details", null, h("summary", null, `${D.assumptions.length}개 모두 보기`), h("ul", { style: "padding-left:18px" }, D.assumptions.map(a => h("li.sub", null, a)))), footer())];

  view.className = "score";
  view.replaceChildren(...[flow, D.gaps.length ? h("div.warn", { style: "grid-column:1/-1;margin:0" }, h("b", null, "이 성적을 볼 때 주의할 점"), D.gaps.map(g => h("div", null, "· " + g))) : null, hist, h("div.map.stack", null, map, crisis), ...cards].filter(Boolean));
  makeChart(box);
  for (const [k, , c] of [...STRATS].reverse()) lines[k] = [glowLine(D.nav[k], css(c), { area: 0, side: "left", format: v => v.toFixed(v < 10 ? 1 : 0) + "배" }), glowLine(D.dd[k], css(c), { area: 0, pane: 1, side: "left", format: v => pct(v, 0) })];
  chart.panes()[0].setStretchFactor(3); chart.panes()[1].setStretchFactor(1);
  chart.applyOptions({ rightPriceScale: { visible: false }, leftPriceScale: { visible: true, borderVisible: false } });
  chart.priceScale("left", 0).applyOptions({ mode: LC.PriceScaleMode.Logarithmic, scaleMargins: { top: .09, bottom: .06 } });
  chart.priceScale("left", 1).applyOptions({ scaleMargins: { top: .06, bottom: .06 }, mode: LC.PriceScaleMode.Normal, borderVisible: false });
  chart.subscribeCrosshairMove(p => showDay(p.time ? indexOf.get(p.time) : span[1]));
  chart.timeScale().subscribeVisibleLogicalRangeChange(() => { span = shown(); place(); paint(); requestAnimationFrame(wire); });
  new ResizeObserver(() => requestAnimationFrame(() => chart && wires.isConnected && wire())).observe(box);
  restyle(); showDay(LAST); place(); paint(); zoom("all");
}

/*STOCK*/

/*MINE*/

// ---------------------------------------------------------------- 메뉴와 찾기
const soon = (step, what, link) => () => view.replaceChildren(h("div.soonbox", null, h("h1", null, "아직 만들지 않은 화면입니다"), h("p.sub", null, `${step}단계에서 만듭니다: ${what}`), link));
const PAGES = [
  ["today", "오늘", soon("다른 화면이 갖춰진 다음 ", "시장, 업종, 내 종목에서 오늘 볼 것만 모은 첫 화면")],
  ["market", "시장", market],
  ["industry", "산업", soon(3, "수출 지도, 업종 히트맵, 실적 반응 지도", h("p", null, h("a", { href: "https://claude.ai/artifact/LwKfChTo5zBTX9VpGRhwAv", target: "_blank", rel: "noopener" }, "먼저 만든 수출 지도 보기(예시 데이터)")))],
  ["stock", "종목", stock],
  ["mine", "내 투자", mine],
  ["score", "성적표", score],
];
function route() {
  const [want, ...arg] = location.hash.slice(1).split("/");   // 예: #stock/005930, #mine/one/900001
  const [id, , draw] = PAGES.find(p => p[0] === want) || PAGES[1];
  if (chart) { chart.remove(); chart = null; }
  tip.hidden = true;
  document.getElementById("nav").replaceChildren(...PAGES.map(([k, n, f]) => h("a" + ([market, stock, mine, score].includes(f) ? "" : ".soon"), { href: "#" + k, "aria-current": k === id && "page" }, n)));
  view.className = "";
  draw(...arg);
  view.scrollTop = 0; scrollTo(0, 0);
}
const vixNow = (D.signals.find(x => x.key === "vix") || {}).spark;
document.getElementById("chips").append(...[
  ["QQQ", D.qqq[LAST].toLocaleString("ko-KR"), D.qqq[LAST] / D.qqq[LAST - 1] - 1],
  vixNow && ["VIX", vixNow.values[vixNow.values.length - 1].toFixed(1), null], ["국면", D.states[D.state[LAST]], null],
].filter(Boolean).map(([n, v, c]) => h("span.chip", null, h("span", null, n), h("b", null, v), c === null ? null : move("b", c, 2))));

const q = document.getElementById("q"), hits = document.getElementById("hits");
const TARGETS = [...((D.stocks && D.stocks.items) || []).map((x, i) => ({ name: x.name, sub: x.code, go: "stock/" + x.code, pic: badge(x.name, i, "s") })),
  ...D.signals.map(x => ({ name: x.name, sub: "신호", go: "market", sig: x.key, pic: h("span.logo.s", { style: "background:#5b4318" }, "신") }))];
let found = [];
function look() {
  const t = q.value.trim().toLowerCase();
  found = [...myTargets(), ...TARGETS].filter(x => !t || (x.name + x.sub).toLowerCase().includes(t)).slice(0, 8);
  hits.replaceChildren(...(found.length ? found.map((x, i) => h("a" + (i ? "" : ".on"), { href: "#" + x.go, onclick: e => { e.preventDefault(); open(x); } }, x.pic, h("b", null, x.name), h("span.sub", null, x.sub))) : [h("p.sub", { style: "padding:4px 10px" }, "찾는 이름이 없습니다. 종목은 site/config/stocks.yaml 에 넣은 회사만 나옵니다.")]));
  hits.hidden = false;
}
function open(x) {
  hits.hidden = true; q.value = ""; q.blur(); askedSignal = x.sig || "";
  if (location.hash === "#" + x.go) route(); else location.hash = x.go;
}
q.addEventListener("focus", look); q.addEventListener("input", look);
q.addEventListener("keydown", e => { if (e.key === "Enter" && found[0]) open(found[0]); if (e.key === "Escape") { hits.hidden = true; q.blur(); } });
addEventListener("pointerdown", e => { if (!e.target.closest("#find")) hits.hidden = true; });
addEventListener("keydown", e => { if (e.key === "/" && !/INPUT|SELECT/.test(document.activeElement.tagName)) { e.preventDefault(); q.focus(); } });

const colors = document.getElementById("colors");
const setColors = v => { document.documentElement.dataset.colors = v; colors.value = v; };
try { setColors(localStorage.getItem("colors") || "kr"); } catch { setColors("kr"); }
colors.addEventListener("change", () => { setColors(colors.value); try { localStorage.setItem("colors", colors.value); } catch { /* 저장이 막힌 브라우저: 이번 방문에만 적용 */ } });
document.getElementById("sample").hidden = !D.sample;
addEventListener("hashchange", route);
route();
}
