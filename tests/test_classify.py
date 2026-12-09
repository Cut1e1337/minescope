from minescope.classify import classify, detect_language, detect_short, parse_music, title_features, tokenize


def test_minecraft_categories():
    cats, primary = classify("I Survived 100 Days in Minecraft Hardcore")
    assert primary == "hardcore"
    assert "survival" in cats


def test_music_from_youtube_category():
    _, primary = classify("Untitled", yt_category="Music")
    assert primary == "music"


def test_unknown_title_is_other():
    assert classify("asdf qwerty") == (["other"], "other")


def test_language_detection():
    assert detect_language("Я побудував будинок у Майнкрафті") == "uk"
    assert detect_language("Я построил дом в Майнкрафте") == "ru"
    assert detect_language("I built the biggest house in the world") == "en"
    assert detect_language("Sobreviví 100 días en el mundo") == "es"
    assert detect_language("anything", hint="pt-BR") == "pt"


def test_detect_short():
    assert detect_short(45)
    assert detect_short(170, title="Wait for it #shorts")
    assert not detect_short(600)
    assert detect_short(None, url="https://www.youtube.com/shorts/abc")


def test_parse_music_header_and_library():
    desc = "Cool video!\nMusic: C418 - Sweden\nSubscribe on TikTok\n\nNCS release"
    m = parse_music(desc)
    assert m["tracks"] == ["C418 - Sweden"]
    assert "NCS (NoCopyrightSounds)" in m["libraries"]


def test_parse_music_ignores_junk():
    assert parse_music("Music: my TikTok @someone")["tracks"] == []


def test_title_features():
    f = title_features("Minecraft, but I'm TINY?!")
    assert f["mentions_topic"] is True
    assert f["question"] and f["exclaim"]
    assert f["caps_words"] == 1


def test_tokenize_drops_stopwords_and_topic():
    assert tokenize("The SECRET base in Minecraft #shorts") == ["secret", "base"]
