#!/usr/bin/python
# -*- coding: utf-8 -*-
###################################
# # __author__ = "Lululla"      # #
# # __copyright__ = "AGP Team"  # #
# # __modified_by__ = "MNASR"   # #
###################################
from __future__ import absolute_import, print_function

from os import makedirs
from os.path import join, exists, getsize
from re import findall, sub, compile, IGNORECASE
from json import load as json_load, dump as json_dump
from threading import Lock, Thread
from datetime import datetime

from Components.Renderer.Renderer import Renderer
from enigma import ePixmap, loadPNG, eEPGCache, eTimer, eServiceCenter  # type: ignore
from Components.config import config
import gettext
from urllib.request import urlopen

from Components.Sources.Event import Event
from Components.Sources.EventInfo import EventInfo
from Components.Sources.CurrentService import CurrentService
from Components.Sources.ServiceEvent import ServiceEvent
import NavigationInstance

from Plugins.Extensions.Aglare.api_config import cfg
from Plugins.Extensions.Aglare.api_config import ApiKeyManager
from .Aglare_Utils import IMOVIE_FOLDER
from .Aglare_lib import build_search_title, quoteEventName, clean_search_title, smart_capitalize_title, should_skip_title
from .AglareEMCBase import EMC_ROOT, EMC_INFO_FOLDER, ensure_emc_dirs, build_emc_search_title, is_video_file

if not IMOVIE_FOLDER.endswith("/"):
    IMOVIE_FOLDER += "/"

# =========================================================
# CONFIGURABLE DEBUG FLAG
# Set to True to enable logging. Log file: /tmp/aglarelog/AglareParental.log
# =========================================================
DEBUG = True


def safe_log(msg, level="INFO"):
    if DEBUG or level in ["ERROR", "WARNING"]:
        try:
            log_dir = "/tmp/aglarelog"
            if not exists(log_dir):
                makedirs(log_dir)
            with open(join(log_dir, "AglareParental.log"), "a") as f:
                f.write("{} [{}] {}\n".format(datetime.now().strftime(
                    "%Y-%m-%d %H:%M:%S"), level.upper(), msg))
        except Exception:
            pass


api_key_manager = ApiKeyManager()
_ = gettext.gettext

cur_skin = config.skin.primary_skin.value.replace('/skin.xml', '')
SKIN_PARENTAL_ICON_PATH = '/usr/share/enigma2/{}/parental/'.format(cur_skin)
PLUGIN_PARENTAL_ICON_PATH = '/usr/lib/enigma2/python/Plugins/Extensions/Aglare/parental/'

DEFAULT_RATING = 'UN'
NA_RATING = 'NA'
DEFAULT_ICON = 'FSK_UN.png'

RATING_MAP = {
    'TV-Y': '6', 'TV-Y7': '6', 'TV-G': '0', 'TV-PG': '16',
    'TV-14': '16', 'TV-MA': '18',
    'G': '0', 'PG': '12', 'PG-13': '16', 'R': '18',
    'NC-17': '18',
    'PEGI-12': '12', 'PEGI-16': '16', 'PEGI-18': '18',
    'FSK 0': '0', 'FSK 6': '6', 'FSK 12': '12', 'FSK 16': '16', 'FSK 18': '18',
    '0': '0', '6': '6', '12': '12', '16': '16', '18': '18',
    '': DEFAULT_RATING, 'NA': NA_RATING,
    'NOT RATED': NA_RATING, 'UNRATED': NA_RATING, 'UN': DEFAULT_RATING
}

try:
    lng = config.osd.language.value
    lng = lng[:-3]
except BaseException:
    lng = 'en'


class AglareParental(Renderer):
    GUI_WIDGET = ePixmap

    def __init__(self):
        Renderer.__init__(self)
        self.last_event = None
        self.current_request = None
        self.current_request_key = None
        self.lock = Lock()
        self.epgcache = eEPGCache.getInstance()
        self.epgcache.load()

        self.adsl = True
        self.nxts = 0
        self.prime = False
        self.canal = [None] * 6
        self.oldCanal = None

        self.is_emc = False
        self.current_key = None
        self.current_json = ""
        self.retry_count = 0
        self.max_retries = 6
        self.retry_interval_ms = 5000

        self.icon_path = join(PLUGIN_PARENTAL_ICON_PATH, DEFAULT_ICON)
        self.storage_path = IMOVIE_FOLDER

        self._json_timer = eTimer()
        try:
            self._json_timer_conn = self._json_timer.timeout.connect(
                self._retry_json_read)
        except AttributeError:
            self._json_timer.callback.append(self._retry_json_read)

        safe_log("AglareParental Renderer initialized", "INFO")

    def applySkin(self, desktop, screen):
        attribs = []
        self.prime = False

        # Pass 1: Identify if this is an EMC widget
        for attrib, value in self.skinAttributes:
            if attrib == "emc":
                self.is_emc = (str(value).lower() == "on")
                if self.is_emc:
                    self.storage_path = EMC_INFO_FOLDER
                    ensure_emc_dirs(EMC_ROOT)

        # Pass 2: Apply standard attributes
        for attrib, value in self.skinAttributes:
            if attrib == "emc":
                continue
            elif attrib == 'nexts':
                try:
                    self.nxts = int(value)
                except Exception:
                    self.nxts = 0
            elif attrib == 'display' and value == 'prime':
                self.prime = True
            elif attrib == 'path':
                self.storage_path = str(value)
                try:
                    if not exists(self.storage_path):
                        makedirs(self.storage_path, exist_ok=True)
                except Exception as e:
                    safe_log("Failed to create path {}: {}".format(
                        self.storage_path, str(e)), "ERROR")
            else:
                attribs.append((attrib, value))

        self.skinAttributes = attribs
        return Renderer.applySkin(self, desktop, screen)

    def get_search_title(self, title, shortdesc="", fulldesc=""):
        try:
            result = build_search_title(
                title or "", shortdesc or "", fulldesc or "")
            return smart_capitalize_title(result)
        except Exception:
            return smart_capitalize_title(clean_search_title(title or ""))

    def changed(self, what):
        if not self.instance:
            return

        if what and what[0] == self.CHANGED_CLEAR:
            self.oldCanal = None
            self.current_key = None
            self.current_json = ""
            self.current_request_key = None
            self.retry_count = 0
            if self._json_timer.isActive():
                self._json_timer.stop()
            self.instance.hide()
            return

        if self.is_emc:
            if not cfg.xemc_parental.value:
                self.instance.hide()
                return
            self._handle_emc_changed()
        else:
            if not self.adsl or cfg.info_parental_mode.value == "off":
                self.instance.hide()
                return
            self._handle_live_changed()

    def _handle_emc_changed(self):
        source = self.source
        service_ref = None
        movie_path = None
        service_handler = eServiceCenter.getInstance()

        try:
            if hasattr(source, "__class__"):
                class_name = source.__class__.__name__
                if class_name == "EMCServiceEvent":
                    service_ref = getattr(source, "service", None)
                    if service_ref:
                        try:
                            movie_path = service_ref.getPath()
                        except Exception:
                            movie_path = None
                elif class_name == "EMCCurrentService":
                    try:
                        service_ref = source.getCurrentService()
                    except Exception:
                        service_ref = None
                    if service_ref:
                        try:
                            movie_path = service_ref.getPath()
                        except Exception:
                            movie_path = None

            if not movie_path:
                if isinstance(source, ServiceEvent):
                    service_ref = source.getCurrentService()
                    movie_path = service_ref.getPath() if service_ref else None
                elif isinstance(source, CurrentService):
                    service_ref = source.getCurrentServiceRef()
                    movie_path = service_ref.getPath() if service_ref else None
                elif isinstance(source, EventInfo):
                    service_ref = NavigationInstance.instance.getCurrentlyPlayingServiceReference()
                    movie_path = service_ref.getPath() if service_ref else None

            if not movie_path:
                service_ref = NavigationInstance.instance.getCurrentlyPlayingServiceReference()
                if service_ref:
                    info = service_handler.info(service_ref)
                    if info:
                        movie_path = service_ref.getPath()

            if not movie_path or not is_video_file(movie_path):
                self.instance.hide()
                return

            if movie_path == self.current_key:
                return

            self.current_key = movie_path
            title = build_emc_search_title(movie_path)
            self.current_json = join(self.storage_path, "%s.json" % title)
            self.retry_count = 0
            self._start_json_retry()

        except Exception as e:
            safe_log("AglareParental EMC changed error: {}".format(
                str(e)), "ERROR")
            self.instance.hide()

    def _handle_live_changed(self):
        source = self.source
        source_type = type(source)
        service = None

        try:
            if source_type is ServiceEvent:
                service = source.getCurrentService()
            elif source_type is CurrentService:
                service = source.getCurrentServiceRef()
            elif source_type is EventInfo:
                service = NavigationInstance.instance.getCurrentlyPlayingServiceReference()
            elif source_type is Event:
                if getattr(source, "event", None) is not None and not self.nxts and not self.prime:
                    event = source.event
                    self.canal = [None] * 6
                    self.canal[1] = event.getBeginTime()
                    self.canal[2] = event.getEventName()
                    self.canal[3] = event.getExtendedDescription()
                    self.canal[4] = event.getShortDescription()
                    self.canal[5] = event.getEventName()
                else:
                    service = NavigationInstance.instance.getCurrentlyPlayingServiceReference()

            if service is not None:
                service_str = service.toString()
                events = self.epgcache.lookupEvent(
                    ['IBDCTESX', (service_str, -1, -1, 1440 if self.prime else -1)])

                if not events:
                    self.oldCanal = None
                    if self.instance:
                        self.instance.hide()
                    return

                events.sort(key=lambda x: x[1] if x[1] is not None else 0)

                target_idx = self.nxts
                if self.prime:
                    from datetime import datetime
                    now = datetime.now()
                    prime_target = datetime(
                        now.year, now.month, now.day, 20, 30, 0)
                    prime_target_timestamp = prime_target.timestamp()

                    found_idx = -1
                    for idx, evt in enumerate(events):
                        if evt[1] is not None and evt[1] >= prime_target_timestamp:
                            found_idx = idx
                            break
                    if found_idx == -1:
                        found_idx = len(events) - 1

                    target_idx = found_idx + self.nxts

                if len(events) <= target_idx:
                    self.oldCanal = None
                    if self.instance:
                        self.instance.hide()
                    return

                self.canal = [None] * 6
                self.canal[1] = events[target_idx][1]

                event_name = sub(r"[\u0000-\u001F\u007F-\u009F]",
                                 "", events[target_idx][4] or "")
                self.canal[2] = event_name
                self.canal[3] = events[target_idx][5]
                self.canal[4] = events[target_idx][6]
                self.canal[5] = self.canal[2]

            if not self.canal or not self.canal[5]:
                self.oldCanal = None
                if self.instance:
                    self.instance.hide()
                return

            curCanal = "%s-%s-%s" % (self.nxts, self.canal[1], self.canal[2])
            if curCanal == self.oldCanal:
                return

            self.oldCanal = curCanal
            if self.instance:
                self.instance.hide()

            self.start_data_fetch()

        except Exception as e:
            safe_log("AglareParental live changed error: " + str(e), "ERROR")
            if self.instance:
                self.instance.hide()

    def start_data_fetch(self):
        request_key = self.oldCanal
        if getattr(self, "current_request_key", None) == request_key:
            if self.current_request and self.current_request.is_alive():
                return
        self.current_request_key = request_key

        event_name = self.canal[2] or ""
        short_desc = self.canal[4] or ""
        ext_desc = self.canal[3] or ""
        year = self.extract_year(event_name, short_desc, ext_desc)

        self.current_request = Thread(target=self.fetch_data, args=(
            request_key, event_name, short_desc, ext_desc, year))
        self.current_request.daemon = True
        self.current_request.start()

    def _start_json_retry(self):
        if self._json_timer.isActive():
            self._json_timer.stop()
        self._json_timer.start(100, True)

    def _retry_json_read(self):
        try:
            if exists(self.current_json) and getsize(self.current_json) > 0:
                with open(self.current_json, "r") as f:
                    data = json_load(f)
                self.process_data(
                    data, request_key=self.current_key, event_name=self.current_key)
                return

            self.retry_count += 1
            if self.retry_count < self.max_retries:
                self._json_timer.start(self.retry_interval_ms, True)
            else:
                if self.instance:
                    self.instance.hide()

        except Exception as e:
            safe_log("AglareParental EMC retry error: {}".format(str(e)), "ERROR")
            if self.instance:
                self.instance.hide()

    def _extract_rating(self, data):
        # 1) Try standard flat JSON normalized fields (e.g. from OMDb or EMC fetcher)
        for key in ("Rated", "rated", "certification", "Certification"):
            value = str(data.get(key, "") or "").strip().upper()
            if value:
                return value

        is_tmdb = 'title' in data or 'name' in data
        if is_tmdb:
            # 2) Try TMDB movie release_dates nested arrays
            if 'release_dates' in data:
                release_dates = (
                    ((data.get("release_dates") or {}).get("results")) or [])
                for entry in release_dates:
                    if entry.get('iso_3166_1') == 'US':
                        for rd in entry.get('release_dates', []):
                            cert = str(rd.get('certification')
                                       or '').strip().upper()
                            if cert:
                                return cert
            # 3) Try TMDB tv content_ratings nested arrays
            elif 'content_ratings' in data:
                content_ratings = (
                    ((data.get("content_ratings") or {}).get("results")) or [])
                for entry in content_ratings:
                    if entry.get('iso_3166_1') == 'US':
                        cert = str(entry.get('rating') or '').strip().upper()
                        if cert:
                            return cert
        return ""

    def fetch_data(self, request_key, event_name, short_desc, ext_desc, year):
        if cfg.info_parental_mode.value is False or cfg.info_parental_mode.value == "off":
            return

        if self.current_request_key != request_key:
            return

        with self.lock:
            try:
                new_data = None

                clean_title = self.get_search_title(
                    event_name.replace('\xc2\x86', '').replace('\xc2\x87', ''),
                    short_desc,
                    ext_desc
                )

                skip_title, skip_word = should_skip_title(clean_title)
                if skip_title:
                    safe_log("AglareParental skipping title: original='{}' | final_search_title='{}' | matched_exclusion='{}'".format(
                        event_name, clean_title, skip_word
                    ), "INFO")
                    if self.current_request_key == request_key and self.instance:
                        self.instance.hide()
                    return

                info_json_file = join(
                    self.storage_path, "{}.json".format(clean_title))
                parent_json_file = join(
                    self.storage_path, "{} parental.json".format(clean_title))

                data = None

                if exists(info_json_file) and getsize(info_json_file) > 0:
                    with open(info_json_file, "r") as f:
                        data = json_load(f)
                    rated = self._extract_rating(data)
                    if rated:
                        safe_log("AglareParental loaded cached main json | file='{}' | rated='{}'".format(
                            info_json_file, rated), "INFO")
                        self.process_data(data, request_key,
                                          event_name, short_desc, ext_desc)
                        return

                if exists(parent_json_file) and getsize(parent_json_file) > 0:
                    with open(parent_json_file, "r") as f:
                        data_parent = json_load(f)
                    rated = self._extract_rating(data_parent)
                    if rated:
                        safe_log("AglareParental loaded cached parental json | file='{}' | rated='{}'".format(
                            parent_json_file, rated), "INFO")
                        self.process_data(
                            data_parent, request_key, event_name, short_desc, ext_desc)
                        return

                if self.current_request_key != request_key:
                    return

                p_mode = cfg.info_parental_mode.value

                if p_mode is True or p_mode == "tmdb" or (p_mode == "auto" and api_key_manager.get_api_key('tmdb')):
                    new_data = self.fetch_tmdb_parental(
                        clean_title, year, event_name, short_desc, ext_desc)

                if self.current_request_key != request_key:
                    return

                if new_data:
                    with open(parent_json_file, "w") as f:
                        json_dump(new_data, f, indent=2)
                    safe_log("AglareParental saved parental json | file='{}'".format(
                        parent_json_file), "INFO")
                    self.process_data(new_data, request_key,
                                      event_name, short_desc, ext_desc)
                else:
                    if data:
                        self.process_data(data, request_key,
                                          event_name, short_desc, ext_desc)
                    elif self.instance:
                        self.instance.hide()

            except Exception as e:
                safe_log("AglareParental Data fetch error: {}".format(
                    str(e)), "ERROR")
                if self.current_request_key == request_key and self.instance:
                    self.instance.hide()

    def fetch_tmdb_parental(self, title, year, event_name, short_desc, ext_desc):
        try:
            api_key = api_key_manager.get_api_key('tmdb')
            if not api_key:
                return None

            search_kind = "multi"
            desc = "{} {} {}".format(event_name, short_desc, ext_desc).lower()
            title_lower = str(event_name or "").lower().strip()

            tv_patterns = [
                r'\bseason\s*\d+\b', r'\bs\d+\s*e\d+\b', r'\bepisode\s*\d+\b',
                r'\bepisodio\s*\d+\b', r'\bstagione\s*\d+\b', r'\bep\.?\s*\d+\b',
                r'\bج\s*\d+\b', r'\bح\s*\d+\b', r'\bجزء\s*\d+\b',
                r'\bحلقة\s*\d+\b', r'\bالموسم\s*\d+\b', r'\bالحلقة\s*\d+\b',
                r'\bodc\.?\s*\d+\b', r'\bodcinek\s*\d+\b'
            ]
            movie_patterns = [
                r'\bfilm\b', r'\bmovie\b', r'\bpel[íi]cula\b', r'\bcinema\b',
                r'\bcin[eé]ma\b', r'\bфильм\b', r'\bkino\b', r'\bfilma\b'
            ]

            if compile(r'\s+-\s*\d{1,4}$').search(title_lower):
                search_kind = "tv"
            elif compile(r'\b\d{1,2}\s*-\s*\d{1,4}$').search(title_lower):
                search_kind = "tv"
            elif compile(r'\b\d{1,2}x\d{1,4}$').search(title_lower):
                search_kind = "tv"
            else:
                for pattern in tv_patterns:
                    if compile(pattern, IGNORECASE).search(desc):
                        search_kind = "tv"
                        break
                if search_kind == "multi":
                    for pattern in movie_patterns:
                        if compile(pattern, IGNORECASE).search(desc):
                            search_kind = "movie"
                            break

            search_url = (
                "https://api.themoviedb.org/3/search/{}?api_key={}&language={}&query={}".format(
                    search_kind, api_key, lng, quoteEventName(title)
                ) + ("&year={}".format(year) if year and search_kind != "tv" else "")
            )
            safe_log("AglareParental TMDB search link | url={}".format(
                search_url), "INFO")
            with urlopen(search_url) as response:
                search_data = json_load(response)

            results = search_data.get("results", [])
            if not results:
                safe_log("AglareParental no TMDB results for parental", "WARNING")
                return None

            result = results[0]
            media_type = result.get("media_type", "")
            if not media_type:
                media_type = "tv" if search_kind == "tv" else "movie"
            if media_type not in ("movie", "tv"):
                media_type = "movie"

            content_id = result["id"]
            rated = ""

            if media_type == "movie":
                details_url = "https://api.themoviedb.org/3/movie/{}?api_key={}&language={}".format(
                    content_id, api_key, lng)
                cert_url = "https://api.themoviedb.org/3/movie/{}/release_dates?api_key={}".format(
                    content_id, api_key)
                with urlopen(details_url) as response:
                    details = json_load(response)
                with urlopen(cert_url) as response:
                    cert_data = json_load(response)
                for entry in cert_data.get("results", []):
                    if entry.get("iso_3166_1") == "US":
                        for rd in entry.get("release_dates", []):
                            cert = (rd.get("certification") or "").strip()
                            if cert:
                                rated = cert
                                break
                        if rated:
                            break
                details["Rated"] = rated
                details["media_type"] = "movie"
                return details

            else:
                details_url = "https://api.themoviedb.org/3/tv/{}?api_key={}&language={}".format(
                    content_id, api_key, lng)
                cert_url = "https://api.themoviedb.org/3/tv/{}/content_ratings?api_key={}".format(
                    content_id, api_key)
                with urlopen(details_url) as response:
                    details = json_load(response)
                with urlopen(cert_url) as response:
                    cert_data = json_load(response)
                for entry in cert_data.get("results", []):
                    if entry.get("iso_3166_1") == "US":
                        cert = (entry.get("rating") or "").strip()
                        if cert:
                            rated = cert
                            break
                details["Rated"] = rated
                details["media_type"] = "tv"
                return details

        except Exception as e:
            safe_log("AglareParental TMDB API error: {}".format(str(e)), "ERROR")
            return None

    def process_data(self, data, request_key=None, event_name="", short_desc="", ext_desc=""):
        try:
            if not self.is_emc and self.current_request_key != request_key:
                return

            rated = self._extract_rating(data)

            if not self.is_emc:
                safe_log("AglareParental extracted | title='{}' | rated='{}'".format(
                    self.get_search_title(
                        event_name, short_desc, ext_desc), rated
                ), "INFO")

            if not rated:
                rating_code = "NA"
            else:
                rating_code = RATING_MAP.get(rated, "NA")

            icon_file = "FSK_" + rating_code + ".png"

            # 1) Try Skin directory first
            self.icon_path = join(SKIN_PARENTAL_ICON_PATH, icon_file)

            if not exists(self.icon_path):
                # 2) Fallback to Plugin directory
                self.icon_path = join(PLUGIN_PARENTAL_ICON_PATH, icon_file)
                if not exists(self.icon_path):
                    safe_log("AglareParental Rated icon not found for: {}, using default NA".format(
                        rated), "DEBUG")
                    self.icon_path = join(
                        PLUGIN_PARENTAL_ICON_PATH, "FSK_NA.png")

            self.update_icon(self.icon_path, request_key)

        except Exception as e:
            safe_log(
                "AglareParental Error processing data for event: " + str(e), "ERROR")
            self.icon_path = join(PLUGIN_PARENTAL_ICON_PATH, "FSK_NA.png")
            self.update_icon(self.icon_path, request_key)

    def update_icon(self, icon, request_key=None):
        if not self.is_emc and self.current_request_key != request_key:
            return
        if self.instance and exists(icon):
            self.instance.setPixmap(loadPNG(icon))
            self.instance.show()
        elif self.instance:
            self.instance.hide()

    def extract_year(self, event_name, short_desc, ext_desc):
        try:
            desc = "{}\n{}\n{}".format(event_name, short_desc, ext_desc)
            years = findall(r'\b\d{4}\b', desc)
            if years:
                valid_years = [int(y) for y in years if 1900 <= int(y) <= 2100]
                if valid_years:
                    return str(max(valid_years))
            return None
        except Exception:
            return None
