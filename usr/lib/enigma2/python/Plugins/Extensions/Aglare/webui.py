#!/usr/bin/python
# -*- coding: utf-8 -*-
"""
Aglare Skin WebUI - High Performance Twisted Web Controller for Enigma2
Allows complete skin configuration, custom color templates, EPG substitutions,
TMDB integration, renderer downloads, and online updates.
"""

import glob
import json
import os
import re
import shutil
import socket
import ssl
import threading
from urllib.parse import quote
from urllib.request import Request, urlopen

from Components.config import config, configfile, ConfigOnOff, ConfigYesNo, ConfigInteger
try:
    from twisted.internet import reactor  # type: ignore
    from twisted.web import resource, server  # type: ignore
    ResourceBase = resource.Resource
except ImportError:
    reactor = None
    resource = None
    server = None
    ResourceBase = object

from . import SYSTEM_DIR
from .api_config import BG_COLOR_CHOICES, TRANSPARENCY_CHOICES, cfg
from .resolution_converter import (
    ATV_SKINS, WQHD_SKIN, is_wqhd, resolution_for, sample_dir, skin_name,
)
from .update import is_newer, normalize_github_url, UPDATE_URLS, DEFAULT_UPDATE_URL

try:
    from Components.Renderer.Aglare_lib import (
        build_search_title,
        clean_search_title,
        smart_capitalize_title,
    )
except ImportError:
    def build_search_title(t, s="", f=""):
        return t

    def clean_search_title(t):
        return t

    def smart_capitalize_title(t):
        return t

try:
    from Components.Renderer.Aglare_Utils import (
        BACKDROP_FOLDER,
        IMOVIE_FOLDER,
        LOGO_FOLDER,
        POSTER_FOLDER,
    )
except ImportError:
    POSTER_FOLDER = "/media/hdd/poster"
    BACKDROP_FOLDER = "/media/hdd/backdrop"
    LOGO_FOLDER = "/media/hdd/logo"
    IMOVIE_FOLDER = "/media/hdd/imovie"

WEBUI_LISTENER = None
WEBUI_PORT = 4004
WEBUI_SESSION = None

DEFAULT_SKIP_LIST = [
    "al akhbar mbc",
    "فى رحاب الكتاب والسنه",
    "clip time",
    "broadcasts will resume soon",
    "marseille - strasbourg",
    "i. tiberias - h. p-t",
    "sports news",
    "m. p-t - h. kiryat shmona",
    "the press stand",
    "hollywood buzz",
    "the football review",
    "sabahak masry",
    "making the movies",
]

_CACHED_IP = None
_MEDIA_CACHE = {}
_MEDIA_COUNT_CACHE = {}


def get_active_session():
    """Retrieves the active Enigma2 session from stored reference or NavigationInstance."""
    if WEBUI_SESSION is not None:
        return WEBUI_SESSION
    try:
        import NavigationInstance
        nav = NavigationInstance.instance
        if nav and hasattr(nav, "session") and nav.session:
            return nav.session
    except Exception:
        pass
    return None


def get_receiver_ip(request=None):
    """Detect local IP of the receiver instantly without blocking."""
    global _CACHED_IP
    if request:
        try:
            hdr = request.getHeader(b"host") or request.getHeader("host")
            if hdr:
                if isinstance(hdr, bytes):
                    hdr = hdr.decode("utf-8", errors="ignore")
                host_ip = hdr.split(":")[0].strip("[] ")
                if host_ip and host_ip not in ("0.0.0.0", "::", "127.0.0.1", "localhost"):
                    _CACHED_IP = host_ip
                    return host_ip
        except Exception:
            pass

    if _CACHED_IP and _CACHED_IP not in ("0.0.0.0", "::", "127.0.0.1"):
        return _CACHED_IP

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.settimeout(0.2)
        sock.connect(("8.8.8.8", 80))
        detected = sock.getsockname()[0]
        if detected:
            _CACHED_IP = detected
            return _CACHED_IP
    except Exception:
        pass
    finally:
        try:
            sock.close()
        except Exception:
            pass

    return _CACHED_IP or "127.0.0.1"


def get_current_skin():
    """Returns currently selected primary skin name."""
    try:
        name = skin_name(config.skin.primary_skin.value)
    except Exception:
        name = ""
    return name or (WQHD_SKIN if is_wqhd() else "Aglare-FHD")


def restart_enigma2_gui():
    """Restarts Enigma2 GUI cleanly using native TryQuitMainloop(3) / quitMainloop(3) with fallbacks."""
    def _do_restart():
        sess = get_active_session()
        if sess:
            try:
                from Screens.Standby import TryQuitMainloop
                sess.open(TryQuitMainloop, 3)
                return
            except Exception:
                pass
        try:
            import enigma  # type: ignore
            if hasattr(enigma, "quitMainloop"):
                enigma.quitMainloop(3)
                return
        except Exception:
            pass
        for cmd in [
            "wget -qO - http://127.0.0.1/web/powerstate?newstate=3 >/dev/null 2>&1 &",
            "init 4 && sleep 1 && init 3",
            "systemctl restart enigma2",
            "killall -9 enigma2",
        ]:
            try:
                os.system(cmd)
                break
            except Exception:
                pass

    if reactor:
        try:
            reactor.callFromThread(_do_restart)
        except Exception:
            reactor.callLater(0.5, _do_restart)
    else:
        _do_restart()


def reload_enigma2_skin_now(auto_restart_on_fail=True):
    """
    Executes dynamic skin reload inside the Enigma2 main thread identically to plugin.py.
    If reloadSkins() fails and auto_restart_on_fail is True, falls back to GUI restart.
    """
    state = {"reloaded": False, "restarting": False, "error": None}
    done_event = threading.Event()

    def _do_reload():
        try:
            with open("/etc/.restore_skins", "w"):
                pass

            from skin import reloadSkins
            reloadSkins()

            sess = get_active_session()
            if sess and hasattr(sess, "reloadDialogs"):
                sess.reloadDialogs()

            # Refresh infobar if visible
            try:
                from Screens.InfoBar import InfoBar
                if InfoBar and InfoBar.instance:
                    InfoBar.instance.hide()
                    InfoBar.instance.show()
            except Exception:
                pass

            state["reloaded"] = True
        except Exception as e:
            print(f"[Aglare WebUI] Dynamic reloadSkins failed: {e}")
            state["error"] = str(e)
            if auto_restart_on_fail:
                state["restarting"] = True
                if reactor:
                    reactor.callLater(0.8, restart_enigma2_gui)
                else:
                    restart_enigma2_gui()
        finally:
            done_event.set()

    if reactor:
        try:
            if threading.current_thread() is threading.main_thread():
                _do_reload()
            else:
                reactor.callFromThread(_do_reload)
                done_event.wait(timeout=3.0)
        except Exception:
            _do_reload()
    else:
        _do_reload()

    return state


def get_media_cache_dir(media_type="poster"):
    """Determines active storage path for media assets with caching."""
    if media_type in _MEDIA_CACHE:
        return _MEDIA_CACHE[media_type]
    for base in ["/media/usb", "/media/hdd", "/media/mmc"]:
        try:
            if os.path.isdir(base) and os.access(base, os.W_OK):
                p = os.path.join(base, media_type)
                _MEDIA_CACHE[media_type] = p
                return p
        except Exception:
            pass
    fallback = f"/tmp/{media_type}"
    _MEDIA_CACHE[media_type] = fallback
    return fallback


def count_files_fast(dir_path, extensions=(".png", ".jpg")):
    """Capped count of image files with in-memory caching to eliminate disk spinup delay."""
    if not dir_path or not os.path.isdir(dir_path):
        return 0
    if dir_path in _MEDIA_COUNT_CACHE:
        return _MEDIA_COUNT_CACHE[dir_path]
    try:
        count = 0
        with os.scandir(dir_path) as it:
            for entry in it:
                if entry.name.lower().endswith(extensions):
                    count += 1
                    if count >= 500:
                        break
        _MEDIA_COUNT_CACHE[dir_path] = count
        return count
    except Exception:
        return 0


COLOR_DIR_MAPPING = {
    "color0": "Default",
    "color1": "Black",
    "color2": "Brown",
    "color3": "Green",
    "color4": "Magenta",
    "color5": "Blue",
    "color6": "Red",
    "color7": "Purple",
    "color8": "Green2",
    "color9": "Mix1",
    "colorcustom": "Default",
    "colorcustom2": "Default",
}

COLOR_ROLE_DESCRIPTIONS = {
    1: "Screen background upper color",
    2: "Screen background middle color",
    3: "Screen background lower color",
    4: "Buttons background color",
    5: "List background color",
    6: "Rounded icon background upper color",
    7: "Rounded icon background lower color",
    8: "Menu selector middle color",
    9: "Menu selector upper and lower color",
    10: "Infobar lower color",
    11: "Infobar upper color",
    12: "Second Infobar background color",
    13: "Progress bar background color",
    14: "Screen icon background left color",
    15: "Screen icon background right color",
    16: "Window title foreground",
}


def get_current_channel_epg():
    """
    Retrieves the currently playing channel name and its upcoming EPG event titles
    directly from Enigma2 navigation and eEPGCache.
    """
    events = []
    channel_name = "Current Channel"
    try:
        import NavigationInstance
        nav = NavigationInstance.instance
        if nav:
            ref = nav.getCurrentlyPlayingServiceReference()
            if ref:
                from enigma import eServiceCenter, eEPGCache  # type: ignore
                s_info = eServiceCenter.getInstance().info(ref)
                if s_info:
                    channel_name = s_info.getName(ref) or ref.toString()

                epgcache = eEPGCache.getInstance()
                if epgcache is not None:
                    ref_str = ref.toString()
                    raw_events = epgcache.lookupEvent(
                        ["T", (ref_str, 1, -1, 1440)])
                    if not raw_events:
                        raw_events = epgcache.lookupEvent(
                            ["T", (ref_str, 0, -1, 1440)])
                    if raw_events:
                        seen = set()
                        for evt in raw_events:
                            if evt and evt[0]:
                                name = str(evt[0]).strip()
                                if name and name not in seen:
                                    events.append(name)
                                    seen.add(name)

            if not events and nav:
                service = nav.getCurrentService()
                info = service and service.info()
                event = info and info.getEvent(0)
                if event:
                    name = event.getEventName()
                    if name:
                        events.append(name.strip())
    except Exception as e:
        print(f"[Aglare WebUI] get_current_channel_epg error: {e}")

    if not events:
        events = ["No Event"]

    return channel_name, events


def delete_event_cached_info(original_title):
    """
    Deletes all cached Poster, Backdrop, Logo, and Info files for a given event title.
    """
    if not original_title or original_title in ("No Event", "No Information", "No EPG Event Available"):
        return 0

    titles_to_clean = set()
    titles_to_clean.add(original_title)
    try:
        c_title = clean_search_title(original_title)
        s_title = smart_capitalize_title(c_title)
        b_title = build_search_title(original_title)
        titles_to_clean.update([c_title, s_title, b_title])
    except Exception:
        pass

    target_dirs = [
        POSTER_FOLDER,
        BACKDROP_FOLDER,
        LOGO_FOLDER,
        IMOVIE_FOLDER,
        get_media_cache_dir("poster"),
        get_media_cache_dir("backdrop"),
    ]
    extensions = [".jpg", ".jpeg", ".png", ".json", ".txt", ".meta"]

    deleted_count = 0
    seen_files = set()
    for folder in target_dirs:
        if not folder or not os.path.exists(folder):
            continue
        for title in titles_to_clean:
            if not title:
                continue
            for ext in extensions:
                target_file = os.path.join(folder, title + ext)
                if target_file not in seen_files and os.path.exists(target_file):
                    seen_files.add(target_file)
                    try:
                        os.remove(target_file)
                        deleted_count += 1
                    except Exception:
                        pass

    invalidate_sub_config_cache()
    return deleted_count


def invalidate_sub_config_cache():
    """Clears cached media counts."""
    _MEDIA_COUNT_CACHE.clear()


def get_substitution_config_info():
    """
    Returns (configured_folder, resolved_sub_file, resolved_skip_file, search_method, name_pref)
    Discovers path using config.misc.AglareSubstitute, /etc/enigma2/settings, and common fallbacks.
    """
    folder = None
    search_method = "web"
    name_pref = "original_name"

    try:
        if hasattr(config, "misc") and hasattr(config.misc, "AglareSubstitute"):
            sub_cfg = config.misc.AglareSubstitute
            if hasattr(sub_cfg, "backup_dir") and sub_cfg.backup_dir.value:
                folder = str(sub_cfg.backup_dir.value).strip()
            if hasattr(sub_cfg, "search_method") and sub_cfg.search_method.value:
                search_method = str(sub_cfg.search_method.value).strip()
            if hasattr(sub_cfg, "name_preference") and sub_cfg.name_preference.value:
                name_pref = str(sub_cfg.name_preference.value).strip()
    except Exception:
        pass

    if not folder:
        settings_file = "/etc/enigma2/settings"
        if os.path.exists(settings_file):
            try:
                with open(settings_file, "r", encoding="utf-8", errors="ignore") as f:
                    for line in f:
                        line = line.strip()
                        if line.startswith("config.misc.AglareSubstitute.backup_dir="):
                            folder = line.split("=", 1)[1].strip()
                        elif line.startswith("config.misc.AglareSubstitute.search_method="):
                            search_method = line.split("=", 1)[1].strip()
                        elif line.startswith("config.misc.AglareSubstitute.name_preference="):
                            name_pref = line.split("=", 1)[1].strip()
            except Exception:
                pass

    if not folder:
        folder = "/etc/enigma2/aglare"

    if folder.endswith(".json"):
        sub_file = folder
        folder = os.path.dirname(folder)
        skip_file = os.path.join(folder, "skip.json")
    else:
        sub_file = os.path.join(folder, "substitutions.json")
        skip_file = os.path.join(folder, "skip.json")

    if not os.path.exists(sub_file):
        alt_folder = None
        if folder.startswith("/hdd/"):
            alt_folder = folder.replace("/hdd/", "/media/hdd/", 1)
        elif folder.startswith("/media/hdd/"):
            alt_folder = folder.replace("/media/hdd/", "/hdd/", 1)

        if alt_folder:
            cand_sub = os.path.join(alt_folder, "substitutions.json")
            if os.path.exists(cand_sub):
                folder = alt_folder
                sub_file = cand_sub
                skip_file = os.path.join(alt_folder, "skip.json")

    return folder, sub_file, skip_file, search_method, name_pref


def load_substitutions_data(file_path):
    if not file_path or not os.path.exists(file_path):
        return [], "list"

    try:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            raw = json.load(f)
    except Exception as e:
        print(
            f"[Aglare WebUI] Error loading substitutions from {file_path}: {e}")
        return [], "list"

    items = []
    fmt = "list"
    if isinstance(raw, list):
        for entry in raw:
            if isinstance(entry, (list, tuple)):
                orig = str(entry[0]).strip() if len(entry) > 0 else ""
                repl = str(entry[1]).strip() if len(entry) > 1 else ""
                method = str(entry[2]).strip() if len(entry) > 2 else "set"
                if orig:
                    items.append(
                        {"original": orig, "replacement": repl, "method": method})
                fmt = "list"
            elif isinstance(entry, dict):
                orig = str(entry.get("original") or entry.get(
                    "orig") or entry.get("title") or "").strip()
                repl = str(entry.get("replacement") or entry.get(
                    "repl") or entry.get("substitute") or "").strip()
                method = str(entry.get("method") or entry.get(
                    "type") or entry.get("action") or "set").strip()
                if orig:
                    items.append(
                        {"original": orig, "replacement": repl, "method": method})
                fmt = "dict"
    return items, fmt


def save_substitutions_data(file_path, items, fmt="list"):
    try:
        folder = os.path.dirname(file_path)
        os.makedirs(folder, exist_ok=True)
        if fmt == "dict":
            out_data = items
        else:
            out_data = [[it["original"], it["replacement"],
                         it.get("method", "set")] for it in items]

        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(out_data, f, indent=4, ensure_ascii=False)

        alt_path = None
        if file_path.startswith("/hdd/"):
            alt_path = file_path.replace("/hdd/", "/media/hdd/", 1)
        elif file_path.startswith("/media/hdd/"):
            alt_path = file_path.replace("/media/hdd/", "/hdd/", 1)

        if alt_path and alt_path != file_path and os.path.exists(os.path.dirname(alt_path)):
            try:
                with open(alt_path, "w", encoding="utf-8") as f:
                    json.dump(out_data, f, indent=4, ensure_ascii=False)
            except Exception:
                pass

        return True, None
    except Exception as e:
        return False, str(e)


def load_skip_data(file_path):
    if not file_path or not os.path.exists(file_path):
        return list(DEFAULT_SKIP_LIST)
    try:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            raw = json.load(f)
        if isinstance(raw, list):
            skips = []
            for it in raw:
                if isinstance(it, dict):
                    skips.append(it.get("title", ""))
                else:
                    skips.append(str(it))
            cleaned = [s.strip() for s in skips if s.strip()]
            return cleaned if cleaned else list(DEFAULT_SKIP_LIST)
    except Exception:
        pass
    return list(DEFAULT_SKIP_LIST)


def save_skip_data(file_path, skips):
    try:
        folder = os.path.dirname(file_path)
        os.makedirs(folder, exist_ok=True)
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(skips, f, indent=4, ensure_ascii=False)

        alt_path = None
        if file_path.startswith("/hdd/"):
            alt_path = file_path.replace("/hdd/", "/media/hdd/", 1)
        elif file_path.startswith("/media/hdd/"):
            alt_path = file_path.replace("/media/hdd/", "/hdd/", 1)

        if alt_path and alt_path != file_path and os.path.exists(os.path.dirname(alt_path)):
            try:
                with open(alt_path, "w", encoding="utf-8") as f:
                    json.dump(skips, f, indent=4, ensure_ascii=False)
            except Exception:
                pass

        return True, None
    except Exception as e:
        return False, str(e)


def search_tmdb_clean_titles(query, method=None, name_pref=None):
    if not query or query in ("No Event", "No EPG Event Available"):
        return []

    _, _, _, cfg_method, cfg_name_pref = get_substitution_config_info()
    search_mode = method or cfg_method or "web"
    pref = name_pref or cfg_name_pref or "original_name"

    tmdb_key = (getattr(getattr(cfg, "tmdb_api", None), "value", "") or "").strip()
    if search_mode == "api" and not tmdb_key:
        return []

    clean_q = quote(query.strip())

    if search_mode == "api":
        url = f"https://api.themoviedb.org/3/search/multi?api_key={tmdb_key}&query={clean_q}"
        headers = {"User-Agent": "Mozilla/5.0"}
    else:
        url = f"https://www.themoviedb.org/search/trending?query={clean_q}"
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/114.0.0.0 Safari/537.36",
            "Accept": "application/json, text/javascript, */*; q=0.01",
            "X-Requested-With": "XMLHttpRequest",
        }

    results = []
    try:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        req = Request(url, headers=headers)
        try:
            res = urlopen(req, timeout=6, context=ctx)
        except Exception:
            res = urlopen(req, timeout=6)

        data = json.loads(res.read().decode("utf-8"))
        raw_items = data.get("results", [])
        for item in raw_items:
            if not isinstance(item, dict):
                continue
            media_type = item.get("media_type", "")
            if media_type in ("movie", "tv"):
                if pref == "original_name":
                    title = (
                        item.get("original_title")
                        or item.get("original_name")
                        or item.get("title")
                        or item.get("name")
                    )
                else:
                    title = item.get("title") or item.get("name")

                year = (
                    item.get("release_date", "")[:4]
                    or item.get("first_air_date", "")[:4]
                )
                if title:
                    display = f"{title} ({year})" if year else title
                    results.append({
                        "title": title,
                        "year": year,
                        "display": display,
                        "media_type": media_type,
                    })
    except Exception as e:
        print(f"[Aglare WebUI] TMDB search error ({search_mode}): {e}")
        if search_mode != "api":
            return search_tmdb_clean_titles(query, method="api", name_pref=pref)

    if not results and search_mode != "api":
        return search_tmdb_clean_titles(query, method="api", name_pref=pref)

    return results


def fetch_top10_media_images(query, rtype="Poster"):
    if not query:
        return [], ""

    tmdb_key = (getattr(getattr(cfg, "tmdb_api", None), "value", "") or "").strip()
    if not tmdb_key:
        return [], query.strip()

    clean_title = re.sub(r"\s*[\(\[]\s*(?:19|20)\d{2}\s*[\)\]]\s*", " ", query)
    clean_title = re.sub(r"(?<!^)\s+(?:19|20)\d{2}\s*$", "", clean_title)
    clean_title = re.sub(r"\s+", " ", clean_title).strip()

    search_url = f"https://api.themoviedb.org/3/search/multi?api_key={tmdb_key}&query={quote(clean_title)}&include_adult=false"

    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE

    req = Request(search_url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        res = urlopen(req, timeout=6, context=ctx)
    except Exception:
        res = urlopen(req, timeout=6)

    data = json.loads(res.read().decode("utf-8"))
    valid_results = [r for r in data.get(
        "results", []) if r.get("media_type") in ("movie", "tv")]
    if not valid_results:
        return [], clean_title

    matched = valid_results[0]
    media_type = matched.get("media_type", "movie")
    item_id = matched.get("id")

    img_url = f"https://api.themoviedb.org/3/{media_type}/{item_id}/images?api_key={tmdb_key}&include_image_language=en,ar,fr,de,null"
    req_img = Request(img_url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        res_img = urlopen(req_img, timeout=6, context=ctx)
    except Exception:
        res_img = urlopen(req_img, timeout=6)

    img_data = json.loads(res_img.read().decode("utf-8"))
    key_map = {"Poster": "posters", "Backdrop": "backdrops", "Logo": "logos"}
    images = img_data.get(key_map.get(rtype, "posters"), [])

    lang_priority = ["en", "ar", "fr", "de", "null"]

    def rank(img):
        lang_code = img.get("iso_639_1") or "null"
        try:
            return lang_priority.index(lang_code)
        except ValueError:
            return 99

    images.sort(key=rank)
    images = images[:10]

    res_prefix = "w185" if rtype == "Poster" else (
        "w780" if rtype == "Backdrop" else "w500")

    result_list = []
    for i, img in enumerate(images):
        file_path = img.get("file_path")
        if not file_path:
            continue
        thumb_url = f"https://image.tmdb.org/t/p/{res_prefix}{file_path}"
        result_list.append({
            "index": i + 1,
            "thumb_url": thumb_url,
            "file_path": file_path,
            "width": img.get("width"),
            "height": img.get("height"),
            "language": img.get("iso_639_1") or "None",
            "vote_average": img.get("vote_average", 0),
        })

    return result_list, clean_title


def save_selected_media_image(file_path, rtype, title):
    if rtype == "Poster":
        res_size = getattr(cfg.download_poster_size, "value", "original")
    elif rtype == "Backdrop":
        res_size = getattr(cfg.download_backdrop_size, "value", "original")
    else:
        res_size = "original"

    image_url = f"https://image.tmdb.org/t/p/{res_size}{file_path}"
    dest_dir = POSTER_FOLDER if rtype == "Poster" else (
        BACKDROP_FOLDER if rtype == "Backdrop" else LOGO_FOLDER)

    for cand in [dest_dir, f"/media/usb/{rtype.lower()}/", f"/tmp/{rtype.lower()}/"]:
        base_parent = os.path.dirname(cand.rstrip("/"))
        if os.path.exists(base_parent) and os.access(base_parent, os.W_OK):
            dest_dir = cand
            break

    os.makedirs(dest_dir, exist_ok=True)
    ext = ".png" if rtype == "Logo" else ".jpg"

    clean_title = clean_search_title(title)
    clean_title = re.sub(
        r"\s*[\(\[]\s*(?:19|20)\d{2}\s*[\)\]]\s*", " ", clean_title)
    clean_title = re.sub(r"(?<!^)\s+(?:19|20)\d{2}\s*$", "", clean_title)
    clean_title = re.sub(r'[\\/*?:"<>|]', "", clean_title)
    clean_title = re.sub(r"\s+", " ", clean_title).strip()
    clean_title = smart_capitalize_title(clean_title)

    dest_file = os.path.join(dest_dir, clean_title + ext)

    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE

    req = Request(image_url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        content = urlopen(req, timeout=10, context=ctx).read()
    except Exception:
        content = urlopen(req, timeout=10).read()

    with open(dest_file, "wb") as f:
        f.write(content)

    return True, dest_file


def sync_all_custom_colors():
    """
    Synchronizes odem1..odem16 values for Custom1 and Custom2 modes
    prior to skin compilation.
    """
    mode = getattr(cfg.colorSelector, "value", "color0")
    if mode == "colorcustom":
        for idx in range(1, 17):
            c_key = f"odem{idx}"
            a_key = f"odem{idx}_alpha1"
            col = getattr(cfg, c_key).value or "#00080b11"
            alpha = getattr(cfg, a_key).value if hasattr(cfg, a_key) else "0"
            try:
                pct = int(alpha)
            except Exception:
                pct = 0
            pct = max(0, min(100, pct))
            alpha_hex = f"{int(round((pct / 100.0) * 255)):02x}"
            clean_rgb = col.replace("#", "").lower()
            if len(clean_rgb) == 8:
                clean_rgb = clean_rgb[2:]
            elif len(clean_rgb) != 6:
                clean_rgb = "000000"
            getattr(cfg, c_key).value = f"#{alpha_hex}{clean_rgb}"
            if hasattr(cfg, f"odem{idx}_color1"):
                getattr(cfg, f"odem{idx}_color1").value = clean_rgb

    elif mode == "colorcustom2":
        for idx in range(1, 17):
            c_key = f"odem{idx}"
            col2 = getattr(cfg, f"odem{idx}_color2").value if hasattr(
                cfg, f"odem{idx}_color2") else "000000"
            alph2 = getattr(cfg, f"odem{idx}_alpha2").value if hasattr(
                cfg, f"odem{idx}_alpha2") else "00"
            clean_rgb = col2.replace("#", "").lower()
            if len(clean_rgb) != 6:
                clean_rgb = "000000"
            alpha_hex = (alph2 or "00").replace("#", "").lower()
            if len(alpha_hex) != 2:
                alpha_hex = "00"
            getattr(cfg, c_key).value = f"#{alpha_hex}{clean_rgb}"


def normalize_hex_color(value, fallback):
    value = (value or "").strip()
    if len(value) == 9 and value.startswith("#"):
        return value
    return fallback


def apply_custom_head_colors(content):
    """Apply custom color values to head-color0.xml content."""
    sync_all_custom_colors()
    color_map = {
        "wpuc": normalize_hex_color(cfg.odem1.value, "#00080b11"),
        "wpmc": normalize_hex_color(cfg.odem2.value, "#002d3d5b"),
        "wplc": normalize_hex_color(cfg.odem3.value, "#00222e47"),
        "buttonsc": normalize_hex_color(cfg.odem4.value, "#001a2336"),
        "mcolor2": normalize_hex_color(cfg.odem5.value, "#00171a1c"),
        "mcolor3": normalize_hex_color(cfg.odem6.value, "#0028343b"),
        "mcolor4": normalize_hex_color(cfg.odem7.value, "#003e4b53"),
        "mcolor5": normalize_hex_color(cfg.odem8.value, "#00283752"),
        "mcolor6": normalize_hex_color(cfg.odem9.value, "#004d5e7c"),
        "mcolor7": normalize_hex_color(cfg.odem12.value, "#10171a1c"),
        "igsdt": normalize_hex_color(cfg.odem11.value, "#441d283c"),
        "igsd": normalize_hex_color(cfg.odem10.value, "#001d283c"),
        "progbg": normalize_hex_color(cfg.odem13.value, "#005a5a5a"),
        "sidec1": normalize_hex_color(cfg.odem14.value, "#0023314c"),
        "sidec2": normalize_hex_color(cfg.odem15.value, "#000c101b"),
        "chselfg": normalize_hex_color(cfg.odem16.value, "#00ededed"),
    }

    for color_name, color_value in color_map.items():
        pattern = r'(<color\s+name="%s"\s+value=")[^"]*("\s*/>)' % re.escape(
            color_name)
        content = re.sub(pattern, r"\1%s\2" % color_value, content)

    return content


def modify_channel_colors(content):
    """Patches dynamic channel list colors into XML content matching plugin.py markers."""
    fg_color = cfg.ChannForegroundColor.value
    fg_selected_color = cfg.ChannForegroundColorSelected.value
    desc_color = cfg.ChannServiceDescriptionColor.value
    desc_selected_color = cfg.ChannServiceDescriptionColorSelected.value
    scrollbar_fg_color = cfg.ChannScrollbarForegroundColor.value

    start_marker = "channelselectionmodification:start"
    end_marker = "channelselectionmodification:end"
    single_marker = "channelselectionmodification/"

    pattern_start_end = re.compile(
        rf"(<!--\s*{re.escape(start_marker)}\s*-->)(.*?)(<!--\s*{re.escape(end_marker)}\s*-->)",
        re.DOTALL | re.IGNORECASE,
    )
    pattern_single = re.compile(
        rf"(<!--\s*{re.escape(single_marker)}\s*-->)(.*?)(<!--\s*{re.escape(single_marker)}\s*-->)",
        re.DOTALL | re.IGNORECASE,
    )

    def patch_widget_attributes(w_tag):
        w_tag = re.sub(r'\s+scrollbarForegroundColor="[^"]*"', "", w_tag)
        w_tag = re.sub(r'\s+foregroundColor="[^"]*"', "", w_tag)
        w_tag = re.sub(r'\s+foregroundColorSelected="[^"]*"', "", w_tag)
        w_tag = re.sub(r'\s+colorServiceDescription="[^"]*"', "", w_tag)
        w_tag = re.sub(
            r'\s+colorServiceDescriptionSelected="[^"]*"', "", w_tag)

        new_attrs = f' scrollbarForegroundColor="{scrollbar_fg_color}" foregroundColor="{fg_color}" foregroundColorSelected="{fg_selected_color}" colorServiceDescription="{desc_color}" colorServiceDescriptionSelected="{desc_selected_color}"'

        if w_tag.endswith("/>"):
            return w_tag[:-2] + new_attrs + " />"
        else:
            return w_tag[:-1] + new_attrs + ">"

    def apply_replacements_to_block(match):
        prefix = match.group(1)
        block = match.group(2)
        suffix = match.group(3)

        block = re.sub(
            r"<widget[^>]+>", lambda m: patch_widget_attributes(
                m.group(0)), block
        )
        return prefix + block + suffix

    has_markers = False

    if pattern_start_end.search(content):
        content = pattern_start_end.sub(apply_replacements_to_block, content)
        has_markers = True

    if pattern_single.search(content):
        content = pattern_single.sub(apply_replacements_to_block, content)
        has_markers = True

    if not has_markers:
        content = re.sub(
            r'<widget[^>]+name="list"[^>]*>',
            lambda m: patch_widget_attributes(m.group(0)),
            content,
        )

    return content


def modify_skin_templates_colors(content):
    """Patches skinTemplates.xml with channel description colors matching plugin.py."""
    fg_color = cfg.ChannForegroundColor.value
    fg_selected_color = cfg.ChannForegroundColorSelected.value
    desc_color = cfg.ChannServiceDescriptionColor.value
    desc_selected_color = cfg.ChannServiceDescriptionColorSelected.value

    template_pattern = re.compile(
        r'(<template\b(?=[^>]*component="serviceList")(?=[^>]*screens="ChannelSelectionDefault")(?=[^>]*name="(?:Default|2 Lines)")[^>]*>)(.*?)(</template>)',
        re.DOTALL,
    )

    def patch_attr(block, tag_name, must_have, attr_name, new_value):
        pattern = re.compile(
            r'(<%s\b(?=[^>]*%s)[^>]*\b%s=")[^"]*(")'
            % (tag_name, must_have, attr_name),
            re.DOTALL,
        )
        return re.sub(pattern, r"\1%s\2" % new_value, block)

    def patch_template_body(body):
        for mode_name in ("services", "other", "bouquets"):
            body = patch_attr(
                body,
                "mode",
                'name="%s"' % mode_name,
                "foregroundColorSelected",
                fg_selected_color,
            )
            body = patch_attr(
                body, "mode", 'name="%s"' % mode_name, "foregroundColor", fg_color
            )

        body = patch_attr(
            body,
            "text",
            'index="Title1"',
            "foregroundColorSelected",
            desc_selected_color,
        )
        body = patch_attr(
            body, "text", 'index="Title1"', "foregroundColor", desc_color
        )
        return body

    if re.search(template_pattern, content):
        return re.sub(
            template_pattern,
            lambda m: m.group(
                1) + patch_template_body(m.group(2)) + m.group(3),
            content,
        )
    return content


def sync_infobar_dependents():
    """
    Enforces InfobarStyle (Style5 CD, Style6) and InfobarECM (infobar_ecm_on)
    constraints and dynamic choice lists identically to plugin.py createSetup().
    """
    current_style = cfg.InfobarStyle.value
    is_style5_cd = current_style == "infobar_base5"
    is_style6_default = current_style == "infobar_base6"

    if is_style6_default:
        cfg.InfobarECM.value = "infobar_ecm_off"
        cfg.InfobarPosterx.value = "infobar_posters_posterx_off"
        cfg.InfobarXtraevent.value = "infobar_posters_xtraevent_off"
    elif is_style5_cd:
        cfg.InfobarECM.value = "infobar_ecm_off"
        if cfg.InfobarPosterx.value not in (
            "infobar_posters_posterx_off",
            "infobar_posters_posterx_cd1",
            "infobar_posters_posterx_cd2",
        ):
            cfg.InfobarPosterx.value = "infobar_posters_posterx_off"
        if cfg.InfobarXtraevent.value not in (
            "infobar_posters_xtraevent_off",
            "infobar_posters_xtraevent_cd",
        ):
            cfg.InfobarXtraevent.value = "infobar_posters_xtraevent_off"

    is_ecm_on = cfg.InfobarECM.value == "infobar_ecm_on"

    if is_style6_default:
        posterx_choices = [
            ("infobar_posters_posterx_off", "OFF"),
        ]
    elif is_style5_cd:
        posterx_choices = [
            ("infobar_posters_posterx_off", "OFF"),
            ("infobar_posters_posterx_cd1", "CD1"),
            ("infobar_posters_posterx_cd2", "CD2"),
        ]
    elif is_ecm_on:
        posterx_choices = [
            ("infobar_posters_posterx_off", "OFF"),
            ("infobar_posters_posterx_ecm", "1 poster"),
        ]
    else:
        posterx_choices = [
            ("infobar_posters_posterx_off", "OFF"),
            ("infobar_posters_posterx_on", "ON"),
            ("infobar_posters_posterx_on_all1", "ALL1"),
            ("infobar_posters_posterx_on_all2", "ALL2"),
        ]

    if cfg.InfobarPosterx.value not in [v for v, _ in posterx_choices]:
        cfg.InfobarPosterx.value = posterx_choices[0][0]
    try:
        cfg.InfobarPosterx.setChoices(posterx_choices)
    except Exception:
        pass

    if is_style6_default:
        xtraevent_choices = [
            ("infobar_posters_xtraevent_off", "OFF"),
        ]
    elif is_style5_cd:
        xtraevent_choices = [
            ("infobar_posters_xtraevent_off", "OFF"),
            ("infobar_posters_xtraevent_cd", "CD"),
        ]
    elif is_ecm_on:
        xtraevent_choices = [
            ("infobar_posters_xtraevent_off", "OFF"),
            ("infobar_posters_xtraevent_ecm", "1 poster"),
        ]
    else:
        xtraevent_choices = [
            ("infobar_posters_xtraevent_off", "OFF"),
            ("infobar_posters_xtraevent_on", "ON"),
        ]
        if current_style == "infobar_base1":
            xtraevent_choices.append(
                ("infobar_posters_xtraevent_info", "Backdrop"))

    if cfg.InfobarXtraevent.value not in [v for v, _ in xtraevent_choices]:
        cfg.InfobarXtraevent.value = xtraevent_choices[0][0]
    try:
        cfg.InfobarXtraevent.setChoices(xtraevent_choices)
    except Exception:
        pass

    infobar_style_choices = [
        ("infobar_base1", "Default"),
        ("infobar_base2", "Style2"),
        ("infobar_base3", "Style3"),
        ("infobar_base4", "Style4"),
        ("infobar_base5", "Style5 CD"),
        ("infobar_base6", "Style6"),
        ("infobar_base7", _("Style7")),
    ]
    if current_style not in [v for v, _ in infobar_style_choices]:
        cfg.InfobarStyle.value = "infobar_base1"
    try:
        cfg.InfobarStyle.setChoices(infobar_style_choices)
    except Exception:
        pass


def compile_and_apply_skin(force_restart=False):
    """
    Compiles modular XML components into the active skin.xml and reloads skins dynamically
    (or triggers a GUI restart if requested or if dynamic reload fails).
    Mirrors keySave() from plugin.py.
    """
    cur_skin = get_current_skin()
    skin_dir = f"/usr/share/enigma2/{cur_skin}"
    skin_file = os.path.join(skin_dir, "skin.xml")

    sync_infobar_dependents()

    preview_files = sample_dir(cur_skin, cfg.Resolution.value)

    sync_all_custom_colors()

    if cfg.colorSelector.value in ("colorcustom", "colorcustom2"):
        head_file = "head-color0"
    else:
        head_file = "head-" + cfg.colorSelector.value

    xml_files = [
        head_file,
        "font-" + cfg.FontStyle.value,
        "infobar-" + cfg.InfobarStyle.value,
        "infobar-" + cfg.InfobarECM.value,
        "infobar-" + cfg.InfobarPosterx.value,
        "infobar-" + cfg.InfobarXtraevent.value,
        "infobar-" + cfg.InfobarDate.value,
        "infobar-" + cfg.InfobarWeather.value,
        "secondinfobar-" + cfg.SecondInfobarStyle.value,
        "secondinfobar-" + cfg.SecondInfobarWeather.value,
        "secondinfobar-" + cfg.SecondInfobarPosterx.value,
        "secondinfobar-" + cfg.SecondInfobarXtraevent.value,
        "eventview-" + cfg.EventView.value,
        "vol-" + cfg.VolumeBar.value,
        "emc-" + cfg.Emc.value,
        "subssupport-" + cfg.Subssupportskins.value,
        "e2iplayer-" + cfg.E2iplayerskins.value,
    ]

    skin_lines = []

    for index, filename in enumerate(xml_files[:12]):
        file_path = preview_files + filename + ".xml"
        if not os.path.exists(file_path):
            continue
        if index == 0 and cfg.colorSelector.value in ("colorcustom", "colorcustom2"):
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                head_content = apply_custom_head_colors(f.read())
            skin_lines.extend(head_content.splitlines(True))
        else:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                skin_lines.extend(f.readlines())

    if cur_skin in ATV_SKINS:
        color_val = cfg.colorSelector.value
        if color_val in COLOR_DIR_MAPPING:
            color_dir = COLOR_DIR_MAPPING[color_val]
            w_src = f"/usr/share/enigma2/{cur_skin}/main/windowcolor/w_{color_dir}/"
            w_dest = f"/usr/share/enigma2/{cur_skin}/window/"
            if os.path.exists(w_src) and os.path.exists(w_dest):
                for f_name in os.listdir(w_src):
                    if f_name.endswith((".png", ".jpg")):
                        try:
                            shutil.copy2(os.path.join(w_src, f_name),
                                         os.path.join(w_dest, f_name))
                        except Exception:
                            pass

    channellist_file = preview_files + "channellist-" + \
        cfg.ChannSelector.value + ".xml"
    if os.path.exists(channellist_file):
        with open(channellist_file, "r", encoding="utf-8", errors="ignore") as f:
            skin_lines.extend(modify_channel_colors(f.read()).splitlines(True))

    channellistpig_file = preview_files + "channellistpig-" + \
        cfg.ChannSelectorPIG.value + ".xml"
    if os.path.exists(channellistpig_file):
        with open(channellistpig_file, "r", encoding="utf-8", errors="ignore") as f:
            skin_lines.extend(modify_channel_colors(f.read()).splitlines(True))

    for filename in xml_files[12:]:
        file_path = preview_files + filename + ".xml"
        if os.path.exists(file_path):
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                skin_lines.extend(f.readlines())

    base_file = "base1.xml" if cfg.skinSelector.value == "base1" and cur_skin != WQHD_SKIN else "base.xml"
    base_path = preview_files + base_file
    if os.path.exists(base_path):
        with open(base_path, "r", encoding="utf-8", errors="ignore") as f:
            skin_lines.extend(f.readlines())

    os.makedirs(os.path.dirname(skin_file), exist_ok=True)
    with open(skin_file, "w", encoding="utf-8") as f:
        f.writelines(skin_lines)

    for t_file in ["skin_templates.xml", "skinTemplates.xml"]:
        src_template = os.path.join(preview_files, t_file)
        dest_template = os.path.join(skin_dir, t_file)
        if os.path.exists(src_template):
            try:
                shutil.copy2(src_template, dest_template)
            except Exception:
                pass

    skin_templates_file = os.path.join(skin_dir, "skinTemplates.xml")
    if os.path.exists(skin_templates_file):
        try:
            with open(skin_templates_file, "r", encoding="utf-8", errors="ignore") as tf:
                content = tf.read()
            patched = modify_skin_templates_colors(content)
            if patched != content:
                with open(skin_templates_file, "w", encoding="utf-8") as tf:
                    tf.write(patched)
        except Exception:
            pass

    if force_restart:
        if reactor:
            reactor.callLater(0.8, restart_enigma2_gui)
        else:
            restart_enigma2_gui()
        return {
            "success": True,
            "reloaded": False,
            "auto_restarting": True,
            "message": "Skin compiled and saved! Restarting Enigma2 GUI now...",
        }

    reload_state = reload_enigma2_skin_now(auto_restart_on_fail=True)

    if reload_state.get("restarting"):
        msg = "Skin updated! Dynamic reload not supported on this image — restarting GUI automatically..."
    else:
        msg = "Skin updated and reloaded automatically on receiver!"

    return {
        "success": True,
        "reloaded": reload_state.get("reloaded", False),
        "auto_restarting": reload_state.get("restarting", False),
        "message": msg,
    }


def serialize_entry(entry):
    """Helper to convert any Enigma2 Config element into a JSON serializable dict."""
    if entry is None:
        return {"value": None, "choices": []}

    try:
        val = getattr(entry, "value", None)
        choices_raw = getattr(entry, "choices", None)
        choices = []
        if choices_raw:
            if hasattr(choices_raw, "choices"):
                choices_list = choices_raw.choices
            elif isinstance(choices_raw, dict):
                choices_list = list(choices_raw.items())
            else:
                choices_list = list(choices_raw)

            for c in choices_list:
                if isinstance(c, tuple):
                    choices.append({"value": str(c[0]), "label": str(
                        c[1]) if len(c) > 1 else str(c[0])})
                elif isinstance(c, dict):
                    choices.append(
                        {"value": str(c.get("value", "")), "label": str(c.get("label", ""))})
                else:
                    choices.append({"value": str(c), "label": str(c)})

        if isinstance(val, (list, tuple)) and len(val) >= 2:
            try:
                val = f"{int(val[0]):02d}:{int(val[1]):02d}"
            except Exception:
                pass

        return {
            "value": val,
            "type": type(entry).__name__,
            "choices": choices,
        }
    except Exception as e:
        return {"value": None, "type": "Error", "choices": [], "error": str(e)}


# ==============================================================================
# REST API ENDPOINTS RESOURCE
# ==============================================================================

class AglareWebAPI(ResourceBase):
    isLeaf = True

    def render_OPTIONS(self, request):
        request.setHeader(b"Access-Control-Allow-Origin", b"*")
        request.setHeader(b"Access-Control-Allow-Methods",
                          b"GET, POST, OPTIONS")
        request.setHeader(b"Access-Control-Allow-Headers", b"Content-Type")
        request.setResponseCode(204)
        return b""

    def render_GET(self, request):
        request.setHeader(b"Content-Type", b"application/json; charset=utf-8")
        request.setHeader(b"Access-Control-Allow-Origin", b"*")
        request.setHeader(b"Cache-Control",
                          b"no-cache, no-store, must-revalidate")

        try:
            path = request.path.decode('utf-8').rstrip('/')

            if path.endswith("/status"):
                p_dir = get_media_cache_dir("poster")
                b_dir = get_media_cache_dir("backdrop")
                folder, sub_file, skip_file, _, _ = get_substitution_config_info()
                sub_items, _ = load_substitutions_data(sub_file)
                skips = load_skip_data(skip_file)

                p_count = count_files_fast(p_dir, (".png", ".jpg"))
                b_count = count_files_fast(b_dir, (".png", ".jpg"))

                return json.dumps({
                    "ip": get_receiver_ip(request),
                    "port": cfg.webui_port.value if hasattr(cfg, "webui_port") else 4004,
                    "cur_skin": get_current_skin(),
                    "version": "8.6",
                    "resolution": resolution_for(get_current_skin(), cfg.Resolution.value),
                    "tmdb_key": getattr(cfg.tmdb_api, "value", ""),
                    "posters_count": p_count,
                    "backdrops_count": b_count,
                    "substitutions_count": len(sub_items),
                    "skips_count": len(skips),
                    "substitutions_path": sub_file,
                    "backup_dir": folder,
                    "poster_dir": p_dir,
                    "backdrop_dir": b_dir,
                }, default=str).encode('utf-8')

            elif path.endswith("/epg/current"):
                channel_name, events = get_current_channel_epg()
                return json.dumps({
                    "channel": channel_name,
                    "events": events,
                }, ensure_ascii=False, default=str).encode('utf-8')

            elif path.endswith("/settings"):
                sync_infobar_dependents()
                folder, sub_file, skip_file, search_method, name_pref = get_substitution_config_info()
                sub_items, _ = load_substitutions_data(sub_file)
                skips = load_skip_data(skip_file)

                custom1_data = {}
                custom2_data = {}
                for i in range(1, 17):
                    custom1_data[f"odem{i}"] = {
                        "hex": getattr(getattr(cfg, f"odem{i}", None), "value", "#00080b11"),
                        "alpha": getattr(getattr(cfg, f"odem{i}_alpha1", None), "value", "0"),
                        "desc": COLOR_ROLE_DESCRIPTIONS.get(i, f"Color {i}"),
                    }
                    custom2_data[f"odem{i}"] = {
                        "color": getattr(getattr(cfg, f"odem{i}_color2", None), "value", "000000"),
                        "alpha": getattr(getattr(cfg, f"odem{i}_alpha2", None), "value", "00"),
                        "desc": COLOR_ROLE_DESCRIPTIONS.get(i, f"Color {i}"),
                    }

                settings = {
                    "general": {
                        "Resolution": serialize_entry(getattr(cfg, "Resolution", None)),
                        "colorSelector": serialize_entry(getattr(cfg, "colorSelector", None)),
                        "FontStyle": serialize_entry(getattr(cfg, "FontStyle", None)),
                        "skinSelector": serialize_entry(getattr(cfg, "skinSelector", None)),
                        "anim_style": serialize_entry(getattr(cfg, "anim_style", None)),
                        "anim_speed": serialize_entry(getattr(cfg, "anim_speed", None)),
                        "VolumeBar": serialize_entry(getattr(cfg, "VolumeBar", None)),
                        "bitrate_unit": serialize_entry(getattr(cfg, "bitrate_unit", None)),
                        "webui_enabled": serialize_entry(getattr(cfg, "webui_enabled", None)),
                        "webui_port": serialize_entry(getattr(cfg, "webui_port", None)),
                    },
                    "infobar": {
                        "InfobarStyle": serialize_entry(getattr(cfg, "InfobarStyle", None)),
                        "InfobarECM": serialize_entry(getattr(cfg, "InfobarECM", None)),
                        "InfobarPosterx": serialize_entry(getattr(cfg, "InfobarPosterx", None)),
                        "InfobarXtraevent": serialize_entry(getattr(cfg, "InfobarXtraevent", None)),
                        "InfobarDate": serialize_entry(getattr(cfg, "InfobarDate", None)),
                        "InfobarWeather": serialize_entry(getattr(cfg, "InfobarWeather", None)),
                        "infobar_poster_size": serialize_entry(getattr(cfg, "infobar_poster_size", None)),
                        "infobar_backdrop_size": serialize_entry(getattr(cfg, "infobar_backdrop_size", None)),
                    },
                    "second_infobar": {
                        "SecondInfobarStyle": serialize_entry(getattr(cfg, "SecondInfobarStyle", None)),
                        "SecondInfobarWeather": serialize_entry(getattr(cfg, "SecondInfobarWeather", None)),
                        "SecondInfobarPosterx": serialize_entry(getattr(cfg, "SecondInfobarPosterx", None)),
                        "SecondInfobarXtraevent": serialize_entry(getattr(cfg, "SecondInfobarXtraevent", None)),
                    },
                    "channels": {
                        "ChannSelector": serialize_entry(getattr(cfg, "ChannSelector", None)),
                        "ChannSelectorPIG": serialize_entry(getattr(cfg, "ChannSelectorPIG", None)),
                        "EventView": serialize_entry(getattr(cfg, "EventView", None)),
                        "ChannForegroundColor": serialize_entry(getattr(cfg, "ChannForegroundColor", None)),
                        "ChannForegroundColorSelected": serialize_entry(getattr(cfg, "ChannForegroundColorSelected", None)),
                        "ChannServiceDescriptionColor": serialize_entry(getattr(cfg, "ChannServiceDescriptionColor", None)),
                        "ChannServiceDescriptionColorSelected": serialize_entry(getattr(cfg, "ChannServiceDescriptionColorSelected", None)),
                        "ChannScrollbarForegroundColor": serialize_entry(getattr(cfg, "ChannScrollbarForegroundColor", None)),
                        "myemupara": serialize_entry(getattr(cfg, "myemupara", None)),
                    },
                    "event_toggles": {
                        "show_poster": serialize_entry(getattr(cfg, "show_poster", None)),
                        "show_backdrop": serialize_entry(getattr(cfg, "show_backdrop", None)),
                        "show_logo": serialize_entry(getattr(cfg, "show_logo", None)),
                        "show_stars": serialize_entry(getattr(cfg, "show_stars", None)),
                        "info_parental_mode": serialize_entry(getattr(cfg, "info_parental_mode", None)),
                        "info_display_mode": serialize_entry(getattr(cfg, "info_display_mode", None)),
                        "genre_source": serialize_entry(getattr(cfg, "genre_source", None)),
                        "show_cast": serialize_entry(getattr(cfg, "show_cast", None)),
                        "show_cast_info": serialize_entry(getattr(cfg, "show_cast_info", None)),
                        "show_company": serialize_entry(getattr(cfg, "show_company", None)),
                    },
                    "emc": {
                        "Emc": serialize_entry(getattr(cfg, "Emc", None)),
                        "xemc_poster": serialize_entry(getattr(cfg, "xemc_poster", None)),
                        "xemc_backdrop": serialize_entry(getattr(cfg, "xemc_backdrop", None)),
                        "xemc_logo": serialize_entry(getattr(cfg, "xemc_logo", None)),
                        "xemc_info": serialize_entry(getattr(cfg, "xemc_info", None)),
                        "xemc_star": serialize_entry(getattr(cfg, "xemc_star", None)),
                        "xemc_cast": serialize_entry(getattr(cfg, "xemc_cast", None)),
                        "xemc_parental": serialize_entry(getattr(cfg, "xemc_parental", None)),
                    },
                    "plugins_utility": {
                        "Subssupportskins": serialize_entry(getattr(cfg, "Subssupportskins", None)),
                        "E2iplayerskins": serialize_entry(getattr(cfg, "E2iplayerskins", None)),
                    },
                    "apikey_download": {
                        "actapi": serialize_entry(getattr(cfg, "actapi", None)),
                        "tmdb": serialize_entry(getattr(cfg, "tmdb", None)),
                        "tmdb_api": getattr(cfg.tmdb_api, "value", ""),
                        "cache": serialize_entry(getattr(cfg, "cache", None)),
                        "download_poster_size": serialize_entry(getattr(cfg, "download_poster_size", None)),
                        "download_backdrop_size": serialize_entry(getattr(cfg, "download_backdrop_size", None)),
                        "pstdown": serialize_entry(getattr(cfg, "pstdown", None)),
                        "pscan_time": serialize_entry(getattr(cfg, "pscan_time", None)),
                        "bkddown": serialize_entry(getattr(cfg, "bkddown", None)),
                        "bscan_time": serialize_entry(getattr(cfg, "bscan_time", None)),
                    },
                    "custom_colors": {
                        "custom1": custom1_data,
                        "custom2": custom2_data,
                        "bg_color_choices": [{"value": c[0], "label": str(c[1])} for c in BG_COLOR_CHOICES],
                        "transparency_choices": [{"value": t[0], "label": str(t[1])} for t in TRANSPARENCY_CHOICES],
                    },
                    "substitutions_config": {
                        "backup_dir": folder,
                        "sub_file_path": sub_file,
                        "skip_file_path": skip_file,
                        "file_exists": os.path.exists(sub_file),
                        "search_method": search_method,
                        "name_preference": name_pref,
                        "rules_count": len(sub_items),
                        "skip_count": len(skips),
                    },
                }
                return json.dumps(settings, default=str).encode('utf-8')

            elif path.endswith("/substitutions"):
                folder, sub_file, skip_file, search_method, name_pref = get_substitution_config_info()
                subs, fmt = load_substitutions_data(sub_file)
                skips = load_skip_data(skip_file)

                return json.dumps({
                    "backup_dir": folder,
                    "path": sub_file,
                    "skip_path": skip_file,
                    "file_exists": os.path.exists(sub_file),
                    "format": fmt,
                    "search_method": search_method,
                    "name_preference": name_pref,
                    "substitutions": subs,
                    "skip": skips,
                }, ensure_ascii=False, default=str).encode('utf-8')

            elif path.endswith("/update/check"):
                cur_skin = get_current_skin()
                url = UPDATE_URLS.get(cur_skin, DEFAULT_UPDATE_URL)
                try:
                    req = Request(
                        url,
                        headers={
                            "User-Agent": (
                                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                                "AppleWebKit/537.36 (KHTML, like Gecko) "
                                "Chrome/124.0.0.0 Safari/537.36"
                            ),
                            "Accept": "application/json, text/plain, */*",
                        },
                    )
                    ctx = ssl.create_default_context()
                    ctx.check_hostname = False
                    ctx.verify_mode = ssl.CERT_NONE
                    try:
                        res = urlopen(req, timeout=5, context=ctx)
                    except Exception:
                        res = urlopen(req, timeout=5)

                    raw_bytes = res.read()
                    data = json.loads(raw_bytes.decode(
                        "utf-8", errors="ignore"))
                    remote_v = str(data.get("version", "8.6")).strip()
                    update_avail = is_newer("8.6", remote_v)
                    return json.dumps({
                        "success": True,
                        "current_version": "8.6",
                        "remote_version": remote_v,
                        "update_available": update_avail,
                        "changelog": data.get("changelog", "No changelog provided."),
                        "script_url": data.get("script_url", ""),
                        "package_url": data.get("package_url") or data.get("ipk_url", ""),
                    }, ensure_ascii=False, default=str).encode('utf-8')
                except Exception as e:
                    return json.dumps({"success": False, "error": str(e)}, default=str).encode('utf-8')

            return json.dumps({"error": "Endpoint not found"}, default=str).encode('utf-8')
        except Exception as err:
            request.setResponseCode(500)
            return json.dumps({"error": str(err)}, default=str).encode('utf-8')

    def render_POST(self, request):
        path = request.path.decode('utf-8', errors='ignore').rstrip('/')
        request.setHeader(b"Content-Type", b"application/json; charset=utf-8")
        request.setHeader(b"Access-Control-Allow-Origin", b"*")
        request.setHeader(b"Cache-Control",
                          b"no-cache, no-store, must-revalidate")

        try:
            content = request.content.read().decode('utf-8', errors='ignore')
            payload = json.loads(content) if content else {}
        except Exception as e:
            return json.dumps({"success": False, "error": f"Invalid JSON: {e}"}).encode('utf-8')

        # ----------------------------------------------------------------------
        # 1. SAVE SETTINGS & APPLY SKIN ON RECEIVER
        # ----------------------------------------------------------------------
        if path.endswith("/settings/save"):
            try:
                for key, val in payload.items():
                    if key == "Resolution":
                        val = resolution_for(get_current_skin(), val)
                    if key.startswith("_"):
                        continue
                    if key == "substitute_backup_dir":
                        try:
                            if hasattr(config.misc, "AglareSubstitute"):
                                config.misc.AglareSubstitute.backup_dir.value = str(
                                    val).strip()
                                config.misc.AglareSubstitute.backup_dir.save()
                        except Exception:
                            pass
                        continue
                    if key == "substitute_search_method":
                        try:
                            if hasattr(config.misc, "AglareSubstitute"):
                                config.misc.AglareSubstitute.search_method.value = str(
                                    val).strip()
                                config.misc.AglareSubstitute.search_method.save()
                        except Exception:
                            pass
                        continue
                    if key == "substitute_name_preference":
                        try:
                            if hasattr(config.misc, "AglareSubstitute"):
                                config.misc.AglareSubstitute.name_preference.value = str(
                                    val).strip()
                                config.misc.AglareSubstitute.name_preference.save()
                        except Exception:
                            pass
                        continue

                    if hasattr(cfg, key):
                        entry = getattr(cfg, key)
                        if isinstance(entry, (ConfigOnOff, ConfigYesNo)):
                            if isinstance(val, str):
                                entry.value = val.lower() in ("true", "1", "yes", "on")
                            else:
                                entry.value = bool(val)
                        elif isinstance(entry, ConfigInteger):
                            try:
                                entry.value = int(val)
                            except Exception:
                                pass
                        elif isinstance(entry, type(cfg.pscan_time)):
                            if isinstance(val, str) and ":" in val:
                                parts = val.split(":")
                                try:
                                    entry.value = [
                                        int(parts[0]), int(parts[1])]
                                except Exception:
                                    pass
                        else:
                            entry.value = val
                        entry.save()

                sync_infobar_dependents()
                for inf_key in ("InfobarStyle", "InfobarECM", "InfobarPosterx", "InfobarXtraevent"):
                    if hasattr(cfg, inf_key):
                        try:
                            getattr(cfg, inf_key).save()
                        except Exception:
                            pass

                cfg.save()
                configfile.save()

                if "webui_enabled" in payload or "webui_port" in payload:
                    restart_webui()

                force_restart = bool(payload.get("_auto_restart", False))
                apply_res = compile_and_apply_skin(force_restart=force_restart)

                return json.dumps({
                    "success": True,
                    "message": apply_res.get("message", "Settings saved and skin applied on receiver!"),
                    "skin_compiled": apply_res.get("success", False),
                    "reloaded": apply_res.get("reloaded", False),
                    "auto_restarting": apply_res.get("auto_restarting", False),
                }).encode('utf-8')
            except Exception as e:
                return json.dumps({"success": False, "error": str(e)}).encode('utf-8')

        # ----------------------------------------------------------------------
        # 2. TMDB CLEAN TITLE SEARCH
        # ----------------------------------------------------------------------
        elif path.endswith("/tmdb/search_titles"):
            query = str(payload.get("query", "")).strip()
            method = payload.get("method")
            name_pref = payload.get("name_preference")
            titles = search_tmdb_clean_titles(
                query, method=method, name_pref=name_pref)
            return json.dumps({"results": titles}, ensure_ascii=False).encode('utf-8')

        # ----------------------------------------------------------------------
        # 3. INTERACTIVE 10-IMAGE BROWSER
        # ----------------------------------------------------------------------
        elif path.endswith("/media/browse_search"):
            query = str(payload.get("title", "")).strip()
            rtype = str(payload.get("rtype", "Poster")).strip().capitalize()
            error = ""
            if not (getattr(getattr(cfg, "tmdb_api", None), "value", "") or "").strip():
                images, clean_title = [], query
                error = "Configure your TMDb API key first."
            else:
                try:
                    images, clean_title = fetch_top10_media_images(query, rtype=rtype)
                except (OSError, ValueError, TypeError, AttributeError):
                    images, clean_title = [], query
                    error = "TMDb images unavailable. Check your API key and connection."
            return json.dumps({
                "images": images,
                "clean_title": clean_title,
                "rtype": rtype,
                "count": len(images),
                "error": error,
            }, ensure_ascii=False).encode('utf-8')

        elif path.endswith("/media/save_selected"):
            file_path = str(payload.get("file_path", "")).strip()
            rtype = str(payload.get("rtype", "Poster")).strip().capitalize()
            title = str(payload.get("title", "")).strip()

            if not file_path or not title:
                return json.dumps({"success": False, "error": "File path and Title are required."}).encode('utf-8')

            ok, dest_file = save_selected_media_image(file_path, rtype, title)
            if ok:
                return json.dumps({
                    "success": True,
                    "message": f"Successfully downloaded and saved {rtype} for '{title}' to {dest_file}",
                    "path": dest_file,
                }).encode('utf-8')
            return json.dumps({"success": False, "error": dest_file}).encode('utf-8')

        # ----------------------------------------------------------------------
        # 4. EPG SUBSTITUTION MANAGEMENT
        # ----------------------------------------------------------------------
        elif path.endswith("/substitutions/config/save"):
            new_dir = str(payload.get("backup_dir", "")).strip()
            search_method = str(payload.get("search_method", "web")).strip()
            name_pref = str(payload.get(
                "name_preference", "original_name")).strip()
            try:
                if new_dir:
                    os.makedirs(new_dir, exist_ok=True)
                if hasattr(config.misc, "AglareSubstitute"):
                    if new_dir and hasattr(config.misc.AglareSubstitute, "backup_dir"):
                        config.misc.AglareSubstitute.backup_dir.value = new_dir
                        config.misc.AglareSubstitute.backup_dir.save()
                    if search_method in ("web", "api") and hasattr(config.misc.AglareSubstitute, "search_method"):
                        config.misc.AglareSubstitute.search_method.value = search_method
                        config.misc.AglareSubstitute.search_method.save()
                    if name_pref in ("name", "original_name") and hasattr(config.misc.AglareSubstitute, "name_preference"):
                        config.misc.AglareSubstitute.name_preference.value = name_pref
                        config.misc.AglareSubstitute.name_preference.save()
                    configfile.save()
                invalidate_sub_config_cache()
                return json.dumps({
                    "success": True,
                    "message": "Substitution settings saved successfully!",
                    "path": os.path.join(new_dir or "/etc/enigma2/aglare", "substitutions.json"),
                }).encode('utf-8')
            except Exception as e:
                return json.dumps({"success": False, "error": str(e)}).encode('utf-8')

        elif path.endswith("/substitutions/path/save"):
            new_dir = str(payload.get("backup_dir", "")).strip()
            if not new_dir:
                return json.dumps({"success": False, "error": "Folder path cannot be empty"}).encode('utf-8')
            try:
                os.makedirs(new_dir, exist_ok=True)
                if hasattr(config.misc, "AglareSubstitute") and hasattr(config.misc.AglareSubstitute, "backup_dir"):
                    config.misc.AglareSubstitute.backup_dir.value = new_dir
                    config.misc.AglareSubstitute.backup_dir.save()
                    configfile.save()
                invalidate_sub_config_cache()
                return json.dumps({
                    "success": True,
                    "message": f"Substitution path set to {new_dir}",
                    "path": os.path.join(new_dir, "substitutions.json"),
                }).encode('utf-8')
            except Exception as e:
                return json.dumps({"success": False, "error": str(e)}).encode('utf-8')

        elif path.endswith("/substitutions/add"):
            original = str(payload.get("original", "")).lower().strip()
            replacement = str(payload.get("replacement", "")).lower().strip()
            editable_query = str(payload.get(
                "editable_query", "")).lower().strip()
            method = str(payload.get("method", "")).strip()

            if not original or not replacement:
                return json.dumps({"success": False, "error": "Both original and replacement titles are required."}).encode('utf-8')

            if not method:
                if editable_query:
                    method = "replace" if original == editable_query else "set"
                else:
                    method = "set"

            _, sub_file, _, _, _ = get_substitution_config_info()
            items, fmt = load_substitutions_data(sub_file)

            found = False
            for it in items:
                if it["original"].lower().strip() == original:
                    it["replacement"] = replacement
                    it["method"] = method
                    found = True
                    break

            if not found:
                items.append(
                    {"original": original, "replacement": replacement, "method": method})

            ok, err = save_substitutions_data(sub_file, items, fmt)
            if not ok:
                return json.dumps({"success": False, "error": err}).encode('utf-8')

            invalidate_sub_config_cache()
            return json.dumps({
                "success": True,
                "overridden": found,
                "message": f"Substitution saved to JSON: '{original}' -> '{replacement}' [{method}]",
                "path": sub_file,
            }).encode('utf-8')

        elif path.endswith("/substitutions/edit"):
            old_original = str(payload.get("old_original", "")).lower().strip()
            new_original = str(payload.get("original", "")).lower().strip()
            new_replacement = str(payload.get(
                "replacement", "")).lower().strip()
            new_method = str(payload.get("method", "set")).strip()

            if not old_original or not new_original or not new_replacement:
                return json.dumps({"success": False, "error": "Fields cannot be empty."}).encode('utf-8')

            _, sub_file, _, _, _ = get_substitution_config_info()
            items, fmt = load_substitutions_data(sub_file)

            for it in items:
                if it["original"].lower().strip() == old_original:
                    it["original"] = new_original
                    it["replacement"] = new_replacement
                    it["method"] = new_method
                    break

            ok, err = save_substitutions_data(sub_file, items, fmt)
            if not ok:
                return json.dumps({"success": False, "error": err}).encode('utf-8')

            invalidate_sub_config_cache()
            return json.dumps({"success": True, "message": "Substitution rule updated."}).encode('utf-8')

        elif path.endswith("/substitutions/delete"):
            original = str(payload.get("original", "")).lower().strip()
            _, sub_file, _, _, _ = get_substitution_config_info()
            items, fmt = load_substitutions_data(sub_file)

            items = [it for it in items if it["original"].lower().strip()
                     != original]
            ok, err = save_substitutions_data(sub_file, items, fmt)
            if not ok:
                return json.dumps({"success": False, "error": err}).encode('utf-8')

            invalidate_sub_config_cache()
            return json.dumps({"success": True, "message": f"Substitution removed for '{original}'!"}).encode('utf-8')

        elif path.endswith("/substitutions/delete_event_info"):
            title = str(payload.get("title", "")).strip()
            if not title:
                return json.dumps({"success": False, "error": "Event title required."}).encode('utf-8')
            deleted_count = delete_event_cached_info(title)
            return json.dumps({
                "success": True,
                "deleted_count": deleted_count,
                "message": f"Deleted {deleted_count} cached file(s) for '{title}'",
            }).encode('utf-8')

        elif path.endswith("/substitutions/skip/toggle"):
            title = str(payload.get("title", "")).lower().strip()
            if not title or title in ("no event", "no information", "no epg event available"):
                return json.dumps({"success": False, "error": "Valid event title required"}).encode('utf-8')
            _, _, skip_file, _, _ = get_substitution_config_info()
            skips = load_skip_data(skip_file)

            lower_map = [s.lower().strip() for s in skips]
            if title in lower_map:
                skips = [s for s in skips if s.lower().strip() != title]
                skipped_now = False
                msg = f"Event '{title}' removed from skip.json (Un-Skipped)!"
            else:
                skips.append(title)
                skipped_now = True
                msg = f"Event '{title}' added to skip.json successfully!"

            ok, err = save_skip_data(skip_file, skips)
            if not ok:
                return json.dumps({"success": False, "error": err}).encode('utf-8')
            invalidate_sub_config_cache()
            return json.dumps({
                "success": True,
                "skipped": skipped_now,
                "message": msg,
            }).encode('utf-8')

        elif path.endswith("/substitutions/skip/add"):
            title = str(payload.get("title", "")).lower().strip()
            if not title:
                return json.dumps({"success": False, "error": "Title required"}).encode('utf-8')
            _, _, skip_file, _, _ = get_substitution_config_info()
            skips = load_skip_data(skip_file)
            if not any(s.lower().strip() == title for s in skips):
                skips.append(title)
            ok, err = save_skip_data(skip_file, skips)
            if not ok:
                return json.dumps({"success": False, "error": err}).encode('utf-8')
            invalidate_sub_config_cache()
            return json.dumps({"success": True, "message": f"Added '{title}' to skip.json."}).encode('utf-8')

        elif path.endswith("/substitutions/unskip"):
            title = str(payload.get("title", "")).lower().strip()
            _, _, skip_file, _, _ = get_substitution_config_info()
            skips = load_skip_data(skip_file)
            skips = [s for s in skips if s.lower().strip() != title]
            ok, err = save_skip_data(skip_file, skips)
            if not ok:
                return json.dumps({"success": False, "error": err}).encode('utf-8')
            invalidate_sub_config_cache()
            return json.dumps({"success": True, "message": f"Removed '{title}' from skip.json."}).encode('utf-8')

        # ----------------------------------------------------------------------
        # 5. TMDB KEY & MEDIA UTILITY
        # ----------------------------------------------------------------------
        elif path.endswith("/tmdb/save"):
            key = str(payload.get("key", "")).strip()
            if not key:
                return json.dumps({"success": False, "error": "API Key cannot be empty"}).encode('utf-8')
            try:
                cfg.tmdb_api.value = key
                cfg.tmdb_api.save()
                configfile.save()

                cur_skin = get_current_skin()
                skin_tmdb_file = f"/usr/share/enigma2/{cur_skin}/tmdb_api"
                if os.path.exists(os.path.dirname(skin_tmdb_file)):
                    with open(skin_tmdb_file, "w", encoding="utf-8") as f:
                        f.write(key)

                aglare_key_dir = "/etc/enigma2/aglare"
                os.makedirs(aglare_key_dir, exist_ok=True)
                with open(os.path.join(aglare_key_dir, "tmdb_key"), "w", encoding="utf-8") as f:
                    f.write(key)

                return json.dumps({"success": True, "message": "TMDB API Key saved successfully!"}).encode('utf-8')
            except Exception as e:
                return json.dumps({"success": False, "error": str(e)}).encode('utf-8')

        elif path.endswith("/tmdb/test"):
            key = str(payload.get("key") or getattr(
                cfg.tmdb_api, "value", "")).strip()
            if not key:
                return json.dumps({"valid": False, "message": "Configure your TMDb API key first."}).encode("utf-8")
            test_url = f"https://api.themoviedb.org/3/configuration?api_key={key}"
            try:
                ctx = ssl.create_default_context()
                ctx.check_hostname = False
                ctx.verify_mode = ssl.CERT_NONE
                req = Request(test_url, headers={"User-Agent": "Aglare-WebUI"})
                try:
                    res = urlopen(req, timeout=5, context=ctx)
                except Exception:
                    res = urlopen(req, timeout=5)

                if res.status == 200:
                    return json.dumps({"valid": True, "message": "TMDB API Key is valid and active!"}).encode('utf-8')
                return json.dumps({"valid": False, "message": "Unexpected response from TMDB"}).encode('utf-8')
            except Exception as e:
                return json.dumps({"valid": False, "message": f"Validation failed: {e}"}).encode('utf-8')

        elif path.endswith("/media/clean"):
            p_dir = get_media_cache_dir("poster")
            b_dir = get_media_cache_dir("backdrop")
            cleaned = 0
            for d in [p_dir, b_dir, "/tmp/poster", "/tmp/backdrop", "/tmp/Aglare_download"]:
                if os.path.exists(d):
                    for f in glob.glob(os.path.join(d, "*.*")):
                        try:
                            os.remove(f)
                            cleaned += 1
                        except Exception:
                            pass
            invalidate_sub_config_cache()
            return json.dumps({"success": True, "message": f"Successfully deleted {cleaned} cached files."}).encode('utf-8')

        # ----------------------------------------------------------------------
        # 6. ONLINE UPDATE, SKIN RELOAD & GUI RESTART
        # ----------------------------------------------------------------------
        elif path.endswith("/update/install"):
            script_url = payload.get("script_url")
            pkg_url = payload.get("package_url")

            def _run_install():
                if script_url and not script_url.endswith(".ipk"):
                    cmd = (
                        f"wget --no-check-certificate -qO - {normalize_github_url(script_url)} "
                        "| /bin/sh"
                    )
                    os.system(cmd)
                elif pkg_url or (script_url and script_url.endswith(".ipk")):
                    dl = pkg_url or script_url
                    os.system(
                        f"wget --no-check-certificate -qO /tmp/aglare.ipk {dl} && opkg install --force-overwrite /tmp/aglare.ipk && rm -f /tmp/aglare.ipk"
                    )

            threading.Thread(target=_run_install, daemon=True).start()
            return json.dumps({"success": True, "message": "Installation launched in background."}).encode('utf-8')

        elif path.endswith("/skin/reload"):
            state = reload_enigma2_skin_now(auto_restart_on_fail=True)
            return json.dumps({
                "success": True,
                "reloaded": state.get("reloaded", False),
                "restarting": state.get("restarting", False),
                "message": "Skin reloaded dynamically!" if state.get("reloaded") else "Dynamic reload unavailable; restarting GUI...",
            }).encode('utf-8')

        elif path.endswith("/gui/restart"):
            if reactor:
                reactor.callLater(0.5, restart_enigma2_gui)
            else:
                restart_enigma2_gui()
            return json.dumps({"success": True, "message": "Restarting Enigma2 GUI..."}).encode('utf-8')

        return json.dumps({"error": "Unknown POST route"}).encode('utf-8')


# ==============================================================================
# HTML DASHBOARD TEMPLATE
# ==============================================================================

WEBUI_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Aglare Skin Master Control Center</title>
<style>
:root {
  --bg-primary: #0b0f19;
  --bg-card: #151d30;
  --bg-input: #1f2a44;
  --border: #293859;
  --accent: #00d2ff;
  --accent-hover: #00b4db;
  --orange: #ff6d00;
  --gold: #ffd700;
  --text-main: #f1f5f9;
  --text-muted: #94a3b8;
  --success: #10b981;
  --danger: #ef4444;
  --warning: #f59e0b;
}
* { box-sizing: border-box; margin: 0; padding: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; }
body {
  background-color: var(--bg-primary);
  color: var(--text-main);
  min-height: 100vh;
  display: flex;
  flex-direction: column;
}
header {
  background: var(--bg-card);
  border-bottom: 1px solid var(--border);
  padding: 1rem 2rem;
  display: flex;
  justify-content: space-between;
  align-items: center;
  position: sticky;
  top: 0;
  z-index: 50;
  flex-wrap: wrap;
  gap: 12px;
}
.brand {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}
.brand h1 {
  font-size: 1.4rem;
  font-weight: 700;
  background: linear-gradient(135deg, #00d2ff, #3a7bd5);
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
}
.badge {
  background: var(--bg-input);
  border: 1px solid var(--border);
  padding: 4px 10px;
  border-radius: 9999px;
  font-size: 0.75rem;
  color: var(--accent);
}
.badge-success { background: rgba(16, 185, 129, 0.15); color: #10b981; border-color: #10b981; }
.badge-warning { background: rgba(245, 158, 11, 0.15); color: #f59e0b; border-color: #f59e0b; }
.badge-danger { background: rgba(239, 68, 68, 0.15); color: #ef4444; border-color: #ef4444; }
.header-actions {
  display: flex;
  gap: 10px;
  align-items: center;
  flex-wrap: wrap;
}
.btn {
  padding: 8px 16px;
  border-radius: 8px;
  border: none;
  font-size: 0.9rem;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.2s ease;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
}
.btn-primary { background: linear-gradient(135deg, #00d2ff, #0077ff); color: #fff; }
.btn-primary:hover { opacity: 0.92; transform: translateY(-1px); }
.btn-orange { background: linear-gradient(135deg, #ff6d00, #e65100); color: #fff; }
.btn-orange:hover { opacity: 0.92; transform: translateY(-1px); }
.btn-success { background: var(--success); color: #fff; }
.btn-warning { background: var(--warning); color: #000; }
.btn-danger { background: var(--danger); color: #fff; }
.btn-secondary { background: var(--bg-input); color: var(--text-main); border: 1px solid var(--border); }
.btn-secondary:hover { background: var(--border); }

/* Tabs */
.tabs-nav {
  display: flex;
  gap: 8px;
  padding: 0 2rem;
  background: var(--bg-card);
  border-bottom: 1px solid var(--border);
  overflow-x: auto;
}
.tab-btn {
  padding: 12px 18px;
  background: none;
  border: none;
  color: var(--text-muted);
  font-weight: 600;
  font-size: 0.95rem;
  cursor: pointer;
  border-bottom: 3px solid transparent;
  transition: all 0.2s;
  white-space: nowrap;
}
.tab-btn.active {
  color: var(--accent);
  border-bottom-color: var(--accent);
}
.tab-btn:hover { color: var(--text-main); }

/* Main layout */
main {
  flex: 1;
  padding: 2rem;
  max-width: 1440px;
  margin: 0 auto;
  width: 100%;
}
.tab-content { display: none; }
.tab-content.active { display: block; }

/* Cards & Grid */
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 1.5rem; }
.card {
  background: var(--bg-card);
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 1.5rem;
  box-shadow: 0 4px 12px rgba(0,0,0,0.3);
}
.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 1.25rem;
  border-bottom: 1px solid var(--border);
  padding-bottom: 0.75rem;
  flex-wrap: wrap;
  gap: 8px;
}
.card-title { font-size: 1.1rem; font-weight: 600; color: #fff; }

/* Forms */
.form-group { margin-bottom: 1.1rem; }
.form-group label {
  display: block;
  font-size: 0.85rem;
  font-weight: 500;
  color: var(--text-muted);
  margin-bottom: 6px;
}
select, input[type="text"], input[type="number"] {
  width: 100%;
  padding: 10px 12px;
  background: var(--bg-input);
  border: 1px solid var(--border);
  border-radius: 6px;
  color: var(--text-main);
  font-size: 0.9rem;
  outline: none;
  transition: border-color 0.2s;
}
select:focus, input:focus { border-color: var(--accent); }
select:disabled { opacity: 0.55; cursor: not-allowed; }

/* Enigma2 Substitute Screen Replica Styles */
.sub-row {
  display: grid;
  grid-template-columns: 220px 1fr;
  gap: 12px;
  align-items: center;
  margin-bottom: 14px;
}
@media (max-width: 768px) {
  .sub-row { grid-template-columns: 1fr; }
}
.sub-label {
  font-size: 0.95rem;
  font-weight: 600;
  color: #a0a0a0;
}
.event-cell-wrapper {
  display: grid;
  grid-template-columns: auto 1fr auto;
  gap: 8px;
  align-items: center;
}
.event-cell {
  background: #1a222c;
  border: 2px solid var(--border);
  border-radius: 8px;
  padding: 10px 16px;
  color: #ffffff;
  font-size: 1.05rem;
  font-weight: 700;
  min-height: 44px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}
.editable-query-input {
  background: #1a222c !important;
  border: 2px solid #3a4b6e !important;
  color: var(--gold) !important;
  font-size: 1.05rem !important;
  font-weight: 700 !important;
  padding: 10px 16px !important;
  border-radius: 8px !important;
}
.editable-query-input:focus {
  border-color: var(--orange) !important;
}
.tmdb-results-list {
  background: #1a222c;
  border: 1px solid var(--border);
  border-radius: 10px;
  max-height: 340px;
  overflow-y: auto;
  padding: 6px;
  margin-top: 8px;
}
.tmdb-result-item {
  padding: 11px 16px;
  border-radius: 8px;
  font-size: 1rem;
  font-weight: 600;
  color: #f1f5f9;
  cursor: pointer;
  display: flex;
  justify-content: space-between;
  align-items: center;
  transition: all 0.15s ease;
  margin-bottom: 4px;
}
.tmdb-result-item:hover {
  background: rgba(255, 109, 0, 0.25);
}
.tmdb-result-item.selected {
  background: var(--orange);
  color: #ffffff;
  box-shadow: 0 2px 10px rgba(255, 109, 0, 0.4);
}
.e2-button-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 16px;
  padding-top: 14px;
  border-top: 1px solid var(--border);
}
.e2-key-btn {
  padding: 9px 16px;
  border-radius: 8px;
  background: #232c39;
  color: #fff;
  font-weight: 600;
  font-size: 0.88rem;
  border: 1px solid var(--border);
  border-bottom-width: 4px;
  cursor: pointer;
  transition: transform 0.15s, background 0.15s;
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
.e2-key-btn:hover { background: #2d3848; transform: translateY(-1px); }
.e2-key-red { border-bottom-color: #ef4444; }
.e2-key-green { border-bottom-color: #10b981; }
.e2-key-yellow { border-bottom-color: #eab308; }
.e2-key-blue { border-bottom-color: #3b82f6; }
.e2-key-ok { border-bottom-color: #ff6d00; background: rgba(255, 109, 0, 0.18); }
.e2-key-info { border-bottom-color: #5bc0de; color: #5bc0de; }

/* Presets */
.presets-bar {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  margin-bottom: 1.5rem;
  padding: 1rem;
  background: var(--bg-card);
  border: 1px solid var(--border);
  border-radius: 12px;
}
.preset-chip {
  padding: 8px 14px;
  border-radius: 8px;
  border: 1px solid var(--border);
  background: var(--bg-input);
  color: var(--text-main);
  font-size: 0.85rem;
  font-weight: 600;
  cursor: pointer;
  display: flex;
  align-items: center;
  gap: 8px;
  transition: all 0.2s;
}
.preset-chip:hover { border-color: var(--accent); transform: scale(1.02); }
.color-dot { width: 14px; height: 14px; border-radius: 50%; display: inline-block; }

/* Color tile */
.color-tile {
  background: var(--bg-input);
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.color-tile-top {
  display: flex;
  align-items: center;
  gap: 10px;
}
.color-picker-input {
  width: 44px;
  height: 44px;
  border: none;
  border-radius: 8px;
  background: none;
  cursor: pointer;
}
.color-details { flex: 1; }
.color-details strong { font-size: 0.85rem; display: block; color: #fff; }
.color-details span { font-size: 0.75rem; color: var(--text-muted); }
.alpha-slider { width: 100%; accent-color: var(--accent); }

/* Live Infobar Preview */
.live-preview {
  margin-top: 2rem;
  background: var(--bg-card);
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 1.5rem;
}
.infobar-mock {
  border-radius: 8px;
  padding: 1.25rem;
  position: relative;
  overflow: hidden;
  border: 1px solid rgba(255,255,255,0.1);
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.infobar-title { font-size: 1.25rem; font-weight: bold; }
.infobar-progress { height: 6px; background: rgba(255,255,255,0.2); border-radius: 3px; margin: 10px 0; overflow: hidden; }
.infobar-fill { height: 100%; width: 45%; }

/* Image Browser Cards */
.img-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(180px, 1fr));
  gap: 1rem;
  margin-top: 1rem;
}
.img-card {
  background: var(--bg-input);
  border: 2px solid var(--border);
  border-radius: 8px;
  padding: 8px;
  text-align: center;
  cursor: pointer;
  transition: all 0.2s;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.img-card:hover { border-color: var(--accent); transform: translateY(-2px); }
.img-card.selected { border-color: var(--success); box-shadow: 0 0 12px rgba(16, 185, 129, 0.4); }
.img-card img {
  width: 100%;
  height: 220px;
  object-fit: cover;
  border-radius: 6px;
  background: #000;
}
.img-card.backdrop img {
  height: 120px;
}
.img-meta {
  font-size: 0.75rem;
  color: var(--text-muted);
  display: flex;
  justify-content: space-between;
}

/* Table */
table { width: 100%; border-collapse: collapse; margin-top: 1rem; }
th, td { padding: 12px; text-align: left; border-bottom: 1px solid var(--border); font-size: 0.9rem; }
th { color: var(--text-muted); font-weight: 600; }
tr:hover td { background: var(--bg-input); }

/* Toast */
#toast {
  position: fixed;
  bottom: 2rem;
  right: 2rem;
  background: var(--bg-card);
  border: 1px solid var(--accent);
  padding: 1rem 1.5rem;
  border-radius: 8px;
  box-shadow: 0 8px 24px rgba(0,0,0,0.5);
  font-weight: 600;
  display: none;
  z-index: 999;
}
</style>
</head>
<body>

<header>
  <div class="brand">
    <h1>AGLARE SKIN MASTER</h1>
    <span class="badge" id="skinBadge">Loading...</span>
    <span class="badge" id="ipBadge">IP</span>
    <span class="badge" id="resBadge">—</span>
  </div>
  <div class="header-actions">
    <label style="font-size:0.85rem;display:flex;align-items:center;gap:6px;cursor:pointer;margin-right:8px;" title="If unchecked, the skin reloads dynamically and only restarts GUI if dynamic reload fails.">
      <input type="checkbox" id="autoRestartCheck"> Force GUI Restart on Save
    </label>
    <button class="btn btn-primary" onclick="saveAndApplySkin()">💾 Save & Apply Skin</button>
    <button class="btn btn-secondary" onclick="reloadSkinNow()">🔄 Reload Skin</button>
    <button class="btn btn-secondary" onclick="restartGUI()">⚡ Restart GUI</button>
  </div>
</header>

<div class="tabs-nav">
  <button class="tab-btn active" onclick="openTab('skinTab')">🎨 Skin Options</button>
  <button class="tab-btn" onclick="openTab('togglesTab')">🎛️ Display Toggles & EMC</button>
  <button class="tab-btn" onclick="openTab('colorTab')">🌈 Color Studio</button>
  <button class="tab-btn" onclick="openTab('mediaTab')">🎬 Posters & Renderers</button>
  <button class="tab-btn" onclick="openTab('epgTab')">📺 EPG Substitutions</button>
  <button class="tab-btn" onclick="openTab('updateTab')">🔄 Online Updates</button>
</div>

<main>
  <!-- 1. SKIN OPTIONS TAB -->
  <div id="skinTab" class="tab-content active">
    <div class="grid">
      <div class="card">
        <div class="card-header"><span class="card-title">General Skin Setup</span></div>
        <div class="form-group"><label>Skin Resolution</label><select id="Resolution" onchange="markDirty()"></select></div>
        <div class="form-group"><label>Color Style Mode</label><select id="colorSelector" onchange="onColorSelectorChange()"></select></div>
        <div class="form-group"><label>Select Your Font</label><select id="FontStyle" onchange="markDirty()"></select></div>
        <div class="form-group"><label>Skin Base Style</label><select id="skinSelector" onchange="markDirty()"></select></div>
        <div class="form-group"><label>Animation Style</label><select id="anim_style" onchange="markDirty()"></select></div>
        <div class="form-group"><label>Animation Speed</label><select id="anim_speed" onchange="markDirty()"></select></div>
        <div class="form-group"><label>VolumeBar Style</label><select id="VolumeBar" onchange="markDirty()"></select></div>
        <div class="form-group"><label>Bitrate Unit</label><select id="bitrate_unit" onchange="markDirty()"></select></div>
        <div class="form-group"><label>Enable WebUI Server</label><select id="webui_enabled" onchange="markDirty()"></select></div>
        <div class="form-group"><label>WebUI Server Port</label><input type="number" id="webui_port" min="1024" max="65535" onchange="markDirty()"></div>
      </div>

      <div class="card">
        <div class="card-header"><span class="card-title">Infobar Components</span></div>
        <div class="form-group">
          <label>InfoBar Style</label>
          <select id="InfobarStyle" onchange="onInfobarRulesChange()"></select>
          <div id="infobarRuleHint" style="font-size:0.75rem;color:var(--accent);margin-top:4px;display:none;"></div>
        </div>
        <div class="form-group"><label>InfoBar ECM</label><select id="InfobarECM" onchange="onInfobarRulesChange()"></select></div>
        <div class="form-group"><label>InfoBar PosterX</label><select id="InfobarPosterx" onchange="markDirty()"></select></div>
        <div class="form-group"><label>InfoBar Xtraevent</label><select id="InfobarXtraevent" onchange="markDirty()"></select></div>
        <div class="form-group"><label>InfoBar Date</label><select id="InfobarDate" onchange="markDirty()"></select></div>
        <div class="form-group"><label>InfoBar Weather</label><select id="InfobarWeather" onchange="markDirty()"></select></div>
        <div class="form-group"><label>Infobar Poster Size</label><select id="infobar_poster_size" onchange="markDirty()"></select></div>
        <div class="form-group"><label>Infobar Backdrop Size</label><select id="infobar_backdrop_size" onchange="markDirty()"></select></div>
      </div>

      <div class="card">
        <div class="card-header"><span class="card-title">Second Infobar</span></div>
        <div class="form-group"><label>SecondInfobar Style</label><select id="SecondInfobarStyle" onchange="markDirty()"></select></div>
        <div class="form-group"><label>SecondInfobar Weather</label><select id="SecondInfobarWeather" onchange="markDirty()"></select></div>
        <div class="form-group"><label>SecondInfobar Posterx</label><select id="SecondInfobarPosterx" onchange="markDirty()"></select></div>
        <div class="form-group"><label>SecondInfobar Xtraevent</label><select id="SecondInfobarXtraevent" onchange="markDirty()"></select></div>
      </div>

      <div class="card">
        <div class="card-header"><span class="card-title">Channel Selection & Appearance</span></div>
        <div class="form-group"><label>ChannelSelection Style</label><select id="ChannSelector" onchange="markDirty()"></select></div>
        <div class="form-group"><label>ChannelSelection PIG Style</label><select id="ChannSelectorPIG" onchange="markDirty()"></select></div>
        <div class="form-group"><label>EventView Style</label><select id="EventView" onchange="markDirty()"></select></div>
        <div class="form-group"><label>Channel Foreground Color</label><select id="ChannForegroundColor" onchange="markDirty()"></select></div>
        <div class="form-group"><label>Channel Selected Foreground Color</label><select id="ChannForegroundColorSelected" onchange="markDirty()"></select></div>
        <div class="form-group"><label>Channel Description Color</label><select id="ChannServiceDescriptionColor" onchange="markDirty()"></select></div>
        <div class="form-group"><label>Channel Selected Description Color</label><select id="ChannServiceDescriptionColorSelected" onchange="markDirty()"></select></div>
        <div class="form-group"><label>Channel Scrollbar Foreground Color</label><select id="ChannScrollbarForegroundColor" onchange="markDirty()"></select></div>
        <div class="form-group"><label>ECM Short Format</label><select id="myemupara" onchange="markDirty()"></select></div>
      </div>
    </div>
  </div>

  <!-- 2. DISPLAY TOGGLES & EMC TAB -->
  <div id="togglesTab" class="tab-content">
    <div class="grid">
      <div class="card">
        <div class="card-header"><span class="card-title">Event Display Toggles</span></div>
        <div class="form-group"><label>Enable Poster</label><select id="show_poster" onchange="markDirty()"></select></div>
        <div class="form-group"><label>Enable Backdrop</label><select id="show_backdrop" onchange="markDirty()"></select></div>
        <div class="form-group"><label>Enable Logo</label><select id="show_logo" onchange="markDirty()"></select></div>
        <div class="form-group"><label>Enable Rating Star</label><select id="show_stars" onchange="markDirty()"></select></div>
        <div class="form-group"><label>Enable Parental Icons</label><select id="info_parental_mode" onchange="markDirty()"></select></div>
        <div class="form-group"><label>Enable Display InfoEvents</label><select id="info_display_mode" onchange="markDirty()"></select></div>
        <div class="form-group"><label>Enable Display Genre Icons</label><select id="genre_source" onchange="markDirty()"></select></div>
        <div class="form-group"><label>Enable Cast</label><select id="show_cast" onchange="markDirty()"></select></div>
        <div class="form-group"><label>Enable Cast Info</label><select id="show_cast_info" onchange="markDirty()"></select></div>
        <div class="form-group"><label>Enable Company</label><select id="show_company" onchange="markDirty()"></select></div>
      </div>

      <div class="card">
        <div class="card-header"><span class="card-title">EMC (Movie Center) Display</span></div>
        <div class="form-group"><label>EMC Screens Style</label><select id="Emc" onchange="markDirty()"></select></div>
        <div class="form-group"><label>Enable Display XMC Poster</label><select id="xemc_poster" onchange="markDirty()"></select></div>
        <div class="form-group"><label>Enable Display XMC Backdrop</label><select id="xemc_backdrop" onchange="markDirty()"></select></div>
        <div class="form-group"><label>Enable Display XMC Logo</label><select id="xemc_logo" onchange="markDirty()"></select></div>
        <div class="form-group"><label>Enable Display XMC Info</label><select id="xemc_info" onchange="markDirty()"></select></div>
        <div class="form-group"><label>Enable Display XMC Star</label><select id="xemc_star" onchange="markDirty()"></select></div>
        <div class="form-group"><label>Enable Display XMC Cast</label><select id="xemc_cast" onchange="markDirty()"></select></div>
        <div class="form-group"><label>Enable Display XMC Parental</label><select id="xemc_parental" onchange="markDirty()"></select></div>
      </div>

      <div class="card">
        <div class="card-header"><span class="card-title">Special Plugins & Clean</span></div>
        <div class="form-group"><label>Support SubsSupport Skins</label><select id="Subssupportskins" onchange="markDirty()"></select></div>
        <div class="form-group"><label>Support E2iPlayer Skins</label><select id="E2iplayerskins" onchange="markDirty()"></select></div>
        <div style="margin-top:2rem;">
          <button class="btn btn-danger" style="width:100%;" onclick="cleanMediaCache()">🧹 Clean Cached PNG / JPG Files</button>
          <p style="font-size:0.8rem;color:var(--text-muted);margin-top:8px;">Deletes all cached poster and backdrop files from device memory & storage.</p>
        </div>
      </div>
    </div>
  </div>

  <!-- 3. COLOR STUDIO TAB -->
  <div id="colorTab" class="tab-content">
    <div class="presets-bar">
      <span style="font-weight:bold;align-self:center;margin-right:8px;">🎨 Professional Themes:</span>
      <button class="preset-chip" onclick="applyPreset('midnight')"><span class="color-dot" style="background:#00d2ff"></span>Midnight Neon</button>
      <button class="preset-chip" onclick="applyPreset('oled')"><span class="color-dot" style="background:#00ff88"></span>OLED Deep Black</button>
      <button class="preset-chip" onclick="applyPreset('nord')"><span class="color-dot" style="background:#88c0d0"></span>Nordic Slate</button>
      <button class="preset-chip" onclick="applyPreset('emerald')"><span class="color-dot" style="background:#00f090"></span>Emerald Cyber</button>
      <button class="preset-chip" onclick="applyPreset('amethyst')"><span class="color-dot" style="background:#b866ff"></span>Royal Amethyst</button>
      <button class="preset-chip" onclick="applyPreset('sunset')"><span class="color-dot" style="background:#ff6b3d"></span>Sunset Ember</button>
      <button class="preset-chip" onclick="applyPreset('titanium')"><span class="color-dot" style="background:#9ca3af"></span>Titanium Gray</button>
      <button class="preset-chip" onclick="applyPreset('aqua')"><span class="color-dot" style="background:#22d3ee"></span>Aqua Glass</button>
    </div>

    <div style="display:flex;gap:12px;align-items:center;margin-bottom:1rem;">
      <span style="font-weight:600;">Custom Editing Mode:</span>
      <button class="btn btn-secondary active" id="btnModeCustom1" onclick="switchCustomMode('custom1')">Custom 1 (Hex + %)</button>
      <button class="btn btn-secondary" id="btnModeCustom2" onclick="switchCustomMode('custom2')">Custom 2 (Predefined Colors)</button>
    </div>

    <div class="grid" id="colorGrid"></div>

    <div class="live-preview">
      <h3 style="margin-bottom:1rem;">Infobar Live Visual Preview</h3>
      <div class="infobar-mock" id="mockInfobar">
        <div>
          <div class="infobar-title" id="mockTitle">1. Sky Cinema HD - Marvel Avengers</div>
          <div style="font-size:0.85rem; opacity:0.8; margin-top:4px;"><span id="resDimensions"></span> • Dolby Digital • 16:9 • DVB-S2</div>
          <div class="infobar-progress"><div class="infobar-fill" id="mockProgress"></div></div>
          <div style="font-size:0.85rem;" id="mockTime">20:15 - 22:45 (Remaining: 45 min)</div>
        </div>
        <div style="text-align:right;">
          <span class="badge" style="background:rgba(255,255,255,0.1);">ECM: 0.124s</span>
        </div>
      </div>
    </div>
  </div>

  <!-- 4. POSTERS & RENDERERS TAB -->
  <div id="mediaTab" class="tab-content">
    <div class="card" style="margin-bottom:1.5rem;">
      <div class="card-header">
        <span class="card-title">Select Wanted Poster, Backdrop & Logo (Top 10 Images Downloaded)</span>
        <div style="display:flex;gap:6px;">
          <button class="btn btn-secondary active" id="btnRtypePoster" onclick="switchMediaBrowseRtype('Poster')">🖼️ Poster</button>
          <button class="btn btn-secondary" id="btnRtypeBackdrop" onclick="switchMediaBrowseRtype('Backdrop')">🌄 Backdrop</button>
          <button class="btn btn-secondary" id="btnRtypeLogo" onclick="switchMediaBrowseRtype('Logo')">🏷️ Logo</button>
        </div>
      </div>
      <p style="font-size:0.85rem;color:var(--text-muted);margin-bottom:1rem;">
        Search TMDB for any movie or series. It fetches 10 high-quality images prioritized by language (English, Arabic, French, German). Click an image to select it, then save it directly to the receiver.
      </p>
      <div style="display:grid;grid-template-columns:1fr auto;gap:12px;align-items:end;">
        <div class="form-group" style="margin:0;">
          <label>Search Query / Title (Auto-detected from current EPG or enter custom)</label>
          <input type="text" id="browserSearchInput" placeholder="e.g. el hareef or Fast & Furious">
        </div>
        <button class="btn btn-primary" style="height:42px;" onclick="fetchTop10Images()">🔍 Search & Fetch 10 Images</button>
      </div>

      <div id="browserResultsStatus" style="margin-top:12px;font-size:0.85rem;color:var(--accent);"></div>
      <div class="img-grid" id="top10Grid"></div>

      <div id="selectedImageAction" style="margin-top:1rem;display:none;background:var(--bg-input);padding:1rem;border-radius:8px;border:1px solid var(--border);justify-content:space-between;align-items:center;">
        <div>
          <span>Selected Image #<strong id="selectedImgNum" style="color:#fff;">1</strong> (<span id="selectedImgLang"></span> - <span id="selectedImgRes"></span>)</span>
        </div>
        <button class="btn btn-success" onclick="saveSelectedImage()">💾 Save & Set This Image on Receiver</button>
      </div>
    </div>

    <div class="grid">
      <div class="card">
        <div class="card-header"><span class="card-title">Scraper & Download Settings</span></div>
        <div class="form-group"><label>API Key Setup Activated</label><select id="actapi" onchange="markDirty()"></select></div>
        <div class="form-group"><label>TMDB Provider Active</label><select id="tmdb" onchange="markDirty()"></select></div>
        <div class="form-group"><label>Use Cache On Download</label><select id="cache" onchange="markDirty()"></select></div>
        <div class="form-group"><label>Download Poster Size</label><select id="download_poster_size" onchange="markDirty()"></select></div>
        <div class="form-group"><label>Download Backdrop Size</label><select id="download_backdrop_size" onchange="markDirty()"></select></div>
        <div class="form-group"><label>Automatic Download of Poster</label><select id="pstdown" onchange="markDirty()"></select></div>
        <div class="form-group"><label>Poster Scan Delay (Minutes)</label><input type="text" id="pscan_time" onchange="markDirty()"></div>
        <div class="form-group"><label>Automatic Download of Backdrop</label><select id="bkddown" onchange="markDirty()"></select></div>
        <div class="form-group"><label>Backdrop Scan Delay (Minutes)</label><input type="text" id="bscan_time" onchange="markDirty()"></div>
      </div>

      <div class="card">
        <div class="card-header"><span class="card-title">TMDB API Configuration</span></div>
        <p style="font-size:0.85rem;color:var(--text-muted);margin-bottom:1rem;">Enter your personal TMDB v3 API Key to enable high-speed poster, backdrop and cast retrieval.</p>
        <div class="form-group">
          <label>TMDB API Key</label>
          <input type="text" id="tmdb_api" placeholder="Paste 32-character API key">
        </div>
        <div style="display:flex;gap:10px;">
          <button class="btn btn-primary" onclick="saveTmdbKey()">Save Key</button>
          <button class="btn btn-secondary" onclick="testTmdbKey()">Test Key</button>
        </div>
        <div id="tmdbStatus" style="margin-top:10px;font-size:0.85rem;"></div>
      </div>
    </div>
  </div>

  <!-- 5. EPG SUBSTITUTIONS TAB -->
  <div id="epgTab" class="tab-content">
    <div class="card" style="margin-bottom:1.5rem;background:linear-gradient(180deg, #1d2636, #141b28);border-color:#3a4b6e;">
      <div class="card-header">
        <div>
          <span class="card-title" style="color:var(--orange);font-size:1.2rem;">EPG Title Substitution v8.6 — Broadcast EPG Event (Current Channel EPG)</span>
          <div style="font-size:0.85rem;color:var(--text-muted);margin-top:4px;">
            Playing Channel: <strong id="curChannelName" style="color:var(--accent);">Detecting...</strong>
            <span id="eventCounterBadge" class="badge" style="margin-left:8px;">0 / 0</span>
          </div>
        </div>
        <div style="display:flex;gap:8px;align-items:center;">
          <select id="channelEventQuickJump" style="width:220px;padding:6px 10px;font-size:0.82rem;" onchange="onQuickJumpEventChange()" title="Quick jump to channel event"></select>
          <button class="btn btn-secondary" style="padding:6px 12px;font-size:0.82rem;" onclick="fetchCurrentChannelEPG()">🔄 Refresh EPG</button>
        </div>
      </div>

      <div class="sub-row">
        <div class="sub-label">Event Name (&lt; / &gt;):</div>
        <div class="event-cell-wrapper">
          <button class="btn btn-secondary" style="height:44px;padding:0 14px;" onclick="prevEpgEvent()" title="Previous Event (Left)">◀ Prev</button>
          <div class="event-cell" id="actualEventCell">
            <span id="actualEventText">Loading...</span>
            <div style="display:flex;gap:6px;align-items:center;">
              <span id="eventSubStatusBadge" class="badge" style="display:none;"></span>
              <span id="eventSkipStatusBadge" class="badge badge-danger" style="display:none;">Skipped</span>
            </div>
          </div>
          <button class="btn btn-secondary" style="height:44px;padding:0 14px;" onclick="nextEpgEvent()" title="Next Event (Right)">Next ▶</button>
        </div>
      </div>

      <div class="sub-row">
        <div class="sub-label">Search Query (Manual / Edit):</div>
        <div style="display:grid;grid-template-columns:1fr auto auto;gap:8px;align-items:center;">
          <input type="text" id="editableQueryInput" class="editable-query-input" placeholder="Enter or edit event name to search in TMDb..." onkeydown="if(event.key==='Enter') searchTmdbForEvent();">
          <button class="btn btn-secondary" style="height:44px;" onclick="resetEditableQuery()" title="Reset Search Query to original Event Name">↺ Reset</button>
          <button class="btn btn-success" style="height:44px;" onclick="searchTmdbForEvent()">🔍 Search TMDb</button>
        </div>
      </div>

      <div style="margin-top:12px;">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
          <span class="sub-label" id="tmdbListHeader">TMDb Search Results (Select a result below, then click Save Substitution or Skip Event):</span>
          <span style="font-size:0.8rem;color:var(--text-muted);" id="detectedMethodLabel">Method: auto (replace if query unchanged, set if edited)</span>
        </div>
        <div class="tmdb-results-list" id="tmdbResultsList">
          <div style="padding:18px;text-align:center;color:var(--text-muted);font-size:0.9rem;">
            Navigate events with ◀ Prev / Next ▶, edit the Search Query if needed, and click "Search TMDb".
          </div>
        </div>
      </div>

      <div class="e2-button-bar">
        <button class="e2-key-btn e2-key-red" onclick="focusEditableQuery()">🔴 Edit Query</button>
        <button class="e2-key-btn e2-key-green" onclick="searchTmdbForEvent()">🟢 Search TMDb</button>
        <button class="e2-key-btn e2-key-ok" onclick="saveSelectedTmdbSubstitution()">🟠 OK: Save Selected to Substitute</button>
        <button class="e2-key-btn e2-key-blue" id="btnToggleSkipEvent" onclick="toggleSkipCurrentEvent()">🔵 Skip Event</button>
        <button class="e2-key-btn e2-key-yellow" onclick="deleteCurrentEventCachedInfo()">🟡 Delete Info (Cache)</button>
        <button class="e2-key-btn e2-key-info" onclick="removeCurrentEventSubstitution()">ℹ️ Del Sub Rule</button>
      </div>
    </div>

    <div class="card" style="margin-bottom:1.5rem;">
      <div class="card-header"><span class="card-title">Substitution Settings (MENU)</span></div>
      <div style="display:grid;grid-template-columns:repeat(auto-fit, minmax(240px, 1fr));gap:12px;align-items:end;">
        <div class="form-group" style="margin:0;">
          <label>Search Method</label>
          <select id="subSearchMethod">
            <option value="web">Default Search (No API)</option>
            <option value="api">API Key Search</option>
          </select>
        </div>
        <div class="form-group" style="margin:0;">
          <label>Title Preference</label>
          <select id="subNamePreference">
            <option value="original_name">Original Name (Native)</option>
            <option value="name">Standard Name (Translated)</option>
          </select>
        </div>
        <div class="form-group" style="margin:0;">
          <label>Backup / Substitutions Folder Path</label>
          <input type="text" id="subPathInput" placeholder="/etc/enigma2/aglare">
        </div>
        <button class="btn btn-primary" style="height:42px;" onclick="saveSubSettings()">💾 Save Substitution Settings</button>
      </div>
      <div style="margin-top:10px;font-size:0.85rem;display:flex;gap:16px;align-items:center;flex-wrap:wrap;">
        <span>Active File: <strong id="subResolvedPath" style="color:#fff;">...</strong></span>
        <span class="badge" id="subExistsBadge">Checking...</span>
        <span>Total Rules: <strong id="subRulesCount" style="color:var(--accent);">0</strong></span>
      </div>
    </div>

    <div class="card" style="margin-bottom:1.5rem;">
      <div class="card-header"><span class="card-title">Manual Add / Override EPG Title Substitution</span></div>
      <div style="display:grid;grid-template-columns:1fr 1fr 160px auto;gap:12px;align-items:end;">
        <div class="form-group" style="margin:0;"><label>Broadcast EPG Event Title</label><input type="text" id="newOrig" placeholder="e.g. el hareef or الحريف"></div>
        <div class="form-group" style="margin:0;"><label>Clean Target Title (TMDb)</label><input type="text" id="newRepl" placeholder="e.g. الحريف"></div>
        <div class="form-group" style="margin:0;"><label>Rule Method</label>
          <select id="newMethod">
            <option value="replace">replace</option>
            <option value="set">set</option>
          </select>
        </div>
        <button class="btn btn-success" style="height:42px;" onclick="addRule()">➕ Save Rule</button>
      </div>
    </div>

    <div class="card" style="margin-bottom:1.5rem;">
      <div class="card-header">
        <span class="card-title">Active Substitution Rules (substitutions.json)</span>
        <input type="text" id="ruleSearch" placeholder="Filter rules (supports Arabic & Latin)..." style="width:300px;" oninput="filterRules()">
      </div>
      <div style="overflow-x:auto;">
        <table>
          <thead>
            <tr>
              <th>Broadcast Event Title</th>
              <th>Clean TMDb Title</th>
              <th>Method</th>
              <th style="text-align:right;">Actions</th>
            </tr>
          </thead>
          <tbody id="rulesBody"></tbody>
        </table>
      </div>
    </div>

    <div class="card">
      <div class="card-header">
        <span class="card-title">Skip List (skip.json — Events Excluded From Download)</span>
        <div style="display:flex;gap:8px;">
          <input type="text" id="newSkip" placeholder="Title to skip..." style="width:250px;">
          <button class="btn btn-secondary" onclick="addSkip()">➕ Add Skip</button>
        </div>
      </div>
      <div style="overflow-x:auto;">
        <table>
          <thead>
            <tr>
              <th>Event Title</th>
              <th style="text-align:right;">Action</th>
            </tr>
          </thead>
          <tbody id="skipBody"></tbody>
        </table>
      </div>
    </div>
  </div>

  <!-- 6. ONLINE UPDATES TAB -->
  <div id="updateTab" class="tab-content">
    <div class="card" style="max-width:800px;margin:0 auto;">
      <div class="card-header"><span class="card-title">Aglare Skin Updater</span></div>
      <p style="font-size:0.9rem;color:var(--text-muted);margin-bottom:1.5rem;">Check the official repository for the latest version, new screen widgets, and performance fixes.</p>
      <div style="display:flex;gap:1.5rem;margin-bottom:1.5rem;">
        <div>Installed Version: <strong style="color:#fff;" id="clientVer">8.6</strong></div>
        <div>Online Version: <strong id="serverVer">Click Check below</strong></div>
      </div>
      <div style="display:flex;gap:10px;margin-bottom:1.5rem;">
        <button class="btn btn-secondary" onclick="checkUpdate()">🔍 Check GitHub</button>
        <button class="btn btn-success" id="installBtn" style="display:none;" onclick="installUpdate()">🚀 Install Online Update Now</button>
      </div>
      <div id="updateNotes" style="display:none;background:var(--bg-input);border:1px solid var(--border);border-radius:8px;padding:1rem;font-size:0.85rem;white-space:pre-wrap;"></div>
    </div>
  </div>
</main>

<div id="toast"></div>

<script>
let currentSettings = {};
let allRules = [];
let allSkips = [];
let updateData = null;
let currentCustomMode = 'custom1';
let currentChannelEvents = [];
let currentEventIdx = 0;
let currentTmdbResults = [];
let selectedTmdbIdx = -1;
let currentBrowseRtype = 'Poster';
let currentTop10Images = [];
let selectedTop10Index = -1;

function showToast(msg) {
  const t = document.getElementById('toast');
  t.textContent = msg;
  t.style.display = 'block';
  setTimeout(() => { t.style.display = 'none'; }, 4000);
}

function escapeHtml(str) {
  if (!str) return '';
  return String(str).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

function openTab(id) {
  document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
  document.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));
  const btn = Array.from(document.querySelectorAll('.tab-btn')).find(b => b.getAttribute('onclick').includes(id));
  if (btn) btn.classList.add('active');
  document.getElementById(id).classList.add('active');
}

function markDirty() {
  document.getElementById('mockInfobar') && updateMockup();
}

// -----------------------------------------------------------------------------
// INFOBAR DEPENDENT RULES (Mirrors plugin.py createSetup & _sync_infobar_dependents_for_style)
// -----------------------------------------------------------------------------

function setSelectChoicesPreservingValue(selectEl, choices, fallbackVal) {
  if (!selectEl) return;
  const prevVal = selectEl.value;
  selectEl.innerHTML = '';
  choices.forEach(([val, label]) => {
    const opt = document.createElement('option');
    opt.value = val;
    opt.textContent = label;
    selectEl.appendChild(opt);
  });
  const validValues = choices.map(c => c[0]);
  if (validValues.includes(prevVal)) {
    selectEl.value = prevVal;
  } else if (fallbackVal && validValues.includes(fallbackVal)) {
    selectEl.value = fallbackVal;
  } else if (choices.length > 0) {
    selectEl.value = choices[0][0];
  }
}

function applyInfobarRules() {
  const styleEl = document.getElementById('InfobarStyle');
  const ecmEl = document.getElementById('InfobarECM');
  const posterxEl = document.getElementById('InfobarPosterx');
  const xtraEl = document.getElementById('InfobarXtraevent');
  const hintEl = document.getElementById('infobarRuleHint');
  if (!styleEl || !ecmEl || !posterxEl || !xtraEl) return;

  const currentStyle = styleEl.value || 'infobar_base1';
  const isStyle5CD = (currentStyle === 'infobar_base5');
  const isStyle6Default = (currentStyle === 'infobar_base6');

  // 1. Sync dependents for Style5 CD and Style6
  if (isStyle6Default) {
    ecmEl.value = 'infobar_ecm_off';
    ecmEl.disabled = true;
    posterxEl.value = 'infobar_posters_posterx_off';
    xtraEl.value = 'infobar_posters_xtraevent_off';
    if (hintEl) {
      hintEl.textContent = 'Style6 forces OFF for ECM, PosterX, and Xtraevent.';
      hintEl.style.display = 'block';
    }
  } else if (isStyle5CD) {
    ecmEl.value = 'infobar_ecm_off';
    ecmEl.disabled = true;
    if (!['infobar_posters_posterx_off', 'infobar_posters_posterx_cd1', 'infobar_posters_posterx_cd2'].includes(posterxEl.value)) {
      posterxEl.value = 'infobar_posters_posterx_off';
    }
    if (!['infobar_posters_xtraevent_off', 'infobar_posters_xtraevent_cd'].includes(xtraEl.value)) {
      xtraEl.value = 'infobar_posters_xtraevent_off';
    }
    if (hintEl) {
      hintEl.textContent = 'Style5 CD forces ECM OFF and allows only OFF/CD options for PosterX and Xtraevent.';
      hintEl.style.display = 'block';
    }
  } else {
    ecmEl.disabled = false;
    if (ecmEl.value === 'infobar_ecm_on') {
      if (hintEl) {
        hintEl.textContent = 'InfoBar ECM ON allows only OFF or "1 poster" for PosterX and Xtraevent.';
        hintEl.style.display = 'block';
      }
    } else if (hintEl) {
      hintEl.style.display = 'none';
    }
  }

  const isEcmOn = (ecmEl.value === 'infobar_ecm_on');

  // 2. Build dynamic PosterX choices
  let posterxChoices = [];
  if (isStyle6Default) {
    posterxChoices = [
      ['infobar_posters_posterx_off', 'OFF']
    ];
  } else if (isStyle5CD) {
    posterxChoices = [
      ['infobar_posters_posterx_off', 'OFF'],
      ['infobar_posters_posterx_cd1', 'CD1'],
      ['infobar_posters_posterx_cd2', 'CD2']
    ];
  } else if (isEcmOn) {
    posterxChoices = [
      ['infobar_posters_posterx_off', 'OFF'],
      ['infobar_posters_posterx_ecm', '1 poster']
    ];
  } else {
    posterxChoices = [
      ['infobar_posters_posterx_off', 'OFF'],
      ['infobar_posters_posterx_on', 'ON'],
      ['infobar_posters_posterx_on_all1', 'ALL1'],
      ['infobar_posters_posterx_on_all2', 'ALL2']
    ];
  }
  setSelectChoicesPreservingValue(posterxEl, posterxChoices, 'infobar_posters_posterx_off');

  // 3. Build dynamic Xtraevent choices
  let xtraChoices = [];
  if (isStyle6Default) {
    xtraChoices = [
      ['infobar_posters_xtraevent_off', 'OFF']
    ];
  } else if (isStyle5CD) {
    xtraChoices = [
      ['infobar_posters_xtraevent_off', 'OFF'],
      ['infobar_posters_xtraevent_cd', 'CD']
    ];
  } else if (isEcmOn) {
    xtraChoices = [
      ['infobar_posters_xtraevent_off', 'OFF'],
      ['infobar_posters_xtraevent_ecm', '1 poster']
    ];
  } else {
    xtraChoices = [
      ['infobar_posters_xtraevent_off', 'OFF'],
      ['infobar_posters_xtraevent_on', 'ON']
    ];
    if (currentStyle === 'infobar_base1') {
      xtraChoices.push(['infobar_posters_xtraevent_info', 'Backdrop']);
    }
  }
  setSelectChoicesPreservingValue(xtraEl, xtraChoices, 'infobar_posters_xtraevent_off');
}

function onInfobarRulesChange() {
  applyInfobarRules();
  markDirty();
}

function onColorSelectorChange() {
  const val = document.getElementById('colorSelector').value;
  if (val === 'colorcustom') {
    switchCustomMode('custom1');
  } else if (val === 'colorcustom2') {
    switchCustomMode('custom2');
  }
  markDirty();
}

function switchCustomMode(mode) {
  currentCustomMode = mode;
  document.getElementById('btnModeCustom1').className = 'btn btn-secondary ' + (mode === 'custom1' ? 'active' : '');
  document.getElementById('btnModeCustom2').className = 'btn btn-secondary ' + (mode === 'custom2' ? 'active' : '');
  renderColorGrid();
}

async function fetchWithTimeout(url, opts = {}) {
  const { timeout = 8000, ...rest } = opts;
  if (typeof AbortController === 'undefined') {
    return fetch(url, rest);
  }
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeout);
  try {
    const res = await fetch(url, { ...rest, signal: controller.signal });
    return res;
  } finally {
    clearTimeout(timer);
  }
}

async function fetchStatus() {
  try {
    const res = await fetchWithTimeout('/api/status', { timeout: 4000 });
    const data = await res.json();
    if (data.cur_skin) document.getElementById('skinBadge').textContent = data.cur_skin;
    if (data.ip) document.getElementById('ipBadge').textContent = data.ip + ':' + data.port;
    if (data.resolution) {
      document.getElementById('resBadge').textContent = data.resolution;
      document.getElementById('resDimensions').textContent = data.resolution === 'WQHD' ? '2560x1440' : '1920x1080';
    }
    if (data.substitutions_count !== undefined) document.getElementById('subRulesCount').textContent = data.substitutions_count;
    if (document.getElementById('tmdb_api') && data.tmdb_key) document.getElementById('tmdb_api').value = data.tmdb_key;
  } catch(e) {
    console.error('fetchStatus failed:', e);
    const sb = document.getElementById('skinBadge');
    if (sb && sb.textContent === 'Loading...') sb.textContent = 'Active';
    const ib = document.getElementById('ipBadge');
    if (ib && (ib.textContent === 'IP' || !ib.textContent)) ib.textContent = window.location.host;
  }
}

function populateSelect(id, entry) {
  const el = document.getElementById(id);
  if (!el || !entry) return;
  el.innerHTML = '';

  if (entry.type === 'ConfigOnOff' || entry.type === 'ConfigYesNo') {
    const optTrue = document.createElement('option');
    optTrue.value = '1';
    optTrue.textContent = 'Enabled (ON)';
    const optFalse = document.createElement('option');
    optFalse.value = '0';
    optFalse.textContent = 'Disabled (OFF)';
    el.appendChild(optTrue);
    el.appendChild(optFalse);
    el.value = entry.value ? '1' : '0';
    return;
  }

  (entry.choices || []).forEach(c => {
    const opt = document.createElement('option');
    opt.value = c.value;
    opt.textContent = c.label;
    el.appendChild(opt);
  });
  el.value = entry.value;
}

async function fetchSettings() {
  try {
    const res = await fetchWithTimeout('/api/settings');
    currentSettings = await res.json();

    for (const group of ['general', 'infobar', 'second_infobar', 'channels', 'event_toggles', 'emc', 'plugins_utility', 'apikey_download']) {
      if (currentSettings[group]) {
        for (const [key, entry] of Object.entries(currentSettings[group])) {
          const el = document.getElementById(key);
          if (el) {
            if (el.tagName === 'SELECT') {
              populateSelect(key, entry);
            } else if (el.type === 'number' || el.type === 'text') {
              el.value = entry.value !== undefined ? entry.value : entry;
            }
          }
        }
      }
    }

    applyInfobarRules();
    if (currentSettings.infobar) {
      const pxVal = currentSettings.infobar.InfobarPosterx && currentSettings.infobar.InfobarPosterx.value;
      const xeVal = currentSettings.infobar.InfobarXtraevent && currentSettings.infobar.InfobarXtraevent.value;
      const pxEl = document.getElementById('InfobarPosterx');
      const xeEl = document.getElementById('InfobarXtraevent');
      if (pxEl && pxVal && Array.from(pxEl.options).some(o => o.value === pxVal)) {
        pxEl.value = pxVal;
      }
      if (xeEl && xeVal && Array.from(xeEl.options).some(o => o.value === xeVal)) {
        xeEl.value = xeVal;
      }
    }

    if (currentSettings.substitutions_config) {
      const sc = currentSettings.substitutions_config;
      if (document.getElementById('subSearchMethod') && sc.search_method) {
        document.getElementById('subSearchMethod').value = sc.search_method;
      }
      if (document.getElementById('subNamePreference') && sc.name_preference) {
        document.getElementById('subNamePreference').value = sc.name_preference;
      }
    }

    renderColorGrid();
    updateMockup();
  } catch(e) {
    console.error('fetchSettings error:', e);
  }
}

function renderColorGrid() {
  const grid = document.getElementById('colorGrid');
  grid.innerHTML = '';
  const cData = currentSettings.custom_colors;
  if (!cData) return;

  const bgChoices = cData.bg_color_choices || [];
  const transChoices = cData.transparency_choices || [];

  for (let i = 1; i <= 16; i++) {
    const tile = document.createElement('div');
    tile.className = 'color-tile';

    if (currentCustomMode === 'custom1') {
      const c1 = (cData.custom1 && cData.custom1[`odem${i}`]) || { hex: '#00080b11', alpha: '0', desc: `Role ${i}` };
      const rawHex = c1.hex || '#00080b11';
      const cleanRgb = rawHex.length >= 7 ? '#' + rawHex.slice(-6) : '#00080b';
      const alphaVal = parseInt(c1.alpha || '0', 10);

      tile.innerHTML = `
        <div class="color-tile-top">
          <input type="color" class="color-picker-input" id="odem${i}_picker" value="${cleanRgb}" onchange="onColorPickerChange(${i})">
          <div class="color-details">
            <strong>odem${i}</strong>
            <span>${c1.desc}</span>
          </div>
        </div>
        <div style="display:flex;gap:8px;">
          <input type="text" id="odem${i}_hex" value="${rawHex}" style="font-family:monospace;font-size:0.8rem;" oninput="onHexTextInput(${i})">
          <input type="number" id="odem${i}_alpha" min="0" max="100" value="${alphaVal}" style="width:70px;font-size:0.8rem;" oninput="onAlphaInput(${i})">
        </div>
        <div>
          <input type="range" class="alpha-slider" id="odem${i}_slider" min="0" max="100" value="${alphaVal}" oninput="onAlphaSliderInput(${i})">
          <div style="display:flex;justify-content:space-between;font-size:0.75rem;color:var(--text-muted);">
            <span>0% Opaque</span><span>Transparency: <span id="odem${i}_lbl">${alphaVal}%</span></span>
          </div>
        </div>
      `;
    } else {
      const c2 = (cData.custom2 && cData.custom2[`odem${i}`]) || { color: '000000', alpha: '00', desc: `Role ${i}` };
      let optColors = '';
      bgChoices.forEach(c => {
        optColors += `<option value="${c.value}" ${c.value === c2.color ? 'selected' : ''}>${c.label} (#${c.value})</option>`;
      });
      let optTrans = '';
      transChoices.forEach(t => {
        optTrans += `<option value="${t.value}" ${t.value === c2.alpha ? 'selected' : ''}>${t.label}</option>`;
      });

      tile.innerHTML = `
        <div class="color-tile-top">
          <span class="color-dot" style="background:#${c2.color};width:32px;height:32px;border-radius:6px;border:1px solid var(--border);"></span>
          <div class="color-details">
            <strong>odem${i}</strong>
            <span>${c2.desc}</span>
          </div>
        </div>
        <div class="form-group" style="margin:0 0 6px 0;">
          <label style="font-size:0.75rem;">Named Palette Color</label>
          <select id="odem${i}_c2" style="font-size:0.8rem;" onchange="markDirty()">${optColors}</select>
        </div>
        <div class="form-group" style="margin:0;">
          <label style="font-size:0.75rem;">Transparency Level</label>
          <select id="odem${i}_a2" style="font-size:0.8rem;" onchange="markDirty()">${optTrans}</select>
        </div>
      `;
    }
    grid.appendChild(tile);
  }
}

function onColorPickerChange(i) {
  const p = document.getElementById(`odem${i}_picker`);
  const t = document.getElementById(`odem${i}_hex`);
  const s = document.getElementById(`odem${i}_slider`);
  const pct = parseInt(s.value, 10);
  const alphaHex = Math.round((pct / 100.0) * 255).toString(16).padStart(2, '0');
  t.value = `#${alphaHex}${p.value.slice(1)}`;
  updateMockup();
}

function onHexTextInput(i) {
  const t = document.getElementById(`odem${i}_hex`);
  const p = document.getElementById(`odem${i}_picker`);
  if (t.value.length >= 7) {
    p.value = '#' + t.value.slice(-6);
    updateMockup();
  }
}

function onAlphaInput(i) {
  const a = document.getElementById(`odem${i}_alpha`);
  const s = document.getElementById(`odem${i}_slider`);
  s.value = a.value;
  onAlphaSliderInput(i);
}

function onAlphaSliderInput(i) {
  const s = document.getElementById(`odem${i}_slider`);
  const a = document.getElementById(`odem${i}_alpha`);
  const l = document.getElementById(`odem${i}_lbl`);
  const t = document.getElementById(`odem${i}_hex`);
  a.value = s.value;
  l.textContent = s.value + '%';
  const pct = parseInt(s.value, 10);
  const alphaHex = Math.round((pct / 100.0) * 255).toString(16).padStart(2, '0');
  const cleanRgb = t.value.length >= 7 ? t.value.slice(-6) : '000000';
  t.value = `#${alphaHex}${cleanRgb}`;
  updateMockup();
}

function applyPreset(theme) {
  const palettes = {
    midnight: {
      name: 'Midnight Neon',
      colors: [
        '#000a121e', '#00101928', '#00152238', '#001e2f4d',
        '#000d1624', '#0000a2ff', '#000066cc', '#000055ff',
        '#00003399', '#00080e18', '#000f1a2c', '#000c1522',
        '#0000d2ff', '#000066cc', '#0000a2ff', '#0000d2ff'
      ]
    },
    oled: {
      name: 'OLED Deep Black',
      colors: [
        '#00000000', '#000a0a0a', '#00121212', '#001a1a1a',
        '#00050505', '#0000ff88', '#00009944', '#00004422',
        '#00002211', '#00000000', '#00050505', '#00000000',
        '#0000ff88', '#00008844', '#0000ff88', '#00ffffff'
      ]
    },
    nord: {
      name: 'Nordic Slate',
      colors: [
        '#002e3440', '#003b4252', '#00434c5e', '#004c566a',
        '#00292e39', '#0088c0d0', '#0081a1c1', '#004c566a',
        '#003b4252', '#00242933', '#002e3440', '#00242933',
        '#0088c0d0', '#005e81ac', '#0088c0d0', '#00eceff4'
      ]
    },
    emerald: {
      name: 'Emerald Cyber',
      colors: [
        '#00061a12', '#000c261c', '#00123326', '#001a4030',
        '#0004140e', '#0000f090', '#0000a860', '#000e4732',
        '#00062b1e', '#0003120c', '#00072016', '#00041710',
        '#0000f090', '#00008048', '#0000f090', '#00e6fffa'
      ]
    },
    amethyst: {
      name: 'Royal Amethyst',
      colors: [
        '#00160d24', '#00201433', '#002a1b42', '#00372457',
        '#00110a1c', '#00b866ff', '#008833cc', '#00491b7d',
        '#00321256', '#000f091a', '#001c102e', '#00140c21',
        '#00b866ff', '#00661fa3', '#00b866ff', '#00f5eeff'
      ]
    },
    sunset: {
      name: 'Sunset Ember',
      colors: [
        '#001f100b', '#002a1610', '#00361d15', '#0047261c',
        '#00170c08', '#00ff6b3d', '#00cc4a20', '#006b200b',
        '#00471507', '#00140b07', '#0024130d', '#001a0e09',
        '#00ff6b3d', '#00993314', '#00ff6b3d', '#00fff5f0'
      ]
    },
    titanium: {
      name: 'Titanium Gray',
      colors: [
        '#001a1d24', '#00232730', '#002c313d', '#00373d4c',
        '#0014161c', '#009ca3af', '#006b7280', '#00374151',
        '#00252c37', '#00121419', '#001e222a', '#0016181f',
        '#00cbd5e1', '#004b5563', '#009ca3af', '#00f8fafc'
      ]
    },
    aqua: {
      name: 'Aqua Glass',
      colors: [
        '#00081c24', '#000e2630', '#00143240', '#001c4254',
        '#0005141a', '#0022d3ee', '#000ea5e9', '#000e4e61',
        '#00083340', '#00041217', '#000b222c', '#00071920',
        '#0022d3ee', '#000284c7', '#0022d3ee', '#00f0fdff'
      ]
    }
  };

  const p = palettes[theme];
  if (!p) return;

  if (!currentSettings.custom_colors) {
    currentSettings.custom_colors = { custom1: {}, custom2: {} };
  }
  if (!currentSettings.custom_colors.custom1) {
    currentSettings.custom_colors.custom1 = {};
  }

  for (let i = 1; i <= 16; i++) {
    const hex = p.colors[i - 1];
    const alphaHex = hex.slice(1, 3);
    const alphaPct = Math.round((parseInt(alphaHex, 16) / 255) * 100);
    currentSettings.custom_colors.custom1[`odem${i}`] = {
      hex: hex,
      alpha: String(alphaPct),
      desc: (currentSettings.custom_colors.custom1[`odem${i}`] && currentSettings.custom_colors.custom1[`odem${i}`].desc) || `Role ${i}`
    };
  }

  const cs = document.getElementById('colorSelector');
  if (cs) cs.value = 'colorcustom';

  currentCustomMode = 'custom1';
  const b1 = document.getElementById('btnModeCustom1');
  const b2 = document.getElementById('btnModeCustom2');
  if (b1) b1.className = 'btn btn-secondary active';
  if (b2) b2.className = 'btn btn-secondary';

  renderColorGrid();
  updateMockup();
  markDirty();
  showToast(`Applied '${p.name}' theme! Click 'Save & Apply Skin' to write to TV.`);
}

function updateMockup() {
  const mock = document.getElementById('mockInfobar');
  const fill = document.getElementById('mockProgress');
  if (!mock || !fill) return;

  const hex10 = document.getElementById('odem10_hex');
  const hex13 = document.getElementById('odem13_hex');

  const bg = hex10 ? hex10.value : '#00080b11';
  const bar = hex13 ? hex13.value : '#0000d2ff';

  const cleanBg = bg.length >= 7 ? '#' + bg.slice(-6) : '#080b11';
  const cleanBar = bar.length >= 7 ? '#' + bar.slice(-6) : '#00d2ff';

  mock.style.backgroundColor = cleanBg;
  fill.style.backgroundColor = cleanBar;
}

// -----------------------------------------------------------------------------
// EPG SUBSTITUTIONS — EXACT PLUGIN WORKFLOW (AglareTitleSubstituteScreen)
// -----------------------------------------------------------------------------

async function fetchCurrentChannelEPG() {
  try {
    const res = await fetchWithTimeout('/api/epg/current');
    const data = await res.json();
    document.getElementById('curChannelName').textContent = data.channel || 'Current Channel';
    currentChannelEvents = (data.events && data.events.length) ? data.events : ['No Event'];
    currentEventIdx = 0;

    const qSelect = document.getElementById('channelEventQuickJump');
    qSelect.innerHTML = '';
    currentChannelEvents.forEach((evt, idx) => {
      const opt = document.createElement('option');
      opt.value = idx;
      opt.textContent = `${idx + 1}. ${evt}`;
      qSelect.appendChild(opt);
    });

    updateEventDisplay();
  } catch(e) {
    console.error('fetchCurrentChannelEPG error:', e);
  }
}

function updateEventDisplay() {
  if (!currentChannelEvents.length) {
    currentChannelEvents = ['No Event'];
  }
  if (currentEventIdx < 0) currentEventIdx = 0;
  if (currentEventIdx >= currentChannelEvents.length) currentEventIdx = currentChannelEvents.length - 1;

  const originalTitle = currentChannelEvents[currentEventIdx] || 'No Event';

  document.getElementById('actualEventText').textContent = originalTitle;
  document.getElementById('eventCounterBadge').textContent = `${currentEventIdx + 1} / ${currentChannelEvents.length}`;
  const qSelect = document.getElementById('channelEventQuickJump');
  if (qSelect) qSelect.value = currentEventIdx;

  const queryInput = document.getElementById('editableQueryInput');
  queryInput.value = originalTitle;

  if (originalTitle !== 'No Event') {
    document.getElementById('newOrig').value = originalTitle;
    if (document.getElementById('browserSearchInput')) {
      document.getElementById('browserSearchInput').value = originalTitle;
    }
  }

  currentTmdbResults = [];
  selectedTmdbIdx = -1;
  const listEl = document.getElementById('tmdbResultsList');
  listEl.innerHTML = `<div style="padding:18px;text-align:center;color:var(--text-muted);font-size:0.9rem;">
    Press <strong>Search TMDb</strong> to search for "${escapeHtml(originalTitle)}" or edit the Search Query above first.
  </div>`;

  refreshCurrentEventBadges();
}

function refreshCurrentEventBadges() {
  const originalTitle = (currentChannelEvents[currentEventIdx] || '').trim();
  const origLower = originalTitle.toLowerCase();

  const isSkipped = allSkips.some(s => String(s).toLowerCase().trim() === origLower);
  const existingSub = allRules.find(r => r.original && r.original.toLowerCase().trim() === origLower);

  const skipBtn = document.getElementById('btnToggleSkipEvent');
  const skipBadge = document.getElementById('eventSkipStatusBadge');
  if (isSkipped) {
    if (skipBtn) skipBtn.innerHTML = '🔵 Un-Skip Event';
    if (skipBadge) skipBadge.style.display = 'inline-block';
  } else {
    if (skipBtn) skipBtn.innerHTML = '🔵 Skip Event';
    if (skipBadge) skipBadge.style.display = 'none';
  }

  const subBadge = document.getElementById('eventSubStatusBadge');
  if (existingSub) {
    subBadge.style.display = 'inline-block';
    subBadge.className = 'badge badge-success';
    subBadge.textContent = `Sub: ${existingSub.replacement} [${existingSub.method || 'set'}]`;
    document.getElementById('newRepl').value = existingSub.replacement;
    document.getElementById('newMethod').value = existingSub.method || 'set';
  } else {
    subBadge.style.display = 'none';
    document.getElementById('newRepl').value = '';
  }
}

function prevEpgEvent() {
  if (currentEventIdx > 0) {
    currentEventIdx--;
    updateEventDisplay();
  }
}

function nextEpgEvent() {
  if (currentEventIdx < currentChannelEvents.length - 1) {
    currentEventIdx++;
    updateEventDisplay();
  }
}

function onQuickJumpEventChange() {
  const qSelect = document.getElementById('channelEventQuickJump');
  currentEventIdx = parseInt(qSelect.value, 10) || 0;
  updateEventDisplay();
}

function focusEditableQuery() {
  const inp = document.getElementById('editableQueryInput');
  if (inp) {
    inp.focus();
    inp.select();
  }
}

function resetEditableQuery() {
  const originalTitle = currentChannelEvents[currentEventIdx] || '';
  document.getElementById('editableQueryInput').value = originalTitle;
  updateDetectedMethodLabel();
}

function updateDetectedMethodLabel() {
  const orig = (currentChannelEvents[currentEventIdx] || '').toLowerCase().trim();
  const edit = (document.getElementById('editableQueryInput').value || '').toLowerCase().trim();
  const method = (orig === edit) ? 'replace' : 'set';
  const lbl = document.getElementById('detectedMethodLabel');
  if (lbl) {
    lbl.textContent = `Auto Method: "${method}" (${orig === edit ? 'query matches Event Name' : 'query manually edited'})`;
  }
}

document.addEventListener('input', function(e) {
  if (e.target && e.target.id === 'editableQueryInput') {
    updateDetectedMethodLabel();
  }
});

async function searchTmdbForEvent() {
  const query = document.getElementById('editableQueryInput').value.trim();
  if (!query || query === 'No Event') {
    alert('Please select an event or enter a search query first.');
    return;
  }

  updateDetectedMethodLabel();
  const method = document.getElementById('subSearchMethod') ? document.getElementById('subSearchMethod').value : 'web';
  const namePref = document.getElementById('subNamePreference') ? document.getElementById('subNamePreference').value : 'original_name';

  const listEl = document.getElementById('tmdbResultsList');
  listEl.innerHTML = `<div style="padding:18px;text-align:center;color:var(--accent);">🔍 Searching TMDb for "${escapeHtml(query)}"...</div>`;

  try {
    const res = await fetch('/api/tmdb/search_titles', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ query: query, method: method, name_preference: namePref })
    });
    const data = await res.json();
    currentTmdbResults = data.results || [];
    selectedTmdbIdx = -1;

    if (!currentTmdbResults.length) {
      listEl.innerHTML = `<div style="padding:18px;text-align:center;color:var(--warning);">No results found on TMDb for "${escapeHtml(query)}". Edit the Search Query above and try again.</div>`;
      return;
    }

    renderTmdbResultsList();
    selectTmdbResultItem(0);
  } catch(e) {
    listEl.innerHTML = `<div style="padding:18px;text-align:center;color:var(--danger);">Search Error: ${escapeHtml(e)}</div>`;
  }
}

function renderTmdbResultsList() {
  const listEl = document.getElementById('tmdbResultsList');
  listEl.innerHTML = '';
  currentTmdbResults.forEach((item, idx) => {
    const row = document.createElement('div');
    row.className = 'tmdb-result-item' + (idx === selectedTmdbIdx ? ' selected' : '');
    row.id = `tmdbResRow_${idx}`;
    row.onclick = () => selectTmdbResultItem(idx);
    row.ondblclick = () => {
      selectTmdbResultItem(idx);
      saveSelectedTmdbSubstitution();
    };
    row.innerHTML = `
      <span>${escapeHtml(item.display)}</span>
      <span style="font-size:0.78rem;opacity:0.85;text-transform:uppercase;">${escapeHtml(item.media_type || '')}</span>
    `;
    listEl.appendChild(row);
  });
}

function selectTmdbResultItem(idx) {
  selectedTmdbIdx = idx;
  document.querySelectorAll('.tmdb-result-item').forEach((el, i) => {
    if (i === idx) el.classList.add('selected');
    else el.classList.remove('selected');
  });

  const item = currentTmdbResults[idx];
  if (item) {
    const orig = (currentChannelEvents[currentEventIdx] || '').trim();
    const edit = (document.getElementById('editableQueryInput').value || '').trim();
    const autoMethod = (orig.toLowerCase() === edit.toLowerCase()) ? 'replace' : 'set';

    document.getElementById('newOrig').value = orig;
    document.getElementById('newRepl').value = item.title.toLowerCase().trim();
    document.getElementById('newMethod').value = autoMethod;
    if (document.getElementById('browserSearchInput')) {
      document.getElementById('browserSearchInput').value = item.title;
    }
  }
}

async function saveSelectedTmdbSubstitution() {
  if (!currentTmdbResults.length || selectedTmdbIdx < 0 || selectedTmdbIdx >= currentTmdbResults.length) {
    alert('Please search TMDb and select a result from the list first.');
    return;
  }

  const selectedItem = currentTmdbResults[selectedTmdbIdx];
  const originalClean = (currentChannelEvents[currentEventIdx] || '').toLowerCase().trim();
  const editableClean = (document.getElementById('editableQueryInput').value || '').toLowerCase().trim();
  const tmdbClean = (selectedItem.title || '').toLowerCase().trim();

  if (!originalClean || originalClean === 'no event') {
    alert('No valid Broadcast EPG Event selected.');
    return;
  }

  const method = (originalClean === editableClean) ? 'replace' : 'set';

  const existing = allRules.find(r => r.original && r.original.toLowerCase().trim() === originalClean);
  if (existing) {
    if (!confirm(`This event name ("${originalClean}") already exists in substitutions.json:\n"${existing.original}" -> "${existing.replacement}" [${existing.method}]\n\nDo you want to override it with "${tmdbClean}" [${method}]?`)) {
      return;
    }
  }

  const res = await fetch('/api/substitutions/add', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      original: originalClean,
      replacement: tmdbClean,
      editable_query: editableClean,
      method: method
    })
  });
  const data = await res.json();
  if (data.success) {
    showToast(data.message || 'Substitution saved to JSON successfully!');
    await fetchRules();
    refreshCurrentEventBadges();
  } else {
    alert('Error saving substitution: ' + data.error);
  }
}

async function toggleSkipCurrentEvent() {
  const originalTitle = (currentChannelEvents[currentEventIdx] || '').trim();
  if (!originalTitle || originalTitle === 'No Event') {
    alert('No valid Broadcast EPG Event selected.');
    return;
  }

  const res = await fetch('/api/substitutions/skip/toggle', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ title: originalTitle })
  });
  const data = await res.json();
  if (data.success) {
    showToast(data.message);
    await fetchRules();
    refreshCurrentEventBadges();
  } else {
    alert('Error: ' + data.error);
  }
}

async function deleteCurrentEventCachedInfo() {
  const originalTitle = (currentChannelEvents[currentEventIdx] || '').trim();
  if (!originalTitle || originalTitle === 'No Event') return;

  if (!confirm(`Are you sure you want to delete all Poster, Backdrop, Logo, and Info files for:\n\n'${originalTitle}' ?`)) {
    return;
  }

  const res = await fetch('/api/substitutions/delete_event_info', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ title: originalTitle })
  });
  const data = await res.json();
  if (data.success) {
    showToast(data.message);
    fetchStatus();
  } else {
    alert('Error deleting event info: ' + data.error);
  }
}

async function removeCurrentEventSubstitution() {
  const originalTitle = (currentChannelEvents[currentEventIdx] || '').trim();
  const origLower = originalTitle.toLowerCase();
  const existing = allRules.find(r => r.original && r.original.toLowerCase().trim() === origLower);

  if (!existing) {
    showToast(`No active substitution found for '${originalTitle}'`);
    return;
  }

  if (!confirm(`Remove substitution rule?\n\n'${existing.original}' -> '${existing.replacement}' [${existing.method}]`)) {
    return;
  }

  const res = await fetch('/api/substitutions/delete', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ original: existing.original })
  });
  const data = await res.json();
  if (data.success) {
    showToast('Substitution removed successfully!');
    await fetchRules();
    refreshCurrentEventBadges();
  } else {
    alert('Failed to remove substitution: ' + data.error);
  }
}

async function saveSubSettings() {
  const backup_dir = document.getElementById('subPathInput').value.trim();
  const search_method = document.getElementById('subSearchMethod').value;
  const name_preference = document.getElementById('subNamePreference').value;

  const res = await fetch('/api/substitutions/config/save', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ backup_dir, search_method, name_preference })
  });
  const data = await res.json();
  if (data.success) {
    showToast(data.message);
    fetchRules();
  } else {
    alert('Error: ' + data.error);
  }
}

// -----------------------------------------------------------------------------
// INTERACTIVE 10-IMAGE BROWSER (Blue Button Renderer)
// -----------------------------------------------------------------------------

function switchMediaBrowseRtype(rtype) {
  currentBrowseRtype = rtype;
  ['Poster', 'Backdrop', 'Logo'].forEach(t => {
    const btn = document.getElementById('btnRtype' + t);
    if (btn) btn.className = 'btn btn-secondary ' + (t === rtype ? 'active' : '');
  });
  if (currentTop10Images.length > 0) {
    fetchTop10Images();
  }
}

async function fetchTop10Images() {
  let title = document.getElementById('browserSearchInput').value.trim();
  if (!title) {
    title = document.getElementById('editableQueryInput').value.trim() || document.getElementById('newOrig').value.trim();
  }
  if (!title || title === 'No Event') {
    alert('Please enter or select a movie/show title to search.');
    return;
  }

  const status = document.getElementById('browserResultsStatus');
  const grid = document.getElementById('top10Grid');
  const act = document.getElementById('selectedImageAction');
  act.style.display = 'none';
  grid.innerHTML = '';
  status.textContent = `Searching 10 ${currentBrowseRtype}s from TMDB...`;

  try {
    const res = await fetch('/api/media/browse_search', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ title: title, rtype: currentBrowseRtype })
    });
    const data = await res.json();
    currentTop10Images = data.images || [];
    if (data.error) { status.textContent = data.error; return; }

    if (!currentTop10Images.length) {
      status.textContent = `No ${currentBrowseRtype}s found on TMDB for '${data.clean_title || title}'.`;
      return;
    }

    status.textContent = `Downloaded & displayed ${currentTop10Images.length} ${currentBrowseRtype}s for '${data.clean_title || title}'. Click to select:`;
    currentTop10Images.forEach((img, idx) => {
      const card = document.createElement('div');
      card.className = 'img-card' + (currentBrowseRtype === 'Backdrop' ? ' backdrop' : '');
      card.id = `imgCard_${idx}`;
      card.onclick = () => selectTop10Image(idx);

      card.innerHTML = `
        <img src="${img.thumb_url}" alt="${img.language}">
        <div class="img-meta">
          <span>#${img.index} (${img.language})</span>
          <span>${img.width}x${img.height}</span>
        </div>
      `;
      grid.appendChild(card);
    });

    selectTop10Image(0);
  } catch(e) {
    status.textContent = 'Error downloading images: ' + e;
  }
}

function selectTop10Image(idx) {
  selectedTop10Index = idx;
  document.querySelectorAll('.img-card').forEach((c, i) => {
    if (i === idx) c.classList.add('selected');
    else c.classList.remove('selected');
  });

  const act = document.getElementById('selectedImageAction');
  const img = currentTop10Images[idx];
  if (img) {
    act.style.display = 'flex';
    document.getElementById('selectedImgNum').textContent = img.index;
    document.getElementById('selectedImgLang').textContent = 'Lang: ' + img.language;
    document.getElementById('selectedImgRes').textContent = `${img.width}x${img.height}`;
  }
}

async function saveSelectedImage() {
  if (selectedTop10Index < 0 || selectedTop10Index >= currentTop10Images.length) {
    alert('Please select an image first.');
    return;
  }
  const img = currentTop10Images[selectedTop10Index];
  let title = document.getElementById('browserSearchInput').value.trim() || document.getElementById('newOrig').value.trim();

  showToast(`Downloading & saving ${currentBrowseRtype} on receiver...`);
  const res = await fetch('/api/media/save_selected', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      file_path: img.file_path,
      rtype: currentBrowseRtype,
      title: title
    })
  });
  const data = await res.json();
  if (data.success) {
    showToast(data.message);
    fetchStatus();
  } else {
    alert('Error saving image: ' + data.error);
  }
}

// -----------------------------------------------------------------------------
// SUBSTITUTIONS & SKIP TABLES
// -----------------------------------------------------------------------------

async function fetchRules() {
  try {
    const res = await fetchWithTimeout('/api/substitutions');
    const data = await res.json();
    allRules = data.substitutions || [];
    allSkips = data.skip || [];

    document.getElementById('subPathInput').value = data.backup_dir || '/etc/enigma2/aglare';
    document.getElementById('subResolvedPath').textContent = data.path || 'Not located';
    if (data.search_method && document.getElementById('subSearchMethod')) {
      document.getElementById('subSearchMethod').value = data.search_method;
    }
    if (data.name_preference && document.getElementById('subNamePreference')) {
      document.getElementById('subNamePreference').value = data.name_preference;
    }

    const badge = document.getElementById('subExistsBadge');
    if (data.file_exists) {
      badge.textContent = '✓ Active File Loaded';
      badge.className = 'badge badge-success';
    } else {
      badge.textContent = '⚠ File Not Found (will create on save)';
      badge.className = 'badge badge-warning';
    }
    document.getElementById('subRulesCount').textContent = allRules.length;

    renderRulesTable(allRules);
    renderSkipsTable(allSkips);
    refreshCurrentEventBadges();
  } catch(e) {
    console.error('fetchRules error:', e);
  }
}

function renderRulesTable(rules) {
  const tbody = document.getElementById('rulesBody');
  tbody.innerHTML = '';
  if (!rules.length) {
    tbody.innerHTML = '<tr><td colspan="4" style="text-align:center;color:var(--text-muted);padding:2rem;">No substitution rules defined.</td></tr>';
    return;
  }
  rules.forEach((r, idx) => {
    const tr = document.createElement('tr');
    const isReplace = r.method === 'replace';
    const badgeStyle = isReplace
      ? 'background:rgba(245,158,11,0.15);color:#f59e0b;border:1px solid #f59e0b;'
      : 'background:rgba(0,210,255,0.15);color:#00d2ff;border:1px solid #00d2ff;';
    tr.innerHTML = `
      <td><strong style="color:#fff;">${escapeHtml(r.original)}</strong></td>
      <td style="color:var(--accent);font-weight:600;">${escapeHtml(r.replacement)}</td>
      <td><span class="badge" style="${badgeStyle}">${escapeHtml(r.method || 'set')}</span></td>
      <td style="text-align:right;white-space:nowrap;">
        <button class="btn btn-secondary" style="padding:4px 8px;font-size:0.75rem;margin-right:4px;" onclick="editRule(${idx})">✏️ Edit</button>
        <button class="btn btn-danger" style="padding:4px 8px;font-size:0.75rem;" onclick="deleteRule('${encodeURIComponent(r.original)}')">🗑️ Delete</button>
      </td>
    `;
    tbody.appendChild(tr);
  });
}

function renderSkipsTable(skips) {
  const tbody = document.getElementById('skipBody');
  tbody.innerHTML = '';
  if (!skips.length) {
    tbody.innerHTML = '<tr><td colspan="2" style="text-align:center;color:var(--text-muted);padding:1.5rem;">No skipped events defined.</td></tr>';
    return;
  }
  skips.forEach(title => {
    const tr = document.createElement('tr');
    tr.innerHTML = `
      <td><strong style="color:#fff;">${escapeHtml(title)}</strong></td>
      <td style="text-align:right;">
        <button class="btn btn-danger" style="padding:4px 8px;font-size:0.75rem;" onclick="unskipTitle('${encodeURIComponent(title)}')">Un-Skip</button>
      </td>
    `;
    tbody.appendChild(tr);
  });
}

function filterRules() {
  const q = document.getElementById('ruleSearch').value.toLowerCase().trim();
  if (!q) {
    renderRulesTable(allRules);
    return;
  }
  const filtered = allRules.filter(r =>
    (r.original && r.original.toLowerCase().includes(q)) ||
    (r.replacement && r.replacement.toLowerCase().includes(q))
  );
  renderRulesTable(filtered);
}

async function addRule() {
  const original = document.getElementById('newOrig').value.trim();
  const replacement = document.getElementById('newRepl').value.trim();
  const method = document.getElementById('newMethod').value;
  if (!original || !replacement) {
    alert('Both broadcast title and TMDb title are required.');
    return;
  }
  const res = await fetch('/api/substitutions/add', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ original, replacement, method })
  });
  const data = await res.json();
  if (data.success) {
    showToast(data.message);
    fetchRules();
  } else {
    alert('Error adding rule: ' + data.error);
  }
}

function editRule(idx) {
  const r = allRules[idx];
  if (!r) return;
  const newOrig = prompt("Edit Broadcast EPG Event Title:", r.original);
  if (newOrig === null) return;
  const newRepl = prompt("Edit Clean Target Title (TMDb):", r.replacement);
  if (newRepl === null) return;
  const newMethod = confirm("Use 'replace' method? Click Cancel for 'set' method.") ? "replace" : "set";

  fetch('/api/substitutions/edit', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      old_original: r.original,
      original: newOrig.trim(),
      replacement: newRepl.trim(),
      method: newMethod
    })
  }).then(res => res.json()).then(data => {
    if (data.success) {
      showToast('Rule updated successfully!');
      fetchRules();
    } else {
      alert('Error updating rule: ' + data.error);
    }
  });
}

async function deleteRule(encodedOrig) {
  const original = decodeURIComponent(encodedOrig);
  if (!confirm(`Delete substitution rule for "${original}"?`)) return;
  const res = await fetch('/api/substitutions/delete', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ original })
  });
  const data = await res.json();
  if (data.success) {
    showToast('Rule deleted.');
    fetchRules();
  } else {
    alert('Error: ' + data.error);
  }
}

async function addSkip() {
  const title = document.getElementById('newSkip').value.trim();
  if (!title) return;
  const res = await fetch('/api/substitutions/skip/add', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ title })
  });
  const data = await res.json();
  if (data.success) {
    document.getElementById('newSkip').value = '';
    showToast(data.message);
    fetchRules();
  }
}

async function unskipTitle(encodedTitle) {
  const title = decodeURIComponent(encodedTitle);
  const res = await fetch('/api/substitutions/unskip', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ title })
  });
  const data = await res.json();
  if (data.success) {
    showToast(data.message);
    fetchRules();
  }
}

// -----------------------------------------------------------------------------
// TMDB & CACHE UTILITIES
// -----------------------------------------------------------------------------

async function saveTmdbKey() {
  const key = document.getElementById('tmdb_api').value.trim();
  const res = await fetch('/api/tmdb/save', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ key })
  });
  const data = await res.json();
  showToast(data.message || data.error);
}

async function testTmdbKey() {
  const key = document.getElementById('tmdb_api').value.trim();
  const s = document.getElementById('tmdbStatus');
  s.textContent = 'Testing connection...';
  const res = await fetch('/api/tmdb/test', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ key })
  });
  const data = await res.json();
  s.textContent = data.message;
  s.style.color = data.valid ? 'var(--success)' : 'var(--danger)';
}

async function cleanMediaCache() {
  if (!confirm('Delete all cached posters and backdrops?')) return;
  const res = await fetch('/api/media/clean', { method: 'POST' });
  const data = await res.json();
  showToast(data.message);
  fetchStatus();
}

// -----------------------------------------------------------------------------
// SAVE ALL SETTINGS & AUTO-RELOAD / RESTART SKIN ON RECEIVER
// -----------------------------------------------------------------------------

async function saveAndApplySkin() {
  applyInfobarRules();
  const payload = {};
  const formIds = [
    'Resolution', 'colorSelector', 'FontStyle', 'skinSelector', 'anim_style', 'anim_speed', 'VolumeBar',
    'bitrate_unit', 'webui_enabled', 'webui_port', 'InfobarStyle', 'InfobarECM', 'InfobarPosterx',
    'InfobarXtraevent', 'InfobarDate', 'InfobarWeather', 'infobar_poster_size', 'infobar_backdrop_size',
    'SecondInfobarStyle', 'SecondInfobarWeather', 'SecondInfobarPosterx', 'SecondInfobarXtraevent',
    'ChannSelector', 'ChannSelectorPIG', 'EventView', 'ChannForegroundColor', 'ChannForegroundColorSelected',
    'ChannServiceDescriptionColor', 'ChannServiceDescriptionColorSelected', 'ChannScrollbarForegroundColor',
    'myemupara', 'show_poster', 'show_backdrop', 'show_logo', 'show_stars', 'info_parental_mode',
    'info_display_mode', 'genre_source', 'show_cast', 'show_cast_info', 'show_company',
    'Emc', 'xemc_poster', 'xemc_backdrop', 'xemc_logo', 'xemc_info', 'xemc_star', 'xemc_cast', 'xemc_parental',
    'Subssupportskins', 'E2iplayerskins', 'actapi', 'tmdb', 'cache', 'download_poster_size', 'download_backdrop_size',
    'pstdown', 'pscan_time', 'bkddown', 'bscan_time'
  ];

  formIds.forEach(id => {
    const el = document.getElementById(id);
    if (el) {
      if (el.tagName === 'SELECT') {
        payload[id] = el.value;
      } else if (el.type === 'checkbox') {
        payload[id] = el.checked;
      } else if (el.type === 'number') {
        payload[id] = parseInt(el.value, 10);
      } else {
        payload[id] = el.value;
      }
    }
  });

  for (let i = 1; i <= 16; i++) {
    const c1El = document.getElementById(`odem${i}_hex`);
    const a1El = document.getElementById(`odem${i}_alpha`);
    if (c1El) payload[`odem${i}`] = c1El.value;
    if (a1El) payload[`odem${i}_alpha1`] = a1El.value;

    const c2El = document.getElementById(`odem${i}_c2`);
    const a2El = document.getElementById(`odem${i}_a2`);
    if (c2El) payload[`odem${i}_color2`] = c2El.value;
    if (a2El) payload[`odem${i}_alpha2`] = a2El.value;
  }

  payload['_auto_restart'] = document.getElementById('autoRestartCheck').checked;

  showToast('Saving settings & applying skin on receiver...');
  try {
    const res = await fetch('/api/settings/save', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });
    const data = await res.json();
    if (data.success) {
      showToast(data.message || 'Skin updated and reloaded automatically!');
      fetchStatus();
    } else {
      alert('Error saving settings: ' + data.error);
    }
  } catch (err) {
    showToast('Skin applied! Receiver GUI is reloading/restarting...');
  }
}

async function reloadSkinNow() {
  showToast('Reloading skin on receiver...');
  try {
    const res = await fetch('/api/skin/reload', { method: 'POST' });
    const data = await res.json();
    showToast(data.message || 'Skin reloaded!');
  } catch (e) {
    showToast('Reload triggered.');
  }
}

// -----------------------------------------------------------------------------
// UPDATES & SYSTEM
// -----------------------------------------------------------------------------

async function checkUpdate() {
  const sEl = document.getElementById('serverVer');
  const btn = document.querySelector('button[onclick="checkUpdate()"]');
  if (btn) {
    btn.disabled = true;
    btn.textContent = '⏳ Checking...';
  }
  sEl.textContent = 'Checking GitHub...';
  sEl.style.color = 'var(--text-muted)';
  try {
    const res = await fetchWithTimeout('/api/update/check', { timeout: 8000 });
    if (!res.ok) {
      throw new Error(`Server returned HTTP ${res.status}`);
    }
    updateData = await res.json();
    if (updateData && updateData.success) {
      sEl.textContent = updateData.remote_version || 'Available';
      const notesEl = document.getElementById('updateNotes');
      if (notesEl) {
        notesEl.textContent = `Changelog (v${updateData.remote_version}):\n\n${updateData.changelog || 'No notes'}`;
        notesEl.style.display = 'block';
      }

      const instBtn = document.getElementById('installBtn');
      if (instBtn) {
        if (updateData.update_available) {
          instBtn.style.display = 'inline-flex';
          sEl.style.color = 'var(--success)';
          sEl.textContent += ' (New version available!)';
        } else {
          instBtn.style.display = 'none';
          sEl.style.color = 'var(--accent)';
          sEl.textContent += ' (Latest version installed)';
        }
      }
    } else {
      const errMsg = (updateData && updateData.error) ? updateData.error : 'Unknown response from server';
      sEl.textContent = 'Check failed: ' + errMsg;
      sEl.style.color = 'var(--danger)';
    }
  } catch (err) {
    console.error('checkUpdate failed:', err);
    sEl.textContent = 'Check failed: ' + (err.message || 'Network / connection timeout');
    sEl.style.color = 'var(--danger)';
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = '🔍 Check GitHub';
    }
  }
}

async function installUpdate() {
  if (!confirm('Start online update now?')) return;
  const res = await fetch('/api/update/install', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(updateData)
  });
  const data = await res.json();
  showToast(data.message);
}

async function restartGUI(skipConfirm = false) {
  if (!skipConfirm && !confirm('Are you sure you want to restart Enigma2 GUI?')) return;
  try {
    await fetch('/api/gui/restart', { method: 'POST' });
  } catch (e) {}
  showToast('Restarting Enigma2 GUI...');
}

// Initialize on boot safely
async function initDashboard() {
  const ib = document.getElementById('ipBadge');
  if (ib && (ib.textContent === 'IP' || !ib.textContent)) {
    ib.textContent = window.location.host;
  }
  try { await fetchStatus(); } catch(e) { console.error('fetchStatus err', e); }
  try { await fetchSettings(); } catch(e) { console.error('fetchSettings err', e); }
  try { await fetchRules(); } catch(e) { console.error('fetchRules err', e); }
  try { await fetchCurrentChannelEPG(); } catch(e) { console.error('fetchCurrentChannelEPG err', e); }

  const sb = document.getElementById('skinBadge');
  if (sb && sb.textContent === 'Loading...') {
    sb.textContent = 'Active';
  }
}
initDashboard();
</script>
</body>
</html>
"""


# ==============================================================================
# TWISTED WEB SERVER RESOURCE
# ==============================================================================

class AglareMasterResource(ResourceBase):
    isLeaf = True

    def __init__(self):
        if ResourceBase is not object:
            ResourceBase.__init__(self)
        self.api = AglareWebAPI()

    def render_OPTIONS(self, request):
        request.setHeader(b"Access-Control-Allow-Origin", b"*")
        request.setHeader(b"Access-Control-Allow-Methods",
                          b"GET, POST, OPTIONS, HEAD")
        request.setHeader(b"Access-Control-Allow-Headers",
                          b"Content-Type, Cache-Control")
        request.setResponseCode(204)
        return b""

    def render_HEAD(self, request):
        request.setHeader(b"Access-Control-Allow-Origin", b"*")
        request.setHeader(b"Content-Type", b"text/html; charset=utf-8")
        return b""

    def render_GET(self, request):
        request.setHeader(b"Access-Control-Allow-Origin", b"*")
        request.setHeader(b"Cache-Control",
                          b"no-cache, no-store, must-revalidate")

        path = request.path.decode('utf-8', errors='ignore').rstrip('/')

        if path in ("", "/", "/index.html") or not path:
            request.setHeader(b"Content-Type", b"text/html; charset=utf-8")
            return WEBUI_HTML.encode('utf-8')

        if path == "/favicon.ico":
            request.setResponseCode(204)
            return b""

        return self.api.render_GET(request)

    def render_POST(self, request):
        request.setHeader(b"Access-Control-Allow-Origin", b"*")
        request.setHeader(b"Cache-Control",
                          b"no-cache, no-store, must-revalidate")
        return self.api.render_POST(request)


# Backwards compatibility alias
AglareWebUI = AglareMasterResource


# ==============================================================================
# LIFECYCLE MANAGEMENT
# ==============================================================================

# Twisted calls these hooks on the reactor thread. A listener belongs to this
# module only. During asynchronous shutdown only the last request matters.
_webui_stopping = None
_webui_requested = False
_webui_shutdown = False


def _webui_stopped(result):
    global _webui_stopping
    _webui_stopping = None
    if result is not None:
        print(f"[Aglare WebUI] Error stopping server: {result}")
    if _webui_requested and not _webui_shutdown:
        start_webui()


def stop_webui(*, shutdown=False):
    """Cancel any restart and close only our own listening port."""
    global WEBUI_LISTENER, WEBUI_SESSION, _webui_requested, _webui_stopping, _webui_shutdown
    if shutdown:
        _webui_shutdown = True
        WEBUI_SESSION = None
    _webui_requested = False
    if _webui_stopping is not None or WEBUI_LISTENER is None:
        return _webui_stopping
    try:
        pending = WEBUI_LISTENER.stopListening()
    except Exception as error:
        print(f"[Aglare WebUI] Error stopping server: {error}")
        return
    WEBUI_LISTENER = None
    if pending is not None:
        _webui_stopping = pending
        pending.addBoth(_webui_stopped)
    return pending


def start_webui(session=None, *, startup=False):
    """Reuse the current listener or wait for the old port to close."""
    global WEBUI_LISTENER, WEBUI_PORT, WEBUI_SESSION, _webui_requested, _webui_shutdown
    # Late settings requests must not reopen a port during Enigma2 shutdown.
    if startup:
        _webui_shutdown = False
    if _webui_shutdown:
        return _webui_stopping
    if session is not None:
        WEBUI_SESSION = session
    if hasattr(cfg, "webui_enabled") and not cfg.webui_enabled.value:
        return stop_webui()
    if reactor is None or server is None:
        print("[Aglare WebUI] Twisted web components not available.")
        return

    port = getattr(getattr(cfg, "webui_port", None), "value", 4004)
    if _webui_stopping is not None:
        _webui_requested = True
        return _webui_stopping
    if WEBUI_LISTENER is not None:
        if WEBUI_PORT == port:
            return
        stop_webui()
        if WEBUI_LISTENER is not None:  # stopListening failed
            return
        if _webui_stopping is not None:
            _webui_requested = True
            return _webui_stopping

    _webui_requested = False
    try:
        site = server.Site(AglareMasterResource())
        WEBUI_LISTENER = reactor.listenTCP(port, site, interface="0.0.0.0")
        WEBUI_PORT = port
    except Exception as error:
        print(f"[Aglare WebUI] Failed to bind port {port}: {error}")
        return
    print(f"[Aglare WebUI] Server started on port {port}.")


def restart_webui(session=None):
    """Apply changes. The HTTP resource reads current settings per request."""
    return start_webui(session)
