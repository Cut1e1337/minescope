"""Отримання даних з YouTube: yt-dlp (без ключа) і, за бажанням, YouTube Data API v3."""
from __future__ import annotations

import base64
import datetime as dt
import logging
import re
import threading
import time
from urllib.parse import parse_qs, quote, urlparse

import httpx

from .classify import classify, detect_language, detect_short, parse_music

log = logging.getLogger("minescope.youtube")

PERIODS = {
    "day": {"label": "24 години", "seconds": 86400, "upload": 2},
    "week": {"label": "Тиждень", "seconds": 7 * 86400, "upload": 3},
    "month": {"label": "Місяць", "seconds": 30 * 86400, "upload": 4},
    "year": {"label": "Рік", "seconds": 365 * 86400, "upload": 5},
    "all": {"label": "Весь час", "seconds": None, "upload": None},
}

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)


class YouTubeError(Exception):
    pass


# ---------------------------------------------------------------- параметр пошуку sp

def _varint(n: int) -> bytes:
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def sp_param(sort: int | None = 3, upload: int | None = None, type_: int | None = 1, duration: int | None = None) -> str:
    """Кодує фільтри пошуку YouTube (protobuf → base64).

    sort: 0 релевантність, 3 перегляди. upload: 2 сьогодні, 3 тиждень, 4 місяць, 5 рік.
    type_: 1 відео, 9 Shorts. duration: 1 <4 хв, 3 4–20 хв, 2 >20 хв.
    """
    f = b""
    if upload:
        f += b"\x08" + _varint(upload)
    if type_:
        f += b"\x10" + _varint(type_)
    if duration:
        f += b"\x18" + _varint(duration)
    m = b""
    if sort is not None:
        m += b"\x08" + _varint(sort)
    if f:
        m += b"\x12" + _varint(len(f)) + f
    return base64.b64encode(m).decode()


# ---------------------------------------------------------------- yt-dlp

_tl = threading.local()

_FLAT_OPTS = {
    "extract_flat": "in_playlist",
    "quiet": True,
    "no_warnings": True,
    "skip_download": True,
    "ignoreerrors": False,
    "socket_timeout": 20,
    "extractor_args": {"youtubetab": {"approximate_date": ["true"]}},
}
_FULL_OPTS = {
    "quiet": True,
    "no_warnings": True,
    "skip_download": True,
    "ignore_no_formats_error": True,
    "noplaylist": True,
    "socket_timeout": 20,
    "extractor_args": {"youtube": {"player_skip": ["js"], "skip": ["dash", "hls", "translated_subs"]}},
}


# ---------------------------------------------------------------- музика з блоку «Music» на сторінці відео
# yt-dlp і так завантажує сторінку відео (ytInitialData), але блок «Music» (трек + виконавець, звук Shorts)
# не розбирає. Перехоплюємо ці дані без жодного додаткового запиту.
_page_music: dict[str, list[dict]] = {}


def _music_cards(data) -> list[dict]:
    out: list[dict] = []

    def walk(o, depth=0):
        if depth > 40 or len(out) >= 10:
            return
        if isinstance(o, dict):
            h = o.get("horizontalCardListRenderer")
            if isinstance(h, dict):
                hdr = ((h.get("header") or {}).get("richListHeaderRenderer") or {}).get("title") or {}
                ht = hdr.get("simpleText") or "".join(r.get("text", "") for r in hdr.get("runs") or [])
                if ht.strip().lower() in ("music", "музика", "музыка", "música", "musik", "musique"):
                    for c in h.get("cards") or []:
                        vm = c.get("videoAttributeViewModel") or {}
                        title = vm.get("title")
                        if isinstance(title, dict):
                            title = title.get("content")
                        artist = vm.get("subtitle")
                        if isinstance(artist, dict):
                            artist = artist.get("content")
                        if title:
                            vid = (((vm.get("onTap") or {}).get("innertubeCommand") or {}).get("watchEndpoint") or {}).get("videoId")
                            out.append({"title": str(title).strip(), "artist": (str(artist).strip() if artist else None), "video_id": vid})
            for v in o.values():
                if isinstance(v, (dict, list)):
                    walk(v, depth + 1)
        elif isinstance(o, list):
            for v in o:
                if isinstance(v, (dict, list)):
                    walk(v, depth + 1)

    walk(data)
    return out


def _install_music_hook() -> None:
    try:
        from yt_dlp.extractor.youtube._video import YoutubeIE
    except Exception:  # noqa: BLE001
        try:
            from yt_dlp.extractor.youtube import YoutubeIE
        except Exception as e:  # noqa: BLE001
            log.warning("music hook: %s", e)
            return
    orig = getattr(YoutubeIE, "_download_initial_data", None)
    if orig is None or getattr(orig, "_minescope", False):
        if orig is None:
            log.warning("music hook: yt-dlp змінився, блок Music недоступний")
        return

    def wrapped(self, video_id, *a, **k):
        d = orig(self, video_id, *a, **k)
        try:
            cards = _music_cards(d)
            if len(_page_music) > 2000:
                _page_music.clear()
            _page_music[video_id] = cards
        except Exception as e:  # noqa: BLE001
            log.debug("music cards %s: %s", video_id, e)
        return d

    wrapped._minescope = True
    YoutubeIE._download_initial_data = wrapped


def _merge_music(vid: str, desc: str) -> dict:
    music = parse_music(desc)
    cards = _page_music.pop(vid, None) or []
    yt = []
    for c in cards:
        if c["artist"] and c["artist"].lower() not in c["title"].lower():
            yt.append(f"{c['artist']} - {c['title']}")
        else:
            yt.append(c["title"])
    if yt:
        from .classify import track_key
        keys = {track_key(t) for t in yt}
        music["tracks"] = (yt + [t for t in music["tracks"] if track_key(t) not in keys])[:6]
    music["yt_tracks"] = yt
    music["yt_track_ids"] = [c.get("video_id") for c in cards]
    return music


def _ydl(kind: str, **extra):
    import yt_dlp

    _install_music_hook()
    key = (kind, tuple(sorted(extra.items())))
    cache = getattr(_tl, "ydl", None)
    if cache is None:
        cache = _tl.ydl = {}
    y = cache.get(key)
    if y is None:
        opts = dict(_FLAT_OPTS if kind == "flat" else _FULL_OPTS)
        opts.update(extra)
        y = yt_dlp.YoutubeDL(opts)
        cache[key] = y
    return y


def _extract(kind: str, url: str, retries: int = 2, **extra) -> dict:
    import yt_dlp

    last = None
    for attempt in range(retries + 1):
        try:
            return _ydl(kind, **extra).extract_info(url, download=False) or {}
        except yt_dlp.utils.DownloadError as e:
            msg = str(e)
            last = e
            if any(s in msg for s in ("Private video", "Video unavailable", "removed", "members-only", "This video is not available",
                                      "confirm your age", "Sign in to confirm your age")):
                raise YouTubeError(_friendly(msg)) from e
            if "does not have a" in msg and "tab" in msg:
                raise YouTubeError(_friendly(msg)) from e
            if "confirm you" in msg and "bot" in msg:
                raise YouTubeError("YouTube тимчасово обмежив запити (перевірка на бота). Зачекай 15–30 хв або додай API-ключ у Налаштуваннях.") from e
            time.sleep(1.5 * (attempt + 1))
        except Exception as e:  # мережеві та інші помилки
            last = e
            time.sleep(1.5 * (attempt + 1))
    raise YouTubeError(_friendly(str(last)))


def _friendly(msg: str) -> str:
    msg = re.sub(r"^ERROR:\s*", "", msg or "")
    msg = re.sub(r"\[youtube[^\]]*\]\s*[\w-]+:\s*", "", msg)
    if "Private video" in msg:
        return "Це приватне відео."
    if "Video unavailable" in msg or "not available" in msg:
        return "Відео недоступне (видалене або обмежене)."
    if "confirm your age" in msg:
        return "Відео з віковим обмеженням — YouTube не віддає дані без входу."
    if "timed out" in msg.lower() or "getaddrinfo" in msg or "connection" in msg.lower():
        return "Немає зʼєднання з YouTube. Перевір інтернет."
    return msg[:300] or "Невідома помилка YouTube."


def _thumb(video_id: str) -> str:
    return f"https://i.ytimg.com/vi/{video_id}/mqdefault.jpg"


def norm_flat(e: dict, views_exact: bool = True) -> dict | None:
    vid = e.get("id")
    if not vid or len(vid) != 11:
        return None
    title = e.get("title") or ""
    if not title or title in ("[Private video]", "[Deleted video]"):
        return None
    url = e.get("url") or ""
    duration = int(e["duration"]) if e.get("duration") else None
    ts = e.get("timestamp") or e.get("release_timestamp")
    desc = e.get("description") or ""
    cats, primary = classify(title, None, desc)
    if e.get("live_status") in ("is_live", "is_upcoming"):
        return None
    return {
        "id": vid,
        "title": title,
        "description": desc,
        "channel_id": e.get("channel_id"),
        "channel_title": e.get("channel") or e.get("uploader"),
        "channel_verified": bool(e.get("channel_is_verified")),
        "channel_handle": e.get("uploader_id"),
        "published_at": int(ts) if ts else None,
        "published_exact": 0,
        "duration": duration,
        "view_count": e.get("view_count"),
        "views_exact": 1 if views_exact else 0,
        "categories": cats,
        "primary_cat": primary,
        "language": detect_language(title),
        "is_short": int(detect_short(duration, url, title, desc)),
        "is_music": int("music" in cats),
    }


def search(query: str, period: str = "week", limit: int = 60) -> list[dict]:
    """Відео за запитом, відсортовані за переглядами, з фільтром дати завантаження."""
    p = PERIODS[period]
    sp = sp_param(sort=3, upload=p["upload"], type_=1)
    url = f"https://www.youtube.com/results?search_query={quote(query)}&sp={quote(sp)}"
    info = _extract("flat", url, playlistend=limit)
    out = []
    for e in info.get("entries") or []:
        n = norm_flat(e or {}, views_exact=True)
        if n:
            out.append(n)
    return out


def search_shorts(query: str, limit: int = 40, period: str | None = None) -> list[dict]:
    """Shorts за запитом, за переглядами; period (week/month) — лише свіжі."""
    # Фільтр «Shorts» (type 9) YouTube більше не віддає — шукаємо «відео до 4 хв» і лишаємо вертикальні Shorts
    upload = PERIODS[period]["upload"] if period in PERIODS else None
    sp = sp_param(sort=3, upload=upload, type_=1, duration=1)
    url = f"https://www.youtube.com/results?search_query={quote(query)}&sp={quote(sp)}"
    info = _extract("flat", url, playlistend=limit * 2)
    out = []
    for e in info.get("entries") or []:
        e = e or {}
        n = norm_flat(e, views_exact=True)
        if n and ("/shorts/" in (e.get("url") or "") or n["is_short"] or (n.get("duration") or 999) <= 180):
            n["is_short"] = 1
            out.append(n)
    return out[:limit]


def hashtag_shorts(tag: str, limit: int = 40) -> list[dict]:
    url = f"https://www.youtube.com/hashtag/{quote(tag)}/shorts"
    info = _extract("flat", url, playlistend=limit)
    out = []
    for e in info.get("entries") or []:
        n = norm_flat(e or {}, views_exact=False)
        if n:
            n["is_short"] = 1
            out.append(n)
    return out


def _ts_from_info(info: dict) -> tuple[int | None, int]:
    ts = info.get("timestamp") or info.get("release_timestamp")
    if ts:
        return int(ts), 1
    ud = info.get("upload_date")
    if ud and len(ud) == 8:
        d = dt.datetime.strptime(ud, "%Y%m%d").replace(tzinfo=dt.timezone.utc)
        return int(d.timestamp()) + 12 * 3600, 0
    return None, 0


def _audio_tracks(info: dict) -> dict | None:
    """Мови аудіодоріжок (дубляж). Великі канали додають автодубляж — відео показується глядачам їхньою мовою."""
    langs: set[str] = set()
    orig = None
    for f in info.get("formats") or []:
        if f.get("acodec") in (None, "none") or not f.get("language"):
            continue
        lang = str(f["language"]).split("-")[0].lower()
        langs.add(lang)
        note = (f.get("format_note") or "").lower()
        if (f.get("language_preference") or 0) >= 10 or "original" in note or "оригин" in note:
            orig = lang
    if len(langs) < 2:
        return None
    return {"original": orig, "langs": sorted(langs)}


def norm_full(info: dict) -> dict:
    vid = info.get("id")
    title = info.get("title") or ""
    desc = info.get("description") or ""
    tags = info.get("tags") or []
    yt_cat = (info.get("categories") or [None])[0]
    cats, primary = classify(title, tags, desc, yt_cat)
    ts, exact = _ts_from_info(info)
    duration = int(info["duration"]) if info.get("duration") else None
    is_short = detect_short(duration, info.get("webpage_url") or "", title, desc, info.get("media_type"), info.get("aspect_ratio"))
    if is_short and "music" in cats and not re.search(r"song|песн|пісн|music|музык|музик|parod|пароди", title, re.I):
        cats = [c for c in cats if c != "music"] or ["other"]
        primary = cats[0]
    music = _merge_music(vid, desc)
    return {
        "id": vid,
        "title": title,
        "description": desc,
        "channel_id": info.get("channel_id"),
        "channel_title": info.get("channel") or info.get("uploader"),
        "published_at": ts,
        "published_exact": exact,
        "duration": duration,
        "view_count": info.get("view_count"),
        "views_exact": 1,
        "like_count": info.get("like_count"),
        "comment_count": info.get("comment_count"),
        "tags": tags[:40],
        "categories": cats,
        "primary_cat": primary,
        "yt_category": yt_cat,
        "language": detect_language(title, info.get("language")),
        "is_short": int(is_short),
        "is_music": int("music" in cats),
        "music": music,
        "chapters": len(info.get("chapters") or []),
        "audio_tracks": _audio_tracks(info),
        "enriched_at": int(time.time()),
        "_channel": {
            "id": info.get("channel_id"),
            "title": info.get("channel") or info.get("uploader"),
            "handle": info.get("uploader_id"),
            "subscribers": info.get("channel_follower_count"),
            "verified": 1 if info.get("channel_is_verified") else None,
        },
        "_raw": info,
    }


def video_details(video_id: str) -> dict:
    info = _extract("full", f"https://www.youtube.com/watch?v={video_id}", retries=1)
    if not info.get("id"):
        raise YouTubeError("Не вдалося отримати дані відео.")
    return norm_full(info)


def _pick_avatar(thumbs: list[dict]) -> str | None:
    best = None
    for t in thumbs or []:
        w, h = t.get("width"), t.get("height")
        tid = str(t.get("id") or "")
        if tid == "avatar_uncropped" or (w and h and w == h):
            if best is None or (w or 0) < (best.get("width") or 10**6) and (w or 0) >= 88:
                best = t
    return best.get("url") if best else None


def channel_info(channel: str, limit: int = 30, tab: str = "videos") -> dict:
    """Дані каналу + останні відео з вкладки (videos/shorts)."""
    if channel.startswith("UC") and len(channel) == 24:
        base = f"https://www.youtube.com/channel/{channel}"
    elif channel.startswith("@"):
        base = f"https://www.youtube.com/{channel}"
    else:
        base = channel.rstrip("/")
        base = re.sub(r"/(videos|shorts|streams|featured|about|playlists|community)$", "", base)
    # канали лише з Shorts (або лише з довгими) не мають потрібної вкладки — пробуємо інші
    tabs = [tab] + [t for t in ("videos", "shorts", "streams") if t != tab]
    info, used = None, tab
    for t in tabs:
        try:
            info = _extract("flat", f"{base}/{t}", playlistend=limit)
            used = t
            break
        except YouTubeError as e:
            if "does not have a" not in str(e) or t == tabs[-1]:
                raise
    entries = []
    for e in info.get("entries") or []:
        n = norm_flat(e or {}, views_exact=False)
        if n:
            if used == "shorts":
                n["is_short"] = 1
            n["channel_id"] = n.get("channel_id") or info.get("channel_id")
            n["channel_title"] = n.get("channel_title") or info.get("channel")
            entries.append(n)
    return {
        "id": info.get("channel_id") or info.get("id"),
        "title": info.get("channel") or (info.get("title") or "").replace(" - Videos", "").replace(" - Shorts", ""),
        "handle": info.get("uploader_id"),
        "subscribers": info.get("channel_follower_count"),
        "avatar": _pick_avatar(info.get("thumbnails") or []),
        "description": (info.get("description") or "")[:1500],
        "url": info.get("channel_url") or base,
        "videos": entries,
        "tab": used,
    }


# ---------------------------------------------------------------- субтитри

def fetch_transcript(raw_info: dict, max_chars: int = 60000) -> dict | None:
    """Субтитри мовою оригіналу (ручні або автоматичні). Повертає {'lang', 'segments': [(t, text)]}."""
    subs = raw_info.get("subtitles") or {}
    auto = raw_info.get("automatic_captions") or {}
    lang = (raw_info.get("language") or "").split("-")[0]
    candidates = []
    for k in subs:
        if k == "live_chat":
            continue
        if lang and k.split("-")[0] == lang:
            candidates.insert(0, ("manual", k, subs[k]))
        else:
            candidates.append(("manual", k, subs[k]))
    orig = [k for k in auto if k.endswith("-orig")]
    for k in orig:
        candidates.insert(0 if not subs else len(candidates), ("auto", k, auto[k]))
    if lang and lang in auto:
        candidates.append(("auto", lang, auto[lang]))
    for kind, key, fmts in candidates:
        j = next((f for f in fmts if f.get("ext") == "json3"), None)
        if not j:
            continue
        try:
            r = httpx.get(j["url"], timeout=25, headers={"User-Agent": UA})
            r.raise_for_status()
            data = r.json()
        except Exception as e:  # noqa: BLE001
            log.warning("subs fetch failed: %s", e)
            continue
        segs = []
        total = 0
        for ev in data.get("events") or []:
            text = "".join(s.get("utf8", "") for s in ev.get("segs") or []).replace("\n", " ").strip()
            if not text:
                continue
            segs.append((round((ev.get("tStartMs") or 0) / 1000, 1), text))
            total += len(text)
            if total > max_chars:
                break
        if segs:
            return {"lang": key.replace("-orig", ""), "kind": kind, "segments": segs}
    return None


def download_thumbnail(video_id: str) -> bytes | None:
    for name in ("maxresdefault", "sddefault", "hqdefault"):
        try:
            r = httpx.get(f"https://i.ytimg.com/vi/{video_id}/{name}.jpg", timeout=15, headers={"User-Agent": UA})
            if r.status_code == 200 and len(r.content) > 3000:
                return r.content
        except Exception:  # noqa: BLE001
            continue
    return None


# ---------------------------------------------------------------- посилання

_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")


def parse_link(text: str) -> tuple[str, str] | None:
    """('video', id) | ('channel', url_or_id) | None."""
    s = (text or "").strip()
    if not s:
        return None
    if _ID_RE.match(s):
        return ("video", s)
    if s.startswith("@") and " " not in s:
        return ("channel", s)
    if s.startswith("UC") and len(s) == 24:
        return ("channel", s)
    if not re.match(r"^https?://", s):
        s = "https://" + s
    try:
        u = urlparse(s)
    except ValueError:
        return None
    host = (u.netloc or "").lower().replace("www.", "").replace("m.", "")
    path = u.path or ""
    if host == "youtu.be":
        vid = path.strip("/").split("/")[0]
        return ("video", vid) if _ID_RE.match(vid) else None
    if host.endswith("youtube.com") or host == "youtube-nocookie.com":
        qs = parse_qs(u.query)
        if "v" in qs and _ID_RE.match(qs["v"][0]):
            return ("video", qs["v"][0])
        m = re.match(r"^/(shorts|live|embed|v)/([A-Za-z0-9_-]{11})", path)
        if m:
            return ("video", m.group(2))
        m = re.match(r"^/(@[^/]+)", path)
        if m:
            return ("channel", f"https://www.youtube.com/{m.group(1)}")
        m = re.match(r"^/channel/(UC[A-Za-z0-9_-]{22})", path)
        if m:
            return ("channel", m.group(1))
        m = re.match(r"^/(c|user)/([^/]+)", path)
        if m:
            return ("channel", f"https://www.youtube.com/{m.group(1)}/{m.group(2)}")
    return None


# ---------------------------------------------------------------- YouTube Data API v3 (необовʼязково)

API = "https://www.googleapis.com/youtube/v3"
YT_CATEGORY = {
    "1": "Film & Animation", "2": "Autos & Vehicles", "10": "Music", "15": "Pets & Animals", "17": "Sports",
    "19": "Travel & Events", "20": "Gaming", "22": "People & Blogs", "23": "Comedy", "24": "Entertainment",
    "25": "News & Politics", "26": "Howto & Style", "27": "Education", "28": "Science & Technology",
}


def _iso_duration(s: str | None) -> int | None:
    if not s:
        return None
    m = re.match(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", s)
    if not m:
        return None
    d, h, mi, se = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + se


def _iso_ts(s: str | None) -> int | None:
    if not s:
        return None
    try:
        return int(dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp())
    except ValueError:
        return None


def api_check(key: str) -> tuple[bool, str]:
    try:
        r = httpx.get(f"{API}/videos", params={"part": "id", "id": "dQw4w9WgXcQ", "key": key}, timeout=15)
    except Exception as e:  # noqa: BLE001
        return False, f"Немає зʼєднання: {e}"
    if r.status_code == 200:
        return True, "Ключ працює"
    try:
        msg = r.json()["error"]["message"]
    except Exception:  # noqa: BLE001
        msg = r.text[:200]
    return False, msg


def api_videos(ids: list[str], key: str) -> list[dict]:
    out = []
    for i in range(0, len(ids), 50):
        chunk = ids[i:i + 50]
        r = httpx.get(
            f"{API}/videos",
            params={"part": "snippet,statistics,contentDetails", "id": ",".join(chunk), "key": key, "maxResults": 50},
            timeout=25,
        )
        if r.status_code != 200:
            raise YouTubeError(f"YouTube API: {r.status_code} {r.text[:200]}")
        for it in r.json().get("items", []):
            sn, st, cd = it.get("snippet", {}), it.get("statistics", {}), it.get("contentDetails", {})
            title = sn.get("title") or ""
            desc = sn.get("description") or ""
            tags = sn.get("tags") or []
            yt_cat = YT_CATEGORY.get(str(sn.get("categoryId")), None)
            cats, primary = classify(title, tags, desc, yt_cat)
            duration = _iso_duration(cd.get("duration"))
            out.append({
                "id": it["id"],
                "title": title,
                "description": desc,
                "channel_id": sn.get("channelId"),
                "channel_title": sn.get("channelTitle"),
                "published_at": _iso_ts(sn.get("publishedAt")),
                "published_exact": 1,
                "duration": duration,
                "view_count": int(st["viewCount"]) if "viewCount" in st else None,
                "views_exact": 1,
                "like_count": int(st["likeCount"]) if "likeCount" in st else None,
                "comment_count": int(st["commentCount"]) if "commentCount" in st else None,
                "tags": tags[:40],
                "categories": cats,
                "primary_cat": primary,
                "yt_category": yt_cat,
                "language": detect_language(title, sn.get("defaultAudioLanguage") or sn.get("defaultLanguage")),
                "is_music": int("music" in cats),
                "music": parse_music(desc),
                "enriched_at": int(time.time()),
                "_duration_short_hint": duration is not None and duration <= 60,
            })
    return out


def api_channels(ids: list[str], key: str) -> list[dict]:
    out = []
    for i in range(0, len(ids), 50):
        chunk = ids[i:i + 50]
        r = httpx.get(
            f"{API}/channels",
            params={"part": "snippet,statistics", "id": ",".join(chunk), "key": key, "maxResults": 50},
            timeout=25,
        )
        if r.status_code != 200:
            raise YouTubeError(f"YouTube API: {r.status_code} {r.text[:200]}")
        for it in r.json().get("items", []):
            sn, st = it.get("snippet", {}), it.get("statistics", {})
            th = (sn.get("thumbnails") or {})
            avatar = (th.get("medium") or th.get("default") or {}).get("url")
            out.append({
                "id": it["id"],
                "title": sn.get("title"),
                "handle": sn.get("customUrl"),
                "subscribers": None if st.get("hiddenSubscriberCount") else int(st.get("subscriberCount", 0)),
                "avatar": avatar,
                "country": sn.get("country"),
                "video_count": int(st.get("videoCount", 0)),
                "total_views": int(st.get("viewCount", 0)),
                "description": (sn.get("description") or "")[:1500],
            })
    return out
