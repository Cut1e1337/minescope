// AI-асистент: чат з локальною моделлю (Ollama), що знає свіжі дані з бази, і генератор ідей.
import * as api from '../api.js';
import * as ui from '../ui.js';
import { esc, ago, icon } from '../ui.js';

const CHAT_KEY = 'ms-chat';
const IDEAS_KEY = 'ms-ideas';
const SUGGEST = [
  'Що знімати цього тижня, щоб набрати перегляди?',
  'Які ніші зараз найкращі для нового україномовного каналу?',
  'Які слова в назвах зараз ростуть і як їх використати?',
  'Придумай 5 назв для відео про хардкор-виживання',
  'Коли краще публікувати Shorts і якої тривалості?',
  'Як покращити утримання в перші 30 секунд?',
];
const S = { ctx: null, tab: 'chat', msgs: [], ctrl: null, ideasJob: null };

function loadJSON(key, def) { try { return JSON.parse(localStorage.getItem(key) || 'null') ?? def; } catch { return def; } }
function saveJSON(key, v) { try { localStorage.setItem(key, JSON.stringify(v)); } catch { /* ignore */ } }

export async function render(ctx) {
  S.ctx = ctx;
  S.msgs = loadJSON(CHAT_KEY, []);
  if (ctx.params.tab === 'ideas') S.tab = 'ideas';
  ctx.el.innerHTML = `<div class="ai-wrap">
    <div class="page-head">
      <div><h1>AI-асистент</h1><p>Локальна модель через Ollama, яка знає свіжі дані з бази: питай про тренди, ідеї, назви, стратегію каналу.</p></div>
      <div class="actions">
        <button class="btn" id="ai-train">${icon('refresh')}Оновити знання моделі</button>
        <button class="btn btn-ghost" id="ai-clear">${icon('trash')}Очистити чат</button>
      </div>
    </div>
    <div id="ai-status"></div>
    <div class="tabs" role="tablist">
      <button data-tab="chat" class="${S.tab === 'chat' ? 'on' : ''}">${icon('spark')}Чат</button>
      <button data-tab="ideas" class="${S.tab === 'ideas' ? 'on' : ''}">${icon('bolt')}Генератор ідей</button>
    </div>
    <div id="ai-chat" class="${S.tab === 'chat' ? '' : 'hidden'}">
      <section class="card chat">
        <div class="chat-log" id="chat-log"></div>
        <div class="sugs" id="chat-sugs">${SUGGEST.map((s) => `<button class="chip" data-sug="${esc(s)}">${esc(s)}</button>`).join('')}</div>
        <form class="chat-input" id="chat-form">
          <textarea class="input" id="chat-text" rows="1" placeholder="Запитай щось про нішу ${esc(ui.nicheName())}… (Enter — надіслати, Shift+Enter — новий рядок)"></textarea>
          <button class="btn btn-primary btn-lg" id="chat-send" type="submit" aria-label="Надіслати">${icon('send')}</button>
        </form>
      </section>
    </div>
    <div id="ai-ideas" class="${S.tab === 'ideas' ? '' : 'hidden'}">
      <section class="card">
        <form id="ideas-form" class="an-form">
          <input class="input input-lg" id="ideas-topic" maxlength="300" placeholder="Тема або ніша: напр. «хорор-карти», «100 днів у модах», «редстоун для новачків»">
          ${ui.seg('ideas-fmt', [{ key: 'long', label: 'Довге відео' }, { key: 'short', label: 'Shorts' }], 'long')}
          <button class="btn btn-primary btn-lg" type="submit" id="ideas-go">${icon('bolt')}Придумати</button>
        </form>
        <p class="note" style="margin:8px 0 0">AI бере реальні назви й цифри з бази для цієї теми і придумує 7 ідей з назвами, превʼю і хуком.</p>
      </section>
      <div id="ideas-out"></div>
    </div>
    <details class="examples section-gap"><summary>Як MineScope «навчає» AI</summary>
      <div class="note-box" style="margin-top:8px">MineScope створює в Ollama власну модель <b>minescope</b> на основі встановленої (наприклад, gemma3:4b).
        У неї вбудовується роль аналітика ніші ${esc(ui.nicheName())} і свіжий конспект бази: топи тижня, ніші, слова, що ростуть, найкраща тривалість і час публікації.
        Після кожного оновлення даних модель перебудовується автоматично (кілька секунд). Під час розмови асистент ще й підтягує з бази відео, що стосуються твого питання.
        Ваги нейромережі при цьому не змінюються, бо справжнє донавчання потребує потужної відеокарти й годин роботи. Для аналітики так навіть краще: знання завжди свіжі.</div>
    </details>
  </div>`;
  bind();
  drawStatus();
  drawChat();
  drawIdeasHistory();
}

function bind() {
  const el = S.ctx.el.querySelector('.ai-wrap');
  el.querySelectorAll('[data-tab]').forEach((b) => {
    b.onclick = () => {
      S.tab = b.dataset.tab;
      el.querySelectorAll('[data-tab]').forEach((x) => x.classList.toggle('on', x === b));
      el.querySelector('#ai-chat').classList.toggle('hidden', S.tab !== 'chat');
      el.querySelector('#ai-ideas').classList.toggle('hidden', S.tab !== 'ideas');
    };
  });
  el.querySelector('#ai-train').onclick = train;
  el.querySelector('#ai-clear').onclick = () => {
    if (S.ctrl) S.ctrl.abort();
    S.msgs = [];
    saveJSON(CHAT_KEY, S.msgs);
    drawChat();
  };
  const ta = el.querySelector('#chat-text');
  ta.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); el.querySelector('#chat-form').requestSubmit(); }
  });
  ta.addEventListener('input', () => { ta.style.height = 'auto'; ta.style.height = `${Math.min(180, ta.scrollHeight + 2)}px`; });
  el.querySelector('#chat-form').onsubmit = (e) => {
    e.preventDefault();
    if (S.ctrl) { S.ctrl.abort(); return; }
    const text = ta.value.trim();
    if (!text) return;
    ta.value = '';
    ta.style.height = '';
    send(text);
  };
  el.querySelector('#chat-sugs').onclick = (e) => {
    const b = e.target.closest('[data-sug]');
    if (b && !S.ctrl) send(b.dataset.sug);
  };
  el.addEventListener('click', (e) => {
    const c = e.target.closest('[data-copy]');
    if (c) ui.copy(c.dataset.copy);
  });
  let ideaFmt = 'long';
  el.querySelector('[data-seg="ideas-fmt"]').onclick = (e) => {
    const b = e.target.closest('button[data-val]');
    if (!b) return;
    ideaFmt = b.dataset.val;
    el.querySelectorAll('[data-seg="ideas-fmt"] button').forEach((x) => x.classList.toggle('on', x === b));
  };
  el.querySelector('#ideas-form').onsubmit = (e) => {
    e.preventDefault();
    const topic = el.querySelector('#ideas-topic').value.trim();
    if (!topic) { ui.toast('Напиши тему для ідей', true); return; }
    runIdeas(topic, ideaFmt);
  };
}

function drawStatus() {
  const box = document.getElementById('ai-status');
  if (!box) return;
  const ai = (S.ctx.state.status && S.ctx.state.status.ai) || {};
  if (!ai.up) {
    box.innerHTML = `<section class="card" style="margin-bottom:14px">${ui.checks([{ level: 'warn', text: 'Ollama не запущена. Без неї AI не працює (усе інше в MineScope працює).' }])}
      <div class="row-wrap" style="margin-top:10px"><button class="btn btn-primary" id="ai-start">Запустити Ollama</button>
      <span class="note">Якщо Ollama не встановлена: <a class="link" href="https://ollama.com/download" target="_blank" rel="noopener">ollama.com/download</a> (безкоштовно).</span></div></section>`;
    box.querySelector('#ai-start').onclick = async (e) => {
      e.target.disabled = true; e.target.textContent = 'Запускаю…';
      const r = await api.post('/api/ai/start').catch(() => ({ up: false }));
      ui.toast(r.up ? 'Ollama запущена' : 'Не вдалося запустити. Відкрий Ollama вручну.', !r.up);
      if (r.up) { S.ctx.state.status.ai = await api.get('/api/status').then((s) => s.ai).catch(() => ai); drawStatus(); }
      else { e.target.disabled = false; e.target.textContent = 'Запустити Ollama'; }
    };
    return;
  }
  if (!ai.active) {
    box.innerHTML = `<section class="card" style="margin-bottom:14px">${ui.checks([{ level: 'warn', text: 'В Ollama немає жодної моделі. Завантаж безкоштовну модель у Налаштуваннях (рекомендую gemma3:4b, близько 3,3 ГБ).' }])}
      <div style="margin-top:10px"><a class="btn btn-primary" href="#/settings">Відкрити налаштування AI</a></div></section>`;
    return;
  }
  box.innerHTML = `<div class="ai-strip">
    <span class="dot on"></span><span>Модель: <b>${esc(ai.active)}</b></span>
    ${ai.custom_exists ? `<span class="muted">на основі ${esc(ai.trained_from || ai.base || '—')}</span>` : '<span class="muted">(своя модель minescope ще не створена — натисни «Оновити знання моделі»)</span>'}
    ${ai.trained_at ? `<span class="muted">· знання оновлено ${ago(ai.trained_at)}</span>` : ''}
    ${ai.vision ? '<span class="badge">бачить картинки</span>' : ''}
  </div>`;
}

async function train() {
  const b = document.getElementById('ai-train');
  if (b) { b.disabled = true; b.innerHTML = `<span class="spinner"></span>Оновлюю…`; }
  try {
    const j = await api.post('/api/ai/train');
    const fin = await api.pollJob(j.id, null, 800);
    if (fin.status === 'done') {
      ui.toast('Модель minescope оновлена свіжими даними ✔');
      const st = await api.get('/api/status').catch(() => null);
      if (st) { S.ctx.state.status = st; drawStatus(); }
    } else ui.toast(`Не вдалося: ${fin.error || fin.status}`, true, 8000);
  } catch (e) {
    ui.toast(e.message, true, 8000);
  } finally {
    const bb = document.getElementById('ai-train');
    if (bb) { bb.disabled = false; bb.innerHTML = `${icon('refresh')}Оновити знання моделі`; }
  }
}

// ------------------------------------------------------------------ чат
function drawChat() {
  const log = document.getElementById('chat-log');
  if (!log) return;
  const sugs = document.getElementById('chat-sugs');
  if (sugs) sugs.classList.toggle('hidden', S.msgs.length > 0);
  if (!S.msgs.length) {
    log.innerHTML = `<div class="empty" style="margin:auto"><div class="big">🤖</div><h3>Привіт! Я MineScope AI</h3>
      <p>Знаю, що зараз набирає перегляди в ніші ${esc(ui.nicheName())}. Обери питання нижче або напиши своє.</p></div>`;
    return;
  }
  log.innerHTML = S.msgs.map((m, i) => msgHtml(m, i)).join('');
  log.scrollTop = log.scrollHeight;
}

function msgHtml(m, i, streaming = false) {
  if (m.role === 'user') return `<div class="msg user">${esc(m.content)}</div>`;
  return `<div class="msg ai" id="msg-${i}"><div class="md">${ui.md(m.content, { cursor: streaming })}</div>
    ${!streaming && m.content ? `<div class="msg-tools"><button class="btn btn-ghost btn-sm" data-copy="${esc(m.content)}">${icon('copy')}Копіювати</button></div>` : ''}</div>`;
}

async function send(text) {
  S.msgs.push({ role: 'user', content: text });
  const ai = { role: 'assistant', content: '' };
  S.msgs.push(ai);
  const idx = S.msgs.length - 1;
  drawChat();
  const log = document.getElementById('chat-log');
  const node = () => document.getElementById(`msg-${idx}`);
  if (node()) node().outerHTML = `<div class="msg ai" id="msg-${idx}"><div class="md"><div class="loading-block" style="padding:4px 0"><span class="spinner"></span>Думаю…</div></div></div>`;
  setSending(true);
  S.ctrl = new AbortController();
  let pending = false;
  const paint = () => {
    pending = false;
    const n = node();
    if (!n) return;
    const nearBottom = log && log.scrollHeight - log.scrollTop - log.clientHeight < 120;
    n.querySelector('.md').innerHTML = ui.md(ai.content, { cursor: true });
    if (log && nearBottom) log.scrollTop = log.scrollHeight;
  };
  try {
    const history = S.msgs.slice(0, -1).slice(-12);
    await api.stream('/api/ai/chat', { messages: history }, (chunk) => {
      ai.content += chunk;
      if (!pending) { pending = true; requestAnimationFrame(paint); }
    }, S.ctrl.signal);
  } catch (e) {
    if (e.name === 'AbortError') ai.content += ai.content ? '\n\n*(зупинено)*' : '*(зупинено)*';
    else ai.content += `${ai.content ? '\n\n' : ''}⚠️ ${e.message}`;
  } finally {
    S.ctrl = null;
    setSending(false);
    if (!ai.content.trim()) ai.content = '⚠️ AI нічого не відповів. Перевір, що Ollama запущена.';
    saveJSON(CHAT_KEY, S.msgs.slice(-40));
    const n = node();
    if (n) n.outerHTML = msgHtml(ai, idx);
    if (log) log.scrollTop = log.scrollHeight;
  }
}

function setSending(on) {
  const b = document.getElementById('chat-send');
  if (!b) return;
  b.innerHTML = on ? icon('stop') : icon('send');
  b.setAttribute('aria-label', on ? 'Зупинити' : 'Надіслати');
  b.classList.toggle('btn-danger', on);
}

// ------------------------------------------------------------------ ідеї
function ideasCard(it, streaming = false) {
  return `<section class="card section-gap ai-card">
    <div class="card-head"><h3>${icon('bolt')}Ідеї: ${esc(it.topic)}<span class="sub">${it.fmt === 'short' ? 'Shorts' : 'довге відео'}${it.ts ? ` · ${ago(it.ts)}` : ''}</span></h3>
      <div class="tools">${!streaming && it.text ? `<button class="btn btn-ghost btn-sm" data-copy="${esc(it.text)}">${icon('copy')}Копіювати</button>` : ''}</div></div>
    <div class="md" ${streaming ? 'id="ideas-live"' : ''}>${it.text ? ui.md(it.text, { cursor: streaming }) : '<div class="loading-block" style="padding:4px 0"><span class="spinner"></span>AI шукає в базі схожі відео й придумує ідеї…</div>'}</div>
  </section>`;
}

function drawIdeasHistory() {
  const out = document.getElementById('ideas-out');
  if (!out) return;
  const list = loadJSON(IDEAS_KEY, []);
  const live = S.ideasJob ? ideasCard(S.ideasJob, true) : '';
  out.innerHTML = live + list.map((it) => ideasCard(it)).join('');
}

async function runIdeas(topic, fmt) {
  if (S.ideasJob) { ui.toast('Зачекай, AI ще пише попередні ідеї', true); return; }
  S.ideasJob = { topic, fmt, text: '' };
  const btn = document.getElementById('ideas-go');
  if (btn) btn.disabled = true;
  drawIdeasHistory();
  try {
    const j = await api.post('/api/ai/ideas', { topic, fmt });
    const fin = await api.pollJob(j.id, (st) => {
      if (st.partial && S.ideasJob) {
        S.ideasJob.text = st.partial;
        const n = document.getElementById('ideas-live');
        if (n) n.innerHTML = ui.md(st.partial, { cursor: true });
      }
    }, 700);
    if (fin.status === 'done' && fin.result) {
      const list = loadJSON(IDEAS_KEY, []);
      list.unshift({ topic, fmt, text: fin.result.markdown, ts: Math.floor(Date.now() / 1000) });
      saveJSON(IDEAS_KEY, list.slice(0, 12));
    } else ui.toast(`AI не зміг: ${fin.error || fin.status}`, true, 8000);
  } catch (e) {
    ui.toast(e.message, true, 8000);
  } finally {
    S.ideasJob = null;
    const b = document.getElementById('ideas-go');
    if (b) b.disabled = false;
    drawIdeasHistory();
  }
}
