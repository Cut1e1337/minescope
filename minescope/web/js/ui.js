// Спільні утиліти інтерфейсу: екранування, формати, іконки, компоненти, графіки, markdown, підказки.

export const $ = (sel, root = document) => root.querySelector(sel);
export const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

const ESC = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
export const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ESC[c]);

// ------------------------------------------------------------------ формати
const nfCompact = new Intl.NumberFormat('uk-UA', { notation: 'compact', maximumFractionDigits: 1 });
const nfFull = new Intl.NumberFormat('uk-UA');
const rtf = new Intl.RelativeTimeFormat('uk', { numeric: 'auto' });

export function num(n) {
  if (n === null || n === undefined || Number.isNaN(n)) return '—';
  if (Math.abs(n) < 10000) return nfFull.format(Math.round(n));
  return nfCompact.format(n);
}
export const full = (n) => (n === null || n === undefined ? '—' : nfFull.format(Math.round(n)));
export function pct(n, d = 1) {
  if (n === null || n === undefined) return '—';
  return `${Number(n).toFixed(d).replace('.', ',')}%`;
}
export function ratio(n) {
  if (n === null || n === undefined) return '—';
  return `×${Number(n) >= 10 ? Math.round(n) : Number(n).toFixed(1).replace('.', ',')}`;
}
export function ago(ts) {
  if (!ts) return '—';
  const s = Date.now() / 1000 - ts;
  const a = Math.abs(s);
  if (a < 45) return 'щойно';
  if (a < 3600) return rtf.format(-Math.max(1, Math.round(s / 60)), 'minute');
  if (a < 86400) return rtf.format(-Math.round(s / 3600), 'hour');
  if (a < 86400 * 30) return rtf.format(-Math.round(s / 86400), 'day');
  if (a < 86400 * 365) return rtf.format(-Math.round(s / (86400 * 30)), 'month');
  return rtf.format(-Math.round(s / (86400 * 365)), 'year');
}
export function age(hours) {
  if (hours === null || hours === undefined) return '—';
  if (hours < 48) return `${Math.round(hours)} год`;
  return `${Math.round(hours / 24)} дн`;
}
export function dur(sec) {
  if (!sec && sec !== 0) return '';
  sec = Math.round(sec);
  const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
  return h ? `${h}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}` : `${m}:${String(s).padStart(2, '0')}`;
}
export const date = (ts) => (ts ? new Date(ts * 1000).toLocaleDateString('uk-UA', { day: 'numeric', month: 'short', year: 'numeric' }) : '—');
export const dateTime = (ts) => (ts ? new Date(ts * 1000).toLocaleString('uk-UA', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }) : '—');
export const perHour = (v) => (v === null || v === undefined ? '—' : `${num(v)}/год`);

export const LANGS = { uk: 'UA', ru: 'RU', en: 'EN', es: 'ES', pt: 'PT', de: 'DE', fr: 'FR', tr: 'TR', id: 'ID', hi: 'HI', ja: 'JA', ko: 'KO', ar: 'AR', th: 'TH', pl: 'PL', vi: 'VI', zh: 'ZH', other: '…' };

// ------------------------------------------------------------------ іконки
const P = {
  home: '<path d="M3 10.5 12 3l9 7.5"/><path d="M5 9.5V20h14V9.5"/><path d="M10 20v-6h4v6"/>',
  trophy: '<path d="M8 4h8v5a4 4 0 0 1-8 0V4Z"/><path d="M16 5h3v2a3 3 0 0 1-3 3"/><path d="M8 5H5v2a3 3 0 0 0 3 3"/><path d="M12 13v4"/><path d="M8 20h8"/><path d="M9.5 17h5"/>',
  users: '<circle cx="9" cy="8" r="3.2"/><path d="M3 20c.6-3.4 3-5.2 6-5.2s5.4 1.8 6 5.2"/><circle cx="17" cy="9" r="2.5"/><path d="M16.5 14.2c2.5.2 4 1.8 4.5 4.8"/>',
  trend: '<path d="M3 17l6-6 4 4 7-8"/><path d="M14 7h6v6"/>',
  music: '<path d="M9 18V5l11-2v13"/><circle cx="6.5" cy="18" r="2.5"/><circle cx="17.5" cy="16" r="2.5"/>',
  scan: '<path d="M4 8V5a1 1 0 0 1 1-1h3"/><path d="M16 4h3a1 1 0 0 1 1 1v3"/><path d="M20 16v3a1 1 0 0 1-1 1h-3"/><path d="M8 20H5a1 1 0 0 1-1-1v-3"/><path d="M10 9.5v5l4.5-2.5L10 9.5Z"/>',
  spark: '<path d="M12 3l1.8 4.9L19 9.5l-5.2 1.7L12 16l-1.8-4.8L5 9.5l5.2-1.6L12 3Z"/><path d="M19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8L19 15Z"/>',
  gear: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1Z"/>',
  refresh: '<path d="M20 11a8 8 0 0 0-14.3-4.7L4 8"/><path d="M4 4v4h4"/><path d="M4 13a8 8 0 0 0 14.3 4.7L20 16"/><path d="M20 20v-4h-4"/>',
  ext: '<path d="M14 4h6v6"/><path d="M20 4l-9 9"/><path d="M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/>',
  x: '<path d="M6 6l12 12M18 6 6 18"/>',
  upload: '<path d="M12 15V4"/><path d="M7 9l5-5 5 5"/><path d="M4 15v4a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-4"/>',
  download: '<path d="M12 4v11"/><path d="M7 10l5 5 5-5"/><path d="M4 15v4a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-4"/>',
  link: '<path d="M10 14a4.5 4.5 0 0 0 6.4 0l3-3a4.5 4.5 0 0 0-6.4-6.4l-1 1"/><path d="M14 10a4.5 4.5 0 0 0-6.4 0l-3 3a4.5 4.5 0 0 0 6.4 6.4l1-1"/>',
  copy: '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V5a1 1 0 0 0-1-1H5a1 1 0 0 0-1 1v10a1 1 0 0 0 1 1h3"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
  moon: '<path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5Z"/>',
  menu: '<path d="M4 7h16M4 12h16M4 17h16"/>',
  send: '<path d="M4 12 20 4l-4 16-4-7-8-1Z"/>',
  trash: '<path d="M4 7h16"/><path d="M9 7V4h6v3"/><path d="M6 7l1 13h10l1-13"/>',
  check: '<path d="m5 12 4.5 4.5L19 7"/>',
  stop: '<rect x="6" y="6" width="12" height="12" rx="2"/>',
  bolt: '<path d="M13 3 5 14h6l-1 7 8-11h-6l1-7Z"/>',
};
export const icon = (name, cls = '') =>
  `<svg class="${cls}" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${P[name] || ''}</svg>`;
export const verified = () =>
  '<svg class="verified" viewBox="0 0 24 24" aria-label="Підтверджений канал"><path fill="currentColor" d="M12 2 9.6 4.2 6.4 3.8l-.9 3.1-2.9 1.5 1.1 3-1.1 3.1 2.9 1.5.9 3.1 3.2-.4L12 22l2.4-2.2 3.2.4.9-3.1 2.9-1.5-1.1-3.1 1.1-3-2.9-1.5-.9-3.1-3.2.4L12 2Zm-1.2 13.6-3.4-3.4 1.3-1.3 2.1 2.1 4.6-4.6 1.3 1.3-5.9 5.9Z"/></svg>';

// ------------------------------------------------------------------ бейджі та дрібні компоненти
export const catBadge = (c) => (c ? `<span class="badge" title="Ніша">${esc(c.icon || '')} ${esc(c.label || '')}</span>` : '');
export const langBadge = (code) => (code ? `<span class="badge" title="Мова">${esc(LANGS[code] || code.toUpperCase())}</span>` : '');
export const shortBadge = (isShort) => (isShort ? '<span class="badge badge-short">Shorts</span>' : '');

export function avatar(url, name, cls = '') {
  if (url) return `<img class="avatar ${cls}" src="${esc(url)}" alt="" loading="lazy" referrerpolicy="no-referrer">`;
  const ch = (name || '?').trim().charAt(0).toUpperCase();
  return `<span class="avatar ${cls}">${esc(ch)}</span>`;
}

export function thumb(v, { rank = null, vertical = false } = {}) {
  const src = vertical ? `https://i.ytimg.com/vi/${v.id}/oardefault.jpg` : v.thumb || `https://i.ytimg.com/vi/${v.id}/mqdefault.jpg`;
  const fb = `https://i.ytimg.com/vi/${v.id}/hqdefault.jpg`;
  return `<div class="thumb ${vertical ? 'vertical' : ''}">
    <img src="${esc(src)}" data-fallback="${esc(fb)}" alt="" loading="lazy" referrerpolicy="no-referrer">
    ${rank ? `<span class="rank">${rank}</span>` : ''}
    ${v.duration ? `<span class="dur">${dur(v.duration)}</span>` : ''}
  </div>`;
}

export function videoCard(v, { rank = null, vertical = false, metric = 'views' } = {}) {
  const val = metricValue(v, metric);
  return `<article class="vcard" data-video="${esc(v.id)}" tabindex="0">
    ${thumb(v, { rank, vertical })}
    <div>
      <div class="t clamp2" title="${esc(v.title)}">${esc(v.title)}</div>
      <div class="meta clamp1">${esc(v.channel_title || '')}</div>
      <div class="meta"><b class="num">${val}</b> · ${ago(v.published_at)}</div>
    </div>
  </article>`;
}

export function metricValue(v, metric) {
  switch (metric) {
    case 'likes': return `${num(v.likes)} лайків`;
    case 'comments': return `${num(v.comments)} комент.`;
    case 'engagement': return `${pct(v.engagement, 2)} залученість`;
    case 'velocity': return `${perHour(v.velocity)}`;
    case 'subscribers': return `${num(v.channel_subs)} підп.`;
    case 'viral': return `${ratio(v.viral)} до підписників`;
    default: return `${num(v.views)} переглядів`;
  }
}

export function miniVideo(v, right = '') {
  return `<div class="mini" data-video="${esc(v.id)}" tabindex="0">
    <div class="thumb">${`<img src="${esc(v.thumb || `https://i.ytimg.com/vi/${v.id}/mqdefault.jpg`)}" alt="" loading="lazy" referrerpolicy="no-referrer">`}${v.duration ? `<span class="dur">${dur(v.duration)}</span>` : ''}</div>
    <div style="min-width:0">
      <div class="t clamp2">${esc(v.title)}</div>
      <div class="meta clamp1">${esc([v.channel_title, v.published_at ? ago(v.published_at) : ''].filter(Boolean).join(' · '))}</div>
    </div>
    <div class="val">${right}</div>
  </div>`;
}

export function empty(title, text = '', bigIcon = '🧱', action = '') {
  return `<div class="empty"><div class="big">${bigIcon}</div><h3>${esc(title)}</h3><p>${text}</p>${action}</div>`;
}
export const loading = (text = 'Завантаження…') => `<div class="loading-block"><span class="spinner"></span>${esc(text)}</div>`;

export function seg(name, options, value) {
  return `<div class="seg" role="group" data-seg="${esc(name)}">${options
    .map((o) => `<button type="button" data-val="${esc(o.key)}" class="${o.key === value ? 'on' : ''}">${esc(o.label)}</button>`)
    .join('')}</div>`;
}
export function select(name, options, value, cls = '') {
  return `<select class="select ${cls}" data-sel="${esc(name)}">${options
    .map((o) => `<option value="${esc(o.key)}" ${o.key === value ? 'selected' : ''}>${esc(o.label)}</option>`)
    .join('')}</select>`;
}

export function checks(list) {
  if (!list || !list.length) return '';
  const ic = { good: '✓', warn: '!', bad: '✕', info: 'i' };
  const lab = { good: 'Добре', warn: 'Увага', bad: 'Проблема', info: 'Інфо' };
  return `<div class="checks">${list
    .map((c) => `<div class="check ${esc(c.level)}"><span class="ic" aria-label="${lab[c.level] || ''}">${ic[c.level] || 'i'}</span><span>${esc(c.text)}</span></div>`)
    .join('')}</div>`;
}

// ------------------------------------------------------------------ графіки
// Горизонтальні смуги (одна серія → один колір)
export function hbars(items, { label, value, fmt = num, tip, dimIf, max } = {}) {
  if (!items.length) return '<div class="chart-empty">Недостатньо даних</div>';
  const mx = max ?? Math.max(...items.map(value), 1);
  return `<div class="hbars">${items
    .map((it) => {
      const v = value(it);
      const w = Math.max(0.6, (100 * v) / mx);
      const t = tip ? tip(it) : null;
      return `<div class="hbar-row ${dimIf && dimIf(it) ? 'dim' : ''}" ${t ? `data-tip-v="${esc(t[0])}" data-tip-l="${esc(t[1])}" tabindex="0"` : ''}>
        <div class="lb">${label(it)}</div>
        <div class="hbar-track"><span class="hbar-fill" style="width:calc((100% - 72px) * ${(w / 100).toFixed(4)})"></span><span class="hbar-val">${esc(fmt(v))}</span></div>
      </div>`;
    })
    .join('')}</div>`;
}

function niceTicks(max, count = 4) {
  if (max <= 0) return [0];
  const raw = max / count;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw) || raw;
  const out = [];
  for (let v = 0; v <= max + step * 0.001; v += step) out.push(v);
  if (out[out.length - 1] < max) out.push(out[out.length - 1] + step);
  return out;
}

// Графіки малюються вже після вставки в DOM — за реальною шириною контейнера (текст не розтягується).
const FMT = { num: (v) => num(v), full: (v) => full(v), pct: (v) => pct(v, 0) };

// Стовпчики (одна серія), підпис лише на найвищому та виділеному
export function columns(items, { label, value, tip, highlight, height = 190, fmt = 'num' } = {}) {
  if (!items.length) return '<div class="chart-empty">Недостатньо даних</div>';
  const cfg = {
    kind: 'columns', height, fmt,
    labels: items.map(label), values: items.map(value),
    tips: items.map((it) => (tip ? tip(it) : null)),
    hl: items.map((it) => !!(highlight && highlight(it))),
  };
  return `<div class="chart" data-chart="${esc(JSON.stringify(cfg))}" style="height:${height}px"></div>`;
}

function drawColumns(el, cfg) {
  const W = Math.max(260, el.clientWidth), H = cfg.height, padL = 48, padB = 26, padT = 20, padR = 4;
  const f = FMT[cfg.fmt] || FMT.num;
  const vals = cfg.values;
  const ticks = niceTicks(Math.max(...vals, 1));
  const top = ticks[ticks.length - 1] || 1;
  const n = vals.length;
  const band = (W - padL - padR) / n;
  const bw = Math.max(3, Math.min(24, band * 0.62));
  const y = (v) => padT + (H - padT - padB) * (1 - v / top);
  const maxIdx = vals.indexOf(Math.max(...vals));
  let svg = '';
  for (const t of ticks) {
    svg += `<line class="${t === 0 ? 'base-line' : 'grid-line'}" x1="${padL}" x2="${W - padR}" y1="${y(t)}" y2="${y(t)}"/>`;
    svg += `<text class="tick" x="${padL - 8}" y="${y(t) + 4}" text-anchor="end">${esc(f(t))}</text>`;
  }
  const maxLabels = Math.max(2, Math.floor((W - padL) / 46));
  const step = Math.ceil(n / maxLabels);
  vals.forEach((v, i) => {
    const cx = padL + band * i + band / 2;
    const yy = y(v);
    const h = Math.max(0, H - padB - yy);
    const r = Math.min(4, h, bw / 2);
    const x0 = cx - bw / 2;
    const path = h > 0.5
      ? `M${x0},${H - padB}V${yy + r}Q${x0},${yy} ${x0 + r},${yy}H${x0 + bw - r}Q${x0 + bw},${yy} ${x0 + bw},${yy + r}V${H - padB}Z`
      : '';
    const t = cfg.tips[i] || [f(v), cfg.labels[i]];
    svg += `<g class="bar" data-tip-v="${esc(t[0])}" data-tip-l="${esc(t[1])}" tabindex="0">
      <rect class="col-hit" x="${padL + band * i}" y="${padT - 10}" width="${band}" height="${H - padT - padB + 14}"/>
      ${path ? `<path class="col ${cfg.hl[i] ? 'hl' : ''}" d="${path}"/>` : ''}
    </g>`;
    if (i === maxIdx || cfg.hl[i]) svg += `<text class="vlab" x="${cx}" y="${yy - 6}" text-anchor="middle">${esc(f(v))}</text>`;
    if (i % step === 0) svg += `<text class="xlab" x="${cx}" y="${H - 8}" text-anchor="middle">${esc(cfg.labels[i])}</text>`;
  });
  el.innerHTML = `<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">${svg}</svg>`;
}

// Лінія з легкою заливкою, перехрестям і підказкою
export function lineChart(points, { height = 180, label = '' } = {}) {
  if (!points || points.length < 2) return '<div class="chart-empty">Історія зʼявиться після кількох оновлень даних</div>';
  const cfg = { kind: 'line', height, label, pts: points };
  return `<div class="chart" data-chart="${esc(JSON.stringify(cfg))}" style="height:${height}px"></div>`;
}

function drawLine(el, cfg) {
  const W = Math.max(260, el.clientWidth), H = cfg.height, padL = 54, padB = 24, padT = 14, padR = 16;
  const pts = cfg.pts;
  const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]);
  const x0 = Math.min(...xs), x1 = Math.max(...xs);
  let y0 = Math.min(...ys), y1 = Math.max(...ys);
  if (y1 === y0) { y1 += 1; y0 = Math.max(0, y0 - 1); }
  y0 = Math.max(0, y0 - (y1 - y0) * 0.15);
  const ticks = niceTicks(y1 - y0, 3).map((t) => t + y0);
  const yMax = ticks[ticks.length - 1];
  const X = (v) => padL + (W - padL - padR) * ((v - x0) / Math.max(1, x1 - x0));
  const Y = (v) => padT + (H - padT - padB) * (1 - (v - y0) / Math.max(1e-9, yMax - y0));
  let d = '';
  pts.forEach((p, i) => { d += `${i ? 'L' : 'M'}${X(p[0]).toFixed(1)},${Y(p[1]).toFixed(1)}`; });
  const area = `${d}L${X(x1).toFixed(1)},${H - padB}L${X(x0).toFixed(1)},${H - padB}Z`;
  let svg = '';
  for (const t of ticks) {
    svg += `<line class="grid-line" x1="${padL}" x2="${W - padR}" y1="${Y(t)}" y2="${Y(t)}"/>`;
    svg += `<text class="tick" x="${padL - 8}" y="${Y(t) + 4}" text-anchor="end">${esc(num(t))}</text>`;
  }
  svg += `<line class="base-line" x1="${padL}" x2="${W - padR}" y1="${H - padB}" y2="${H - padB}"/>`;
  svg += `<text class="xlab" x="${padL}" y="${H - 6}">${esc(dateTime(x0))}</text>`;
  svg += `<text class="xlab" x="${W - padR}" y="${H - 6}" text-anchor="end">${esc(dateTime(x1))}</text>`;
  svg += `<path class="area" d="${area}"/><path class="line" d="${d}"/>`;
  const last = pts[pts.length - 1];
  svg += `<circle class="end-dot" cx="${X(last[0])}" cy="${Y(last[1])}" r="4.5"/>`;
  svg += `<text class="vlab" x="${Math.min(X(last[0]), W - padR)}" y="${Y(last[1]) - 10}" text-anchor="end">${esc(num(last[1]))}</text>`;
  svg += `<line class="cross" x1="0" x2="0" y1="${padT}" y2="${H - padB}" style="display:none"/>`;
  svg += `<circle class="end-dot cross-dot" r="4.5" style="display:none"/>`;
  svg += `<rect class="col-hit" x="${padL}" y="0" width="${W - padL - padR}" height="${H}"/>`;
  el.innerHTML = `<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">${svg}</svg>`;
  el.classList.add('is-line');
  const s = el.querySelector('svg');
  const cross = s.querySelector('.cross'), dot = s.querySelector('.cross-dot');
  s.addEventListener('pointermove', (ev) => {
    const r = s.getBoundingClientRect();
    const vx = ev.clientX - r.left;
    let best = pts[0];
    for (const p of pts) if (Math.abs(X(p[0]) - vx) < Math.abs(X(best[0]) - vx)) best = p;
    cross.setAttribute('x1', X(best[0])); cross.setAttribute('x2', X(best[0])); cross.style.display = '';
    dot.setAttribute('cx', X(best[0])); dot.setAttribute('cy', Y(best[1])); dot.style.display = '';
    showTip(ev.clientX, ev.clientY, full(best[1]), `${cfg.label ? cfg.label + ' · ' : ''}${dateTime(best[0])}`);
  });
  s.addEventListener('pointerleave', () => { cross.style.display = 'none'; dot.style.display = 'none'; hideTip(); });
}

const chartObserver = new ResizeObserver((entries) => {
  for (const e of entries) {
    const el = e.target;
    const w = Math.round(e.contentRect.width);
    if (w && w !== el._w) { el._w = w; drawChart(el); }
  }
});

function drawChart(el) {
  try {
    const cfg = el._cfg || (el._cfg = JSON.parse(el.dataset.chart));
    if (cfg.kind === 'columns') drawColumns(el, cfg);
    else if (cfg.kind === 'line') drawLine(el, cfg);
  } catch (err) {
    el.innerHTML = '<div class="chart-empty">Не вдалося намалювати графік</div>';
    console.error(err);
  }
}

function bindCharts(root) {
  $$('.chart[data-chart]', root).forEach((el) => {
    if (el._bound) return;
    el._bound = true;
    el._w = el.clientWidth;
    drawChart(el);
    chartObserver.observe(el);
  });
}

// Теплова карта днів × годин (послідовна шкала, один відтінок)
export function heatmap(matrix, days = ['Пн', 'Вт', 'Ср', 'Чт', 'Пт', 'Сб', 'Нд']) {
  const vals = matrix.flat().filter((c) => c.n > 0).map((c) => c.median).sort((a, b) => a - b);
  if (!vals.length) return '<div class="chart-empty">Потрібні точні дати публікацій — зʼявляться після дозбору деталей</div>';
  const q = (p) => vals[Math.min(vals.length - 1, Math.floor(p * vals.length))];
  const cuts = [q(1 / 7), q(2 / 7), q(3 / 7), q(4 / 7), q(5 / 7), q(6 / 7)];
  const bin = (v) => cuts.filter((c) => v > c).length;
  let html = '<div class="heat"><span></span>';
  for (let h = 0; h < 24; h++) html += `<span class="hx">${h % 3 === 0 ? h : ''}</span>`;
  matrix.forEach((row, d) => {
    html += `<span class="hl">${days[d]}</span>`;
    row.forEach((c, h) => {
      const bg = c.n ? `var(--seq-${bin(c.median)})` : 'var(--seq-empty)';
      const t = c.n ? [`${num(c.median)} медіана`, `${days[d]} ${String(h).padStart(2, '0')}:00 · ${c.n} відео`] : ['немає даних', `${days[d]} ${String(h).padStart(2, '0')}:00`];
      html += `<span class="cell" style="background:${bg}" data-tip-v="${esc(t[0])}" data-tip-l="${esc(t[1])}"></span>`;
    });
  });
  html += '</div><div class="scale">менше переглядів';
  for (let i = 0; i <= 6; i++) html += `<i style="background:var(--seq-${i})"></i>`;
  html += 'більше · колір = медіана переглядів відео, опублікованих у цю годину (час вашого компʼютера)</div>';
  return html;
}

// Високий сегментований бар (частини одного цілого)
export function segbar(parts) {
  const total = parts.reduce((s, p) => s + p.value, 0) || 1;
  const blocks = parts
    .filter((p) => p.value > 0)
    .map((p) => {
      const share = (100 * p.value) / total;
      return `<div style="width:${share}%;background:${p.color}" data-tip-v="${esc(pct(share))}" data-tip-l="${esc(p.label + ' · ' + full(p.value))}">${share >= 12 ? pct(share, 0) : ''}</div>`;
    })
    .join('');
  const legend = parts.map((p) => `<span><i style="background:${p.color}"></i>${esc(p.label)}</span>`).join('');
  return `<div class="segbar">${blocks}</div><div class="legend">${legend}</div>`;
}

// ------------------------------------------------------------------ markdown (безпечний мінімум)
export function md(src, { cursor = false } = {}) {
  const lines = esc(src || '').replace(/\r/g, '').split('\n');
  let out = '', list = null;
  const inline = (s) =>
    s
      .replace(/`([^`]+)`/g, '<code>$1</code>')
      .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
      .replace(/(^|[\s(])\*([^*\s][^*]*)\*(?=[\s).,!?:;]|$)/g, '$1<em>$2</em>')
      .replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g, '<a class="link" href="$2" target="_blank" rel="noopener">$1</a>');
  const closeList = () => { if (list) { out += `</${list}>`; list = null; } };
  for (const raw of lines) {
    const line = raw.trimEnd();
    let m;
    if (!line.trim()) { closeList(); continue; }
    if ((m = line.match(/^\s*(#{1,4})\s+(.*)$/))) { closeList(); out += `<h3>${inline(m[2])}</h3>`; continue; }
    if (/^\s*(-{3,}|\*{3,}|_{3,})\s*$/.test(line)) { closeList(); out += '<hr>'; continue; }
    if ((m = line.match(/^\s*[-*•]\s+(.*)$/))) { if (list !== 'ul') { closeList(); out += '<ul>'; list = 'ul'; } out += `<li>${inline(m[1])}</li>`; continue; }
    if ((m = line.match(/^\s*\d+[.)]\s+(.*)$/))) { if (list !== 'ol') { closeList(); out += '<ol>'; list = 'ol'; } out += `<li>${inline(m[1])}</li>`; continue; }
    closeList();
    out += `<p>${inline(line)}</p>`;
  }
  closeList();
  if (cursor) out += '<span class="cursor"></span>';
  return out;
}

// ------------------------------------------------------------------ підказка (одна на всю сторінку)
const tipEl = () => document.getElementById('tip');
export function showTip(x, y, v, l) {
  const t = tipEl();
  t.replaceChildren();
  const a = document.createElement('div'); a.className = 'tv'; a.textContent = v;
  t.append(a);
  if (l) { const b = document.createElement('div'); b.className = 'tl'; b.textContent = l; t.append(b); }
  t.classList.add('show');
  const r = t.getBoundingClientRect();
  let left = x + 14, top = y + 14;
  if (left + r.width > innerWidth - 8) left = x - r.width - 14;
  if (top + r.height > innerHeight - 8) top = y - r.height - 14;
  t.style.left = `${Math.max(8, left)}px`;
  t.style.top = `${Math.max(8, top)}px`;
}
export const hideTip = () => tipEl().classList.remove('show');

export function bindTips() {
  document.addEventListener('pointermove', (e) => {
    const el = e.target.closest && e.target.closest('[data-tip-v]');
    if (el) showTip(e.clientX, e.clientY, el.dataset.tipV, el.dataset.tipL);
    else if (!e.target.closest || !e.target.closest('.chart.is-line')) hideTip();
  });
  document.addEventListener('focusin', (e) => {
    const el = e.target.closest && e.target.closest('[data-tip-v]');
    if (el) { const r = el.getBoundingClientRect(); showTip(r.left + r.width / 2, r.bottom, el.dataset.tipV, el.dataset.tipL); }
  });
  document.addEventListener('focusout', hideTip);
  document.addEventListener('scroll', hideTip, true);
  // запасні картинки
  document.addEventListener('error', (e) => {
    const t = e.target;
    if (t && t.tagName === 'IMG' && t.dataset.fallback && t.src !== t.dataset.fallback) t.src = t.dataset.fallback;
  }, true);
}

export function afterRender(root = document) { bindCharts(root); bindTableToggles(root); }

// ------------------------------------------------------------------ тости, шухляда, буфер
export function toast(text, err = false, ms = 4200) {
  const el = document.createElement('div');
  el.className = `toast ${err ? 'err' : ''}`;
  el.textContent = text;
  document.getElementById('toasts').append(el);
  setTimeout(() => el.remove(), ms);
}

export function openDrawer(html) {
  const d = document.getElementById('drawer');
  document.getElementById('drawer-body').innerHTML = html;
  d.classList.add('open');
  d.setAttribute('aria-hidden', 'false');
  afterRender(d);
}
export function closeDrawer() {
  const d = document.getElementById('drawer');
  d.classList.remove('open');
  d.setAttribute('aria-hidden', 'true');
}

export async function copy(text) {
  try {
    await navigator.clipboard.writeText(text);
    toast('Скопійовано');
  } catch {
    const ta = document.createElement('textarea');
    ta.value = text; document.body.append(ta); ta.select();
    document.execCommand('copy'); ta.remove(); toast('Скопійовано');
  }
}

// Картка з перемикачем «графік / таблиця» (таблиця — доступний двійник графіка)
export function chartCard(title, sub, chartHtml, table, extraTools = '') {
  const id = `cc${Math.random().toString(36).slice(2, 8)}`;
  const tbl = table
    ? `<table class="tbl hidden" id="${id}-t"><thead><tr>${table.head.map((h, i) => `<th class="${i ? 'r' : ''}">${esc(h)}</th>`).join('')}</tr></thead><tbody>${table.rows
        .map((r) => `<tr>${r.map((c, i) => `<td class="${i ? 'r' : ''}">${esc(c)}</td>`).join('')}</tr>`)
        .join('')}</tbody></table>`
    : '';
  return `<section class="card">
    <div class="card-head"><h3>${esc(title)}${sub ? `<span class="sub">${esc(sub)}</span>` : ''}</h3>
      <div class="tools">${extraTools}${table ? `<button class="btn btn-ghost btn-sm view-toggle" data-toggle-table="${id}">Таблиця</button>` : ''}</div></div>
    <div id="${id}-c">${chartHtml}</div>${tbl}
  </section>`;
}

export function bindTableToggles(root) {
  $$('[data-toggle-table]', root).forEach((b) => {
    b.onclick = () => {
      const id = b.dataset.toggleTable;
      const c = document.getElementById(`${id}-c`), t = document.getElementById(`${id}-t`);
      const showT = t.classList.contains('hidden');
      t.classList.toggle('hidden', !showT); c.classList.toggle('hidden', showT);
      b.textContent = showT ? 'Графік' : 'Таблиця';
    };
  });
}

// ------------------------------------------------------------------ активна ніша (Minecraft, Roblox, кулінарія…)
const niche = { key: 'minecraft', name: 'Minecraft', icon: '⛏️' };
export function setNiche(n) { if (n && n.name) Object.assign(niche, n); }
export const nicheName = () => niche.name;
export const nicheIcon = () => niche.icon || '';
