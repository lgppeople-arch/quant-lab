// ---------------------------------------------------------------- 종목 가치평가
const won = v => v === null || v === undefined ? "" : Math.abs(v) >= 1e12 ? (v / 1e12).toLocaleString("ko-KR", { maximumFractionDigits: 1 }) + "조" : Math.round(v / 1e8).toLocaleString("ko-KR") + "억";
const krw = v => Math.round(v).toLocaleString("ko-KR") + "원";
const about = v => v > 0 ? krw(Number(v.toPrecision(3))) : "0원 이하";   // 가정으로 계산한 값은 세 자리까지만 뜻이 있다
const times = v => v === null || v === undefined ? "" : v.toFixed(1) + "배";
const BASE_KO = { ttm: "최근 4개 분기", avg: "3년 평균" };

function stock(arg) {
  const T = D.stocks;
  if (!T || T.error || !T.items.length) return view.replaceChildren(h("div.soonbox", null, h("h1", null, "종목 자료가 없습니다"), h("p.sub", null, (T && T.error) || "")));
  const S = T.items.find(x => x.code === arg) || T.items[0];
  const set = { r: T.r, gt: T.gt, base: S.base && !(S.base.ttm.fcf > 0) && S.base.avg.fcf > 0 ? "avg" : "ttm", g: S.growth };

  const growthText = s => {
    if (s.block) return "성장률 계산 안 함";
    const [a, b] = ["ttm", "avg"].map(k => { const g = Value.implied(s.ev, s.base[k].fcf, T.r, T.gt); return g === null ? "없음" : signed(g); });
    return `최근 ${a}, 3년 평균 ${b}`;
  };
  const left = h("aside", { id: "left" }, h("h2", null, "회사"),
    T.items.map(s => h("button.pick", { type: "button", "aria-pressed": String(s === S), onclick: () => { location.hash = "stock/" + s.code; } },
      h("b", null, s.name), s.health ? h("span.tag", null, `체력 ${Math.round(s.health.total)}점`) : h("span.tag", null, "체력 없음"),
      h("span.sub", null, s.error ? "자료 없음" : krw(s.price)), s.error ? null : h("span.sub", null, growthText(s)))),
    h("p.sub", null, "회사 밑의 %는 주가에 담긴 성장률입니다. 지금 주가가 맞으려면 현금흐름이 10년간 매년 얼마나 늘어야 하는지를 최근 4개 분기 기준과 3년 평균 기준으로 구했습니다. 낮다고 좋은 회사라는 뜻은 아닙니다."),
    h("p.sub", null, "회사 목록은 site/config/stocks.yaml 에서 바꿉니다."));
  view.className = "stock";
  if (S.error) return view.replaceChildren(left, h("main", null, h("h1", null, S.name), h("p", null, S.error)), h("aside", { id: "right" }, stockFooter()));

  const pick = h("select.pickstock", { "aria-label": "회사 고르기", onchange: e => { location.hash = "stock/" + e.target.value; } }, T.items.map(s => h("option", { value: s.code, selected: s === S }, s.name)));
  const head = h("div"), now = h("div.now", { style: "margin-top:12px" }), field = h("div.field"), grid = h("div"), notes = h("div");
  const slider = (id, label, min, max, step, get, put) => {
    const out = h("output", { for: id }, pct(get()));
    return h("label.slide", null, h("span", null, label, " ", out), h("input", { id, type: "range", min, max, step, value: get(), oninput: e => { put(Number(e.target.value)); out.textContent = pct(get()); draw(); } }));
  };
  const controls = h("div.controls", null,
    h("div", null, h("span.sub", null, "이익 기준"), seg(Object.entries(BASE_KO), set.base, k => { set.base = k; draw(); })),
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
    head.replaceChildren(...title(g === null ? `${S.name}: 이 기준으로는 주가에 담긴 성장률을 구할 수 없습니다`
      : g >= 0 ? `${S.name}: ${BASE_KO[set.base]} 기준으로, 지금 주가가 맞으려면 현금흐름이 10년간 매년 ${pct(g)} 늘어야 합니다` : `${S.name}: ${BASE_KO[set.base]} 기준으로, 현금흐름이 10년간 매년 ${pct(-g)}씩 줄어도 맞는 주가입니다`,
      ["막대는 방법마다 계산한 주당가치의 낮은 값부터 높은 값까지이고, 흰 점이 가운데 값, 노란 선이 지금 주가입니다.",
       "막대들이 서로 멀리 떨어져 있으면 가정에 따라 답이 크게 달라지는 회사라는 뜻입니다. 예측이나 목표주가가 아닙니다."]));
    now.replaceChildren(
      h("div", null, h("span.sub", null, "주가에 담긴 성장률"), h("span.big", null, g === null ? "없음" : signed(g))),
      h("div", null, h("span.sub", null, `${BASE_KO[other]} 이익으로 보면`), g2 === null ? "구할 수 없음" : `매년 ${signed(g2)}`),
      h("div", null, h("span.sub", null, S.past === null ? "과거 매출 성장률" : `${S.pastYears[0]}~${S.pastYears[1]}년 매출`), S.past === null ? "자료 부족" : `매년 ${signed(S.past)}`),
      h("div", null, h("span.sub", null, `${S.day} 종가`), krw(S.price)));

    const rows = ranges(), vals = rows.filter(r => r.length === 5), top = Math.min(Math.max(S.price * 1.25, ...vals.map(r => r[4] * 1.03)), S.price * 3.2);
    const x = v => Math.max(0, Math.min(v / top, 1)) * 100;
    field.replaceChildren(h("div.fr.fh", null, h("span"), h("div.track", null, h("b", { style: x(S.price) > 70 ? `right:${100 - x(S.price)}%` : `left:${x(S.price)}%` }, `지금 ${krw(S.price)}`)), h("span")),
      ...rows.map(r => h("div.fr", null, h("div", null, h("b", null, r[0]), h("span.sub", null, r[1])),
        r.length === 3 ? h("div.why.sub", null, r[2]) : [
          h("div.track", null, r[2] < top ? h("i.range", { style: `left:${x(r[2])}%;width:${Math.max(x(r[4]) - x(r[2]), .6)}%` }) : null, r[3] > 0 && r[3] < top ? h("i.mid", { style: `left:${x(r[3])}%` }) : null,
            h("i.price", { style: `left:${x(S.price)}%` }), r[4] > top ? h("span.over", null, r[3] < top ? "→" : r[2] < top ? "가운데 값은 그림 밖 →" : "그림 밖 →") : null),
          h("div.nums", null, h("b", null, about(r[3])), h("span.sub", null, `${about(r[2])} ~ ${about(r[4])}`))])));

    const rs = [-.02, -.01, 0, .01, .02].map(d => set.r + d), gs = [0, .01, .02];
    grid.replaceChildren(S.block || !(b.fcf > 0) ? "" : h("div", null, h("h2", null, "할인율을 바꾸면 주가에 담긴 성장률은"),
      table(["할인율", ...gs.map(v => `영구 성장 ${pct(v, 0)}`)], rs.map(r => h("tr" + (r === set.r ? ".now-row" : ""), null, h("td", null, pct(r)), gs.map(v => { const y = Value.implied(S.ev, b.fcf, r, v); return h("td", null, y === null ? "" : signed(y)); }))))));

    const N = S.base.ttm.ni, A = S.base.avg.ni, w = [];
    if (N > 0 && A > 0 && (N / A >= 2 || N / A <= .5)) w.push(`최근 4개 분기 순이익이 3년 평균의 ${(N / A).toFixed(1)}배입니다. 지금 이익이 이어진다고 볼 때와 평소 수준으로 돌아간다고 볼 때의 답이 크게 다르니, 위의 '이익 기준'을 바꿔 비교해 보세요.`);
    if (N > 0 && A !== null && A <= 0) w.push("3년 평균 순이익은 적자입니다. 최근 이익이 이어질지가 가장 중요한 가정입니다.");
    if (rows[0].length === 5 && rows[0][3] > S.price * 3) w.push("DCF 값이 지금 주가의 3배를 넘습니다. 지금의 현금흐름이 줄지 않고 10년간 더 늘어난다고 가정한 값이라, 시장은 그렇게 보지 않는다는 뜻으로 읽는 편이 안전합니다. 목표주가가 아닙니다.");
    if (S.debtProxy) w.push("재무제표에 차입금 줄이 따로 없어 금융부채 전체를 빚으로 봤습니다.");
    if (!S.block && -S.netDebt > S.cap * .2) w.push(`빚을 뺀 현금이 시가총액의 ${pct(-S.netDebt / S.cap, 0)}입니다.${S.deposits ? " 고객이 맡긴 돈은 뺐습니다." : ""} 다른 부채 줄에 고객 돈이 섞여 있으면 주가에 담긴 성장률은 실제보다 낮게 나옵니다.`);
    const bad = S.checks.filter(c => !c.same).length;
    if (bad) w.push(`DART 주요계정과 다른 숫자가 ${bad}개 있습니다. 오른쪽 대조표를 확인하세요.`);
    notes.replaceChildren(w.length ? h("div.helptext", null, h("b", null, "볼 때 주의할 점"), w.map(t => h("div", null, "· " + t))) : "");
  }

  const cell = v => h("td" + (v < 0 ? ".down" : ""), null, won(v));
  const years = h("div", null, h("h2", null, "연도별 숫자 (원)"),
    table(["기간", "매출", "영업이익", "순이익(지배)", "잉여현금흐름", "공시일"], [...S.years].reverse().map((y, i) => h("tr" + (i ? "" : ".now-row"), null, h("td", null, y.label), cell(y.revenue), cell(y.oi), cell(y.ni), cell(y.fcf),
      h("td", null, h("a", { href: y.url, target: "_blank", rel: "noopener" }, y.disclosed))))),
    h("p.sub", null, "공시일을 누르면 DART 원문이 열립니다. 잉여현금흐름은 영업현금흐름에서 설비와 무형자산 투자를 빼고 이자 효과를 되돌린 값입니다. 과거 숫자는 그해에 공시한 값이라 나중에 고쳐 발표한 숫자와 다를 수 있고, 빈칸은 원문에서 찾지 못한 숫자입니다."));

  view.replaceChildren(left, h("main", null, pick, head, now, controls, notes, field, grid, years), h("aside", { id: "right" }, ...healthPanel(S), ...bridge(S), ...checkPanel(S), stockFooter()));
  draw();
}

function healthPanel(S) {
  const H = S.health;
  if (!H) return [h("h2", null, "체력 점수"), h("p.sub", null, S.healthWhy)];
  const val = i => i.key.endsWith("ratio") ? pct(i.value, 0) : pct(i.value), med = i => i.key.endsWith("ratio") ? pct(i.median, 0) : pct(i.median);
  return [
    h("h2", null, "체력 점수"),
    h("div.now", null, h("div", null, h("span.big", null, Math.round(H.total)), h("span", null, " / 100"))),
    h("p.sub", null, `${H.year}년 사업보고서로 ${H.peers.join(", ")} 안에서 매긴 순위입니다. 1등이면 100점, 꼴찌면 0점입니다.${H.custom ? " 비교 업종은 직접 묶었습니다." : ""} 주가가 싼지는 들어 있지 않습니다.`),
    ...H.cats.map(c => h("details.cat", null,
      h("summary", null, h("span", null, c.name), h("i.meter", null, h("i", { style: `width:${c.score}%` })), h("b", null, Math.round(c.score))),
      c.items.map(i => h("div.item", null, h("span", null, i.name), h("b", null, val(i)), h("span.sub", null, `업종 가운데 값 ${med(i)} · ${i.n}곳 중 ${i.rank}위${i.high ? "" : " (낮을수록 좋음)"}`))))),
    S.lender ? h("p.sub", null, "빌린 돈이 자기자본보다 많은 회사입니다. 할부금융 같은 사업이 섞여 있으면 안전성과 현금창출력 점수가 실제보다 낮게 나옵니다.") : null,
    h("p.sub", null, "이름을 누르면 어떤 숫자 때문에 나온 점수인지 보입니다.")];
}

const bridge = S => [h("h2", null, "시가총액에서 기업가치까지"), table(null, [
  ["시가총액(우선주 포함)", S.cap], ["+ 빚(차입금, 사채)", S.debt], ...(S.deposits ? [["+ 고객이 맡긴 돈", S.deposits]] : []), ["- 현금", -(S.cash ?? 0)], ["- 단기 금융자산", -S.liquid], ["+ 자회사의 외부 주주 몫", S.nci], ["기업가치", S.ev],
].map(([n, v], i) => h("tr" + (n === "기업가치" ? ".now-row" : ""), null, h("td", null, n), h("td", null, won(v))))),
  h("p.sub", null, h("a", { href: S.url, target: "_blank", rel: "noopener" }, S.report), ` 기준, 주식 수는 ${S.sharesAsOf} 자기주식 제외. 지금 PER ${S.perNow === null ? "적자" : times(S.perNow)}, PBR ${times(S.pbrNow)}.`)];

const checkPanel = S => {
  if (!S.checks.length) return [];
  const ok = S.checks.filter(c => c.same).length;
  return [h("h2", null, "DART 숫자와 대조", h("span.tag" + (ok === S.checks.length ? ".ok" : ".on"), null, `${ok}/${S.checks.length} 일치`)),
    h("details", null, h("summary", null, "대조표 보기"), table(["항목", "이 화면", "DART 주요계정"], S.checks.map(c => h("tr" + (c.same ? "" : ".now-row"), null, h("td", null, `${c.report} ${c.name}`), h("td", null, won(c.ours) || "못 찾음"), h("td", null, won(c.dart))))))];
};

const stockFooter = () => h("footer", null, h("div", null, `만든 시각 ${D.madeAt}`),
  h("div", null, D.stocks.sample ? "출처: 가짜 데이터" : "출처: OpenDART(재무제표, 주식 수), Yahoo Finance(주가), 한국거래소 KIND(업종)"),
  h("div", null, "우선주도 보통주 가격으로 계산합니다. 리스부채는 빚에 넣지 않았습니다. 투자 권유가 아니라 판단 자료입니다."));
