// Налаштування: ніша, збір даних, YouTube API (необовʼязково), AI-моделі Ollama, Whisper, системне.
import * as api from '../api.js';
import * as ui from '../ui.js';
import { esc, full, ago, dateTime, icon } from '../ui.js';

const DEPTHS = [
  { key: 'quick', label: 'Швидко', hint: '≈1–3 хв: топ за день/тиждень/місяць за основними запитами.' },
  { key: 'normal', label: 'Звичайно', hint: '≈8–15 хв: ще рік, окремі запити для всіх ніш різними мовами і по 30 останніх відео зі 150 топ-каналів. Рекомендовано.' },
  { key: 'deep', label: 'Глибоко', hint: '≈20–40 хв: більше результатів на запит, «весь час» і 300 топ-каналів. Для повного аналізу ніші.' },
];
const RECOMMENDED = [
  { name: 'qwen3.5:9b', size: '6,6 ГБ', note: 'Рекомендую для 8 ГБ відеопамʼяті: найрозумніша, що влазить у RTX 5060, бачить картинки, довгий контекст.' },
  { name: 'gemma3:4b', size: '3,3 ГБ', note: 'Швидка, добре пише українською, бачить картинки. Для слабших ПК.' },
  { name: 'gemma3:12b', size: '8,1 ГБ', note: 'Розумніша, теж бачить картинки. Потрібно ≥12 ГБ відеопамʼяті або багато ОЗП.' },
  { name: 'llama3.2:3b', size: '2,0 ГБ', note: 'Для слабких ПК. Українською пише гірше.' },
];
const WHISPER = [
  { key: 'tiny', label: 'tiny · найшвидша, неточна' },
  { key: 'base', label: 'base · швидка' },
  { key: 'small', label: 'small · баланс (рекомендовано)' },
  { key: 'medium', label: 'medium · точна, повільніша' },
  { key: 'large-v3', label: 'large-v3 · найточніша, потрібна відеокарта' },
];

const S = { ctx: null, s: null, st: null, pullJob: null };

export async function render(ctx) {
  S.ctx = ctx;
  ctx.el.innerHTML = `<div class="set-wrap">
    <div class="page-head"><div><h1>Налаштування</h1><p>Усе зберігається локально на цьому компʼютері.</p></div></div>
    <div id="set-body">${ui.loading()}</div></div>`;
  await load();
}

export async function refresh() { /* статус оновлюється при відкритті сторінки */ }

async function load() {
  const body = document.getElementById('set-body');
  try {
    [S.s, S.st] = await Promise.all([api.get('/api/settings'), api.get('/api/status')]);
  } catch (e) {
    body.innerHTML = ui.empty('Не вдалося завантажити налаштування', esc(e.message), '⚠️');
    return;
  }
  const runs = await api.get('/api/runs').catch(() => []);
  const s = S.s, st = S.st, ai = st.ai || {};
  const modelOpts = [{ key: '', label: 'Автоматично (найкраща встановлена)' },
    ...(ai.models || []).filter((m) => m.name.split(':')[0] !== (s.custom_model || 'minescope')).map((m) => ({ key: m.name, label: `${m.name}${m.params ? ` · ${m.params}` : ''}` }))];
  const niches = (S.ctx.state.meta && S.ctx.state.meta.niches) || [];
  const cn = s.custom_niche || {};
  const listText = (v) => esc(Array.isArray(v) ? v.join('\n') : (v || ''));
  body.innerHTML = `
    <section class="card">
      <div class="card-head"><h3>Ніша</h3><span class="badge badge-accent">${esc((st.niche || {}).icon || '')} ${esc((st.niche || {}).name || '')}</span></div>
      <p class="ink-2" style="margin-top:0">Про що збирати відео. Від ніші залежать пошукові запити, категорії, фільтр «своїх» відео і знання AI.
        Дані інших ніш лишаються в базі: повернешся — вони знову зʼявляться.</p>
      <div class="niche-grid">${niches.map((n) => `<button type="button" class="niche-btn ${n.key === s.niche ? 'on' : ''}" data-niche="${esc(n.key)}">
        <span class="niche-ic">${esc(n.icon)}</span><span>${esc(n.name)}</span></button>`).join('')}</div>
      <div id="niche-progress"></div>
      <details class="examples" id="custom-niche" ${s.niche === 'custom' ? 'open' : ''}><summary>Своя ніша: будь-яка тема</summary>
        <div class="set-grid" style="margin-top:12px">
          <label class="field"><span>Назва</span><input class="input" id="cn-name" maxlength="60" placeholder="напр.: Шахи" value="${esc(cn.name || '')}"></label>
          <label class="field"><span>Тип категорій</span>${ui.select('cn-categories', [
            { key: 'generic', label: 'Загальні (огляди, гайди, влоги…)' }, { key: 'gaming', label: 'Ігрові (челенджі, PvP, моди…)' },
          ], cn.categories || 'generic')}</label>
          <label class="field"><span>Ключові слова теми <small>(через кому або з нового рядка)</small></span>
            <textarea class="input" rows="3" id="cn-keywords" placeholder="chess, шахи, шахматы, magnus carlsen">${listText(cn.keywords)}</textarea>
            <small>Відео, де є хоч одне з них у назві, тегах чи описі, вважаються «своїми». Обовʼязково.</small></label>
          <label class="field"><span>Пошукові запити</span>
            <textarea class="input" rows="3" id="cn-queries" placeholder="chess&#10;chess openings&#10;шахи українською">${listText(cn.queries)}</textarea>
            <small>Перші 4 шукаються навіть за 24 години. Порожньо — беруться ключові слова.</small></label>
          <label class="field"><span>Хештеги Shorts</span>
            <textarea class="input" rows="2" id="cn-hashtags" placeholder="chess, chesstok, шахи">${listText(cn.hashtags)}</textarea></label>
          <label class="field"><span>Слова-винятки</span>
            <textarea class="input" rows="2" id="cn-exclude" placeholder="напр.: chess.com sponsor">${listText(cn.exclude)}</textarea>
            <small>Відео з ними без ключового слова в назві не рахуються.</small></label>
          <label class="field" style="grid-column:1/-1"><span>Що AI має знати про нішу</span>
            <textarea class="input" rows="2" id="cn-description" maxlength="600" placeholder="дебюти, розбори партій, бліц, шахові головоломки, турніри…">${esc(cn.description || '')}</textarea></label>
        </div>
        <div class="row-wrap" style="margin-top:12px"><button class="btn btn-primary" id="cn-save">Зберегти і перейти на свою нішу</button></div>
      </details>
    </section>

    <section class="card section-gap">
      <div class="card-head"><h3>Дані з YouTube</h3><div class="tools"><button class="btn btn-primary btn-sm" id="set-collect">${icon('refresh')}Оновити зараз</button></div></div>
      <div class="set-grid">
        <div class="field"><span>Глибина збору</span>${ui.seg('collect_depth', DEPTHS, s.collect_depth)}<small id="depth-hint">${esc((DEPTHS.find((d) => d.key === s.collect_depth) || DEPTHS[1]).hint)}</small></div>
        <label class="field"><span>Автооновлення</span>${ui.select('auto_update_hours', [
          { key: '0', label: 'Вимкнено' }, { key: '3', label: 'Кожні 3 години' }, { key: '6', label: 'Кожні 6 годин' }, { key: '12', label: 'Кожні 12 годин' }, { key: '24', label: 'Раз на добу' },
        ], String(s.auto_update_hours ?? 6))}<small>Працює, поки відкрита програма. Часті оновлення дають точнішу «швидкість» і ріст підписників.</small></label>
        <label class="field"><span>Детальних відео за оновлення</span><input class="input" type="number" min="50" max="2000" step="50" data-num="enrich_limit" value="${esc(s.enrich_limit)}">
          <small>Для скількох відео дозбирувати лайки, теги, точну дату й опис. Більше означає точніше, але довше.</small></label>
        <label class="field" style="grid-column:1/-1"><span>Свої пошукові запити <small>(по одному в рядку)</small></span>
          <textarea class="input" rows="3" data-text="extra_queries" placeholder="напр.: свою підтему або імена конкурентів">${esc((s.extra_queries || []).join('\n'))}</textarea>
          <small>Додаються до запитів ніші. Корисно, щоб стежити за своєю підтемою або конкурентами.</small></label>
      </div>
      <h4 class="mini-h">Останні оновлення</h4>
      ${runs.length ? `<div class="tbl-wrap"><table class="tbl" style="min-width:620px"><thead><tr><th>Коли</th><th>Глибина</th><th>Статус</th><th class="r">Записів</th><th class="r">Нових відео</th><th class="r">Тривалість</th><th>Повідомлення</th></tr></thead>
        <tbody>${runs.slice(0, 8).map((r) => `<tr><td>${dateTime(r.started_at)}</td><td>${esc(r.depth || '—')}</td><td>${runStatus(r.status)}</td>
          <td class="r">${full(r.videos)}</td><td class="r">${full(r.new_videos)}</td><td class="r">${r.status === 'interrupted' ? '—' : r.finished_at ? `${Math.max(1, Math.round((r.finished_at - r.started_at) / 60))} хв` : '…'}</td>
          <td class="small muted">${esc(r.message || '')}</td></tr>`).join('')}</tbody></table></div>` : '<p class="muted">Ще не було оновлень.</p>'}
    </section>

    <section class="card section-gap">
      <div class="card-head"><h3>YouTube Data API<span class="sub">необовʼязково</span></h3>${st.api_key ? '<span class="badge badge-up">✓ ключ додано</span>' : '<span class="badge">без ключа</span>'}</div>
      <p class="ink-2" style="margin-top:0">MineScope працює і без ключа: дані беруться через yt-dlp. Безкоштовний ключ (10 000 одиниць на добу) дає точні лайки, коментарі й підписників для більшої кількості відео і пришвидшує оновлення.</p>
      <div class="an-form" style="max-width:720px">
        <input class="input" type="password" id="api-key" autocomplete="off" spellcheck="false" placeholder="${st.api_key ? 'Ключ збережено. Встав новий, щоб замінити' : 'AIza…'}">
        <button class="btn" id="api-check">Перевірити</button><button class="btn btn-primary" id="api-save">Зберегти</button>
        ${st.api_key ? '<button class="btn btn-ghost btn-danger" id="api-remove">Видалити</button>' : ''}
      </div>
      <details class="examples"><summary>Як отримати ключ (5 хвилин, безкоштовно)</summary>
        <ol class="steps"><li>Відкрий <a class="link" href="https://console.cloud.google.com/" target="_blank" rel="noopener">console.cloud.google.com</a> і створи проєкт.</li>
          <li>У «APIs & Services → Library» знайди <b>YouTube Data API v3</b> і натисни Enable.</li>
          <li>У «Credentials» натисни «Create credentials → API key» і скопіюй ключ.</li>
          <li>Встав сюди, натисни «Перевірити», потім «Зберегти». Платіжна картка не потрібна.</li></ol></details>
    </section>

    <section class="card section-gap">
      <div class="card-head"><h3>AI (Ollama)</h3><span class="badge ${ai.up ? 'badge-up' : 'badge-down'}">${ai.up ? `✓ працює${ai.version ? ' · v' + esc(ai.version) : ''}` : '✕ не запущена'}</span></div>
      ${!ai.up ? `<div class="row-wrap" style="margin-bottom:12px"><button class="btn btn-primary" id="ai-start2">Запустити Ollama</button><span class="note">Немає Ollama? Безкоштовно: <a class="link" href="https://ollama.com/download" target="_blank" rel="noopener">ollama.com/download</a></span></div>` : ''}
      <div class="set-grid">
        <label class="field"><span>Базова модель</span>${ui.select('base_model', modelOpts, s.base_model || '')}<small>З неї будується модель «${esc(s.custom_model || 'minescope')}» зі знаннями бази.</small></label>
        <div class="field"><span>Модель зі знаннями бази</span>
          <label class="switch"><input type="checkbox" data-bool="use_custom_model" ${s.use_custom_model ? 'checked' : ''}><span>Використовувати «${esc(s.custom_model || 'minescope')}»</span></label>
          <label class="switch"><input type="checkbox" data-bool="auto_train" ${s.auto_train ? 'checked' : ''}><span>Оновлювати знання після кожного збору</span></label>
          <small>${ai.custom_exists ? `Створена${ai.trained_at ? ' ' + ago(ai.trained_at) : ''} з ${esc(ai.trained_from || '—')}.` : 'Ще не створена.'} <a href="#" class="link" id="ai-train2">Оновити зараз</a></small></div>
        <label class="field"><span>Креативність: <b id="temp-v">${String(s.ai_temperature).replace('.', ',')}</b></span>
          <input type="range" min="0" max="1.2" step="0.1" data-range="ai_temperature" value="${esc(s.ai_temperature)}"><small>Нижче означає точніше й стриманіше, вище означає більше креативу (для ідей і назв).</small></label>
        <label class="field"><span>Памʼять контексту</span>${ui.select('ai_ctx', [
          { key: '4096', label: '4 096 токенів · швидше' }, { key: '8192', label: '8 192 токени' }, { key: '16384', label: '16 384 токени · рекомендовано' }, { key: '32768', label: '32 768 токенів · максимум даних' },
        ], String(s.ai_ctx || 16384))}<small>Скільки даних AI бачить за раз. Більше памʼяті потребує більше відеопамʼяті/ОЗП.</small></label>
        <label class="field"><span>Аналіз каналу: скільки відео брати</span>${ui.select('channel_videos', [
          { key: '120', label: 'до 120 + 120 Shorts · швидко' }, { key: '300', label: 'до 300 + 300 Shorts · рекомендовано' }, { key: '1000', label: 'до 1000 + 1000 Shorts · вся історія' },
        ], String(s.channel_videos || 300))}<small>Усі відео каналу зберігаються в базу. 300 — це ~30 с, 1000 — 1–2 хв.</small></label>
      </div>
      <h4 class="mini-h">Встановлені моделі</h4>
      ${(ai.models || []).length ? `<div class="tbl-wrap"><table class="tbl" style="min-width:600px"><thead><tr><th>Модель</th><th>Розмір</th><th>Параметри</th><th>Вміє</th><th></th></tr></thead><tbody>
        ${ai.models.map((m) => `<tr><td><b>${esc(m.name)}</b>${m.name === ai.active ? ' <span class="badge badge-accent">активна</span>' : ''}</td><td>${m.size ? (m.size / 1e9).toFixed(1).replace('.', ',') + ' ГБ' : '—'}</td>
          <td>${esc(m.params || '—')} ${m.quant ? `<span class="muted small">${esc(m.quant)}</span>` : ''}</td>
          <td class="row-wrap" style="gap:4px">${(m.capabilities || []).map((c) => `<span class="badge">${esc(CAPS[c] || c)}</span>`).join('')}</td><td></td></tr>`).join('')}
      </tbody></table></div>` : `<p class="muted">${ai.up ? 'Моделей ще немає. Завантаж одну нижче.' : 'Запусти Ollama, щоб побачити моделі.'}</p>`}
      <h4 class="mini-h">Завантажити безкоштовну модель</h4>
      <div class="model-list">${RECOMMENDED.map((m) => {
        const have = (ai.models || []).some((x) => x.name === m.name || x.name === `${m.name}:latest`);
        return `<div class="model-row"><div style="min-width:0;flex:1"><b>${esc(m.name)}</b> <span class="muted small">${esc(m.size)}</span><div class="small ink-2">${esc(m.note)}</div></div>
          ${have ? '<span class="badge badge-up">✓ встановлена</span>' : `<button class="btn btn-sm" data-pull="${esc(m.name)}" ${ai.up ? '' : 'disabled'}>${icon('download')}Завантажити</button>`}</div>`;
      }).join('')}
        <form class="model-row" id="pull-form"><input class="input" id="pull-name" placeholder="Інша модель з ollama.com/library, напр. mistral-small3.2" style="flex:1;min-width:0"><button class="btn btn-sm" type="submit" ${ai.up ? '' : 'disabled'}>${icon('download')}Завантажити</button></form>
      </div>
      <div id="pull-progress"></div>
    </section>

    <section class="card section-gap">
      <div class="card-head"><h3>Розпізнавання мови (Whisper)</h3>${st.whisper ? '<span class="badge badge-up">✓ встановлено</span>' : '<span class="badge badge-down">✕ не встановлено</span>'}</div>
      <div class="set-grid">
        <label class="field"><span>Модель розпізнавання</span>${ui.select('whisper_model', WHISPER, s.whisper_model || 'small')}<small>Завантажується автоматично при першому аналізі файлу (75 МБ – 3 ГБ).</small></label>
        <label class="field"><span>Максимум хвилин для розпізнавання</span><input class="input" type="number" min="1" max="180" data-num="transcribe_minutes" value="${esc(s.transcribe_minutes)}">
          <small>Для довгих відео розпізнається тільки початок. Цього достатньо для оцінки хука і стилю.</small></label>
      </div>
    </section>

    <section class="card section-gap">
      <div class="card-head"><h3>Система</h3></div>
      <div class="kv">
        <div><span>MineScope</span><b>${esc(st.version || '—')}</b></div>
        <div><span>yt-dlp</span><b style="font-size:14px">${esc(st.ytdlp || '—')}</b></div>
        <div><span>ffmpeg</span><b style="font-size:14px">${st.ffmpeg ? '✓ знайдено' : '✕ немає'}</b></div>
        <div><span>Відео в базі</span><b>${full(st.db.videos)}</b></div>
        <div><span>Каналів</span><b>${full(st.db.channels)}</b></div>
      </div>
      ${!st.ffmpeg ? `<p class="note" style="margin-top:10px">Без ffmpeg не працює аналіз файлів. Встанови: <a class="link" href="https://www.gyan.dev/ffmpeg/builds/" target="_blank" rel="noopener">gyan.dev/ffmpeg/builds</a> або командою <code>winget install Gyan.FFmpeg</code>.</p>` : ''}
      <div class="row-wrap" style="margin-top:14px">
        <button class="btn" id="sys-ytdlp">${icon('refresh')}Оновити yt-dlp</button>
        <button class="btn btn-ghost btn-danger" id="sys-reset">${icon('trash')}Очистити базу відео</button>
      </div>
      <p class="note" style="margin-top:8px">yt-dlp оновлюється сам раз на 3 дні: YouTube часто щось змінює, і свіжа версія це виправляє. Очищення бази не чіпає історію аналізів і налаштування.</p>
    </section>`;
  bind(body);
}

const CAPS = { completion: 'текст', vision: 'зір', tools: 'інструменти', thinking: 'міркування', embedding: 'ембединги', insert: 'вставка' };

function runStatus(s) {
  if (s === 'done') return '<span class="badge badge-up">✓ готово</span>';
  if (s === 'error') return '<span class="badge badge-down">✕ помилка</span>';
  if (s === 'cancelled') return '<span class="badge">скасовано</span>';
  if (s === 'interrupted') return '<span class="badge">⏸ перервано</span>';
  return '<span class="badge badge-new">… триває</span>';
}

async function save(patch, quiet = false) {
  try {
    S.s = await api.post('/api/settings', patch);
    if (!quiet) ui.toast('Збережено');
  } catch (e) {
    ui.toast(e.message, true);
  }
}

async function setNiche(patch) {
  const box = document.getElementById('niche-progress');
  try {
    await api.post('/api/settings', patch);
    const st = await api.get('/api/status');
    const j = st.niche_job;
    if (j && (j.status === 'running' || j.status === 'queued')) {
      const draw = (x) => { if (box) box.innerHTML = `<div class="job-card" style="margin-top:12px"><div class="row-wrap"><span class="spinner"></span><b>${esc(x.title || 'Зміна ніші')}</b><span class="muted small">${esc(x.stage || '')}</span></div>
        <div class="progress" style="margin-top:8px"><span style="width:${x.progress || 0}%"></span></div></div>`; };
      const fin = await api.pollJob(j.id, draw, 800);
      if (fin.status !== 'done') { ui.toast(`Не вдалося змінити нішу: ${fin.error || fin.status}`, true, 8000); return; }
      const r = fin.result || {};
      ui.toast(`Нішу змінено ✔ У базі вже є ${full(r.kept || 0)} відео цієї ніші${(r.kept || 0) < 1500 ? ', запускаю збір нових' : ''}.`, false, 7000);
    } else ui.toast('Нішу змінено ✔');
    // категорії, назви і фільтри залежать від ніші — простіше перезавантажити інтерфейс
    setTimeout(() => location.reload(), 900);
  } catch (e) { ui.toast(e.message, true); }
}

function bind(body) {
  body.querySelectorAll('[data-niche]').forEach((b) => (b.onclick = () => {
    if (b.dataset.niche === S.s.niche) return;
    if (b.dataset.niche === 'custom' && !((S.s.custom_niche || {}).keywords || []).length) {
      const d = body.querySelector('#custom-niche'); d.open = true; d.scrollIntoView({ behavior: 'smooth', block: 'center' });
      ui.toast('Спершу опиши свою нішу: хоча б ключові слова');
      return;
    }
    body.querySelectorAll('[data-niche]').forEach((x) => x.classList.toggle('on', x === b));
    setNiche({ niche: b.dataset.niche });
  }));
  body.querySelector('#cn-save').onclick = () => {
    const val = (id) => body.querySelector(id).value;
    const split = (id) => val(id).split(/[\n,]+/).map((x) => x.trim()).filter(Boolean);
    const custom = { name: val('#cn-name').trim(), keywords: split('#cn-keywords'), queries: split('#cn-queries'),
      hashtags: split('#cn-hashtags'), exclude: split('#cn-exclude'), description: val('#cn-description').trim(),
      categories: body.querySelector('[data-sel="cn-categories"]').value };
    if (!custom.keywords.length) { ui.toast('Додай хоча б одне ключове слово', true); return; }
    setNiche({ custom_niche: custom, niche: 'custom' });
  };
  body.querySelectorAll('[data-seg="collect_depth"]').forEach((g) => g.addEventListener('click', (e) => {
    const b = e.target.closest('button[data-val]');
    if (!b) return;
    g.querySelectorAll('button').forEach((x) => x.classList.toggle('on', x === b));
    body.querySelector('#depth-hint').textContent = (DEPTHS.find((d) => d.key === b.dataset.val) || {}).hint || '';
    save({ collect_depth: b.dataset.val });
  }));
  body.querySelectorAll('select[data-sel]').forEach((sel) => sel.addEventListener('change', () => {
    const k = sel.dataset.sel;
    if (k.startsWith('cn-')) return; // поле форми своєї ніші — зберігається кнопкою
    const v = ['auto_update_hours', 'ai_ctx', 'channel_videos'].includes(k) ? Number(sel.value) : sel.value;
    save({ [k]: v });
  }));
  body.querySelectorAll('[data-num]').forEach((inp) => inp.addEventListener('change', () => {
    const v = Number(inp.value);
    if (!Number.isFinite(v) || v <= 0) { ui.toast('Потрібне додатне число', true); return; }
    save({ [inp.dataset.num]: Math.round(v) });
  }));
  body.querySelectorAll('[data-text]').forEach((inp) => inp.addEventListener('change', () => save({ [inp.dataset.text]: inp.value })));
  body.querySelectorAll('[data-bool]').forEach((inp) => inp.addEventListener('change', () => save({ [inp.dataset.bool]: inp.checked })));
  body.querySelectorAll('[data-range]').forEach((inp) => {
    inp.addEventListener('input', () => { body.querySelector('#temp-v').textContent = inp.value.replace('.', ','); });
    inp.addEventListener('change', () => save({ [inp.dataset.range]: Number(inp.value) }));
  });

  body.querySelector('#set-collect').onclick = async () => {
    try { await api.post('/api/collect', { depth: S.s.collect_depth }); ui.toast('Почав оновлення даних. Прогрес видно вгорі сторінки.'); } catch (e) { ui.toast(e.message, true); }
  };

  const keyInp = body.querySelector('#api-key');
  body.querySelector('#api-check').onclick = async (e) => {
    const key = keyInp.value.trim() || '';
    if (!key && !S.st.api_key) { ui.toast('Спочатку встав ключ', true); return; }
    e.target.disabled = true;
    try {
      const r = await api.post('/api/settings/check-key', { key }); // порожній ключ → сервер перевірить збережений
      ui.toast(r.message || (r.ok ? 'Ключ працює' : 'Ключ не працює'), !r.ok, 7000);
    } catch (err) { ui.toast(err.message, true); }
    e.target.disabled = false;
  };
  body.querySelector('#api-save').onclick = async () => {
    const key = keyInp.value.trim();
    if (!key) { ui.toast('Встав ключ у поле', true); return; }
    await save({ youtube_api_key: key }, true);
    ui.toast('Ключ збережено. Він використається при наступному оновленні.');
    load();
  };
  const rm = body.querySelector('#api-remove');
  if (rm) rm.onclick = async () => { await save({ youtube_api_key: '' }, true); ui.toast('Ключ видалено'); load(); };

  const start = body.querySelector('#ai-start2');
  if (start) start.onclick = async () => {
    start.disabled = true; start.textContent = 'Запускаю…';
    const r = await api.post('/api/ai/start').catch(() => ({ up: false }));
    ui.toast(r.up ? 'Ollama запущена' : 'Не вдалося запустити Ollama. Відкрий її вручну.', !r.up);
    load();
  };
  body.querySelector('#ai-train2').onclick = async (e) => {
    e.preventDefault();
    ui.toast('Оновлюю знання моделі…');
    try {
      const j = await api.post('/api/ai/train');
      const fin = await api.pollJob(j.id, null, 800);
      ui.toast(fin.status === 'done' ? 'Модель оновлена ✔' : `Не вдалося: ${fin.error || fin.status}`, fin.status !== 'done', 7000);
      load();
    } catch (err) { ui.toast(err.message, true); }
  };
  body.querySelectorAll('[data-pull]').forEach((b) => (b.onclick = () => pull(b.dataset.pull)));
  body.querySelector('#pull-form').onsubmit = (e) => {
    e.preventDefault();
    const n = body.querySelector('#pull-name').value.trim();
    if (n) pull(n);
  };
  if (S.pullJob) watchPull(S.pullJob);

  body.querySelector('#sys-ytdlp').onclick = async (e) => {
    e.target.disabled = true;
    try {
      const j = await api.post('/api/system/update-ytdlp');
      ui.toast('Оновлюю yt-dlp…');
      const fin = await api.pollJob(j.id, null, 1500);
      ui.toast(fin.status === 'done' ? (fin.stage || 'yt-dlp оновлено') : `Не вдалося: ${fin.error}`, fin.status !== 'done', 8000);
    } catch (err) { ui.toast(err.message, true); }
    e.target.disabled = false;
  };
  body.querySelector('#sys-reset').onclick = async () => {
    const ans = prompt('Це видалить усі зібрані відео, канали та історію переглядів (аналізи й налаштування лишаться).\nЩоб підтвердити, введи слово RESET:');
    if (ans !== 'RESET') { if (ans !== null) ui.toast('Не підтверджено: нічого не видалено'); return; }
    try { await api.post('/api/system/reset-data', { confirm: 'RESET' }); ui.toast('Базу очищено. Натисни «Оновити», щоб зібрати нові дані.'); load(); } catch (e) { ui.toast(e.message, true); }
  };
}

async function pull(name) {
  if (S.pullJob) { ui.toast('Вже завантажую модель, зачекай', true); return; }
  try {
    const j = await api.post('/api/ai/pull', { model: name });
    S.pullJob = j.id;
    watchPull(j.id);
  } catch (e) { ui.toast(e.message, true); }
}

async function watchPull(id) {
  const draw = (st) => {
    const box = document.getElementById('pull-progress');
    if (!box) return;
    box.innerHTML = `<div class="job-card" style="margin-top:12px"><div class="row-wrap"><span class="spinner"></span><b>${esc(st.title || 'Завантаження')}</b><span class="muted small">${esc(st.stage || '')}</span></div>
      <div class="progress" style="margin-top:8px"><span style="width:${st.progress || 0}%"></span></div></div>`;
  };
  try {
    const fin = await api.pollJob(id, draw, 1000);
    S.pullJob = null;
    const box = document.getElementById('pull-progress');
    if (box) box.innerHTML = '';
    if (fin.status === 'done') { ui.toast('Модель завантажена ✔ Тепер AI готовий до роботи.'); if (document.getElementById('set-body')) load(); }
    else ui.toast(`Не вдалося завантажити: ${fin.error || fin.status}`, true, 9000);
  } catch (e) { S.pullJob = null; ui.toast(e.message, true); }
}

