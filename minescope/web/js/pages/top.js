// Топ відео: період, метрика, формат, мова, ніша, пошук.
import * as api from '../api.js';
import * as ui from '../ui.js';
import { esc, num, pct, ratio, ago, icon } from '../ui.js';
import { periodSeg, fmtSeg, langSelect, catChips, searchBox, bindFilters, noData } from './common.js';

const METRICS = [
  { key: 'views', label: 'За переглядами' },
  { key: 'velocity', label: 'За швидкістю росту' },
  { key: 'likes', label: 'За лайками' },
  { key: 'comments', label: 'За коментарями' },
  { key: 'engagement', label: 'За залученістю' },
  { key: 'viral', label: 'За віральністю' },
  { key: 'subscribers', label: 'За підписниками каналу' },
];

const HINT = {
  views: 'Відео з найбільшою кількістю переглядів серед опублікованих за обраний період.',
  velocity: 'Скільки переглядів на годину відео набирає від моменту публікації. Так видно, що «вистрілює» просто зараз, навіть якщо відео ще молоде.',
  likes: 'Відео, які отримали найбільше лайків.',
  comments: 'Відео, під якими найбільше обговорень.',
  engagement: '(лайки + коментарі) ÷ перегляди. Показує, наскільки відео зачепило глядачів. Рахується для відео від 1000 переглядів.',
  viral: 'Перегляди ÷ підписники каналу. «×5» означає, що відео подивилося в 5 разів більше людей, ніж підписано на канал. Отже, його активно рекомендує YouTube, і такі теми варто брати.',
  subscribers: 'Відео від найбільших каналів за обраний період.',
};

const COLS = {
  views: { h: 'Перегляди', v: (x) => `<b>${num(x.views)}</b>` },
  velocity: { h: 'За годину', v: (x) => `<b>${num(x.velocity)}</b><small>${x.current_velocity != null ? `зараз ${num(x.current_velocity)}` : 'в середньому'}</small>` },
  likes: { h: 'Лайки', v: (x) => `<b>${num(x.likes)}</b>` },
  comments: { h: 'Коментарі', v: (x) => `<b>${num(x.comments)}</b>` },
  engagement: { h: 'Залученість', v: (x) => `<b>${pct(x.engagement, 1)}</b>` },
  viral: { h: 'До підписників', v: (x) => `<b>${ratio(x.viral)}</b>` },
  subscribers: { h: 'Підписники', v: (x) => `<b>${num(x.channel_subs)}</b>` },
};
const ORDER = ['views', 'velocity', 'likes', 'engagement', 'viral', 'comments', 'subscribers'];
const DEF = { period: 'week', metric: 'views', fmt: 'all', lang: 'all', cat: 'all', q: '' };
const PAGE = 50;

const S = { ctx: null, p: { ...DEF }, items: [], total: 0, seq: 0 };

export async function render(ctx) {
  S.ctx = ctx;
  S.p = { ...DEF, ...pick(ctx.params) };
  const p = S.p;
  ctx.el.innerHTML = `
    <div class="page-head">
      <div><h1>Топ відео</h1><p>Найкращі відео ніші ${esc(ui.nicheName())} за період: перегляди, швидкість росту, залученість, віральність.</p></div>
      <div class="actions"><button class="btn" id="top-csv">${icon('download')}Експорт CSV</button></div>
    </div>
    <div class="filters">
      ${periodSeg(p.period)}
      ${fmtSeg(p.fmt)}
      ${ui.select('metric', METRICS, p.metric)}
      ${langSelect(ctx.state.meta, p.lang)}
      ${searchBox(p.q)}
    </div>
    ${catChips(ctx.state.meta, p.cat)}
    <p class="note" id="top-hint" style="margin:0 0 12px">${esc(HINT[p.metric] || '')}</p>
    <section class="card"><div id="top-list">${ui.loading()}</div></section>
    <p class="note" style="margin-top:12px">Дані — це те, що MineScope зібрав із пошуку YouTube за десятками запитів ніші (різними мовами) і з розділу Shorts. Великі хіти потрапляють у вибірку майже завжди, дрібні відео — не всі.</p>`;
  bindFilters(ctx.el, (k, v) => {
    S.p[k] = v;
    if (k === 'metric') ctx.el.querySelector('#top-hint').textContent = HINT[v] || '';
    ctx.setQuery(clean(S.p));
    load(true);
  });
  ctx.el.querySelector('#top-csv').onclick = exportCsv;
  await load(true);
}

export async function refresh() { if (S.ctx) await load(true); }

function pick(params) {
  const o = {};
  for (const k of Object.keys(DEF)) if (params[k]) o[k] = params[k];
  return o;
}
const clean = (p) => Object.fromEntries(Object.entries(p).filter(([k, v]) => v && v !== DEF[k]));

async function load(reset) {
  const list = document.getElementById('top-list');
  if (!list) return;
  const seq = ++S.seq;
  const offset = reset ? 0 : S.items.length;
  if (reset && S.items.length) list.style.opacity = '.55';
  let d;
  try {
    d = await api.get(`/api/top/videos?${api.qs({ ...S.p, limit: PAGE, offset })}`);
  } catch (e) {
    if (seq !== S.seq) return;
    list.style.opacity = '';
    list.innerHTML = ui.empty('Не вдалося завантажити топ', esc(e.message), '⚠️');
    return;
  }
  if (seq !== S.seq) return;
  list.style.opacity = '';
  S.items = reset ? d.items : S.items.concat(d.items);
  S.total = d.total;
  draw(list);
}

function draw(list) {
  const p = S.p;
  if (!S.items.length) {
    list.innerHTML = S.ctx.state.status && S.ctx.state.status.db.videos ? ui.empty('Нічого не знайдено', 'Спробуй довший період, інший формат або прибери фільтри.', '🔍') : noData(S.ctx.state.status);
    return;
  }
  const cols = [p.metric, ...ORDER.filter((k) => k !== p.metric)].slice(0, 5);
  const cls = (i) => (i === 0 ? 'sel' : i <= 2 ? 'x1' : 'x2');
  list.innerHTML = `
    <div class="row-wrap" style="justify-content:space-between;margin-bottom:10px">
      <span class="muted small">Знайдено <b class="num">${num(S.total)}</b> відео · показано ${S.items.length}</span>
    </div>
    <div class="vhead"><span class="rk-h" style="text-align:center">#</span><span></span><span style="text-align:left">Відео</span>
      ${cols.map((k, i) => `<span class="${cls(i)}">${esc(COLS[k].h)}</span>`).join('')}</div>
    <div class="vlist">${S.items.map((v) => `
      <div class="vrow" data-video="${esc(v.id)}" tabindex="0">
        <div class="rk ${v.rank <= 3 ? 'top' : ''}">${v.rank}</div>
        ${ui.thumb(v)}
        <div style="min-width:0">
          <div class="t clamp2" title="${esc(v.title)}">${esc(v.title)}</div>
          <div class="sub"><a href="#" class="link" data-channel="${esc(v.channel_id || '')}">${esc(v.channel_title || '')}</a>
            <span class="muted">${ago(v.published_at)}</span>
            ${ui.catBadge(v.primary_cat)} ${ui.shortBadge(v.is_short)} ${v.language && v.language !== 'en' ? ui.langBadge(v.language) : ''}</div>
        </div>
        ${cols.map((k, i) => `<div class="m ${cls(i)}">${COLS[k].v(v)}</div>`).join('')}
      </div>`).join('')}
    </div>
    ${S.items.length < S.total ? `<div style="text-align:center;margin-top:14px"><button class="btn" id="top-more">Показати ще ${Math.min(PAGE, S.total - S.items.length)}</button></div>` : ''}`;
  const more = list.querySelector('#top-more');
  if (more) more.onclick = () => { more.disabled = true; more.textContent = 'Завантажую…'; load(false); };
}

function exportCsv() {
  if (!S.items.length) { ui.toast('Немає даних для експорту', true); return; }
  const head = ['#', 'Назва', 'Канал', 'Підписники каналу', 'Перегляди', 'Лайки', 'Коментарі', 'Залученість %', 'Перегляди/год', 'До підписників', 'Тривалість, с', 'Shorts', 'Мова', 'Ніша', 'Опубліковано', 'Посилання'];
  const pad = (n) => String(n).padStart(2, '0');
  const local = (ts) => { const d = new Date(ts * 1000); return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`; };
  const rows = S.items.map((v) => [v.rank, v.title, v.channel_title, v.channel_subs, v.views, v.likes, v.comments, v.engagement, v.velocity, v.viral, v.duration,
    v.is_short ? 'так' : 'ні', v.language, v.primary_cat && v.primary_cat.label, v.published_at ? local(v.published_at) : '', v.url]);
  // Роздільник «;» і десяткова кома — так файл одразу правильно відкриває Excel з українською локаллю
  const csv = [head, ...rows].map((r) => r.map((c) => {
    if (typeof c === 'number') return Number.isInteger(c) ? String(c) : String(c).replace('.', ',');
    const s = c === null || c === undefined ? '' : String(c);
    return /[";\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  }).join(';')).join('\r\n');
  const blob = new Blob(['﻿' + csv], { type: 'text/csv;charset=utf-8' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = `minescope-top-${S.p.period}-${S.p.metric}.csv`;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}
