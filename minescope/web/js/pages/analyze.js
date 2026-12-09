// Аналіз: відео / Shorts / канал за посиланням або власний відеофайл.
// Прогрес задачі, потоковий AI-розбір, історія аналізів.
import * as api from '../api.js';
import * as ui from '../ui.js';
import { esc, num, full, pct, ratio, ago, dur, icon } from '../ui.js';

const S = { ctx: null, tab: 'link', job: null, last: null, file: null, cur: null, simSort: 'median_views' };
const KIND = { video: 'Відео', channel: 'Канал', file: 'Мій файл' };
const mmss = (t) => `${Math.floor((t || 0) / 60)}:${String(Math.floor((t || 0) % 60)).padStart(2, '0')}`;

export async function render(ctx) {
  S.ctx = ctx;
  const p = ctx.params;
  if (p.tab === 'file') S.tab = 'file';
  if (p.url) S.tab = 'link';
  ctx.el.innerHTML = `<div class="an-wrap">
    <div class="page-head">
      <div><h1>Аналіз відео</h1><p>Розбір будь-якого YouTube-відео чи каналу за посиланням або твого відео з компʼютера ще до публікації.</p></div>
    </div>
    <section class="card">
      <div class="tabs" role="tablist">
        <button data-tab="link" class="${S.tab === 'link' ? 'on' : ''}">${icon('link')}За посиланням</button>
        <button data-tab="file" class="${S.tab === 'file' ? 'on' : ''}">${icon('upload')}Файл з компʼютера</button>
      </div>
      <div id="an-tab-link" class="${S.tab === 'link' ? '' : 'hidden'}">
        <form id="an-link-form" class="an-form">
          <input class="input input-lg" id="an-url" type="text" inputmode="url" autocomplete="off" spellcheck="false"
            placeholder="Посилання на відео, Shorts або канал: https://youtu.be/…, @назва" value="${esc(p.url || '')}">
          <button class="btn btn-primary btn-lg" type="submit">${icon('scan')}Аналізувати</button>
        </form>
        <p class="note" style="margin:8px 0 0">Що буде: статистика відео і каналу, порівняння з нішею, розбір назви та превʼю, субтитри (якщо є) і AI-висновки з порадами.
          Дані займають 20–60 с, для каналу ще ~1–1,5 хв на пошук 50 схожих каналів, AI-розбір ще 1–3 хв.</p>
      </div>
      <div id="an-tab-file" class="${S.tab === 'file' ? '' : 'hidden'}"><div id="an-file-box"></div></div>
    </section>
    <div id="an-job"></div>
    <div id="an-result"></div>
    <section class="card section-gap">
      <div class="card-head"><h3>Історія аналізів<span class="sub">зберігається на цьому компʼютері</span></h3></div>
      <div id="an-history">${ui.loading()}</div>
    </section></div>`;
  bind();
  drawFileBox();
  loadHistory();

  const running = S.job && !S.job.done;
  if (running) {
    updateJob(S.job.last || { title: S.job.title, stage: 'Продовжую…', progress: 0 });
    if (S.job.last && S.job.last.result) drawResult(S.job.last.result, { streaming: true, partial: S.job.last.partial });
  } else if (p.url && p.auto) {
    ctx.setQuery({ url: p.url });
    startLink(p.url);
  } else if (p.id) {
    openAnalysis(p.id);
  } else if (S.last) {
    drawResult(S.last.result);
  }
}

function bind() {
  const el = S.ctx.el.querySelector('.an-wrap');
  el.querySelectorAll('[data-tab]').forEach((b) => {
    b.onclick = () => {
      S.tab = b.dataset.tab;
      el.querySelectorAll('[data-tab]').forEach((x) => x.classList.toggle('on', x === b));
      el.querySelector('#an-tab-link').classList.toggle('hidden', S.tab !== 'link');
      el.querySelector('#an-tab-file').classList.toggle('hidden', S.tab !== 'file');
    };
  });
  el.querySelector('#an-link-form').onsubmit = (e) => {
    e.preventDefault();
    const url = el.querySelector('#an-url').value.trim();
    if (!url) { ui.toast('Встав посилання на відео або канал', true); return; }
    startLink(url);
  };
  el.addEventListener('click', (e) => {
    const ss = e.target.closest('[data-seg="simsort"] [data-val]');
    if (ss && S.cur) {
      S.simSort = ss.dataset.val;
      const box = document.getElementById('an-similar');
      if (box) { box.outerHTML = similarHtml(S.cur, S.simSort); ui.afterRender(document.getElementById('an-similar')); }
      return;
    }
    const c = e.target.closest('[data-copy]');
    if (c) { e.preventDefault(); ui.copy(c.dataset.copy); return; }
    const h = e.target.closest('[data-aid]');
    if (h && !e.target.closest('[data-del-aid]')) { openAnalysis(h.dataset.aid); window.scrollTo({ top: 0, behavior: 'smooth' }); return; }
    const d = e.target.closest('[data-del-aid]');
    if (d) deleteAnalysis(d.dataset.delAid);
  });
}

// ------------------------------------------------------------------ файл
function drawFileBox() {
  const box = document.getElementById('an-file-box');
  if (!box) return;
  if (!S.file) {
    box.innerHTML = `<label class="drop" id="an-drop" tabindex="0">
        <input type="file" id="an-file" accept="video/*,.mkv,.flv,.ts,.m4v,.wmv,.3gp" hidden>
        ${icon('upload')}<div><b>Перетягни відео сюди</b> або натисни, щоб вибрати файл</div>
        <div class="note" style="margin-top:4px">MP4, MOV, MKV, WEBM, AVI… Файл не йде в інтернет: аналіз відбувається на цьому компʼютері.</div>
      </label>
      <p class="note" style="margin:10px 0 0">Що буде: темп монтажу і склейки, гучність і тиша, розпізнавання мови (Whisper), кадри для превʼю,
        AI-оцінка хука і змісту, а також готові назви, опис і теги.</p>`;
    const drop = box.querySelector('#an-drop');
    const inp = box.querySelector('#an-file');
    inp.onchange = () => { if (inp.files[0]) pickFile(inp.files[0]); };
    drop.onkeydown = (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); inp.click(); } };
    drop.ondragover = (e) => { e.preventDefault(); drop.classList.add('over'); };
    drop.ondragleave = () => drop.classList.remove('over');
    drop.ondrop = (e) => {
      e.preventDefault();
      drop.classList.remove('over');
      const f = e.dataTransfer.files && e.dataTransfer.files[0];
      if (f) pickFile(f);
    };
    return;
  }
  const f = S.file;
  box.innerHTML = `
    <div class="file-pill"><span aria-hidden="true">🎬</span><b class="clamp1">${esc(f.name)}</b><span class="muted">${(f.size / 1e6).toFixed(1).replace('.', ',')} МБ</span>
      <button class="btn btn-ghost btn-sm" id="an-file-change">Інший файл</button></div>
    <div class="grid g2" style="margin-top:12px">
      <label class="field"><span>Робоча назва відео <small>(необовʼязково, але так порада буде точнішою)</small></span>
        <input class="input" id="an-title" maxlength="200" placeholder="Напр.: Я ПРОЖИВ 100 ДНІВ НА ОДНОМУ БЛОЦІ" value="${esc(f._title || '')}"></label>
      <label class="field"><span>Про що відео або що перевірити <small>(необовʼязково)</small></span>
        <input class="input" id="an-notes" maxlength="2000" placeholder="Напр.: хардкор-виживання, чи нормальний хук на початку?" value="${esc(f._notes || '')}"></label>
    </div>
    <div class="row-wrap" style="margin-top:12px">
      <button class="btn btn-primary btn-lg" id="an-file-go">${icon('scan')}Аналізувати файл</button>
      <span class="note">Розпізнавання мови займає ~1–3 хв на кожні 10 хв відео (на відеокарті швидше).</span>
    </div>`;
  box.querySelector('#an-file-change').onclick = () => { S.file = null; drawFileBox(); };
  box.querySelector('#an-file-go').onclick = () => {
    f._title = box.querySelector('#an-title').value.trim();
    f._notes = box.querySelector('#an-notes').value.trim();
    startFile(f);
  };
}

function pickFile(f) {
  if (!/\.(mp4|mov|mkv|webm|avi|m4v|flv|wmv|ts|mpg|mpeg|3gp)$/i.test(f.name)) {
    ui.toast('Це не схоже на відеофайл. Підійдуть MP4, MOV, MKV, WEBM, AVI…', true);
    return;
  }
  S.file = f;
  drawFileBox();
}

// ------------------------------------------------------------------ запуск і прогрес
function busy() {
  if (S.job && !S.job.done) { ui.toast('Зачекай, поки завершиться поточний аналіз, або скасуй його', true); return true; }
  return false;
}

async function startLink(url) {
  if (busy()) return;
  clearResult();
  updateJob({ title: 'Аналіз', stage: 'Запускаю…', progress: 1 });
  let j;
  try {
    j = await api.post('/api/analyze/link', { url });
  } catch (e) {
    document.getElementById('an-job').innerHTML = '';
    ui.toast(e.message, true, 7000);
    return;
  }
  S.job = { id: j.id, aid: j.analysis_id, title: j.title, last: j, done: false };
  follow(S.job);
}

async function startFile(f) {
  if (busy()) return;
  clearResult();
  S.job = { id: null, title: 'Аналіз файлу', last: null, done: false, uploading: true };
  const job = S.job;
  updateJob({ title: 'Аналіз файлу', stage: 'Передаю файл у програму… 0%', progress: 0 });
  const fd = new FormData();
  fd.append('file', f, f.name);
  fd.append('title', f._title || '');
  fd.append('notes', f._notes || '');
  let j;
  try {
    j = await api.upload('/api/analyze/file', fd, (p) => updateJob({ title: 'Аналіз файлу', stage: `Передаю файл у програму… ${Math.round(p * 100)}%`, progress: p * 4 }));
  } catch (e) {
    job.done = true;
    document.getElementById('an-job').innerHTML = '';
    ui.toast(e.message, true, 8000);
    return;
  }
  Object.assign(job, { id: j.id, aid: j.analysis_id, title: j.title, last: j, uploading: false });
  follow(job);
}

async function follow(job) {
  let fin;
  try {
    fin = await api.pollJob(job.id, (st) => {
      job.last = st;
      if (S.job !== job) return;
      updateJob(st);
      if (st.result) {
        const res = document.getElementById('an-result');
        if (res && !res.dataset.live) drawResult(st.result, { streaming: true, partial: st.partial });
        else updateStream(st.partial);
      }
    }, 900);
  } catch (e) {
    job.done = true;
    showJobError(e.message);
    return;
  }
  job.done = true;
  const box = document.getElementById('an-job');
  if (box) box.innerHTML = '';
  if (fin.status === 'done') {
    S.last = { aid: job.aid, result: fin.result };
    drawResult(fin.result);
    if (document.getElementById('an-result')) S.ctx.setQuery({ id: job.aid });
    loadHistory();
    ui.toast('Аналіз готовий ✔');
  } else if (fin.status === 'cancelled') {
    ui.toast('Аналіз скасовано');
    clearResult();
  } else {
    showJobError(fin.error || 'Невідома помилка');
  }
}

function updateJob(st) {
  const box = document.getElementById('an-job');
  if (!box) return;
  let card = box.querySelector('.job-card');
  if (!card) {
    box.innerHTML = `<section class="card section-gap job-card">
      <div class="row-wrap" style="justify-content:space-between">
        <div class="row-wrap" style="min-width:0;flex:1"><span class="spinner"></span><b id="jb-title"></b><span class="muted clamp1" id="jb-stage" style="flex:1;min-width:0"></span></div>
        <button class="btn btn-sm" id="jb-cancel">${icon('stop')}Скасувати</button>
      </div>
      <div class="row-wrap" style="margin-top:10px;flex-wrap:nowrap"><div class="progress" style="flex:1"><span id="jb-bar"></span></div><span class="num small" id="jb-pct"></span></div>
      <details class="job-log hidden" id="jb-log"><summary>Журнал</summary><pre></pre></details>
    </section>`;
    card = box.querySelector('.job-card');
    card.querySelector('#jb-cancel').onclick = cancelJob;
  }
  card.querySelector('#jb-title').textContent = st.title || 'Аналіз';
  card.querySelector('#jb-stage').textContent = st.stage || '';
  card.querySelector('#jb-bar').style.width = `${st.progress || 0}%`;
  card.querySelector('#jb-pct').textContent = `${Math.round(st.progress || 0)}%`;
  const lg = card.querySelector('#jb-log');
  if (st.logs && st.logs.length) {
    lg.classList.remove('hidden');
    lg.querySelector('summary').textContent = `Журнал (${st.logs.length})`;
    lg.querySelector('pre').textContent = st.logs.join('\n');
  }
}

async function cancelJob() {
  const job = S.job;
  if (!job || job.done) return;
  if (!job.id) { ui.toast('Файл ще передається — зачекай кілька секунд'); return; }
  const b = document.getElementById('jb-cancel');
  if (b) { b.disabled = true; b.textContent = 'Скасовую…'; }
  try { await api.post(`/api/jobs/${job.id}/cancel`); } catch (e) { ui.toast(e.message, true); }
}

function showJobError(msg) {
  const box = document.getElementById('an-job');
  if (!box) return;
  box.innerHTML = `<section class="card section-gap">${ui.checks([{ level: 'bad', text: `Аналіз не вдався: ${msg}` }])}
    <p class="note" style="margin-top:10px">Якщо YouTube просить «підтвердити, що ви не бот», зачекай кілька хвилин або онови yt-dlp у Налаштуваннях. Перевір також, що відео не приватне.</p></section>`;
}

function clearResult() {
  const r = document.getElementById('an-result');
  if (r) { r.innerHTML = ''; delete r.dataset.live; }
}

// ------------------------------------------------------------------ історія
async function loadHistory() {
  const box = document.getElementById('an-history');
  if (!box) return;
  let list;
  try { list = await api.get('/api/analyses'); } catch (e) { box.innerHTML = `<p class="muted">${esc(e.message)}</p>`; return; }
  if (!list.length) { box.innerHTML = '<p class="muted">Ще немає жодного аналізу. Встав посилання вище, щоб почати.</p>'; return; }
  const cur = S.ctx.params.id || (S.last && S.last.aid);
  box.innerHTML = `<div class="history">${list.map((a) => `
    <div class="hist ${a.id === cur ? 'on' : ''}" data-aid="${esc(a.id)}" tabindex="0">
      ${a.thumb ? `<img src="${esc(a.thumb)}" alt="" loading="lazy" referrerpolicy="no-referrer" class="${a.kind === 'channel' ? 'round' : ''}">` : '<span class="ph"></span>'}
      <div style="min-width:0;flex:1"><div class="t clamp1">${esc(a.title || a.input)}</div><div class="m">${esc(KIND[a.kind] || a.kind)} · ${ago(a.created_at)}</div></div>
      <button class="btn btn-ghost btn-icon btn-sm" data-del-aid="${esc(a.id)}" title="Видалити" aria-label="Видалити аналіз">${icon('trash')}</button>
    </div>`).join('')}</div>`;
}

async function openAnalysis(aid) {
  if (S.job && !S.job.done) { ui.toast('Зараз іде аналіз — історію відкрию після нього', true); return; }
  const res = document.getElementById('an-result');
  if (!res) return;
  res.innerHTML = `<section class="card section-gap">${ui.loading('Відкриваю аналіз…')}</section>`;
  try {
    const a = await api.get(`/api/analyses/${aid}`);
    S.last = { aid, result: a.result };
    S.ctx.setQuery({ id: aid });
    drawResult(a.result);
    document.querySelectorAll('.hist').forEach((h) => h.classList.toggle('on', h.dataset.aid === aid));
  } catch (e) {
    res.innerHTML = `<section class="card section-gap">${ui.empty('Не вдалося відкрити аналіз', esc(e.message), '⚠️')}</section>`;
  }
}

async function deleteAnalysis(aid) {
  if (!confirm('Видалити цей аналіз з історії? Збережені кадри теж будуть видалені.')) return;
  try {
    await api.del(`/api/analyses/${aid}`);
    if (S.last && S.last.aid === aid) { S.last = null; clearResult(); S.ctx.setQuery({}); }
    loadHistory();
  } catch (e) { ui.toast(e.message, true); }
}

// ------------------------------------------------------------------ результат
function drawResult(r, { streaming = false, partial = '' } = {}) {
  const res = document.getElementById('an-result');
  if (!res || !r) return;
  if (streaming) res.dataset.live = '1'; else delete res.dataset.live;
  S.cur = r;
  const html = r.kind === 'channel' ? channelHtml(r, streaming, partial) : r.kind === 'file' ? fileHtml(r, streaming, partial) : videoHtml(r, streaming, partial);
  res.innerHTML = html;
  ui.afterRender(res);
}

function updateStream(partial) {
  const m = document.getElementById('an-ai-md');
  if (m && partial) m.innerHTML = ui.md(partial, { cursor: true });
}

function aiCard(r, streaming, partial, title = 'AI-розбір') {
  let body;
  if (r.ai) body = ui.md(r.ai);
  else if (streaming && partial) body = ui.md(partial, { cursor: true });
  else if (streaming) body = `<div class="loading-block" style="padding:12px 0"><span class="spinner"></span>AI думає… На звичайному ПК відповідь зʼявляється за 20–60 с і пишеться наживо.</div>`;
  else if (r.ai_error) body = `${ui.checks([{ level: 'warn', text: r.ai_error }])}<p class="note" style="margin-top:8px">AI працює через Ollama. Перевір статус у лівій панелі або в <a class="link" href="#/settings">Налаштуваннях</a>.</p>`;
  else body = '<p class="muted">AI-розбору немає.</p>';
  return `<section class="card section-gap ai-card">
    <div class="card-head"><h3>${icon('spark')}${esc(title)}<span class="sub">${streaming ? 'пишеться наживо' : 'локальна модель через Ollama'}</span></h3>
      <div class="tools">${r.ai ? `<button class="btn btn-ghost btn-sm" data-copy="${esc(r.ai)}">${icon('copy')}Копіювати</button>` : ''}</div></div>
    <div class="md" id="an-ai-md">${body}</div>
  </section>`;
}

function scoreBadge(score) {
  if (score == null) return '—';
  const lvl = score >= 70 ? 'good' : score >= 45 ? 'warn' : 'bad';
  const ic = { good: '✓', warn: '!', bad: '✕' }[lvl];
  return `<span class="score ${lvl}"><i aria-hidden="true">${ic}</i>${score}<small>/100</small></span>`;
}

function meter(percentile, labels = ['гірше', 'медіана', 'краще']) {
  return `<div class="meter" role="img" aria-label="Краще за ${Math.round(percentile)}%"><span style="left:calc(${Math.max(0, Math.min(100, percentile))}% - 2px)"></span></div>
    <div class="meter-scale">${labels.map((l) => `<span>${esc(l)}</span>`).join('')}</div>`;
}

function benchCard(bm, extra = '') {
  if (!bm || !bm.count) return `<section class="card"><div class="card-head"><h3>Порівняння з нішею</h3></div><p class="muted">У базі ще мало відео для порівняння. Онови дані на головній.</p></section>`;
  const scope = bm.category ? `${bm.category.icon} ${bm.category.label}` : `усі відео ніші ${ui.nicheName()}`;
  return `<section class="card">
    <div class="card-head"><h3>Порівняння з нішею<span class="sub">${esc(scope)} · ${full(bm.count)} відео за 30 днів</span></h3></div>
    ${extra}
    <div class="kv">
      <div><span>Медіана переглядів</span><b>${num(bm.median_views)}</b></div>
      <div><span>Топ-25% від</span><b>${num(bm.p75_views)}</b></div>
      <div><span>Топ-10% від</span><b>${num(bm.p90_views)}</b></div>
      <div><span>Типова тривалість</span><b>${bm.median_duration ? dur(bm.median_duration) : '—'}</b></div>
      <div><span>Залученість (медіана)</span><b>${bm.median_engagement != null ? pct(bm.median_engagement, 1) : '—'}</b></div>
      <div><span>Довжина назв у топі</span><b>${bm.top_title_len || '—'}</b><small> симв.</small></div>
    </div>
    ${bm.top_tags && bm.top_tags.length ? `<h4 class="mini-h">Часті теги в ніші</h4><div class="row-wrap">${bm.top_tags.slice(0, 12).map((t) => `<span class="badge">${esc(t)}</span>`).join('')}</div>` : ''}
    ${bm.top_titles && bm.top_titles.length ? `<details class="examples"><summary>Топ-назви ніші за місяць</summary><ul>${bm.top_titles.map((t) => `<li>${esc(t.title)} <span class="muted">· ${num(t.views)}</span></li>`).join('')}</ul></details>` : ''}
  </section>`;
}

function titleCard(tr, title) {
  if (!tr) return '';
  const f = tr.features || {};
  return `<section class="card">
    <div class="card-head"><h3>Назва<span class="sub">${f.length ?? (title || '').length} символів</span></h3>${scoreBadge(tr.score)}</div>
    ${title ? `<div class="copyline" style="margin-bottom:10px"><span>${esc(title)}</span><button class="btn btn-ghost btn-icon btn-sm" data-copy="${esc(title)}" aria-label="Копіювати">${icon('copy')}</button></div>` : ''}
    ${ui.checks([...(tr.good || []).map((t) => ({ level: 'good', text: t })), ...(tr.tips || []).map((t) => ({ level: 'warn', text: t }))])}
  </section>`;
}

// ---------- відео за посиланням
function videoHtml(r, streaming, partial) {
  const v = r.video, m = r.metrics || {}, ch = r.channel || {}, th = r.thumbnail || {}, tp = r.transcript;
  const peer = m.peer;
  const recent = (ch.recent || []).filter((x) => x.views != null);
  return `
    <section class="card section-gap">
      <div class="an-head">
        <a class="thumb" href="${esc(v.url)}" target="_blank" rel="noopener" title="Відкрити на YouTube"><img src="${esc(th.url || v.thumb)}" alt="" referrerpolicy="no-referrer">${v.duration ? `<span class="dur">${dur(v.duration)}</span>` : ''}</a>
        <div style="min-width:0">
          <h2>${esc(v.title)}</h2>
          <div class="row-wrap" style="margin-bottom:10px">
            ${ui.avatar(ch.avatar, v.channel_title)}<a href="#" class="link" data-channel="${esc(v.channel_id || '')}"><b>${esc(v.channel_title || '')}</b></a>
            <span class="muted">${ch.subs != null ? num(ch.subs) + ' підписників' : ''}</span>
            ${ui.catBadge(v.primary_cat)} ${ui.shortBadge(v.is_short)} ${ui.langBadge(v.language)}
            ${v.audio_tracks ? `<span class="badge" title="Аудіодоріжки: ${esc(v.audio_tracks.langs.join(', '))}">🌐 дубляж: ${v.audio_tracks.langs.length} мов</span>` : ''}
            <span class="muted">· ${ui.date(v.published_at)} (${ago(v.published_at)})</span>
          </div>
          <div class="kv">
            <div><span>Перегляди</span><b>${full(v.views)}</b></div>
            <div><span>За добу (сер.)</span><b>${num(m.views_per_day)}</b></div>
            <div><span>Лайки</span><b>${num(v.likes)}</b>${m.like_rate != null ? `<small> · ${pct(m.like_rate, 1)}</small>` : ''}</div>
            <div><span>Коментарі</span><b>${num(v.comments)}</b></div>
            <div><span>Залученість</span><b>${m.engagement != null ? pct(m.engagement, 2) : '—'}</b></div>
            <div><span>До підписників</span><b>${ratio(m.views_to_subs)}</b></div>
            <div><span>Від типового відео каналу</span><b>${ratio(m.outlier)}</b>${ch.median_views ? `<small> · медіана ${num(ch.median_views)}</small>` : ''}</div>
            <div><span>Вік</span><b>${m.age_days < 2 ? `${Math.round(m.age_days * 24)} год` : `${Math.round(m.age_days)} дн`}</b></div>
          </div>
          <div class="row-wrap" style="margin-top:12px">
            <a class="btn" href="${esc(v.url)}" target="_blank" rel="noopener">${icon('ext')}YouTube</a>
            ${ch.url ? `<button class="btn" data-analyze-url="${esc(ch.url)}">${icon('users')}Аналіз каналу</button>` : ''}
          </div>
        </div>
      </div>
    </section>

    <section class="card section-gap">
      <div class="card-head"><h3>Швидкі висновки<span class="sub">пораховано з цифр, без AI</span></h3></div>
      ${ui.checks(r.checks) || '<p class="muted">Недостатньо даних для висновків.</p>'}
    </section>

    ${aiCard(r, streaming, partial)}

    <div class="grid g2 section-gap">
      ${benchCard(r.benchmarks, peer ? `<div style="margin-bottom:14px"><div class="row-wrap" style="justify-content:space-between;margin-bottom:6px">
          <span>Краще за <b>${pct(peer.percentile, 0)}</b> відео ${peer.scope === 'niche' ? 'ніші' : esc(ui.nicheName())} схожого віку</span><span class="muted small">з ${full(peer.peers)} відео</span></div>
          ${meter(peer.percentile)}</div>` : '')}
      <section class="card">
        <div class="card-head"><h3>Канал<span class="sub">останні відео: перегляди відносно медіани каналу</span></h3></div>
        <div class="kv" style="margin-bottom:12px">
          <div><span>Підписники</span><b>${num(ch.subs)}</b></div>
          <div><span>Медіана переглядів</span><b>${num(ch.median_views)}</b></div>
          <div><span>Відео на тиждень</span><b>${ch.uploads_per_week != null ? String(ch.uploads_per_week).replace('.', ',') : '—'}</b></div>
        </div>
        ${recent.length ? recent.slice(0, 8).map((x) => ui.miniVideo({ ...x, channel_title: '' },
            `<b class="${x.id === v.id ? 'up-text' : ''}">${ratio(x.ratio)}</b><small>${num(x.views)}</small>`)).join('') : '<p class="muted">Не вдалося отримати інші відео каналу.</p>'}
      </section>
    </div>

    <div class="grid g2 section-gap">
      ${titleCard(r.title_report, v.title)}
      <section class="card">
        <div class="card-head"><h3>Превʼю</h3>${th.metrics ? scoreBadge(th.metrics.score) : ''}</div>
        ${thumbBlock(th)}
      </section>
    </div>

    ${tp ? `<section class="card section-gap">
      <div class="card-head"><h3>Субтитри і мовлення<span class="sub">${esc(tp.kind === 'auto' ? 'автоматичні' : 'авторські')} · ${esc(tp.lang || '')} · ${full(tp.words)} слів · ${tp.wpm} слів/хв</span></h3></div>
      <h4 class="mini-h" style="margin-top:0">Хук: перші 40 секунд</h4>
      <div class="note-box">${esc(tp.hook || '—')}</div>
      ${tp.excerpt ? `<details class="examples"><summary>Фрагменти далі</summary><div class="note-box" style="margin-top:8px">${esc(tp.excerpt)}</div></details>` : ''}
    </section>` : ''}

    <section class="card section-gap">
      <div class="card-head"><h3>Теги та опис<span class="sub">${(v.tags || []).length} тегів${v.chapters ? ` · ${v.chapters} таймкодів` : ''}</span></h3>
        ${(v.tags || []).length ? `<div class="tools"><button class="btn btn-ghost btn-sm" data-copy="${esc((v.tags || []).join(', '))}">${icon('copy')}Копіювати теги</button></div>` : ''}</div>
      ${(v.tags || []).length ? `<div class="row-wrap">${v.tags.map((t) => `<span class="badge">${esc(t)}</span>`).join('')}</div>` : '<p class="muted">Автор не додав тегів.</p>'}
      ${v.music && v.music.tracks && v.music.tracks.length ? `<h4 class="mini-h">Музика з опису</h4><div class="row-wrap">${v.music.tracks.map((t) => `<span class="badge">🎵 ${esc(t)}</span>`).join('')}</div>` : ''}
      ${v.description ? `<details class="examples"><summary>Опис відео</summary><div class="note-box" style="white-space:pre-wrap;margin-top:8px;max-height:320px;overflow:auto">${esc(v.description)}</div></details>` : ''}
    </section>`;
}

function thumbBlock(th) {
  if (!th || !th.url) return '<p class="muted">Превʼю недоступне.</p>';
  const m = th.metrics;
  return `<div class="thumb-row">
      <div class="thumb"><img src="${esc(th.url)}" alt="Превʼю відео" referrerpolicy="no-referrer"></div>
      ${m ? `<div class="kv kv-sm">
        <div><span>Яскравість</span><b>${Math.round(m.brightness)}</b><small>/255</small></div>
        <div><span>Контраст</span><b>${Math.round(m.contrast)}</b></div>
        <div><span>Кольоровість</span><b>${m.colorfulness != null ? Math.round(m.colorfulness) : '—'}</b></div>
        <div><span>Різкість</span><b>${m.sharpness != null ? Math.round(m.sharpness) : '—'}</b></div>
      </div>` : ''}
    </div>
    ${m && m.colors && m.colors.length ? `<div class="row-wrap" style="margin:10px 0"><span class="small muted">Основні кольори:</span><div class="swatches">${m.colors.map((c) => `<i style="background:${esc(c.hex)}" data-tip-v="${esc(c.hex)}" data-tip-l="${esc(pct(c.share, 0) + ' площі')}"></i>`).join('')}</div></div>` : ''}
    ${th.tips ? ui.checks(th.tips.map((t) => ({ level: /в нормі/.test(t) ? 'good' : 'warn', text: t }))) : ''}
    ${th.ai ? `<h4 class="mini-h">Що бачить AI</h4><div class="md">${ui.md(th.ai)}</div>` : ''}`;
}

// ---------- канал
// ---------- схожі канали
const SIM_SORT = [
  { key: 'median_views', label: 'Хто більше залітає' },
  { key: 'similarity', label: 'Найсхожіші' },
  { key: 'hit_share', label: 'Частіше хіти' },
  { key: 'subs', label: 'Підписники' },
];

function similarHtml(r, sortKey = 'median_views') {
  const list = r.similar || [];
  const fm = r.similar_fmt === 'long' ? 'довгих відео' : 'Shorts';
  if (!list.length) {
    if (!('similar' in r)) return '';
    return `<section class="card section-gap"><div class="card-head"><h3>Схожі канали</h3></div>
      <p class="muted">${r.similar_error ? `Не вдалося знайти: ${esc(r.similar_error)}` : 'Схожих каналів не знайшлося. Спробуй ще раз пізніше: база поповнюється з кожним оновленням.'}</p></section>`;
  }
  const items = list.slice().sort((a, b) => (b[sortKey] ?? -1) - (a[sortKey] ?? -1));
  const myMed = (r.similar_fmt === 'long' ? r.long : r.shorts_summary)?.median_views;
  const better = list.filter((x) => x.vs_me != null && x.vs_me > 1).length;
  return `<section class="card section-gap" id="an-similar">
    <div class="card-head"><h3>${list.length} схожих каналів<span class="sub">рейтинг за останніми 30 ${fm} кожного</span></h3></div>
    <p class="note" style="margin:0 0 10px">${myMed ? `Твоя медіана: <b>${num(myMed)}</b> · ` : ''}краще за тебе залітають <b>${better}</b> з ${list.length}<br>
      «Схожість» рахується за словами в назвах і тим, як часто YouTube показує канал поруч із твоїми відео. «Хіти» — частка відео з переглядами від ${myMed ? num(Math.max(2 * myMed, 10000)) : '100 тис'} (вдвічі більше за твою медіану)</p>
    <div class="filters" style="margin-bottom:10px">${ui.seg('simsort', SIM_SORT, sortKey)}</div>
    <div class="tbl-wrap"><table class="tbl ch-tbl">
      <thead><tr>
        <th style="width:34px">#</th><th>Канал</th>
        <th class="r ${sortKey === 'median_views' ? 'sel' : ''}">Медіана</th>
        <th class="r">Від тебе</th>
        <th class="r ${sortKey === 'hit_share' ? 'sel' : ''}">Хіти</th>
        <th class="r ${sortKey === 'similarity' ? 'sel' : ''}">Схожість</th>
        <th class="r ${sortKey === 'subs' ? 'sel' : ''}">Підписники</th>
        <th class="best-col">Найкраще відео</th>
      </tr></thead>
      <tbody>${items.map((c, i) => `
        <tr class="click" data-channel="${esc(c.id)}">
          <td class="muted num">${i + 1}</td>
          <td><div class="chcell">${ui.avatar(c.avatar, c.title)}<div style="min-width:0">
            <div class="nm clamp1">${esc(c.title || '')}</div>
            <div class="small muted clamp1">${(c.common || []).map(esc).join(' · ') || esc(c.handle || '')}</div></div></div></td>
          <td class="r ${sortKey === 'median_views' ? 'sel' : ''}"><b>${num(c.median_views)}</b></td>
          <td class="r">${c.vs_me != null ? `<b class="${c.vs_me >= 1 ? 'up-text' : 'down-text'}">${c.vs_me >= 1 ? '▲' : '▼'} ${ratio(c.vs_me)}</b>` : '—'}</td>
          <td class="r ${sortKey === 'hit_share' ? 'sel' : ''}">${c.hit_share}%</td>
          <td class="r ${sortKey === 'similarity' ? 'sel' : ''}"><div class="sim-bar" title="${c.similarity}%"><span style="width:${Math.max(4, c.similarity)}%"></span></div></td>
          <td class="r ${sortKey === 'subs' ? 'sel' : ''}">${num(c.subs)}</td>
          <td class="best-col">${c.best ? `<div class="bestv" data-video="${esc(c.best.id)}">
              <div class="thumb"><img src="${esc(c.best.thumb)}" alt="" loading="lazy" referrerpolicy="no-referrer"></div>
              <span class="clamp2">${esc(c.best.title)}<br><b class="num">${num(c.best.views)}</b> перегл.</span></div>` : ''}</td>
        </tr>`).join('')}
      </tbody>
    </table></div>
  </section>`;
}

function channelHtml(r, streaming, partial) {
  const c = r.channel, ls = r.long, ss = r.shorts_summary, f = r.fetched || {};
  const vids = (r.videos || []).filter((v) => v.published_at).slice(0, 40).reverse();
  const dec = (x) => (x != null ? String(x).replace('.', ',') : '—');
  const trendTxt = (t) => (t && t.change != null ? `<b class="${t.change >= 1 ? 'up-text' : 'down-text'}">${t.change >= 1 ? '▲' : '▼'} ${ratio(t.change)}</b>` : '<b>—</b>');
  const words = (list, good) => ((list || []).length
    ? `<div class="chips" style="margin-top:6px">${list.map((w) => `<span class="chip ${good ? 'on' : ''}" title="${w.videos} відео · медіана ${num(w.median_views)}">${esc(w.word)} <span class="ct">${ratio(w.ratio)}</span></span>`).join('')}</div>`
    : '<p class="muted small">Замало повторюваних слів.</p>');
  const vlist = (list, up) => (list || []).map((v) => ui.miniVideo({ ...v, channel_title: '' },
    `<b class="${up ? 'up-text' : 'down-text'}">${up ? '▲' : '▼'} ${ratio(v.ratio)}</b><small>${num(v.views)}</small>`)).join('') || '<p class="muted">Немає даних.</p>';
  const blocksChart = (bl, title, sub) => ((bl || []).length >= 3 ? `<div class="section-gap">${ui.chartCard(title, sub, ui.columns(bl.slice().reverse(), {
    label: (b) => (b.date ? new Date(b.date * 1000).toLocaleDateString('uk-UA', { month: 'short', year: '2-digit' }) : `${b.from}–${b.to}`),
    value: (b) => b.median_views,
    tip: (b) => [`${num(b.median_views)} медіана`, `відео №${b.from}–${b.to} від найновіших · найкраще ${num(b.best)}`],
    height: 180,
  }), { head: ['Відео (від нових)', 'Медіана', 'Найкраще'], rows: bl.map((b) => [`${b.from}–${b.to}`, full(b.median_views), full(b.best)]) })}</div>` : '');
  const formatSection = (name, sm, tr, eng, cats, good, bad, outl, under) => (!sm ? '' : `
    <section class="card section-gap">
      <div class="card-head"><h3>${name}<span class="sub">${sm.count} шт. у вибірці</span></h3></div>
      <div class="kv">
        <div><span>Медіана</span><b>${num(sm.median_views)}</b><small> 25–75%: ${num(sm.p25)}–${num(sm.p75)}</small></div>
        <div><span>Хіти (×2 і більше)</span><b>${dec(sm.hit_share)}%</b></div>
        <div><span>Провали (менше 0,3×)</span><b>${dec(sm.dead_share)}%</b></div>
        <div><span>Динаміка</span>${trendTxt(tr)}<small>${tr ? ` останні ${tr.recent_n} проти попередніх` : ''}</small></div>
        ${eng ? `<div><span>Лайки / перегляди</span><b>${dec(eng.like_rate)}%</b><small> коментарі ${dec(eng.comment_rate)}%</small></div>` : ''}
      </div>
      <div class="grid g2" style="margin-top:14px">
        <div><h4 class="mini-h">Слова, що піднімають перегляди</h4>${words(good, true)}</div>
        <div><h4 class="mini-h">Слова, з якими гірше</h4>${words(bad, false)}</div>
      </div>
      ${(cats || []).length > 1 ? `<h4 class="mini-h" style="margin-top:14px">Теми · медіана переглядів</h4>${ui.hbars(cats.slice(0, 10), {
        label: (k) => `<span aria-hidden="true">${esc(k.icon)}</span><span>${esc(k.label)}</span>`, value: (k) => k.median_views,
        tip: (k) => [`${num(k.median_views)} медіана`, `${k.label} · ${k.videos} відео · ${ratio(k.ratio)} від норми`],
      })}` : ''}
      <div class="grid g2" style="margin-top:14px">
        <div><h4 class="mini-h">Що «вистрілило»</h4>${vlist(outl, true)}</div>
        <div><h4 class="mini-h">Найслабші</h4>${vlist(under, false)}</div>
      </div>
    </section>`);
  return `
    <section class="card section-gap">
      <div class="row-wrap" style="gap:16px">
        ${ui.avatar(c.avatar, c.title, 'lg')}
        <div style="min-width:0;flex:1">
          <h2 style="font-size:20px;margin:0">${esc(c.title || '')}</h2>
          <div class="muted">${esc(c.handle || '')} ${c.subs != null ? `· <b class="num" style="color:var(--ink)">${num(c.subs)}</b> підписників` : ''}</div>
        </div>
        <a class="btn" href="${esc(c.url || '#')}" target="_blank" rel="noopener">${icon('ext')}YouTube</a>
      </div>
      <div class="kv" style="margin-top:14px">
        <div><span>Проаналізовано</span><b>${f.long != null ? full(f.long + f.shorts) : '—'}</b><small>${f.long != null ? ` ${f.long} довгих · ${f.shorts} Shorts` : ''}</small></div>
        ${ls ? `<div><span>Медіана (довгі)</span><b>${num(ls.median_views)}</b></div>
          <div><span>Довгих на тиждень</span><b>${dec(ls.uploads_per_week)}</b></div>
          <div><span>Типова тривалість</span><b>${ls.median_duration ? dur(ls.median_duration) : '—'}</b></div>` : ''}
        ${ss ? `<div><span>Медіана Shorts</span><b>${num(ss.median_views)}</b></div>
          <div><span>Shorts на тиждень</span><b>${dec(ss.uploads_per_week)}</b></div>` : ''}
        <div><span>Перегляди / підписники</span><b>${r.views_to_subs != null ? ratio(r.views_to_subs) : '—'}</b><small> типового відео</small></div>
      </div>
      ${f.depth ? `<p class="note" style="margin:10px 0 0">Усі ці відео збережено в базу: канал тепер є в «Каналах» і в статистиці ніші. Глибина — до ${f.depth} відео кожного формату (Налаштування → Аналіз каналу). Точні дати й лайки є для ${f.exact || 0} найсвіжіших.</p>` : ''}
    </section>

    ${similarHtml(r, S.simSort || 'median_views')}

    ${aiCard(r, streaming, partial, 'AI-стратегія для каналу')}

    ${vids.length >= 3 ? `<div class="section-gap">${ui.chartCard('Перегляди останніх відео', 'від старих до нових · помаранчевим хіти ×2 і більше', ui.columns(vids, {
      label: (v) => new Date(v.published_at * 1000).toLocaleDateString('uk-UA', { day: 'numeric', month: 'short' }),
      value: (v) => v.views,
      tip: (v) => [`${num(v.views)} переглядів`, `${v.title} · ${ratio(v.ratio)} від медіани`],
      highlight: (v) => v.ratio >= 2, height: 200,
    }), { head: ['Відео', 'Дата', 'Перегляди', 'Від медіани'], rows: vids.slice().reverse().map((v) => [v.title, ui.date(v.published_at), full(v.views), ratio(v.ratio)]) })}</div>` : ''}

    ${blocksChart(r.blocks, 'Як змінюються перегляди довгих відео', 'медіана кожної групи відео, від старих до нових')}
    ${(r.monthly || []).length >= 3 ? `<div class="section-gap">${ui.chartCard('Довгі відео по місяцях', 'медіана переглядів · для старих відео дати приблизні', ui.columns(r.monthly, {
      label: (m) => m.month.slice(2).replace('-', '.'), value: (m) => m.median_views,
      tip: (m) => [`${num(m.median_views)} медіана`, `${m.month} · ${m.videos} відео · разом ${num(m.views)}`], height: 170,
    }), { head: ['Місяць', 'Відео', 'Медіана', 'Разом'], rows: r.monthly.map((m) => [m.month, m.videos, full(m.median_views), full(m.views)]) })}</div>` : ''}

    ${formatSection('Довгі відео', ls, r.trend, r.engagement, r.categories, r.words_good, r.words_bad, r.outliers, r.underperformers)}

    ${(r.durations || []).length > 1 ? `<section class="card section-gap">
      <div class="card-head"><h3>Тривалість<span class="sub">медіана переглядів довгих відео</span></h3></div>
      ${ui.hbars(r.durations, { label: (d) => esc(d.label), value: (d) => d.median_views, tip: (d) => [`${num(d.median_views)} медіана`, `${d.videos} відео · ${ratio(d.ratio)} від норми`] })}
    </section>` : ''}

    ${blocksChart(r.shorts_blocks, 'Як змінюються перегляди Shorts', 'медіана кожної групи Shorts, від старих до нових')}
    ${formatSection('Shorts', ss, r.shorts_trend, r.shorts_engagement, r.shorts_categories, r.shorts_words_good, r.shorts_words_bad, r.shorts_outliers, r.shorts_underperformers)}

    ${(r.shorts || []).length ? `<section class="card section-gap">
      <div class="card-head"><h3>Останні Shorts<span class="sub">${Math.min(12, r.shorts.length)} найновіших</span></h3></div>
      <div class="vgrid shorts">${r.shorts.slice(0, 12).map((v) => ui.videoCard({ ...v, channel_title: ratio(v.ratio) + ' від медіани' }, { vertical: true })).join('')}</div>
    </section>` : ''}`;
}

// ---------- власний файл
function fileHtml(r, streaming, partial) {
  const f = r.file, p = r.pacing || {}, a = r.audio, t = r.transcript, seo = r.seo;
  const cover = (r.thumb_candidates && r.thumb_candidates[0]) || (r.frames && r.frames[0]);
  const bestT = r.thumb_candidates ? new Set(r.thumb_candidates.map((x) => x.t)) : new Set();
  const tl = p.timeline || [];
  const step = (f.duration || 0) / Math.max(tl.length, 1);
  return `
    <section class="card section-gap">
      <div class="an-head">
        <div class="thumb ${f.vertical ? 'vertical-fit' : ''}">${cover ? `<img src="${esc(cover.url)}" alt="">` : ''}<span class="dur">${dur(f.duration)}</span></div>
        <div style="min-width:0">
          <h2>${esc(r.user_title || f.name)}</h2>
          <div class="row-wrap" style="margin-bottom:10px">${ui.catBadge(r.niche)} ${f.is_short ? '<span class="badge badge-short">Shorts</span>' : '<span class="badge">Довге відео</span>'}
            ${t ? `<span class="badge">Мова: ${esc(t.language_label || t.language)}</span>` : ''}<span class="muted small">${esc(f.name)}</span></div>
          <div class="kv">
            <div><span>Тривалість</span><b>${dur(f.duration)}</b></div>
            <div><span>Роздільність</span><b>${f.width}×${f.height}</b></div>
            <div><span>Кадрів/с</span><b>${f.fps ? Math.round(f.fps) : '—'}</b></div>
            <div><span>Склейок за хвилину</span><b>${p.cuts_per_min != null ? String(p.cuts_per_min).replace('.', ',') : '—'}</b><small> · ${p.cuts} всього</small></div>
            <div><span>Середній план</span><b>${p.avg_shot != null ? String(p.avg_shot).replace('.', ',') + ' с' : '—'}</b></div>
            <div><span>Гучність</span><b>${a && a.lufs != null ? String(a.lufs).replace('.', ',') : '—'}</b><small> LUFS</small></div>
            <div><span>Мовлення</span><b>${t ? t.wpm : '—'}</b><small> слів/хв</small></div>
            <div><span>Розмір</span><b>${f.size_mb != null ? String(f.size_mb).replace('.', ',') : '—'}</b><small> МБ${f.bitrate_kbps ? ` · ${num(f.bitrate_kbps)} кбіт/с` : ''}</small></div>
          </div>
        </div>
      </div>
    </section>

    <section class="card section-gap">
      <div class="card-head"><h3>Технічна перевірка<span class="sub">пораховано з файлу, без AI</span></h3></div>
      ${ui.checks(r.checks)}
    </section>

    ${aiCard(r, streaming, partial)}

    ${seo ? seoCard(seo) : ''}
    ${r.title_report ? `<div class="section-gap">${titleCard(r.title_report, r.user_title)}</div>` : ''}

    <div class="grid g2 section-gap">
      ${ui.chartCard('Темп монтажу', 'склейки по ходу відео', ui.columns(tl.map((n, i) => ({ n, i })), {
        label: (x) => mmss(x.i * step), value: (x) => x.n, fmt: 'full', height: 170,
        tip: (x) => [`${x.n} склейок`, `${mmss(x.i * step)}–${mmss((x.i + 1) * step)}`],
      }), { head: ['Відрізок', 'Склейок'], rows: tl.map((n, i) => [`${mmss(i * step)}–${mmss((i + 1) * step)}`, String(n)]) })}
      <section class="card">
        <div class="card-head"><h3>Звук</h3></div>
        ${a ? `
          <div class="row-wrap" style="justify-content:space-between;margin-bottom:6px"><span>Гучність <b>${String(a.lufs ?? '—').replace('.', ',')} LUFS</b></span><span class="muted small">ціль YouTube ≈ −14</span></div>
          ${lufsMeter(a.lufs)}
          <div class="kv kv-sm" style="margin-top:14px">
            <div><span>Піки</span><b>${a.true_peak != null ? String(a.true_peak).replace('.', ',') : '—'}</b><small> dBTP</small></div>
            <div><span>Динаміка (LRA)</span><b>${a.lra != null ? String(a.lra).replace('.', ',') : '—'}</b><small> LU</small></div>
            <div><span>Тиша</span><b>${a.silence_pct != null ? pct(a.silence_pct, 0) : '—'}</b><small> часу</small></div>
            <div><span>Тиша в перші 10 с</span><b>${String(a.silence_first10 ?? 0).replace('.', ',')}</b><small> с</small></div>
          </div>
          ${(r.silences || []).length ? `<details class="examples"><summary>Паузи довші за 1,2 с (${r.silences.length})</summary><div class="row-wrap" style="margin-top:8px">${r.silences.slice(0, 40).map((s) => `<span class="badge">${mmss(s[0])}–${mmss(s[1])}</span>`).join('')}</div></details>` : ''}`
        : '<p class="muted">У файлі немає звукової доріжки.</p>'}
      </section>
    </div>

    ${(r.hook_frames || []).length ? `<section class="card section-gap">
      <div class="card-head"><h3>Хук: перші секунди<span class="sub">що бачить глядач до того, як вирішить, чи дивитися далі</span></h3></div>
      <div class="frames">${r.hook_frames.map((h) => `<a class="frame" href="${esc(h.url)}" target="_blank" rel="noopener"><img src="${esc(h.url)}" alt="" loading="lazy"><span>${mmss(h.t)}</span></a>`).join('')}</div>
      ${t && t.hook ? `<h4 class="mini-h">Що звучить у перші 40 секунд</h4><div class="note-box">${esc(t.hook)}</div>` : ''}
    </section>` : ''}

    ${(r.frames || []).length ? `<section class="card section-gap">
      <div class="card-head"><h3>Кадри та кандидати на превʼю<span class="sub">рамкою позначені найяскравіші й найчіткіші</span></h3></div>
      <div class="frames">${r.frames.map((fr) => `<a class="frame ${bestT.has(fr.t) ? 'best' : ''}" href="${esc(fr.url)}" target="_blank" rel="noopener"
          data-tip-v="${esc(`${fr.metrics.score}/100`)}" data-tip-l="${esc(`кадр на ${mmss(fr.t)} · яскравість ${Math.round(fr.metrics.brightness)} · кольоровість ${Math.round(fr.metrics.colorfulness ?? 0)}`)}">
          <img src="${esc(fr.url)}" alt="" loading="lazy"><span>${mmss(fr.t)}</span>${bestT.has(fr.t) ? '<em>превʼю</em>' : ''}</a>`).join('')}</div>
      ${r.vision ? `<h4 class="mini-h">Що бачить AI на кадрах</h4><div class="md">${ui.md(r.vision)}</div>` : ''}
    </section>` : ''}

    <div class="section-gap">${benchCard(r.benchmarks)}</div>

    ${t && t.segments && t.segments.length ? `<section class="card section-gap">
      <div class="card-head"><h3>Розшифровка мовлення<span class="sub">${t.partial ? `перші ${String(t.minutes).replace('.', ',')} хв · ` : ''}${full(t.words)} слів</span></h3>
        <div class="tools"><button class="btn btn-ghost btn-sm" data-copy="${esc(t.segments.map((s) => `[${mmss(s.start)}] ${s.text}`).join('\n'))}">${icon('copy')}Копіювати</button></div></div>
      <div class="transcript">${t.segments.map((s) => `<div><span class="ts">${mmss(s.start)}</span>${esc(s.text)}</div>`).join('')}</div>
    </section>` : ''}`;
}

function lufsMeter(l) {
  if (l == null) return '';
  const pos = ((Math.max(-30, Math.min(-6, l)) + 30) / 24) * 100;
  const z0 = ((-16 + 30) / 24) * 100, z1 = ((-12 + 30) / 24) * 100;
  return `<div class="meter"><i class="zone" style="left:${z0}%;width:${z1 - z0}%"></i><span style="left:calc(${pos}% - 2px)"></span></div>
    <div class="meter-scale"><span>−30 тихо</span><span>−14</span><span>−6 гучно</span></div>`;
}

function seoCard(seo) {
  return `<section class="card section-gap">
    <div class="card-head"><h3>${icon('spark')}Готові назви, опис і теги<span class="sub">згенерував AI на основі змісту і топу ніші</span></h3></div>
    ${(seo.titles || []).length ? `<h4 class="mini-h" style="margin-top:0">Варіанти назви</h4><div class="copy-list">${seo.titles.map((t) => `
      <div class="copyline"><span>${esc(t)} <small class="muted">${t.length} симв.</small></span><button class="btn btn-ghost btn-icon btn-sm" data-copy="${esc(t)}" aria-label="Копіювати">${icon('copy')}</button></div>`).join('')}</div>` : ''}
    ${seo.description ? `<h4 class="mini-h">Опис</h4><div class="copyline" style="align-items:flex-start"><span style="white-space:pre-wrap">${esc(seo.description)}</span>
      <button class="btn btn-ghost btn-icon btn-sm" data-copy="${esc(seo.description)}" aria-label="Копіювати">${icon('copy')}</button></div>` : ''}
    ${(seo.tags || []).length ? `<h4 class="mini-h">Теги</h4><div class="row-wrap">${seo.tags.map((t) => `<span class="badge">${esc(t)}</span>`).join('')}
      <button class="btn btn-ghost btn-sm" data-copy="${esc(seo.tags.join(', '))}">${icon('copy')}Копіювати всі</button></div>` : ''}
  </section>`;
}
