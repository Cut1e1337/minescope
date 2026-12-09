// Музика: які треки (звук) найчастіше стоять у Shorts ніші за тиждень / місяць.
import * as api from '../api.js';
import * as ui from '../ui.js';
import { esc, num, full, pct, ratio } from '../ui.js';
import { periodSeg, langSelect, bindFilters, noData } from './common.js';

const DEF = { period: 'week', lang: 'all', sort: 'popular' };
const SORTS = [
  { key: 'popular', label: 'Найпопулярніші' },
  { key: 'views', label: 'Найбільше переглядів' },
  { key: 'median', label: 'Найкраще залітають' },
  { key: 'rising', label: 'Ростуть' },
];
const S = { ctx: null, p: { ...DEF }, seq: 0, d: null, showAll: false };

export async function render(ctx) {
  S.ctx = ctx;
  S.p = { ...DEF };
  S.showAll = false;
  for (const k of Object.keys(DEF)) if (ctx.params[k]) S.p[k] = ctx.params[k];
  if (!['week', 'month'].includes(S.p.period)) S.p.period = 'week';
  ctx.el.innerHTML = `
    <div class="page-head">
      <div><h1>Треки в Shorts</h1><p>Яка музика зараз стоїть у Shorts ніші ${esc(ui.nicheName())} і скільки такі Shorts набирають.</p></div>
    </div>
    <div class="filters">${periodSeg(S.p.period, ['week', 'month'])}${langSelect(ctx.state.meta, S.p.lang)}</div>
    <div class="filters">${ui.seg('sort', SORTS, S.p.sort)}</div>
    <div id="mu-body">${ui.loading()}</div>`;
  bindFilters(ctx.el, (k, v) => {
    S.p[k] = v;
    S.showAll = false;
    ctx.setQuery(Object.fromEntries(Object.entries(S.p).filter(([kk, vv]) => vv && vv !== DEF[kk])));
    if (k === 'sort' && S.d) draw(document.getElementById('mu-body'));
    else load();
  });
  await load();
}

export async function refresh() { if (S.ctx) await load(); }

async function load() {
  const body = document.getElementById('mu-body');
  if (!body) return;
  const seq = ++S.seq;
  if (S.d) body.style.opacity = '.55';
  let d;
  try {
    d = await api.get(`/api/music/shorts-tracks?${api.qs({ period: S.p.period, lang: S.p.lang })}`);
  } catch (e) {
    if (seq === S.seq) { body.style.opacity = ''; body.innerHTML = ui.empty('Не вдалося завантажити треки', esc(e.message), '⚠️'); }
    return;
  }
  if (seq !== S.seq) return;
  body.style.opacity = '';
  S.d = d;
  if (!S.ctx.state.status || !S.ctx.state.status.db.videos) { body.innerHTML = noData(S.ctx.state.status); return; }
  draw(body);
}

function sorted(list) {
  const k = S.p.sort;
  const by = {
    popular: (t) => [t.channels, t.uses, t.views],
    views: (t) => [t.views],
    median: (t) => [t.uses >= 2 ? t.median_views : -1, t.uses],
    rising: (t) => [t.uses >= 2 ? (t.growth ?? (t.recent >= 2 ? 99 : 0)) : -1, t.recent],
  }[k] || ((t) => [t.uses]);
  return list.slice().sort((a, b) => {
    const x = by(a), y = by(b);
    for (let i = 0; i < x.length; i++) if (x[i] !== y[i]) return y[i] - x[i];
    return 0;
  });
}

function growthCell(t) {
  if (t.growth == null) return t.recent >= 2 ? '<span class="badge badge-up">нове</span>' : '<span class="muted">—</span>';
  return `<b class="${t.growth >= 1 ? 'up-text' : 'down-text'}">${t.growth >= 1 ? '▲' : '▼'} ${ratio(t.growth)}</b>`;
}

function draw(body) {
  const d = S.d;
  const per = S.p.period === 'week' ? 'тиждень' : 'місяць';
  const list = sorted(d.tracks);
  const shown = S.showAll ? list : list.slice(0, 30);
  const share = d.checked ? (100 * d.with_track) / d.checked : 0;
  body.innerHTML = `
    <div class="kv" style="margin-bottom:16px">
      <div><span>Shorts перевірено</span><b>${full(d.checked)}</b><small> за ${per}</small></div>
      <div><span>З підписаним треком</span><b>${pct(share, 0)}</b><small> решта — свій звук</small></div>
      <div><span>Різних треків</span><b>${full(d.unique)}</b></div>
      ${d.pending ? `<div><span>Ще не перевірено</span><b>${full(d.pending)}</b><small> додадуться при оновленні</small></div>` : ''}
    </div>
    <section class="card">
      <div class="card-head"><h3>🎵 Топ треків у Shorts ніші ${esc(ui.nicheName())}<span class="sub">за ${per} · трек береться з підпису звуку Shorts</span></h3></div>
      ${list.length ? `<div class="tbl-wrap"><table class="tbl" style="min-width:760px">
        <thead><tr><th style="width:30px">#</th><th>Трек</th>
          <th class="r ${S.p.sort === 'popular' ? 'sel' : ''}">Каналів</th><th class="r">Shorts</th>
          <th class="r ${S.p.sort === 'views' ? 'sel' : ''}">Перегляди</th>
          <th class="r ${S.p.sort === 'median' ? 'sel' : ''}">Медіана</th>
          <th class="r ${S.p.sort === 'rising' ? 'sel' : ''}">Динаміка</th><th>Де звучить</th></tr></thead>
        <tbody>${shown.map((t, i) => `<tr>
          <td class="muted num">${i + 1}</td>
          <td><div class="row-wrap" style="gap:10px;flex-wrap:nowrap">
            ${t.yt_id ? `<div class="thumb" style="width:56px;flex:none;border-radius:6px"><img src="https://i.ytimg.com/vi/${esc(t.yt_id)}/default.jpg" alt="" loading="lazy" referrerpolicy="no-referrer"></div>` : ''}
            <div class="track" style="min-width:0"><b class="clamp2">${esc(t.song || t.name)}</b>
              ${t.artist ? `<div class="small muted clamp1">${esc(t.artist)}</div>` : ''}
              <a class="link small" href="${esc(t.url)}" target="_blank" rel="noopener">слухати на YouTube ↗</a></div></div></td>
          <td class="r ${S.p.sort === 'popular' ? 'sel' : ''}"><b>${full(t.channels)}</b></td>
          <td class="r">${full(t.uses)}</td>
          <td class="r ${S.p.sort === 'views' ? 'sel' : ''}">${num(t.views)}</td>
          <td class="r ${S.p.sort === 'median' ? 'sel' : ''}">${num(t.median_views)}</td>
          <td class="r ${S.p.sort === 'rising' ? 'sel' : ''}">${growthCell(t)}</td>
          <td><div class="ex-thumbs">${t.examples.map((e) => `<div class="thumb" data-video="${esc(e.id)}" data-tip-v="${esc(num(e.views) + ' переглядів')}" data-tip-l="${esc(`${e.title} · ${e.channel || ''}`)}"><img src="${esc(e.thumb)}" alt="" loading="lazy" referrerpolicy="no-referrer"></div>`).join('')}</div></td>
        </tr>`).join('')}</tbody></table></div>
        ${!S.showAll && list.length > 30 ? `<div style="text-align:center;margin-top:12px"><button class="btn" id="mu-more">Показати всі ${list.length}</button></div>` : ''}`
      : ui.empty('Треків за цей період ще немає', d.pending ? `MineScope ще не перевірив ${full(d.pending)} Shorts. Натисни «Оновити» в меню зліва: при оновленні він визначає трек кожного свіжого Shorts.` : 'Натисни «Оновити» в меню зліва, щоб зібрати свіжі Shorts.', '🎵')}
      <p class="note" style="margin-top:10px">«Каналів» — скільки різних авторів поставили трек: це головний показник тренду. «Медіана» — скільки зазвичай набирає Shorts з цим треком.
        «Динаміка» порівнює використання в другій половині періоду з першою. Shorts зі «своїм звуком» (без підписаного треку) сюди не входять.</p>
    </section>`;
  const more = body.querySelector('#mu-more');
  if (more) more.onclick = () => { S.showAll = true; draw(body); };
  ui.afterRender(body);
}
