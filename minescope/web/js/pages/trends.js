// Тренди: ніші, слова й фрази в назвах, теги, тривалість, час публікації, патерни назв, мови, формати, AI-огляд.
import * as api from '../api.js';
import * as ui from '../ui.js';
import { esc, num, full, pct, ratio, ago, icon } from '../ui.js';
import { periodSeg, fmtSeg, langSelect, catChips, bindFilters, noData } from './common.js';

const DEF = { period: 'week', fmt: 'all', lang: 'all', cat: 'all' };
const S = { ctx: null, p: { ...DEF }, seq: 0, d: null, kw: 'words', reportRunning: false };
const PREV = { day: 'попередніми 7 днями', week: 'попередніми 4 тижнями', month: 'попередніми 3 місяцями', year: 'попереднім роком' };
const REPORT_KEY = 'ms-trends-report';

export async function render(ctx) {
  S.ctx = ctx;
  S.p = { ...DEF };
  for (const k of Object.keys(DEF)) if (ctx.params[k]) S.p[k] = ctx.params[k];
  const p = S.p;
  ctx.el.innerHTML = `
    <div class="page-head">
      <div><h1>Тренди</h1><p>Що зараз росте: ніші, слова в назвах, тривалість і найкращий час для публікації.</p></div>
      <div class="actions"><button class="btn btn-primary" id="tr-ai" ${S.reportRunning ? 'disabled' : ''}>${icon('spark')}AI-огляд трендів</button></div>
    </div>
    <div class="filters">${periodSeg(p.period)}${fmtSeg(p.fmt)}${langSelect(ctx.state.meta, p.lang)}</div>
    ${catChips(ctx.state.meta, p.cat)}
    <div id="tr-report"></div>
    <div id="tr-body">${ui.loading()}</div>`;
  bindFilters(ctx.el, (k, v) => {
    S.p[k] = v;
    ctx.setQuery(Object.fromEntries(Object.entries(S.p).filter(([kk, vv]) => vv && vv !== DEF[kk])));
    load();
  });
  ctx.el.querySelector('#tr-ai').onclick = runReport;
  ctx.el.querySelector('#tr-body').addEventListener('click', (e) => {
    const k = e.target.closest('[data-kw]');
    if (!k) return;
    S.ctx.go('top', { q: k.dataset.kw, period: S.p.period === 'day' ? 'week' : S.p.period, fmt: S.p.fmt !== 'all' ? S.p.fmt : undefined });
  });
  showSavedReport();
  await load();
}

export async function refresh() { if (S.ctx) await load(); }

async function load() {
  const body = document.getElementById('tr-body');
  if (!body) return;
  const seq = ++S.seq;
  if (S.d) body.style.opacity = '.55';
  let d;
  try {
    d = await api.get(`/api/trends?${api.qs(S.p)}`);
  } catch (e) {
    if (seq === S.seq) { body.style.opacity = ''; body.innerHTML = ui.empty('Не вдалося порахувати тренди', esc(e.message), '⚠️'); }
    return;
  }
  if (seq !== S.seq) return;
  body.style.opacity = '';
  S.d = d;
  if (!d.videos) {
    body.innerHTML = S.ctx.state.status && S.ctx.state.status.db.videos ? ui.empty('За цей період немає відео', 'Спробуй довший період або прибери фільтри.', '🔍') : noData(S.ctx.state.status);
    return;
  }
  body.innerHTML = html(d);
  bindBody(body);
  ui.afterRender(body);
}

function html(d) {
  const p = S.p;
  const niches = d.niches.slice(0, 14);
  const prevLabel = PREV[p.period];
  const growingNiches = d.niches.filter((n) => n.growth && n.growth >= 1.2 && n.videos >= 3).sort((a, b) => b.growth - a.growth);
  const validD = d.durations.filter((x) => x.videos >= 3);
  const bestD = validD.length ? validD.reduce((a, b) => (b.median_views > a.median_views ? b : a)) : null;
  const t = d.titles || {};
  const fm = d.formats;
  return `
    <div class="grid g4">
      <div class="tile"><div class="label">Відео за період</div><div class="value">${full(d.videos)}</div><div class="hint">${prevLabel && d.prev_videos ? `для порівняння: ${full(d.prev_videos)} за ${esc(prevLabel)}` : 'у вибірці MineScope'}</div></div>
      <div class="tile"><div class="label">Сумарні перегляди</div><div class="value">${num(d.total_views)}</div><div class="hint">усіх відео періоду</div></div>
      <div class="tile"><div class="label">Медіана переглядів</div><div class="value">${num(d.median_views)}</div><div class="hint">половина відео набирає менше</div></div>
      <div class="tile"><div class="label">Відео з точною датою</div><div class="value">${full(d.exact_dates)}</div><div class="hint">з них рахується найкращий час</div></div>
    </div>

    <div class="grid g-side section-gap">
      ${ui.chartCard('Ніші', 'сумарні перегляди за період', ui.hbars(niches, {
        label: (n) => `<span aria-hidden="true">${esc(n.icon)}</span><span>${esc(n.label)}</span>`,
        value: (n) => n.views,
        tip: (n) => [`${num(n.views)} переглядів`, `${n.label} · ${n.videos} відео · медіана ${num(n.median_views)} · ${pct(n.share)} усіх переглядів${n.growth ? ` · сер. перегляди ${ratio(n.growth)} до періоду перед цим` : ''}`],
      }), {
        head: ['Ніша', 'Відео', 'Перегляди', 'Частка', 'Медіана', 'Сер. на відео', 'Зміна сер.'],
        rows: d.niches.map((n) => [n.label, full(n.videos), full(n.views), pct(n.share), full(n.median_views), full(n.avg_views), n.growth ? ratio(n.growth) : '—']),
      })}
      <section class="card">
        <div class="card-head"><h3>Що росте<span class="sub">${prevLabel ? `у порівнянні з ${esc(prevLabel)}` : ''}</span></h3></div>
        ${!prevLabel ? '<p class="muted">Для «Весь час» порівнювати нема з чим. Обери тиждень або місяць.</p>' : `
          ${d.rising.length ? `<div class="rise-list">${d.rising.slice(0, 12).map((k) => `
            <button class="rise" data-kw="${esc(k.word)}" data-tip-v="${esc(num(k.views) + ' переглядів')}" data-tip-l="${esc(`${k.videos} відео з «${k.word}» у назві · сер. ${num(k.avg_views)}`)}">
              <span class="w">${esc(k.word)}</span>${k.is_new ? '<span class="badge badge-new">нове</span>' : ''}
              <span class="badge badge-up">▲ ${ratio(k.growth)}</span></button>`).join('')}</div>`
            : '<p class="muted">Поки замало даних за попередній період. Порівняння зʼявиться, коли база накопичить кілька тижнів (вона оновлюється сама).</p>'}
          ${growingNiches.length ? `<h4 class="mini-h">Ніші, де зросли середні перегляди</h4><div class="row-wrap">${growingNiches.slice(0, 6).map((n) => `<span class="badge" data-tip-v="${esc(ratio(n.growth))}" data-tip-l="${esc(`сер. ${num(n.avg_views)} проти ${num(n.prev_avg)} раніше`)}">${esc(n.icon)} ${esc(n.label)} <b class="up-text">▲ ${ratio(n.growth)}</b></span>`).join('')}</div>` : ''}
          <p class="note" style="margin-top:12px">«▲ ×2» означає, що слово стало траплятися в назвах удвічі частіше. Клік відкриває топ відео з цим словом.</p>`}
      </section>
    </div>

    <section class="card section-gap">
      <div class="card-head"><h3>Слова в назвах<span class="sub">розмір = перегляди відео з цим словом · клік відкриває ці відео</span></h3>
        <div class="tabs tabs-sm" role="tablist">
          <button data-kwtab="words" class="${S.kw === 'words' ? 'on' : ''}">Слова</button>
          <button data-kwtab="phrases" class="${S.kw === 'phrases' ? 'on' : ''}">Фрази</button>
          <button data-kwtab="tags" class="${S.kw === 'tags' ? 'on' : ''}">Теги</button>
        </div></div>
      <div id="kw-cloud">${cloudFor(d)}</div>
    </section>

    <div class="grid g2 section-gap">
      ${ui.chartCard('Тривалість відео', 'медіана переглядів · помаранчевим найкраща', ui.columns(d.durations, {
        label: (x) => x.label, value: (x) => x.median_views,
        tip: (x) => [`${num(x.median_views)} медіана`, `${x.label} · ${x.videos} відео${x.videos < 3 ? ' (замало для висновків)' : ''}`],
        highlight: (x) => bestD && x.label === bestD.label,
      }), { head: ['Тривалість', 'Відео', 'Медіана', 'Середнє'], rows: d.durations.map((x) => [x.label, full(x.videos), full(x.median_views), full(x.avg_views)]) })}
      <section class="card">
        <div class="card-head"><h3>Shorts чи довгі<span class="sub">частка переглядів</span></h3></div>
        ${ui.segbar([
          { label: `Довгі · ${full(fm.long.videos)} відео · медіана ${num(fm.long.median_views)}`, value: fm.long.views, color: 'var(--series-1)' },
          { label: `Shorts · ${full(fm.shorts.videos)} відео · медіана ${num(fm.shorts.median_views)}`, value: fm.shorts.views, color: 'var(--series-2)' },
        ])}
        <h4 class="mini-h" style="margin-top:18px">Мови</h4>
        ${ui.hbars(d.languages, {
          label: (l) => `<span>${esc(l.label)}</span>`, value: (l) => l.views,
          tip: (l) => [`${num(l.views)} переглядів`, `${l.label} · ${l.videos} відео · ${pct(l.share)} переглядів`],
        })}
      </section>
    </div>

    <section class="card section-gap">
      <div class="card-head"><h3>Коли публікувати<span class="sub">медіана переглядів за днем і годиною публікації</span></h3></div>
      <div class="heat-wrap">
        <div style="min-width:0">${ui.heatmap(d.heatmap)}</div>
        <div>
          <h4 class="mini-h" style="margin-top:0">Найкращі слоти</h4>
          ${d.best_slots.length ? `<ol class="slots">${d.best_slots.map((s) => `<li><b>${esc(s.day)} ${esc(s.hours)}</b><span class="muted">медіана ${num(s.median_views)} · ${s.videos} відео</span></li>`).join('')}</ol>`
            : '<p class="muted small">Потрібно більше відео з точним часом публікації.</p>'}
          <h4 class="mini-h">За днями тижня</h4>
          ${ui.columns(d.by_day, { label: (x) => x.label, value: (x) => x.median_views, height: 130, tip: (x) => [`${num(x.median_views)} медіана`, `${x.label} · ${x.videos} відео`] })}
        </div>
      </div>
      <p class="note" style="margin-top:10px">Час рахується за годинником твого компʼютера. Порада: публікуй за 1–2 години до найкращого слоту, щоб відео встигло проіндексуватися.</p>
    </section>

    ${t.features && t.features.length ? `
    <section class="card section-gap">
      <div class="card-head"><h3>Які назви набирають<span class="sub">порівняння топ-20% відео з рештою</span></h3></div>
      <div class="grid g3" style="margin-bottom:14px">
        <div class="kv-tile"><span>Довжина назви в топі</span><b>${t.top_avg_len} симв.</b><small>у решти ${t.rest_avg_len}</small></div>
        <div class="kv-tile"><span>Слів у назві топ-відео</span><b>${String(t.top_avg_words).replace('.', ',')}</b><small>у середньому</small></div>
        <div class="kv-tile"><span>Найсильніша ознака</span><b>${esc(bestFeature(t.features))}</b><small>за медіаною переглядів</small></div>
      </div>
      <div class="tbl-wrap"><table class="tbl">
        <thead><tr><th>Ознака в назві</th><th class="r">У топ-20%</th><th class="r">У решти</th><th class="r">Медіана з нею</th><th class="r">Без неї</th><th class="r">Ефект</th></tr></thead>
        <tbody>${t.features.map((f) => `<tr><td>${esc(f.label)}</td><td class="r">${pct(f.top_share, 0)}</td><td class="r">${pct(f.rest_share, 0)}</td>
          <td class="r">${num(f.median_with)}</td><td class="r">${num(f.median_without)}</td><td class="r">${liftBadge(f.lift)}</td></tr>`).join('')}</tbody>
      </table></div>
      <details class="examples"><summary>Приклади назв із топу</summary><ul>${(t.examples || []).map((x) => `<li>${esc(x)}</li>`).join('')}</ul></details>
    </section>` : ''}
  `;
}

function bestFeature(fs) {
  const ok = fs.filter((f) => f.lift && f.median_with > 0);
  if (!ok.length) return '—';
  const b = ok.reduce((a, c) => (c.lift > a.lift ? c : a));
  return b.lift > 1.05 ? `${b.label.split(' (')[0]} ${ratio(b.lift)}` : 'немає явної';
}

function liftBadge(l) {
  if (!l) return '<span class="muted">—</span>';
  if (l >= 1.15) return `<span class="badge badge-up">▲ ${ratio(l)}</span>`;
  if (l <= 0.87) return `<span class="badge badge-down">▼ ${ratio(l)}</span>`;
  return `<span class="muted">${ratio(l)}</span>`;
}

function cloudFor(d) {
  const list = S.kw === 'phrases' ? d.phrases : S.kw === 'tags' ? d.tags : d.keywords;
  if (!list || !list.length) return `<p class="muted">${S.kw === 'tags' ? 'Теги зʼявляться, коли MineScope дозбере повні дані відео.' : 'Замало даних за цей період.'}</p>`;
  const score = (k) => k.score ?? k.views;
  const order = [...list].sort((a, b) => score(b) - score(a));
  const pos = new Map(order.map((k, i) => [k, i / order.length]));
  return `<div class="cloud">${list.map((k) => {
    const r = pos.get(k);
    const s = r < 0.1 ? 4 : r < 0.3 ? 3 : r < 0.6 ? 2 : 1;
    const word = k.word ?? k.tag;
    const avg = k.avg_views ?? Math.round(k.views / Math.max(k.videos, 1));
    const tipL = `«${word}» · ${k.videos} відео · сер. ${num(avg)}${k.growth ? ` · частота ${ratio(k.growth)}` : ''}`;
    return `<button class="kw s${s}" data-kw="${esc(word)}" data-tip-v="${esc(num(k.views) + ' переглядів')}" data-tip-l="${esc(tipL)}">${esc(word)}${k.is_new ? '<span class="badge badge-new">нове</span>' : ''}<small>${k.videos}</small></button>`;
  }).join('')}</div>`;
}

function bindBody(body) {
  body.querySelectorAll('[data-kwtab]').forEach((b) => {
    b.onclick = () => {
      S.kw = b.dataset.kwtab;
      body.querySelectorAll('[data-kwtab]').forEach((x) => x.classList.toggle('on', x === b));
      body.querySelector('#kw-cloud').innerHTML = cloudFor(S.d);
    };
  });
}

// ------------------------------------------------------------------ AI-огляд
function reportCard(inner, { running = false, ts = null, error = false } = {}) {
  return `<section class="card section-gap ai-card">
    <div class="card-head"><h3>${icon('spark')}AI-огляд трендів тижня<span class="sub">${running ? 'генерую… (на слабкому ПК це може тривати 1–3 хвилини)' : ts ? `згенеровано ${ago(ts)}` : ''}</span></h3>
      <div class="tools">${!running ? `<button class="btn btn-ghost btn-sm" id="tr-report-copy">${icon('copy')}Копіювати</button><button class="btn btn-ghost btn-sm" id="tr-report-hide">Сховати</button>` : ''}</div></div>
    <div class="md ${error ? 'err-text' : ''}" id="tr-report-md">${inner}</div>
  </section>`;
}

function bindReport(text) {
  const c = document.getElementById('tr-report-copy');
  if (c) c.onclick = () => ui.copy(text);
  const h = document.getElementById('tr-report-hide');
  if (h) h.onclick = () => { document.getElementById('tr-report').innerHTML = ''; };
}

function showSavedReport() {
  if (S.reportRunning) {
    document.getElementById('tr-report').innerHTML = reportCard(ui.loading('AI аналізує дані…'), { running: true });
    return;
  }
  let saved = null;
  try { saved = JSON.parse(localStorage.getItem(REPORT_KEY) || 'null'); } catch { /* ignore */ }
  if (saved && saved.text && Date.now() / 1000 - saved.ts < 3 * 86400) {
    document.getElementById('tr-report').innerHTML = reportCard(ui.md(saved.text), { ts: saved.ts });
    bindReport(saved.text);
  }
}

async function runReport() {
  const btn = document.getElementById('tr-ai');
  if (btn) btn.disabled = true;
  S.reportRunning = true;
  const box = () => document.getElementById('tr-report');
  if (box()) box().innerHTML = reportCard(ui.loading('AI аналізує дані…'), { running: true });
  try {
    const j = await api.post('/api/ai/trends-report');
    const fin = await api.pollJob(j.id, (job) => {
      const m = document.getElementById('tr-report-md');
      if (m && job.partial) m.innerHTML = ui.md(job.partial, { cursor: true });
    }, 700);
    S.reportRunning = false;
    if (fin.status === 'done' && fin.result && fin.result.markdown) {
      const ts = Math.floor(Date.now() / 1000);
      try { localStorage.setItem(REPORT_KEY, JSON.stringify({ text: fin.result.markdown, ts })); } catch { /* ignore */ }
      if (box()) { box().innerHTML = reportCard(ui.md(fin.result.markdown), { ts }); bindReport(fin.result.markdown); }
    } else if (box()) {
      box().innerHTML = reportCard(esc(fin.error || 'AI не відповів'), { error: true });
      bindReport('');
    }
  } catch (e) {
    S.reportRunning = false;
    if (box()) { box().innerHTML = reportCard(esc(e.message), { error: true }); bindReport(''); }
  } finally {
    const b = document.getElementById('tr-ai');
    if (b) b.disabled = false;
  }
}
