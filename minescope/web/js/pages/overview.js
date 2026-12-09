// Огляд: головні цифри, хіти тижня, ніші, швидкі злети, канали, тренди.
import * as api from '../api.js';
import * as ui from '../ui.js';
import { esc, num, full, pct, perHour, icon } from '../ui.js';
import { noData } from './common.js';

let ctxRef = null;

export async function render(ctx) {
  ctxRef = ctx;
  ctx.el.innerHTML = `
    <div class="page-head">
      <div><h1>Огляд: ${esc(ui.nicheName())}</h1><p>Що зараз набирає перегляди: хіти тижня, гарячі ніші та канали, які ростуть.</p></div>
      <div class="actions"><a class="btn" href="#/analyze">${icon('scan')}Аналіз відео</a><a class="btn btn-primary" href="#/top">${icon('trophy')}Повний топ</a></div>
    </div>
    <div class="page-body" id="ov-body">${ui.loading()}</div>`;
  await load();
}

export async function refresh() { if (ctxRef) await load(true); }

async function load(soft = false) {
  const body = document.getElementById('ov-body');
  if (!body) return;
  if (soft) body.style.opacity = '.55';
  let d;
  try {
    d = await api.get('/api/overview');
  } catch (e) {
    body.innerHTML = ui.empty('Не вдалося завантажити огляд', esc(e.message), '⚠️');
    return;
  } finally {
    body.style.opacity = '';
  }
  const c = d.counts;
  if (!c.videos) { body.innerHTML = noData(ctxRef.state.status); return; }

  const niches = (d.niches || []).slice(0, 10);
  const fmts = d.formats || { shorts: {}, long: {} };
  body.innerHTML = `
    <div class="grid g4">
      <div class="tile"><div class="label">Відео в базі</div><div class="value">${full(c.videos)}</div><div class="hint">${full(c.enriched)} з повними даними</div></div>
      <div class="tile"><div class="label">Каналів</div><div class="value">${full(c.channels)}</div><div class="hint">усі, що потрапили в топи</div></div>
      <div class="tile"><div class="label">Нових відео за тиждень</div><div class="value">${full(c.week_videos)}</div><div class="hint">за 24 год — ${full(c.day_videos)}</div></div>
      <div class="tile"><div class="label">Переглядів у відео тижня</div><div class="value">${num(c.week_views)}</div><div class="hint">сума по відео тижня в базі</div></div>
    </div>

    <section class="card section-gap">
      <div class="card-head"><h3>Хіти тижня<span class="sub">довгі відео за переглядами</span></h3><a class="btn btn-ghost btn-sm" href="#/top?period=week&fmt=long">Усі →</a></div>
      ${d.top_week.length ? `<div class="vgrid">${d.top_week.map((v, i) => ui.videoCard(v, { rank: i + 1 })).join('')}</div>` : '<p class="muted">Поки немає відео за тиждень.</p>'}
    </section>

    <div class="grid g-side section-gap">
      ${ui.chartCard('Ніші тижня', 'сумарні перегляди', ui.hbars(niches, {
        label: (n) => `<span aria-hidden="true">${esc(n.icon)}</span><span>${esc(n.label)}</span>`,
        value: (n) => n.views,
        tip: (n) => [`${num(n.views)} переглядів`, `${n.label} · ${n.videos} відео · у середньому ${num(n.avg_views)} · ${pct(n.share)} усіх переглядів`],
      }), { head: ['Ніша', 'Відео', 'Перегляди', 'Сер. на відео', 'Частка'], rows: niches.map((n) => [n.label, full(n.videos), full(n.views), full(n.avg_views), pct(n.share)]) },
      '<a class="btn btn-ghost btn-sm" href="#/trends">Тренди →</a>')}
      <section class="card">
        <div class="card-head"><h3>Найшвидше ростуть<span class="sub">відео до 3 днів</span></h3></div>
        ${(d.fastest || []).map((v) => ui.miniVideo(v, `<b>${perHour(v.current_velocity ?? v.velocity)}</b><small>${v.current_velocity != null ? 'зараз' : 'в середньому'}</small>`)).join('') || '<p class="muted">Ще немає свіжих відео.</p>'}
      </section>
    </div>

    <div class="grid g2 section-gap">
      <section class="card">
        <div class="card-head"><h3>Топ-канали тижня<span class="sub">за переглядами нових відео</span></h3><a class="btn btn-ghost btn-sm" href="#/channels">Усі →</a></div>
        <table class="tbl"><tbody>${(d.channels || []).map((ch) => `
          <tr class="click" data-channel="${esc(ch.id)}">
            <td style="width:26px" class="muted num">${ch.rank}</td>
            <td><div class="chcell">${ui.avatar(ch.avatar, ch.title)}<div style="min-width:0"><div class="nm clamp1">${esc(ch.title || '')} ${ch.verified ? ui.verified() : ''}</div>
              <div class="small muted">${ch.subscribers != null ? num(ch.subscribers) + ' підписників' : '—'} · ${ch.videos} відео</div></div></div></td>
            <td class="r"><b>${num(ch.views)}</b><div class="small muted">переглядів</div></td>
          </tr>`).join('')}</tbody></table>
      </section>
      <section class="card">
        <div class="card-head"><h3>${d.rising && d.rising.length ? 'Слова в назвах, що ростуть' : 'Популярні слова в назвах'}<span class="sub">цього тижня</span></h3><a class="btn btn-ghost btn-sm" href="#/trends">Детальніше →</a></div>
        <div class="cloud">${(d.rising && d.rising.length ? d.rising : d.keywords || []).slice(0, 18).map((k) => `
          <span class="kw s2" tabindex="0" data-tip-v="${esc(num(k.views) + ' переглядів')}" data-tip-l="${esc(`«${k.word}» · ${k.videos} відео${k.growth ? ` · частота ×${k.growth} до минулого періоду` : ''}`)}">${esc(k.word)}
          ${k.growth ? `<small class="badge badge-up" style="height:18px">×${String(k.growth).replace('.', ',')}</small>` : `<small>${k.videos}</small>`}</span>`).join('') || '<p class="muted">Мало даних.</p>'}</div>
        <h3 style="font-size:14px;margin:18px 0 8px">Shorts чи довгі — хто забирає перегляди</h3>
        ${ui.segbar([
          { label: `Довгі · медіана ${num(fmts.long.median_views)}`, value: fmts.long.views || 0, color: 'var(--series-1)' },
          { label: `Shorts · медіана ${num(fmts.shorts.median_views)}`, value: fmts.shorts.views || 0, color: 'var(--series-2)' },
        ])}
      </section>
    </div>

    ${d.top_shorts && d.top_shorts.length ? `
    <section class="card section-gap">
      <div class="card-head"><h3>Топ Shorts</h3><a class="btn btn-ghost btn-sm" href="#/top?fmt=short&period=month">Усі Shorts →</a></div>
      <div class="vgrid shorts">${d.top_shorts.map((v, i) => ui.videoCard(v, { rank: i + 1, vertical: true })).join('')}</div>
    </section>` : ''}

    ${d.ukrainian && d.ukrainian.length ? `
    <section class="card section-gap">
      <div class="card-head"><h3>🇺🇦 Українською<span class="sub">топ за місяць</span></h3><a class="btn btn-ghost btn-sm" href="#/top?lang=uk&period=month">Усі →</a></div>
      <div class="vgrid">${d.ukrainian.map((v, i) => ui.videoCard(v, { rank: i + 1 })).join('')}</div>
    </section>` : ''}
  `;
  ui.afterRender(body);
}
