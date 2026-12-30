// ---------------------------------------------------------------- 종목 가치평가
const won = v => v === null || v === undefined ? "" : Math.abs(v) >= 1e12 ? (v / 1e12).toLocaleString("ko-KR", { maximumFractionDigits: 1 }) + "조" : Math.round(v / 1e8).toLocaleString("ko-KR") + "억";
const krw = v => Math.round(v).toLocaleString("ko-KR") + "원";
const about = v => v > 0 ? krw(Number(v.toPrecision(3))) : "0원 이하";   // 가정으로 계산한 값은 세 자리까지만 뜻이 있다
const times = v => v === null || v === undefined ? "" : v.toFixed(1) + "배";
const BASE_KO = { ttm: "최근 4개 분기", avg: "3년 평균" };

const dayMove = x => x.prev ? x.price / x.prev - 1 : null;
const yearClose = x => x.chart.close.slice(-51);                        // 5거래일 간격이라 51개가 약 1년
const place5 = (k, now) => !k || now === null ? null : Math.max(0, Math.min(1, (now - k.lo) / (k.hi - k.lo || 1)));
const inBand = p => p === null ? h("span.sub", null, "없음") : h("div.pos", null, h("i", { style: `left:${p * 100}%` }));

function stock(arg) {
  const T = D.stocks;
  if (!T || T.error || !T.items.length) return view.replaceChildren(h("div.soonbox", null, h("h1", null, "종목 자료가 없습니다"), h("p.sub", null, (T && T.error) || "")));
  const one = T.items.find(x => x.code === arg);
  return one ? stockOne(T, one) : stockList(T);
}

// ---------------------------------------------------------------- 종목 전체: 시가총액 지도와 순위표
// 넓이가 값에 비례하는 네모들. 가로세로 비율이 1에 가깝도록 한 줄씩 채운다
function squares(values, W, H) {
  const total = values.reduce((a, b) => a + b, 0), area = values.map(v => v / total * W * H), out = [];
  let x = 0, y = 0, w = W, ht = H, i = 0;
  while (i < area.length) {
    const side = Math.min(w, ht), worst = r => { const t = r.reduce((a, b) => a + b, 0), d = t / side; return Math.max(...r.map(v => Math.max(d / (v / d), (v / d) / d))); };
    let row = [area[i]], j = i + 1;
    while (j < area.length && worst([...row, area[j]]) <= worst(row)) row.push(area[j++]);
    const d = row.reduce((a, b) => a + b, 0) / side; let at = 0;
    for (const v of row) { out.push(w >= ht ? [x, y + at, d, v / d] : [x + at, y, v / d, d]); at += v / d; }
    if (w >= ht) { x += d; w -= d; } else { y += d; ht -= d; }
    i = j;
  }
  return out;
}

const ruler = document.createElement("canvas").getContext("2d");
function textWidth(t) { ruler.font = `700 100px ${getComputedStyle(document.body).fontFamily}`; return ruler.measureText(t).width / 100; }   // 글자 크기 1px 일 때의 폭

// 네모 지도. 넓이는 size 의 제곱근, 색은 move(등락률)이고 full 이상이면 가장 진하다
function treemap(tree, by, { size, move: rate, chosen, pick, line, tip: more, full = .03 }) {
  const W = tree.clientWidth, H = tree.clientHeight, G = 3;
  if (!W || !H) return;
  tree.replaceChildren(...squares(by.map(x => Math.sqrt(size(x))), W, H).map(([x, y, w, ht], i) => {
    const c = by[i], m = rate(c), k = Math.round(Math.min(1, Math.abs(m || 0) / full) * 62) + (m ? 34 : 0), col = `color-mix(in oklab,var(--${m < 0 ? "down" : "up"}) ${k}%,#262a34)`;
    const tight = w < 110 || ht < 80, room = w - G - (tight ? 18 : 36), whole = room / textWidth(c.name) * .98;
    const two = whole < 15 && ht > 76, big = Math.max(11, Math.min(46, two ? Math.min(16, whole * 1.75) : whole, ht * .24)), show = room > 24 && ht > 34;
    return hint(h("button.tile", { type: "button", "aria-pressed": String(c === chosen), "aria-label": `${c.name} ${signed(m, 2)}`, onclick: () => pick(c),
      style: `left:${x + G / 2}px;top:${y + G / 2}px;width:${w - G}px;height:${ht - G}px;${tight ? "padding:7px 8px;" : ""}background:radial-gradient(130% 120% at 82% 100%,color-mix(in oklab,${col} 92%,#fff),color-mix(in oklab,${col} 86%,#0a0b12) 45%,color-mix(in oklab,${col} 60%,#0a0b12));` },
      show ? [h("b", { style: `font-size:${big}px${two ? ";white-space:normal;word-break:break-all" : ""}` }, c.name), h("span", { style: `font-size:${Math.max(11, big * .5)}px;font-weight:700;margin-top:${big * .12}px` }, signed(m, 2)), ht > 130 && w > 130 ? h("span", { style: "font-size:13px;opacity:.86;margin-top:5px" }, line(c)) : null] : null),
      () => [c.name, ...more(c)]);
  }));
}

function stockList(T) {
  const ok = T.items.filter(x => !x.error), num = new Map(T.items.map((x, i) => [x, i]));
  const g = x => x.implied && x.implied.ttm !== null ? x.implied.ttm : null, hp = x => x.health ? x.health.total : null;
  const SORT = { cap: ["시가총액", x => x.cap], day: ["하루 등락", dayMove], hp: ["체력 점수", hp], g: ["주가에 담긴 성장률", g] };
  let sort = "cap", chosen = [...ok].sort((a, b) => b.cap - a.cap)[0];
  const tree = h("div.tree"), list = h("div"), side = h("aside.card.scrolls", { id: "right" });
  if (!chosen) return view.replaceChildren(h("div.soonbox", null, h("h1", null, "종목 자료가 없습니다"), T.items.map(x => h("p.sub", null, `${x.name}: ${x.error}`))));

  function pick(x) {
    if (small()) { location.hash = "stock/" + x.code; return; }
    chosen = x; drawTree(); drawTable(); drawSide();
  }
  const drawTree = () => treemap(tree, [...ok].sort((a, b) => b.cap - a.cap), { size: x => x.cap, move: dayMove, chosen, pick, line: c => `${krw(c.price)} · ${won(c.cap)}`, tip: c => [`${krw(c.price)} (${signed(dayMove(c), 2)})`, `시가총액 ${won(c.cap)}`] });
  const most = Math.max(.05, ...ok.flatMap(x => ["ttm", "avg"].map(k => Math.abs((x.implied || {})[k] || 0))));
  function drawTable() {
    const f = SORT[sort][1], rows = [...ok].sort((a, b) => (f(b) ?? -Infinity) - (f(a) ?? -Infinity));
    list.replaceChildren(table(["#", "종목", "1년 주가", "현재가", "시가총액", "주가에 담긴 성장률", "PER 위치", "체력"], rows.map((x, i) => h("tr.go", { "aria-selected": String(x === chosen), tabindex: 0, onclick: () => pick(x), onkeydown: e => { if (e.key === "Enter") location.hash = "stock/" + x.code; } },
      h("td", { style: "color:var(--sub);font-weight:700;width:30px" }, i + 1),
      h("td", null, h("div.who", null, badge(x.name, num.get(x)), h("div", null, h("b", null, x.name), h("span.sub", null, `${x.code} · ${x.industry}`)))),
      h("td", null, spark(yearClose(x), { w: 92, h: 32, color: tint(yearClose(x)) })),
      h("td", null, h("b", null, krw(x.price)), h("div", { class: tone(dayMove(x)), style: "font-size:12.5px" }, signed(dayMove(x), 2))),
      h("td", null, won(x.cap)),
      h("td", { style: "width:150px" }, g(x) === null ? h("span.sub", null, x.block ? "계산 안 함" : "구할 수 없음") : h("div", { style: "display:grid;grid-template-columns:1fr 52px;gap:8px;align-items:center" }, diverge(g(x), most), h("b", null, signed(g(x))))),
      h("td", { style: "width:96px" }, inBand(place5(x.per, x.perNow))),
      h("td", { style: "width:112px" }, hp(x) === null ? h("span.sub", null, "없음") : h("div", { style: "display:grid;grid-template-columns:1fr 26px;gap:8px;align-items:center" }, h("span.meter", null, h("i", { style: `width:${hp(x)}%` })), h("b", null, Math.round(hp(x))))))), { class: "big list2" }),
      T.items.length > ok.length ? h("p.sub", null, T.items.filter(x => x.error).map(x => `${x.name}: ${x.error}`).join(" ")) : "");
  }
  function drawSide() {
    const x = chosen, y = yearClose(x);
    side.replaceChildren(
      h("div.who", null, badge(x.name, num.get(x), "l"), h("div", null, h("b", { style: "font-size:21px" }, x.name), h("span.sub", null, `${x.code} · ${x.industry}`))),
      h("div", { style: "display:flex;align-items:baseline;gap:10px;margin-top:14px" }, h("span.mega", null, krw(x.price)), move("b", dayMove(x), 2)),
      h("div", { style: "margin:10px 0 2px" }, spark(y, { w: 334, h: 92, color: tint(y) })),
      h("div.bar.sub", null, h("span", null, x.chart.days[x.chart.days.length - y.length]), h("span", null, `1년 ${signed(y[y.length - 1] / y[0] - 1)}`), h("span", null, x.day)),
      h("div.strip", null, h("div", null, h("span", null, "PER"), h("b", null, x.perNow === null ? "적자" : times(x.perNow))), h("div", null, h("span", null, "PBR"), h("b", null, times(x.pbrNow))), h("div", null, h("span", null, "시가총액"), h("b", null, won(x.cap)))),
      h("div.fact", null, h("div.t", null, h("span", null, "주가에 담긴 성장률"), h("span", { class: tone(g(x)) }, g(x) === null ? "없음" : `매년 ${signed(g(x))}`)),
        h("div.sub", null, x.block || (g(x) === null ? "최근 4개 분기 잉여현금흐름이 적자라 구할 수 없습니다." : `지금 주가가 맞으려면 현금흐름이 10년간 이만큼 ${g(x) < 0 ? "줄어도 됩니다" : "늘어야 합니다"}. ${x.past === null ? "" : `과거 매출은 매년 ${signed(x.past)} 움직였습니다.`}`))),
      ...columns(x), ...healthBrief(x),
      h("a.cta", { href: "#stock/" + x.code }, "가치평가 자세히 보기"), stockFooter());
    side.scrollTop = 0;
  }
  const main = h("main", null, tree, h("section.card.listcard.scrolls", null,
    h("div.bar", null, seg(Object.entries(SORT).map(([k, v]) => [k, v[0]]), sort, k => { sort = k; drawTable(); }, "순서"), h("span.sub", null, "칸은 시가총액 크기 순(차이는 줄여 그림), 색은 하루 등락")), list,
    h("p.sub", { style: "padding:0 4px" }, "지도 칸의 넓이는 작은 회사도 보이도록 차이를 줄여(제곱근) 그렸습니다. 성장률은 낮다고 좋은 회사라는 뜻이 아니라, 지금 주가가 바라는 정도입니다. PER 위치의 왼쪽 끝은 과거 PER의 아래 10% 지점, 오른쪽 끝은 위 10% 지점이고, 그 밖이면 끝에 붙습니다.")));
  view.className = "stock";
  view.replaceChildren(main, side);
  drawTable(); drawSide(); drawTree();
  new ResizeObserver(() => tree.isConnected && drawTree()).observe(tree);
}
const tint = v => v[v.length - 1] >= v[0] ? "var(--up)" : "var(--down)";
const healthBrief = x => !x.health ? [h("p.sub", null, x.healthWhy)] : [h("h3", null, `체력 점수 ${Math.round(x.health.total)}점`), ...x.health.cats.map(c => h("div", { style: "display:grid;grid-template-columns:76px 1fr 28px;gap:10px;align-items:center;padding:5px 0" }, h("span", null, c.name), h("span.meter", null, h("i", { style: `width:${c.score}%` })), h("b", { style: "text-align:right" }, Math.round(c.score))))];
// 연도별 매출과 영업이익 막대. 크기가 크게 달라 그림을 나눈다
function columns(x) {
  const Y = x.years.slice(-6), draw = (name, k) => {
    const top = Math.max(...Y.map(y => Math.abs(y[k] || 0)), 1);
    return [h("h3", null, name), h("div.cols", null, Y.map((y, i) => h("div" + (i === Y.length - 1 ? ".last" : "") + (y[k] < 0 ? ".neg" : ""), null, h("b", null, won(y[k])), h("i", { style: `height:${Math.abs(y[k] || 0) / top * 72}px` }), y.label.startsWith("최근") ? "최근 1년" : y.label.slice(0, 4))))];
  };
  return [...draw("매출", "revenue"), ...draw("영업이익", "oi")];
}

// ---------------------------------------------------------------- 종목 하나: 가치평가
function stockOne(T, S) {
  const set = { r: T.r, gt: T.gt, base: S.base && !(S.base.ttm.fcf > 0) && S.base.avg.fcf > 0 ? "avg" : "ttm", g: S.growth };

  const nth = T.items.indexOf(S);
  const left = h("aside.card.scrolls", { id: "left" }, h("h2", null, "회사", h("a.sub", { href: "#stock" }, "전체 보기")),
    T.items.map((x, i) => h("button.pick", { type: "button", "aria-pressed": String(x === S), onclick: () => { location.hash = "stock/" + x.code; } },
      badge(x.name, i, "s"), h("span.n", null, h("b", null, x.name), h("span.sub", null, x.error ? "자료 없음" : krw(x.price))),
      x.error ? h("span") : h("span.v", null, move("b", dayMove(x), 2), h("span.sub", null, x.health ? `체력 ${Math.round(x.health.total)}` : "체력 없음")))),
    h("p.sub", null, "회사 목록은 site/config/stocks.yaml 에서 바꿉니다."));
  view.className = "stock one";
  if (S.error) return view.replaceChildren(left, h("main.scrolls", null, h("h1", null, S.name), h("p", null, S.error)), h("aside.card", { id: "right" }, stockFooter()));

  const pick = h("select.pickstock", { "aria-label": "회사 고르기", onchange: e => { location.hash = "stock/" + e.target.value; } }, T.items.map(s => h("option", { value: s.code, selected: s === S }, s.name)));
  const head = h("div"), box = h("div", { id: "chart", role: "img", "aria-label": `${S.name} 5년 주가. 지금 ${krw(S.price)}` }), field = h("div.card.field"), grid = h("section.card"), notes = h("div");
  const slider = (id, label, min, max, step, get, put) => {
    const out = h("output", { for: id }, pct(get()));
    return h("label.slide", null, h("span", null, label, " ", out), h("input", { id, type: "range", min, max, step, value: get(), oninput: e => { put(Number(e.target.value)); out.textContent = pct(get()); draw(); } }));
  };
  const controls = h("div.card.controls", null,
    h("div", null, h("span.sub", null, "이익 기준"), seg(Object.entries(BASE_KO), set.base, k => { set.base = k; draw(); }, "이익 기준")),
    slider("r", "할인율(기대 수익률)", .05, .14, .005, () => set.r, v => { set.r = v; }),
    S.block ? null : slider("gt", "11년째부터 성장률", 0, .03, .005, () => set.gt, v => { set.gt = v; }),
    S.block || set.g === null ? null : slider("g", "DCF 기준 성장률", -.05, .3, .005, () => set.g, v => { set.g = v; }));

  // 방법별 주당가치 범위. [이름, 설명, 낮은 값, 가운데, 높은 값] 또는 [이름, 설명, 이유]
  function ranges() {
    const b = S.base[set.base], per = v => (v - S.netDebt - S.nci) / S.shares, out = [];
    if (S.block) out.push(["DCF", "", S.block]);
    else if (!(b.fcf > 0)) out.push(["DCF", "", `${BASE_KO[set.base]} 잉여현금흐름이 ${b.fcf === null ? "없어" : "적자라"} 계산하지 않았습니다.`]);
    else if (set.g === null) out.push(["DCF", "", "과거 매출이 4년 치가 안 돼 성장률을 정하지 못했습니다."]);
    else out.push(["DCF", `매년 ${pct(set.g - Value.STEP, 0)} / ${pct(set.g, 0)} / ${pct(set.g + Value.STEP, 0)} 성장`, ...[-1, 0, 1].map(k => per(Value.ev(b.fcf, set.g + k * Value.STEP, set.r, set.gt)))]);
    if (b.roe === null) out.push(["RIM", "", "ROE를 계산할 자료가 부족합니다."]);
    else out.push(["RIM", `ROE ${pct(b.roe)}, 초과이익이 매년 80 / 90 / 100% 남음`, ...Value.FADES.map(f => Value.rim(S.bps, b.roe, set.r, f)).sort((x, y) => x - y)]);
    for (const [name, k, unit, why] of [["PER", S.per, b.ni === null ? null : b.ni / S.shares, "순이익이 적자라"], ["PBR", S.pbr, S.bps, "자기자본이 없어"]]) {
      if (!k) out.push([name, "", `과거 ${T.bandYears}년 ${name}을 구할 날이 부족합니다.`]);
      else if (!(unit > 0)) out.push([name, "", `${BASE_KO[set.base]} ${why} 계산하지 않았습니다.`]);
      else out.push([name, `${period(k)} ${times(k.lo)} / ${times(k.mid)} / ${times(k.hi)}`, k.lo * unit, k.mid * unit, k.hi * unit]);
    }
    return out;
  }

  const period = k => k.days >= 1100 ? `과거 ${T.bandYears}년` : `${k.since}부터 ${k.days.toLocaleString("ko-KR")}일`;   // 늦게 정정 공시했거나 적자였던 기간은 빠진다

  function draw() {
    const b = S.base[set.base], g = S.block ? null : Value.implied(S.ev, b.fcf, set.r, set.gt), other = set.base === "ttm" ? "avg" : "ttm";
    const g2 = S.block ? null : Value.implied(S.ev, S.base[other].fcf, set.r, set.gt);
    const other3 = (name, v, sub) => h("div", null, h("span", null, name), h("b", { class: tone(v) }, v === null ? (S.block ? "계산 안 함" : "없음") : signed(v)), h("span.sub", null, sub));
    head.replaceChildren(
      h("div.who", null, badge(S.name, nth, "l"), h("div", null, h("b", { style: "font-size:23px" }, S.name), h("span.sub", null, `${S.code} · ${S.industry}`))),
      h("div", { style: "display:flex;align-items:baseline;gap:9px;margin-top:10px" }, h("b", { style: "font-size:18px" }, krw(S.price)), move("b", dayMove(S), 2), h("span.sub", null, `${S.day} 종가`)),
      h("div.hero.pos", g === null ? { style: "font-size:44px;margin-block:20px 12px" } : null, ...(g === null ? [S.block ? "계산 안 함" : "구할 수 없음"] : [(g > 0 ? "+" : "") + (g * 100).toFixed(1).replace(/^-0\.0$/, "0.0"), h("small", null, "%")])),
      ...title(g === null ? S.block || `${BASE_KO[set.base]} 잉여현금흐름이 적자라 주가에 담긴 성장률을 구할 수 없습니다`
        : g >= 0 ? `${BASE_KO[set.base]} 기준으로, 지금 주가가 맞으려면 현금흐름이 10년간 매년 ${pct(g)} 늘어야 합니다` : `${BASE_KO[set.base]} 기준으로, 현금흐름이 10년간 매년 ${pct(-g)}씩 줄어도 맞는 주가입니다`,
        ["큰 숫자가 주가에 담긴 성장률입니다. 아래 막대는 방법마다 계산한 주당가치의 낮은 값부터 높은 값까지이고, 흰 점이 가운데 값, 노란 선이 지금 주가입니다.",
         "막대들이 서로 멀리 떨어져 있으면 가정에 따라 답이 크게 달라지는 회사라는 뜻입니다. 예측이나 목표주가가 아닙니다."]),
      h("div.strip", null, other3(BASE_KO[other], g2, "이 기준으로 보면"), other3("과거 매출", S.past, S.past === null ? "자료 부족" : `${S.pastYears[0]}~${S.pastYears[1]}년, 매년`)));

    const rows = ranges(), vals = rows.filter(r => r.length === 5), top = Math.min(Math.max(S.price * 1.25, ...vals.map(r => r[4] * 1.03)), S.price * 3.2);
    const x = v => Math.max(0, Math.min(v / top, 1)) * 100;
    field.replaceChildren(h("div.fr.fh", null, h("span"), h("div.track", null, h("b", { style: x(S.price) > 70 ? `right:${100 - x(S.price)}%` : `left:${x(S.price)}%` }, `지금 ${krw(S.price)}`)), h("span")),
      ...rows.map(r => h("div.fr", null, h("div", null, h("b", null, r[0]), h("span.sub", null, r[1])),
        r.length === 3 ? h("div.why.sub", null, r[2]) : [
          h("div.track", null, r[2] < top ? h("i.range", { style: `left:${x(r[2])}%;width:${Math.max(x(r[4]) - x(r[2]), .6)}%` }) : null, r[3] > 0 && r[3] < top ? h("i.mid", { style: `left:${x(r[3])}%` }) : null,
            h("i.price", { style: `left:${x(S.price)}%` }), r[4] > top ? h("span.over", null, r[3] < top ? "→" : r[2] < top ? "가운데 값은 그림 밖 →" : "그림 밖 →") : null),
          h("div.nums", null, h("b", null, about(r[3])), h("span.sub", null, `${about(r[2])} ~ ${about(r[4])}`))])));

    const rs = [-.02, -.01, 0, .01, .02].map(d => set.r + d), gs = [0, .01, .02];
    grid.hidden = !!S.block || !(b.fcf > 0);
    if (!grid.hidden) {
      const heat = v => v === null ? "transparent" : `color-mix(in oklab,var(--${v < 0 ? "down" : "up"}) ${Math.round(Math.min(1, Math.abs(v) / .2) * 70 + 8)}%,#1c2028)`;
      grid.replaceChildren(h("h2", null, "할인율을 바꾸면 답은", h("span.sub", null, "주가에 담긴 성장률")), table(["할인율", ...gs.map(v => `성장 ${pct(v, 0)}`)], rs.map(r => h("tr", null, h("td", null, pct(r)), gs.map(v => {
        const y = Value.implied(S.ev, b.fcf, r, v);
        return h("td" + (r === set.r && Math.abs(v - set.gt) < 1e-9 ? ".me" : ""), { style: `background-color:${heat(y)}` }, y === null ? "" : signed(y));
      }))), { class: "heat" }), h("p.sub", null, "가로줄의 성장은 11년째부터의 성장률이고, 흰 테두리가 지금 고른 가정입니다. 할인율은 내가 바라는 연수익률입니다."));
    }

    const N = S.base.ttm.ni, A = S.base.avg.ni, w = [];
    if (N > 0 && A > 0 && (N / A >= 2 || N / A <= .5)) w.push(`최근 4개 분기 순이익이 3년 평균의 ${(N / A).toFixed(1)}배입니다. 지금 이익이 이어진다고 볼 때와 평소 수준으로 돌아간다고 볼 때의 답이 크게 다르니, 위의 '이익 기준'을 바꿔 비교해 보세요.`);
    if (N > 0 && A !== null && A <= 0) w.push("3년 평균 순이익은 적자입니다. 최근 이익이 이어질지가 가장 중요한 가정입니다.");
    if (rows[0].length === 5 && rows[0][3] > S.price * 3) w.push("DCF 값이 지금 주가의 3배를 넘습니다. 지금의 현금흐름이 줄지 않고 10년간 더 늘어난다고 가정한 값이라, 시장은 그렇게 보지 않는다는 뜻으로 읽는 편이 안전합니다. 목표주가가 아닙니다.");
    if (S.debtProxy) w.push("재무제표에 차입금 줄이 따로 없어 금융부채 전체를 빚으로 봤습니다.");
    if (!S.block && -S.netDebt > S.cap * .2) w.push(`빚을 뺀 현금이 시가총액의 ${pct(-S.netDebt / S.cap, 0)}입니다.${S.deposits ? " 고객이 맡긴 돈은 뺐습니다." : ""} 다른 부채 줄에 고객 돈이 섞여 있으면 주가에 담긴 성장률은 실제보다 낮게 나옵니다.`);
    const bad = S.checks.filter(c => !c.same).length;
    if (bad) w.push(`DART 주요계정과 다른 숫자가 ${bad}개 있습니다. 오른쪽 대조표를 확인하세요.`);
    notes.replaceChildren(w.length ? h("div.warn", null, h("b", null, "볼 때 주의할 점"), w.map(t => h("div", null, "· " + t))) : "");
  }

  const cell = v => h("td" + (v < 0 ? ".down" : ""), null, won(v));
  const years = h("section.card", null, h("h2", null, "연도별 숫자", h("span.sub", null, "원")),
    table(["기간", "매출", "영업이익", "순이익(지배)", "잉여현금흐름", "공시일"], [...S.years].reverse().map((y, i) => h("tr" + (i ? "" : ".now-row"), null, h("td", null, y.label), cell(y.revenue), cell(y.oi), cell(y.ni), cell(y.fcf),
      h("td", null, h("a", { href: y.url, target: "_blank", rel: "noopener" }, y.disclosed))))),
    h("p.sub", null, "공시일을 누르면 DART 원문이 열립니다. 잉여현금흐름은 영업현금흐름에서 설비와 무형자산 투자를 빼고 이자 효과를 되돌린 값입니다. 과거 숫자는 그해에 공시한 값이라 나중에 고쳐 발표한 숫자와 다를 수 있고, 빈칸은 원문에서 찾지 못한 숫자입니다."));

  view.replaceChildren(left, h("main.scrolls", null, pick, h("section.card.top1", null, head, h("div", null, h("div.bar", null, h("span.sub", null, "최근 5년 주가"), h("span.sub", null, S.perNow === null ? "" : `PER ${times(S.perNow)}, PBR ${times(S.pbrNow)}`)), box)), controls, notes, field, h("div.half", null, grid, years)),
    h("aside.card.scrolls", { id: "right" }, ...healthPanel(S), ...columns(S), ...bridge(S), ...checkPanel(S), stockFooter()));
  draw();
  makeChart(box, false);
  chart.applyOptions({ localization: { priceFormatter: v => Math.round(v).toLocaleString("ko-KR") } });
  const line = glowLine(S.chart.close, "#8fc0ff", { area: .24, days: S.chart.days });
  line.createPriceLine({ price: S.price, color: "#2b63c9", lineVisible: false, axisLabelVisible: true, title: "" });
  chart.timeScale().fitContent();
}

function healthPanel(S) {
  const H = S.health;
  if (!H) return [h("h2", null, "체력 점수"), h("p.sub", null, S.healthWhy)];
  const val = i => i.key.endsWith("ratio") ? pct(i.value, 0) : pct(i.value), med = i => i.key.endsWith("ratio") ? pct(i.median, 0) : pct(i.median);
  return [
    h("h2", null, "체력 점수"),
    h("div.mega", { style: "font-size:46px" }, Math.round(H.total), h("small", { style: "font-size:16px;color:var(--sub);font-weight:600;letter-spacing:0" }, " / 100")),
    h("p.sub", null, `${H.year}년 사업보고서로 ${H.peers.join(", ")} 안에서 매긴 순위입니다. 1등이면 100점, 꼴찌면 0점입니다.${H.custom ? " 비교 업종은 직접 묶었습니다." : ""} 주가가 싼지는 들어 있지 않습니다.`),
    ...H.cats.map(c => h("details.cat", null,
      h("summary", null, h("span", null, c.name), h("span.meter", null, h("i", { style: `width:${c.score}%` })), h("b", null, Math.round(c.score))),
      c.items.map(i => h("div.item", null, h("span", null, i.name), h("b", null, val(i)), h("span.sub", null, `업종 가운데 값 ${med(i)} · ${i.n}곳 중 ${i.rank}위${i.high ? "" : " (낮을수록 좋음)"}`))))),
    S.lender ? h("p.sub", null, "빌린 돈이 자기자본보다 많은 회사입니다. 할부금융 같은 사업이 섞여 있으면 안전성과 현금창출력 점수가 실제보다 낮게 나옵니다.") : null,
    h("p.sub", null, "이름을 누르면 어떤 숫자 때문에 나온 점수인지 보입니다.")];
}

const bridge = S => [h("h3", null, "시가총액에서 기업가치까지"), table(null, [
  ["시가총액(우선주 포함)", S.cap], ["+ 빚(차입금, 사채)", S.debt], ...(S.deposits ? [["+ 고객이 맡긴 돈", S.deposits]] : []), ["- 현금", -(S.cash ?? 0)], ["- 단기 금융자산", -S.liquid], ["+ 자회사의 외부 주주 몫", S.nci], ["기업가치", S.ev],
].map(([n, v], i) => h("tr" + (n === "기업가치" ? ".now-row" : ""), null, h("td", null, n), h("td", null, won(v))))),
  h("p.sub", null, h("a", { href: S.url, target: "_blank", rel: "noopener" }, S.report), ` 기준, 주식 수는 ${S.sharesAsOf} 자기주식 제외. 지금 PER ${S.perNow === null ? "적자" : times(S.perNow)}, PBR ${times(S.pbrNow)}.`)];

const checkPanel = S => {
  if (!S.checks.length) return [];
  const ok = S.checks.filter(c => c.same).length;
  return [h("h3", null, "DART 숫자와 대조 ", h("span.tag" + (ok === S.checks.length ? ".ok" : ".on"), null, `${ok}/${S.checks.length} 일치`)),
    h("details", null, h("summary", null, "대조표 보기"), table(["항목", "이 화면", "DART 주요계정"], S.checks.map(c => h("tr" + (c.same ? "" : ".now-row"), null, h("td", null, `${c.report} ${c.name}`), h("td", null, won(c.ours) || "못 찾음"), h("td", null, won(c.dart))))))];
};

const stockFooter = () => h("footer", null, h("div", null, `만든 시각 ${D.madeAt}`),
  h("div", null, D.stocks.sample ? "출처: 가짜 데이터" : "출처: OpenDART(재무제표, 주식 수), Yahoo Finance(주가), 한국거래소 KIND(업종)"),
  h("div", null, "우선주도 보통주 가격으로 계산합니다. 리스부채는 빚에 넣지 않았습니다. 투자 권유가 아니라 판단 자료입니다."), credit());
