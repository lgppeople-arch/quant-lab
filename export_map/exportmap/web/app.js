{
const $ = id => document.getElementById(id);
const BLUE = '#6d8ff0', GOLD = '#c98a1f', LOST = '#56627f', SEOUL = [126.98, 37.57];
const esc = s => String(s).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);

// ---------- 자료 ----------
const itemName = {}, itemInd = {}, indItems = {}, indName = {};
for (const ind of DATA.industries) {
  indName[ind.id] = ind.name;
  indItems[ind.id] = ind.items.map(([c, n]) => (itemName[c] = n, itemInd[c] = ind.id, c));
}
const ALL = Object.keys(itemName), EX = ALL.filter(c => itemInd[c] !== 'semi');
const countryName = {}, countryPos = {};
for (const [c, n, lon, lat] of DATA.countries) countryName[c] = n, countryPos[c] = [lon, lat];

const last = DATA.months.length - 1;
const S = {view: location.hash === '#korea' ? 'korea' : 'world', sel: 'all', country: null, region: null, m: last, sort: 'amount'};
const itemsOf = sel => sel === 'all' ? ALL : sel === 'ex' ? EX : indItems[sel] || [sel];
const selName = sel => sel === 'all' ? '전체' : sel === 'ex' ? '반도체 제외' : indName[sel] || itemName[sel];
const place = () => S.view === 'world' ? S.country : S.region;
const table = () => S.view === 'world' ? DATA.country : DATA.sgg;
const placeName = k => S.view === 'world' ? countryName[k] : DATA.regionLabels[k] || k;
const sum = lines => { const t = Array(DATA.months.length).fill(0); for (const l of lines) if (l) l.forEach((v, i) => t[i] += v); return t; };
const series = (sel, p = place()) => sum(itemsOf(sel).map(c => p ? table()[c]?.[p] : DATA.world[c]));
const byPlace = sel => {
  const out = {};
  for (const c of itemsOf(sel)) for (const [k, l] of Object.entries(table()[c] || {})) (out[k] ||= []).push(l);
  return Object.entries(out).map(([k, ls]) => ({k, line: sum(ls)})).map(o => ({...o, cur: o.line[S.m], prev: o.line[S.m - 12]})).filter(o => o.cur || o.prev);
};
const eok = v => { const x = v / 1e5, a = Math.abs(x); return x === 0 ? '0' : a < .01 ? '0.01 미만' : x.toLocaleString('ko-KR', {minimumFractionDigits: a < 100 ? 2 : 1, maximumFractionDigits: a < 100 ? 2 : 1}); };
const yoy = (c, p) => !p ? (c ? '신규' : '-') : c / p - 1 > 9.99 ? '999%↑' : (c >= p ? '+' : '−') + Math.abs((c / p - 1) * 100).toFixed(Math.abs(c / p - 1) < 1 ? 1 : 0) + '%';
const dir = (c, p) => c > p ? 'up' : c < p ? 'down' : '';
const yoyHtml = (c, p) => `<span class="${dir(c, p)}">${yoy(c, p)}</span>`;
const mon = i => { const [y, m] = DATA.months[i].split('-'); return {y, m: +m}; };

// ---------- 목록 ----------
function spark(line, w, h, big) {
  const now = line.slice(S.m - 11, S.m + 1), old = line.slice(Math.max(0, S.m - 23), S.m - 11), max = Math.max(...now, ...old, 1);
  const e = big ? 5 : 3, pts = (a, off) => a.map((v, i) => `${((i + off) / 11 * (w - 2 * e) + e).toFixed(1)},${(h - e - v / max * (h - 2 * e)).toFixed(1)}`).join(' ');
  const p = pts(now, 0), end = p.split(' ').pop().split(',');
  return `<svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" aria-hidden="true">` +
    (big ? `<polygon points="${e},${h - e} ${p} ${w - e},${h - e}" fill="${GOLD}" opacity=".22"/>` : '') +
    `<polyline points="${pts(old, 12 - old.length)}" fill="none" stroke="${BLUE}" stroke-width="${big ? 2 : 1.2}" opacity=".8"/>` +
    `<polyline points="${p}" fill="none" stroke="${GOLD}" stroke-width="2"/><circle cx="${end[0]}" cy="${end[1]}" r="${big ? 4 : 2.5}" fill="${GOLD}"/></svg>`;
}
function rowHtml(attrs, name, sub, line, pressed, cls = '') {
  const c = line[S.m], p = line[S.m - 12];
  return `<button class="row ${cls}" ${attrs} title="${esc([name, sub].filter(Boolean).join(' · '))}" aria-pressed="${pressed}"><span><b>${esc(name)}</b>${sub ? `<i>${esc(sub)}</i>` : ''}</span>${spark(line, 46, 20)}<span class="n">${eok(c)}</span><span class="n">${yoyHtml(c, p)}</span></button>`;
}
function drawLeft() {
  const line = series(S.sel), c = line[S.m], p = line[S.m - 12], {y, m} = mon(S.m), open = itemInd[S.sel] || S.sel;
  const base = S.sel === 'ex' ? 'ex' : 'all';
  let h = `<div class="sub">${y}년 ${m}월 · ${place() ? esc(placeName(place())) + ' · ' : ''}${esc(S.sel === 'all' ? '주요 품목 합계' : selName(S.sel))}</div>
    <p id="big">${eok(c)} <small>억 달러</small></p><div>전년 같은 달보다 ${yoyHtml(c, p)}</div>
    <div style="margin:10px 0 2px">${spark(line, 250, 64, true)}</div>
    <div class="sub"><span style="color:${GOLD}">━</span> 최근 12개월 &nbsp;<span style="color:${BLUE}">━</span> 그 전 12개월</div>
    <div class="seg" style="margin-top:12px"><button data-sel="all" style="flex:1" aria-pressed="${S.sel !== 'ex'}">전체</button><button data-sel="ex" style="flex:1" aria-pressed="${S.sel === 'ex'}">반도체 제외</button></div>
    <h2>업종 <span class="sub">억 달러 · 전년비</span></h2>`;
  h += rowHtml(`data-sel="${base}"`, selName(base), '', series(base), S.sel === base);
  for (const ind of DATA.industries) {
    if (S.sel === 'ex' && ind.id === 'semi') continue;
    h += rowHtml(`data-sel="${ind.id}"`, ind.name, '', series(ind.id), S.sel === ind.id);
    if (open === ind.id) for (const it of indItems[ind.id]) h += rowHtml(`data-sel="${it}"`, itemName[it], 'HS ' + it, series(it), S.sel === it, 'item');
  }
  h += `<footer>품목 ${ALL.length}개를 골라 더한 값이라 우리나라 전체 수출액과는 다릅니다.<br>자료: ${DATA.sample ? '화면 확인용으로 만든 가짜 숫자' : '관세청 수출입실적(공공데이터포털), ' + esc(DATA.madeOn) + ' 받음'}. 지역은 만든 공장의 주소 기준.<br>지도: 통계청 SGIS, vuski/admdongkor(CC BY 4.0), Natural Earth</footer>`;
  keepScroll($('left'), h);
}
function keepScroll(el, h) { const t = el.scrollTop; el.innerHTML = h; el.scrollTop = t; }
function drawRight() {
  const rows = byPlace(S.sel), world = S.view === 'world', what = world ? '나라' : '지역';
  const key = {amount: o => -o.cur, up: o => o.prev - o.cur, down: o => o.cur - o.prev}[S.sort];
  rows.sort((a, b) => key(a) - key(b));
  const total = series(S.sel, null), its = itemsOf(S.sel);
  let h = `<h2 style="margin-top:0">${what}<span class="sorts">${[['amount', '금액순'], ['up', '늘어난 순'], ['down', '줄어든 순']].map(([k, n]) => `<button data-sort="${k}" aria-pressed="${S.sort === k}">${n}</button>`).join('')}</span></h2>`;
  for (const o of rows.slice(0, 25)) {
    const lead = its.length > 1 ? itemName[its.reduce((a, b) => (table()[b]?.[o.k]?.[S.m] || 0) > (table()[a]?.[o.k]?.[S.m] || 0) ? b : a)] : '';
    const part = total[S.m] ? (o.cur / total[S.m] * 100).toFixed(1) + '%' : '';
    h += rowHtml(`data-place="${esc(o.k)}"`, placeName(o.k), [part, lead].filter(Boolean).join(' · '), o.line, place() === o.k);
  }
  if (!rows.length) h += '<p class="sub">이 품목은 자료가 없습니다.</p>';
  const rest = total[S.m] - rows.reduce((t, o) => t + o.cur, 0);
  if (rest > 0) h += `<p class="sub">${world ? '목록에 없는 나라' : '지역을 알 수 없는 금액'}: ${eok(rest)}억 달러</p>`;
  const moved = ALL.filter(c => itemsOf(S.sel === 'ex' ? 'ex' : 'all').includes(c)).map(c => ({c, line: series(c)})).map(o => ({...o, d: o.line[S.m] - o.line[S.m - 12]})).filter(o => o.d).sort((a, b) => b.d - a.d);
  const ups = moved.filter(o => o.d > 0).slice(0, 5), downs = moved.filter(o => o.d < 0).slice(-5).reverse();
  h += `<h2>크게 달라진 품목 <span class="sub">증감 억 달러 · 전년비</span></h2>`;
  for (const o of [...ups, ...downs]) h += `<button class="row" data-sel="${o.c}" aria-pressed="${S.sel === o.c}"><span><b>${esc(itemName[o.c])}</b><i>${esc(indName[itemInd[o.c]])}</i></span>${spark(o.line, 46, 20)}<span class="n ${dir(o.d, 0)}">${o.d > 0 ? '+' : '−'}${eok(Math.abs(o.d))}</span><span class="n">${yoyHtml(o.line[S.m], o.line[S.m - 12])}</span></button>`;
  keepScroll($('right'), h);
}
function drawMonths() {
  const line = series(S.sel), max = Math.max(...line, 1), H = 60;
  $('months').innerHTML = Array.from({length: 12}, (_, k) => k + last - 11).map(i => {
    const c = line[i], p = line[i - 12], {y, m} = mon(i), px = v => Math.round(v / max * H);
    return `<button data-m="${i}" aria-pressed="${S.m === i}" aria-label="${y}년 ${m}월 ${eok(c)}억 달러 ${yoy(c, p)}" title="${y}년 ${m}월 ${eok(c)}억 달러 ${yoy(c, p)}">` +
      (c >= p ? `<span class="g" style="height:${px(c - p)}px"></span>` : `<span class="l" style="height:${px(p - c)}px"></span>`) +
      `<span class="b" style="height:${px(Math.min(c, p))}px"></span>${m === 1 || i === last - 11 ? y.slice(2) + '.' + m : m + '월'}</button>`;
  }).join('');
}

// ---------- 그림 공통 ----------
const cv = $('cv'), g = cv.getContext('2d');
let W = 0, H = 0, rot = [-150, -36], zoom = 1, hits = [];
const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
const FONT = '"Pretendard Variable",Pretendard,"Apple SD Gothic Neo","Noto Sans KR",sans-serif';
const worldGeo = topojson.feature(WORLD, WORLD.objects.countries), kObj = Object.values(KOREA.objects)[0], kGeo = topojson.feature(KOREA, kObj);
const rand = n => { const x = Math.sin(n * 127.1 + 3.7) * 43758.5453; return x - Math.floor(x); };
const UNITS = [1, 2, 5].flatMap(a => [1, 10, 100, 1e3, 1e4, 1e5, 1e6].map(b => a * b)).sort((a, b) => a - b); // 천 달러
const unitFor = (total, dots) => UNITS.find(u => total / u <= dots) || UNITS.at(-1);
const unitText = u => u >= 1e5 ? (u / 1e5).toLocaleString() + '억 달러' : u >= 10 ? (u / 10).toLocaleString() + '만 달러' : (u * 1000).toLocaleString() + ' 달러';
const split = (o, u) => { const b = Math.min(o.cur, o.prev), n = v => v > 0 ? Math.max(1, Math.round(v / u)) : 0; return [n(b), n(o.cur - b), n(o.prev - b)]; };

// 확대 버튼과 범례 자리에는 이름표를 두지 않는다
const reserved = () => ['zoom', 'legend'].map($).filter(e => e.offsetWidth).map(e => [e.offsetLeft, e.offsetTop, e.offsetWidth, e.offsetHeight]);
function label(o, x, y, placed, spots, far) {
  g.font = `600 13px ${FONT}`; const n = placeName(o.k), a = eok(o.cur), r = yoy(o.cur, o.prev), w1 = g.measureText(n).width;
  g.font = `500 13px ${FONT}`; const wa = g.measureText(a + ' ').width, w = Math.max(w1, wa + g.measureText(r).width) + 14, h = 38;
  for (const [dx, dy] of spots) {
    const bx = x + (dx < 0 ? dx - w : dx > 0 ? dx : -w / 2), by = y + (dy < 0 ? dy - h : dy > 0 ? dy : -h / 2);
    if (bx < 4 || by < 4 || bx + w > W - 4 || by + h > H - 4) continue;
    if (placed.some(q => bx < q[0] + q[2] + 3 && q[0] < bx + w + 3 && by < q[1] + q[3] + 3 && q[1] < by + h + 3)) continue;
    placed.push([bx, by, w, h]);
    if (Math.hypot(dx, dy) > far) { g.strokeStyle = 'rgba(170,190,240,.6)'; g.lineWidth = 1; g.beginPath(); g.moveTo(x, y); g.lineTo(Math.max(bx, Math.min(x, bx + w)), Math.max(by, Math.min(y, by + h))); g.stroke(); }
    g.fillStyle = 'rgba(10,16,32,.86)'; g.strokeStyle = place() === o.k ? '#8fa9ff' : '#2b3a63'; g.lineWidth = 1;
    g.beginPath(); g.roundRect(bx, by, w, h, 6); g.fill(); g.stroke();
    g.textBaseline = 'middle'; g.textAlign = 'left';
    g.font = `600 13px ${FONT}`; g.fillStyle = '#eef2fb'; g.fillText(n, bx + 7, by + 12);
    g.font = `500 13px ${FONT}`; g.fillText(a, bx + 7, by + 27);
    g.fillStyle = {up: '#ff7a7a', down: '#74b0ff'}[dir(o.cur, o.prev)] || '#9aa6c0'; g.fillText(r, bx + 7 + wa, by + 27);
    hits.push({k: o.k, o, box: [bx, by, w, h]});
    return true;
  }
}

// ---------- 지구본 ----------
let nodes = [], unit = 1;
const worldR = () => Math.min(W, H) * .46 * zoom;
function prepWorld() {
  const rows = byPlace(S.sel).filter(o => countryPos[o.k]).sort((a, b) => b.cur - a.cur);
  const total = rows.reduce((t, o) => t + Math.max(o.cur, o.prev), 0);
  unit = unitFor(total, 5000);
  const top = Math.max(...rows.map(o => o.cur), 1);
  nodes = rows.map(o => ({...o, dots: split(o, unit), w: Math.sqrt(o.cur / top)}));
}
function drawWorld(t) {
  const R = worldR(), cx = W / 2, cy = H / 2, proj = d3.geoOrthographic().scale(R).translate([cx, cy]).rotate(rot).clipAngle(90), path = d3.geoPath(proj, g);
  const halo = g.createRadialGradient(cx - R * .1, cy, R * .92, cx - R * .1, cy, R * 1.22);
  halo.addColorStop(0, 'rgba(70,120,255,.6)'); halo.addColorStop(.35, 'rgba(50,95,230,.2)'); halo.addColorStop(1, 'rgba(30,60,180,0)');
  g.fillStyle = halo; g.fillRect(0, 0, W, H);
  const sea = g.createRadialGradient(cx + R * .25, cy - R * .25, R * .1, cx, cy, R);
  sea.addColorStop(0, '#0d1630'); sea.addColorStop(.8, '#080e20'); sea.addColorStop(1, '#16306f');
  g.fillStyle = sea; g.beginPath(); path({type: 'Sphere'}); g.fill();
  g.strokeStyle = 'rgba(110,140,220,.08)'; g.lineWidth = 1; g.beginPath(); path(d3.geoGraticule10()); g.stroke();
  g.fillStyle = '#1b2745'; g.strokeStyle = '#33456f'; g.lineWidth = .6; g.beginPath(); path(worldGeo); g.fill(); g.stroke();

  const toRad = Math.PI / 180, r3 = d3.geoRotation(rot);
  const at = (ll, h) => { const [a, b] = r3(ll).map(v => v * toRad), c = Math.cos(b); return [cx + R * h * c * Math.sin(a), cy - R * h * Math.sin(b), c * Math.cos(a)]; };
  const ratio = R / (Math.min(W, H) * .46), dotR = 1.3 * Math.min(1, Math.min(W, H) / 560) * Math.max(.8, Math.min(1.5, Math.sqrt(ratio)));
  const seen = nodes.map(n => { const [x, y, z] = at(countryPos[n.k], 1); return {n, x, y, z, ax: x, ay: y, r: 2 + Math.sqrt(n.dots[0] + n.dots[1] + n.dots[2]) * dotR * 1.12}; });
  g.globalCompositeOperation = 'lighter';
  for (const s of seen) {
    const inter = d3.geoInterpolate(SEOUL, countryPos[s.n.k]), far = d3.geoDistance(SEOUL, countryPos[s.n.k]), lines = Math.max(1, Math.round(s.n.w * 9));
    for (let j = 0; j < lines; j++) {
      const lift = (.12 + .3 * far / Math.PI) * (1 + (j - lines / 2) * .13), pt = u => at(inter(u), 1 + lift * Math.sin(Math.PI * u)), show = (p) => p[2] > 0 || Math.hypot(p[0] - cx, p[1] - cy) > R;
      g.strokeStyle = j % 3 ? BLUE : GOLD; g.globalAlpha = .16 + .28 * s.n.w; g.lineWidth = .9; g.beginPath();
      let on = false;
      for (let i = 0; i <= 36; i++) { const p = pt(i / 36); if (show(p)) { on ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1]); on = true; } else on = false; }
      g.stroke();
      if (!still) { const p = pt((t / 4200 + rand(j + s.n.k.charCodeAt(0) * 7 + s.n.k.charCodeAt(1))) % 1 || 0); if (show(p)) { g.globalAlpha = .9; g.fillStyle = '#ffe2ae'; g.fillRect(p[0] - 1, p[1] - 1, 2, 2); } }
    }
  }
  g.globalAlpha = 1; g.globalCompositeOperation = 'source-over';
  const vis = seen.filter(s => s.z > .02);
  for (let k = 0; k < 30; k++) for (let i = 0; i < vis.length; i++) { // 겹치는 점 뭉치를 조금씩 밀어낸다
    const a = vis[i];
    for (let j = i + 1; j < vis.length; j++) {
      const b = vis[j], dx = b.x - a.x || .1, dy = b.y - a.y || .1, d = Math.hypot(dx, dy), need = a.r + b.r + 2;
      if (d < need) { const q = (need - d) / 2 / d, wa = b.r / (a.r + b.r) * 2, wb = 2 - wa; a.x -= dx * q * wa; a.y -= dy * q * wa; b.x += dx * q * wb; b.y += dy * q * wb; }
    }
    a.x += (a.ax - a.x) * .04; a.y += (a.ay - a.y) * .04;
  }
  for (const s of vis) {
    const [b, up, lost] = s.n.dots, all = b + up + lost;
    if (Math.hypot(s.x - s.ax, s.y - s.ay) > 6) { g.strokeStyle = 'rgba(150,170,230,.45)'; g.lineWidth = 1; g.beginPath(); g.moveTo(s.ax, s.ay); g.lineTo(s.x, s.y); g.stroke(); }
    g.fillStyle = 'rgba(8,13,28,.72)'; g.beginPath(); g.arc(s.x, s.y, s.r, 0, 7); g.fill();
    g.globalAlpha = Math.min(1, .35 + s.z * 1.6);
    for (let i = 0; i < all; i++) {
      const q = Math.sqrt(i + .5) * dotR * 1.12, a = i * 2.39996;
      g.fillStyle = i < b ? BLUE : up ? GOLD : LOST;
      g.beginPath(); g.arc(s.x + q * Math.cos(a), s.y + q * Math.sin(a), dotR * .68, 0, 7); g.fill();
    }
    g.globalAlpha = 1;
    if (place() === s.n.k) { g.strokeStyle = '#fff'; g.lineWidth = 1.5; g.beginPath(); g.arc(s.x, s.y, s.r + 3, 0, 7); g.stroke(); }
    hits.push({k: s.n.k, o: s.n, x: s.x, y: s.y, r: Math.max(s.r, 9)});
  }
  const [sx, sy, sz] = at(SEOUL, 1);
  if (sz > 0) { const q = g.createRadialGradient(sx, sy, 0, sx, sy, 16); q.addColorStop(0, '#fff'); q.addColorStop(.25, 'rgba(255,225,170,.8)'); q.addColorStop(1, 'rgba(255,190,90,0)'); g.fillStyle = q; g.beginPath(); g.arc(sx, sy, 16, 0, 7); g.fill(); }
  const placed = [...reserved(), ...vis.map(s => [s.x - s.r * .8, s.y - s.r * .8, s.r * 1.6, s.r * 1.6])], maxL = W < 600 ? 6 : 18; let n = 0;
  for (const s of [...vis].sort((a, b) => (b.n.k === place()) - (a.n.k === place()) || b.n.cur - a.n.cur)) {
    if (n >= maxL) break;
    const d = s.r * .8 + 5, side = s.x < cx ? -1 : 1;
    if (label(s.n, s.x, s.y, placed, [[side * d, 0], [side * d, d], [side * d, -d], [0, -d], [0, d], [-side * d, 0], [side * (d + 40), d + 20], [side * (d + 40), -d - 20]], d * 1.6)) n++;
  }
}

// ---------- 한국 지도 ----------
const CAP = id => /^(서울|경기|인천) /.test(id);
let kr = [], land = null;
function prepKorea() {
  const rows = byPlace(S.sel), val = Object.fromEntries(rows.map(o => [o.k, o])), max = Math.max(...rows.map(o => Math.max(o.cur, o.prev)), 1);
  unit = unitFor(max, 700);
  const inset = W > 760, off = document.createElement('canvas'), q = devicePixelRatio || 1;
  off.width = W * q; off.height = H * q; const c = off.getContext('2d'); c.scale(q, q);
  const isle = f => ['인천 옹진군', '경북 울릉군'].includes(f.properties.id);
  const pick = f => ({type: 'FeatureCollection', features: kGeo.features.filter(f)});
  const main = pick(() => true), cap = pick(f => CAP(f.properties.id)), fitMain = pick(f => !isle(f)), fitCap = pick(f => CAP(f.properties.id) && !isle(f));
  const top = H * .06, frames = [];
  if (inset) frames.push([cap, fitCap, [[W * .03, H * .24], [W * .43, H * .95]], () => true], [main, fitMain, [[W * .47, top], [W * .97, H * .95]], id => !CAP(id)]);
  else frames.push([main, fitMain, [[W * .06, H * .08], [W * .94, H * .97]], () => true]);
  kr = [];
  const maxH = H * (inset ? .3 : .26);
  frames.forEach(([geo, fit, box, owns], idx) => {
    const proj = d3.geoMercator().fitExtent(box, fit), path = d3.geoPath(proj, c);
    if (inset && idx === 1) { // 수도권을 떼어 확대했다는 표시
      const small = d3.geoPath(proj).bounds(fitCap), big = d3.geoPath(kr.proj).bounds(fitCap), grad = c.createLinearGradient(big[1][0], 0, small[0][0], 0);
      grad.addColorStop(0, 'rgba(70,100,190,.04)'); grad.addColorStop(1, 'rgba(90,125,230,.32)'); c.fillStyle = grad;
      c.beginPath(); c.moveTo(big[1][0], big[0][1]); c.lineTo(small[0][0], small[0][1]); c.lineTo(small[0][0], small[1][1]); c.lineTo(big[1][0], big[1][1]); c.fill();
    }
    c.save(); c.shadowColor = '#3f6bff'; c.shadowBlur = 26; c.shadowOffsetY = 6 * q; c.fillStyle = '#16265a'; c.beginPath(); path(geo); c.fill(); c.restore();
    for (const f of geo.features) {
      const id = f.properties.id, o = val[id], mine = owns(id);
      c.beginPath(); path(f); c.fillStyle = !mine ? '#070b16' : o ? '#23356a' : '#0f1830'; c.fill();
      c.strokeStyle = mine ? '#3b5290' : '#22305a'; c.lineWidth = .6; c.stroke();
      if (S.region === id && mine) { c.strokeStyle = '#fff'; c.lineWidth = 1.6; c.stroke(); }
      if (mine) { const [x, y] = path.centroid(f); kr.push({k: id, o: o || {k: id, cur: 0, prev: 0}, x, y, f, proj, has: !!o}); }
    }
    kr.proj = proj;
  });
  land = off;
  const per = 9, step = Math.min(2.6, maxH / (Math.max(max / unit, 1) / per)); // 한 줄에 점 9개
  for (const s of kr) s.dots = split(s.o, unit), s.per = per, s.step = step;
}
function drawKorea() {
  g.drawImage(land, 0, 0, W, H);
  const cols = kr.filter(s => s.has).sort((a, b) => a.y - b.y), placed = reserved();
  for (const s of cols) {
    const [b, up, lost] = s.dots, all = b + up + lost, w = 22, h = all / s.per * s.step;
    const glow = g.createRadialGradient(s.x, s.y, 0, s.x, s.y, 20); glow.addColorStop(0, 'rgba(125,160,255,.75)'); glow.addColorStop(1, 'rgba(80,120,255,0)');
    g.fillStyle = glow; g.beginPath(); g.ellipse(s.x, s.y, 20, 9, 0, 0, 7); g.fill();
    for (let i = 0; i < all; i++) {
      g.fillStyle = i < b ? BLUE : up ? GOLD : LOST;
      g.fillRect(s.x - w / 2 + (i % s.per + rand(i + s.x)) / s.per * w - .8, s.y - (i / s.per + rand(i * 3 + s.y) * 1.2) * s.step - .8, 1.7, 1.7);
    }
    s.h = h; placed.push([s.x - w / 2, s.y - h, w, h]);
    hits.push({k: s.k, o: s.o, box: [s.x - w / 2, s.y - h - 4, w, h + 8]});
  }
  let n = 0;
  for (const s of [...cols].sort((a, b) => (b.k === place()) - (a.k === place()) || b.o.cur - a.o.cur)) {
    if (n >= (W < 600 ? 7 : 26)) break;
    const y = s.y - s.h / 2;
    if (label({...s.o, k: s.k}, s.x, y, placed, [[15, 0], [-15, 0], [15, s.h / 2], [-15, s.h / 2], [0, s.h / 2 + 8], [0, -s.h / 2 - 6], [30, s.h / 2 + 30], [-30, s.h / 2 + 30], [30, -s.h / 2 - 24], [-30, -s.h / 2 - 24], [70, 0], [-70, 0], [60, 60], [-60, 60], [60, -60], [-60, -60], [0, s.h / 2 + 50], [0, -s.h / 2 - 50]], Math.max(22, s.h / 2 + 10))) n++;
  }
}

// ---------- 진행 ----------
let dirty = true;
function prep() { if (W) { S.view === 'world' ? prepWorld() : prepKorea(); legend(); dirty = true; } }
function frame(t) {
  if (W && (dirty || (S.view === 'world' && !still && !document.hidden))) {
    dirty = false; hits = [];
    g.setTransform(devicePixelRatio || 1, 0, 0, devicePixelRatio || 1, 0, 0); g.clearRect(0, 0, W, H);
    S.view === 'world' ? drawWorld(t) : drawKorea();
  }
  requestAnimationFrame(frame);
}
function render() {
  document.querySelectorAll('#views button').forEach(b => b.setAttribute('aria-pressed', b.dataset.v === S.view));
  $('chips').innerHTML = [S.sel !== 'all' && ['sel', selName(S.sel)], place() && ['place', placeName(place())]].filter(Boolean).map(([k, n]) => `<button data-clear="${k}" aria-label="${esc(n)} 선택 해제">${esc(n)} ✕</button>`).join('');
  $('zoom').style.display = S.view === 'world' ? '' : 'none'; cv.classList.toggle('korea', S.view === 'korea');
  drawLeft(); drawRight(); drawMonths(); prep();
}
function legend() {
  $('legend').innerHTML = `<div><em style="background:${BLUE}"></em>작년 금액</div><div><em style="background:${GOLD}"></em>늘어난 금액</div><div><em style="background:${LOST}"></em>줄어든 금액</div><div>점 하나 ${unitText(unit)}</div>`;
}
document.addEventListener('click', e => {
  const b = e.target.closest('button'); if (!b) return; const d = b.dataset;
  if (d.v) { S.view = d.v; history.replaceState(null, '', '#' + d.v); }
  else if (d.sel) S.sel = S.sel === d.sel ? (itemInd[d.sel] || 'all') : d.sel;
  else if (d.place) setPlace(d.place);
  else if (d.sort) S.sort = d.sort;
  else if (d.m) S.m = +d.m;
  else if (d.clear) d.clear === 'sel' ? S.sel = 'all' : setPlace(null);
  else if (d.z) { zoom = +d.z ? Math.max(.8, Math.min(5, zoom * d.z)) : 1; if (!+d.z) rot = [-150, -36]; dirty = true; return; }
  else return;
  render();
});
function setPlace(k) {
  if (S.view === 'world') { S.country = S.country === k ? null : k; if (S.country) { const [a, b] = d3.geoInterpolate(SEOUL, countryPos[k])(.5); rot = [-a, -Math.max(-60, Math.min(60, b))]; } }
  else S.region = S.region === k ? null : k;
}
const find = (x, y) => {
  for (const h of [...hits].reverse()) if (h.box ? x >= h.box[0] && x <= h.box[0] + h.box[2] && y >= h.box[1] && y <= h.box[1] + h.box[3] : Math.hypot(x - h.x, y - h.y) <= h.r) return h;
  if (S.view === 'korea') return kr.find(s => d3.geoContains(s.f, s.proj.invert([x, y])));
};
let drag = null; const ptrs = new Map();
cv.addEventListener('pointerdown', e => { ptrs.set(e.pointerId, [e.offsetX, e.offsetY]); cv.setPointerCapture(e.pointerId); drag = {x: e.offsetX, y: e.offsetY, rot: [...rot], moved: false, zoom, gap: 0}; });
cv.addEventListener('pointermove', e => {
  const x = e.offsetX, y = e.offsetY;
  if (ptrs.has(e.pointerId)) ptrs.set(e.pointerId, [x, y]);
  if (drag && S.view === 'world') {
    if (ptrs.size === 2) { const [a, b] = [...ptrs.values()], gap = Math.hypot(a[0] - b[0], a[1] - b[1]); if (drag.gap) zoom = Math.max(.8, Math.min(5, zoom * gap / drag.gap)); drag.gap = gap; drag.moved = true; dirty = true; return; }
    if (Math.hypot(x - drag.x, y - drag.y) > 4) drag.moved = true;
    if (drag.moved) { const k = 57 / worldR(); rot = [drag.rot[0] + (x - drag.x) * k, Math.max(-80, Math.min(80, drag.rot[1] - (y - drag.y) * k))]; dirty = true; $('tip').hidden = true; return; }
  }
  const h = find(x, y), tip = $('tip'); tip.hidden = !h; cv.style.cursor = h ? 'pointer' : '';
  if (h) { tip.innerHTML = `<b>${esc(placeName(h.k))}</b><br>${h.o.cur || h.o.prev ? `${eok(h.o.cur)}억 달러 ${yoyHtml(h.o.cur, h.o.prev)}<br><span class="sub">작년 ${eok(h.o.prev)}억 달러</span>` : '<span class="sub">이 품목 수출 없음</span>'}`; tip.style.left = Math.min(x + 14, W - tip.offsetWidth - 6) + 'px'; tip.style.top = Math.max(6, Math.min(y + 14, H - tip.offsetHeight - 6)) + 'px'; }
});
const lift = e => { ptrs.delete(e.pointerId); if (e.type === 'pointerup' && drag && !drag.moved) { const h = find(e.offsetX, e.offsetY); if (h && (h.o.cur || h.o.prev)) { setPlace(h.k); render(); } } if (!ptrs.size) drag = null; };
cv.addEventListener('pointerup', lift); cv.addEventListener('pointercancel', lift);
cv.addEventListener('pointerleave', () => $('tip').hidden = true);
cv.addEventListener('wheel', e => { if (S.view !== 'world') return; e.preventDefault(); zoom = Math.max(.8, Math.min(5, zoom * Math.exp(-e.deltaY * .0015))); dirty = true; }, {passive: false});
addEventListener('hashchange', () => { S.view = location.hash === '#korea' ? 'korea' : 'world'; render(); });
const sizer = new ResizeObserver(() => { W = cv.clientWidth; H = cv.clientHeight; const q = devicePixelRatio || 1; cv.width = W * q; cv.height = H * q; prep(); });
sizer.observe(cv);
document.fonts?.ready.then(() => dirty = true);
$('sample').hidden = !DATA.sample;
render();
requestAnimationFrame(frame);
}
