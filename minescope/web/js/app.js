// MineScope — каркас: маршрутизація, бічна панель, статус збору, деталі відео/каналу.
import * as api from './api.js';
import * as ui from './ui.js';
import { esc, icon, num, full, pct, ago, dur, ratio, perHour } from './ui.js';

const PAGES = {
  '': { title: 'Огляд', icon: 'home', mod: () => import('./pages/overview.js') },
  top: { title: 'Топ відео', icon: 'trophy', mod: () => import('./pages/top.js') },
  channels: { title: 'Канали', icon: 'users', mod: () => import('./pages/channels.js') },
  trends: { title: 'Тренди', icon: 'trend', mod: () => import('./pages/trends.js') },
  music: { title: 'Треки Shorts', icon: 'music', mod: () => import('./pages/music.js') },
  analyze: { title: 'Аналіз відео', icon: 'scan', mod: () => import('./pages/analyze.js') },
  ai: { title: 'AI-асистент', icon: 'spark', mod: () => import('./pages/ai.js') },
  settings: { title: 'Налаштування', icon: 'gear', mod: () => import('./pages/settings.js') },
};

export const state = { meta: null, status: null, page: null, route: null, lastCollectStatus: null };

// ------------------------------------------------------------------ маршрути
function parseHash() {
  const h = location.hash.replace(/^#\/?/, '');
  const [path, query] = h.split('?');
  return { path: (path || '').split('/')[0], params: Object.fromEntries(new URLSearchParams(query || '')) };
}

export function setQuery(params) {
  const { path } = parseHash();
  const q = api.qs(params);
  history.replaceState(null, '', `#/${path}${q ? '?' + q : ''}`);
}

export function go(path, params = {}) {
  const q = api.qs(params);
  location.hash = `#/${path}${q ? '?' + q : ''}`;
}

async function route() {
  const { path, params } = parseHash();
  const def = PAGES[path] ? path : '';
  const page = PAGES[def];
  state.route = def;
  ui.$$('#nav a').forEach((a) => a.classList.toggle('active', a.dataset.route === def));
  document.title = `${page.title} · MineScope`;
  document.getElementById('sidebar').classList.remove('open');
  ui.closeDrawer();
  const el = document.getElementById('page');
  el.innerHTML = ui.loading();
  try {
    const mod = await page.mod();
    state.page = mod;
    await mod.render({ el, params, state, setQuery, go, openVideo, openChannel });
  } catch (e) {
    console.error(e);
    el.innerHTML = ui.empty('Не вдалося відкрити сторінку', esc(e.message), '⚠️');
  }
  ui.afterRender(el);
  window.scrollTo(0, 0);
}

function renderNav() {
  const items = Object.entries(PAGES);
  document.getElementById('nav').innerHTML = items
    .map(([key, p], i) =>
      `${key === 'settings' ? '<div class="nav-sep"></div>' : ''}<a href="#/${key}" data-route="${key}">${icon(p.icon)}<span>${esc(p.title)}</span></a>`)
    .join('');
  document.getElementById('menu-btn').innerHTML = icon('menu');
  ui.$$('.drawer-close').forEach((b) => (b.innerHTML = icon('x')));
}

// ------------------------------------------------------------------ статус і банер збору
async function refreshStatus() {
  let s;
  try {
    s = await api.get('/api/status');
  } catch {
    document.getElementById('side-status').innerHTML = `<div class="status-card"><div class="row"><span class="dot off"></span>Програма не відповідає</div></div>`;
    return;
  }
  state.status = s;
  const cj = s.collect_job;
  const running = cj && (cj.status === 'running' || cj.status === 'queued');
  const last = s.db.last_success;
  const ai = s.ai;
  const aiName = ai.up ? (ai.custom_exists ? `${ai.custom} (${ai.base || '—'})` : ai.active || 'немає моделі') : 'не запущено';
  const theme = document.documentElement.dataset.theme || (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
  document.getElementById('side-status').innerHTML = `
    <div class="status-card">
      <div class="row"><span class="dot ${running ? 'busy' : last ? 'on' : ''}"></span>
        <span>${running ? 'Оновлюю дані…' : `База: <b class="num">${full(s.db.videos)}</b> відео`}</span></div>
      <div class="row muted">${last ? `оновлено ${ago(last.finished_at)}` : 'ще не оновлювалась'}</div>
      <div class="row" style="margin-top:8px"><button class="btn btn-sm" id="side-refresh" ${running ? 'disabled' : ''}>${icon('refresh')}Оновити</button></div>
    </div>
    <div class="status-card">
      <div class="row"><span class="dot ${ai.up && ai.active ? 'on' : 'off'}"></span><span>AI: ${esc(aiName)}</span></div>
      ${!ai.up ? '<div class="row" style="margin-top:8px"><button class="btn btn-sm" id="side-ai-start">Запустити Ollama</button></div>' : ''}
    </div>
    <button class="btn btn-ghost btn-sm" id="theme-btn" style="justify-content:flex-start">${icon(theme === 'dark' ? 'sun' : 'moon')}${theme === 'dark' ? 'Світла тема' : 'Темна тема'}</button>`;
  document.getElementById('side-refresh').onclick = startCollect;
  const st = document.getElementById('side-ai-start');
  if (st) st.onclick = async () => {
    st.disabled = true; st.textContent = 'Запускаю…';
    const r = await api.post('/api/ai/start').catch(() => ({ up: false }));
    ui.toast(r.up ? 'Ollama запущена' : 'Не вдалося запустити Ollama — відкрий її вручну', !r.up);
    refreshStatus();
  };
  document.getElementById('theme-btn').onclick = () => {
    const next = theme === 'dark' ? 'light' : 'dark';
    document.documentElement.dataset.theme = next;
    try { localStorage.setItem('ms-theme', next); } catch { /* ignore */ }
    refreshStatus();
  };

  const banner = document.getElementById('collect-banner');
  if (running) {
    banner.innerHTML = `<div class="banner"><span class="spinner"></span><b>Оновлюю дані з YouTube</b><span class="muted clamp1" style="flex:1">${esc(cj.stage || '')}</span>
      <div class="progress"><span style="width:${cj.progress}%"></span></div><span class="num">${Math.round(cj.progress)}%</span></div>`;
  } else banner.innerHTML = '';

  const prev = state.lastCollectStatus;
  if (cj) {
    if (prev === 'running' && cj.status === 'done') {
      ui.toast('Дані оновлено ✔');
      if (state.page && state.page.refresh) state.page.refresh();
    } else if (prev === 'running' && cj.status === 'error') {
      ui.toast(`Оновлення не вдалося: ${cj.error || ''}`, true, 8000);
    }
    state.lastCollectStatus = cj.status;
  }
}

export async function startCollect(depth) {
  try {
    await api.post('/api/collect', typeof depth === 'string' ? { depth } : {});
    ui.toast('Почав оновлення даних. Можна продовжувати працювати.');
    state.lastCollectStatus = 'running';
    refreshStatus();
  } catch (e) {
    ui.toast(e.message, true);
  }
}

// ------------------------------------------------------------------ деталі відео
export async function openVideo(id) {
  ui.openDrawer(ui.loading());
  let v;
  try {
    v = await api.get(`/api/videos/${encodeURIComponent(id)}`);
  } catch {
    ui.openDrawer(`
      <h2>Відео ще немає в базі</h2>
      <p class="ink-2">Можна відкрити його на YouTube або зробити детальний аналіз.</p>
      <div class="row-wrap"><a class="btn" href="https://www.youtube.com/watch?v=${esc(id)}" target="_blank" rel="noopener">${icon('ext')}YouTube</a>
      <button class="btn btn-primary" data-analyze-url="https://www.youtube.com/watch?v=${esc(id)}">${icon('scan')}Детальний аналіз</button></div>`);
    return;
  }
  const pts = (v.snapshots || []).filter((s) => s.views != null).map((s) => [s.ts, s.views]);
  const music = v.music || {};
  ui.openDrawer(`
    <div class="thumb" style="border-radius:12px"><img src="https://i.ytimg.com/vi/${esc(v.id)}/hqdefault.jpg" alt="" referrerpolicy="no-referrer">${v.duration ? `<span class="dur">${dur(v.duration)}</span>` : ''}</div>
    <h2>${esc(v.title)}</h2>
    <div class="row-wrap" style="margin-bottom:12px">
      <a href="#" data-channel="${esc(v.channel_id)}" class="link"><b>${esc(v.channel_title || '')}</b></a>
      <span class="muted">${v.channel_subs != null ? num(v.channel_subs) + ' підписників' : ''}</span>
      ${ui.catBadge(v.primary_cat)} ${ui.langBadge(v.language)} ${ui.shortBadge(v.is_short)}
    </div>
    <div class="row-wrap" style="margin-bottom:16px">
      <a class="btn" href="${esc(v.url)}" target="_blank" rel="noopener">${icon('ext')}Відкрити на YouTube</a>
      <button class="btn btn-primary" data-analyze-url="${esc(v.url)}">${icon('scan')}Детальний аналіз з AI</button>
    </div>
    <div class="kv">
      <div><span>Перегляди</span><b class="num">${full(v.views)}</b></div>
      <div><span>Лайки</span><b class="num">${full(v.likes)}</b></div>
      <div><span>Коментарі</span><b class="num">${full(v.comments)}</b></div>
      <div><span>Залученість</span><b>${pct(v.engagement, 2)}</b><small> (лайки+коменти)/перегляди</small></div>
      <div><span>Швидкість</span><b>${perHour(v.velocity)}</b><small> в середньому</small></div>
      ${v.current_velocity != null ? `<div><span>Зараз</span><b>${perHour(v.current_velocity)}</b><small> за останні оновлення</small></div>` : ''}
      <div><span>До підписників</span><b>${ratio(v.viral)}</b></div>
      <div><span>Опубліковано</span><b style="font-size:14px">${ui.date(v.published_at)}</b><small> ${ago(v.published_at)}</small></div>
      ${v.niche_percentile != null ? `<div><span>У ніші за місяць</span><b>краще ${pct(v.niche_percentile, 0)}</b><small> з ${v.niche_count} відео</small></div>` : ''}
    </div>
    <h3 style="margin:20px 0 8px;font-size:14px">Ріст переглядів</h3>
    ${ui.lineChart(pts, { height: 170, label: 'перегляди' })}
    ${v.tags && v.tags.length ? `<h3 style="margin:18px 0 8px;font-size:14px">Теги</h3><div class="row-wrap">${v.tags.slice(0, 30).map((t) => `<span class="badge">${esc(t)}</span>`).join('')}</div>` : ''}
    ${music.tracks && music.tracks.length ? `<h3 style="margin:18px 0 8px;font-size:14px">Музика у відео</h3><div class="row-wrap">${music.tracks.map((t) => `<span class="badge">🎵 ${esc(t)}</span>`).join('')}</div>` : ''}
    ${v.description ? `<h3 style="margin:18px 0 8px;font-size:14px">Опис</h3><div class="note-box" style="white-space:pre-wrap;max-height:260px;overflow:auto">${esc(v.description)}</div>` : ''}
    ${!v.enriched ? '<p class="note" style="margin-top:12px">Лайки й теги зʼявляться після наступного дозбору деталей.</p>' : ''}
  `);
}

export async function openChannel(id) {
  if (!id) return;
  ui.openDrawer(ui.loading());
  let c;
  try {
    c = await api.get(`/api/channels/${encodeURIComponent(id)}`);
  } catch (e) {
    ui.openDrawer(ui.empty('Каналу немає в базі', esc(e.message)));
    return;
  }
  const pts = (c.snapshots || []).map((s) => [s.ts, s.subscribers]);
  ui.openDrawer(`
    <div class="row-wrap" style="gap:14px;margin-top:6px">${ui.avatar(c.avatar, c.title, 'lg')}
      <div><h2 style="margin:0">${esc(c.title || '')} ${c.verified ? ui.verified() : ''}</h2>
      <div class="muted">${esc(c.handle || '')}</div></div></div>
    <div class="row-wrap" style="margin:14px 0">
      <a class="btn" href="${esc(c.url)}" target="_blank" rel="noopener">${icon('ext')}YouTube</a>
      <button class="btn btn-primary" data-analyze-url="${esc(c.url)}">${icon('scan')}Аналіз каналу з AI</button>
    </div>
    <div class="kv">
      <div><span>Підписники</span><b class="num">${num(c.subscribers)}</b></div>
      <div><span>Відео в базі</span><b class="num">${c.videos.length}</b></div>
      <div><span>Медіана переглядів</span><b class="num">${num(c.median_views)}</b></div>
    </div>
    <h3 style="margin:20px 0 8px;font-size:14px">Підписники в часі</h3>
    ${ui.lineChart(pts, { height: 150, label: 'підписники' })}
    <h3 style="margin:20px 0 6px;font-size:14px">Відео каналу в базі</h3>
    <div>${c.videos.map((v) => ui.miniVideo(v, `<b>${num(v.views)}</b><small>${ago(v.published_at)}</small>`)).join('') || '<p class="muted">Немає</p>'}</div>
  `);
}

// ------------------------------------------------------------------ глобальні події
function bindGlobal() {
  document.addEventListener('click', (e) => {
    const t = e.target;
    const close = t.closest('[data-close-drawer]');
    if (close) { ui.closeDrawer(); return; }
    const an = t.closest('[data-analyze-url]');
    if (an) { e.preventDefault(); ui.closeDrawer(); go('analyze', { url: an.dataset.analyzeUrl, auto: 1 }); return; }
    const ch = t.closest('[data-channel]');
    if (ch && ch.dataset.channel) { e.preventDefault(); openChannel(ch.dataset.channel); return; }
    const vd = t.closest('[data-video]');
    if (vd && !t.closest('a[href^="http"]')) { e.preventDefault(); openVideo(vd.dataset.video); return; }
    if (t.closest('#menu-btn')) document.getElementById('sidebar').classList.toggle('open');
  });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') ui.closeDrawer();
    if (e.key === 'Enter' && document.activeElement && document.activeElement.dataset && document.activeElement.dataset.video) {
      openVideo(document.activeElement.dataset.video);
    }
  });
  window.addEventListener('hashchange', route);
}

async function boot() {
  renderNav();
  ui.bindTips();
  bindGlobal();
  try {
    state.meta = await api.get('/api/meta');
    ui.setNiche(state.meta.niche);
    const tag = document.querySelector('.brand-text small');
    if (tag && state.meta.niche) tag.textContent = `${state.meta.niche.icon || ''} ${state.meta.niche.name} · аналітика YouTube`.trim();
  } catch {
    state.meta = { categories: [], periods: [], languages: [] };
  }
  await refreshStatus();
  setInterval(refreshStatus, 4000);
  route();
}

boot();
