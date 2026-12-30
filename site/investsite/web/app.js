"use strict";
{
const D = DATA, LC = LightweightCharts, N = D.days.length, LAST = N - 1;
const view = document.getElementById("view");
const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();

// ---------------------------------------------------------------- 공통 도구
// h("div.cls", {속성}, 자식...) : 글자는 항상 글자로만 넣는다(HTML 로 해석하지 않음)
function h(tag, props, ...kids) {
  const [name, ...cls] = tag.split("."), el = document.createElement(name);
  if (cls.length) el.className = cls.join(" ");
  for (const [k, v] of Object.entries(props || {})) {
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "style") el.style.cssText = v;
    else if (v !== null && v !== undefined && v !== false) el.setAttribute(k, v === true ? "" : v);
  }
  el.append(...kids.flat().filter(k => k !== null && k !== undefined && k !== false));
  return el;
}
const pct = (v, d = 1) => v === null || v === undefined ? "" : (v * 100).toFixed(d) + "%";
const signed = (v, d = 1) => v === null || v === undefined ? "" : (v > 0 ? "+" : "") + pct(v, d).replace(/^-(0(\.0+)?%)$/, "$1");
const tone = v => v > 0 ? "up" : v < 0 ? "down" : "";
const wpct = w => Math.round(w * 100) + "%";
const move = (tag, v) => h(tag + (tone(v) ? "." + tone(v) : ""), null, signed(v));
const WHY = "켜져 있던 경고";
const table = (head, rows, attrs) => h("div.scroll", null, h("table", attrs,
  head && h("thead", null, h("tr", null, head.map(t => h("th" + (t === WHY ? ".w" : ""), null, t)))), h("tbody", null, rows)));
const seg = (items, now, pick) => {
  const box = h("div.seg", { role: "group" }, items.map(([k, t]) => h("button", { type: "button", "aria-pressed": String(k === now), onclick: e => {
    for (const b of box.children) b.setAttribute("aria-pressed", String(b === e.currentTarget));
    pick(k);
  } }, t)));
  return box;
};
function title(text, help) {
  const note = h("div.helptext", { hidden: true }, help.map(t => h("div", null, t)));
  const btn = h("button.help", { type: "button", "aria-label": "읽는 법", "aria-expanded": "false", onclick: () => {
    note.hidden = !note.hidden; btn.setAttribute("aria-expanded", String(!note.hidden));
  } }, "i");
  return [h("div.title", null, h("h1", null, text), btn), note];
}
const footer = () => h("footer", null,
  h("div", null, `기준일 ${D.end} 종가 · 만든 시각 ${D.madeAt}`),
  h("div", null, D.sample ? "출처: 가짜 데이터" : "출처: Yahoo Finance(가격, VIX), FRED(금리, 스프레드, 연준 자산)"),
  h("div", null, "차트: ", h("a", { href: "https://www.tradingview.com/", target: "_blank", rel: "noopener" }, "TradingView Lightweight Charts™"), " (c) 2026 TradingView, Inc."));

// ---------------------------------------------------------------- 차트
let chart = null;
function makeChart(box) {
  chart = LC.createChart(box, {
    autoSize: true,
    layout: { background: { color: css("--bg") }, textColor: css("--sub"), fontFamily: getComputedStyle(document.body).fontFamily,
              panes: { separatorColor: css("--line"), enableResize: false } },
    grid: { vertLines: { visible: false }, horzLines: { color: "#121a2e" } },
    rightPriceScale: { borderVisible: false, mode: LC.PriceScaleMode.Logarithmic },
    timeScale: { borderColor: css("--line"), minBarSpacing: 0.02, fixLeftEdge: true, fixRightEdge: true },
    localization: { locale: "ko-KR", dateFormat: "yyyy-MM-dd" },
    crosshair: { mode: LC.CrosshairMode.Magnet },
    handleScroll: { vertTouchDrag: false, mouseWheel: false }, handleScale: { mouseWheel: false },
  });
  return chart;
}
// 오른쪽 축의 마지막 값. 라이브러리 기본 표시는 차트를 많이 줄이면 며칠 전 값을 보여 줘서 직접 붙인다
const lastLabel = (series, value, color) => series.createPriceLine({ price: value, color, lineVisible: false, axisLabelVisible: true, title: "" });
const points = arr => arr.map((v, i) => ({ time: D.days[i], value: v }));
const indexOf = new Map(D.days.map((d, i) => [d, i]));
const RANGES = [["all", "전체"], ["10", "10년"], ["5", "5년"], ["1", "1년"]];
function zoom(years) {
  if (years === "all") return chart.timeScale().fitContent();
  chart.timeScale().setVisibleLogicalRange({ from: Math.max(0, N - 252 * Number(years)), to: LAST });
}
// 같은 값이 이어지는 날을 묶어 [시작, 끝, 값]
function runs(arr) {
  const out = [];
  arr.forEach((v, i) => { const p = out[out.length - 1]; p && p[2] === v ? p[1] = i : out.push([i, i, v]); });
  return out;
}
// 차트 뒤에 까는 색 띠: 옅은 바탕 + 아래쪽 진한 줄
class Bands {
  constructor() { this.segs = []; }
  attached(p) { this.p = p; }
  set(segs) { this.segs = segs; this.p.requestUpdate(); }
  paneViews() { return [{ zOrder: () => "bottom", renderer: () => ({ draw: t => t.useBitmapCoordinateSpace(s => this.draw(s)) }) }]; }
  draw({ context: c, bitmapSize: size, horizontalPixelRatio: r, verticalPixelRatio: vr }) {
    const ts = this.p.chart.timeScale(), half = ts.options().barSpacing / 2;
    for (const [a, b, color] of this.segs) {
      const x0 = Math.round((ts.logicalToCoordinate(a) - half) * r), x1 = Math.round((ts.logicalToCoordinate(b) + half) * r);
      if (x1 < 0 || x0 > size.width) continue;
      c.fillStyle = color;
      c.globalAlpha = 0.3; c.fillRect(x0, 0, Math.max(x1 - x0, 1), size.height);
      c.globalAlpha = 1; c.fillRect(x0, size.height - 14 * vr, Math.max(x1 - x0, 1), 14 * vr);
    }
    c.globalAlpha = 1;
  }
}

// ---------------------------------------------------------------- 시장 신호등
const LEVELS = D.weightMap.map(r => r.qqq);
const LEVEL_COLOR = w => w >= 1 ? "#33446f" : css(w >= .8 ? "--w80" : w >= .6 ? "--w60" : w >= .4 ? "--w40" : "--w20");
const BAND_LEVEL = w => LEVELS.reduce((a, b) => Math.abs(b - w) < Math.abs(a - w) ? b : a);
const sigName = k => D.signals.find(s => s.key === k).name;
const firedOn = i => D.signals.filter(s => s.onDays[i] === "1").map(s => s.name);

function market() {
  const w = D.weight[LAST], cash = 1 - w - D.inverse, state = D.states[D.state[LAST]];
  const last = D.history[D.history.length - 1];
  const read = h("div", { id: "read" }), box = h("div", { id: "chart", role: "img", "aria-label": "QQQ 주가와 TAQ 비중. 같은 내용이 양옆 목록과 성적표 이력에 있습니다." });
  const legend = h("div.legend"), right = h("aside", { id: "right" });
  const bands = new Bands();
  let picked = "all";

  function showDay(i) {
    const f = firedOn(i);
    read.replaceChildren(`${D.days[i]} · QQQ(배당 반영) ${D.qqq[i].toLocaleString("ko-KR", { minimumFractionDigits: 2 })}달러 · 비중 ${wpct(D.weight[i])} · ${D.states[D.state[i]]} · 경고 ${f.length ? f.join(", ") : "없음"}`);
  }
  function select(key) {
    picked = key;
    for (const b of left.querySelectorAll(".pick")) b.setAttribute("aria-pressed", String(b.dataset.key === key));
    if (key === "all") {
      bands.set(runs(D.weight.map(BAND_LEVEL)).filter(r => r[2] < 1).map(([a, b, v]) => [a, b, LEVEL_COLOR(v)]));
      legend.replaceChildren(h("span", null, "모델이 정한 QQQ 비중"), ...LEVELS.map(v => h("span", null, h("i", { style: `background:${v >= 1 ? "transparent;box-shadow:inset 0 0 0 1px #3a4a72" : LEVEL_COLOR(v)}` }), wpct(v))));
    } else {
      const s = D.signals.find(x => x.key === key);
      bands.set(runs([...s.onDays]).filter(r => r[2] === "1").map(([a, b]) => [a, b, css("--w40")]));
      legend.replaceChildren(h("span", null, h("i", { style: "background:var(--w40)" }), `${s.name} 경고가 켜진 날`));
    }
    right.replaceChildren(...(key === "all" ? overview() : detail(D.signals.find(x => x.key === key))).filter(Boolean), footer());
  }
  const pickRow = (key, name, tag, sub) => h("button.pick", { type: "button", "data-key": key, onclick: () => select(key) },
    h("b", null, name), tag, h("span.sub", null, sub));
  const left = h("aside", { id: "left" },
    h("h2", null, "무엇을 볼까요?"),
    pickRow("all", "종합 비중", h("span.tag", null, `경고 ${D.score[LAST]}점`), "모든 신호를 더한 결과"),
    h("h2", null, "신호별 이유"),
    D.signals.map(s => pickRow(s.key, s.name,
      s.off ? h("span.tag", null, "자료 없음") : s.points > 0 ? h("span.tag.on", null, `경고 +${s.points}`) : h("span.tag.ok", null, "정상"),
      s.rows.length ? s.rows.filter(r => r[3]).concat(s.rows).slice(0, 1).map(r => `${r[0]} ${r[1]} (기준 ${r[2]})`)[0] : "계산에서 빠져 있음")),
    h("p.sub", null, "신호를 누르면 과거에 경고가 켜졌던 날이 차트에 표시됩니다."));

  const fwd = D.forwardDays;
  const afterRow = (name, a, cls) => h("tr" + (cls ? "." + cls : ""), null, h("td", null, name), h("td", null, a.n ? a.n.toLocaleString() : "0"), a.n ? move("td", a.mean) : h("td"), h("td", null, a.n ? pct(a.down, 0) : ""));
  const AFTER_HEAD = ["언제", "횟수", "평균", "내린 비율"];

  function overview() {
    const changes = D.history.slice(-6).reverse();
    const why = (r) => r.on.length ? r.on.map(sigName).join(", ") : "경고 없음";
    return [
      h("h2", null, "최근 비중 변경"),
      table(["신호일", "비중", WHY], changes.map(r => h("tr", null, h("td", { style: "white-space:nowrap" }, r.date),
        h("td", null, r.from === null ? wpct(r.to) : `${wpct(r.from)} → ${wpct(r.to)}`), h("td.w", null, why(r))))),
      h("h2", null, "점수로 비중을 정하는 규칙"),
      table(["경고 점수", "QQQ 비중"], D.weightMap.map((r, i) => {
        const lo = i ? D.weightMap[i - 1].max_score : 0, hi = r.max_score, here = D.score[LAST] >= lo && D.score[LAST] < hi;
        return h("tr" + (here ? ".now-row" : ""), null, h("td", null, i === D.weightMap.length - 1 ? `${lo}점 이상` : `${lo}점 이상 ${hi}점 미만`), h("td", null, wpct(r.qqq)));
      })),
      h("h2", null, "추세 국면 뒤에 어떻게 됐나"),
      table(AFTER_HEAD, [...D.states.map((n, i) => afterRow(n, D.stateAfter[i], i === D.state[LAST] ? "now-row" : "")), afterRow("모든 날", D.baseAfter)]),
      h("p.sub", null, `각 날의 다음 거래일 종가부터 ${fwd}거래일 동안 QQQ가 움직인 폭입니다. 이웃한 날끼리 기간이 겹치므로 대략의 경향으로만 보세요.`),
      h("p.sub", null, "국면은 QQQ가 200일 평균과 20일 평균보다 위인지 아래인지로 나눈 참고 정보이며, 비중 계산에는 쓰지 않습니다."),
    ];
  }
  function detail(s) {
    return [
      h("h2", null, s.name, s.off ? null : s.points > 0 ? h("span.tag.on", null, "경고") : h("span.tag.ok", null, "정상")),
      h("p", null, s.help),
      s.rows.length ? table(["항목", "지금", "경고 기준"], s.rows.map(r => h("tr" + (r[3] ? ".now-row" : ""), null, h("td", null, r[0]), h("td", null, r[1]), h("td", null, r[2])))) : null,
      s.off ? null : h("p.sub", null, D.sample ? `기준일 ${s.asof} · 가짜 데이터` : `기준일 ${s.asof} · 출처 ${s.source}`),
      s.off ? null : h("h2", null, "이 경고가 켜진 뒤 어떻게 됐나"),
      s.off ? null : table(AFTER_HEAD, [afterRow("경고가 새로 켜진 날", s.after), afterRow("모든 날", D.baseAfter)]),
      s.off ? null : h("p.sub", null, `다음 거래일 종가부터 ${fwd}거래일 동안 QQQ가 움직인 폭입니다. 경고 뒤 평균이 '모든 날'보다 낮아야 쓸모 있는 경고입니다.`
        + (s.after.n && s.after.n < 30 ? " 횟수가 30번이 안 돼 우연일 수 있습니다." : "")),
      s.late ? h("p", null, `주의: 이 신호의 자료는 ${s.late}부터 있습니다. 그 전 기간은 경고가 없던 것으로 계산됐습니다.`) : null,
      s.off ? null : h("p.sub", null, `전체 기간의 ${pct(s.share, 0)}에서 켜져 있었습니다.`),
    ];
  }

  const rest = [cash > .001 ? `초단기 미국채(SGOV) ${wpct(cash)}` : null, D.inverse > 0 ? `인버스 ${wpct(D.inverse)}` : null].filter(Boolean).join(", ");
  const main = h("main", null,
    title(`${state} 국면, TAQ 모델의 QQQ 비중은 ${wpct(w)}입니다`, [
      "배경색이 진한 때일수록 모델이 주식을 많이 줄였던 때입니다. 색이 없으면 100% 보유입니다.",
      "비중은 그날 종가로 정하고 다음 거래일 종가에 바꾸는 것으로 계산합니다. 매매 지시가 아니라 판단 자료입니다."]),
    h("div.now", { style: "margin-top:12px" },
      h("div", null, h("span.sub", null, `QQQ 비중 (${D.end} 종가 기준)`), h("span.big", null, wpct(w))),
      h("div", null, h("div.lamps", null, LEVELS.map(v => h("span" + (v === BAND_LEVEL(w) ? ".lit" : ""), null, h("i", { style: `background:${LEVEL_COLOR(v)}` }), wpct(v))))),
      h("div", null, h("span.sub", null, "지난번과 달라진 점"),
        last.from === null ? "변경 없음" : `${last.date} 신호로 ${wpct(last.from)}에서 ${wpct(last.to)}로 ${last.to < last.from ? "줄임" : last.to > last.from ? "늘림" : "유지(인버스만 변경)"}`),
      rest ? h("div", null, h("span.sub", null, "QQQ가 아닌 부분"), rest) : null),
    h("div.bar", null, legend, seg(RANGES, "5", zoom)), read, box);

  view.className = "market";
  view.replaceChildren(left, main, right);
  makeChart(box);
  const line = chart.addSeries(LC.LineSeries, { color: css("--ink"), lineWidth: 2, priceLineVisible: false, lastValueVisible: false });
  lastLabel(line, D.qqq[LAST], css("--ink"));
  line.setData(points(D.qqq));
  line.priceScale().applyOptions({ scaleMargins: { top: .06, bottom: .1 } });
  line.attachPrimitive(bands);
  chart.subscribeCrosshairMove(p => showDay(p.time ? indexOf.get(p.time) : LAST));
  showDay(LAST); select(picked); zoom("5");
}

// ---------------------------------------------------------------- 성적표
const STRATS = [["보완", "TAQ 보완", "--blue"], ["기존", "TAQ 기존", "--teal"], ["QQQ 보유", "QQQ 보유", "--sub"]];
const stratName = Object.fromEntries(STRATS.map(([k, n]) => [k, n]));

function score() {
  const S = D.summary, me = S["보완"], q = S["QQQ 보유"];
  const lines = {}, read = h("div", { id: "read" }), box = h("div", { id: "chart", role: "img", "aria-label": "누적수익과 낙폭. 같은 숫자가 양옆 표에 있습니다." });
  const right = h("aside", { id: "right" });
  const better = (a, b) => Math.abs(a - b) < .0005 ? 0 : a > b ? 1 : -1;
  const fell = better(me.MDD, q.MDD), won = better(me.CAGR, q.CAGR);
  const head = `TAQ 보완은 QQQ보다 ${["더 크게 떨어졌고", "비슷하게 떨어졌고", won < 0 ? "덜 떨어졌지만" : "덜 떨어졌고"][fell + 1]} 수익은 ${["낮았습니다", "비슷했습니다", "높았습니다"][won + 1]}`;

  function showDay(i) {
    read.replaceChildren(`${D.days[i]} · `, ...STRATS.flatMap(([k, n], j) => [j ? " · " : "", `${n} ${D.nav[k][i].toFixed(2)}배 (낙폭 ${pct(D.dd[k][i])})`]));
  }
  function select(key) {
    for (const b of left.querySelectorAll(".pick")) b.setAttribute("aria-pressed", String(b.dataset.key === key));
    for (const [k] of STRATS) for (const l of lines[k]) l.applyOptions({ lineWidth: k === key ? 2 : 1 });
    right.replaceChildren(...compare(key), footer());
  }
  function compare(key) {
    const pair = key === "QQQ 보유" ? ["QQQ 보유", "보완"] : [key, "QQQ 보유"];
    const P = new Set(["CAGR", "변동성", "MDD", "평균 QQQ 비중"]);
    const LABEL = { CAGR: "연평균 수익률", MDD: "최대 낙폭", 샤프: "샤프(위험 대비 수익)", 소르티노: "소르티노(하락 위험 대비)", 칼마: "칼마(낙폭 대비 수익)", 연회전율: "1년 회전율" };
    const hd = pair.map(k => stratName[k]);
    return [
      h("h2", null, `${hd[0]}와 ${hd[1]} 비교`),
      table(["지표", ...hd], Object.keys(me).map(m => h("tr", null, h("td", null, LABEL[m] || m), pair.map(k => h("td", { "data-m": `${k}|${m}` }, P.has(m) ? pct(S[k][m]) : S[k][m].toFixed(2)))))),
      h("h2", null, "위기 때"),
      table(["구간", ...hd], D.stress.flatMap(s => [
        h("tr", null, h("td", null, s.name), pair.map(k => h("td", null, pct(s.rows[k][0])))),
        h("tr", null, h("td.sub", { style: "border-top:0;padding-top:0" }, "최대 낙폭"), pair.map(k => h("td.sub", { style: "border-top:0;padding-top:0" }, pct(s.rows[k][1]))))])),
      h("h2", null, "연도별 수익률"),
      table(["연도", ...hd], Object.entries(D.yearly).reverse().map(([y, r]) => h("tr", null, h("td", null, y), pair.map(k => move("td", r[k]))))),
      h("p.sub", null, `첫해와 마지막 해는 1년이 안 되는 기간일 수 있습니다(${D.start} ~ ${D.end}).`),
    ];
  }
  const wf = Object.entries(D.walkForward.rows);
  const L = D.live;
  const left = h("aside", { id: "left" },
    h("h2", null, "백테스트 (과거로 계산)"),
    STRATS.map(([k, n, c]) => h("button.pick", { type: "button", "data-key": k, onclick: () => select(k) },
      h("b", null, h("i", { style: `background:var(${c})` }), n), h("span", null, `연 ${pct(S[k].CAGR)}`), h("span.sub", null, `최대 낙폭 ${pct(S[k].MDD)}`))),
    h("p.sub", null, `${D.start} ~ ${D.end}, 달러 기준, 매매 비용 포함. 세금과 환전 수수료는 빠져 있습니다.`),
    h("div.box", null, h("h2", null, "실제 기록 (신호를 낸 뒤)"),
      !L ? h("p.sub", null, "아직 없습니다. 실제 데이터로 화면을 처음 만든 날부터 신호를 저장하고, 여기에 따로 쌓습니다.")
        : !L.days ? h("p.sub", null, `${L.since}부터 기록을 시작했습니다. 첫 신호가 체결된 다음 거래일부터 성과가 나옵니다.`)
        : [table(["", "TAQ 보완", "QQQ"], [
            h("tr", null, h("td", null, "수익률"), move("td", L.taq.ret), move("td", L.qqq.ret)),
            h("tr", null, h("td", null, "최대 낙폭"), h("td", null, pct(L.taq.mdd)), h("td", null, pct(L.qqq.mdd)))]),
           h("p.sub", null, `${L.since} 신호부터 ${L.days}거래일, 저장된 신호 ${L.signals}개`)]),
    h("h2", null, "과거에 끼워 맞춘 것은 아닌가?"),
    table(["2011년 이후".replace("2011", (wf[0][0].match(/\((\d{4})/) || [0, ""])[1]), "연수익", "낙폭"], wf.map(([n, m]) => {
      const name = n.replace(/ \(\d{4}~\)$/, "");
      return h("tr" + (name.includes("walk") ? ".now-row" : ""), null, h("td", null, name.includes("walk") ? "그때까지의 자료로만 고른 보완" : stratName[name] || name), h("td", null, pct(m.CAGR)), h("td", null, pct(m.MDD)));
    })),
    h("p.sub", null, `설정 ${D.walkForward.combos}가지 중 하나를 매년 직전 5년 성적만 보고 골라 다음 1년에 적용한 결과입니다. TAQ 보완과 비슷하면 끼워 맞춤이 심하지 않다는 뜻입니다.`),
    h("h2", null, "계산 가정"),
    h("details", null, h("summary", { style: "cursor:pointer" }, `${D.assumptions.length}개 모두 보기`), h("ul", { style: "padding-left:18px" }, D.assumptions.map(a => h("li.sub", null, a)))));

  // 신호 이력: 비중이 100% 미만인 구간만 성공/실패를 매긴다
  const cut = D.history.filter(r => r.to < 1 && !r.open && r.taq !== null), good = cut.filter(r => r.taq > r.qqq);
  const avg = a => a.length ? a.reduce((s, r) => s + r.taq - r.qqq, 0) / a.length : null, bad = cut.filter(r => r.taq <= r.qqq);
  const list = h("div"), FILTER = { all: () => true, good: r => good.includes(r), bad: r => bad.includes(r) };
  function drawList(f, limit) {
    const rows = D.history.filter(FILTER[f]).reverse();
    list.replaceChildren(table(["신호일", "비중", "결과", "차이", "TAQ", "QQQ", "거래일", WHY], rows.slice(0, limit).map(r => h("tr", null,
      h("td", { style: "white-space:nowrap" }, r.date), h("td", null, (r.from === null ? "" : `${wpct(r.from)} → `) + wpct(r.to) + (r.inverse ? ` +인버스 ${wpct(r.inverse)}` : "")),
      h("td", null, r.open ? "진행 중" : r.to >= 1 ? "100% 보유" : r.taq > r.qqq ? "방어 성공" : "수익 놓침"),
      r.taq === null ? h("td") : move("td", r.taq - r.qqq), move("td", r.taq), move("td", r.qqq), h("td", null, r.days),
      h("td.w", null, r.on.map(sigName).join(", ") || "없음")))),
      rows.length > limit ? h("button.more", { type: "button", onclick: () => drawList(f, limit + 100) }, `더 보기 (${rows.length - limit}개 남음)`) : "");
  }
  drawList("all", 30);

  const main = h("main", null, h("section.top", null,
    title(head, ["위 차트는 1을 넣었을 때 몇 배가 됐는지, 아래 차트는 그때까지의 최고점에서 얼마나 떨어졌는지입니다.",
      "표의 연수익률과 최대 낙폭은 항상 전체 기간 값이고, 기간 단추는 차트만 확대합니다."]),
    D.gaps.length ? h("div.helptext", null, h("b", null, "이 성적을 볼 때 주의할 점"), D.gaps.map(g => h("div", null, "· " + g))) : null,
    h("div.bar", null, h("div.legend", null, STRATS.map(([, n, c]) => h("span", null, h("i.l", { style: `background:var(${c})` }), n))), seg(RANGES, "all", zoom)), read, box),
    h("section.hist", null, h("h2", { style: "font-size:16px" }, "신호 전체 이력"),
    h("p", null, `비중을 줄인 ${cut.length}번 중 ${good.length}번(${pct(cut.length ? good.length / cut.length : 0, 0)})은 QQQ보다 나았고 평균 ${signed(avg(good))}p 앞섰습니다. 나머지 ${bad.length}번은 수익을 놓쳐 평균 ${signed(avg(bad))}p 뒤졌습니다.`),
    h("p.sub", null, "신호가 체결된 다음 날부터 다음 신호가 체결된 날까지를 한 줄로 셉니다. 매매 비용은 체결한 날에 들어갑니다."),
    h("div.bar", null, seg([["all", `전체 ${D.history.length}`], ["good", `방어 성공 ${good.length}`], ["bad", `수익 놓침 ${bad.length}`]], "all", f => drawList(f, 30))), list));

  view.className = "score";
  view.replaceChildren(left, main, right);
  makeChart(box);
  const pf = { type: "custom", minMove: .0001, formatter: v => pct(v, 0) };
  for (const [k, , c] of [...STRATS].reverse()) {
    const o = { color: css(c), priceLineVisible: false, lastValueVisible: false };
    lines[k] = [chart.addSeries(LC.LineSeries, { ...o, priceFormat: { type: "custom", minMove: .01, formatter: v => v.toFixed(v < 10 ? 2 : 1) + "배" } }, 0),
                chart.addSeries(LC.LineSeries, { ...o, priceFormat: pf }, 1)];
    lastLabel(lines[k][0], D.nav[k][LAST], css(c)); lines[k][0].setData(points(D.nav[k])); lines[k][1].setData(points(D.dd[k]));
  }
  chart.panes()[0].setStretchFactor(2); chart.panes()[1].setStretchFactor(1);
  chart.priceScale("right", 1).applyOptions({ scaleMargins: { top: .03, bottom: .05 }, mode: LC.PriceScaleMode.Normal, borderVisible: false });
  chart.subscribeCrosshairMove(p => showDay(p.time ? indexOf.get(p.time) : LAST));
  showDay(LAST); select("보완"); zoom("all");
}

/*STOCK*/

// ---------------------------------------------------------------- 메뉴
const soon = (step, what, link) => () => view.replaceChildren(h("div.soonbox", null, h("h1", null, "아직 만들지 않은 화면입니다"), h("p.sub", null, `${step}단계에서 만듭니다: ${what}`), link));
const PAGES = [
  ["today", "오늘", soon("다른 화면이 갖춰진 다음 ", "시장, 업종, 내 종목에서 오늘 볼 것만 모은 첫 화면")],
  ["market", "시장", market],
  ["industry", "산업", soon(3, "수출 지도, 업종 히트맵, 실적 반응 지도", h("p", null, h("a", { href: "https://claude.ai/artifact/LwKfChTo5zBTX9VpGRhwAv", target: "_blank", rel: "noopener" }, "먼저 만든 수출 지도 보기(예시 데이터)")))],
  ["stock", "종목", stock],
  ["mine", "내 투자", soon(5, "산 이유와 결과 기록, 같은 돈으로 지수를 샀을 때와 비교")],
  ["score", "성적표", score],
];
function route() {
  const [want, arg] = location.hash.slice(1).split("/");   // 예: #stock/005930
  const [id, , draw] = PAGES.find(p => p[0] === want) || PAGES[1];
  if (chart) { chart.remove(); chart = null; }
  document.getElementById("nav").replaceChildren(...PAGES.map(([k, n, f]) => h("a" + ([market, stock, score].includes(f) ? "" : ".soon"), { href: "#" + k, "aria-current": k === id && "page" }, n)));
  view.className = "";
  draw(arg);
  scrollTo(0, 0);
}
const colors = document.getElementById("colors");
const setColors = v => { document.documentElement.dataset.colors = v; colors.value = v; };
try { setColors(localStorage.getItem("colors") || "kr"); } catch { setColors("kr"); }
colors.addEventListener("change", () => { setColors(colors.value); try { localStorage.setItem("colors", colors.value); } catch { /* 저장이 막힌 브라우저: 이번 방문에만 적용 */ } });
document.getElementById("sample").hidden = !D.sample;
addEventListener("hashchange", route);
route();
}
