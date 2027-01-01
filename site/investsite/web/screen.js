// ---------------------------------------------------------------- 종목 찾기: 상장사 전체를 지표로 거른다
const SCREEN = D.screen && !D.screen.error ? D.screen.rows.map(r => Object.fromEntries(D.screen.fields.map((f, i) => [f, r[i]]))) : [];
const COUNTRY = { KR: "한국", US: "미국" }, DOT = { KR: "--blue", US: "--gold" };
// [이름, 배(x)인지 %인지, 낮을수록 좋은가, 설명]
const METRIC = {
  per: ["PER", "배", true, "시가총액 ÷ 최근 4개 분기 순이익. 적자면 값이 없습니다."],
  pbr: ["PBR", "배", true, "시가총액 ÷ 자기자본. 1배면 장부가치와 같습니다."],
  psr: ["PSR", "배", true, "시가총액 ÷ 최근 4개 분기 매출. 금융회사는 내지 않습니다."],
  rel: ["업종 대비 PER", "%", true, "같은 나라, 같은 업종의 가운데값보다 PER이 얼마나 낮거나 높은지. -30%면 30% 낮습니다."],
  roe: ["ROE", "%", false, "최근 4개 분기 순이익 ÷ 자기자본."],
  margin: ["영업이익률", "%", false, "영업이익 ÷ 매출. 금융회사는 내지 않습니다."],
  growth: ["매출 성장률", "%", false, "최근 4개 분기 매출이 그 전 4개 분기보다 늘어난 비율."],
  opgrowth: ["영업이익 성장률", "%", false, "최근 4개 분기 영업이익이 그 전보다 늘어난 비율. 그 전이 적자면 값이 없습니다."],
  debt: ["부채비율", "%", true, "부채 ÷ 자본. 금융회사는 내지 않습니다."],
};
// 조건은 화면에 쓰는 단위(배, %)로 적는다
const PRESET = {
  value: ["싸고 성장하는", { per: [null, 10], pbr: [null, 1.2], growth: [5, null], debt: [null, 100] }],
  graham: ["그레이엄식", { per: [null, 15], pbr: [null, 1.5], debt: [null, 100] }],
  quality: ["잘 벌고 덜 비싼", { per: [null, 15], roe: [15, null], margin: [10, null] }],
  peer: ["업종보다 싼", { rel: [null, -30], roe: [8, null], growth: [0, null] }],
  all: ["조건 없음", {}],
};
const CAPS = [["0", "시가총액 전체"], ["1e11", "1천억 이상"], ["5e11", "5천억 이상"], ["1e12", "1조 이상"], ["1e13", "10조 이상"], ["1e14", "100조 이상"]];
const AXES = { value: ["PBR와 ROE", "pbr", "roe"], grow: ["PER와 매출 성장률", "per", "growth"] };
const scale = k => METRIC[k][1] === "%" ? 100 : 1;
const show = (k, v) => v === null ? "" : k === "rel" || k === "growth" || k === "opgrowth" ? signed(v, Math.abs(v) >= 1 ? 0 : 1) : METRIC[k][1] === "%" ? pct(v, Math.abs(v) >= 1 ? 0 : 1) : (v >= 100 ? Math.round(v).toLocaleString("ko-KR") : v.toFixed(v < 10 ? 2 : 1)) + "배";
const money = (x, v) => v === null ? "없음" : x.country === "KR" ? won(v) || "0원" : (Math.abs(v) >= 1e8 ? (v / 1e8).toLocaleString("ko-KR", { maximumFractionDigits: Math.abs(v) < 1e9 ? 1 : 0 }) + "억" : Math.round(v / 1e4).toLocaleString("ko-KR") + "만") + " 달러";
const quote = x => x.price === null ? "" : x.country === "KR" ? krw(x.price) : "$" + x.price.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const middle = v => { const a = v.filter(x => x !== null).sort((p, q) => p - q); return a.length ? a[Math.floor((a.length - 1) / 2)] : null; };

const freshState = () => ({ country: "all", markets: [], sector: "", industry: "", cap: "1e11", ranges: structuredClone(PRESET.value[1]), noWarn: true, noOdd: true, sort: "per", down: false, axes: "value" });
let SC = freshState();
try { const old = JSON.parse(localStorage.getItem("screen") || "null"); if (old && old.ranges) SC = { ...SC, ...old, ranges: Object.fromEntries(Object.entries(old.ranges).filter(([k]) => METRIC[k])) }; } catch { /* 저장이 막혔거나 깨졌으면 처음 상태로 */ }

function screenPasses(x, c = SC) {
  if (c.country !== "all" && x.country !== c.country) return false;
  if (c.markets.length && !c.markets.includes(D.screen.markets[x.market])) return false;
  if (c.sector && D.screen.sectors[x.sector] !== c.sector) return false;
  if (c.industry && D.screen.industries[x.industry] !== c.industry) return false;
  if (x.won < Number(c.cap) || (c.noWarn && x.flags & 1) || (c.noOdd && x.flags & 2)) return false;
  for (const [k, [lo, hi]] of Object.entries(c.ranges)) {
    if (lo === null && hi === null) continue;
    if (x[k] === null || (lo !== null && x[k] * scale(k) < lo) || (hi !== null && x[k] * scale(k) > hi)) return false;
  }
  return true;
}

function screen(arg) {
  const T = D.screen;
  if (!SCREEN.length) return view.replaceChildren(h("div.soonbox", null, h("h1", null, "종목 찾기 자료가 없습니다"), h("p.sub", null, (T && T.error) || "")));
  const asked = SCREEN.find(x => x.id === arg), numbers = new Map(SCREEN.map((x, i) => [x, i]));
  const sectorOf = x => T.sectors[x.sector], industryOf = x => T.industries[x.industry];
  let hit = [], chosen = asked || null, limit = 60;
  const save = () => { try { localStorage.setItem("screen", JSON.stringify(SC)); } catch { /* 저장이 막힌 브라우저 */ } };

  // ------------------------------------------------ 왼쪽: 조건
  const left = h("aside.card.scrolls", { id: "left" }), side = h("aside.card.scrolls", { id: "right" });
  const select = (label, items, now, pick) => h("select.xsel", { "aria-label": label, onchange: e => pick(e.target.value) }, items.map(([v, t]) => h("option", { value: v, selected: v === now }, t)));
  const bins = {};
  for (const k of Object.keys(METRIC)) {   // 전체 회사의 분포. 양 끝의 튀는 값은 끝 칸에 모은다
    const v = SCREEN.map(x => x[k]).filter(a => a !== null).sort((a, b) => a - b), at = q => v[Math.floor((v.length - 1) * q)];
    const lo = v.length ? at(.02) : 0, hi = v.length ? at(.9) : 1, n = Array(22).fill(0), w = (hi - lo) / 22 || 1;
    for (const a of v) n[Math.max(0, Math.min(21, Math.floor((a - lo) / w)))]++;
    bins[k] = { lo, w, n, top: Math.max(...n, 1) };
  }
  function histogram(k) {
    const b = bins[k], [lo, hi] = SC.ranges[k] || [null, null], m = scale(k), on = lo !== null || hi !== null;
    return s("svg", { class: "xhist", viewBox: "0 0 88 22", preserveAspectRatio: "none", "aria-hidden": "true" }, b.n.map((n, i) => {
      const mid = (b.lo + (i + .5) * b.w) * m, inside = on && (lo === null || mid >= lo) && (hi === null || mid <= hi), t = Math.max(1, Math.sqrt(n / b.top) * 21);
      return s("rect", { x: i * 4 + .5, width: 3, y: 22 - t, height: t, rx: .8, fill: inside ? "var(--blue)" : "#343a49" });
    }));
  }
  function setRange(k, side, text) {
    const v = text.trim() === "" ? null : Number(text), now = SC.ranges[k] || [null, null];
    if (v !== null && !Number.isFinite(v)) return;
    now[side] = v;
    if (now[0] === null && now[1] === null) delete SC.ranges[k]; else SC.ranges[k] = now;
    update();
  }
  function drawFilters() {
    const inSector = [...new Set(SCREEN.filter(x => !SC.sector || sectorOf(x) === SC.sector).map(industryOf))].sort((a, b) => a.localeCompare(b, "ko"));
    const markets = T.markets.filter(m => SC.country === "all" || SCREEN.some(x => x.country === SC.country && T.markets[x.market] === m));
    left.replaceChildren(
      h("h2", null, "찾는 조건", h("button.tag", { type: "button", style: "margin-left:auto", onclick: () => { SC = freshState(); drawFilters(); update(); } }, "처음으로")),
      seg([["all", "전체"], ["KR", "한국"], ["US", "미국"]], SC.country, k => { SC.country = k; SC.markets = []; drawFilters(); update(); }, "국가"),
      h("div.xchips", { role: "group", "aria-label": "시장" }, markets.map(m => h("button.tag", { type: "button", "aria-pressed": String(SC.markets.includes(m)), onclick: e => {
        SC.markets = SC.markets.includes(m) ? SC.markets.filter(a => a !== m) : [...SC.markets, m]; e.currentTarget.setAttribute("aria-pressed", String(SC.markets.includes(m))); update();
      } }, m))),
      h("div.xsels", null,
        select("산업", [["", "산업 전체"], ...T.sectors.map(a => [a, a])], SC.sector, v => { SC.sector = v; SC.industry = ""; drawFilters(); update(); }),
        select("세부 업종", [["", "세부 업종 전체"], ...inSector.map(a => [a, a])], SC.industry, v => { SC.industry = v; update(); }),
        select("시가총액", CAPS, SC.cap, v => { SC.cap = v; update(); })),
      h("div.xrange.xrhead", null, h("span", null, "지표"), h("span", null, "전체 분포"), h("span", null, "이상"), h("span", null, "이하")),
      ...Object.entries(METRIC).map(([k, [name, unit, , help]]) => {
        const [lo, hi] = SC.ranges[k] || [null, null];
        const box = (which, v) => h("input", { type: "text", inputmode: "decimal", value: v === null ? "" : v, placeholder: "·", "aria-label": `${name} ${which ? "이하" : "이상"} (${unit})`, oninput: e => { setRange(k, which, e.target.value); e.target.closest(".xrange").querySelector("svg").replaceWith(histogram(k)); } });
        return h("label.xrange", { "data-k": k }, hint(h("span", null, name, h("i", null, unit)), () => [name, help]), histogram(k), box(0, lo), box(1, hi));
      }),
      h("label.xcheck", null, h("input", { type: "checkbox", checked: SC.noWarn, onchange: e => { SC.noWarn = e.target.checked; update(); } }), "관리종목과 투자주의 빼기(코스닥)"),
      h("label.xcheck", null, h("input", { type: "checkbox", checked: SC.noOdd, onchange: e => { SC.noOdd = e.target.checked; update(); } }), "본업이 아닌 이익이 큰 회사 빼기"),
      h("p.sub", null, "순이익이 영업이익의 1.5배를 넘으면 자산 매각 같은 한 번뿐인 이익 때문에 PER이 낮아 보일 수 있습니다. 지주회사도 여기에 걸립니다."));
  }

  // ------------------------------------------------ 가운데: 개수, 점 그림, 표
  const hero = h("div.stage"), canvas = h("canvas", { role: "img", "aria-label": "회사마다 점 하나. 같은 내용이 아래 표에 있습니다." }), plot = h("div.xplot", null, canvas), list = h("div"), presets = h("div");
  const same = r => Object.keys(r).length === Object.keys(SC.ranges).length && Object.entries(r).every(([k, [a, b]]) => SC.ranges[k] && SC.ranges[k][0] === a && SC.ranges[k][1] === b);
  function drawHero() {
    const n = { KR: 0, US: 0 }; for (const x of hit) n[x.country]++;
    const fact = (k, v) => [h("span", null, k), h("b", null, v)];
    hero.replaceChildren(h("div.hero", null, hit.length.toLocaleString("ko-KR"), h("small", null, "개")),
      h("div.facts", null,
        h("div", null, ...fact("찾은 범위", `계산한 회사 ${SCREEN.length.toLocaleString("ko-KR")}곳`), h("span", null, `한국 ${n.KR} · 미국 ${n.US}`)),
        h("div", null, ...fact("가운데값", hit.length ? [["per", "PER"], ["pbr", "PBR"], ["roe", "ROE"]].map(([k, t]) => `${t} ${show(k, middle(hit.map(x => x[k]))) || "없음"}`).join(" · ") : "없음"))));
    presets.replaceChildren(seg(Object.entries(PRESET).map(([k, v]) => [k, v[0]]), (Object.entries(PRESET).find(([, v]) => same(v[1])) || [""])[0], k => { SC.ranges = structuredClone(PRESET[k][1]); drawFilters(); update(); }, "조건 묶음"));
  }

  let dots = [];
  const xTicks = { pbr: [.2, .5, 1, 2, 5, 10, 20], per: [2, 5, 10, 20, 50, 100] };
  function drawPlot() {
    const W = plot.clientWidth, H = plot.clientHeight, r = devicePixelRatio || 1, c = canvas.getContext("2d"), [, kx, ky] = AXES[SC.axes];
    if (!W || !H) return;
    canvas.width = W * r; canvas.height = H * r; c.setTransform(r, 0, 0, r, 0, 0);
    const t = xTicks[kx], x0 = Math.log(t[0]), x1 = Math.log(t[t.length - 1]), y0 = ky === "roe" ? -.2 : -.3, y1 = ky === "roe" ? .45 : .6, L = 46, B = 24, top = 8, R = 10;
    const X = v => L + (Math.max(x0, Math.min(x1, Math.log(v))) - x0) / (x1 - x0) * (W - L - R), Y = v => top + (1 - (Math.max(y0, Math.min(y1, v)) - y0) / (y1 - y0)) * (H - top - B);
    c.font = `12px ${getComputedStyle(document.body).fontFamily}`; c.fillStyle = css("--dim"); c.strokeStyle = "rgba(255,255,255,.05)"; c.lineWidth = 1;
    c.textAlign = "center"; for (const v of t) { c.beginPath(); c.moveTo(X(v), top); c.lineTo(X(v), H - B); c.stroke(); c.fillText(v + "배", Math.min(X(v), W - 16), H - 6); }
    c.textAlign = "right"; for (let v = Math.ceil(y0 * 10) / 10; v <= y1 + .001; v += .2) { c.beginPath(); c.moveTo(L, Y(v)); c.lineTo(W - R, Y(v)); c.stroke(); c.fillText(Math.round(v * 100) + "%", L - 8, Y(v) + 4); }
    // 지금 조건이 가리키는 구역
    const [xl, xh] = SC.ranges[kx] || [null, null], [yl, yh] = SC.ranges[ky] || [null, null];
    if ([xl, xh, yl, yh].some(v => v !== null)) {
      const a = xl === null || xl <= 0 ? L : X(xl), b = xh === null ? W - R : xh <= 0 ? L : X(xh), u = yh === null ? top : Y(yh / 100), d = yl === null ? H - B : Y(yl / 100), g = c.createLinearGradient(0, u, 0, d);
      g.addColorStop(0, "rgba(70,147,252,.20)"); g.addColorStop(1, "rgba(70,147,252,.05)"); c.fillStyle = g; c.fillRect(a, u, b - a, d - u);
      c.strokeStyle = "rgba(70,147,252,.5)"; c.setLineDash([3, 4]); c.strokeRect(a, u, b - a, d - u); c.setLineDash([]);
    }
    const inside = new Set(hit); dots = [];
    const size = x => 2 + Math.max(0, Math.min(9, (Math.log10(x.won) - 10.5) * 1.7));
    c.fillStyle = "rgba(150,162,188,.17)";
    for (const x of SCREEN) if (!inside.has(x) && x[kx] > 0 && x[ky] !== null) { c.beginPath(); c.arc(X(x[kx]), Y(x[ky]), 1.7, 0, 7); c.fill(); }
    c.globalCompositeOperation = "lighter";
    for (const x of hit) if (x[kx] > 0 && x[ky] !== null) {
      const px = X(x[kx]), py = Y(x[ky]), q = size(x), color = css(DOT[x.country]), g = c.createRadialGradient(px, py, 0, px, py, q * 2.2);
      dots.push([px, py, x]);
      g.addColorStop(0, color + "e6"); g.addColorStop(.34, color + "70"); g.addColorStop(1, color + "00"); c.fillStyle = g; c.beginPath(); c.arc(px, py, q * 2.2, 0, 7); c.fill();
    }
    c.globalCompositeOperation = "source-over";
    if (chosen && chosen[kx] > 0 && chosen[ky] !== null) {
      const px = X(chosen[kx]), py = Y(chosen[ky]), right = px > W - 130;
      c.strokeStyle = "#fff"; c.lineWidth = 2; c.beginPath(); c.arc(px, py, size(chosen) + 4, 0, 7); c.stroke();
      c.font = `700 13px ${getComputedStyle(document.body).fontFamily}`; c.fillStyle = "#fff"; c.textAlign = right ? "right" : "left"; c.shadowColor = "#000"; c.shadowBlur = 6; c.fillText(chosen.name.slice(0, 22), px + (right ? -1 : 1) * (size(chosen) + 9), py + 4); c.shadowBlur = 0;
    }
  }
  const nearest = e => { const b = canvas.getBoundingClientRect(), x = e.clientX - b.left, y = e.clientY - b.top; let best = null, d = 18 ** 2; for (const p of dots) { const q = (p[0] - x) ** 2 + (p[1] - y) ** 2; if (q < d) { d = q; best = p[2]; } } return best; };
  canvas.addEventListener("pointermove", e => {
    const x = nearest(e); canvas.style.cursor = x ? "pointer" : "";
    if (!x) { tip.hidden = true; return; }
    const [, kx, ky] = AXES[SC.axes];
    tip.replaceChildren(h("b", null, x.name), h("div", null, `${COUNTRY[x.country]} · ${industryOf(x)}`), h("div", null, `${METRIC[kx][0]} ${show(kx, x[kx])} · ${METRIC[ky][0]} ${show(ky, x[ky])}`)); tip.hidden = false;
    tip.style.left = Math.min(e.clientX + 14, innerWidth - tip.offsetWidth - 8) + "px"; tip.style.top = Math.min(e.clientY + 14, innerHeight - tip.offsetHeight - 8) + "px";
  });
  canvas.addEventListener("pointerleave", () => { tip.hidden = true; });
  canvas.addEventListener("click", e => { const x = nearest(e); if (x) pick(x); });

  const COLS = [["won", "시가총액"], ["per", "PER"], ["pbr", "PBR"], ["rel", "업종 대비"], ["growth", "매출 성장"], ["margin", "영업이익률"], ["roe", "ROE"], ["debt", "부채비율"]];
  function drawTable() {
    const k = SC.sort, rows = [...hit].sort((a, b) => a[k] === null ? 1 : b[k] === null ? -1 : (a[k] - b[k]) * (SC.down ? -1 : 1));
    const order = key => { if (SC.sort === key) SC.down = !SC.down; else { SC.sort = key; SC.down = !(METRIC[key] && METRIC[key][2]); } save(); drawTable(); };
    list.replaceChildren(h("div.scroll", null, h("table.big.xtable", null,
      h("thead", null, h("tr", null, h("th", null, "종목"), h("th", null, "현재가"), COLS.map(([c, t]) => h("th", { "aria-sort": c === k ? (SC.down ? "descending" : "ascending") : null }, h("button", { type: "button", onclick: () => order(c) }, t, c === k ? (SC.down ? " ↓" : " ↑") : ""))))),
      h("tbody", null, rows.slice(0, limit).map(x => h("tr.go", { "aria-selected": String(x === chosen), tabindex: 0, onclick: () => pick(x), onkeydown: e => { if (e.key === "Enter") pick(x); } },
        h("td", null, h("div.who", null, badge(x.name, numbers.get(x)), h("div", null, h("b", null, x.name), h("span.sub", null, `${x.id} · ${industryOf(x)}`)))),
        h("td", null, h("b", null, quote(x)), h("div", { class: tone(x.change), style: "font-size:12.5px" }, signed(x.change, 2))),
        h("td", null, won(x.won)),
        COLS.slice(1).map(([c]) => h("td" + (SC.ranges[c] ? ".xon" : "") + (c === "rel" || c === "growth" ? (tone(x[c]) ? "." + tone(x[c]) : "") : ""), null, x[c] === null ? h("span.sub", null, c === "per" && x.ni !== null && x.ni <= 0 ? "적자" : "없음") : show(c, x[c])))))))),
      rows.length ? "" : h("p.sub", { style: "padding:18px 8px" }, "조건에 맞는 회사가 없습니다. 조건을 하나씩 지우거나 시가총액을 낮춰 보세요."),
      rows.length > limit ? h("button.more", { type: "button", onclick: () => { limit += 100; drawTable(); } }, `${(rows.length - limit).toLocaleString("ko-KR")}개 더 있습니다. 더 보기`) : "");
  }

  // ------------------------------------------------ 오른쪽: 고른 회사
  function drawSide() {
    const x = chosen;
    if (!x) return side.replaceChildren(h("h2", null, "고른 회사"), h("p.sub", null, "표나 점을 누르면 그 회사의 숫자와 업종 안의 위치가 나옵니다."), notes());
    let peers = SCREEN.filter(a => a.country === x.country && a.industry === x.industry), group = `${COUNTRY[x.country]} ${industryOf(x)}`;
    if (peers.length < 5) { peers = SCREEN.filter(a => a.country === x.country && a.sector === x.sector); group = `${COUNTRY[x.country]} ${sectorOf(x)}`; }
    const line = k => {
      const v = peers.map(a => a[k]).filter(a => a !== null), mid = middle(v);
      if (x[k] === null || v.length < 5) return h("div.xpeer", null, h("span", null, METRIC[k][0]), h("span.sub", null, x[k] === null ? "" : "비교할 회사가 적음"), h("b", null, show(k, x[k]) || (k === "per" && x.ni !== null && x.ni <= 0 ? "적자" : "없음")), h("span.sub", null, mid === null ? "" : show(k, mid)));
      const below = v.filter(a => a < x[k]).length, place = below / Math.max(1, v.length - 1);
      return h("div.xpeer", null, h("span", null, METRIC[k][0]), hint(h("div.xbar" + (METRIC[k][2] ? "" : ".rev"), null, h("i", { style: `left:${Math.min(1, place) * 100}%` })), () => [METRIC[k][0], `${group} ${v.length}곳 가운데 낮은 쪽에서 ${below + 1}번째`]), h("b", null, show(k, x[k])), h("span.sub", null, show(k, mid)));
    };
    const fact = (a, b, c) => h("div.line", null, h("div", null, h("b", null, a), c ? h("div.sub", null, c) : null), h("b", null, b));
    const own = ((D.stocks && D.stocks.items) || []).find(a => a.code === x.id && !a.error), fake = D.sample;
    const why = [x.flags & 1 ? "한국거래소가 관리종목이나 투자주의로 지정한 회사입니다." : "", x.flags & 2 ? "순이익이 영업이익보다 훨씬 큽니다. 한 번뿐인 이익이나 자회사 이익 때문에 PER이 낮아 보일 수 있습니다." : "", x.flags & 4 ? "지배주주 몫을 따로 찾지 못해 자회사의 다른 주주 몫까지 넣고 계산했습니다. PER과 PBR이 실제보다 낮을 수 있습니다." : "", x.equity !== null && x.equity <= 0 ? "자기자본이 마이너스라 PBR과 ROE를 내지 않습니다." : ""].filter(Boolean);
    side.replaceChildren(
      h("div.who", null, badge(x.name, numbers.get(x), "l"), h("div", null, h("b", { style: "font-size:20px;white-space:normal;word-break:keep-all" }, x.name), h("span.sub", null, `${x.id} · ${T.markets[x.market]} · ${industryOf(x)}`))),
      h("div", { style: "display:flex;align-items:baseline;gap:10px;margin-top:14px" }, h("span.mega", null, quote(x)), move("b", x.change, 2)),
      h("div.strip", null, h("div", null, h("span", null, "PER"), h("b", null, show("per", x.per) || (x.ni !== null && x.ni <= 0 ? "적자" : "없음"))), h("div", null, h("span", null, "PBR"), h("b", null, show("pbr", x.pbr) || "없음")), h("div", null, h("span", null, "시가총액"), h("b", null, won(x.won)))),
      why.length ? h("div.warn", null, why.map(t => h("div", null, t))) : "",
      h("h3", null, `${group} ${peers.length}곳 안의 위치`),
      h("div.xpeer.xphead", null, h("span", null, ""), h("span", null, "낮음 ↔ 높음"), h("span", null, "이 회사"), h("span", null, "가운데값")),
      ...["per", "pbr", "psr", "roe", "margin", "growth", "debt"].map(line),
      h("h3", null, `최근 4개 분기 (${x.period}까지)`),
      fact("매출", money(x, x.revenue), x.growth === null ? "" : `그 전 1년보다 ${signed(x.growth)}`), fact("영업이익", money(x, x.op), x.opgrowth === null ? "" : `그 전 1년보다 ${signed(x.opgrowth)}`), fact("순이익", money(x, x.ni)), fact("자기자본", money(x, x.equity)),
      own ? h("a.cta", { href: "#stock/" + x.id }, "가치평가 자세히 보기") : "",
      fake ? "" : h("a.cta" + (own ? ".ghost" : ""), { target: "_blank", rel: "noopener", href: x.country === "KR" ? "https://dart.fss.or.kr/html/search/SearchCompany_M2.html?textCrpNM=" + x.id : `https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=${encodeURIComponent(x.id)}&type=10-` }, x.country === "KR" ? "DART 공시 보기" : "SEC 공시 보기"),
      notes());
    side.scrollTop = 0;
  }
  const left0 = c => (T.total[c] || 0) - SCREEN.filter(x => x.country === c).length;
  const gone = (c, name) => left0(c) === (T.total[c] || 0) ? `${name} 재무 자료는 아직 없음` : `${name} ${left0(c).toLocaleString("ko-KR")}곳`;
  const notes = () => h("footer", null,
    h("div", null, `시세 한국 ${T.priceDay.KR}, 미국 ${T.priceDay.US} · 1달러 ${Math.round(T.usdkrw).toLocaleString("ko-KR")}원`), h("div", null, `출처: ${T.source}`),
    h("div", null, `재무 숫자가 없거나 결산월이 달라 뺀 회사: ${gone("KR", "한국")}, ${gone("US", "미국")}`));

  function pick(x) {
    chosen = x; drawPlot(); drawTable(); drawSide();
    if (small()) side.scrollIntoView({ behavior: "smooth" });
  }
  function update() {
    hit = SCREEN.filter(x => screenPasses(x)); limit = 60; save();
    if (!asked && !hit.includes(chosen)) chosen = hit.length ? [...hit].sort((a, b) => b.won - a.won)[0] : null;
    drawHero(); drawPlot(); drawTable(); drawSide();
  }
  const main = h("main.scrolls", null,
    title("조건에 맞는 회사를 전체 상장사에서 찾습니다", [
      "지표는 모두 최근 4개 분기 합계와 지배주주 몫으로 계산했습니다. 값이 없는 회사는 그 지표의 조건을 걸면 빠집니다.",
      "PER과 PBR이 낮은 데는 이유가 있는 경우가 많습니다. 여기서 나온 목록은 살 종목이 아니라 더 살펴볼 후보입니다."]),
    hero, h("div.bar", { style: "margin:6px 0 10px" }, presets, h("button.tag.xjump", { type: "button", onclick: () => left.scrollIntoView({ behavior: "smooth" }) }, "조건 바꾸기")),
    h("section.card.xmap2", null, h("div.bar", null, seg(Object.entries(AXES).map(([k, v]) => [k, v[0]]), SC.axes, k => { SC.axes = k; save(); drawPlot(); }, "점 그림의 축"),
      h("div.legend", null, h("span", null, h("i", { style: "background:var(--blue)" }), "한국"), h("span", null, h("i", { style: "background:var(--gold)" }), "미국"), h("span", null, h("i", { style: "background:#4a5163" }), "조건 밖"), h("span", null, "클수록 시가총액이 큼"))), plot),
    h("section.card.xlist", null, list));
  view.className = "market screen";
  view.replaceChildren(left, main, side);
  drawFilters(); update();
  new ResizeObserver(() => plot.isConnected && drawPlot()).observe(plot);
}
const screenTargets = () => SCREEN.map((x, i) => ({ name: x.name, sub: `${x.id} · 종목 찾기`, go: "screen/" + x.id, pic: badge(x.name, i, "s") }));
