{
const EMB = window.__DATA || null;
let BASE = window.DATA_BASE || null;
const app = document.getElementById('app');
const cache = {};

const M = {
  claude: { n: 'Claude', c: 'var(--claude)' }, gpt: { n: 'GPT', c: 'var(--gpt)' }, gemini: { n: 'Gemini', c: 'var(--gemini)' },
  final: { n: '최종 합의', c: 'var(--final)' }, hold: { n: 'KOSPI200 보유', c: 'var(--hold)' }
};
const STANCE = { bullish: '상방 우위', bearish: '하방 우위', neutral: '중립' };
const CONF = { low: '낮음', mid: '중간', high: '높음' };
const CAT = { trend: '추세', momentum: '모멘텀', volume: '거래량', flow: '수급', derivatives: '파생', breadth: '시장 폭', supply_zone: '매물대', overseas: '해외', other: '기타' };
const SIG = { bullish: ['상승', 'up'], bearish: ['하락', 'down'], neutral: ['중립', 'mute'] };
const STR = { weak: '약', mid: '중', strong: '강' };
const RSTANCE = { challenge: '반박', support: '동의', correction: '수치 정정' };
const ROUND = { initial: '독립 예측', revision: '수정 후', final: '최종' };
const NOREC = '아직 기록이 없습니다. 첫 기록은 다음 거래일 장 마감(오후 4시 이후) 뒤에 올라옵니다.';

const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const pct = (p, d = 0) => p == null ? '–' : (p * 100).toFixed(d) + '%';
const spct = (r, d = 2) => r == null ? '–' : (r > 0 ? '+' : '') + (r * 100).toFixed(d) + '%';
const num = (v, d = 2) => v == null ? '–' : Number(v).toLocaleString('ko-KR', { maximumFractionDigits: d, minimumFractionDigits: 0 });
const dateKo = iso => { if (!iso) return ''; const [y, m, d] = iso.split('-').map(Number); const w = '일월화수목금토'[new Date(Date.UTC(y, m - 1, d)).getUTCDay()]; return `${m}월 ${d}일 (${w})`; };
const rid2hash = id => '#r-' + id.replace('-KOSPI', '');
const dot = m => `<span class="dot" style="--c:${(M[m] || {}).c || 'var(--ink)'}"></span>`;
const mname = m => esc((M[m] || { n: m }).n);
const itemKo = it => it === 'next_day' ? '다음 날 방향' : it.startsWith('horizon:') ? it.split(':')[1] + '거래일 시나리오' : it.startsWith('event:confirm') ? '확인 가격 도달' : it.startsWith('event:warning') ? '경계 가격 도달' : it.startsWith('stock:') ? '종목' : it;
const res = s => !s || s.status !== 'resolved' ? `<span class="res wait">${s && s.remaining ? s.remaining + '거래일 남음' : '판정 대기'}</span>` :
  s.hit == null ? '<span class="res wait">판정 보류</span>' : s.hit ? '<span class="res ok">적중</span>' : '<span class="res no">빗나감</span>';

async function get(path) {
  if (EMB) return EMB[path] ?? null;
  if (path in cache) return cache[path];
  if (!BASE) {  // 배포 시 site/data, 저장소에서 바로 열면 ../data
    for (const b of ['data/', '../data/']) { try { const t = await fetch(b + 'index.json', { cache: 'no-cache' }); if (t.ok) { BASE = b; break; } } catch {} }
    BASE = BASE || 'data/';
  }
  try { const r = await fetch(BASE + path, { cache: 'no-cache' }); cache[path] = r.ok ? await r.json() : null; } catch { cache[path] = null; }
  return cache[path];
}
const report = id => get(`reports/${id}.json`);
async function getIndex() { const x = await get('index.json'); const a = Array.isArray(x) ? x : (x?.reports || []); return a.map(e => ({ ...e, date: e.date || e.market_date })); }
const isFail = e => e && e.status === 'failed';
const subTag = by => by ? `<span class="tag sub">${mname(by)} 대행</span>` : '';
const snap = r => { const s = r.snapshot || {}; return { close: s.close ?? s['종가'], chg: s.change_pct ?? s['전일대비%'] }; };
const outcome = id => get(`outcomes/${id}.json`);

function splitBar(p) {
  if (p == null) return '<p class="mute small">다음 날 상승 확률이 기록되지 않았습니다.</p>';
  return `<div class="split" role="img" aria-label="상승 ${pct(p)}, 하락 ${pct(1 - p)}"><i class="u" style="width:${p * 100}%"></i><i class="d" style="width:${(1 - p) * 100}%"></i></div>
  <div class="splitlab"><span class="up">상승 ${pct(p)}</span><span class="down">하락 ${pct(1 - p)}</span></div>`;
}

function scenRows(hz) {
  if (!hz) return '';
  return `<div class="scen">${hz.scenarios.map(s => `<div class="srow ${s.id === hz.main ? 'main' : ''}">
    <div><div class="t"><b>${esc(s.label || s.id)}</b><span class="mute">${s.low == null ? '' : num(s.low, 0)} ~ ${s.high == null ? '' : num(s.high, 0)}</span>${s.id === hz.main ? '<span class="tag">주 시나리오</span>' : ''}</div>
    <div class="bar"><i style="width:${(s.p || 0) * 100}%"></i></div></div><div class="p">${pct(s.p)}</div></div>`).join('')}</div>
    ${hz.invalidation && (hz.invalidation.above != null || hz.invalidation.below != null) ? `<p class="mute small" style="margin-top:10px">무효화: ${hz.invalidation.above != null ? '종가 ' + num(hz.invalidation.above, 0) + ' 상회' : ''}${hz.invalidation.above != null && hz.invalidation.below != null ? ' 또는 ' : ''}${hz.invalidation.below != null ? '종가 ' + num(hz.invalidation.below, 0) + ' 하회' : ''}</p>` : ''}`;
}

function levelPrice(r, id) { const l = (r.levels || []).find(x => x.id === id); return l ? l.price : null; }

function ladder(r) {
  const f = r.final.forecast, close = snap(r).close ?? levelPrice(r, 'close');
  const conf = levelPrice(r, r.final.watch?.confirm_level), warn = levelPrice(r, r.final.watch?.warning_level);
  const h5 = (f.horizons || []).find(h => h.days === 5);
  const box = h5 && h5.scenarios.find(s => s.id === h5.main);
  const pts = [{ p: close, k: 'close', t: '오늘 종가' }];
  if (conf != null) pts.push({ p: conf, k: 'c', t: '확인 가격 (종가 회복 시 반등 확인)' });
  if (warn != null) pts.push({ p: warn, k: 'w', t: '경계 가격 (종가 이탈 시 하락 확인)' });
  if (h5?.invalidation?.above != null) pts.push({ p: h5.invalidation.above, k: 'i', t: '5일 시나리오 무효화(위)' });
  if (h5?.invalidation?.below != null) pts.push({ p: h5.invalidation.below, k: 'i', t: '5일 시나리오 무효화(아래)' });
  const vals = pts.map(x => x.p).concat(box ? [box.low, box.high].filter(v => v != null) : []).filter(v => v != null);
  if (vals.length < 2) return '';
  const hi = Math.max(...vals), lo = Math.min(...vals), pad = (hi - lo) * 0.08, top = hi + pad, span = (hi + pad) - (lo - pad);
  const y = p => ((top - p) / span * 100).toFixed(2);
  pts.sort((a, b) => b.p - a.p);
  let last = -99;
  const rows = pts.map(x => { let yy = +y(x.p); if (yy - last < 7) yy = last + 7; last = yy;
    return `<div class="lv ${x.k}" style="top:${yy}%"><span>${num(x.p, 0)}</span><em>${esc(x.t)}</em></div>`; }).join('');
  const bx = box && box.low != null && box.high != null ? `<div class="box" style="top:${y(box.high)}%;height:${(box.high - box.low) / span * 100}%"><b>5일 주 시나리오 ${pct(box.p)}</b></div>` : '';
  return `<div class="ladder" aria-label="오늘 종가와 주요 가격">${bx}${rows}</div>`;
}

function spark(points, color) {
  if (!points || points.length < 2) return '';
  const v = points.map(p => p.equity), mn = Math.min(1, ...v), mx = Math.max(1, ...v), W = 200, H = 44;
  const xy = v.map((e, i) => `${(i / (v.length - 1) * W).toFixed(1)},${(H - 4 - (e - mn) / ((mx - mn) || 1) * (H - 8)).toFixed(1)}`).join(' ');
  const base = (H - 4 - (1 - mn) / ((mx - mn) || 1) * (H - 8)).toFixed(1);
  return `<svg class="spark" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" aria-hidden="true"><line x1="0" x2="${W}" y1="${base}" y2="${base}" stroke="var(--line)" stroke-dasharray="3 3"/><polyline fill="none" stroke="${color}" stroke-width="2" vector-effect="non-scaling-stroke" points="${xy}"/></svg>`;
}

function seriesForecast(r, m) {
  if (m === 'final') return r.final.forecast;
  const rs = (r.rounds || []).filter(x => x.model === m && x.forecast && (x.status || 'ok') === 'ok');
  return (rs.find(x => x.round === 'initial') || rs.find(x => x.round === 'revision') || {}).forecast || null;
}

/* ---------- 홈 ---------- */
async function viewHome() {
  const idx = await getIndex(), stats = await get('stats.json');
  const oks = idx.filter(e => !isFail(e));
  if (!oks.length) return empty(idx.length ? `${dateKo(idx[0].date)} 기록에 실패했습니다: ${idx[0].failure_reason || ''}` : NOREC);
  const failTop = isFail(idx[0]) ? idx[0] : null;
  const r = await report(oks[0].report_id), prevId = oks[1]?.report_id;
  const po = prevId ? await outcome(prevId) : null;
  const f = r.final.forecast, sn = snap(r);
  const conf = levelPrice(r, r.final.watch?.confirm_level), warn = levelPrice(r, r.final.watch?.warning_level);
  const yrows = po ? ['claude', 'gpt', 'gemini', 'final'].map(m => {
    const s = po.scores.find(x => x.model === m && x.item === 'next_day' && (m === 'final' || x.round === 'initial')) ||
      po.scores.find(x => x.model === m && x.item === 'next_day');
    return s ? `<div class="yrow"><span>${dot(m)}${mname(m)}</span><span class="mute small">상승 ${pct(s.p)} 예측${s.status === 'resolved' ? ` → 실제 ${s.realized ? '<b class="up">상승</b>' : '<b class="down">하락</b>'}` : ''}</span>${res(s)}</div>` : '';
  }).join('') : '<p class="mute">첫 기록이라 채점할 어제 예측이 없습니다.</p>';
  const h5 = (f.horizons || []).find(h => h.days === 5);
  const errs = (stats?.errors?.list || []).slice(-3).reverse();
  app.innerHTML = `${failTop ? `<div class="demo">${dateKo(failTop.date)}은 기록에 실패했습니다 (${esc(failTop.failure_reason || failTop.failure_stage || '')}). 아래는 가장 최근에 기록된 ${dateKo(oks[0].date)} 판단입니다. <a href="${rid2hash(failTop.report_id)}">실패 기록 보기</a></div>` : ''}
  <section class="band"><div class="hero">
    <div class="verdict">
      <p class="mute">${dateKo(r.market_date)} 장 마감 판단</p>
      <h1 style="margin-top:6px">${esc(STANCE[f.stance] || '판단 없음')}${f.confidence ? `, 확신도 ${CONF[f.confidence]}` : ''}</h1>
      ${r.final.substituted_by ? `<p class="small" style="margin-top:8px">${subTag(r.final.substituted_by)} 오늘은 Claude 사용량 문제로 최종 판단을 ${mname(r.final.substituted_by)}가 대신 작성했습니다. 이날은 최종 성적에서 따로 집계합니다.</p>` : ''}
      <p class="sum">${esc(r.final.summary)}</p>
      <h3 style="margin-bottom:10px">다음 거래일 방향 (세 AI 토론 후 최종)</h3>
      ${splitBar(f.next_day?.p_up)}
      <div class="grid g3" style="margin-top:22px;grid-template-columns:repeat(3,minmax(0,1fr))">
        <div><p class="mute small">종가</p><p style="font-size:20px;font-weight:700">${num(sn.close)}</p><p class="small ${sn.chg > 0 ? 'up' : 'down'}">${sn.chg == null ? '' : (sn.chg > 0 ? '+' : '') + num(sn.chg) + '%'}</p></div>
        <div><p class="mute small">확인 가격</p><p style="font-size:20px;font-weight:700" class="up">${num(conf, 0)}</p><p class="small mute">종가 회복 시 반등</p></div>
        <div><p class="mute small">경계 가격</p><p style="font-size:20px;font-weight:700" class="down">${num(warn, 0)}</p><p class="small mute">종가 이탈 시 하락</p></div>
      </div>
      <p style="margin-top:22px"><a href="${rid2hash(r.report_id)}">오늘 토론 전체 보기</a></p>
    </div>
    <div>${ladder(r)}</div>
  </div></section>

  <section class="band sand"><div class="grid g2">
    <div class="card"><div class="head" style="margin-bottom:12px"><h2>어제 예측 채점</h2>${prevId ? `<a class="small mute" href="${rid2hash(prevId)}">${dateKo(oks[1].date)} 기록</a>` : ''}</div><div class="yday">${yrows}</div></div>
    <div class="card"><div class="head" style="margin-bottom:12px"><h2>5거래일 시나리오</h2><a class="small mute" href="#scenarios">전체 시나리오</a></div>${scenRows(h5) || '<p class="mute">기록 없음</p>'}</div>
  </div></section>

  <section class="band"><div class="head"><h2>모델별 오늘 판단과 누적 가상 수익률</h2><a class="small mute" href="#scoreboard">성적표</a></div>
    <div class="grid g3">${['claude', 'gpt', 'gemini'].map(m => { const fm = seriesForecast(r, m), eq = stats?.equity?.[m] || [], ret = eq.length ? eq[eq.length - 1].equity - 1 : null, ms = stats?.models?.[m];
      return `<div class="card mcard"><h3><span>${dot(m)}${mname(m)}</span><span class="${ret > 0 ? 'up' : ret < 0 ? 'down' : 'mute'}">${spct(ret, 1)}</span></h3>
      <p class="mute small" style="margin:6px 0 10px">${fm ? `${esc(STANCE[fm.stance] || '')} · 다음 날 상승 ${pct(fm.next_day?.p_up)}` : '오늘 독립 예측 없음'}</p>
      ${fm ? splitBar(fm.next_day?.p_up) : ''}${spark(eq, M[m].c)}
      <p class="mute small" style="margin-top:8px">다음 날 적중률 ${pct(ms?.hit_next_day)} · 기록된 오답 ${ms?.errors ?? 0}건</p></div>`; }).join('')}</div>
  </section>

  ${errs.length ? `<section class="band sand"><div class="head"><h2>최근 오답</h2><a class="small mute" href="#mistakes">오답노트</a></div>
    <div class="card">${errs.map(pmRow).join('')}</div></section>` : ''}`;
}

function pmRow(e) {
  return `<div class="pm"><div class="t">${dot(e.model)}<b>${mname(e.model)}</b><span class="tag">${esc(e.error_ko || e.error_type)}</span><span class="mute small">${esc(itemKo(e.item || ''))}</span>
    ${e.repeat_count ? `<span class="rep">같은 실수 ${e.repeat_count + 1}번째</span>` : ''}<a class="small mute" href="${rid2hash(e.target_report)}" style="margin-left:auto">${dateKo(e.target_report.slice(0, 10))} 예측</a></div>
    <p>${esc(e.explanation)}</p>
    ${e.repeat_of && e.repeat_of.length ? `<p class="small mute" style="margin-top:4px">이전 사례: ${e.repeat_of.slice(-4).map(x => `<a href="${rid2hash(x)}">${dateKo(x.slice(0, 10))}</a>`).join(', ')}</p>` : ''}</div>`;
}

/* ---------- 기록 목록 ---------- */
async function viewRecords() {
  const idx = await getIndex();
  if (!idx.length) return empty(NOREC);
  const outs = await Promise.all(idx.map(x => isFail(x) ? null : outcome(x.report_id)));
  app.innerHTML = `<section class="band"><div class="head"><h1>기록</h1><p class="mute">${idx.length}거래일 · 장 마감 직후 기록, 이후 수정 없음</p></div>
  <div class="scroll"><table class="stack"><thead><tr><th>날짜</th><th>최종 판단</th><th class="n">상승 확률</th><th>다음 날</th><th>모델별 결과</th></tr></thead><tbody>
  ${idx.map((x, i) => { if (isFail(x)) return `<tr class="link" data-h="${rid2hash(x.report_id)}"><td><a href="${rid2hash(x.report_id)}">${dateKo(x.date)}</a></td><td><span class="up">기록 실패</span><div class="mute small">${esc(x.failure_reason || '')}</div></td><td class="n">–</td><td></td><td></td></tr>`;
    const o = outs[i], sc = o ? o.scores.filter(s => s.item === 'next_day' && (s.model === 'final' || s.round === 'initial')) : [];
    const fin = sc.find(s => s.model === 'final');
    return `<tr class="link" data-h="${rid2hash(x.report_id)}"><td><a href="${rid2hash(x.report_id)}">${dateKo(x.date)}</a></td><td>${esc(STANCE[x.stance] || '')} ${subTag(x.final_substituted_by)}<div class="mute small">${esc(x.summary)}</div></td>
    <td class="n">${pct(x.p_up)}</td><td>${fin && fin.status === 'resolved' ? (fin.realized ? '<span class="up">상승</span>' : '<span class="down">하락</span>') : '<span class="mute">대기</span>'}</td>
    <td>${['claude', 'gpt', 'gemini', 'final'].map(m => { const s = sc.find(z => z.model === m); return s && s.status === 'resolved' && s.hit != null ? `<span title="${mname(m)}" style="margin-right:8px;white-space:nowrap">${dot(m)}${s.hit ? '적중' : '<span class="up">빗나감</span>'}</span>` : ''; }).join('')}</td></tr>`; }).join('')}
  </tbody></table></div></section>`;
  app.querySelectorAll('tr.link').forEach(tr => tr.addEventListener('click', e => { if (e.target.tagName !== 'A') location.hash = tr.dataset.h; }));
}

/* ---------- 상세 ---------- */
async function viewDetail(date) {
  const id = date + '-KOSPI';
  const [r, o, idx] = await Promise.all([report(id), outcome(id), getIndex()]);
  if (!r) return empty('이 날짜의 기록을 찾을 수 없습니다.');
  if (r.status === 'failed') return viewFailed(r);
  const pos = (idx || []).findIndex(x => x.report_id === id), newer = idx?.[pos - 1], older = idx?.[pos + 1];
  const f = r.final.forecast;
  const byModel = {};
  (r.rounds || []).forEach(x => { (byModel[x.model] = byModel[x.model] || {})[x.round] = x; });
  const okf = x => x && (x.status || 'ok') === 'ok' ? x.forecast : null;
  const rebs = (r.rounds || []).filter(x => x.round === 'rebuttal');
  const dbt = r.debate || {};
  const resps = (r.rounds || []).filter(x => x.round === 'revision').flatMap(x => (x.responses || []).map(y => ({ ...y, model: x.model })));
  const scores = o?.scores || [];
  const pm = o?.postmortem || [];

  const modelCard = m => {
    const b = byModel[m] || {}, ini = okf(b.initial), rev = okf(b.revision), fc = ini || rev;
    return `<div class="card"><div class="mhead"><h3>${dot(m)}${mname(m)}</h3><span>${subTag((b.initial || {}).substituted_by)}<span class="tag">${ini ? '독립 예측' : rev ? '검토 후 판단' : '기록 없음'}</span></span></div>
      ${fc ? `${splitBar(fc.next_day?.p_up)}<p class="small" style="margin:10px 0">${esc(STANCE[fc.stance] || '')}${fc.confidence ? ' · 확신도 ' + CONF[fc.confidence] : ''}</p>
      ${(fc.horizons || []).map(h => { const s = h.scenarios.find(z => z.id === h.main) || {}; return `<div class="kv"><span class="mute">${h.days}거래일</span><span>${esc(s.label || '')} ${pct(s.p)}</span></div>`; }).join('')}
      ${ini && rev ? `<p class="small mute" style="margin-top:10px">검토 후 다음 날 상승 확률 ${pct(ini.next_day?.p_up)} → ${pct(rev.next_day?.p_up)}</p>` : ''}`
      : `<p class="mute small">${esc(b.initial?.note || b.revision?.note || '이 단계에 참여하지 않았습니다.')}</p>`}</div>`;
  };

  const evRows = list => (list || []).map(e => { const [sk, cl] = SIG[e.signal] || ['', 'mute'];
    return `<div class="ev"><span><span class="tag">${esc(CAT[e.category] || e.category)}</span></span><div><span class="sig ${cl}">${sk}${e.strength ? ' · ' + STR[e.strength] : ''}</span> ${esc(e.text)}</div></div>`; }).join('');

  const cell = s => { if (!s) return '<td class="mute">–</td>';
    const pred = s.item === 'next_day' ? `상승 ${pct(s.p)}` : `${esc(s.main)} ${pct(s.probs?.[s.main])}`;
    const real = s.status !== 'resolved' ? '' : s.item === 'next_day' ? (s.realized ? '<span class="up">상승</span>' : '<span class="down">하락</span>') : esc(s.realized || '구간 밖');
    return `<td><div class="small">${pred}${real ? ' → ' + real : ''}</div><div style="margin-top:4px">${res(s)}${s.brier != null ? ` <span class="small mute">${s.brier.toFixed(3)}</span>` : ''}</div>${s.invalidated_on ? `<div class="small mute">무효화 ${dateKo(s.invalidated_on)}</div>` : ''}</td>`; };
  const keys = [...new Set(scores.filter(s => s.item === 'next_day' || s.item.startsWith('horizon:')).map(s => s.model + '|' + s.round))]
    .sort((a, b) => ['claude', 'gpt', 'gemini', 'final'].indexOf(a.split('|')[0]) - ['claude', 'gpt', 'gemini', 'final'].indexOf(b.split('|')[0]));
  const scoreRows = keys.map(k => { const [m, rd] = k.split('|'), g = it => scores.find(s => s.model === m && s.round === rd && s.item === it);
    const sb = (g('next_day') || g('horizon:5') || {}).substituted_by;
    return `<tr><td>${dot(m)}${mname(m)}<div class="small mute">${ROUND[rd] || ''}${sb ? ` · ${mname(sb)} 대행(성적 제외)` : ''}</div></td>${cell(g('next_day'))}${cell(g('horizon:5'))}${cell(g('horizon:20'))}${cell(g('horizon:60'))}</tr>`; }).join('');

  const stocks = (r.stocks || []).map(s => { const sc = scores.find(z => z.item === 'stock:' + s.ticker);
    return `<tr><td>${esc(s.name)}</td><td>${esc(STANCE[s.view] || s.view)}</td><td class="n">${pct(s.p_outperform_5d)}</td><td>${esc(s.rationale)}</td><td>${sc && sc.status === 'resolved' ? `${spct(sc.stock_ret, 1)} vs ${spct(sc.kospi_ret, 1)}` : ''} ${res(sc)}</td></tr>`; }).join('');

  const decRow = (label, x) => `<div class="dec"><b>${label}</b><div><p>${x.proposed_by && x.proposed_by !== 'unknown' ? `${dot(x.proposed_by)}${mname(x.proposed_by)} 제안 · ` : ''}${esc(x.target_ref ? x.target_ref + ': ' : '')}${esc(x.text)}</p>${x.reason ? `<p class="small mute">${esc(x.reason)}</p>` : ''}</div></div>`;

  app.innerHTML = `<section class="band"><div>
    <div class="head"><div><p class="mute">${dateKo(r.market_date)} 장 마감 · KOSPI ${num(snap(r).close)}</p><h1 style="margin-top:6px">${esc(STANCE[f.stance] || '')}${f.confidence ? ', 확신도 ' + CONF[f.confidence] : ''}</h1>${r.final.substituted_by ? `<p class="small" style="margin-top:8px">${subTag(r.final.substituted_by)} 최종 판단: ${mname(r.final.substituted_by)}가 Claude 대신 작성</p>` : ''}</div>
    <p class="small">${older ? `<a href="${rid2hash(older.report_id)}">이전 기록</a>` : ''}${older && newer ? ' · ' : ''}${newer ? `<a href="${rid2hash(newer.report_id)}">다음 기록</a>` : ''}</p></div>
    <p style="max-width:44em;font-size:18px">${esc(r.final.summary)}</p>
  </div></section>

  <section class="band sand"><div class="steps">
    <div class="step"><h2>각 모델의 판단</h2><p class="mute small" style="margin:-6px 0 14px">서로의 답을 보기 전에 같은 데이터로 낸 독립 예측입니다.</p><div class="model3">${['claude', 'gpt', 'gemini'].map(modelCard).join('')}</div></div>

    <div class="step"><h2>서로에 대한 반박</h2><div class="card">${rebs.length ? rebs.map(x => x.status === 'failed' ? `<div class="reb"><p class="who">${dot(x.model)}${mname(x.model)}</p><p class="mute small">${esc(x.note || '이 단계에 참여하지 못했습니다.')}</p></div>` : (x.rebuttals || []).length ? x.rebuttals.map(b => `<div class="reb"><p class="who">${dot(x.model)}${mname(x.model)}${x.substituted_by ? ` (${mname(x.substituted_by)} 대행)` : ''} → ${mname(b.target_model)} · ${esc(b.target_ref)}</p><p><span class="tag">${RSTANCE[b.stance] || b.stance}</span> ${esc(b.text)}</p>${b.proposed_change ? `<p class="small mute">제안: ${esc(b.proposed_change)}</p>` : ''}</div>`).join('') : `<div class="reb"><p class="who">${dot(x.model)}${mname(x.model)}</p><p class="mute small">구조화된 반박 목록이 없습니다. 아래 원문에서 확인할 수 있습니다.</p></div>`).join('') : '<p class="mute">반박 기록이 없습니다.</p>'}</div></div>

    <div class="step"><h2>토론 결과</h2><div class="card">
      ${dbt.verdicts ? `<p class="small" style="margin-bottom:8px">${Object.entries(dbt.verdicts).filter(([, v]) => v).map(([k, v]) => `${dot(k)}${mname(k)} ${esc(v)}`).join('&nbsp;&nbsp;&nbsp;')}</p>` : ''}
      ${resps.length ? `<h3 style="margin:4px 0 6px">반박을 받은 모델의 응답</h3>${resps.map(x => `<div class="dec"><b>${x.decision === 'accept' ? '받아들임' : '반대'}</b><div><p>${dot(x.from_model)}${mname(x.from_model)} → ${dot(x.model)}${mname(x.model)} · ${esc(x.target_ref || '')}</p>${x.reason ? `<p class="small mute">${esc(x.reason)}</p>` : ''}</div></div>`).join('')}<h3 style="margin:18px 0 6px">최종 판단(Claude)</h3>` : ''}
      ${(dbt.accepted || []).map(x => decRow('수용', x)).join('')}${(dbt.rejected || []).map(x => decRow('기각', x)).join('')}
      ${(dbt.open_issues || []).map(x => `<div class="dec"><b>남은 쟁점</b><div><p>${esc(x.text)}</p>${Object.entries(x.positions || {}).map(([k, v]) => `<p class="small">${dot(k)}${mname(k)}: ${esc(v)}</p>`).join('')}${x.resolve_by ? `<p class="small mute">판정 기준: ${esc(x.resolve_by)}</p>` : ''}</div></div>`).join('')}
      ${(dbt.corrections || []).map(x => `<div class="dec"><b>수치 정정</b><div><p>${esc(x.field)}: ${x.withdrawn ? '주장 철회' : x.before == null ? esc(x.after ?? '') : `${esc(x.before)} → ${esc(x.after ?? '')}`}</p>${x.raised_by && x.raised_by !== 'unknown' ? `<p class="small mute">${mname(x.raised_by)} 지적</p>` : ''}</div></div>`).join('')}
    </div></div>
  </div></section>

  <section class="band"><div class="steps">
    <div class="step"><h2>최종 결론</h2><div class="grid g2">
      <div class="card"><h3 style="margin-bottom:10px">다음 거래일</h3>${splitBar(f.next_day?.p_up)}
        ${(f.next_day?.events || []).map(e => `<div class="kv"><span>${e.id === 'confirm' ? '확인 가격' : e.id === 'warning' ? '경계 가격' : esc(e.id)} ${num(levelPrice(r, e.level), 0)} ${e.op === '>=' ? '이상' : '이하'} 마감</span><b>${pct(e.p)}</b></div>`).join('')}
        <h3 style="margin:18px 0 6px">근거</h3>${evRows(r.final.evidence)}
        ${(r.final.counter_signals || []).length ? `<h3 style="margin:18px 0 6px">반대 신호</h3>${evRows(r.final.counter_signals)}` : ''}</div>
      <div class="card">${(f.horizons || []).map(h => `<h3 style="margin:${h.days === 5 ? 0 : 20}px 0 10px">${h.days}거래일 시나리오</h3>${scenRows(h)}`).join('')}</div>
    </div>
    ${stocks ? `<div class="card" style="margin-top:16px"><h3 style="margin-bottom:6px">종목 판단 (5거래일 KOSPI 대비)</h3><div class="scroll"><table class="stack"><thead><tr><th>종목</th><th>판단</th><th class="n">초과수익 확률</th><th>근거</th><th>결과</th></tr></thead><tbody>${stocks}</tbody></table></div></div>` : ''}</div>

    <div class="step"><h2>실제 결과와 채점</h2><div class="card"><div class="scroll"><table class="stack"><thead><tr><th>모델</th><th>다음 날</th><th>5거래일</th><th>20거래일</th><th>60거래일</th></tr></thead><tbody>${scoreRows || '<tr><td colspan="5" class="mute">아직 채점 전입니다.</td></tr>'}</tbody></table></div>
      <p class="mute small" style="margin-top:10px">작은 숫자는 Brier 점수로, 0에 가까울수록 정확합니다. 항상 50%라고 답하면 0.25(시나리오는 3개 기준 약 0.67)입니다.</p></div></div>

    <div class="step"><h2>틀린 이유와 반복 여부</h2><div class="card">${pm.length ? pm.map(pmRow).join('') : `<p class="mute">${scores.some(s => s.hit === false) ? '빗나간 예측의 원인은 다음 거래일 최종 단계에서 분류됩니다.' : '이 기록에서 빗나간 예측이 없거나 아직 판정 전입니다.'}</p>`}</div></div>
  </div></section>

  <section class="band sand"><div class="steps">
    <div class="step"><h2>원문</h2><div class="card">
      ${(r.rounds || []).filter(x => x.raw_text).map(x => `<details><summary>${dot(x.model)}${mname(x.model)} ${x.round === 'rebuttal' ? '반박' : ROUND[x.round] || x.round}</summary><pre>${esc(x.raw_text)}</pre></details>`).join('')}
      ${r.final.report_text ? `<details><summary>${dot('final')}최종 보고서 (텔레그램 발송본)</summary><pre>${esc(r.final.report_text)}</pre></details>` : ''}
    </div></div>
    <div class="step"><h2>기록 검증</h2><div class="card">
      <div class="kv"><span class="mute">기록 시각</span><span>${esc((r.generated_at || '').replace('T', ' ').slice(0, 16))}</span></div>
      ${Object.entries(r.data_as_of || {}).map(([k, v]) => `<div class="kv"><span class="mute">${esc(k)}</span><span>${esc(v)}</span></div>`).join('')}
      ${r.validation ? `<div class="kv"><span class="mute">형식 점검</span><span>${r.validation.ok ? '이상 없음' : esc((r.validation.issues || []).length + '건 확인 필요')}</span></div>` : ''}
      <div class="kv"><span class="mute">참여하지 못한 단계</span><span>${esc((r.rounds || []).filter(x => x.status === 'failed').map(x => mname(x.model) + ' ' + (x.round === 'rebuttal' ? '반박' : ROUND[x.round])).join(', ') || '없음')}</span></div>
      ${(r.validation?.issues || []).map(i => `<p class="small mute">· ${esc(i)}</p>`).join('')}
      <p class="mute small" style="margin-top:12px">SHA-256 해시 (기록 당일 텔레그램에 앞 16자리 공개)</p><p class="hash">${esc(r.hash?.value)}</p>
    </div></div>
  </div></section>`;
}

function viewFailed(r) {
  const f = r.failure || {};
  app.innerHTML = `<section class="band"><div>
    <p class="mute">${dateKo(r.market_date)} 장 마감${snap(r).close != null ? ' · KOSPI ' + num(snap(r).close) : ''}</p>
    <h1 style="margin-top:6px">이날은 기록에 실패했습니다</h1>
    <p style="max-width:44em;font-size:18px;margin-top:12px">${esc(f.reason || '')}</p>
    <p class="mute small" style="margin-top:6px">실패 단계: ${esc(f.stage || '알 수 없음')}. 실패한 날도 숨기지 않고 이렇게 남깁니다. 이날 예측은 채점하지 않습니다.</p>
  </div></section>
  <section class="band sand"><div class="steps">
    ${(f.errors || []).length ? `<div class="step"><h2>검사에서 걸린 항목</h2><div class="card">${f.errors.map(e => `<div class="kv"><span class="mute">${esc(e.path)}</span><span>${esc(e.message)}</span></div>`).join('')}</div></div>` : ''}
    <div class="step"><h2>단계별 진행 상황</h2><div class="card">${(r.rounds || []).map(x => `<div class="kv"><span>${dot(x.model)}${mname(x.model)} ${x.round === 'rebuttal' ? '반박' : ROUND[x.round] || x.round}</span><span class="${x.status === 'failed' ? 'up' : 'mute'}">${x.status === 'failed' ? esc(x.note || '실패') : '완료'}</span></div>`).join('') || '<p class="mute">진행된 단계가 없습니다.</p>'}</div></div>
    ${(r.rounds || []).some(x => x.raw_text) ? `<div class="step"><h2>원문</h2><div class="card">${r.rounds.filter(x => x.raw_text).map(x => `<details><summary>${dot(x.model)}${mname(x.model)} ${x.round === 'rebuttal' ? '반박' : ROUND[x.round] || x.round}</summary><pre>${esc(x.raw_text)}</pre></details>`).join('')}</div></div>` : ''}
    <div class="step"><h2>기록 검증</h2><div class="card"><div class="kv"><span class="mute">기록 시각</span><span>${esc((r.generated_at || '').replace('T', ' ').slice(0, 16))}</span></div><p class="mute small" style="margin-top:12px">SHA-256 해시</p><p class="hash">${esc(r.hash?.value)}</p></div></div>
  </div></section>`;
}

/* ---------- 성적표 ---------- */
let chartObs = null;
function drawEquity(svg, eq) {
  const W = svg.clientWidth || 600, H = 320, L = 44, R = 118, T = 14, B = 26;
  const names = ['hold', 'gemini', 'gpt', 'claude', 'final'].filter(n => (eq[n] || []).length);
  const dates = [...new Set(names.flatMap(n => eq[n].map(p => p.date)))].sort();
  if (dates.length < 2) { svg.innerHTML = `<text x="${W / 2}" y="${H / 2}" text-anchor="middle">채점된 거래일이 쌓이면 그래프가 그려집니다.</text>`; return; }
  const all = names.flatMap(n => eq[n].map(p => p.equity)).concat([1]);
  let mn = Math.min(...all), mx = Math.max(...all); const pd = (mx - mn) * 0.08 || 0.01; mn -= pd; mx += pd;
  const x = d => L + dates.indexOf(d) / (dates.length - 1) * (W - L - R), y = v => T + (mx - v) / (mx - mn) * (H - T - B);
  const raw = (mx - mn) / 4, mag = 10 ** Math.floor(Math.log10(raw)), step = [1, 2, 2.5, 5, 10].map(k => k * mag).find(k => k >= raw);
  const grid = []; for (let v = Math.ceil((mn - 1) / step) * step + 1; v <= mx + 1e-9; v += step) grid.push(v);
  let out = grid.map(v => `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" stroke="var(--line)"/><text x="${L - 6}" y="${y(v) + 4}" text-anchor="end">${((v - 1) * 100).toFixed(step < 0.01 ? 1 : 0)}%</text>`).join('');
  out += `<line x1="${L}" x2="${W - R}" y1="${y(1)}" y2="${y(1)}" stroke="var(--mute)" stroke-dasharray="4 4"/>`;
  [0, Math.floor((dates.length - 1) / 2), dates.length - 1].forEach(i => { out += `<text x="${x(dates[i])}" y="${H - 6}" text-anchor="${i === 0 ? 'start' : i === dates.length - 1 ? 'end' : 'middle'}">${dates[i].slice(5).replace('-', '/')}</text>`; });
  const labels = [];
  names.forEach(n => {
    const pts = eq[n].map(p => `${x(p.date).toFixed(1)},${y(p.equity).toFixed(1)}`).join(' ');
    out += `<polyline fill="none" stroke="${M[n].c}" stroke-width="${n === 'final' ? 2.6 : n === 'hold' ? 1.6 : 2}" ${n === 'hold' ? 'stroke-dasharray="5 4"' : ''} points="${pts}"/>`;
    const lp = eq[n][eq[n].length - 1]; labels.push({ n, y: y(lp.equity), v: lp.equity });
  });
  labels.sort((a, b) => a.y - b.y); for (let i = 1; i < labels.length; i++) if (labels[i].y - labels[i - 1].y < 15) labels[i].y = labels[i - 1].y + 15;
  out += labels.map(l => `<text x="${W - R + 8}" y="${l.y + 4}" style="fill:${M[l.n].c};font-weight:600">${l.n === 'hold' ? '보유' : esc(M[l.n].n)} ${spct(l.v - 1, 1)}</text>`).join('');
  svg.setAttribute('viewBox', `0 0 ${W} ${H}`); svg.innerHTML = out;
}

async function viewScore() {
  const s = await get('stats.json');
  if (!s || !s.n_reports) return empty('채점할 기록이 아직 없습니다.');
  const ms = s.models || {}, rank = ['claude', 'gpt', 'gemini', 'final'].filter(m => ms[m]?.return != null).sort((a, b) => ms[b].return - ms[a].return);
  const lead = rank[0], hold = s.equity?.hold?.length ? s.equity.hold[s.equity.hold.length - 1].equity - 1 : null;
  const de = s.debate_effect || {};
  const rows = ['claude', 'gpt', 'gemini', 'final'].map(m => { const x = ms[m] || {}; return `<tr><td>${dot(m)}${mname(m)}</td><td class="n">${pct(x.hit_next_day)}</td><td class="n">${x.brier_next_day?.toFixed(3) ?? '–'}</td><td class="n">${pct(x.horizon?.[5]?.hit)}</td><td class="n">${pct(x.horizon?.[20]?.hit)}</td><td class="n ${x.return > 0 ? 'up' : x.return < 0 ? 'down' : ''}">${spct(x.return, 1)}</td><td class="n">${x.errors ?? 0}</td></tr>`; }).join('');
  const base = Object.values(s.baselines || {}).map(b => `<tr><td class="mute">${esc(b.label)}</td><td class="n">–</td><td class="n mute">${b.brier_next_day?.toFixed(3) ?? '–'}</td><td></td><td></td><td></td><td></td></tr>`).join('');
  app.innerHTML = `<section class="band"><div>
    <div class="head"><div><p class="mute">${s.n_reports}거래일 누적${(s.failed_days || []).length ? ` · 기록 실패 ${s.failed_days.length}일 (채점 제외, 기록에는 표시)` : ''} · ${dateKo(s.updated)} 기준</p><h1 style="margin-top:6px">${lead ? `${esc(M[lead].n)}가 가상 수익률 1위 (${spct(ms[lead].return, 1)})` : '성적표'}</h1></div>
    <p class="mute small">같은 기간 KOSPI200 보유 ${spct(hold, 1)}</p></div>
    ${(s.substituted?.final_days || []).length || (s.substituted?.rounds || []).length ? `<p class="small" style="margin:-8px 0 16px">${subTag('gpt')} Claude 사용량 문제로 다른 모델이 대신한 자리는 원래 모델의 성적에서 뺐습니다. 최종 대행 ${s.substituted.final_days.length}일${s.substituted.final_n_next_day ? ` (판정된 ${s.substituted.final_n_next_day}일의 다음 날 적중률 ${pct(s.substituted.final_hit_next_day)})` : ''}.</p>` : ''}
    <div class="card" style="padding:12px 8px"><svg class="chart" id="eq" role="img" aria-label="모델별 누적 가상 수익률"></svg></div>
    <p class="mute small" style="margin-top:8px">다음 날 상승 확률이 ${pct(s.rules.long_threshold)} 이상이면 매수, ${pct(s.rules.short_threshold)} 이하면 매도, 그 사이는 현금. ${esc(s.rules.instrument || 'KOSPI200')} 종가 기준, 포지션 변경마다 ${(s.rules.cost * 100).toFixed(2)}% 비용 차감. 가상 모의 결과입니다.</p>
  </div></section>
  <section class="band sand"><div>
    <div class="card"><h2 style="margin-bottom:8px">모델별 성적</h2><div class="scroll"><table class="stack"><thead><tr><th>모델</th><th class="n">다음 날 적중</th><th class="n">Brier</th><th class="n">5일 주 시나리오</th><th class="n">20일 주 시나리오</th><th class="n">가상 수익률</th><th class="n">오답</th></tr></thead><tbody>${rows}${base}</tbody></table></div>
    <p class="mute small" style="margin-top:10px">회색 줄은 비교 기준입니다. Brier가 기준보다 낮아야 예측에 의미가 있습니다.</p></div>
    <div class="grid g2" style="margin-top:16px">
      <div class="card"><h2 style="margin-bottom:4px">토론이 정확도를 높였나</h2><p class="mute small" style="margin-bottom:14px">같은 날 혼자 낸 예측과 반박을 들은 뒤 고친 예측의 다음 날 Brier 평균 (낮을수록 좋음)</p>
        ${['claude', 'gpt', 'gemini', 'final'].filter(m => de[m]).map(m => { const d = de[m] || {}, mx = 0.4; const better = d.after != null && d.before != null && d.after < d.before;
          return `<div style="margin-bottom:14px"><p class="small" style="display:flex;justify-content:space-between"><span>${dot(m)}${mname(m)} <span class="mute">${esc(d.label || '')}</span></span><b class="${better ? '' : 'up'}">${d.before?.toFixed(3) ?? '–'} → ${d.after?.toFixed(3) ?? '–'}</b></p>
          <div class="bar" style="--c:var(--hold);margin-top:4px"><i style="width:${Math.min(100, (d.before || 0) / mx * 100)}%"></i></div><div class="bar" style="--c:${M[m].c};margin-top:3px"><i style="width:${Math.min(100, (d.after || 0) / mx * 100)}%"></i></div></div>`; }).join('')}</div>
      <div class="card"><h2 style="margin-bottom:4px">확률은 믿을 만한가</h2><p class="mute small" style="margin-bottom:14px">최종 판단이 말한 상승 확률과 실제로 오른 비율 (가까울수록 좋음)</p>
        <div class="calib">${(s.calibration || []).map(c => `<div class="crow"><span>${esc(c.bin)}</span><div class="cbars"><div class="bar" style="--c:var(--hold)"><i style="width:${(c.avg_p || 0) * 100}%"></i></div><div class="bar" style="--c:var(--ink)"><i style="width:${(c.freq || 0) * 100}%"></i></div></div><span class="small mute">${c.n ? `${c.n}회 · 실제 ${pct(c.freq)}` : '기록 없음'}</span></div>`).join('')}</div>
        <p class="mute small" style="margin-top:10px">위 막대는 예측 확률 평균, 아래 막대는 실제 상승 비율입니다.</p></div>
    </div>
  </div></section>`;
  const svg = document.getElementById('eq');
  drawEquity(svg, s.equity || {});
  if (chartObs) chartObs.disconnect();
  chartObs = new ResizeObserver(() => drawEquity(svg, s.equity || {})); chartObs.observe(svg);
}

/* ---------- 오답노트 ---------- */
let pmFilter = 'all';
async function viewMistakes() {
  const s = await get('stats.json');
  const list = (s?.errors?.list || []).slice().reverse(), mat = s?.errors?.matrix || {}, lab = s?.errors?.labels || {};
  if (!list.length) return empty('아직 기록된 오답이 없습니다. 빗나간 예측은 다음 거래일 최종 단계에서 원인이 분류됩니다.');
  const cols = ['claude', 'gpt', 'gemini', 'final'];
  let top = null; Object.entries(mat).forEach(([t, row]) => Object.entries(row).forEach(([m, n]) => { if (!top || n > top.n) top = { t, m, n }; }));
  const maxN = top?.n || 1;
  const types = Object.keys(mat).sort((a, b) => Object.values(mat[b]).reduce((x, y) => x + y, 0) - Object.values(mat[a]).reduce((x, y) => x + y, 0));
  const render = () => {
    const items = list.filter(e => pmFilter === 'all' || e.model === pmFilter);
    document.getElementById('pmlist').innerHTML = items.length ? items.map(pmRow).join('') : '<p class="mute">해당 모델의 오답이 없습니다.</p>';
    document.querySelectorAll('#pmf button').forEach(b => b.setAttribute('aria-pressed', b.dataset.m === pmFilter));
  };
  app.innerHTML = `<section class="band"><div>
    <div class="head"><div><p class="mute">오답 ${list.length}건</p><h1 style="margin-top:6px">${top ? `가장 많이 반복된 실수: ${esc(M[top.m]?.n || top.m)}의 ${esc(lab[top.t] || top.t)} ${top.n}회` : '오답노트'}</h1></div></div>
    <div class="card"><div class="scroll"><table class="matrix"><thead><tr><th>실수 유형</th>${cols.map(m => `<th class="n">${dot(m)}${mname(m)}</th>`).join('')}<th class="n">합계</th></tr></thead><tbody>
    ${types.map(t => `<tr><td>${esc(lab[t] || t)}</td>${cols.map(m => { const n = mat[t][m] || 0; return `<td class="n ${n ? 'h' : 'mute'}" style="--a:${Math.round(n / maxN * 28)}">${n || '·'}</td>`; }).join('')}<td class="n">${Object.values(mat[t]).reduce((a, b) => a + b, 0)}</td></tr>`).join('')}
    </tbody></table></div></div>
  </div></section>
  <section class="band sand"><div>
    <div class="head"><h2>오답 기록</h2><div class="chips" id="pmf">${['all', ...cols].map(m => `<button type="button" data-m="${m}" aria-pressed="false">${m === 'all' ? '전체' : mname(m)}</button>`).join('')}</div></div>
    <div class="card" id="pmlist"></div>
  </div></section>`;
  document.querySelectorAll('#pmf button').forEach(b => b.addEventListener('click', () => { pmFilter = b.dataset.m; render(); }));
  render();
}

/* ---------- 시나리오 ---------- */
async function viewScenarios() {
  const [s, idx] = await Promise.all([get('stats.json'), getIndex()]);
  const oks = idx.filter(e => !isFail(e));
  if (!oks.length) return empty(NOREC);
  const r = await report(oks[0].report_id);
  const act = s?.scenarios?.active || [], rs = s?.scenarios?.resolved || {};
  const others = act.filter(a => a.report_id !== r.report_id);
  const actToday = h => act.find(a => a.report_id === r.report_id && a.days === h);
  app.innerHTML = `<section class="band"><div>
    <div class="head"><div><p class="mute">${dateKo(r.market_date)} 최종 판단 기준</p><h1 style="margin-top:6px">진행 중인 시나리오</h1></div></div>
    <div class="grid g3">${(r.final.forecast.horizons || []).map(h => `<div class="card"><div class="head" style="margin-bottom:12px"><h3>${h.days}거래일</h3><span class="mute small">${actToday(h.days)?.remaining ?? h.days}거래일 남음</span></div>${scenRows(h)}</div>`).join('')}</div>
  </div></section>
  <section class="band sand"><div class="grid g2">
    <div class="card"><h2 style="margin-bottom:12px">판정된 주 시나리오</h2>${[5, 20, 60].map(h => { const x = rs[h] || rs[String(h)]; return `<div style="margin-bottom:14px"><p class="small" style="display:flex;justify-content:space-between"><span>${h}거래일</span><b>${x ? `${pct(x.hit)} 적중 · ${x.n}건` : '판정 전'}</b></p><div class="bar" style="margin-top:6px"><i style="width:${(x?.hit || 0) * 100}%"></i></div>${x ? `<p class="mute small" style="margin-top:4px">만기 전 무효화 가격 돌파 ${x.invalidated}건</p>` : ''}</div>`; }).join('')}</div>
    <div class="card"><h2 style="margin-bottom:8px">이전 기록에서 아직 진행 중</h2>${others.length ? `<div class="scroll"><table class="stack"><thead><tr><th>작성일</th><th>기간</th><th>주 시나리오</th><th class="n">남은 거래일</th><th>상태</th></tr></thead><tbody>
      ${others.slice(0, 30).map(a => `<tr><td><a href="${rid2hash(a.report_id)}">${dateKo(a.date)}</a></td><td>${a.days}일</td><td>${esc(a.main?.label || '')} ${pct(a.main?.p)}</td><td class="n">${a.remaining}</td><td>${a.invalidated_on ? `<span class="up small">무효화 ${dateKo(a.invalidated_on)}</span>` : '<span class="mute small">유효</span>'}</td></tr>`).join('')}</tbody></table></div>` : '<p class="mute">없음</p>'}</div>
  </div></section>`;
}

/* ---------- 방법 ---------- */
function viewAbout() {
  app.innerHTML = `<section class="band"><div style="max-width:760px">
    <h1>어떻게 기록하고 채점하나</h1>
    <p style="margin:16px 0 28px;font-size:18px">매 거래일 장 마감 후 세 AI가 같은 차트 데이터로 각자 예측하고, 서로의 주장을 반박한 뒤 최종 판단을 냅니다. 모든 과정은 그날 바로 기록되고, 이후 결과가 나오면 자동으로 채점합니다.</p>
    ${[
      ['하루의 순서', '① Claude·GPT·Gemini가 서로의 답을 보지 않고 독립 예측 → ② GPT·Gemini가 Claude 주장을 검토하고 반박 → ③ Claude가 반박을 데이터로 확인해 수용·기각하고 최종 판단 → ④ 기록 저장과 해시 공개'],
      ['순수 차트 분석', '가격, 거래량, 수급, 파생, 시장 폭, 해외 지수 가격만 씁니다. 뉴스, 금리, 실적은 쓰지 않습니다.'],
      ['다음 날 방향', '다음 거래일 종가가 오늘보다 높을 확률을 채점합니다. Brier 점수 = (예측 확률 − 실제 결과)². 0이 완벽, 항상 50%라고 하면 0.25입니다.'],
      ['시나리오', '5·20·60거래일마다 겹치지 않는 가격 구간과 확률을 냅니다. 그 기간 마지막 날 종가가 들어간 구간으로 판정하고, 만기 전에 무효화 가격을 종가로 넘으면 따로 표시합니다.'],
      ['가상 수익률', '상승 확률 55% 이상이면 매수, 45% 이하면 매도, 그 사이는 현금으로 가정하고 다음 날 KOSPI200 종가로 계산합니다. 포지션을 바꿀 때마다 0.05%를 비용으로 뺍니다. 실제 매매가 아닙니다.'],
      ['오답 분류', '빗나간 예측은 다음 거래일 최종 단계에서 정해진 12개 유형 중 하나로 원인을 분류합니다. 같은 모델이 같은 유형을 다시 틀리면 반복 횟수가 올라갑니다.'],
      ['기록 위변조 방지', '각 기록의 SHA-256 해시 앞 16자리를 당일 텔레그램 보고서에 공개합니다. 공개된 해시와 사이트의 해시가 같으면 기록이 고쳐지지 않은 것입니다. 저장소의 커밋 이력에서도 확인할 수 있습니다.'],
      ['비교 기준', '항상 50%라고 답하는 예측, 오늘 방향이 내일도 이어진다는 예측과 같은 방식으로 채점해 함께 보여줍니다. AI가 이 기준보다 나아야 의미가 있습니다.'],
    ].map(([t, d]) => `<div class="kv" style="display:block;padding:16px 0"><h3 style="margin-bottom:6px">${t}</h3><p class="mute">${d}</p></div>`).join('')}
    <p class="small mute" style="margin-top:24px">이 사이트의 내용은 차트 데이터 기반 참고 자료이며 투자 권유가 아닙니다.</p>
  </div></section>`;
}

function empty(msg) { app.innerHTML = `<p class="empty">${esc(msg)}</p>`; }

async function route() {
  const h = location.hash.slice(1);
  const v = h.startsWith('r-') ? 'records' : (h || 'home');
  document.querySelectorAll('#nav a').forEach(a => a.dataset.v === v ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current'));
  if (chartObs) { chartObs.disconnect(); chartObs = null; }
  try {
    if (h.startsWith('r-')) await viewDetail(h.slice(2));
    else if (h === 'records') await viewRecords();
    else if (h === 'scoreboard') await viewScore();
    else if (h === 'mistakes') await viewMistakes();
    else if (h === 'scenarios') await viewScenarios();
    else if (h === 'about') viewAbout();
    else await viewHome();
  } catch (e) { console.error(e); empty('화면을 그리는 중 문제가 생겼습니다. 새로고침해 주세요.'); }
  window.scrollTo(0, 0);
}

if (EMB && EMB.__demo) document.getElementById('demo').hidden = false;
window.addEventListener('hashchange', route);
route();
}
