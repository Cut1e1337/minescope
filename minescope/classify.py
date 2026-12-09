"""Класифікація відео: категорії ніші, мова, Shorts, музика, ознаки назви."""
from __future__ import annotations

import re
import unicodedata

# key: (назва, emoji, колір, [регулярки])
CATEGORIES: dict[str, dict] = {
    "survival": {
        "label": "Виживання", "icon": "🌲", "color": "#5dbb63",
        "re": [r"surviv", r"\b100\s*(days|дней|днів|dias|días)\b", r"выжи[влт]", r"вижи[влт]", r"sobreviv", r"\bsmp\s*survival",
               r"let'?s\s*play", r"летсплей", r"прохождени", r"проходженн", r"playthrough"],
    },
    "hardcore": {
        "label": "Хардкор", "icon": "💀", "color": "#e5484d",
        "re": [r"hardcore", r"хардкор"],
    },
    "mods": {
        "label": "Моди", "icon": "🧩", "color": "#a78bfa",
        "re": [r"\bmod(s|ded|pack|packs)?\b", r"\baddons?\b", r"аддон", r"\bмод(ы|ов|ами|ом|ах|и|ів|у|пак|пака)?\b",
               r"сборк", r"збірк", r"\bdatapack", r"датапак", r"\bforge\b", r"\bfabric\b", r"realistic", r"реалист", r"реаліст",
               # «встановив» лише разом із модом/шейдером: «установил скрытую камеру» — не моди
               r"install\w*\s+(\w+\s+)?(mods?|addons?|shaders?|textures?|resource|datapacks?|modpacks?)\b",
               r"(установил|встановив|instalei)\w*\s+(\w+\s+)?(мод|аддон|сборк|збірк|шейдер|текстур|ресурс|datapack|датапак|mods?|shaders?)",
               r"superpower", r"суперсил", r"pok[eé]mon", r"покемон", r"pixelmon",
               r"\bcod(ed|ing)\b", r"закодил", r"запрограм"],
    },
    "pvp": {
        "label": "PvP і міні-ігри", "icon": "⚔️", "color": "#f97316",
        "re": [r"\bpvp\b", r"\bпвп\b", r"bed\s?wars", r"бед\s?варс", r"sky\s?wars", r"скай\s?варс", r"\bduels?\b",
               r"hypixel", r"хайпиксель", r"mini\s?-?games?", r"мини-?игр", r"міні-?ігр", r"murder\s*mystery",
               r"hunger\s*games", r"build\s*battle", r"the\s*hive\b", r"lifesteal", r"\bbattle\b", r"битв",
               r"hide\s*(and|&|n|-)\s*seek", r"прятк", r"хованк", r"esconde", r"\bwars?\b", r"\bвойн", r"\bвійн", r"guerra",
               r"\bfight(s|ing)?\b", r"\bfought\b", r"сражал", r"tournament", r"турнир", r"турнір"],
    },
    "build": {
        "label": "Будівництво", "icon": "🏰", "color": "#f6c344",
        "re": [r"\bbuild(s|ing)?\b", r"\bbuilt\b", r"\bhouses?\b", r"mansion", r"\bcastle\b", r"\bbases?\b", r"\bpixel\s*art", r"storage", r"хранилищ", r"сховищ",
               r"постро", r"строи", r"строю", r"будува", r"побудува", r"будую", r"будинок", r"\bдом(ик)?\b", r"\bзамок\b",
               r"\bбаз[ау]\b", r"construí", r"construi"],
    },
    "redstone": {
        "label": "Редстоун і ферми", "icon": "🔴", "color": "#ff5a5f",
        "re": [r"redstone", r"редстоун", r"\bfarms?\b", r"\bферм", r"contraption", r"механизм", r"механізм",
               r"\bautomatic\b", r"автомат", r"command\s*blocks?", r"командн\w*\s*блок", r"\bpiston", r"поршн"],
    },
    "horror": {
        "label": "Хорор і містика", "icon": "👻", "color": "#64748b",
        "re": [r"horror", r"scar(y|iest)", r"creep", r"крипипаст", r"хорр?ор", r"страшн", r"жутк", r"мистик", r"містик",
               r"herobrine", r"херобрин", r"хіробрин", r"entity\s*303", r"\b3\s*am\b", r"3\s*ночи", r"3\s*ночі", r"cursed",
               r"прокля", r"dweller", r"haunted", r"призрак", r"привид", r"\bscp\b", r"terror", r"miedo", r"medo\b", r"скример",
               r"apocalyp", r"апокалип", r"апокаліп", r"outbreak", r"\binfect", r"заражен", r"deep\s*web", r"dark\s*web", r"даркнет",
               r"\bclowns?\b", r"клоун", r"одержим", r"obsess", r"\bkillers?\b", r"убийц", r"вбивц"],
    },
    "animation": {
        "label": "Анімації і фільми", "icon": "🎬", "color": "#22d3ee",
        "re": [r"animat", r"анимац", r"анімац", r"мульт", r"machinima", r"monster\s*school", r"short\s*film", r"animación", r"animação",
               r"\banime\b", r"аниме", r"аніме", r"фильм", r"фільм", r"\bfilme?\b", r"\bmovie\b", r"película", r"\bverity\b", r"верити"],
    },
    "streams": {
        "label": "Стріми", "icon": "📡", "color": "#0891b2",
        # «live» буває дієсловом («I live in…»), тож лише у стрімових конструкціях
        "re": [r"🔴", r"livestream", r"\blive\s*(stream|now|again|!|#?\d)", r"\b(is|are|we'?re|going|i'?m)\s+live\b",
               r"\blive\s*[|:\-–—#(\[]", r"[|:\-–—]\s*live\b", r"\blive\s*$", r"\bstream(ing)?\b", r"стрим", r"стрім", r"\bлайв\b",
               r"ao\s*vivo", r"en\s*vivo", r"en\s*directo", r"\bcanlı\b"],
    },
    "irl": {
        "label": "Арт, LEGO, IRL", "icon": "🎨", "color": "#e879f9",
        "re": [r"\blego\b", r"\bлего\b", r"\btoys?\b", r"игрушк", r"іграшк", r"brinquedo", r"juguete", r"hot\s*wheels", r"plush", r"плюш",
               r"\bdraw(ing|s)?\b", r"\bрису(ю|ем|ет|нок|нки)", r"\bмалю(ю|є|нок|нки)", r"desenh", r"dibuj", r"\bclay\b", r"пластилин",
               r"пластилін", r"papercraft", r"3d\s*print", r"crochet", r"cosplay", r"косплей", r"\bart\b", r"\bарт\b", r"\bmerch\b", r"мерч",
               r"happy\s*meal", r"mcdonald", r"\bcakes?\b", r"\bторт", r"\bfood\b", r"in\s+real\s+life", r"\birl\b",
               r"в\s*реальной\s*жизни", r"в\s*реальном\s*мире", r"в\s*реальному\s*житті", r"na\s*vida\s*real", r"en\s*la\s*vida\s*real"],
    },
    "roleplay": {
        "label": "Сюжети і SMP", "icon": "🎭", "color": "#ec4899",
        "re": [r"smp\b", r"hermitcraft", r"role\s?play", r"ролев", r"рольов", r"сериал", r"серіал", r"\bseries\b", r"\bepisode\b", r"\bep\.?\s*\d",
               r"\bсери[яи]\b", r"\bсері[яї]\b", r"\bseason\b", r"\bсезон", r"\bstory\b", r"истори", r"істор", r"love\s*story",
               r"poor\s*vs\s*rich", r"rich\s*vs\s*poor", r"бедн\w*\s*(vs|против)", r"богат", r"\bjj\b", r"mikey", r"maizen",
               r"aphmau", r"\bgirls?\b", r"девушк", r"дівчин", r"kidnap", r"похит", r"historia", r"novia",
               r"vida\s*de", r"life\s*of\b", r"\bжизнь\b", r"\bжиття\b", r"birth\s*to\s*death", r"от\s*рождения", r"від\s*народження",
               r"poor\s*to\s*rich", r"\bbusiness\b", r"бизнес", r"бізнес", r"\bshop\b", r"магазин", r"\bvillages?\b", r"деревн",
               r"\bcity\b", r"\bгород", r"\bмісто", r"family", r"\bсемь", r"\bschool\b", r"\bшкол", r"\bservers?\b", r"сервер",
               r"empire", r"импери", r"імпері", r"kingdom", r"королевств", r"королівств",
               r"rich\s*(and|&|n)\s*poor", r"poor\s*(and|&|n)\s*rich", r"\bстал[аи]?\b", r"\bстав\b", r"\bbec[oa]me\b", r"turned\s*into",
               r"превратил", r"перетворив", r"\bvirei\b", r"me\s*convert", r"civiliz", r"цивилизац", r"цивілізац", r"миллионер",
               r"мільйонер", r"millionaire", r"от\s*бедн", r"від\s*бідн", r"transform(ed|s|ing|ation)?\b", r"трансформ",
               r"\braised\b", r"вырастил", r"виростив", r"сосед", r"сусід", r"neighbou?r"],
    },
    "challenge": {
        "label": "Челенджі", "icon": "🏆", "color": "#84cc16",
        "re": [r"challenge", r"чел+енд?ж", r"\bbut\b", r"\bно\b", r"\bvs\.?\b", r"manhunt", r"м[эе]нхант", r"мейнхант",
               r"\bone\s*block\b", r"\b1\s*block\b", r"один\s*блок", r"lucky\s*block", r"лаки\s*блок", r"\b\d{2,}\s*players?\b",
               r"simulat", r"\bonly\b", r"только", r"тільки", r"\bpero\b", r"\bmas\b",
               r"any\s*blocks?", r"каждого\s*блока", r"кожного\s*блок", r"qualquer\s*bloco", r"cualquier\s*bloque",
               r"every\s*(minute|second|xp|level|day|block|time)", r"каждую\s*(минуту|секунду)", r"кожн(у|ої)\s*(хвилин|секунд)",
               r"\ba\s*cada\b", r"\bcada\s*(minuto|segundo|xp|nivel)", r"level\s*1\s*(to|vs)", r"\bуровн", r"\bрівн",
               r"\bbeat(s|ing)?\b", r"прош[её]л", r"пройти", r"пройшов", r"смогу\s*ли", r"смогут\s*ли", r"чи\s*зможу",
               r"\bcan\s*(i|you|we)\b", r"\bposso\b", r"\bpuedo\b", r"сломали", r"зламали",
               r"\bhunt(s|ed|ing|ers?)?\b", r"охот", r"полюва", r"\bescap", r"побег", r"сбежал", r"втеч", r"\bвтік", r"prison", r"тюрьм",
               r"в[ʼ']?язниц", r"choose", r"выбер", r"обери", r"escolh", r"\belige\b", r"\bwrong\b", r"неправильн",
               r"\b\d+\s*(pros|noobs|hunters|people|youtubers|hackers|players|kids)\b", r"\bwon\b", r"drops?\s*(are|is)\b", r"ютубер", r"\bwins?\b", r"\$\s?\d", r"\btod[ao]s?\b", r"\btodas\b",
               r"\ball\s+(the\s+)?[\d,]+", r"не\s*могу", r"не\s*можу", r"can'?t\s*(touch|stop|use|jump|walk|see|break)", r"\btrapped\b",
               r"\buntil\b", r"пока\s*не", r"поки\s*не", r"advancements?", r"достижени", r"ачивк", r"досягненн", r"прокач", r"симулятор",
               r"проигра", r"програ[вєюш]", r"\blose\b"],
    },
    "speedrun": {
        "label": "Спідран", "icon": "⏱️", "color": "#38bdf8",
        "re": [r"speed\s?run", r"спидран", r"спідран", r"world\s*record", r"\bany%", r"рекорд"],
    },
    "guide": {
        "label": "Гайди і поради", "icon": "📘", "color": "#0ea5e9",
        "re": [r"how\s*to\b", r"tutorial", r"\bguide\b", r"\btips\b", r"tricks?\b", r"\bhacks?\b", r"life\s?hack", r"гайд",
               r"туториал", r"туторіал", r"как\s*(сделать|построить|найти|получить)", r"як\s*(зробити|побудувати|знайти|отримати)",
               r"лайфхак", r"\bсовет", r"\bпорад", r"\bseeds?\b", r"\bсид(ы|и)?\b", r"\bways?\s*to\b", r"\bспособ", r"\bспосіб",
               r"\bmastered\b", r"trained\s*by"],
    },
    "news": {
        "label": "Новини і оновлення", "icon": "📰", "color": "#facc15",
        "re": [r"\bupdates?\b", r"trailer", r"трейлер", r"should\s*add", r"snapshot", r"снапшот", r"обновлени", r"оновленн", r"minecraft\s*live", r"minecon",
               r"\b1\.2\d(\.\d+)?\b", r"\bnew\s+(\w+\s+)?(mob|biome|feature|weapon|block|armou?r|item|sword|tool|disc|enchant\w*)s?\b", r"нов\w*\s*моб", r"\bgame\s*drop",
               r"\bnews\b", r"новост", r"новин", r"\bbedrock\s*edition\b", r"\bpre-?release\b", r"\bчто\s*нового\b", r"що\s*нового"],
    },
    "music": {
        "label": "Музика і пісні", "icon": "🎵", "color": "#c084fc",
        "re": [r"\bsongs?\b", r"music\s*video", r"\bparody\b", r"пароди", r"песн", r"пісн", r"♪", r"🎵", r"🎶", r"\brap\b",
               r"\bр[эеі]п\b", r"remix", r"ремикс", r"ремікс", r"\bc418\b", r"soundtrack", r"\bost\b", r"lyrics", r"\bcover\b",
               r"кавер", r"canción", r"música", r"\bmusic\b", r"музык", r"музик", r"\bклип\b", r"\bкліп\b"],
    },
    "facts": {
        "label": "Факти і дослідження", "icon": "🔎", "color": "#14b8a6",
        "re": [r"\bfacts?\b", r"\bфакт", r"theor(y|ies)", r"теори", r"\blore\b", r"\bлор\b", r"\brare(st)?\b", r"\bредк", r"рідкісн",
               r"removed", r"удал[её]нн", r"видален", r"\bhistory\b", r"mysteri", r"\bтайн", r"загадк", r"\bmyths?\b", r"\bмиф", r"\bміф",
               r"explained", r"объясн", r"поясню", r"what'?s\s*inside", r"что\s*внутри", r"що\s*всередині", r"\bexplor", r"исследу",
               r"досліджу", r"forgotten", r"abandoned", r"заброш", r"покинут", r"didn'?t\s*know", r"не\s*знал", r"не\s*знав",
               r"structures?", r"структур", r"\bversions?\b", r"\bверси[ия]", r"oldest", r"\bold(est)?\s*world", r"старый\s*мир",
               r"how\s*many", r"сколько", r"скільки", r"experiment", r"эксперимент", r"експеримент", r"\btest(s|ing|ed)?\b", r"тестир",
               r"тестую", r"провер(ил|яю|ка)", r"перевір", r"\d+\s*(лет|years|років|роки|год[аи]?)\s*(назад|ago|тому)", r"\bfound\b",
               r"нашёл", r"нашел", r"знайшов", r"encontrei", r"encontré", r"search(ing)?\s*for", r"\bищу\b", r"шукаю",
               r"doesn'?t\s*exist", r"не\s*существ", r"не\s*існу", r"infinit", r"бесконечн", r"нескінченн", r"\bvoid\b", r"weird",
               r"странн", r"дивн", r"nostalg", r"ностальг"],
    },
    "troll": {
        "label": "Тролінг і пранки", "icon": "😈", "color": "#fb7185",
        "re": [r"troll", r"тролл", r"троль", r"prank", r"пранк", r"\btraps?\b", r"ловушк", r"пастк", r"broma", r"trolle",
               r"притвор", r"pretend", r"прикинув", r"disguis", r"маскир", r"розіграт", r"р[ао]зыгр", r"fingi", r"читер",
               r"\bcheat(s|ed|ing|er)?\b", r"\bsteal(s|ing)?\b", r"\bstole\b", r"украл", r"вкрав", r"roubei", r"спрятал", r"сховав",
               r"\bhid\b", r"\bscare[ds]?\b", r"напуг", r"наляк", r"(скрыт|прихован|hidden|spy)\w*\s*(камер|camera)"],
    },
    "humor": {
        "label": "Меми і гумор", "icon": "😂", "color": "#f59e0b",
        "re": [r"\bmemes?\b", r"\bмем(ы|и|ів|ов|чик)?\b", r"funn(y|iest)", r"смешн", r"смішн", r"прикол", r"угар", r"ржач", r"\blol\b",
               r"😂", r"🤣", r"😭", r"💀", r"🗿", r"😅", r"🙏", r"\bbro\b", r"\bpov\b", r"wait\s*for\s*(it|the\s*end)", r"дождись",
               r"дочекайся", r"\bedit\b", r"эдит", r"cringe", r"кринж", r"\bжиза\b", r"relatable", r"\bchad\b", r"engraçad", r"gracios",
               r"divertid", r"\bkpop\b", r"k-pop", r"\bbe\s*like\b", r"when\s+(you|your|ur|u)\b", r"когда\s+(ты|твой|твоя|твои)",
               r"коли\s+(ти|твій|твоя|твої)", r"\w+(ınca|ünce)\b", r"типичн", r"типов", r"\btypical\b", r"satisfying"],
    },
}

# Загальні категорії для неігрових ніш (огляди, влоги) — у кожного профілю свій набір з цього каталогу
CATEGORIES.update({
    "review": {
        "label": "Огляди і розпаковки", "icon": "📦", "color": "#6366f1",
        "re": [r"\breview", r"\bогляд", r"\bобзор", r"unbox", r"розпаков", r"распаков", r"\bhands[\s-]*on\b", r"first\s*look",
               r"\bworth\s*it\b", r"чи\s*варто", r"стоит\s*ли", r"\btested\b", r"\brating\b", r"\branked\b", r"\btier\s*list",
               r"\bcompar(e|ison|ing)\b", r"порівнян", r"сравнени", r"\breseña", r"\banálise\b"],
    },
    "vlog": {
        "label": "Влоги і life", "icon": "📹", "color": "#f472b6",
        "re": [r"\bv?log\b", r"\bвлог", r"day\s*in\s*(the|my)\s*life", r"день\s*з\s*(мого\s*)?життя", r"день\s*из\s*(моей\s*)?жизни",
               r"\bmy\s*(morning|night|daily)\s*routine", r"\broutine\b", r"\bgrwm\b", r"\bget\s*ready\s*with\s*me", r"\btravel",
               r"подорож", r"путешеств", r"\bstorytime\b", r"\bq\s*&\s*a\b", r"\bqna\b"],
    },
})

CLASSIFIER_VERSION = 6

# Порядок важливості (перша знайдена категорія стає основною). Це набір профілю Minecraft.
PRIORITY = [
    "music", "irl", "speedrun", "horror", "news", "guide", "redstone", "hardcore", "survival", "mods", "pvp",
    "animation", "streams", "facts", "roleplay", "build", "troll", "challenge", "humor",
]
# інші ігри: те саме, але без редстоуну (специфіка Minecraft) і з оглядами
GAMING_PRIORITY = [k for k in PRIORITY if k != "redstone"] + ["review"]
# неігрові ніші: загальні формати відео
GENERIC_PRIORITY = [
    "music", "news", "guide", "review", "horror", "animation", "streams", "facts", "vlog", "roleplay", "troll", "challenge", "humor",
]
CATEGORY_SETS = {"minecraft": PRIORITY, "gaming": GAMING_PRIORITY, "generic": GENERIC_PRIORITY}

# ці категорії надто «шумні» в тегах/описах — рахуємо їх лише за назвою
_NOISY = {"challenge", "roleplay", "build", "troll", "facts", "humor", "irl", "streams", "vlog", "review"}

OTHER = {"label": "Інше", "icon": "🧱", "color": "#94a3b8"}

_MUSIC_TAGS = re.compile(r"\bsongs?\b|\bparody\b|пароди|песн|пісн|music\s*video|\blyrics\b|\bклип\b|\bкліп\b|remix|ремикс|ремікс", re.I)
_MUSIC_DESC = re.compile(r"\blyrics\s*[:\-]|текст\s*(песни|пісні)|parody\s*of|пародия\s*на|пародія\s*на|original\s*song|\bsung\s*by\b"
                         r"|\bvocals?\s*[:\-]|вокал\s*[:\-]|official\s*music\s*video|музыкальн\w*\s*клип", re.I)

_cat_cache: dict[str, dict] = {}


def _rx(patterns: list[str]) -> re.Pattern:
    return re.compile("|".join(f"(?:{p})" for p in patterns), re.IGNORECASE | re.UNICODE)


def niche_categories(profile: dict | None = None) -> dict:
    """Категорії профілю: {'defs': {key: def}, 'priority': [...], 'compiled': {key: regex}}.

    Профіль задає набір з каталогу (`categories`: minecraft | gaming | generic або список ключів)
    і може додати власні категорії (`extra_categories`), які мають найвищий пріоритет.
    """
    from . import niches
    p = profile or niches.active()
    key = p["key"] + "|" + str(p.get("categories")) + "|" + ",".join(sorted((p.get("extra_categories") or {})))
    if key in _cat_cache:
        return _cat_cache[key]
    base = p.get("categories") or "gaming"
    prio = list(CATEGORY_SETS.get(base, GAMING_PRIORITY) if isinstance(base, str) else base)
    extra = p.get("extra_categories") or {}
    # власні категорії ніші — першими: вони найцікавіші у фільтрах
    defs = dict(extra)
    wanted = set(prio)
    defs.update({k: v for k, v in CATEGORIES.items() if k in wanted and k not in extra})  # звичний порядок каталогу
    prio = list(extra) + [k for k in prio if k not in extra]
    out = {"defs": defs, "priority": prio, "compiled": {k: _rx(v["re"]) for k, v in defs.items()}}
    _cat_cache[key] = out
    return out


def category_def(key: str | None) -> dict:
    """Опис категорії (назва, іконка, колір) — з активного профілю або загального каталогу."""
    return niche_categories()["defs"].get(key or "") or CATEGORIES.get(key or "") or OTHER


def categories_meta() -> list[dict]:
    nc = niche_categories()
    out = [{"key": k, "label": v["label"], "icon": v["icon"], "color": v["color"]} for k, v in nc["defs"].items()]
    out.append({"key": "other", **OTHER})
    return out


def classify(title: str, tags=None, description: str = "", yt_category: str | None = None) -> tuple[list[str], str]:
    title = title or ""
    tag_text = " ".join(tags or [])
    desc = (description or "")[:400]
    nc = niche_categories()
    compiled, prio = nc["compiled"], nc["priority"]
    found: list[str] = []
    # Назва важить найбільше; теги й опис додають нішу лише якщо назва нічого не дала для цієї ніші
    for key, rx in compiled.items():
        if rx.search(title):
            found.append(key)
    for key, rx in compiled.items():
        if key in found or key in _NOISY:
            continue
        if key == "music":
            # «Music: …» в описі — це титри фонової музики, а не пісня; беремо лише пісенні ознаки
            if _MUSIC_TAGS.search(tag_text) or _MUSIC_DESC.search(desc):
                found.append(key)
            continue
        if rx.search(tag_text) or (key in ("animation", "mods", "horror") and rx.search(desc)):
            found.append(key)
    if yt_category == "Music" and "music" not in found and "music" in compiled:
        found.append("music")
    if not found:
        return ["other"], "other"
    primary = next((k for k in prio if k in found), found[0])
    ordered = [primary] + [k for k in prio if k in found and k != primary]
    return ordered, primary


# ---------------------------------------------------------------- мова

_UK_ONLY = set("іїєґІЇЄҐ")
_RU_ONLY = set("ыэъёЫЭЪЁ")
_UK_WORDS = {"як", "що", "це", "та", "або", "але", "коли", "чому", "хто", "де", "дуже", "ще", "мій", "моя", "мої", "наш",
             "свій", "тому", "вже", "ми", "ви", "він", "вона", "вони", "навіщо", "котрий", "зробив", "побудував", "будинок",
             "проти", "найкращий", "секретна", "секретний", "день", "днів", "майнкрафті"}
_RU_WORDS = {"как", "что", "это", "или", "но", "когда", "почему", "кто", "где", "очень", "еще", "мой", "моя", "мои", "наш",
             "свой", "поэтому", "уже", "он", "она", "они", "зачем", "который", "сделал", "построил", "дом", "против",
             "лучший", "секретная", "секретный", "дней", "майнкрафте", "и", "с"}
_STOP = {
    "es": {"el", "la", "de", "y", "en", "que", "con", "mi", "por", "para", "los", "las", "una", "como", "pero", "sobreviví", "mas", "es", "del"},
    "pt": {"o", "a", "de", "e", "em", "que", "com", "meu", "minha", "uma", "para", "não", "você", "sobrevivi", "do", "da", "no", "na"},
    "de": {"der", "die", "das", "und", "ich", "mit", "nicht", "ein", "eine", "ist", "auf", "für"},
    "fr": {"le", "la", "les", "de", "et", "en", "un", "une", "mon", "avec", "pour", "sur", "est", "dans"},
    "tr": {"ve", "bir", "bu", "ile", "için", "ben", "çok", "oldu", "yaptım"},
    "id": {"di", "dan", "yang", "aku", "ini", "itu", "dengan", "jadi", "bikin"},
    "en": {"the", "a", "i", "in", "of", "and", "to", "my", "with", "is", "this", "you", "we", "for", "on", "it", "but"},
}

LANG_LABELS = {
    "uk": "Українська", "ru": "Російська", "en": "Англійська", "es": "Іспанська", "pt": "Португальська",
    "de": "Німецька", "fr": "Французька", "tr": "Турецька", "id": "Індонезійська", "hi": "Гінді",
    "ja": "Японська", "ko": "Корейська", "ar": "Арабська", "th": "Тайська", "pl": "Польська", "vi": "Вʼєтнамська",
    "zh": "Китайська", "other": "Інші",
}


def detect_language(text: str, hint: str | None = None) -> str:
    if hint:
        h = hint.split("-")[0].lower()
        if h in LANG_LABELS:
            return h
        if h:
            return "other"
    text = text or ""
    letters = [ch for ch in text if ch.isalpha()]
    if not letters:
        return "other"
    cyr = sum(1 for ch in letters if "CYRILLIC" in unicodedata.name(ch, ""))
    if cyr / len(letters) > 0.3:
        uk = sum(1 for ch in text if ch in _UK_ONLY)
        ru = sum(1 for ch in text if ch in _RU_ONLY)
        if uk or ru:
            return "uk" if uk >= ru else "ru"
        ws = re.findall(r"[а-яіїєґё']+", text.lower())
        uk_w = sum(1 for w in ws if w in _UK_WORDS)
        ru_w = sum(1 for w in ws if w in _RU_WORDS)
        return "uk" if uk_w > ru_w else "ru"
    if any(ch in "ğışİŞĞ" for ch in text):
        return "tr"
    scripts = {"DEVANAGARI": "hi", "HIRAGANA": "ja", "KATAKANA": "ja", "HANGUL": "ko", "ARABIC": "ar", "THAI": "th", "CJK": "zh"}
    for ch in letters[:60]:
        name = unicodedata.name(ch, "")
        for s, code in scripts.items():
            if name.startswith(s):
                return code
    words = re.findall(r"[a-záéíóúñãõçàâêôüöäßıışğ]+", text.lower())
    if not words:
        return "other"
    best, best_score = "en", 0
    for lang, stop in _STOP.items():
        score = sum(1 for w in words if w in stop)
        if lang == "en":
            score *= 0.9
        if score > best_score:
            best, best_score = lang, score
    if any(ch in "ñ¿¡" for ch in text):
        return "es"
    if any(ch in "ãõç" for ch in text) and best != "fr":
        return "pt"
    return best


# ---------------------------------------------------------------- Shorts

def detect_short(duration, url: str = "", title: str = "", description: str = "", media_type: str | None = None,
                 aspect_ratio=None) -> bool:
    if media_type:
        return media_type == "short"
    if aspect_ratio:
        try:
            if float(aspect_ratio) < 0.9 and (duration or 0) <= 185:
                return True
        except (TypeError, ValueError):
            pass
    if "/shorts/" in (url or ""):
        return True
    if duration is None:
        return False
    if duration <= 60:
        return True
    text = f"{title} {(description or '')[:300]}".lower()
    return duration <= 180 and "#short" in text


# ---------------------------------------------------------------- музика в описі

_MUSIC_HDR = re.compile(
    r"^\s*(?:[-•*▶►♪♫🎵🎶🎧]\s*)*(?:(?:intro|outro|background|bg|end|ending)\s+)?"
    r"(music|song|songs|track|tracks|soundtrack|bgm|музыка|музика|трек|треки|песня|пісня|саундтрек|música|musica|canción|musik)"
    r"(?:\s+(?:used|in\s+(?:this\s+)?video|in\s+the\s+video|в\s+видео|у\s+відео|by|from|credits?))?\s*[:\-–—|]\s*(.*)$",
    re.IGNORECASE,
)
_NOTE_LINE = re.compile(r"^\s*[♪♫🎵🎶🎧]+\s*(.+)$")
_URL = re.compile(r"https?://\S+|www\.\S+")
_LIBS = {
    "epidemic sound": "Epidemic Sound",
    "ncs": "NCS (NoCopyrightSounds)",
    "nocopyrightsounds": "NCS (NoCopyrightSounds)",
    "youtube audio library": "YouTube Audio Library",
    "audio library": "YouTube Audio Library",
    "kevin macleod": "Kevin MacLeod",
    "incompetech": "Kevin MacLeod",
    "streambeats": "StreamBeats",
    "artlist": "Artlist",
    "monstercat": "Monstercat",
    "c418": "C418 (Minecraft OST)",
    "lena raine": "Lena Raine (Minecraft OST)",
    "minecraft soundtrack": "Minecraft OST",
    "minecraft ost": "Minecraft OST",
    "pixabay": "Pixabay Music",
    "bensound": "Bensound",
    "chillhop": "Chillhop",
    "lofi girl": "Lofi Girl",
}


def _clean_track(s: str) -> str:
    s = _URL.sub("", s)
    s = re.sub(r"[\[(](?:ncs release|official(?: music)? video|official audio|lyrics?|audio|copyright free|no copyright)[\])]", "", s, flags=re.I)
    s = re.sub(r"\s{2,}", " ", s).strip(" -–—:|•*\"'")
    return s[:90]


_JUNK_TRACK = re.compile(
    r"tik\s*tok|instagram|insta\b|discord|twitter|telegram|patreon|twitch|spotify|facebook|subscribe|підпиш|подпиш|"
    r"headphone|microphone|keyboard|mouse|monitor|logitech|razer|\bpc\b|"
    r"credit|powered by|i don.?t own|ᴅᴏɴ|all rights|copyright|no copyright|get my music|my music|from epidemic|"
    r"mes vid|channel|канал|сервер|server|ip:|texture|shader|resource pack|mod ?pack|"
    r"^(?:by|from|used|in this video)\b|@\w",
    re.IGNORECASE,
)

def parse_music(description: str) -> dict:
    """Повертає {'tracks': [...], 'libraries': [...]} з опису відео."""
    tracks: list[str] = []
    libs: set[str] = set()
    if not description:
        return {"tracks": [], "libraries": []}
    lines = description.splitlines()
    low_all = description.lower()
    for key, name in _LIBS.items():
        if key == "ncs":
            if re.search(r"\bncs\b", low_all):
                libs.add(name)
        elif key in low_all:
            libs.add(name)
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        m = _MUSIC_HDR.match(line)
        if m:
            rest = _clean_track(m.group(2) or "")
            if rest and len(rest) > 2 and not rest.lower().startswith(("http", "www")):
                tracks.append(rest)
            else:
                # заголовок-список: беремо наступні рядки виду «Виконавець - Трек»
                for j in range(i + 1, min(i + 8, len(lines))):
                    nxt = lines[j].strip()
                    if not nxt:
                        if tracks:
                            break
                        continue
                    if _MUSIC_HDR.match(nxt):
                        break
                    if re.search(r"\s[-–—]\s", nxt) or _NOTE_LINE.match(nxt):
                        t = _clean_track(re.sub(r"^\s*(?:\d+[.)]|[-•*♪♫🎵🎶]+)\s*", "", nxt))
                        if t and len(t) > 3:
                            tracks.append(t)
                    elif tracks:
                        break
        else:
            m2 = _NOTE_LINE.match(line)
            if m2:
                t = _clean_track(m2.group(1))
                if t and len(t) > 3 and not _URL.match(t):
                    tracks.append(t)
        i += 1
    # прибираємо дублікати, сміття («TikTok», «Headphones: …», «I don't own the music») і назви бібліотек
    seen, out = set(), []
    for t in tracks:
        key = re.sub(r"[^\w]+", " ", t.lower()).strip()
        if not key or key in seen or len(key) < 3:
            continue
        if _JUNK_TRACK.search(t) or len(t) > 80 or t.count(",") >= 3 or not re.search(r"\w", t):
            continue
        if any(key == k or key.startswith(k + " ") and len(key) < len(k) + 6 for k in _LIBS):
            continue
        seen.add(key)
        out.append(t)
    return {"tracks": out[:6], "libraries": sorted(libs)}


def track_key(t: str) -> str:
    k = t.lower()
    k = re.sub(r"\b(feat\.?|ft\.?)\b.*$", "", k)
    k = re.sub(r"[^\w]+", " ", k).strip()
    return k


# ---------------------------------------------------------------- назви

_EMOJI = re.compile(
    "[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F000-\U0001F2FF\U0001F900-\U0001F9FF⭐⬆↔-↪]"
)
POWER_WORDS = [
    "100", "secret", "impossible", "never", "worst", "best", "real", "scary", "insane", "cursed", "only", "every", "vs", "but",
    "why", "how", "legendary", "op", "hacker", "giant", "tiny", "mutant", "rich", "poor", "girl", "trap", "survived",
    "секрет", "невозможн", "неможлив", "никогда", "ніколи", "худш", "найгірш", "лучш", "найкращ", "реальн", "страшн", "только",
    "тільки", "почему", "чому", "как", "як", "легендарн", "имба", "імба", "хакер", "гигант", "гігант", "мутант", "богат", "бедн",
    "ловушк", "пастк", "выжил", "вижив",
]


def title_features(title: str) -> dict:
    t = title or ""
    words = re.findall(r"[\w'’]+", t, flags=re.UNICODE)
    letters = [ch for ch in t if ch.isalpha()]
    upper = sum(1 for ch in letters if ch.isupper())
    caps_words = [w for w in words if len(w) >= 3 and w.isupper()]
    low = t.lower()
    return {
        "length": len(t),
        "words": len(words),
        "has_number": bool(re.search(r"\d", t)),
        "caps_ratio": round(upper / len(letters), 3) if letters else 0.0,
        "caps_words": len(caps_words),
        "emoji": len(_EMOJI.findall(t)),
        "question": "?" in t,
        "exclaim": "!" in t,
        "brackets": bool(re.search(r"[\[(]", t)),
        "ellipsis": "..." in t or "…" in t,
        "mentions_topic": niche_match(t),
        "power_words": sorted({w for w in POWER_WORDS if w in low})[:8],
    }


# ---------------------------------------------------------------- ключові слова

STOPWORDS = set(
    """
    a an the and or of in on at to for with from by is are was were be been it its this that these those i me my we our you your he she
    they them his her their what which who how why when where vs but not no yes so if as into than then there here just get got
    can will do did does done have has had all any some every each more most very too also only one two new
    shorts short video videos part ep episode official
    в во на и и й с со к ко по за из у о об от до не ни но а же ли бы то это этот эта эти что как кто где когда я мы ты вы он она они
    мой моя мои мне меня нас вас его ее их для при про над под без через или да нет все всё весь вся уже еще ещё тут там вот
    і та з із зі до від у про для це цей ця ці що як хто де коли я ми ти ви він вона вони мій моя мої мене нас вас його її їх без через
    або так ні все вже ще тут там ось є був була було були бути буде
    el la los las de del y en que con por para una un mi es al lo se o
    o a os as de do da em no na um uma com por para meu minha
    ft feat x shorts
    right again now back ever really actually still even much many make made go went see look way thing things
    something everything nothing anything ok okay im i'm it's don't dont can't cant got gets getting i’m it’s don’t can’t you’re we’re
    теперь снова опять просто даже самый самая самое самые очень тоже тут вот
    тепер знову просто навіть самий найбільш дуже теж
    """.split()
)


_niche_stop_cache: dict[str, set[str]] = {}


def niche_stopwords() -> set[str]:
    """Слова самої теми (minecraft, рецепт…) нічого не кажуть про відео всередині ніші — їх пропускаємо."""
    from . import niches
    p = niches.active()
    key = p["key"] + "|" + str(p.get("stopwords"))
    if key not in _niche_stop_cache:
        _niche_stop_cache[key] = set(str(p.get("stopwords") or "").lower().split())
    return _niche_stop_cache[key]


def tokenize(title: str) -> list[str]:
    t = (title or "").lower()
    t = _EMOJI.sub(" ", t)
    t = re.sub(r"#\w+", " ", t)
    # будь-які літери Unicode (Pokémon, canción, ğ), апостроф/дефіс лише всередині слова
    toks = re.findall(r"[^\W_](?:[^\W_]|['’\-](?=[^\W_]))*", t)
    out = []
    stop = niche_stopwords()
    for w in toks:
        w = w.strip("-'’")
        if len(w) < 2 or w in STOPWORDS or w in stop or w.isdigit() and w not in ("100", "1000", "24"):
            continue
        out.append(w)
    return out


# ---------------------------------------------------------------- чи відео взагалі з нашої ніші?
# Пошук YouTube із сортуванням за переглядами підмішує популярні відео, які не стосуються теми
# (пісні з фільмів, дитячі пісні, інші ігри, MrBeast у реальному житті). Оцінюємо релевантність
# за правилами активного профілю ніші (niches.py).

_rel_cache: dict[str, tuple] = {}


def _relevance_rules(profile: dict | None = None) -> tuple[re.Pattern, list[re.Pattern], re.Pattern | None]:
    from . import niches
    p = profile or niches.active()
    key = p["key"] + "|" + p["match"]
    if key not in _rel_cache:
        strong = re.compile(p["match"], re.IGNORECASE)
        vocab = [re.compile(v, re.IGNORECASE) for v in p.get("vocab") or []]
        excl = re.compile(p["exclude"], re.IGNORECASE) if p.get("exclude") else None
        _rel_cache[key] = (strong, vocab, excl)
    return _rel_cache[key]


def niche_match(text: str, profile: dict | None = None) -> bool:
    """Чи є в тексті явна ознака теми активної ніші (назва гри, теми тощо)."""
    return bool(text) and bool(_relevance_rules(profile)[0].search(text))


_HASHTAG_SOURCES = ("shorts:#",)


def mc_score(title: str, tags=None, description: str = "", channel_title: str = "", sources=None,
             profile: dict | None = None) -> int:
    """Наскільки відео стосується ніші: 2 — точно, 1 — схоже, 0 — невідомо (вирішить канал), −1 — ні.

    Назва історична (MineScope починався з Minecraft); правила беруться з активного профілю ніші.
    """
    strong, vocab, excl = _relevance_rules(profile)
    t = title or ""
    tg = " ".join(tags or []) if isinstance(tags, (list, tuple)) else (tags or "")
    head = f"{t} {tg}"
    if strong.search(head) or strong.search(channel_title or ""):
        return 2
    if excl and excl.search(head):
        return -1  # навіть якщо прийшло з хештегу ніші: «#shorts #roblox» без назви теми — не наше
    if any(str(s).startswith(_HASHTAG_SOURCES) for s in (sources or [])):
        return 2
    if description and strong.search(description[:6000]):
        return 2
    hits = sum(1 for r in vocab if r.search(head))
    if hits >= 2:
        return 1
    return 0
