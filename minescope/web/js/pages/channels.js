// Топ каналів: за переглядами за період, підписниками, середніми переглядами, кількістю відео, ростом.
import * as api from '../api.js';
import * as ui from '../ui.js';
import { esc, num, full, pct } from '../ui.js';
import { periodSeg, fmtSeg, langSelect, catChips, searchBox, bindFilters, noData } from './common.js';

const METRICS = [
  { key: 'views', label: 'Перегляди за період' },
  { key: 'subscribers', label: 'Підписники' },
  { key: 'growth', label: 'Ріст підписників' },
  { key: 'avg_views', label: 'Сер. перегляди' },
  { key: 'videos', label: 'Кількість відео' },
];
const HINT = {
  views: 'Сума переглядів відео каналу, опублікованих за період. Це головний показник того, хто зараз «забирає» аудиторію.',
  subscribers: 'Найбільші канали серед тих, хто публікував відео ніші за період.',
  growth: 'Скільки підписників канал набрав за період. Рахується з історії замірів, які MineScope робить при кожному оновленні.',
  avg_views: 'Середні перегляди одного відео за період. Так видно канали, у яких «заходить» кожне відео, а не лише один хіт.',
  videos: 'Хто найактивніше публікує в ніші.',
};
const DEF = { period: 'week', metric: 'views', fmt: 'all', lang: 'all', cat: 'all', q: '' };
const S = { ctx: null, p: { ...DEF }, seq: 0, items: [] };

export async function render(ctx) {
  S.ctx = ctx;
  S.p = { ...DEF };
  for (const k of Object.keys(DEF)) if (ctx.params[k]) S.p[k] = ctx.params[k];
  const p = S.p;
  ctx.el.innerHTML = `
    <div class="page-head">
      <div><h1>Топ каналів</h1><p>Які канали ніші ${esc(ui.nicheName())} ростуть і набирають найбільше переглядів.</p></div>
    </div>
    <div class="filters">
      ${periodSeg(p.period)}
      ${ui.seg('metric', METRICS, p.metric)}
    </div>
    <div class="filters">
      ${fmtSeg(p.fmt)}
      ${langSelect(ctx.state.meta, p.lang)}
      ${searchBox(p.q, 'Пошук каналу або відео')}
    </div>
    ${catChips(ctx.state.meta, p.cat)}
    <p class="note" id="ch-hint" style="margin:0 0 12px">${esc(HINT[p.metric])}</p>
    <section class="card"><div id="ch-list">${ui.loading()}</div></section>`;
  bindFilters(ctx.el, (k, v) => {
    S.p[k] = v;
    if (k === 'metric') ctx.el.querySelector('#ch-hint').textContent = HINT[v] || '';
    ctx.setQuery(Object.fromEntries(Object.entries(S.p).filter(([kk, vv]) => vv && vv !== DEF[kk])));
    load();
  });
  await load();
}

export async function refresh() { if (S.ctx) await load(); }

async function load() {
  const box = document.getElementById('ch-list');
  if (!box) return;
  const seq = ++S.seq;
  if (S.items.length) box.style.opacity = '.55';
  let d;
  try {
    d = await api.get(`/api/top/channels?${api.qs({ ...S.p, limit: 100 })}`);
  } catch (e) {
    if (seq === S.seq) { box.style.opacity = ''; box.innerHTML = ui.empty('Не вдалося завантажити канали', esc(e.message), '⚠️'); }
    return;
  }
  if (seq !== S.seq) return;
  box.style.opacity = '';
  S.items = d.items;
  const m = S.p.metric;
  if (!d.items.length) {
    box.innerHTML = S.ctx.state.status && S.ctx.state.status.db.videos ? ui.empty('Нічого не знайдено', 'Спробуй інший період або фільтр.', '🔍') : noData(S.ctx.state.status);
    return;
  }
  const noGrowth = m === 'growth' && !d.items.some((c) => c.growth);
  const eff = noGrowth ? 'views' : m; // без замірів росту список фактично відсортовано за переглядами
  const sel = (k) => (k === eff ? 'sel' : '');
  box.innerHTML = `
    ${noGrowth ? `<div class="check info" style="margin-bottom:12px"><span class="ic" aria-label="Інфо">i</span><span>Ріст підписників зʼявиться, коли буде щонайменше два заміри з різницею від доби. MineScope оновлює дані автоматично кожні ${esc(S.ctx.state.status?.auto_update_hours || 6)} год, поки програма відкрита. Поки що показую канали за переглядами.</span></div>` : ''}
    <div class="tbl-wrap"><table class="tbl ch-tbl">
      <thead><tr>
        <th style="width:34px">#</th><th>Канал</th>
        <th class="r ${sel('subscribers')}">Підписники</th>
        <th class="r ${sel('growth')}">Ріст</th>
        <th class="r ${sel('views')}">Перегляди</th>
        <th class="r ${sel('avg_views')}">Сер. на відео</th>
        <th class="r ${sel('videos')}">Відео</th>
        <th class="best-col">Найкраще відео</th>
      </tr></thead>
      <tbody>${d.items.map((c) => `
        <tr class="click" data-channel="${esc(c.id)}">
          <td class="muted num">${c.rank}</td>
          <td><div class="chcell">${ui.avatar(c.avatar, c.title)}<div style="min-width:0">
            <div class="nm clamp1">${esc(c.title || '')} ${c.verified ? ui.verified() : ''}</div>
            <div class="small muted row-wrap" style="gap:6px">${c.handle ? esc(c.handle) : ''} ${ui.catBadge(c.primary_cat)} ${c.shorts ? `<span class="badge">${c.shorts === c.videos ? 'лише Shorts' : `${c.shorts} Shorts`}</span>` : ''}</div>
          </div></div></td>
          <td class="r ${sel('subscribers')}">${num(c.subscribers)}</td>
          <td class="r ${sel('growth')}">${growthCell(c.growth)}</td>
          <td class="r ${sel('views')}">${num(c.views)}</td>
          <td class="r ${sel('avg_views')}">${num(c.avg_views)}</td>
          <td class="r ${sel('videos')}">${full(c.videos)}</td>
          <td class="best-col">${c.best_video ? `<div class="bestv" data-video="${esc(c.best_video.id)}">
              <div class="thumb"><img src="${esc(c.best_video.thumb)}" alt="" loading="lazy" referrerpolicy="no-referrer"></div>
              <span class="clamp2">${esc(c.best_video.title)}<br><b class="num">${num(c.best_video.views)}</b> перегл.</span></div>` : ''}</td>
        </tr>`).join('')}
      </tbody>
    </table></div>
    <p class="note" style="margin-top:10px">«Перегляди», «Сер. на відео» і «Відео» рахуються лише для відео, опублікованих за обраний період. Клік по рядку відкриває історію підписників і всі відео каналу.</p>`;
}

function growthCell(g) {
  if (!g) return '<span class="muted">—</span>';
  const up = g.delta >= 0;
  return `<b class="${up ? 'up-text' : 'down-text'}">${up ? '▲' : '▼'} ${num(Math.abs(g.delta))}</b><div class="small muted">${g.pct != null ? pct(g.pct, 2) + ' · ' : ''}${g.days} дн</div>`;
}
