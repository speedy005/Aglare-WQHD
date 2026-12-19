#!/usr/bin/python
# -*- coding: utf-8 -*-
###################################
# # __author__ = "Lululla"      # #
# # __copyright__ = "AGP Team"  # #
# # __modified_by__ = "MNASR"   # #
###################################
from __future__ import absolute_import, print_function
"""Aglare rating stars. Share the event metadata reader's naming rules."""
from concurrent.futures import Future, ThreadPoolExecutor
from hashlib import sha256
import json
import os
from os.path import dirname, isabs, isfile, join
import re
from re import sub
from tempfile import NamedTemporaryFile
from time import monotonic, time
from threading import Lock
from unicodedata import normalize
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from Components.Renderer.Renderer import Renderer
from Components.VariableValue import VariableValue
from enigma import eEPGCache, eSlider, eWidget, ePoint, eSize, loadPNG
from enigma import eTimer
from Components.config import config
from Components.Sources.Event import Event
from Components.Sources.EventInfo import EventInfo
from Components.Sources.CurrentService import CurrentService
from Components.Sources.ServiceEvent import ServiceEvent
import NavigationInstance
from ServiceReference import ServiceReference

from Plugins.Extensions.Aglare.api_config import cfg

from .Agp_Utils import IMOVIE_FOLDER, logger
from .Agp_lib import build_search_title, clean_search_title, smart_capitalize_title, should_skip_title

# The GUI owns the registry. Workers only handle files and HTTPS, never widgets.
_POOL = ThreadPoolExecutor(max_workers=2, thread_name_prefix="AgpStarX")
_JOBS = {}
_RECENT = {}
_NETWORK = {}
_CACHE_LOCK = Lock()
_SKINS = "/usr/share/enigma2"
_TTL = 7 * 86400


def _option(name, default):
    item = getattr(cfg, name, None)
    return getattr(item, "value", item) if item is not None else default


def _enabled(value):
    return str(value).strip().lower() not in ("", "off", "false", "no", "0", "none")


def _rating(data):
    if not isinstance(data, dict):
        return 0
    for name in ("vote_average", "imdbRating"):
        count = data.get("vote_count" if name == "vote_average" else "imdbVotes")
        if count in (0, "0"):
            continue
        try:
            number = float(str(data.get(name, "")).replace(",", "."))
            if 0 < number <= 10:
                return max(1, int(number * 10))
        except (ValueError, TypeError):
            pass
    return 0


def _name(value):
    return "".join(ch for ch in normalize("NFKD", str(value or "")).casefold() if ch.isalnum())


def _match(data, title, year, kind):
    media = data.get("media_type")
    if media not in ("tv", "movie") or (kind and media != kind):
        return False
    date = data.get("release_date") or data.get("first_air_date") or ""
    if year and str(date)[:4] != year:
        return False
    return any(_name(data.get(field)) == _name(title)
               for field in ("title", "original_title", "name", "original_name"))


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None  # Keep both the API key and bearer header on the TMDb host.


def _tmdb(endpoint, api_key, language, **params):
    params["language"] = language
    headers = {"Accept": "application/json", "User-Agent": "Aglare-AgpStarX/1"}
    if api_key.count(".") == 2:
        headers["Authorization"] = "Bearer " + api_key
    else:
        params["api_key"] = api_key
    request = Request("https://api.themoviedb.org/3/" + endpoint + "?" +
                      urlencode(params), headers=headers)
    with build_opener(_NoRedirect()).open(request, timeout=5) as response:
        payload = json.loads(response.read(2 * 1024 * 1024))
    if not isinstance(payload, dict) or payload.get("success") is False:
        raise ValueError("invalid TMDb response")
    return payload


def _download(title, year, kind, language, api_key):
    payload = _tmdb("search/multi", api_key, language, query=title)
    matches = [item for item in payload.get("results", []) if isinstance(item, dict)
               and _match(item, title, year, kind)]
    if len(matches) != 1:
        return None  # Remakes and namesakes must not inherit another title's score.
    best = matches[0]
    if not _rating(best) and isinstance(best.get("id"), int):
        details = _tmdb("%s/%d" % (best["media_type"], best["id"]), api_key, language)
        if details.get("id") == best["id"] and _match(dict(best, **details), title, year, kind):
            best.update(details)
    if _rating(best):
        return {key: best[key] for key in ("id", "media_type", "title", "name", "original_title", "original_name",
                "release_date", "first_air_date", "vote_average", "vote_count") if key in best}
    return None


def _read(path, title, year, kind):
    try:
        with open(path, encoding="utf-8-sig") as src:
            data = json.load(src)
        if not isinstance(data, dict):
            return 0
        names = [data.get(k) for k in ("title", "original_title", "name", "original_name", "Title")]
        if any(names) and not any(_name(n) == _name(title) for n in names):
            return 0
        if data.get("Response") == "False":
            return 0
        media = data.get("media_type") or data.get("Type")
        if media == "series":
            media = "tv"
        if media == "person" or (kind and media in ("movie", "tv") and kind != media):
            return 0
        date = data.get("release_date") or data.get("first_air_date") or data.get("Year")
        if year and date and str(date)[:4].isdigit() and str(date)[:4] != year:
            return 0
        return _rating(data)
    except (OSError, ValueError):
        return 0  # Never remove a file that another renderer may still be writing.


def _save(path, data):
    temporary = None
    try:
        # Do not recreate an absent mount point on the receiver's flash.
        if not os.path.isdir(dirname(path)):
            try:
                os.mkdir(dirname(path))
            except FileExistsError:
                pass
        with NamedTemporaryFile("w", dir=dirname(path), encoding="utf-8",
                                prefix=".star-", delete=False) as out:
            temporary = out.name
            json.dump(data, out, ensure_ascii=False)
        os.replace(temporary, path)
        temporary = None
    except OSError as err:
        logger.warning("AgpStarX: rating available, cache write failed (%s)" % err.errno)
    finally:
        if temporary:
            try:
                os.unlink(temporary)
            except OSError:
                pass


def _lookup(folder, title, year, kind, language, api_key):
    # Existing full metadata stays read-only. A small vote record must never
    # masquerade as a complete AgpInfoEvents JSON in the shared directory.
    shared = join(folder, title + ".json")
    token = sha256(json.dumps([title, year, kind]).encode()).hexdigest()
    private = join(folder, "AgpStarX", token + ".json")
    rating = _read(shared, title, year, kind)
    if rating:
        return rating
    cached = _read(private, title, year, kind)
    if cached:
        try:
            if time() - os.path.getmtime(private) <= _TTL:
                return cached
        except OSError:
            pass
    if not api_key:
        logger.info("AgpStarX: using local ratings only (TMDb disabled or key missing)")
        return cached

    data = _provider_data(title, year, kind, language, api_key)
    if data:
        _save(private, data)
    return _read(shared, title, year, kind) or _rating(data) or cached


def _provider_data(title, year, kind, language, api_key):
    # Workers can be looking in different directories for the same event.
    # Join their network requests without ever waiting on the GUI thread.
    key = (title.casefold(), year, kind, language, sha256(api_key.encode()).digest())
    with _CACHE_LOCK:
        for old, (until, _) in list(_RECENT.items()):
            if until <= monotonic():
                del _RECENT[old]
        if key in _RECENT:
            return _RECENT[key][1]
        job = _NETWORK.get(key)
        owner = job is None
        if owner:
            job = _NETWORK[key] = Future()
    if not owner:
        return job.result(timeout=15)

    data = None
    try:
        data = _download(title, year, kind, language, api_key)
        if not data:
            logger.info("AgpStarX: no unique movie or series with a rating")
    except Exception as err:
        # Never log a request URL, response body or API key.
        logger.warning("AgpStarX: TMDb lookup failed (%s, HTTP %s)" %
                       (type(err).__name__, getattr(err, "code", "-")))
    finally:
        with _CACHE_LOCK:
            _RECENT[key] = (monotonic() + 60, data)
            del _NETWORK[key]
        job.set_result(data)
    return data


def _job(args):
    # All renderer instances enter here on Enigma2's GUI thread.
    key = args[:-1] + (sha256(args[-1].encode()).digest(),)
    for k, future in list(_JOBS.items()):
        if future.done():
            del _JOBS[k]
    if key in _JOBS:
        return _JOBS[key]
    if len(_JOBS) >= 8:
        return None
    future = _POOL.submit(_lookup, *args)
    _JOBS[key] = future
    return future


class AgpStarX(VariableValue, Renderer):
    GUI_WIDGET = eWidget
    sources = ["Service", "ServiceEvent"]

    def __init__(self):
        Renderer.__init__(self)
        VariableValue.__init__(self)

        self.__start = 0
        self.__end = 100
        self.epgcache = eEPGCache.getInstance()

        self.star = None
        self.pxmp = None
        self.szX = 200
        self.szY = 20

        self.storage_path = IMOVIE_FOLDER
        self._pending = self._future = None
        self._hidden = False
        self.nxts = 0
        self.canal = [None] * 6
        self.oldCanal = None
        self._json_timer = eTimer()
        self._json_timer.callback.append(self._update_rating)

    def get_search_title(self, title, shortdesc="", fulldesc=""):
        try:
            result = build_search_title(
                title or "", shortdesc or "", fulldesc or "")
            return smart_capitalize_title(result)
        except Exception:
            return smart_capitalize_title(clean_search_title(title or ""))

    def _png(self, filename):
        primary = getattr(getattr(config.skin, "primary_skin", None), "value", "")
        folder = str(primary or "Aglare-WQHD/skin.xml").removesuffix("/skin.xml")
        if not isabs(folder):
            folder = join(_SKINS, folder)
        candidates = []
        if self.pxmp:
            custom = str(self.pxmp)
            if not isabs(custom):
                custom = join(_SKINS if custom.startswith(os.path.basename(folder) + "/")
                              else folder, custom)
            candidates.append(custom if filename == "star.png" else join(dirname(custom), filename))
        candidates.extend(join(folder, family, filename) for family in ("star", "xtra"))
        for path in dict.fromkeys(candidates):
            if isfile(path):
                try:
                    image = loadPNG(path)
                    if image is not None:
                        return image
                except (RuntimeError, OSError):
                    continue
        raise ValueError("missing star image " + filename)

    def _draw(self, rating):
        if not rating or not self.instance or not self.star:
            self._reset_star()
            return
        try:
            filled = self._png("star.png")
            background = self._png("star_back.png")
            self.star.move(ePoint(0, 0))
            self.star.resize(eSize(self.szX, self.szY))
            if hasattr(self.star, "setAlphatest"):
                self.star.setAlphatest(2)
            self.star.setRange(0, 100)
            self.star.setBackgroundPixmap(background)
            self.star.setPixmap(filled)
            self.star.setValue(rating)
            self.star.show()
            self.instance.show()
        except Exception as exc:
            self._reset_star()
            logger.warning("AgpStarX: cannot display stars (%s)" % exc)

    def _reset_star(self):
        try:
            if self.star:
                self.star.setRange(0, 100)
                self.star.setValue(0)
                self.star.hide()
            if self.instance:
                self.instance.hide()
        except Exception:
            pass

    def applySkin(self, desktop, screen):
        attribs = []
        for attrib, value in self.skinAttributes:
            if attrib == 'size':
                self.szX = int(value.split(',')[0])
                self.szY = int(value.split(',')[1])
                attribs.append((attrib, value))
            elif attrib == 'pixmap':
                self.pxmp = value
            elif attrib == 'nexts':
                try:
                    self.nxts = int(value)
                except Exception:
                    self.nxts = 0
            elif attrib == 'path':
                self.storage_path = str(value)
            else:
                attribs.append((attrib, value))

        self.skinAttributes = attribs
        applied = Renderer.applySkin(self, desktop, screen)
        # Enigma2 can connect the source before applying nexts and path.
        if self.source is not None:
            self.changed((self.CHANGED_DEFAULT,))
        return applied

    def GUIcreate(self, parent):
        self.instance = eWidget(parent)
        self.star = eSlider(self.instance)
        # Force transparency on both the wrapper and the slider
        self.instance.setTransparent(1)
        self.star.setTransparent(1)

    def _strip_control(self, value):
        try:
            return sub(r"[\u0000-\u001F\u007F-\u009F]", "", str(value or ""))
        except Exception:
            return str(value or "")

    def _strip_service_name(self, service):
        try:
            return ServiceReference(service).getServiceName().replace('\xc2\x86', '').replace('\xc2\x87', '')
        except Exception:
            return ""

    def _resolve_event_from_source(self):
        source = self.source
        source_type = type(source)
        service = None

        if self.nxts == 0 and getattr(source, "event", None) is not None:
            event = source.event
            self.canal = [None] * 6
            self.canal[1] = event.getBeginTime()
            self.canal[2] = self._strip_control(event.getEventName())
            self.canal[3] = event.getExtendedDescription()
            self.canal[4] = event.getShortDescription()
            self.canal[5] = self.canal[2]
            return True

        if source_type is ServiceEvent:
            service = source.getCurrentService()
        elif source_type is CurrentService:
            service = source.getCurrentServiceRef()
        elif source_type is EventInfo or source_type is Event:
            service = NavigationInstance.instance.getCurrentlyPlayingServiceReference()

        if service is None:
            return False

        service_str = service.toString()

        if self.nxts == 1:
            events = self.epgcache.lookupEvent(
                ['IBDCTESX', (service_str, 1, -1, -1)])
            idx = 0
        elif self.nxts > 1:
            events = self.epgcache.lookupEvent(
                ['IBDCTESX', (service_str, -1, -1, 1440)])
            idx = self.nxts
        else:
            events = self.epgcache.lookupEvent(
                ['IBDCTESX', (service_str, 0, -1, -1)])
            idx = 0

        if not events or len(events) <= idx:
            return False

        evt = events[idx]
        self.canal = [None] * 6
        self.canal[0] = self._strip_service_name(service)
        self.canal[1] = evt[1]
        self.canal[2] = self._strip_control(evt[4])
        self.canal[3] = evt[5]
        self.canal[4] = evt[6]
        self.canal[5] = self.canal[2]
        return True

    @staticmethod
    def _stars_enabled():
        return _enabled(_option("show_stars", _option("rating_source", True)))

    def _clear(self):
        self._json_timer.stop()
        self._future = None
        self._pending = None
        self.oldCanal = None
        self._reset_star()

    def doSuspend(self, suspended):
        self._hidden = bool(suspended)
        if suspended:
            self._clear()
        else:
            self.changed((self.CHANGED_DEFAULT,))

    def preWidgetRemove(self, instance):
        self._hidden = True
        self._clear()
        self.star = None

    def changed(self, what):
        if self._hidden or not what or what[0] == self.CHANGED_CLEAR or not self._stars_enabled():
            self._clear()
            return
        try:
            if not self._resolve_event_from_source() or not self.canal[5]:
                self._clear()
                return
            event = (self.nxts, tuple(self.canal), self.storage_path)
            if event == self.oldCanal:
                return
            self._clear()
            raw = self.canal[5]
            title = self.get_search_title(raw, self.canal[4], self.canal[3]).strip()
            if (not _name(title) or title in (".", "..") or "/" in title or "\\" in title
                    or "\x00" in title or should_skip_title(title)[0]):
                return
            text = " ".join(str(s or "") for s in self.canal[2:5])
            series = re.search(r"\b(serie|series|folge|episode|staffel|season|s\d+e\d+)\b", text, re.I)
            kind = "tv" if series else ("movie" if re.search(r"\b(film|spielfilm|movie)\b", text, re.I) else "")
            match = re.search(r"(?:\(|\[|\s)((?:19|20)\d\d)[\]) ]*$", raw)
            year = match.group(1) if match else ""
            language = getattr(getattr(getattr(config, "osd", None), "language", None), "value", "en")
            self.oldCanal = event
            self._recheck = False
            self._pending = (self.storage_path, title, year, kind, language.replace("_", "-"))
            self._deadline = monotonic() + 20
            self._json_timer.start(200, True)  # Let quick channel changes settle.
        except Exception as exc:
            self._clear()
            logger.warning("AgpStarX: event resolution failed (%s)" % type(exc).__name__)

    def _update_rating(self):
        if not self._pending or self._hidden or not self._stars_enabled():
            self._clear()
            return
        if monotonic() >= self._deadline:
            self._clear()
            logger.warning("AgpStarX: rating request timed out")
            return
        if getattr(self, "instance", None) is None or self.star is None:
            self._json_timer.start(200, True)
            return
        try:
            if self._future is None:
                key = ""
                if not self._recheck and _enabled(_option("tmdb", True)):
                    key = str(_option("tmdb_api", "") or "").strip()
                self._future = _job(self._pending + (key,))
            if self._future is None or not self._future.done():
                self._json_timer.start(150, True)
                return
            # A late result must not repaint an event that has been replaced.
            if not self._resolve_event_from_source():
                self._clear()
                return
            if self.oldCanal != (self.nxts, tuple(self.canal), self.storage_path):
                self.changed((self.CHANGED_DEFAULT,))
                return
            rating = self._future.result()
            self._future = None
            if not rating and not self._recheck:
                # A different renderer may be finishing its event JSON.
                self._recheck = True
                self._json_timer.start(1000, True)
                return
            self._pending = None
            self._draw(rating)
        except Exception as exc:
            self._clear()
            logger.warning("AgpStarX: rating unavailable (%s)" % type(exc).__name__)

    def postWidgetCreate(self, instance):
        if self.star is not None:
            self.star.setRange(self.__start, self.__end)

    def setRange(self, range):
        (self.__start, self.__end) = range
        if self.star is not None:
            self.star.setRange(self.__start, self.__end)

    def getRange(self):
        return self.__start, self.__end
