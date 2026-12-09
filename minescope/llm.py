"""Локальний AI через Ollama: вибір моделі, «навчання» (кастомна модель з даними), чат, аналіз, зір."""
from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import time
from datetime import datetime
from typing import Callable, Iterable

import httpx

from .config import get_settings, save_settings

log = logging.getLogger("minescope.llm")


class AIError(Exception):
    pass


PERSONA_TEMPLATE = """Ти — MineScope AI, досвідчений аналітик і стратег YouTube у ніші {name}. Допомагаєш україномовному автору робити відео, які набирають перегляди.

Правила:
1. Відповідай ТІЛЬКИ українською мовою, навіть якщо дані, назви чи субтитри іншою мовою. Назви відео можна цитувати в оригіналі.
2. Спирайся на реальні дані з бази (нижче і в повідомленнях). Не вигадуй цифр. Якщо даних бракує — чесно скажи.
3. Пиши конкретно і практично: що зробити, як назвати, яка тривалість, коли публікувати. Без води.
4. Форматуй у Markdown: короткі заголовки ###, списки, **жирним** головне. Не пиши довгих вступів.
5. Ти знаєш формати ніші {name}: {expert}.
6. Ти знаєш, що впливає на перегляди: CTR превʼю і назви, утримання перших 30 секунд (хук), темп монтажу, тривалість, регулярність, тренди, Shorts як воронка на канал."""


def persona() -> str:
    """Роль AI для активної ніші."""
    from . import niches
    p = niches.active()
    return PERSONA_TEMPLATE.format(name=p["name"], expert=p.get("expert") or "усі популярні формати")



# ---------------------------------------------------------------- базові виклики

def _url() -> str:
    return (get_settings().get("ollama_url") or "http://127.0.0.1:11434").rstrip("/")


def is_up(timeout: float = 2.0) -> bool:
    try:
        r = httpx.get(f"{_url()}/api/version", timeout=timeout)
        return r.status_code == 200
    except Exception:  # noqa: BLE001
        return False


def version() -> str | None:
    try:
        return httpx.get(f"{_url()}/api/version", timeout=3).json().get("version")
    except Exception:  # noqa: BLE001
        return None


def ensure_running(wait: float = 20.0) -> bool:
    if is_up():
        return True
    exe = shutil.which("ollama")
    if not exe:
        cand = os.path.expandvars(r"%LOCALAPPDATA%\Programs\Ollama\ollama.exe")
        exe = cand if os.path.exists(cand) else None
    if not exe:
        return False
    # Ollama має жити окремо від MineScope: інакше при закритті програми вона падає разом з нею,
    # а наступний запуск знову чекає холодний старт моделі.
    kw = dict(stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, close_fds=True)
    if os.name == "nt":
        no_window, new_group, breakaway = 0x08000000, 0x00000200, 0x01000000
        attempts = [no_window | new_group | breakaway, no_window | new_group]
    else:
        attempts = [0]
        kw["start_new_session"] = True
    for i, flags in enumerate(attempts):
        try:
            subprocess.Popen([exe, "serve"], creationflags=flags, **kw)
            break
        except OSError as e:  # job без права breakaway — пробуємо без нього
            if i == len(attempts) - 1:
                log.warning("cannot start ollama: %s", e)
                return False
    t0 = time.time()
    while time.time() - t0 < wait:
        if is_up(1.0):
            return True
        time.sleep(0.7)
    return False


_models_cache: dict = {"ts": 0.0, "val": None}
_caps_cache: dict[str, list[str]] = {}


def invalidate_models() -> None:
    _models_cache["ts"] = 0.0
    _caps_cache.clear()


def models() -> list[dict]:
    """Список моделей Ollama (кеш на кілька секунд — статус опитується часто)."""
    if _models_cache["val"] is not None and time.time() - _models_cache["ts"] < 5:
        return _models_cache["val"]
    val = _models_uncached()
    _models_cache.update(ts=time.time(), val=val)
    return val


def _models_uncached() -> list[dict]:
    try:
        r = httpx.get(f"{_url()}/api/tags", timeout=5)
        r.raise_for_status()
    except Exception:  # noqa: BLE001
        return []
    out = []
    for m in r.json().get("models", []):
        det = m.get("details") or {}
        out.append({
            "name": m.get("name") or m.get("model"),
            "size": m.get("size"),
            "family": det.get("family"),
            "params": det.get("parameter_size"),
            "quant": det.get("quantization_level"),
            "capabilities": m.get("capabilities") or [],
            "modified": m.get("modified_at"),
        })
    return out


def capabilities(name: str) -> list[str]:
    for m in models():
        if m["name"] == name:
            if m["capabilities"]:
                return m["capabilities"]
            break
    if name in _caps_cache:
        return _caps_cache[name]
    try:
        r = httpx.post(f"{_url()}/api/show", json={"model": name}, timeout=10)
        if r.status_code == 200:
            caps = r.json().get("capabilities") or []
            _caps_cache[name] = caps
            return caps
    except Exception:  # noqa: BLE001
        pass
    return []


def _param_b(p: str | None) -> float:
    try:
        return float((p or "0").upper().replace("B", "").replace("M", "e-3"))
    except ValueError:
        return 0.0


def base_model() -> str | None:
    s = get_settings()
    custom = s.get("custom_model") or "minescope"
    ms = [m for m in models() if m["name"].split(":")[0] != custom and "embed" not in (m["name"] or "")]
    if s.get("base_model") and any(m["name"] == s["base_model"] for m in ms):
        return s["base_model"]
    if not ms:
        return None
    # перевага: вміє бачити картинки, новіше покоління (qwen3.5 / gemma4 > gemma3), більший розмір (але ≤ 14B)
    def gen(m):
        n = (m["name"] or "").lower()
        if n.startswith(("qwen3.5", "qwen3.6", "gemma4")):
            return 2
        return 1 if (m["family"] or "").startswith("gemma") else 0

    def score(m):
        p = _param_b(m["params"])
        return (
            1 if "vision" in m["capabilities"] else 0,
            gen(m),
            p if p <= 14 else 14 - p / 100,
        )
    return max(ms, key=score)["name"]


def custom_exists() -> bool:
    name = (get_settings().get("custom_model") or "minescope")
    return any(m["name"].split(":")[0] == name for m in models())


def active_model() -> str | None:
    s = get_settings()
    name = s.get("custom_model") or "minescope"
    if s.get("use_custom_model", True) and custom_exists():
        return f"{name}:latest"
    return base_model()


def has_vision(model: str | None = None) -> bool:
    model = model or active_model()
    if not model:
        return False
    caps = capabilities(model)
    if caps:
        return "vision" in caps
    return False


def _options(extra: dict | None = None) -> dict:
    s = get_settings()
    o = {"temperature": float(s.get("ai_temperature") or 0.6), "num_ctx": int(s.get("ai_ctx") or 16384)}
    if extra:
        o.update(extra)
    return o


def _last_data_update() -> int:
    from . import db
    return int(db.scalar("SELECT MAX(finished_at) FROM runs WHERE status = 'done'", (), 0) or 0)


def build_system() -> str:
    from . import stats
    # Мітка часу = останнє оновлення даних, а не «зараз»: тоді префікс промпту однаковий між запитами
    # і Ollama перевикористовує вже обчислений контекст (швидше, особливо на CPU).
    upd = _last_data_update()
    stamp = datetime.fromtimestamp(upd).strftime('%d.%m.%Y %H:%M') if upd else datetime.now().strftime('%d.%m.%Y')
    return f"{persona()}\n\nАКТУАЛЬНІ ДАНІ З YOUTUBE (оновлено {stamp}):\n{stats.digest()}"


def _baked_context_fresh(model: str) -> bool:
    """Чи «навчена» модель ще знає актуальні дані: після навчання не було нового збору і дата та сама."""
    s = get_settings()
    if model.split(":")[0] != (s.get("custom_model") or "minescope"):
        return False
    trained = int(s.get("trained_at") or 0)
    if not trained or _last_data_update() > trained:
        return False
    from . import niches
    if (s.get("trained_niche") or "minecraft") != niches.active_key():
        return False  # модель навчена під іншу нішу
    return datetime.fromtimestamp(trained).date() == datetime.now().date()


def _messages(user: str, history: list[dict] | None = None, images: list[str] | None = None, model: str | None = None) -> list[dict]:
    model = model or active_model() or ""
    msgs: list[dict] = []
    if not _baked_context_fresh(model):
        # Системне повідомлення замінює вбудоване в модель — AI бачить свіжі цифри, а не вчорашні
        msgs.append({"role": "system", "content": build_system()})
    for h in history or []:
        if h.get("role") in ("user", "assistant") and h.get("content"):
            msgs.append({"role": h["role"], "content": str(h["content"])[:6000]})
    m = {"role": "user", "content": user}
    if images:
        m["images"] = images
    msgs.append(m)
    return msgs


def chat(user: str, *, history: list[dict] | None = None, images: list[str] | None = None,
         on_token: Callable[[str], None] | None = None, fmt=None, options: dict | None = None,
         model: str | None = None, timeout: float = 900) -> str:
    """Один запит до моделі. Якщо on_token задано — стрімінг."""
    if not ensure_running():
        raise AIError("Ollama не запущена. Відкрий програму Ollama або встанови її з ollama.com.")
    model = model or active_model()
    if not model:
        raise AIError("Немає жодної моделі в Ollama. Завантаж модель у Налаштуваннях (наприклад, qwen3.5:9b).")
    payload = {
        "model": model,
        "messages": _messages(user, history, images, model),
        "stream": on_token is not None,
        "options": _options(options),
        "keep_alive": "20m",
    }
    if fmt is not None:
        payload["format"] = fmt
    if "thinking" in capabilities(model):
        payload["think"] = False
    url = f"{_url()}/api/chat"
    try:
        if on_token is None:
            r = httpx.post(url, json=payload, timeout=timeout)
            if r.status_code != 200:
                raise AIError(_err_text(r))
            return (r.json().get("message") or {}).get("content", "")
        out = []
        with httpx.stream("POST", url, json=payload, timeout=httpx.Timeout(timeout, connect=10)) as r:
            if r.status_code != 200:
                r.read()
                raise AIError(_err_text(r))
            for line in r.iter_lines():
                if not line:
                    continue
                try:
                    d = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if d.get("error"):
                    raise AIError(d["error"])
                piece = (d.get("message") or {}).get("content", "")
                if piece:
                    out.append(piece)
                    on_token(piece)
                if d.get("done"):
                    break
        return "".join(out)
    except httpx.TimeoutException as e:
        raise AIError("AI думає занадто довго (таймаут). Спробуй меншу модель або закрий важкі програми.") from e
    except httpx.HTTPError as e:
        raise AIError(f"Помилка звʼязку з Ollama: {e}") from e


def chat_stream(user: str, history: list[dict] | None = None) -> Iterable[str]:
    """Генератор токенів для чату (для StreamingResponse)."""
    if not ensure_running():
        yield "⚠️ Ollama не запущена. Відкрий програму Ollama і спробуй ще раз."
        return
    model = active_model()
    if not model:
        yield "⚠️ Немає жодної моделі в Ollama. Завантаж модель у Налаштуваннях."
        return
    payload = {
        "model": model,
        "messages": _messages(user, history, None, model),
        "stream": True,
        "options": _options(),
        "keep_alive": "20m",
    }
    if "thinking" in capabilities(model):
        payload["think"] = False
    try:
        with httpx.stream("POST", f"{_url()}/api/chat", json=payload, timeout=httpx.Timeout(900, connect=10)) as r:
            if r.status_code != 200:
                r.read()
                yield f"⚠️ {_err_text(r)}"
                return
            for line in r.iter_lines():
                if not line:
                    continue
                try:
                    d = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if d.get("error"):
                    yield f"\n⚠️ {d['error']}"
                    return
                piece = (d.get("message") or {}).get("content", "")
                if piece:
                    yield piece
                if d.get("done"):
                    return
    except httpx.HTTPError as e:
        yield f"\n⚠️ Помилка звʼязку з Ollama: {e}"


def chat_json(user: str, schema: dict, images: list[str] | None = None, options: dict | None = None) -> dict | None:
    txt = chat(user, images=images, fmt=schema, options={"temperature": 0.5, **(options or {})})
    try:
        return json.loads(txt)
    except json.JSONDecodeError:
        a, b = txt.find("{"), txt.rfind("}")
        if a >= 0 and b > a:
            try:
                return json.loads(txt[a:b + 1])
            except json.JSONDecodeError:
                return None
    return None


def _err_text(r: httpx.Response) -> str:
    try:
        return r.json().get("error") or r.text[:300]
    except Exception:  # noqa: BLE001
        return r.text[:300] or f"HTTP {r.status_code}"


# ---------------------------------------------------------------- «навчання»

def train_model(job=None) -> dict:
    """Створює/оновлює модель `minescope` у Ollama: персона аналітика + свіжий дайджест даних + параметри.

    Ваги моделі не змінюються (це не fine-tuning) — модель «знає» актуальні тренди через вбудований системний промпт.
    """
    if not ensure_running():
        raise AIError("Ollama не запущена.")
    s = get_settings()
    base = base_model()
    if not base:
        raise AIError("Немає базової моделі в Ollama. Завантаж, наприклад, qwen3.5:9b.")
    name = s.get("custom_model") or "minescope"
    if job:
        job.update(20, f"Збираю знання з бази для {name}…")
    system = build_system()
    params = {"temperature": float(s.get("ai_temperature") or 0.6), "num_ctx": int(s.get("ai_ctx") or 16384),
              "top_p": 0.9, "repeat_penalty": 1.1}
    if job:
        job.update(50, f"Створюю модель {name} на основі {base}…")
    payload = {"model": name, "from": base, "system": system, "parameters": params, "stream": False}
    r = httpx.post(f"{_url()}/api/create", json=payload, timeout=600)
    if r.status_code != 200:
        # старі версії Ollama: Modelfile
        modelfile = f'FROM {base}\nSYSTEM """{system}"""\n' + "".join(f"PARAMETER {k} {v}\n" for k, v in params.items())
        r = httpx.post(f"{_url()}/api/create", json={"name": name, "modelfile": modelfile, "stream": False}, timeout=600)
        if r.status_code != 200:
            raise AIError(f"Не вдалося створити модель: {_err_text(r)}")
    from . import niches
    save_settings({"trained_at": int(time.time()), "trained_from": base, "trained_niche": niches.active_key()})
    invalidate_models()
    if job:
        job.update(100, "Модель готова", f"Модель {name} створена з {base}, дайджест {len(system)} символів")
    return {"model": name, "base": base, "system_chars": len(system)}


def pull_model(job, name: str) -> dict:
    if not ensure_running():
        raise AIError("Ollama не запущена.")
    job.update(1, f"Завантажую {name}…")
    with httpx.stream("POST", f"{_url()}/api/pull", json={"model": name, "stream": True}, timeout=httpx.Timeout(None, connect=10)) as r:
        if r.status_code != 200:
            r.read()
            raise AIError(_err_text(r))
        for line in r.iter_lines():
            if not line:
                continue
            try:
                d = json.loads(line)
            except json.JSONDecodeError:
                continue
            if d.get("error"):
                raise AIError(d["error"])
            st = d.get("status", "")
            if d.get("total"):
                pct = 100.0 * (d.get("completed") or 0) / d["total"]
                job.update(min(99, pct), f"{st} · {pct:.0f}%  ({(d.get('completed') or 0) / 1e9:.2f} / {d['total'] / 1e9:.2f} ГБ)")
            else:
                job.update(stage=st or "…")
            if st == "success":
                break
    invalidate_models()
    job.update(100, "Модель завантажена", f"{name} готова")
    return {"model": name}


def delete_model(name: str) -> None:
    r = httpx.request("DELETE", f"{_url()}/api/delete", json={"model": name}, timeout=30)
    invalidate_models()
    if r.status_code not in (200, 404):
        raise AIError(_err_text(r))


def status() -> dict:
    up = is_up()
    s = get_settings()
    ms = models() if up else []
    act = active_model() if up else None
    return {
        "up": up,
        "version": version() if up else None,
        "models": ms,
        "active": act,
        "base": base_model() if up else None,
        "custom": s.get("custom_model") or "minescope",
        "custom_exists": any(m["name"].split(":")[0] == (s.get("custom_model") or "minescope") for m in ms),
        "vision": ("vision" in capabilities(act)) if (up and act) else False,
        "trained_at": s.get("trained_at"),
        "trained_from": s.get("trained_from"),
    }
