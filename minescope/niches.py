"""Профілі ніш: про що збирати відео, як відрізняти «свої» відео від чужих і що знає AI.

MineScope спершу був зроблений під Minecraft. Тепер тема — це профіль: пошукові запити,
хештеги Shorts, слова-ознаки теми, ніші (категорії) і короткий опис для AI.
Активний профіль обирається в налаштуваннях (`niche`).
"""
from __future__ import annotations

import re
from typing import Any

# ---------------------------------------------------------------- Minecraft (профіль за замовчуванням)

MINECRAFT: dict[str, Any] = {
    "key": "minecraft",
    "name": "Minecraft",
    "icon": "⛏️",
    "group": "gaming",
    "categories": "minecraft",   # набір категорій з classify.CATEGORY_SETS
    # явна ознака теми в назві, тегах, описі чи назві каналу
    "match": r"mine?craft|майнкрафт|маинкрафт|mcpe|\bmcbe\b|\bмайн[аеуі]?\b",
    # слова, які разом (2+) натякають на тему без її назви
    "vocab": [
        r"creeper|крипер|кріпер", r"ender\s?man|эндермен|ендермен|эндермэн", r"herobrine|херобрин|хиробрин|хіробрін",
        r"\bnether\b|незер|нижн(ий|ем|ього) мир", r"overworld", r"ender\s?dragon|эндер[\s-]?дракон|ендер[\s-]?дракон|дракон[а-яі]* (края|енду)",
        r"villager|\bжител[ьяиейю]|селян", r"pillager|разбойник", r"\bwarden\b|\bварден", r"\bwither\b|\bвизер|\bвізер", r"netherite|незерит",
        r"redstone|редстоун|редстон", r"sky\s?block|скайблок|скай блок", r"bed\s?wars|бед\s?варс", r"hypixel|хайпиксель|хайпіксель",
        r"sky\s?wars|скай\s?варс", r"one\s?block|\b1\s?block\b|одн(ом|ому|им) блок|один блок", r"one\s?chunk|\bчанк|\bchunk\b",
        r"lucky\s?block|лаки\s?блок", r"\bsmp\b|\bсмп\b", r"manhunt|мэнхант|менхант|мен хант", r"\bsteve\b|\bстив\b|\bстів\b",
        r"elytra|элитр|елітр", r"shulker|шалкер", r"\btotem\b|тотем", r"\bgolem\b|голем", r"obsidian|обсидиан|обсидіан",
        r"\bseed\b|\bсид\b", r"\bbiome|биом|біом", r"texture\s?pack|resource\s?pack|ресурс\s?пак|datapack|датапак|modpack|модпак|shaders?\b|шейдер",
        r"technoblade|техноблейд|\bgrian\b|mumbo|jj\s*(and|и|і|&)\s*mikey|джей\s?джей|\bmaizen\b|компот|фиксплей|\bfixplay|\bаид\b|\bpwgood\b|пвгуд",
        r"\bdream\b.*(manhunt|speedrun|smp)|(manhunt|speedrun|smp).*\bdream\b", r"\bнуб\b.*\bпро\b|\bnoob\b.*\bpro\b|\bnoob vs pro\b",
        r"алмаз|\bdiamonds?\b", r"\bmobs?\b|\bмоб(ы|ів|ов|и)?\b", r"\bcraft(ing)?\b|крафт", r"hardcore|хардкор",
    ],
    # явно інша тема: такі відео не рахуємо, навіть якщо їх підмішав пошук
    "exclude": (
        r"roblox|роблокс|fortnite|фортнайт|among\s?us|амонг\s?ас|geometry\s?dash|brawl\s?stars|бравл|standoff|стандофф|pubg|пабг"
        r"|\bgta\b|\bгта\b|free\s?fire|фри\s?фаер|poppy\s?playtime|поппи плейтайм|sprunki|спрунки|toca\s?boca|тока\s?бока"
        r"|digital\s?circus|цифров(ой|ий) цирк|nursery|детские песни|дитячі пісні|cocomelon|in\s+real\s+life|в реальной жизни"
        r"|в реальному житті|\birl\b|99\s?nights|99 ноч|banban|бан\s?бан|hello\s?neighbor|привет сосед|five\s?nights|\bfnaf\b|фнаф"
        r"|terraria|террария|valorant|counter[\s-]?strike|\bcs\s?2\b|\bdota\b|\bдота\b|genshin|stumble\s?guys|subway\s?surf"
        r"|grow\s?a\s?garden|steal\s?a\s?brainrot|\bofficial (music )?video\b.*\b(ft|feat)\b|\bfull movie\b(?!.*minecraft)"
    ),
    "queries_core": ["minecraft", "майнкрафт", "minecraft animation", "minecraft song"],
    "queries_niches": [
        "minecraft survival", "minecraft 100 days", "minecraft hardcore", "minecraft mods", "minecraft pvp",
        "minecraft bedwars", "minecraft build", "minecraft redstone", "minecraft horror", "minecraft challenge",
        "minecraft manhunt", "minecraft speedrun", "minecraft smp", "minecraft update", "minecraft tutorial",
        "minecraft parody", "minecraft troll", "майнкрафт выживание", "майнкрафт виживання", "майнкрафт моды",
        "майнкрафт українською", "майнкрафт хоррор", "майнкрафт анимация", "майнкрафт песня",
    ],
    "shorts_hashtags": ["minecraft", "майнкрафт", "minecraftshorts", "minecraftmemes", "minecraftanimation", "mcpe", "minecraftfunny"],
    "shorts_queries": [
        "minecraft", "майнкрафт", "minecraft shorts", "minecraft meme", "minecraft funny", "minecraft vs", "minecraft experiment",
        "minecraft animation", "minecraft logic", "minecraft build hack", "minecraft edit", "minecraft trend", "minecraft parkour",
        "майнкрафт мем", "майнкрафт приколы", "майнкрафт шортс", "minecraft maizen", "minecraft monster school",
    ],
    # слова теми, які не несуть сенсу в аналізі ключових слів
    "stopwords": "minecraft minecrafts minecraft's minecraft’s майнкрафт майнкрафте майнкрафта майнкрафті mc майн minecraftshorts",
    "expert": ("виживання і «100 днів», хардкор, моди, PvP/Bedwars, будівництво, редстоун, хорор і містика, анімації, "
               "SMP і сюжети, челенджі («Minecraft, але…»), спідрани, гайди, новини оновлень, пісні й пародії, тролінг"),
}

PROFILES: dict[str, dict[str, Any]] = {MINECRAFT["key"]: MINECRAFT}
DEFAULT_NICHE = "minecraft"


def get(key: str | None) -> dict[str, Any]:
    """Профіль за ключем; невідомий ключ — профіль за замовчуванням."""
    return PROFILES.get(key or "", PROFILES[DEFAULT_NICHE])


_active_cache: dict[str, Any] = {"key": None}


def active_key() -> str:
    """Ключ активного профілю з налаштувань (кешується; скидається через invalidate())."""
    if _active_cache["key"] is None:
        try:
            from .config import get_setting  # локальний імпорт: config імпортує цей модуль
            _active_cache["key"] = str(get_setting("niche") or DEFAULT_NICHE)
        except Exception:  # noqa: BLE001 — база ще не готова
            return DEFAULT_NICHE
    return _active_cache["key"]


def active() -> dict[str, Any]:
    return get(active_key())


def invalidate() -> None:
    _active_cache["key"] = None


def compile_match(profile: dict) -> re.Pattern:
    return re.compile(profile["match"], re.IGNORECASE)


def profiles_meta() -> list[dict]:
    """Короткий список профілів для інтерфейсу."""
    return [{"key": p["key"], "name": p["name"], "icon": p.get("icon", ""), "group": p.get("group", "")} for p in PROFILES.values()]
