// ---------------------------------------------------------------- 내 투자: 토스 계좌(조회 전용)
// 실제 계좌 값은 화면 파일에 없다. 이 PC 의 작은 서버(serve)로 열었을 때만 그 자리에서 받아 온다
const SERVED = !!(D.mine && D.mine.local) && /^(127\.0\.0\.1|localhost)$/.test(location.hostname);
let M = D.mine && !D.mine.local ? D.mine : null, mineError = "", mineBusy = false, minePoll = 0;
const mineView = { mode: "daily", range: "252", chosen: "", sort: "oversold", filter: "all", cell: null, osc: "rsi", lines: { ma: true, bb: false, plan: true } };
const ACT = { buy: ["분할매수 구간", "--mint"], wait: ["분할매수 준비", "--gold"], hold: ["보유·관망", "--gray"], hot: ["추가매수 보류", "--violet"] };
const TABS = [["", "내 포트폴리오"], ["board", "전략 보드"], ["indicators", "지표 한눈에"], ["gurus", "투자 대가"], ["macro", "매크로"]];
// 받침에 맞는 조사. 한글이 아닌 글자로 끝나면 받침이 없는 것으로 본다
const josa = (w, a, b) => { const c = w.charCodeAt(w.length - 1) - 0xac00; return w + (c >= 0 && c < 11172 && c % 28 ? a : b); };
const cash = (v, cur) => v === null || v === undefined ? "없음" : cur === "USD" ? "$" + v.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : krw(v);
const plus = v => (v > 0 ? "+" : "") + krw(v);
const amt = (tag, v, props) => h(tag + ".amt", props, v);          // '금액 가리기'를 켜면 흐려지는 글자
const detailOf = x => (M.detail || {})[x.symbol];
const goOne = x => { location.hash = "mine/one/" + encodeURIComponent(x.symbol); };
const myTargets = () => M ? M.items.map((x, i) => ({ name: x.name, sub: "내 보유", go: "mine/one/" + encodeURIComponent(x.symbol), pic: badge(x.name, i, "s") })) : [];
const nthOf = x => M.items.findIndex(y => y.symbol === x.symbol);
const actTag = e => h("span.tag", { style: `background:color-mix(in srgb,var(${ACT[e.action.code][1]}) 22%,transparent);color:color-mix(in srgb,var(${ACT[e.action.code][1]}) 75%,#fff)` }, e.action.label);
const pips = (n, all, color = "--gold") => h("span.pips", { "aria-label": `${all}점 중 ${n}점` }, Array.from({ length: all }, (_, i) => h("i", i < n ? { style: `background:var(${color});box-shadow:0 0 8px var(${color})` } : null)));
const why = (list, mark, cls) => list.map(t => h("div.why1." + cls, null, h("i", null, mark), h("span", null, t)));

async function mineGet(path, options) {
  const r = await fetch(path, options), body = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(body.error || `자료를 받지 못했습니다(${r.status}).`);
  return body;
}
// 잔고를 먼저 보여 주고, 지표와 규칙 계산은 뒤이어 채운다
async function loadMine() {
  if (!SERVED || mineBusy) return;
  mineBusy = true; mineError = "";
  try {
    if (!M) { M = await mineGet("/api/summary"); redrawMine(); }
    const first = !M.detail;
    M = await mineGet("/api/mine");
    if (M.pending) { setTimeout(loadMine, 15000); if (!first) { mineBusy = false; return; } }   // 재무 자료를 기다리는 동안 보던 화면을 건드리지 않는다
  } catch (e) { mineError = e.message; }
  mineBusy = false; redrawMine();
}
const onMine = () => location.hash.slice(1).split("/")[0] === "mine";
const editing = () => document.activeElement && document.activeElement.closest && document.activeElement.closest(".plan");
function redrawMine() {
  if (!onMine() || editing() || planDirty) return;
  const boxes = () => [document.scrollingElement, view, ...view.querySelectorAll("main,aside")], was = boxes().map(b => b.scrollTop);
  route();
  boxes().forEach((b, i) => { b.scrollTop = was[i] || 0; });      // 새 자료로 다시 그려도 보던 자리를 지킨다
}
let planDirty = false;
if (SERVED) setInterval(async () => {      // 내 포트폴리오를 보고 있을 때만 1분마다 잔고와 시세를 새로 받는다
  if (document.hidden || mineBusy || !M || !minePoll || !onMine()) return;
  try { const s = await mineGet("/api/summary"); Object.assign(M, s); mineError = ""; minePoll(); } catch (e) { mineError = e.message; }
}, 60000);

function mineHead(tab) {
  const eye = h("button.tag", { type: "button", "aria-pressed": String(document.body.classList.contains("veil")), onclick: () => { document.body.classList.toggle("veil"); eye.setAttribute("aria-pressed", String(document.body.classList.contains("veil"))); eye.textContent = document.body.classList.contains("veil") ? "금액 보이기" : "금액 가리기"; } }, document.body.classList.contains("veil") ? "금액 보이기" : "금액 가리기");
  return h("div.minehead", null, h("div.seg", { role: "navigation", "aria-label": "내 투자 화면" }, TABS.map(([k, n]) => h("a", { href: "#mine" + (k ? "/" + k : ""), "aria-current": k === tab && "page" }, n))),
    h("div.minestat", null, mineError ? h("span.down", null, mineError) : null, M && M.pending ? h("span.tag.on", null, "DART 재무 자료 받는 중") : null, mineBusy ? h("span.sub", null, "계산하는 중") : M ? h("span.sub", null, `${M.at} 기준`) : null, eye,
      SERVED ? h("button.tag", { type: "button", onclick: () => { loadMine(); redrawMine(); } }, "새로 받기") : null));
}
const mineFooter = () => h("footer", null, h("div", null, M.sample ? "출처: 가짜 계좌와 가짜 시세" : `출처: 토스증권 Open API(잔고, 시세, 수급), OpenDART(재무), FRED(매크로) · ${M.at}`),
  h("div", null, "조회만 하며 주문 기능은 없습니다. 내가 정한 규칙을 점검한 결과이고 투자 권유가 아닙니다."), credit());
const mineShell = (tab, cls, ...kids) => { view.className = "mine " + cls; view.replaceChildren(mineHead(tab), ...kids.flat().filter(Boolean)); };

function mine(tab = "", symbol) {
  minePoll = 0; planDirty = false;
  if (!D.mine || (D.mine.local && !SERVED)) return view.replaceChildren(h("div.soonbox", null, h("h1", null, "내 투자는 따로 열어야 보입니다"),
    h("p", null, "실제 보유 종목과 금액이 화면 파일에 남지 않도록, 이 Mac 안에서만 그때그때 받아 옵니다."), h("p.sub", null, "site 폴더의 '사이트 열기.command'를 더블클릭하면 이 화면이 채워집니다.")));
  if (!M) {
    if (!mineBusy && !mineError) loadMine();
    return view.replaceChildren(h("div.soonbox", null, h("h1", null, mineError ? "토스 자료를 받지 못했습니다" : "토스 잔고를 받는 중입니다"), h("p.sub", null, mineError || "잠시만 기다려 주세요."),
      mineError ? h("button.more", { type: "button", onclick: () => { loadMine(); redrawMine(); } }, "다시 받기") : null));
  }
  if (!M.items.length) return mineShell(tab, "", h("div.soonbox", null, h("h1", null, "보유한 종목이 없습니다")));
  if (tab && !M.detail) return mineShell(tab, "", h("div.soonbox", null, h("h1", null, mineError ? "지표를 계산하지 못했습니다" : "종목마다 2년 치 시세를 받아 계산하는 중입니다"), h("p.sub", null, mineError || "보유 종목이 많으면 처음에는 30초쯤 걸립니다.")));
  if (tab === "one") return mineOne(M.items.find(x => x.symbol === decodeURIComponent(symbol || "")) || M.items[0]);
  return ({ board: mineBoard, indicators: mineIndicators, gurus: mineGurus, macro: mineMacro }[tab] || minePortfolio)();
}

// ---------------------------------------------------------------- 내 포트폴리오
const PERIODS = [["63", "3개월"], ["126", "6개월"], ["252", "1년"]];
const BENCH = [["mine", "지금 보유 종목", "--gold"], ["kospi", "코스피", "--blue"], ["spy", "S&P 500(SPY)", "--violet"]];
function minePortfolio() {
  const V = mineView, H = M.history, hero = h("div"), tree = h("div.tree"), list = h("div"), side = h("aside.card.scrolls", { id: "right" }), box = h("div", { id: "chart", role: "img", "aria-label": "지금 보유 종목과 코스피, S&P 500을 같은 출발점에 놓고 비교한 선" }), names = h("div.vs");
  const chosen = () => M.items.find(x => x.symbol === V.chosen) || M.items[0];
  const rate = x => V.mode === "daily" ? x.dailyRate : x.plRate;
  const pick = x => { if (small()) return goOne(x); V.chosen = x.symbol; drawAll(); };
  function drawHero() {
    const T = M.totals;
    hero.replaceChildren(h("div.sub", null, `총 평가금액 · ${M.items.length}종목`), amt("div.hero.won", Math.round(T.value).toLocaleString("ko-KR"), null), h("div.facts", null,
      h("div", null, h("span", null, "총손익"), amt("b", plus(T.pl), { class: "amt " + tone(T.pl) }), move("b", T.plRate, 2)),
      h("div", null, h("span", null, "오늘"), amt("b", plus(T.daily), { class: "amt " + tone(T.daily) }), move("b", T.dailyRate, 2)),
      h("div", null, h("span", null, "산 금액"), amt("b", krw(T.purchase)), h("span", null, "환율"), h("b", null, `${M.fx.toLocaleString("ko-KR", { maximumFractionDigits: 1 })}원`))));
    const kr = M.items.filter(x => x.country === "KR").reduce((a, x) => a + x.weight, 0), by = [...M.items].sort((a, b) => b.plKrw - a.plKrw), ends = by.length > 1 ? [by[0], by[by.length - 1]] : by;
    hero.append(h("div.split", null, h("div.bar.sub", null, h("span", null, `국내 ${pct(kr, 0)}`), h("span", null, `미국 ${pct(1 - kr, 0)}`)), h("div.balance", { "aria-hidden": "true" }, h("i", { style: `flex:${kr};background:var(--gold)` }), h("i", { style: `flex:${1 - kr};background:var(--blue)` })),
      ends.map((x, i) => h("div.line", null, h("span", null, i ? "손익이 가장 낮은 종목" : "손익이 가장 높은 종목"), h("b", null, x.name, " ", amt("span", plus(x.plKrw), { class: "amt " + tone(x.plKrw) }))))));
    hero.querySelector(".hero").append(h("small", null, "원"));
  }
  const drawTree = () => treemap(tree, M.items, { size: x => x.valueKrw * x.valueKrw, move: rate, chosen: chosen(), pick, full: V.mode === "daily" ? .03 : .3, line: x => `비중 ${pct(x.weight)}`, tip: x => [`비중 ${pct(x.weight)}`, `오늘 ${signed(x.dailyRate, 2)}, 내 수익률 ${signed(x.plRate)}`] });
  const most = () => Math.max(.1, ...M.items.map(x => Math.abs(x.plRate)));
  function drawTable() {
    const top = most(), wide = Math.max(...M.items.map(x => x.weight));
    list.replaceChildren(table(["종목", "1년 주가", "현재가", "평균 단가", "내 수익률", "평가금액", "비중", "규칙 점검"], M.items.map((x, i) => {
      const d = detailOf(x), y = d && d.close && d.close.slice(-252);
      return h("tr.go", { "aria-selected": String(x === chosen()), tabindex: 0, onclick: () => pick(x), onkeydown: e => { if (e.key === "Enter") goOne(x); } },
        h("td", null, h("div.who", null, badge(x.name, i), h("div", null, h("b", null, x.name), h("span.sub", null, `${x.symbol} · ${x.country === "KR" ? "국내" : "미국"}`)))),
        h("td", null, y ? spark(y, { w: 92, h: 32, color: tint(y) }) : ""),
        h("td", null, h("b", null, cash(x.lastPrice, x.currency)), h("div", { class: tone(x.dailyRate), style: "font-size:12.5px" }, signed(x.dailyRate, 2))),
        h("td", null, cash(x.avgPrice, x.currency)),
        h("td", { style: "width:150px" }, h("div", { style: "display:grid;grid-template-columns:1fr 58px;gap:8px;align-items:center" }, diverge(x.plRate, top), move("b", x.plRate))),
        h("td", null, amt("b", krw(x.valueKrw)), amt("div", plus(x.plKrw), { class: "amt " + tone(x.plKrw), style: "font-size:12.5px" })),
        h("td", { style: "width:118px" }, h("div", { style: "display:grid;grid-template-columns:1fr 44px;gap:8px;align-items:center" }, h("span.meter", null, h("i", { style: `width:${x.weight / wide * 100}%` })), h("b", null, pct(x.weight)))),
        h("td", null, d && d.eval ? actTag(d.eval) : h("span.sub", null, d ? "자료 없음" : "계산 중")));
    }), { class: "big list3" }));
  }
  function drawSide() {
    const x = chosen(), d = detailOf(x), st = d && d.stats;
    side.replaceChildren(...[
      h("div.who", null, badge(x.name, nthOf(x), "l"), h("div", null, h("b", { style: "font-size:21px" }, x.name), h("span.sub", null, `${x.symbol} · 비중 ${pct(x.weight)}`))),
      h("div", { style: "display:flex;align-items:baseline;gap:10px;margin-top:14px" }, h("span.mega", null, cash(x.lastPrice, x.currency)), move("b", x.dailyRate, 2)),
      st ? h("div", { style: "margin:10px 0 2px" }, spark(d.close.slice(-252), { w: 334, h: 96, color: tint(d.close.slice(-252)), limit: x.avgPrice })) : null,
      st ? h("div.bar.sub", null, h("span", null, d.days[Math.max(0, d.days.length - 252)]), h("span", null, "점선은 내 평균 단가"), h("span", null, d.days[d.days.length - 1])) : null,
      h("div.strip", null, h("div", null, h("span", null, "내 수익률"), move("b", x.plRate)), h("div", null, h("span", null, "보유 수량"), amt("b", x.quantity.toLocaleString("ko-KR", { maximumFractionDigits: 4 }))), h("div", null, h("span", null, "평균 단가"), h("b", { style: "font-size:15px" }, cash(x.avgPrice, x.currency)))),
      ...(!d ? [h("p.sub", null, mineError || "지표를 계산하는 중입니다.")] : d.error ? [h("p.sub", null, d.error)] : [
        h("div.fact", null, h("div.t", null, h("span", null, "규칙 점검"), actTag(d.eval)), h("div.sub", null, d.eval.action.summary)),
        h("div.line", null, h("span", null, "하락 점수"), pips(d.eval.dipScore, 5)),
        h("div.line", null, h("span", null, "52주 고점보다"), move("b", st.fromHigh52)), h("div.line", null, h("span", null, "200일선보다"), move("b", st.vsMa200)),
        h("div.line", null, h("span", null, "지표 17개"), h("b", null, `과매도 ${d.panel.summary.oversold} · 과매수 ${d.panel.summary.overbought} · 추세 ${d.panel.summary.trend}`)),
        h("h3", null, "근거"), ...why(d.eval.reasons.plus.slice(0, 4), "✓", "yes"), ...why(d.eval.reasons.minus.slice(0, 3), "✕", "no")]),
      h("a.cta", { href: "#mine/one/" + encodeURIComponent(x.symbol) }, "차트와 매수 계획 보기"), mineFooter()].filter(Boolean));
  }
  const drawAll = () => { drawHero(); drawTree(); drawTable(); drawSide(); };
  function frame() {
    if (!H) return;
    const n = H.days.length, from = Math.max(0, n - 1 - Number(V.range));
    names.replaceChildren(...BENCH.filter(b => H[b[0]]).map(([k, t, c]) => h("div", null, h("span", null, h("i", { style: `background:var(${c});box-shadow:0 0 10px var(${c})` }), t), move("b", H[k][n - 1] / H[k][from] - 1))));
    for (const l of lines) l.line.setData(H.days.slice(from).map((d, i) => ({ time: d, value: H[l.k][from + i] / H[l.k][from] * 100 - 100 }))), l.line.glow.v = H[l.k].slice(from).map(v => v / H[l.k][from] * 100 - 100);
    chart.timeScale().fitContent();
  }
  const lines = [], left = H && H.left.length ? ` ${josa(H.left.join(", "), "은", "는")} 1년 전 시세가 없어 뺐습니다.` : "";
  const top = h("section.card.port", null, hero, h("div", { style: "display:flex;flex-direction:column;min-width:0" }, h("div.bar", null, names, H ? seg(PERIODS, V.range, k => { V.range = k; frame(); }, "비교 기간") : null), H ? box : h("p.sub", null, mineError || "지수와 비교하는 선을 계산하는 중입니다."),
    H ? h("p.sub", { style: "margin:4px 0 0" }, `지금 가진 종목과 수량을 그때도 그대로 들고 있었다고 보고 그린 선입니다. 실제 내 계좌의 과거 수익은 아니며, 환율은 지금 값입니다.${left}`) : null));
  tree.classList.toggle("many", M.items.length > 10);
  const main = h("main.scrolls", null, top, h("div.bar", { style: "margin:14px 2px 8px" }, h("span.sub", null, "칸의 넓이는 비중, 색은 등락"), seg([["daily", "오늘"], ["total", "내 수익률"]], V.mode, k => { V.mode = k; drawTree(); }, "지도 색")), tree, h("section.card.listcard", null, list));
  mineShell("", "port2", main, side);
  drawAll();
  new ResizeObserver(() => tree.isConnected && drawTree()).observe(tree);
  if (H) {
    makeChart(box, false);
    for (const [k, , c] of BENCH.filter(b => H[b[0]]).reverse()) lines.push({ k, line: glowLine(H[k], css(c), { days: H.days, area: k === "mine" ? .2 : 0, format: v => (v > 0 ? "+" : "") + v.toFixed(0) + "%" }) });
    for (const l of lines) if (l.k !== "mine") { l.line.applyOptions({ lineWidth: 1 }); l.line.glow.width = .45; }
    frame();
  }
  minePoll = drawAll;
}

// ---------------------------------------------------------------- 전략 보드
const RULES = [["하락 점수", "52주 고점보다 20% 이상 낮음, 35% 이상 낮음, RSI 35 이하, 200일선 아래, 볼린저 밴드 아래쪽 20% 안. 하나에 1점씩 0~5점"],
  ["하락이 멈추나", "MACD 막대가 0 아래에서 2일 연속 올라옴, 0 위로 바뀜, 고점보다 10% 이상 빠진 상태에서 20일선 회복, RSI 상승 다이버전스 중 하나"],
  ["과열", "RSI 70 이상이거나 200일선보다 30% 이상 높음"], ["가치 점수(국내)", "PBR 1.1배 이하, 최근 4개 분기 EPS가 지난 사업연도보다 10% 이상 많음. 하나에 1점씩 0~2점"],
  ["빚투와 수급(국내)", "신용잔고율 5% 이상이거나 20일 새 0.3%p 이상 늘면 ✕, 그만큼 줄면 ✓. 최근 5일 외국인+기관 순매수면 ✓"],
  ["판정 순서", "과열이면 추가매수 보류. 아니면 하락 점수 3점 이상이고 멈춤 신호가 있으면 분할매수 구간, 멈춤 신호가 없으면 분할매수 준비. 나머지는 보유·관망"], ["비중 상한", "한 종목 25%"]];
function mineBoard() {
  const rows = M.items.filter(x => detailOf(x) && !detailOf(x).error), bad = M.items.filter(x => (detailOf(x) || {}).error), B = M.board, grid = h("div.cards");
  const order = { buy: 0, wait: 1, hold: 2, hot: 3 };
  rows.sort((a, b) => order[detailOf(a).eval.action.code] - order[detailOf(b).eval.action.code] || b.weight - a.weight);
  const count = h("div.counts", null, [["all", ["전체", "--blue"], rows.length], ...Object.entries(ACT).map(([k, v]) => [k, v, B.counts[k]])].map(([k, [n, c], v]) => h("button.card", { type: "button", "aria-pressed": String(mineView.filter === k), style: `--c:var(${c})`, onclick: () => { mineView.filter = k; for (const b of count.children) b.setAttribute("aria-pressed", String(b.dataset.k === k)); draw(); }, "data-k": k }, h("span", null, n), h("b", null, v))));
  function draw() {
    const show = rows.filter(x => mineView.filter === "all" || detailOf(x).eval.action.code === mineView.filter);
    grid.replaceChildren(...(show.length ? show.map(x => {
      const d = detailOf(x), e = d.eval, y = d.close.slice(-126), n = e.nextLevel;
      return h("article.card.rule", { style: `--c:var(${ACT[e.action.code][1]})` },
        h("div.bar", { style: "flex-wrap:nowrap" }, h("div.who", null, badge(x.name, nthOf(x)), h("div", null, h("b", null, x.name), h("span.sub", null, `비중 ${pct(x.weight)} · 내 수익률 ${signed(x.plRate)}`))), actTag(e)),
        h("div", { style: "display:grid;grid-template-columns:minmax(0,1fr) 150px;gap:12px;align-items:end;margin:12px 0 8px" }, h("div", null, h("div.mega", { style: "font-size:27px" }, cash(x.lastPrice, x.currency)), h("div.sub", null, `고점보다 ${signed(d.stats.fromHigh52)} · 200일선보다 ${signed(d.stats.vsMa200) || "없음"}`)), spark(y, { w: 150, h: 48, color: tint(y) })),
        h("div.strip", null, h("div", null, h("span", null, "하락 점수"), pips(e.dipScore, 5)), h("div", null, h("span", null, "멈춤 신호"), h("b", { style: "font-size:15px" }, e.turning.length ? `${e.turning.length}개` : "없음")), h("div", null, h("span", null, "가치 점수"), x.country === "KR" && d.fin ? pips(e.valueScore, 2, "--mint") : h("b.sub", null, "자료 없음"))),
        h("p", { style: "min-height:42px" }, e.action.summary), h("div.reasons", null, ...why(e.reasons.plus, "✓", "yes"), ...why(e.reasons.minus, "✕", "no"), ...why(e.reasons.info, "·", "info")),
        h("div.bar.foot", null, h("span.sub", null, n ? `다음 매수선 ${cash(n.price, x.currency)} (${n.reached ? "닿음" : signed(n.gap)})` : "매수선을 정하지 않음"), h("a", { href: "#mine/one/" + encodeURIComponent(x.symbol) }, "자세히")));
    }) : [h("p.sub", null, "여기에 해당하는 종목이 없습니다.")]));
  }
  draw();
  mineShell("board", "scrollpage", title(`보유 ${rows.length}종목을 내가 정한 규칙에 대 본 결과입니다`, ["규칙은 '떨어질 때 나눠 사고 오래 보유'하는 방식에 맞춘 것입니다.", "위 칸을 누르면 그 판정만 볼 수 있고, 기준은 맨 아래에 있습니다."]), count,
    h("div.warn", null, h("b", null, "계좌 전체로 보면"), B.notes.map(t => h("div", null, "· " + t))), grid, bad.length ? h("p.sub", null, bad.map(x => `${x.name}: ${detailOf(x).error}`).join(" ")) : null,
    h("section.card", null, h("h2", null, "판단 기준"), h("dl.rules", null, RULES.flatMap(([a, b]) => [h("dt", null, a), h("dd", null, b)])), mineFooter()));
}

// ---------------------------------------------------------------- 지표 한눈에
function mineIndicators() {
  const rows = M.items.filter(x => detailOf(x) && !detailOf(x).error), groups = [...new Set(M.defs.map(d => d.group))], list = h("div.card.sheet");
  const firsts = new Set(groups.map(g => M.defs.find(d => d.group === g).key)), S = x => detailOf(x).panel.summary;
  const KEY = { oversold: x => [S(x).oversold, -S(x).overbought], overbought: x => [S(x).overbought, -S(x).oversold], weight: x => [x.weight, 0] };
  function draw() {
    const f = KEY[mineView.sort]; rows.sort((a, b) => f(b)[0] - f(a)[0] || f(b)[1] - f(a)[1] || b.weight - a.weight);
    list.replaceChildren(h("div.scroll", null, h("table.heatmap", null,
      h("thead", null, h("tr", null, h("th", null, ""), groups.map(g => h("th.g", { colspan: M.defs.filter(d => d.group === g).length }, g))), h("tr", null, h("th", null, "종목"), M.defs.map(d => hint(h("th" + (firsts.has(d.key) ? ".g" : ""), null, d.name.replace(/ \(.*\)/, "").replace("대비", "").replace(" 내 위치", "")), () => [d.name, d.def])))),
      h("tbody", null, rows.map(x => { const P = detailOf(x).panel, s = P.summary; return h("tr", null,
        h("td", null, h("a.who", { href: "#mine/one/" + encodeURIComponent(x.symbol) }, badge(x.name, nthOf(x), "s"), h("div", null, h("b", null, x.name), h("span.sub", null, `과매도 ${s.oversold} · 과매수 ${s.overbought} · ${s.trend}`)))),
        P.items.map((i, k) => hint(h("td" + (firsts.has(i.key) ? ".g" : ""), null, h("div.cell." + i.state, null, h("b", null, i.display.replace("시그널 ", "").replace(" · 0선", ", 0")), h("span", null, ["neutral", "na"].includes(i.state) ? "" : i.label))), () => [`${x.name} · ${M.defs[k].name}`, `${i.display} (${i.label === "-" ? "자료 없음" : i.label})`, i.note]))); })))));
  }
  draw();
  const most = rows[0], S0 = most && S(most), all = k => rows.filter(x => S(x)[k] >= 4).length;
  mineShell("indicators", "scrollpage", h("div.bar", null, h("div", null, title(`과매도 지표가 4개 이상인 종목은 ${all("oversold")}개, 과매수가 4개 이상인 종목은 ${all("overbought")}개입니다`, ["지표 7개로 과매도와 과매수를, 4개로 추세를, 나머지로 변동성, 거래량, 위치를 봅니다.", "칸에 마우스를 올리면 해석이 나오고, 종목 이름을 누르면 차트로 갑니다."])),
      seg([["oversold", "과매도 많은 순"], ["overbought", "과매수 많은 순"], ["weight", "비중 순"]], mineView.sort, k => { mineView.sort = k; draw(); }, "순서")),
    h("div.legend.states", null, [["oversold", "과매도"], ["overbought", "과매수"], ["bull", "상승"], ["bear", "하락"], ["special", "특이 신호"], ["neutral", "중립"]].map(([k, n]) => h("span", null, h("i.cell." + k), n))), list,
    h("div.cards", null, rows.map(x => h("a.card.read", { href: "#mine/one/" + encodeURIComponent(x.symbol) }, h("b", null, x.name), h("p.sub", null, S(x).comment)))),
    h("section.card", null, h("h2", null, "지표 설명과 기준"), h("dl.rules", null, M.defs.flatMap(d => [h("dt", null, d.name), h("dd", null, d.def)])),
      h("p.sub", null, "과매도와 과매수는 싸졌다, 비싸졌다를 알려 줄 뿐 바닥과 천장을 확인해 주지 않습니다. 강한 하락에서는 과매도가 오래 이어집니다. 그래서 추세 지표와 함께 봅니다."), mineFooter()));
}

// ---------------------------------------------------------------- 투자 대가 관점
const checkRow = c => h("div.why1." + (c.ok === true ? "yes" : c.ok === false ? "no" : "info"), null, h("i", null, c.ok === true ? "✓" : c.ok === false ? "✕" : "?"), h("span", null, c.text));
const vTag = g => h("span.tag.v-" + g.verdict, null, g.label);
function mineGurus() {
  const rows = M.items.filter(x => detailOf(x) && !detailOf(x).error), P = M.guruSummary, side = h("aside.card.scrolls", { id: "right" });
  if (!rows.length) return mineShell("gurus", "", h("div.soonbox", null, h("h1", null, "시세를 받은 종목이 없습니다")));
  let at = mineView.cell && rows.some(x => x.symbol === mineView.cell[0]) ? mineView.cell : [rows[0].symbol, M.gurus[0].key];
  const grid = h("div");
  const SHORT = { like: "좋음", neutral: "중립", avoid: "피함", na: "없음" };
  function draw() {
    const x = rows.find(r => r.symbol === at[0]), G = detailOf(x).gurus, g = G.find(y => y.key === at[1]), about = M.gurus.find(y => y.key === at[1]);
    grid.replaceChildren(h("div.scroll", null, h("table.matrix", null, h("thead", null, h("tr", null, h("th", null, "종목"), P.perGuru.map(p => h("th", null, h("b", null, p.name), h("span.sub", null, p.motto), h("span.share", { "aria-label": `좋음 ${p.counts.like}, 중립 ${p.counts.neutral}, 피함 ${p.counts.avoid}` }, ["like", "neutral", "avoid", "na"].map(k => p.counts[k] ? h("i.v-" + k, { style: `flex:${p.counts[k]}` }) : null)))))),
      h("tbody", null, rows.map(r => h("tr", null, h("td", null, h("div.who", null, badge(r.name, nthOf(r), "s"), h("div", null, h("b", null, r.name), h("span.sub", null, `비중 ${pct(r.weight)}`)))),
        detailOf(r).gurus.map(v => h("td", null, h("button.v-" + v.verdict, { type: "button", "aria-pressed": String(r.symbol === at[0] && v.key === at[1]), "aria-label": `${r.name}, ${v.name}: ${v.label}`, onclick: () => { at = mineView.cell = [r.symbol, v.key]; draw(); if (small()) side.scrollIntoView({ behavior: "smooth" }); } }, v.key === "weinstein" && v.stage ? `${v.stage}단계` : SHORT[v.verdict])))))))));
    side.replaceChildren(h("div.sub", null, x.name), h("div", { style: "display:flex;align-items:center;gap:10px;margin:2px 0 4px" }, h("span.mega", null, g.name), vTag(g)), h("p", null, g.comment), ...g.checks.map(checkRow),
      h("h3", null, `${about.name} 관점이란`), h("p.sub", null, `${about.motto}. ${about.desc}`), h("h3", null, "이 종목을 보는 다른 관점"), ...G.filter(y => y !== g).map(y => h("div.line", null, h("span", null, y.name), vTag(y))), mineFooter());
    side.scrollTop = 0;
  }
  draw();
  const like = x => detailOf(x).gurus.filter(g => g.verdict === "like").length, best = [...rows].sort((a, b) => like(b) - like(a))[0];
  mineShell("gurus", "port2", h("main.scrolls", null, title(`${josa(best.name, "이", "가")} 아홉 관점 중 ${like(best)}곳에서 가장 많이 좋게 나옵니다`, ["투자자들이 공개적으로 밝혀 온 원칙을 여기 있는 자료로 확인할 수 있게 단순하게 바꾼 규칙입니다. 본인들의 의견이나 추천이 아닙니다.", "관점끼리 갈리는 것이 정상입니다. 칸을 누르면 오른쪽에 근거가 나옵니다.", "재무 숫자는 국내 종목만 DART에서 가져오므로 미국 종목과 ETF의 가치 관점은 '없음'이 많습니다."]),
    h("section.card", { style: "margin:12px 0 14px" }, grid),
    P.conflicts.length ? h("div.warn", { style: "margin-bottom:14px" }, h("b", null, "관점이 크게 갈리는 종목"), P.conflicts.map(c => h("div", null, `· ${c.name}: 좋음 ${c.like.join(", ")} / 피함 ${c.avoid.join(", ")}`))) : null,
    h("div.cards", null, P.sections.map(s => h("section.card", null, h("h2", null, s.name), ...s.checks.map(checkRow), h("p.sub", null, s.comment))))), side);
}

// ---------------------------------------------------------------- 매크로
const MAC = { netliq: v => v.toFixed(2) + "조 달러", dgs10: v => v.toFixed(2) + "%", t10y2y: v => (v > 0 ? "+" : "") + v.toFixed(2) + "%p", hy: v => v.toFixed(2) + "%", vix: v => v.toFixed(1), dxy: v => v.toFixed(1), usdkrw: v => krw(v), soxx: v => "$" + v.toFixed(2), kospi: v => v.toLocaleString("ko-KR", { maximumFractionDigits: 0 }), spx: v => "$" + v.toFixed(2), kospi_foreign: v => (v > 0 ? "+" : "") + v.toFixed(1) + "조원" };
const MAC_COLOR = { good: "--mint", bad: "--gold", fear: "--violet", neutral: "--blue", na: "--gray" };
const MAC_RULES = [["순유동성", "연준 총자산에서 재무부 계좌와 역레포를 뺀 값. 3개월 새 1% 이상 늘면 우호, 1% 이상 줄면 비우호"], ["10년 국채금리", "3개월 새 0.5%p 이상 오르면 비우호, 그만큼 내리면 우호"], ["장단기 금리차", "지금 역전이거나 1년 안에 역전됐다가 풀렸으면 비우호"], ["하이일드 스프레드", "5% 이상이거나 3개월 새 1%p 이상 벌어지면 비우호, 3.5% 이하이면서 줄고 있으면 우호"], ["VIX", "20 아래 우호, 20~30 중립, 30 이상 공포"],
  ["달러, 원/달러", "3개월 새 3% 이상 오르면 비우호, 그만큼 내리면 우호"], ["SOXX, 코스피, S&P 500", "200일선 위이고 200일선도 오르면 우호, 아래이고 내리면 비우호"], ["코스피 외국인", "최근 20거래일 순매수면 우호, 순매도면 비우호"], ["종합", "우호 개수에서 비우호와 공포 개수를 뺀 값이 3 이상이면 우호, -3 이하이면 비우호, 그 사이는 중립. 지표를 절반도 못 받으면 판단하지 않음"]];
function mineMacro() {
  const { items, regime: R } = M.macro, n = k => items.filter(i => (k === "bad" ? ["bad", "fear"] : [k]).includes(i.status)).length;
  const change = c => !c || c.value === null ? "" : `${c.period} ${c.kind === "pct" ? signed(c.value) : (c.value > 0 ? "+" : "") + c.value.toFixed(2) + "%p"}`;
  const card = i => { const c = `var(${MAC_COLOR[i.status]})`, f = MAC[i.key]; return h("section.card.ind", { style: `--c:${c}` }, h("div.bar", { style: "flex-wrap:nowrap" }, h("div", null, h("span.sub", { style: "display:block;font-size:12px" }, i.group), h("b", null, i.name)), h("span.tag", { style: `background:color-mix(in srgb,${c} 20%,transparent);color:color-mix(in srgb,${c} 70%,#fff)` }, i.statusLabel)),
    h("div", { style: "display:flex;align-items:baseline;gap:10px;margin:8px 0 6px" }, h("span.mega", { style: "font-size:30px" }, i.value === null ? "없음" : f(i.value)), h("span.sub", null, change(i.change))), i.series.length > 1 ? spark(i.series.map(p => p.value), { w: 340, h: 84, color: c, stretch: true }) : null,
    i.series.length > 1 ? h("div.bar.sub", { style: "margin-top:4px" }, h("span", null, i.series[0].date), h("span", null, i.date)) : null, h("p", null, i.now), i.why ? h("details", null, h("summary.sub", null, "왜 보나"), h("p.sub", null, i.why)) : null); };
  const bar = [["good", "우호", "--mint"], ["neutral", "중립", "--blue"], ["bad", "비우호", "--gold"], ["na", "자료 없음", "--gray"]].filter(x => n(x[0]));
  mineShell("macro", "scrollpage", h("section.card.regime", null, h("div", null, h("div.sub", null, "11개 지표를 더한 결과"), h("div.hero", { style: `color:color-mix(in srgb,var(${MAC_COLOR[R.code]}) 62%,#fff);text-shadow:0 0 34px color-mix(in srgb,var(${MAC_COLOR[R.code]}) 60%,transparent)` }, R.label)),
      h("div", null, title(R.comment, ["지표마다 정해 둔 기준으로 우호, 중립, 비우호를 나누고 개수를 셉니다. 시장 예측이 아닙니다.", "시장 메뉴의 TAQ 비중과는 따로 계산하는 참고 자료입니다."]), h("div.balance", { "aria-hidden": "true" }, bar.map(([k, , c]) => h("i", { style: `flex:${n(k)};background:var(${c});box-shadow:0 0 14px color-mix(in srgb,var(${c}) 55%,transparent)` }))), h("div.legend", null, bar.map(([k, t, c]) => h("span", null, h("i", { style: `background:var(${c})` }), `${t} ${n(k)}개`))), R.notes.map(t => h("div.warn", null, t)))),
    h("div.cards", null, items.map(card)),
    h("section.card", null, h("h2", null, "판단 기준"), h("dl.rules", null, MAC_RULES.flatMap(([a, b]) => [h("dt", null, a), h("dd", null, b)])), mineFooter()));
}

// ---------------------------------------------------------------- 보유 종목 하나: 차트, 규칙, 매수 계획
const OSC = { rsi: ["RSI", [["rsi", "RSI", "--blue"]], 70, 30, "30 아래 과매도, 70 위 과매수"], stoch: ["스토캐스틱", [["stochK", "%K", "--blue"], ["stochD", "%D", "--gold"]], 80, 20, "20 아래 과매도, 80 위 과매수. %K가 %D를 위로 뚫으면 반등 신호"], willr: ["윌리엄스 %R", [["willr", "%R", "--blue"]], -20, -80, "-80 아래 과매도, -20 위 과매수"],
  cci: ["CCI", [["cci", "CCI", "--blue"]], 100, -100, "-100 아래 과매도, 100 위 과매수"], mfi: ["MFI", [["mfi", "MFI", "--blue"]], 80, 20, "거래대금까지 본 RSI. 20 아래 과매도, 80 위 과매수"], adx: ["ADX", [["adx", "ADX", "--gray"], ["pdi", "+DI", "--up"], ["mdi", "-DI", "--down"]], 25, 20, "ADX 25 위면 추세가 뚜렷함. +DI가 -DI 위면 상승 추세"] };
const MAS = [["ma20", "20일", "--gold"], ["ma60", "60일", "--mint"], ["ma120", "120일", "--violet"], ["ma200", "200일", "--gray"]];
function mineOne(x) {
  const d = detailOf(x), V = mineView, cur = x.currency, left = h("aside.card.scrolls", { id: "left" }, h("h2", null, "내 종목", h("a.sub", { href: "#mine" }, "전체 보기")), M.items.map((y, i) => { const e = (detailOf(y) || {}).eval; return h("button.pick", { type: "button", "aria-pressed": String(y === x), onclick: () => goOne(y) }, badge(y.name, i, "s"), h("span.n", null, h("b", null, y.name), h("span.sub", null, e ? e.action.label : "자료 없음")), h("span.v", null, move("b", y.plRate), h("span.sub", null, pct(y.weight)))); }));
  const jump = h("select.pickstock", { "aria-label": "종목 고르기", onchange: e => { location.hash = "mine/one/" + encodeURIComponent(e.target.value); } }, M.items.map(y => h("option", { value: y.symbol, selected: y === x }, y.name)));
  if (!d || d.error) return mineShell("one", "stock one", left, h("main", null, jump, h("h1", null, x.name), h("p", null, (d && d.error) || "자료가 없습니다.")), h("aside.card", { id: "right" }, mineFooter()));
  const st = d.stats, e = d.eval, n = d.days.length, box = h("div", { id: "chart", role: "img", "aria-label": `${x.name} 주가와 지표 차트` }), read = h("div", { id: "read" }), oscNote = h("span.sub");
  const plan = { thesis: "", breakConditions: "", levels: [], ...(d.plan ? structuredClone(d.plan) : {}) };
  const val = (D.stocks && D.stocks.items || []).find(s => s.code === x.symbol && !s.error);
  let series = {}, marks = [];
  const at = (k, i) => (d.lines[k] || [])[i], num = v => v === null || v === undefined ? "없음" : v.toFixed(Math.abs(v) < 10 ? 1 : 0);
  const showDay = i => read.replaceChildren(h("b", null, d.days[i]), " · 종가 ", h("b", null, cash(d.close[i], cur)), ` · 거래량 ${Math.round(d.volume[i]).toLocaleString("ko-KR")}`, ...OSC[V.osc][1].map(([k, t]) => ` · ${t} ${num(at(k, i))}`));
  const dots = k => d.days.map((t, i) => at(k, i) === null || at(k, i) === undefined ? { time: t } : { time: t, value: at(k, i) });
  const price = v => cur === "USD" ? v.toFixed(2) : Math.round(v).toLocaleString("ko-KR"), priced = { priceFormat: { type: "custom", minMove: .01, formatter: price } };
  function plot() {
    if (chart) chart.remove();
    makeChart(box, false); series = {};
    const thin = (k, color, pane = 0, more = {}) => { const l = chart.addSeries(LC.LineSeries, { color: css(color), lineWidth: 1, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false, ...more }, pane); l.setData(dots(k)); return l; };
    if (V.lines.ma) MAS.forEach(([k, , c]) => thin(k, c, 0, priced));
    if (V.lines.bb) ["bbUpper", "bbLower"].forEach(k => thin(k, "--dim", 0, { lineStyle: 2, ...priced }));
    series.main = glowLine(d.close, "#8fc0ff", { days: d.days, area: .2, format: price });
    marks = []; drawMarks();
    const vol = chart.addSeries(LC.HistogramSeries, { priceLineVisible: false, lastValueVisible: false, priceFormat: { type: "custom", minMove: 1, formatter: v => v >= 1e4 ? Math.round(v / 1e4).toLocaleString("ko-KR") + "만" : v.toFixed(0) } }, 1);
    vol.setData(d.days.map((t, i) => ({ time: t, value: d.volume[i], color: css(i && d.close[i] < d.close[i - 1] ? "--down" : "--up") + "99" })));
    const [, lines, hi, lo] = OSC[V.osc], plain = { priceFormat: { type: "custom", minMove: .01, formatter: v => v.toFixed(0) } };
    const osc = lines.map(([k, , c]) => thin(k, c, 2, { lineWidth: 2, ...plain }));
    [hi, lo].forEach(v => osc[0].createPriceLine({ price: v, color: "#7d8596", lineWidth: 1, lineStyle: 2, axisLabelVisible: true, title: "" }));
    const fine = { priceFormat: { type: "custom", minMove: .0001, formatter: v => Math.abs(v) >= 100 ? Math.round(v).toLocaleString("ko-KR") : v.toFixed(1) } };
    const hist = chart.addSeries(LC.HistogramSeries, { priceLineVisible: false, lastValueVisible: false, ...fine }, 3);
    hist.setData(d.days.map((t, i) => at("hist", i) === null ? { time: t } : { time: t, value: at("hist", i), color: css(at("hist", i) < 0 ? "--down" : "--up") + "aa" }));
    thin("macd", "--blue", 3, { lineWidth: 2, ...fine }); thin("signal", "--gold", 3, fine);
    [6, 1.1, 1.7, 1.7].forEach((f, i) => chart.panes()[i].setStretchFactor(f));
    chart.subscribeCrosshairMove(p => { const i = p.time ? d.days.indexOf(p.time) : -1; showDay(i < 0 ? n - 1 : i); });
    oscNote.textContent = OSC[V.osc][4]; span(V.range); showDay(n - 1);
  }
  function drawMarks() {
    marks.forEach(p => series.main.removePriceLine(p)); marks = [];
    const put = (price, color, name) => marks.push(series.main.createPriceLine({ price, color: css(color), lineWidth: 1, lineStyle: 2, axisLabelVisible: true, title: name }));
    if (V.lines.plan) { put(x.avgPrice, "--gray", "평단"); plan.levels.filter(l => l.price > 0).forEach((l, i) => put(l.price, l.done ? "--dim" : "--mint", `${i + 1}차`)); }
  }
  const span = k => chart.timeScale().setVisibleLogicalRange({ from: Math.max(0, n - 1 - Number(k)), to: n - 1 });
  const toggle = (k, name) => { const b = h("button", { type: "button", "aria-pressed": String(V.lines[k]), onclick: () => { V.lines[k] = !V.lines[k]; b.setAttribute("aria-pressed", String(V.lines[k])); plot(); } }, name); return b; };

  // 위: 큰 숫자와 요약
  const head = h("section.card.onehead", null, h("div", null, h("div.who", null, badge(x.name, nthOf(x), "l"), h("div", null, h("b", { style: "font-size:23px" }, x.name), h("span.sub", null, `${x.symbol} · ${x.country === "KR" ? "국내" : "미국"} · 비중 ${pct(x.weight)}`))), h("div", { style: "display:flex;align-items:baseline;gap:9px;margin-top:12px" }, h("span.mega", null, cash(x.lastPrice, cur)), move("b", x.dailyRate, 2))),
    h("div", null, h("div.sub", null, "내 수익률"), h("div.hero", { class: "hero " + tone(x.plRate), style: `font-size:62px;text-shadow:0 0 34px color-mix(in srgb,var(--${x.plRate < 0 ? "down" : "up"}) 55%,transparent)` }, (x.plRate > 0 ? "+" : "") + (x.plRate * 100).toFixed(1), h("small", null, "%")), h("div.sub", null, "평단 ", h("b", null, cash(x.avgPrice, cur)), " · ", amt("b", plus(x.plKrw), { class: "amt " + tone(x.plKrw) }))),
    h("div.grid6.wide", null, [["52주 고점보다", signed(st.fromHigh52), `고점 ${cash(st.high52, cur)}`, st.fromHigh52], ["200일선보다", signed(st.vsMa200) || "없음", st.ma200 ? `200일선 ${cash(st.ma200, cur)}` : "200일이 안 됨", st.vsMa200], ["RSI(14일)", num(st.rsi), st.rsi <= 30 ? "과매도" : st.rsi >= 70 ? "과매수" : "보통", 0], ["볼린저 위치", st.percentB === null ? "없음" : pct(st.percentB, 0), "0% 아래, 100% 위", 0], ["하루 변동폭(ATR)", pct(st.atrPct), st.atr ? cash(st.atr, cur) : "", 0], ["2년 최대 낙폭", signed(st.mdd), `${st.since}부터`, st.mdd]].map(([a, b, c, t]) => h("div", null, h("span.sub", null, a), h("b", { class: tone(t) }, b), h("span.sub", null, c)))));
  const chartCard = h("section.card.chartcard", null, h("div.bar", null, h("div.seg", { role: "group", "aria-label": "차트에 겹칠 선" }, toggle("ma", "이동평균"), toggle("bb", "볼린저 밴드"), toggle("plan", "평단과 매수선")), seg([["63", "3개월"], ["126", "6개월"], ["252", "1년"], ["499", "2년"]], V.range, k => { V.range = k; span(k); }, "차트 기간")),
    h("div.legend", { style: "margin:8px 0 2px" }, V.lines.ma ? MAS.map(([, t, c]) => h("span", null, h("i", { style: `background:var(${c})` }), t)) : null), read, box,
    h("div.bar", { style: "margin-top:8px" }, seg(Object.entries(OSC).map(([k, o]) => [k, o[0]]), V.osc, k => { V.osc = k; plot(); }, "아래 지표"), oscNote), h("p.sub", null, "위에서부터 주가, 거래량, 고른 지표, MACD입니다. MACD 막대가 0 위로 올라오면 하락하던 힘이 약해졌다는 뜻입니다."));

  // 가운데: 지표 17개와 작은 그림 넷
  const chips = h("section.card", null, h("h2", null, "지표 17개", h("span.sub", null, `과매도 ${d.panel.summary.oversold} · 과매수 ${d.panel.summary.overbought} · 추세 ${d.panel.summary.trend}`)), h("p", { style: "margin-top:-2px" }, d.panel.summary.comment), h("div.chips17", null, d.panel.items.map((i, k) => hint(h("div.cell." + i.state, null, h("span", null, M.defs[k].name.replace(/ \(.*\)/, "")), h("b", null, i.display)), () => [M.defs[k].name, i.note, M.defs[k].def]))));
  const pic = (name, now, note, v, color, t) => h("section.card", null, h("div.bar", null, h("span", null, name), h("b", { class: tone(t || 0), style: "font-size:17px" }, now)), v && v.length > 1 ? h("div", { style: "margin:8px 0 4px" }, spark(v, { w: 300, h: 66, color: `var(${color})`, stretch: true })) : null, h("p.sub", { style: "margin:4px 0 0" }, note));
  const seen = k => d.lines[k].slice(-252).filter(v => v !== null), OBV = { accumulation: "매집", distribution: "분산", aligned: "같은 방향" };
  const pics = h("div.cards.four", null, pic(`${st.index}와 비교한 힘`, st.rs6 === null ? "없음" : signed(st.rs6), "6개월 동안 시장보다 얼마나 더 올랐는지. 선이 오르면 시장보다 강한 것", seen("rs"), "--violet", st.rs6), pic("거래량 누적(OBV)", OBV[st.obvTrend] || "없음", "주가는 내리는데 이 선이 오르면 매집, 반대면 분산으로 봅니다", seen("obv"), "--blue"),
    d.credit ? pic("신용잔고율", pct(st.credit.rate, 2), `20일 새 ${(st.credit.change20 > 0 ? "+" : "") + (st.credit.change20 * 100).toFixed(2)}%p. 높거나 늘면 하락 때 반대매매 위험`, d.credit.map(r => r.value), "--gold") : null, d.short ? pic("공매도 비중", pct(st.short.avg20), "그날 거래량 중 공매도. 숫자는 20일 평균", d.short.map(r => r.value), "--gray") : null);

  // 내 전략: 투자 논리와 분할매수 계획
  const box2 = h("section.card.plan"), msg = h("span.sub"), round = p => cur === "USD" ? Math.round(p * 100) / 100 : Math.round(p / 10) * 10, dirty = () => { planDirty = true; msg.textContent = "아직 저장하지 않았습니다"; };
  function drawPlan() {
    const bps = d.fin && d.fin.bps, refs = [["200일선", st.ma200], ["볼린저 아래", st.bbLower], ["52주 저점", st.low52], ["고점 -30%", st.high52 * .7], ["고점 -40%", st.high52 * .6], ["PBR 1배", bps], ["-1.5 ATR", st.atr && st.last - 1.5 * st.atr], ["-3 ATR", st.atr && st.last - 3 * st.atr]].filter(r => r[1] > 0);
    const add = (price, note) => { if (plan.levels.length < 10) { plan.levels.push({ price: round(price), amount: 0, note, done: false }); dirty(); drawPlan(); drawMarks(); } };
    const sum = f => plan.levels.filter(f).reduce((a, l) => a + (l.amount || 0), 0), foot = h("div.strip"), tally = () => foot.replaceChildren(...[["계획 총액", krw(sum(() => true))], ["샀음", krw(sum(l => l.done))], ["남음", krw(sum(l => !l.done))]].map(([a, b]) => h("div", null, h("span", null, a), amt("b", b))));
    const area = (k, name, eg) => h("label.area", null, h("span.sub", null, name), h("textarea", { rows: 3, maxlength: 3000, placeholder: eg, oninput: ev => { plan[k] = ev.target.value; dirty(); } }, plan[k]));
    tally();
    box2.replaceChildren(h("h2", null, "내 전략", h("span.sub", null, d.plan && d.plan.updatedAt ? `${d.plan.updatedAt} 저장` : "저장한 내용 없음")), h("div.two", null, area("thesis", "왜 이 종목을 오래 들고 가나", "예: 점유율이 회복되고 있다"), area("breakConditions", "이런 일이 생기면 다시 판단한다(주가가 아니라 사실로)", "예: 두 분기 연속 이익이 줄었다")),
      h("h3", null, "분할매수 계획"), plan.levels.length ? table(["차수", "가격", "지금 주가보다", "금액(원)", "메모", "상태", "샀음", ""], plan.levels.map((l, i) => {
        const gap = h("td"), state = h("td"), fresh = () => { gap.replaceChildren(l.price > 0 ? move("b", l.price / st.last - 1) : ""); state.replaceChildren(h("span.tag" + (l.done ? "" : st.last <= l.price ? ".on" : ".ok"), null, l.done ? "샀음" : st.last <= l.price ? "닿음" : "대기")); };
        fresh();
        return h("tr", null, h("td", null, `${i + 1}차`), h("td", null, h("input", { type: "number", min: 0, step: "any", value: l.price, "aria-label": `${i + 1}차 가격`, oninput: ev => { l.price = Number(ev.target.value); fresh(); dirty(); drawMarks(); } })), gap, h("td", null, h("input.amt", { type: "number", min: 0, step: "any", value: l.amount, "aria-label": `${i + 1}차 금액`, oninput: ev => { l.amount = Number(ev.target.value); tally(); dirty(); } })), h("td", null, h("input", { type: "text", maxlength: 200, value: l.note, "aria-label": `${i + 1}차 메모`, oninput: ev => { l.note = ev.target.value; dirty(); } })), state,
          h("td", null, h("input", { type: "checkbox", checked: l.done, "aria-label": `${i + 1}차를 샀음`, onchange: ev => { l.done = ev.target.checked; fresh(); tally(); dirty(); drawMarks(); } })), h("td", null, h("button.tag", { type: "button", onclick: () => { plan.levels.splice(i, 1); dirty(); drawPlan(); drawMarks(); } }, "지우기")));
      })) : h("p.sub", null, "아직 정한 매수선이 없습니다. 아래에서 참고 가격을 누르면 한 줄 추가됩니다."),
      h("div.refs", null, h("span.sub", null, "참고 가격 넣기"), refs.map(([t, p]) => h("button.tag", { type: "button", onclick: () => add(p, t) }, `${t} ${cash(p, cur)}`)), h("button.tag", { type: "button", onclick: () => add(st.last * .9, "") }, "빈 줄 추가")), ...(plan.levels.length ? [foot] : []),
      h("div.bar", { style: "margin-top:12px;justify-content:flex-start" }, h("button.cta.fit", { type: "button", disabled: !SERVED, onclick: save }, "저장"), msg), h("p.sub", null, SERVED ? "이 Mac의 site/data/strategies.json 파일에만 저장됩니다. ATR은 하루 평균 변동폭이라, 매수선 간격이 이보다 좁으면 하루 이틀 흔들림에 계획이 다 쓰일 수 있습니다." : "예시 화면에서는 저장되지 않습니다."));
  }
  async function save() {
    try {
      const body = { ...plan, levels: plan.levels.filter(l => l.price > 0) };
      d.plan = await mineGet("/api/strategy/" + encodeURIComponent(x.symbol), { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
      Object.assign(plan, structuredClone(d.plan)); planDirty = false; document.activeElement.blur(); drawPlan(); drawMarks(); msg.textContent = "저장했습니다"; loadMine();
    } catch (err) { msg.textContent = "저장하지 못했습니다: " + err.message; }
  }

  // 오른쪽: 규칙 점검, 수급, 재무, 대가
  const F = d.fin, flowBars = (k, name) => { const v = d.flows.map(r => r[k] || 0), top = Math.max(...v.map(Math.abs), 1), total = d.flowSums[k]; return [h("div.bar", { style: "margin-top:10px" }, h("span", null, name), h("b", { class: tone(total) }, `20일 ${(total > 0 ? "+" : "") + Math.round(total).toLocaleString("ko-KR")}주`)), s("svg", { viewBox: "0 0 300 56", width: "100%", height: 56, "aria-hidden": "true" }, s("line", { x1: 0, x2: 300, y1: 28, y2: 28, stroke: "#fff", "stroke-opacity": .14 }), v.map((a, i) => hint(s("rect", { x: i * 300 / v.length + 1, width: 300 / v.length - 2, y: a >= 0 ? 28 - a / top * 26 : 28, height: Math.max(1, Math.abs(a) / top * 26), rx: 1.5, style: `fill:var(--${a >= 0 ? "up" : "down"})` }), () => [d.flows[i].date, `${name} ${Math.round(a).toLocaleString("ko-KR")}주`])))]; };
  const right = h("aside.card.scrolls", { id: "right" }, h("h2", null, "규칙 점검", actTag(e)), h("p", null, e.action.summary), h("div.line", null, h("span", null, "하락 점수"), pips(e.dipScore, 5)), ...e.dips.map(c => checkRow({ ok: c.ok, text: `${c.name} (지금 ${c.now})` })),
    h("h3", null, "하락이 멈추나"), ...(e.turning.length ? why(e.turning, "✓", "yes") : why(["멈춤 신호가 아직 없습니다"], "✕", "no")), h("h3", null, "그 밖의 근거"), ...why(e.reasons.plus.filter(t => !e.turning.includes(t) && !e.dips.some(c => t.startsWith(c.name))), "✓", "yes"), ...why(e.reasons.minus, "✕", "no"), ...why(e.reasons.info, "·", "info"),
    ...(d.flows && d.flows.length ? [h("h3", null, "외국인과 기관(최근 30일)"), ...flowBars("foreigner", "외국인"), ...flowBars("institution", "기관")] : []),
    ...(F ? [h("h3", null, "재무 숫자(DART)"), h("div.grid6.two", null, [["PER", times(F.per) || "적자"], ["PBR", times(F.pbr)], ["ROE", F.roe_hist.length ? F.roe_hist[F.roe_hist.length - 1].toFixed(1) + "%" : ""], ["영업이익률", F.opm === null ? "" : F.opm.toFixed(1) + "%"], ["부채비율", F.debt === null ? "" : F.debt.toFixed(0) + "%"], ["당좌비율", F.quick === null ? "" : F.quick.toFixed(0) + "%"]].map(([a, b]) => h("div", null, h("span.sub", null, a), h("b", null, b || "없음")))), h("p.sub", null, `${F.asOf}까지의 최근 4개 분기, ROE는 지난 사업연도입니다. 증권사 목표가와 추정치는 넣지 않았습니다.`)] : []), val ? h("a.cta", { href: "#stock/" + x.symbol }, "이 회사의 가치평가 보기") : null,
    h("h3", null, "투자 대가 관점"), ...d.gurus.map(g => h("div.line", null, h("span", null, g.name), vTag(g))), mineFooter());
  mineShell("one", "stock one", left, h("main.scrolls", null, jump, head, chartCard, chips, pics, box2), right);
  drawPlan(); plot();
}
