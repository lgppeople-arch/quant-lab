// ---------------------------------------------------------------- 산업: 반도체 증설(공장 일정과 최대 생산량)
const { fabs, fabsTargets } = (() => {
const X = D.fabs || { error: "증설 자료가 없는 화면입니다." };
if (!X.fabs) return { fabsTargets: () => [], fabs: () => notyet("fabs", "반도체 증설", X.error) };

const CO = Object.fromEntries(X.companies.map(c => [c.key, c])), QN = X.companies[0].yearly.length * 4, S = { id: null };
const at = q => q / QN * 100, yy = q => `${String(X.startYear + Math.floor(q / 4)).slice(2)}년 ${Math.floor(q % 4) + 1}분기`;
const man = k => (k / 10).toLocaleString("ko-KR") + "만 장";      // 자료는 천 장, 화면은 만 장
const STATE = { same: "맞음", diff: "다름", none: "확인 못 함" };
const dot = key => h("i.fdot.c-" + key), chip = st => h("span.fst." + st, null, STATE[st]);
const worst = f => f.check.some(c => c.state === "diff") ? "diff" : f.check.every(c => c.state === "none") ? "none" : "same";
const source = k => { if (!k) return null; const [n, d, url] = X.sources[k]; return h("a", { href: url, target: "_blank", rel: "noopener" }, `${n} ${d.slice(2).replaceAll("-", ".")}`); };

let ui = null, sizer = null;
// ---------- 공장 일정 ----------
function schedule() {
  const years = X.companies[0].yearly.map(([y]) => y), now = X.now >= 0 && X.now <= QN ? X.now : null;
  const nowLine = () => now === null ? null : h("i.fnow", { style: `left:${at(now)}%` });
  const head = h("div.frow.fhead", { "aria-hidden": "true" }, h("span", null, "공장"), h("div.ftrack", null, ...years.map((y, i) => h("span.fy", { style: `left:${at(i * 4)}%;width:${at(4)}%` }, y + "년")),
    ...Array.from({ length: QN }, (_, i) => h("span.fq", { style: `left:${at(i)}%;width:${at(1)}%` }, i % 4 + 1)), now === null ? null : h("b.ftoday", { style: `left:${at(now)}%` }, "오늘")));
  const bar = (cls, [a, b], text) => h("i." + cls, { style: `left:${at(a)}%;width:${at(b - a)}%` }, h("span", null, text));
  const row = f => {
    const end = (f.setup || f.build)[1], say = [f.done, f.mass && `양산 ${f.mass}`, f.max && `월 최대 ${man(f.max)}`].filter(Boolean);
    return hint(h("button.frow.c-" + f.company, { type: "button", "data-id": f.id, "aria-label": `${CO[f.company].name} ${f.name}: ${say.join(", ")}`, onclick: () => pick(f.id) },
      h("span.fname", null, h("b", null, f.name), h("span.sub", null, f.place)),
      h("div.ftrack", null, nowLine(), bar("fbuild", f.build, f.done), f.setup ? bar("fsetup", f.setup, "설비·시험") : null,
        f.mass ? h("i.fmass", { style: `left:${at(end)}%` }, h("span", null, "양산 ", h("b", null, f.max ? `월 ${man(f.max)}` : ""))) : null)),
      () => [`${CO[f.company].name} ${f.name}`, `공사 ${yy(f.build[0])} ~ ${yy(f.build[1] - .01)}, ${f.done}`, f.setup ? `설비 반입·시험 생산 ~ ${yy(f.setup[1] - .01)}` : "설비 반입과 양산 일정은 그림에 없음", ...(f.mass ? [`양산 시작 ${f.mass}, 월 최대 ${man(f.max)}`] : [])]);
  };
  return h("div.scroll", null, h("div.fgantt", null, head, ...X.companies.flatMap(c => [h("div.fco", null, dot(c.key), h("b", null, c.name), h("span.sub", null, `새 공장이 모두 차면 월 ${man(c.newMonthly)} 추가` + (c.unknown.length ? ` (${c.unknown.join(", ")}는 그림에 숫자가 없어 뺌)` : ""))), ...X.fabs.filter(f => f.company === c.key).map(row)])));
}

// ---------- 연도별 최대 생산량. 2030년까지는 그림의 값, 그 뒤는 용인이 모두 지어진 해의 값 하나만 있어 점선으로 잇는다 ----------
function draw(box) {
  const W = box.clientWidth, H = box.clientHeight; if (!W || !H) return;
  const slim = W < 460, L = 46, R = 20, T = 24, B = 26, y0 = X.startYear, y1 = Math.max(...X.companies.map(c => c.final.year)), top = Math.ceil(Math.max(...X.companies.map(c => c.final.max)) / 1e4) * 1e4;
  const px = y => L + (y - y0) / (y1 - y0) * (W - L - R), py = v => H - B - v / top * (H - T - B), line = p => p.map(([y, v], i) => `${i ? "L" : "M"}${px(y).toFixed(1)} ${py(v).toFixed(1)}`).join("");
  const svg = s("svg", { width: W, height: H, role: "img", "aria-label": "연도별 최대 생산량. 같은 숫자가 아래 표에 있습니다" });
  for (let v = 0; v <= top; v += 1e4) svg.append(s("line", { x1: L, x2: W - R, y1: py(v), y2: py(v), stroke: v ? "rgba(255,255,255,.06)" : "rgba(255,255,255,.2)" }), s("text", { x: L - 8, y: py(v) + 4, "text-anchor": "end" }, v ? (v / 10).toLocaleString("ko-KR") : "0"));
  for (let y = y0; y <= y1; y++) if (!slim || (y - y0) % 2 === 0) svg.append(s("text", { x: px(y), y: H - 7, "text-anchor": "middle" }, `’${String(y).slice(2)}`));
  const rule = s("line", { y1: T, y2: H - B, stroke: "#8fb4ee", "stroke-opacity": .6, visibility: "hidden" }); svg.append(rule);
  X.companies.forEach((c, n) => {
    const p = c.yearly, [ly, lv] = p[p.length - 1], id = "g" + ++gid, col = `var(--c-${c.key})`, end = [c.final.year, c.final.max], up = n === 0 ? -12 : 20;
    svg.append(s("defs", null, s("linearGradient", { id, x1: 0, x2: 0, y1: 0, y2: 1 }, s("stop", { offset: 0, "stop-color": col, "stop-opacity": .26 }), s("stop", { offset: 1, "stop-color": col, "stop-opacity": 0 }))),
      s("path", { d: line(p) + `L${px(ly)} ${H - B}L${px(y0)} ${H - B}Z`, fill: `url(#${id})` }),
      s("path", { d: line([[ly, lv], end]), fill: "none", stroke: col, "stroke-width": 2, "stroke-dasharray": "3 5", "stroke-opacity": .8 }),
      s("g", { class: "spark", style: `--c:${col}` }, s("path", { class: "l", d: line(p), fill: "none", stroke: col, "stroke-width": 2.4, "stroke-linejoin": "round" })),
      ...[...p, end].map(([y, v]) => s("circle", { cx: px(y), cy: py(v), r: 4.2, fill: col, stroke: "#151a26", "stroke-width": 2 })),
      ...[p[0], [ly, lv], end].map(([y, v], i) => s("text", { class: "fv", x: px(y) + (i === 0 ? -2 : 0), y: py(v) + up, "text-anchor": i === 0 ? "start" : i === 2 && y === y1 ? "end" : "middle" }, (v / 10).toLocaleString("ko-KR"))));
  });
  box.replaceChildren(svg);
  const known = y => X.companies.map(c => [c, y === c.final.year ? c.final.max : (c.yearly.find(a => a[0] === y) || [])[1]]).filter(a => a[1]);
  const all = Array.from({ length: y1 - y0 + 1 }, (_, i) => y0 + i).filter(y => known(y).length);
  svg.addEventListener("pointermove", e => {
    const x = e.clientX - svg.getBoundingClientRect().left, y = all.reduce((a, b) => Math.abs(px(b) - x) < Math.abs(px(a) - x) ? b : a);
    rule.setAttribute("x1", px(y)); rule.setAttribute("x2", px(y)); rule.setAttribute("visibility", "visible");
    tip.replaceChildren(h("b", null, y + "년"), ...known(y).map(([c, v]) => h("div", null, dot(c.key), `${c.name} ${man(v)}`, y === c.final.year ? " (용인 완공 시)" : ""))); tip.hidden = false;
    tip.style.left = Math.min(e.clientX + 14, innerWidth - tip.offsetWidth - 8) + "px"; tip.style.top = Math.min(e.clientY + 14, innerHeight - tip.offsetHeight - 8) + "px";
  });
  svg.addEventListener("pointerleave", () => { tip.hidden = true; rule.setAttribute("visibility", "hidden"); });
}
function yearly() {
  const years = X.companies[0].yearly.map(([y]) => y), n = v => (v / 10).toLocaleString("ko-KR");
  return table(["만 장", ...years.map(y => y + "년"), "늘어난 양", "용인 완공 시"], X.companies.map(c => h("tr", null, h("td", null, dot(c.key), h("b", null, c.name)),
    ...c.yearly.map(([, v], i) => h("td", null, n(v), h("div.sub", null, i ? "+" + n(v - c.yearly[i - 1][1]) : "기준"))),
    h("td", null, h("b", null, "+" + n(c.rise)), h("div.sub", null, `${(1 + c.rise / c.yearly[0][1]).toFixed(1)}배`)), h("td", null, h("b", null, n(c.final.max)), h("div.sub", null, `${c.final.year}년`)))), { class: "fyear" });
}

// ---------- 오른쪽: 공개 자료와 대조 ----------
const line = c => h("div.fcheck", null, h("div.bar", null, h("b", null, c.what), chip(c.state)), h("div", null, h("span.sub", null, "그림 "), c.mine), h("div", null, h("span.sub", null, "공개 자료 "), c.found, " ", source(c.src)));
function side() {
  const f = X.fabs.find(a => a.id === S.id);
  for (const b of ui.gantt.querySelectorAll("button.frow")) b.setAttribute("aria-pressed", String(b.dataset.id === S.id));
  if (f) {
    const c = CO[f.company], known = D.stocks && D.stocks.items && D.stocks.items.some(x => x.code === c.code);
    return ui.side.replaceChildren(h("div.bar", { style: "flex-wrap:nowrap" }, h("div", null, h("b.fbig", null, f.name), h("div.sub", null, dot(f.company), `${c.name} · ${f.place}`)), h("button.tag", { type: "button", "aria-label": "공장 닫기", onclick: () => pick(null) }, "닫기 ✕")),
      h("div.strip", null, h("div", null, h("span", null, "양산 시작"), h("b", { style: "font-size:15px" }, f.mass || "그림에 없음")), h("div", null, h("span", null, "월 최대"), h("b", { style: "font-size:15px" }, f.max ? man(f.max) : "그림에 없음"))),
      h("h3", null, "그림과 공개 자료 대조"), ...f.check.map(line), ...(known ? [h("a.cta", { href: "#stock/" + c.code }, `${c.name} 가치평가 보기`)] : []), foot());
  }
  const rows = X.fabs.flatMap(a => a.check.map(c => ({ ...c, f: a }))), all = [...rows, ...X.finalCheck], n = st => all.filter(c => c.state === st).length;
  ui.side.replaceChildren(h("h2", null, "공개 자료와 대조", h("span.sub", null, `${X.checked} 확인`)),
    h("div.strip", null, ...Object.keys(STATE).map(st => h("div", null, h("span", null, STATE[st]), h("b", null, n(st) + "개")))),
    h("h3", null, "그림과 다른 곳"), ...rows.filter(c => c.state === "diff").map(c => h("button.fdiff", { type: "button", onclick: () => pick(c.f.id) }, h("b", null, dot(c.f.company), `${c.f.name} ${c.what}`), h("span", null, `그림 ${c.mine}`), h("span.sub", null, c.found))),
    ...X.finalCheck.filter(c => c.state === "diff").map(c => h("div.fdiff", null, h("b", null, dot(c.company), `${CO[c.company].name} ${c.what}`), h("span", null, `그림 ${c.mine}`), h("span.sub", null, c.found, " ", source(c.src)))),
    h("h3", null, "그림의 일정에 없는 공장"), ...X.missing.map(m => h("div.fdiff", null, h("b", null, dot(m.company), m.name), h("span.sub", null, m.text, " ", source(m.src)))), foot());
}
const foot = () => h("footer", null, h("div", null, `출처: ${X.source}, ${X.added} 받음. 대조한 기사는 업계 추정을 옮긴 것이 많아 회사 공시와 다를 수 있습니다.`), h("div", null, "그림의 생산량이 메모리만인지, 낸드나 파운드리까지인지는 적혀 있지 않습니다."));

function pick(id) {
  S.id = id && id !== S.id ? id : null;
  history.replaceState(null, "", "#industry/fabs" + (S.id ? "/" + S.id : "")); side(); ui.side.scrollTop = 0;
  if (S.id && small()) ui.side.scrollIntoView({ block: "nearest" });
}
function fabs(id) {
  S.id = X.fabs.some(f => f.id === id) ? id : null;
  const [a, b] = X.companies, full = c => (c.newMonthly * 12 / 10).toLocaleString("ko-KR");
  const [head, note] = title("2030년 숫자는 새 공장을 거의 꽉 채웠을 때의 최대치입니다. 실제 생산은 더 늦게 늘 수 있습니다", [
    `그림에서 ${b.name}의 늘어난 양은 연 ${man(b.rise)}입니다. 새 공장의 월 최대를 더해 12달을 곱한 연 ${full(b)}만 장과 거의 같습니다. 그런데 마지막 공장은 30년 1~2분기에야 양산을 시작합니다.`,
    `${a.name}는 그림이 연 ${man(a.rise)}, 같은 방법으로 곱한 값이 연 ${full(a)}만 장입니다. 그래서 연도별 숫자는 한 해 생산량(연간)으로, 공장별 숫자는 월 생산량으로 읽었습니다. 그림에는 기간이 적혀 있지 않아 이 부분은 계산으로 추정한 것입니다.`,
    "막대는 그림의 위치를 재서 옮겼습니다. 막대 끝과 완공 글자가 한 분기쯤 어긋나는 곳이 있습니다."]);
  ui = { gantt: schedule(), chart: h("div.fchart"), side: h("aside.card.scrolls") };
  view.className = "fabpage";
  view.replaceChildren(h("div.heathead", null, subnav("fabs"), h("div.grow", null, head, note), h("span.tag.on", { title: "그림에 만든 곳이 적혀 있지 않습니다" }, "출처 확인 전, 최신 공시로 갱신 필요")),
    h("main.scrolls", null, h("section.card", null, h("h2", null, "공장별 일정", h("span.sub", null, D.sample ? "예시가 아니라 그림에서 옮긴 숫자입니다. 누르면 공개 자료와 대조합니다" : "공장을 누르면 공개 자료와 대조합니다")), ui.gantt,
      h("div.legend", null, h("span", null, h("i.k1"), "공사"), h("span", null, h("i.k2"), "설비 반입·시험 생산(Set-Up & Pilot)"), h("span", null, h("i.k3"), "양산, 월 최대 생산량"))),
      h("section.card", null, h("h2", null, "연도별 최대 생산량", h("span.sub", null, "연간, 만 장")), h("div.legend", null, ...X.companies.map(c => h("span", null, dot(c.key), c.name)), h("span", null, "점선: 용인이 모두 지어진 해까지. 사이 값은 그림에 없음")), ui.chart, yearly())), ui.side);
  side();
  if (sizer) sizer.disconnect();
  const box = ui.chart; sizer = new ResizeObserver(() => draw(box)); sizer.observe(box);
}
const fabsTargets = () => X.fabs.map(f => ({ name: f.name, sub: `${CO[f.company].name} 반도체 공장`, go: "industry/fabs/" + f.id, pic: h("span.logo.s", { style: "background:#3f4a68" }, "팹") }));
return { fabs, fabsTargets };
})();
