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
    "stopwords": "minecraft minecrafts minecraft's minecraft’s майнкрафт майнкрафте майнкрафта майнкрафті mc майн minecraftshorts gaming game games gameplay",
    "expert": ("виживання і «100 днів», хардкор, моди, PvP/Bedwars, будівництво, редстоун, хорор і містика, анімації, "
               "SMP і сюжети, челенджі («Minecraft, але…»), спідрани, гайди, новини оновлень, пісні й пародії, тролінг"),
}

_OTHER_GAMES = (
    r"minecraft|майнкрафт|roblox|роблокс|fortnite|фортнайт|\bgta\b|\bгта\b|brawl\s?stars|бравл|among\s?us|pubg|пабг"
    r"|free\s?fire|valorant|counter[\s-]?strike|\bcs\s?2\b|\bdota\b|\bдота\b|genshin|standoff|стандофф"
)


def _exclude_except(*own: str) -> str:
    """Регулярка «інші ігри», з якої прибрано власні назви профілю."""
    parts = [p for p in _OTHER_GAMES.split("|") if not any(o in p for o in own)]
    return "|".join(parts)


ROBLOX: dict[str, Any] = {
    "key": "roblox",
    "name": "Roblox",
    "icon": "🟥",
    "group": "gaming",
    "categories": "gaming",
    "match": r"roblox|роблокс|роблоксе|\brblx\b",
    "vocab": [r"\bobby\b|\bобби\b|\bобі\b", r"brookhaven|брукхейвен", r"blox\s?fruits|блокс\s?фрутс", r"adopt\s?me|адопт\s?ми",
              r"\bdoors\b|\bдорс\b", r"\bpiggy\b|\bпигги\b", r"\brobux\b|робукс", r"\btycoon\b|тайкун", r"\bbedwars\b", r"murder\s?mystery",
              r"grow\s?a\s?garden", r"steal\s?a\s?brainrot", r"99\s?nights", r"\bnoob\b|\bнуб\b", r"simulator|симулятор"],
    "exclude": _exclude_except("roblox", "роблокс"),
    "extra_categories": {
        "obby": {"label": "Обі і паркур", "icon": "🧗", "color": "#22c55e",
                 "re": [r"\bobby\b", r"\bобби\b", r"\bобі\b", r"parkour", r"паркур", r"tower\s*of\s*hell", r"escape\b"]},
        "tycoon": {"label": "Тайкуни і симулятори", "icon": "💰", "color": "#eab308",
                   "re": [r"tycoon", r"тайкун", r"simulator", r"симулятор", r"\brobux\b", r"робукс", r"\brich\b", r"millionaire"]},
    },
    "queries_core": ["roblox", "роблокс", "roblox funny moments", "roblox animation"],
    "queries_niches": ["roblox obby", "roblox horror", "roblox brookhaven", "roblox blox fruits", "roblox doors", "roblox tycoon",
                       "roblox simulator", "roblox story", "roblox challenge", "roblox update", "роблокс брукхейвен",
                       "роблокс хоррор", "роблокс українською", "роблокс обби"],
    "shorts_hashtags": ["roblox", "роблокс", "robloxshorts", "robloxmemes", "robloxedit", "robloxfunny"],
    "shorts_queries": ["roblox", "роблокс", "roblox shorts", "roblox meme", "roblox funny", "roblox edit", "roblox animation", "роблокс мем"],
    "stopwords": "roblox роблокс роблоксе robloxshorts rblx",
    "expert": "обі і паркур, хорор (Doors, Piggy), рольові світи (Brookhaven), Blox Fruits, тайкуни і симулятори, анімації, меми, челенджі «Roblox, але…»",
}

FORTNITE: dict[str, Any] = {
    "key": "fortnite",
    "name": "Fortnite",
    "icon": "🪂",
    "group": "gaming",
    "categories": "gaming",
    "match": r"fortnite|фортнайт|фортнайте|\bfn\b",
    "vocab": [r"battle\s?royale|королевская битва|королівська битва", r"\bv-?bucks\b|в-?баксы|в-?бакс", r"victory\s?royale",
              r"zero\s?build", r"\bchapter\s?\d", r"\bseason\s?\d", r"item\s?shop", r"\bskins?\b|\bскин", r"\bemotes?\b|эмоци",
              r"creative\s?map|креатив", r"\bloot\b|лут", r"\bmythic\b|мифическ"],
    "exclude": _exclude_except("fortnite", "фортнайт"),
    "extra_categories": {
        "competitive": {"label": "Кіберспорт і рейтинг", "icon": "🎯", "color": "#ef4444",
                        "re": [r"\branked\b", r"ранкед", r"\bfncs\b", r"tournament", r"турнир", r"турнір", r"cash\s*cup", r"\bpro\s*player",
                               r"\bunreal\b", r"\bchampion"]},
        "skins": {"label": "Скіни і магазин", "icon": "🛍️", "color": "#8b5cf6",
                  "re": [r"\bskins?\b", r"\bскин", r"\bскін", r"item\s*shop", r"магазин", r"v-?bucks", r"в-?бакс", r"\bemotes?\b", r"collab"]},
    },
    "queries_core": ["fortnite", "фортнайт", "fortnite funny moments", "fortnite new season"],
    "queries_niches": ["fortnite zero build", "fortnite ranked", "fortnite tips", "fortnite challenge", "fortnite update",
                       "fortnite creative", "fortnite skins", "fortnite tournament", "фортнайт обновление", "фортнайт українською"],
    "shorts_hashtags": ["fortnite", "фортнайт", "fortniteshorts", "fortnitememes", "fortniteclips"],
    "shorts_queries": ["fortnite", "фортнайт", "fortnite shorts", "fortnite clip", "fortnite meme", "fortnite edit"],
    "stopwords": "fortnite фортнайт фортнайте fortniteshorts fn",
    "expert": "нові сезони й оновлення, Zero Build, рейтингові ігри і турніри, гайди, скіни і магазин, креатив-карти, смішні моменти, челенджі",
}

GTA: dict[str, Any] = {
    "key": "gta",
    "name": "GTA",
    "icon": "🚗",
    "group": "gaming",
    "categories": "gaming",
    "match": r"\bgta\b|\bгта\b|grand\s?theft\s?auto|gta\s?[v5]|gta\s?6|\bgta\s?online|\bfivem\b",
    "vocab": [r"los\s?santos|лос[\s-]?сантос", r"vice\s?city|вайс[\s-]?сити", r"\btrevor\b|тревор", r"\bfranklin\b|франклин",
              r"\bheist\b|ограблени|пограбуван", r"\brp\b|\bрп\b|roleplay", r"\bcops?\b|\bполиц|\bполіц", r"\bcars?\b|машин"],
    "exclude": _exclude_except("gta", "гта"),
    "extra_categories": {
        "rp": {"label": "GTA RP", "icon": "👮", "color": "#3b82f6",
               "re": [r"\brp\b", r"\bрп\b", r"role\s*play", r"\bfivem\b", r"nopixel", r"\bcops?\b", r"\bполиц", r"\bполіц"]},
        "gta6": {"label": "GTA 6", "icon": "6️⃣", "color": "#ec4899", "re": [r"gta\s*(6|vi)\b", r"гта\s*6"]},
    },
    "queries_core": ["gta", "gta 5", "gta 6", "гта"],
    "queries_niches": ["gta rp", "gta online", "gta 5 funny moments", "gta 5 mods", "gta 6 trailer", "gta challenge",
                       "gta 5 story", "гта 5 рп", "гта 5 моды", "гта 6"],
    "shorts_hashtags": ["gta", "gta5", "gta6", "gtarp", "gtaonline", "гта"],
    "shorts_queries": ["gta", "gta 5", "gta 6", "gta shorts", "gta rp funny", "гта 5"],
    "stopwords": "gta гта grand theft auto gta5 gtav",
    "expert": "GTA 6 і новини, RP-сервери, GTA Online, моди, сюжетні відео, смішні моменти, челенджі і трюки",
}

GAMING: dict[str, Any] = {
    "key": "gaming",
    "name": "Ігри (усі)",
    "icon": "🎮",
    "group": "gaming",
    "categories": "gaming",
    "match": r"\bgam(e|es|ing|eplay|er)\b|\bігр[аиуі]\b|\bигр[аыу]\b|геймплей|gameplay|walkthrough|проходжен|прохождени|let'?s\s?play"
             r"|летсплей|" + _OTHER_GAMES,
    "vocab": [r"\bboss\b|\bбосс?\b", r"\blevel\b|\bуровень\b|\bрівень\b", r"\bpvp\b", r"\bspeedrun", r"\bnoob\b|\bнуб\b",
              r"\bpc\b|\bps5\b|\bxbox\b|nintendo|switch", r"\bsteam\b", r"\bmods?\b|\bмоды?\b"],
    "exclude": r"nursery|детские песни|дитячі пісні|cocomelon|\bfull movie\b|\bofficial (music )?video\b.*\b(ft|feat)\b",
    "queries_core": ["gaming", "gameplay", "game", "игры", "ігри"],
    "queries_niches": ["new games", "game review", "horror game", "indie game", "funny gaming moments", "game walkthrough",
                       "speedrun", "game news", "steam games", "mobile games", "ігри українською", "игры обзор"],
    "shorts_hashtags": ["gaming", "gamingshorts", "gamer", "games", "gameplay"],
    "shorts_queries": ["gaming", "gaming shorts", "funny gaming", "gaming meme", "game clip", "игры"],
    "stopwords": "gaming game games gameplay gamer игры игра ігри гра",
    "expert": "огляди і новини ігор, летсплеї і проходження, хорор-ігри, інді, мобільні ігри, спідрани, смішні моменти, гайди, топи і рейтинги",
}

# ---------------------------------------------------------------- неігрові ніші

_NOT_FOR_KIDS_MUSIC = r"nursery|детские песни|дитячі пісні|cocomelon|\bfull movie\b|\bofficial (music )?video\b.*\b(ft|feat)\b"

COOKING: dict[str, Any] = {
    "key": "cooking",
    "name": "Кулінарія",
    "icon": "🍳",
    "group": "lifestyle",
    "categories": "generic",
    "match": r"recipe|cooking|\bcook(s|ed)?\b|baking|\bbake[ds]?\b|рецепт|кулінар|кулинар|готуєм|готуємо|готовим|готовлю|готую"
             r"|выпечк|випічк|\bчиз|\bfood\b|\bчеф\b|\bchef\b|\bmukbang|мукбанг|\basmr\s*cooking",
    "vocab": [r"\bdinner\b|вечер[яі]|ужин", r"\bbreakfast\b|сніданок|завтрак", r"\bcake\b|\bторт", r"\bpasta\b|паст[аи]",
              r"\bsoup\b|\bсуп\b|борщ", r"\bmeat\b|м[ʼ']?ясо|мясо", r"\bchicken\b|курк|курица", r"\bdough\b|тісто|тесто",
              r"\boven\b|духовк", r"air\s?fryer|аерогрил|аэрогрил", r"\bdessert|десерт", r"\bsalad\b|салат"],
    "exclude": _OTHER_GAMES + r"|" + _NOT_FOR_KIDS_MUSIC,
    "extra_categories": {
        "recipes": {"label": "Рецепти", "icon": "📖", "color": "#f97316",
                    "re": [r"recipe", r"рецепт", r"how\s*to\s*(make|cook)", r"як\s*(приготувати|зробити)", r"как\s*(приготовить|сделать)"]},
        "baking": {"label": "Випічка і десерти", "icon": "🧁", "color": "#f472b6",
                   "re": [r"bak(e|ing)", r"випіч", r"выпеч", r"\bcakes?\b", r"\bторт", r"dessert", r"десерт", r"\bbread\b", r"хліб", r"хлеб", r"cookies?"]},
        "street_food": {"label": "Стріт-фуд і ресторани", "icon": "🌮", "color": "#eab308",
                        "re": [r"street\s*food", r"стріт[\s-]?фуд", r"уличн\w*\s*ед", r"restaurant", r"ресторан", r"\bmukbang", r"мукбанг",
                               r"\btrying\b", r"food\s*tour", r"fast\s*food", r"\bmcdonald"]},
        "quick": {"label": "Швидко і просто", "icon": "⏱️", "color": "#22c55e",
                  "re": [r"\b\d+\s*(min|minutes|хв|хвилин|минут)\b", r"\beasy\b", r"\bquick\b", r"швидк", r"быстр", r"простий", r"простой",
                         r"\b3\s*ingredients?\b", r"\bлінив", r"\bленив", r"air\s?fryer", r"аерогрил", r"аэрогрил"]},
    },
    "queries_core": ["recipe", "cooking", "рецепт", "рецепти українською"],
    "queries_niches": ["easy recipes", "dinner recipe", "baking", "cake recipe", "street food", "air fryer recipes",
                       "healthy recipes", "mukbang", "простий рецепт", "що приготувати на вечерю", "рецепт торта",
                       "быстрый рецепт", "что приготовить на ужин"],
    "shorts_hashtags": ["recipe", "cooking", "food", "рецепт", "baking", "foodshorts"],
    "shorts_queries": ["recipe", "cooking shorts", "easy recipe", "рецепт", "food hack", "street food"],
    "stopwords": "recipe recipes cooking cook food рецепт рецепти рецепты готуємо готовим",
    "expert": "рецепти і швидкі страви, випічка і десерти, здорове харчування, стріт-фуд і огляди закладів, мукбанги, кулінарні лайфхаки, челенджі",
}

TECH: dict[str, Any] = {
    "key": "tech",
    "name": "Техніка і гаджети",
    "icon": "📱",
    "group": "lifestyle",
    "categories": "generic",
    "match": r"\btech\b|iphone|айфон|android|андроїд|андроид|samsung|самсунг|smartphone|смартфон|laptop|ноутбук|гаджет|gadget"
             r"|\bgpu\b|\brtx\s?\d|\bcpu\b|процесор|процессор|\bpc\s?build|збірка\s?пк|сборка\s?пк|macbook|ipad|pixel\s?\d|xiaomi|сяоми",
    "vocab": [r"\bapple\b|еппл|эпл", r"\bbattery\b|батаре|акумулятор|аккумулятор", r"\bcamera\b|камер", r"\bspecs?\b|характеристик",
              r"\bbenchmark|бенчмарк|тест\s?продуктив", r"\bchip\b|\bчип\b", r"\bai\b|нейромереж|нейросет|chatgpt", r"\bunbox|розпаков|распаков",
              r"\bwindows\b|\bmacos\b|\bios\b", r"\bheadphones?\b|навушник|наушник", r"\bmonitor\b|монітор|монитор"],
    "exclude": _NOT_FOR_KIDS_MUSIC,
    "extra_categories": {
        "phones": {"label": "Смартфони", "icon": "📱", "color": "#3b82f6",
                   "re": [r"iphone", r"айфон", r"android", r"андро", r"smartphone", r"смартфон", r"samsung", r"galaxy", r"pixel", r"xiaomi", r"сяоми"]},
        "pc": {"label": "ПК і комплектуючі", "icon": "🖥️", "color": "#a855f7",
               "re": [r"\bpc\b", r"\bпк\b", r"\bgpu\b", r"\brtx\b", r"\bcpu\b", r"процесор", r"процессор", r"відеокарт", r"видеокарт",
                      r"\bbuild\b", r"збірк", r"сборк", r"laptop", r"ноутбук", r"macbook"]},
        "ai_tools": {"label": "AI і софт", "icon": "🤖", "color": "#14b8a6",
                     "re": [r"\bai\b", r"нейромереж", r"нейросет", r"chatgpt", r"\bgpt\b", r"claude", r"gemini", r"\bapps?\b", r"застосунк",
                            r"приложени", r"\bsoftware\b", r"windows", r"macos", r"\bios\s*\d"]},
    },
    "queries_core": ["tech review", "smartphone review", "огляд смартфона", "обзор смартфона"],
    "queries_niches": ["iphone review", "android phone review", "best budget phone", "pc build", "gaming laptop review",
                       "rtx review", "ai tools", "tech news", "unboxing", "apple event", "огляд ноутбука", "збірка пк",
                       "сборка пк", "обзор iphone"],
    "shorts_hashtags": ["tech", "techshorts", "iphone", "gadgets", "smartphone", "техника"],
    "shorts_queries": ["tech", "tech shorts", "iphone tips", "gadget", "pc setup", "смартфон"],
    "stopwords": "tech review обзор огляд",
    "expert": "огляди смартфонів і ноутбуків, збірки ПК і комплектуючі, порівняння, розпаковки, AI-інструменти і софт, новини техніки, лайфхаки",
}

FITNESS: dict[str, Any] = {
    "key": "fitness",
    "name": "Фітнес і спорт",
    "icon": "💪",
    "group": "lifestyle",
    "categories": "generic",
    "match": r"workout|fitness|фітнес|фитнес|\bgym\b|спортзал|тренуван|тренировк|exercis|вправ[аиу]|упражнени|calisthenics"
             r"|бодибилд|бодібілд|bodybuild|\bабс\b|\babs\b|\bcardio\b|кардіо|кардио|\bsquats?\b|присідан|приседани|push[\s-]?ups?|віджиман|отжимани",
    "vocab": [r"\bmuscles?\b|м[ʼ']?яз|мышц", r"\bprotein\b|протеїн|протеин", r"\bdiet\b|дієт|диет", r"\bweight\b|вага|вес\b",
              r"\bfat\b|жир", r"\bcalories?\b|калорі|калори", r"\bbench\b|жим", r"\bdeadlift|станов", r"\bstretch|розтяжк|растяжк",
              r"\byoga\b|йог"],
    "exclude": _OTHER_GAMES + r"|" + _NOT_FOR_KIDS_MUSIC,
    "extra_categories": {
        "home_workout": {"label": "Тренування вдома", "icon": "🏠", "color": "#22c55e",
                         "re": [r"home\s*workout", r"at\s*home", r"вдома", r"дома\b", r"no\s*equipment", r"без\s*інвентар", r"без\s*инвентар",
                                r"\b\d+\s*(min|minutes|хв|минут)\b"]},
        "nutrition": {"label": "Харчування", "icon": "🥗", "color": "#eab308",
                      "re": [r"\bdiet", r"дієт", r"диет", r"nutrition", r"харчуван", r"питани", r"protein", r"протеїн", r"протеин", r"calor", r"калор",
                             r"what\s*i\s*eat"]},
        "transformation": {"label": "Трансформації", "icon": "🔥", "color": "#ef4444",
                           "re": [r"transformation", r"трансформац", r"before\s*(and|&)\s*after", r"до\s*і\s*після", r"до\s*и\s*после",
                                  r"\blost\s*\d+", r"схуд", r"похуд", r"\b\d+\s*days?\b", r"\b\d+\s*днів\b", r"\b\d+\s*дней\b"]},
    },
    "queries_core": ["workout", "fitness", "тренування", "тренировка"],
    "queries_niches": ["home workout", "gym workout", "abs workout", "fat loss", "muscle gain", "calisthenics",
                       "fitness transformation", "what i eat in a day", "yoga", "тренування вдома", "тренировка дома", "похудение"],
    "shorts_hashtags": ["fitness", "gym", "workout", "gymtok", "фітнес", "тренировка"],
    "shorts_queries": ["fitness", "gym shorts", "workout tips", "gym motivation", "тренування", "тренировка"],
    "stopwords": "workout fitness gym тренування тренировка фітнес фитнес",
    "expert": "тренування вдома і в залі, схуднення і набір маси, харчування, трансформації «до і після», калістеніка, йога, мотивація і поради",
}

PROFILES: dict[str, dict[str, Any]] = {p["key"]: p for p in (MINECRAFT, ROBLOX, FORTNITE, GTA, GAMING, COOKING, TECH, FITNESS)}
DEFAULT_NICHE = "minecraft"


CUSTOM_KEY = "custom"


def _clean_list(v) -> list[str]:
    if isinstance(v, str):
        v = re.split(r"[\n,]+", v)
    return [x.strip() for x in (v or []) if isinstance(x, str) and x.strip()][:60]


def build_custom(cfg: dict | None) -> dict[str, Any] | None:
    """Власна ніша з налаштувань: назва, ключові слова, пошукові запити, хештеги, слова-винятки.

    Ключові слова — це ознаки теми: відео, де вони є в назві, тегах чи описі, вважаються «своїми».
    """
    cfg = cfg or {}
    keywords = _clean_list(cfg.get("keywords"))
    if not keywords:
        return None
    queries = _clean_list(cfg.get("queries")) or keywords
    hashtags = ([h.lstrip("#").replace(" ", "") for h in _clean_list(cfg.get("hashtags"))]
                or [k.replace(" ", "").lower() for k in keywords[:6]])
    exclude = _clean_list(cfg.get("exclude"))
    name = str(cfg.get("name") or keywords[0]).strip()[:60]

    def word(k: str) -> str:
        # ціле слово/фраза; пробіли між словами — будь-які
        return r"(?<!\w)" + r"\s*".join(re.escape(w) for w in k.split()) + r"(?!\w)"

    return {
        "key": CUSTOM_KEY,
        "name": name,
        "icon": str(cfg.get("icon") or "✨")[:4],
        "group": "custom",
        "categories": cfg.get("categories") if cfg.get("categories") in ("gaming", "generic", "minecraft") else "generic",
        "match": "|".join(word(k) for k in keywords),
        "vocab": [],
        "exclude": "|".join(word(k) for k in exclude) if exclude else "",
        "queries_core": queries[:4],
        "queries_niches": queries[4:],
        "shorts_hashtags": hashtags[:10],
        "shorts_queries": (keywords[:4] + queries[:6])[:10],
        "stopwords": " ".join(w.lower() for k in keywords for w in k.split()),
        "expert": str(cfg.get("description") or "").strip()[:600] or f"усі формати відео в ніші «{name}»",
    }


def get(key: str | None) -> dict[str, Any]:
    """Профіль за ключем; невідомий ключ (чи порожня власна ніша) — профіль за замовчуванням."""
    if key == CUSTOM_KEY:
        try:
            from .config import get_setting
            prof = build_custom(get_setting("custom_niche"))
        except Exception:  # noqa: BLE001
            prof = None
        if prof:
            return prof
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
    if _active_cache.get("profile") is None or _active_cache.get("profile_key") != active_key():
        _active_cache["profile"] = get(active_key())
        _active_cache["profile_key"] = active_key()
    return _active_cache["profile"]


def invalidate() -> None:
    _active_cache.update(key=None, profile=None, profile_key=None)


def compile_match(profile: dict) -> re.Pattern:
    return re.compile(profile["match"], re.IGNORECASE)


def profiles_meta() -> list[dict]:
    """Короткий список профілів для інтерфейсу (разом із «Своя ніша»)."""
    out = [{"key": p["key"], "name": p["name"], "icon": p.get("icon", ""), "group": p.get("group", "")} for p in PROFILES.values()]
    out.append({"key": CUSTOM_KEY, "name": "Своя ніша", "icon": "✨", "group": "custom"})
    return out
