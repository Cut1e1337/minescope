// Спільні фільтри для сторінок.
import { esc, icon, seg, select } from '../ui.js';

export const PERIODS = [
  { key: 'day', label: '24 год' },
  { key: 'week', label: 'Тиждень' },
  { key: 'month', label: 'Місяць' },
  { key: 'year', label: 'Рік' },
  { key: 'all', label: 'Весь час' },
];
export const FORMATS = [
  { key: 'all', label: 'Усі' },
  { key: 'long', label: 'Довгі' },
  { key: 'short', label: 'Shorts' },
];

export const periodSeg = (v, keys) => seg('period', keys ? PERIODS.filter((p) => keys.includes(p.key)) : PERIODS, v);
export const fmtSeg = (v) => seg('fmt', FORMATS, v);

export function langSelect(meta, v) {
  const opts = [{ key: 'all', label: 'Усі мови' }, ...(meta.languages || [])];
  return select('lang', opts, v);
}

export function catChips(meta, v) {
  const cats = meta.categories || [];
  // Ніш багато (~20): показуємо один рядок, решта — за кнопкою «Ще N»
  return `<div class="chips-wrap">
    <div class="chips collapsed" role="group" aria-label="Ніші">
      <button class="chip ${v === 'all' ? 'on' : ''}" data-cat="all">Усі ніші</button>
      ${cats.map((c) => `<button class="chip ${v === c.key ? 'on' : ''}" data-cat="${esc(c.key)}">${esc(c.icon)} ${esc(c.label)}</button>`).join('')}
    </div>
    <button type="button" class="chip chip-more" hidden aria-expanded="false"></button>
  </div>`;
}

function foldChips(wrap) {
  const box = wrap.querySelector('.chips');
  const btn = wrap.querySelector('.chip-more');
  if (!box || !btn) return;
  const update = () => {
    const items = [...box.children];
    if (!items.length || !box.offsetParent) return;
    const top0 = items[0].offsetTop;
    const extra = items.filter((x) => x.offsetTop > top0 + 4).length;
    const open = !box.classList.contains('collapsed');
    btn.hidden = extra === 0;
    btn.textContent = open ? 'Згорнути ▴' : `Ще ${extra} ▾`;
    btn.setAttribute('aria-expanded', String(open));
  };
  btn.addEventListener('click', () => { box.classList.toggle('collapsed'); update(); });
  const on = box.querySelector('.chip.on');
  if (on && on.offsetTop > box.children[0].offsetTop + 4) box.classList.remove('collapsed'); // обрану нішу видно завжди
  update();
  if ('ResizeObserver' in window) new ResizeObserver(update).observe(box);
}

export function searchBox(v, placeholder = 'Пошук у назвах і каналах') {
  return `<label class="search">${icon('search')}<input class="input" type="search" data-search value="${esc(v || '')}" placeholder="${esc(placeholder)}"></label>`;
}

// onChange(key, value) — для seg/select/chips/search
export function bindFilters(root, onChange) {
  root.querySelectorAll('[data-seg]').forEach((g) => {
    g.addEventListener('click', (e) => {
      const b = e.target.closest('button[data-val]');
      if (!b) return;
      g.querySelectorAll('button').forEach((x) => x.classList.toggle('on', x === b));
      onChange(g.dataset.seg, b.dataset.val);
    });
  });
  root.querySelectorAll('[data-sel]').forEach((s) => s.addEventListener('change', () => onChange(s.dataset.sel, s.value)));
  root.querySelectorAll('.chips-wrap').forEach(foldChips);
  root.querySelectorAll('.chips').forEach((g) => {
    g.addEventListener('click', (e) => {
      const b = e.target.closest('[data-cat]');
      if (!b) return;
      g.querySelectorAll('[data-cat]').forEach((x) => x.classList.toggle('on', x === b));
      onChange('cat', b.dataset.cat);
    });
  });
  let t;
  root.querySelectorAll('[data-search]').forEach((inp) =>
    inp.addEventListener('input', () => {
      clearTimeout(t);
      t = setTimeout(() => onChange('q', inp.value.trim()), 350);
    }),
  );
}

// Оновлення без «мигання»: старий вміст лишається напівпрозорим, поки вантажиться новий.
export async function softLoad(container, loader, render) {
  container.style.opacity = '0.55';
  container.style.pointerEvents = 'none';
  try {
    const data = await loader();
    render(data);
  } finally {
    container.style.opacity = '';
    container.style.pointerEvents = '';
  }
}

export function noData(status) {
  const running = status && status.collect_job && ['running', 'queued'].includes(status.collect_job.status);
  return `<div class="empty"><div class="big">${running ? '⛏️' : '🧱'}</div>
    <h3>${running ? 'Збираю дані з YouTube…' : 'Тут поки порожньо'}</h3>
    <p>${running ? 'Перший збір займає 2–5 хвилин. Сторінка оновиться сама.' : 'Спробуй інший період чи фільтр або натисни «Оновити» в лівій панелі.'}</p></div>`;
}
