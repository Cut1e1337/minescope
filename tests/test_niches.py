import pytest

from minescope import niches
from minescope.classify import categories_meta, classify, mc_score, niche_match, tokenize


def test_profiles_are_complete():
    required = {"key", "name", "match", "queries_core", "shorts_hashtags", "expert"}
    for key, p in niches.PROFILES.items():
        assert required <= set(p), key
        assert p["key"] == key
        assert p["queries_core"], key


def test_meta_lists_custom():
    keys = [p["key"] for p in niches.profiles_meta()]
    assert keys[0] == "minecraft"
    assert keys[-1] == niches.CUSTOM_KEY


def test_unknown_key_falls_back_to_default():
    assert niches.get("nope")["key"] == niches.DEFAULT_NICHE


@pytest.mark.parametrize("key,title", [
    ("minecraft", "I spent 100 days in Minecraft"),
    ("roblox", "Roblox obby but every second"),
    ("fortnite", "Fortnite Chapter 6 new season"),
    ("gta", "GTA 6 trailer reaction"),
    ("cooking", "Easy 10 minute pasta recipe"),
    ("tech", "iPhone 18 Pro review"),
    ("fitness", "20 min home workout"),
])
def test_relevance_per_profile(key, title):
    p = niches.get(key)
    assert mc_score(title, profile=p) == 2


def test_other_games_are_excluded():
    assert mc_score("ROBLOX but I'm a noob", profile=niches.get("minecraft")) == -1
    assert mc_score("Minecraft 100 days", profile=niches.get("roblox")) == -1


def test_weak_vocabulary_hint():
    assert mc_score("creeper vs enderman", profile=niches.get("minecraft")) == 1


def test_build_custom_requires_keywords():
    assert niches.build_custom({"name": "Empty"}) is None
    assert niches.build_custom({}) is None


def test_build_custom_profile():
    p = niches.build_custom({"name": "Шахи", "keywords": "chess, шахи\nmagnus carlsen", "exclude": ["sponsor"]})
    assert p["key"] == niches.CUSTOM_KEY and p["name"] == "Шахи"
    assert mc_score("Magnus   Carlsen wins again", profile=p) == 2
    assert mc_score("chessboard painting", profile=p) == 0  # ціле слово, а не частина
    assert mc_score("Huge sponsor reveal", profile=p) == -1
    assert p["shorts_hashtags"][:2] == ["chess", "шахи"]


def test_switching_niche_changes_categories(niche):
    assert "redstone" in {c["key"] for c in categories_meta()}
    niche("roblox")
    keys = [c["key"] for c in categories_meta()]
    assert keys[:2] == ["obby", "tycoon"]
    assert "redstone" not in keys
    assert classify("Tower of Hell obby speedrun")[1] == "obby"


def test_switching_niche_changes_topic_and_stopwords(niche):
    niche("cooking")
    assert niche_match("best pasta recipe")
    assert not niche_match("minecraft house")
    assert tokenize("Easy chocolate cake recipe") == ["easy", "chocolate", "cake"]


def test_custom_niche_becomes_active(niche):
    p = niche(niches.CUSTOM_KEY, {"name": "Шахи", "keywords": ["chess"]})
    assert p["name"] == "Шахи"
    assert niches.active_key() == niches.CUSTOM_KEY
