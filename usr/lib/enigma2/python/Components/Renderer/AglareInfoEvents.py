#!/usr/bin/python
# -*- coding: utf-8 -*-
###################################
# # __author__ = "Lululla"      # #
# # __copyright__ = "AGP Team"  # #
# # __modified_by__ = "MNASR"   # #
###################################
from __future__ import absolute_import, print_function
from json import load as json_load, dump as json_dump
from threading import Lock, Thread
from os import makedirs
from os.path import exists, join, getsize
from re import findall, sub, compile, IGNORECASE
from datetime import datetime
import time
import urllib3
import gettext
import logging

from requests import codes

from Components.config import config
from Components.Renderer.Renderer import Renderer
from Components.VariableText import VariableText
from enigma import eLabel, eEPGCache, eTimer, eServiceCenter  # type: ignore
from Components.Sources.Event import Event
from Components.Sources.EventInfo import EventInfo
from Components.Sources.CurrentService import CurrentService
from Components.Sources.ServiceEvent import ServiceEvent
import NavigationInstance
from ServiceReference import ServiceReference

from Plugins.Extensions.Aglare.api_config import cfg
from Plugins.Extensions.Aglare.api_config import ApiKeyManager
from .Aglare_Utils import IMOVIE_FOLDER
from .Aglare_lib import build_search_title, clean_search_title, smart_capitalize_title, should_skip_title, split_title_and_year
from .Aglare_Requests import request_agent
from .AglareEMCBase import EMC_ROOT, EMC_INFO_FOLDER, ensure_emc_dirs, build_emc_search_title, extract_emc_year, is_emc_episode, is_video_file

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
logging.getLogger("urllib3").setLevel(logging.WARNING)
logging.getLogger("requests").setLevel(logging.WARNING)

if not IMOVIE_FOLDER.endswith("/"):
    IMOVIE_FOLDER += "/"

# =========================================================
# CONFIGURABLE DEBUG FLAG
# Set to True to enable logging. Log file: /tmp/aglarelog/AglareInfoEvents.log
# =========================================================
DEBUG = True


def safe_log(msg, level="INFO"):
    if DEBUG or level in ["ERROR", "WARNING"]:
        try:
            log_dir = "/tmp/aglarelog"
            if not exists(log_dir):
                makedirs(log_dir)
            with open(join(log_dir, "AglareInfoEvents.log"), "a") as f:
                f.write("{} [{}] {}\n".format(datetime.now().strftime(
                    "%Y-%m-%d %H:%M:%S"), level.upper(), msg))
        except Exception:
            pass


api_key_manager = ApiKeyManager()
epgcache = eEPGCache.getInstance()
api_lock = Lock()
_ = gettext.gettext

try:
    lng = config.osd.language.value[:-3]
except BaseException:
    lng = 'en'


class AglareInfoEvents(Renderer, VariableText):
    GUI_WIDGET = eLabel

    def __init__(self):
        Renderer.__init__(self)
        VariableText.__init__(self)
        self.current_request = None
        self.current_request_key = None
        self.last_event = None
        self.last_prefetch_key = None
        self.lock = Lock()
        self.text = ""
        self.nxts = 0
        self.prime = False
        self.canal = [None] * 6
        self.oldCanal = None
        self.display_type = "full"
        self.is_emc = False

        self.adsl = True

        self.storage_path = IMOVIE_FOLDER
        self.timer = eTimer()
        try:
            self.timer_conn = self.timer.timeout.connect(self.delayed_update)
        except AttributeError:
            self.timer.callback.append(self.delayed_update)
        safe_log("AglareInfoEvents Renderer initialized", "INFO")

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

        # Pass 2: Process attributes
        for attrib, value in self.skinAttributes:
            if attrib == "emc":
                continue
            elif attrib == 'nexts':
                try:
                    self.nxts = int(value)
                except Exception:
                    self.nxts = 0
            elif attrib == 'path':
                self.storage_path = str(value)
                if not exists(self.storage_path):
                    makedirs(self.storage_path, exist_ok=True)
            elif attrib == 'display':
                self.display_type = value
                if value.lower().startswith("prime"):
                    self.prime = True
            else:
                attribs.append((attrib, value))

        self.skinAttributes = attribs
        return Renderer.applySkin(self, desktop, screen)

    def detect_expected_media_type(self):
        try:
            original_title = str(self.canal[2] if self.canal and len(
                self.canal) > 2 else "").strip().lower()

            if compile(r'\s+-\s*\d{1,4}$').search(original_title):
                return "tv"
            if compile(r'\b\d{1,2}\s*-\s*\d{1,4}$').search(original_title):
                return "tv"
            if compile(r'\b\d{1,2}x\d{1,4}$').search(original_title):
                return "tv"

            desc = "{} {} {}".format(
                self.canal[2] if self.canal and len(self.canal) > 2 else "",
                self.canal[4] if self.canal and len(self.canal) > 4 else "",
                self.canal[3] if self.canal and len(self.canal) > 3 else ""
            ).lower()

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

            for pattern in tv_patterns:
                if compile(pattern, IGNORECASE).search(desc):
                    return "tv"
            for pattern in movie_patterns:
                if compile(pattern, IGNORECASE).search(desc):
                    return "movie"

            return None
        except Exception:
            return None

    def get_search_title(self, title, shortdesc="", fulldesc=""):
        try:
            result = build_search_title(
                title or "", shortdesc or "", fulldesc or "")
            return smart_capitalize_title(result)
        except Exception:
            return smart_capitalize_title(clean_search_title(title or ""))

    def _clear_display(self):
        self.text = ""
        try:
            if hasattr(self, 'timer') and self.timer and self.timer.isActive():
                self.timer.stop()
        except Exception:
            pass
        try:
            if getattr(self, "instance", None):
                self.instance.hide()
        except Exception:
            pass

    def delayed_update(self):
        try:
            if getattr(self, "instance", None):
                self.instance.setText(self.text)
                if self.text:
                    self.instance.show()
                else:
                    self.instance.hide()
        except Exception:
            pass

    def changed(self, what):
        if what is None or not self.adsl:
            self._clear_display()
            return

        if what[0] == self.CHANGED_CLEAR:
            self.oldCanal = None
            self.current_request_key = None
            self.last_prefetch_key = None
            self._clear_display()
            return self.text

        if self.is_emc:
            if not cfg.xemc_info.value:
                self._clear_display()
                return
            self._handle_emc_changed()
        else:
            if cfg.info_display_mode.value == "off" or not cfg.info_display_mode.value:
                self._clear_display()
                return
            self._handle_live_changed()

    def _handle_emc_changed(self):
        try:
            source = self.source
            service_ref = None
            movie_path = None
            service_handler = eServiceCenter.getInstance()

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
                self._clear_display()
                return

            if movie_path == self.oldCanal:
                return

            self.oldCanal = movie_path
            self._clear_display()
            self.start_data_fetch(movie_path=movie_path)

        except Exception as e:
            safe_log("AglareInfoEvents EMC changed error: {}".format(
                str(e)), "ERROR")
            self._clear_display()

    def _handle_live_changed(self):
        source, service = self.source, None
        try:
            if type(source) is ServiceEvent:
                service = source.getCurrentService()
            elif type(source) is CurrentService:
                service = source.getCurrentServiceRef()
            elif type(source) is EventInfo:
                service = NavigationInstance.instance.getCurrentlyPlayingServiceReference()
            elif type(source) is Event:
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
                events = epgcache.lookupEvent(
                    ['IBDCTESX', (service_str, -1, -1, 1440)])

                if not events:
                    self.oldCanal = None
                    self._clear_display()
                    return

                events = sorted(
                    events, key=lambda x: x[1] if x[1] is not None else 0)

                target_idx = self.nxts
                if self.prime:
                    now = time.time()
                    t = time.localtime(now)
                    prime_ts = time.mktime(
                        (t.tm_year, t.tm_mon, t.tm_mday, 20, 30, 0, t.tm_wday, t.tm_yday, t.tm_isdst))

                    if now > prime_ts + (4 * 3600):
                        prime_ts += 86400

                    found_idx = -1
                    for idx, evt in enumerate(events):
                        if evt[1] is not None and evt[1] >= prime_ts:
                            found_idx = idx
                            break
                    if found_idx == -1:
                        found_idx = len(events) - 1

                    display = getattr(self, "display_type", "").strip().lower()
                    num_str = display.replace("prime", "").strip()
                    offset = int(num_str) if num_str.isdigit() else 0

                    target_idx = found_idx + offset + self.nxts

                if len(events) <= target_idx:
                    self.oldCanal = None
                    self._clear_display()
                    return

                service_name = ServiceReference(service).getServiceName().replace(
                    '\xc2\x86', '').replace('\xc2\x87', '')

                self.canal = [None] * 6
                self.canal[0] = service_name
                self.canal[1] = events[target_idx][1]
                self.canal[2] = events[target_idx][4]
                self.canal[3] = events[target_idx][5]
                self.canal[4] = events[target_idx][6]
                self.canal[5] = self.canal[2]

            if not self.canal[5]:
                self.oldCanal = None
                self._clear_display()
                return

            curCanal = "%s-%s-%s" % (self.nxts, self.canal[1], self.canal[2])
            if curCanal == self.oldCanal:
                return

            self.oldCanal = curCanal
            self.evnt = self.canal[2]
            self._clear_display()
            self.start_data_fetch()

        except Exception as e:
            safe_log("AglareInfoEvents live changed error: {}".format(
                str(e)), "ERROR")
            self._clear_display()

    def start_data_fetch(self, movie_path=None):
        if self.is_emc:
            request_key = movie_path
        else:
            request_key = "%s-%s-%s" % (
                self.nxts,
                self.canal[1] if self.canal and len(self.canal) > 1 else "",
                self.canal[2] if self.canal and len(
                    self.canal) > 2 else getattr(self, "evnt", "")
            )

        if getattr(self, "current_request_key", None) == request_key:
            if self.current_request and self.current_request.is_alive():
                return

        self.current_request_key = request_key
        self.current_request = Thread(
            target=self.fetch_event_data, args=(request_key, movie_path))
        self.current_request.daemon = True
        self.current_request.start()

    def fetch_event_data(self, request_key=None, movie_path=None):
        with self.lock:
            try:
                if request_key is not None and request_key != self.current_request_key:
                    return

                data = None

                if self.is_emc:
                    clean_title = build_emc_search_title(movie_path)
                    year = extract_emc_year(movie_path)
                    srch_type = "tv" if is_emc_episode(movie_path) else "multi"
                else:
                    clean_title = self.get_search_title(
                        self.canal[5], self.canal[4], self.canal[3])
                    year = self.extract_year_from_canal()
                    srch_type = self.detect_expected_media_type() or "multi"

                    skip_title, skip_word = should_skip_title(self.canal[5])
                    if skip_title:
                        safe_log("AglareInfoEvents skipping title: original='{}' | final_search_title='{}' | matched_exclusion='{}'".format(
                            getattr(self, "evnt", self.canal[2]), clean_title, skip_word), "DEBUG")
                        self.current_request_key = None
                        self._clear_display()
                        return

                if not hasattr(self, "storage_path"):
                    return
                storage_path = getattr(self, "storage_path", IMOVIE_FOLDER)

                json_file = join(storage_path, "{}.json".format(clean_title))

                if exists(json_file) and getsize(json_file) > 0:
                    with open(json_file, "r") as f:
                        data = json_load(f)
                    safe_log("AglareInfoEvents loaded cached json | file='{}' | title='{}'".format(
                        json_file, clean_title), "INFO")
                else:
                    api_key = api_key_manager.get_api_key('tmdb')
                    if not api_key:
                        self.current_request_key = None
                        self._clear_display()
                        return

                    data = self.fetch_tmdb_data(
                        clean_title, year, srch_type, api_key)
                    if data:
                        with open(json_file, "w") as f:
                            json_dump(data, f, indent=2)
                        safe_log("AglareInfoEvents saved json | file='{}' | title='{}'".format(
                            json_file, clean_title), "INFO")

                if request_key is not None and request_key != self.current_request_key:
                    return

                if data:
                    self.process_data(data, request_key=request_key)
                else:
                    safe_log("AglareInfoEvents no data found | title='{}'".format(
                        clean_title), "INFO")
                    self.current_request_key = None
                    self._clear_display()

                if not self.is_emc and self.nxts == 0:
                    self.prefetch_next_event_json()

            except Exception as e:
                safe_log("AglareInfoEvents Data fetch error: {}".format(
                    str(e)), "ERROR")
                self.current_request_key = None
                self._clear_display()

    def extract_year_from_canal(self):
        try:
            desc = "{}\n{}\n{}".format(
                self.canal[2] if self.canal and len(self.canal) > 2 else "",
                self.canal[4] if self.canal and len(self.canal) > 4 else "",
                self.canal[3] if self.canal and len(self.canal) > 3 else ""
            )
            years = findall(r'\b(?:19|20)\d{2}\b', desc)
            if years:
                valid_years = [int(y) for y in years if 1900 <= int(y) <= 2100]
                if valid_years:
                    return str(max(valid_years))
            return None
        except Exception:
            return None

    def prefetch_next_event_json(self):
        try:
            service = NavigationInstance.instance.getCurrentlyPlayingServiceReference()
            if service is None:
                return

            service_str = service.toString()
            events = epgcache.lookupEvent(
                ['IBDCTESX', (service_str, 1, -1, -1)])
            if not events or len(events) == 0:
                return

            next_title_raw = events[0][4]
            if not next_title_raw:
                return

            clean_title = self.get_search_title(
                next_title_raw, events[0][6], events[0][5])
            skip_title, skip_word = should_skip_title(self.canal[5])
            if skip_title:
                return

            if not hasattr(self, "storage_path"):
                return
            storage_path = getattr(self, "storage_path", IMOVIE_FOLDER)
            json_file = join(storage_path, "{}.json".format(clean_title))

            if exists(json_file) and getsize(json_file) > 0:
                return

            desc = "{}\n{}\n{}".format(
                events[0][4], events[0][6], events[0][5])
            years = findall(r'\b(?:19|20)\d{2}\b', desc)
            year = None
            if years:
                valid_years = [int(y) for y in years if 1900 <= int(y) <= 2100]
                if valid_years:
                    year = str(max(valid_years))

            prefetch_key = "{}::{}".format(
                self.canal[2] if self.canal and len(self.canal) > 2 else "", clean_title)
            if prefetch_key == self.last_prefetch_key:
                return
            self.last_prefetch_key = prefetch_key

            api_key = api_key_manager.get_api_key('tmdb')
            if not api_key:
                return

            data = self.fetch_tmdb_data(clean_title, year, "multi", api_key)
            if data:
                with open(json_file, "w") as f:
                    json_dump(data, f, indent=2)

        except Exception as e:
            safe_log("AglareInfoEvents prefetch NEXT error: {}".format(
                str(e)), "ERROR")

    def _normalize_match_title(self, value):
        value = str(value or "").lower().strip()
        value = value.replace("&", " and ")
        value = sub(r"[^a-z0-9\u0600-\u06FF]+", " ", value)
        value = sub(r"\s+", " ", value).strip()
        return value

    def _contains_arabic(self, value):
        try:
            return bool(compile(r'[\u0600-\u06FF]').search(str(value or "")))
        except Exception:
            return False

    def _get_tmdb_search_language(self, title):
        try:
            if self._contains_arabic(title):
                return "ar"
            return lng if lng else "en"
        except Exception:
            return "en"

    def _select_best_tmdb_result(self, results, title_safe, srch, year=None):
        target = self._normalize_match_title(title_safe)
        candidates = []

        for each in results:
            title = each.get('name', each.get('title', ''))
            original_title = each.get(
                'original_name', each.get('original_title', ''))
            media_type = str(each.get('media_type', '')).lower()

            if not media_type:
                if srch == "tv":
                    media_type = "serie"
                elif srch == "movie":
                    media_type = "movie"
            if media_type == "tv":
                media_type = "serie"

            if media_type not in ['movie', 'serie']:
                continue

            title_n = self._normalize_match_title(title)
            orig_n = self._normalize_match_title(original_title)
            result_year = each.get(
                'release_date', each.get('first_air_date', ''))[:4]

            score = 0

            if title_n == target:
                score += 500
            if orig_n == target:
                score += 500
            if target and target in title_n:
                score += 120
            if target and target in orig_n:
                score += 120
            if title_n and title_n in target:
                score += 80
            if orig_n and orig_n in target:
                score += 80

            if srch == 'movie' and media_type == 'movie':
                score += 200
            elif srch in ('tv', 'serie') and media_type == 'serie':
                score += 200
            elif srch == 'multi':
                if media_type == 'movie':
                    score += 20
                elif media_type == 'serie':
                    score += 20

            if year:
                if result_year:
                    if str(year) == str(result_year):
                        score += 600
                    else:
                        score -= 500
                else:
                    score -= 150

            try:
                popularity = float(each.get('popularity', 0))
                vote_count = int(each.get('vote_count', 0))
                score += min(popularity, 50)
                score += min(vote_count / 20.0, 120)
            except Exception:
                popularity = 0

            candidates.append((each, score, popularity, result_year))

        if not candidates:
            return None, -1

        if year:
            exact_year = [(each, score, pop, ry) for each, score,
                          pop, ry in candidates if str(ry) == str(year)]
            if exact_year:
                exact_year.sort(key=lambda x: (x[1], x[2]), reverse=True)
                if exact_year[0][1] >= 0:
                    return exact_year[0][0], exact_year[0][1]

        candidates.sort(key=lambda x: (x[1], x[2]), reverse=True)
        if candidates[0][1] >= 0:
            return candidates[0][0], candidates[0][1]

        return None, -1

    def fetch_tmdb_data(self, title, year, srch_type, api_key):
        try:
            def _strip_year_for_search(t):
                t = str(t).strip()
                t = sub(r"\s*[\(\[]\s*(?:19|20)\d{2}\s*[\)\]]\s*", " ", t)
                t = sub(r"(?<!^)\s+(?:19|20)\d{2}\s*$", "", t)
                return sub(r"\s+", " ", t).strip()

            clean_input_title = title.replace(
                "+", " ").replace('–', '').strip()
            forced_year = ""
            split_title = clean_input_title
            try:
                split_title, forced_year = split_title_and_year(
                    clean_input_title)
            except Exception:
                pass

            local_title_safe = _strip_year_for_search(split_title)
            if not local_title_safe:
                return None

            if forced_year and not year:
                year = forced_year

            search_language = self._get_tmdb_search_language(local_title_safe)

            url = f"https://api.themoviedb.org/3/search/{srch_type}"
            params = {
                "api_key": api_key,
                "language": search_language,
                "query": local_title_safe
            }

            if year:
                if srch_type in ("movie", "multi"):
                    params["year"] = year
                elif srch_type == "tv":
                    params["first_air_date_year"] = year

            safe_log("AglareInfoEvents TMDB search link | url={} | params={}".format(
                url, params), "INFO")

            response = request_agent.smart_request(
                url, params=params, verify=False)
            search_data = response.json()
            result, score = self._select_best_tmdb_result(
                search_data.get("results", []), local_title_safe, srch_type, year)

            if (not result or score < 0) and ("year" in params or "first_air_date_year" in params):
                if "year" in params:
                    del params["year"]
                if "first_air_date_year" in params:
                    del params["first_air_date_year"]
                fallback_response = request_agent.smart_request(
                    url, params=params, verify=False)
                if fallback_response.status_code == codes.ok:
                    fallback_data = fallback_response.json()
                    result, score = self._select_best_tmdb_result(
                        fallback_data.get("results", []), local_title_safe, srch_type, "")

            if not result or score < 0:
                safe_log(
                    "AglareInfoEvents No valid TMDB result after ranking", "WARNING")
                return None

            content_type = result.get(
                "media_type", srch_type if srch_type != "multi" else "movie")
            if content_type == "tv":
                content_type = "tv"
            content_id = result["id"]

            details_url = f"https://api.themoviedb.org/3/{content_type}/{content_id}"
            details_params = {
                "api_key": api_key,
                "language": lng,
                "append_to_response": "credits,release_dates,content_ratings"
            }

            safe_log("AglareInfoEvents TMDB details link | url={}".format(
                details_url), "INFO")

            details_response = request_agent.smart_request(
                details_url, params=details_params, verify=False)
            final_data = details_response.json()
            final_data["media_type"] = content_type
            return final_data

        except Exception as e:
            safe_log("AglareInfoEvents TMDB API error: {}".format(str(e)), "ERROR")
            return None

    def _extract_rating(self, data):
        if not data:
            return ""

        rated = str(data.get("Rated", "")).replace("N/A", "").strip()
        if rated:
            return rated

        is_tmdb = 'title' in data or 'name' in data
        if is_tmdb:
            if 'release_dates' in data:
                for entry in data.get('release_dates', {}).get('results', []):
                    if entry.get('iso_3166_1') == 'US':
                        for rd in entry.get('release_dates', []):
                            cert = (rd.get('certification') or '').strip()
                            if cert:
                                return cert
            elif 'content_ratings' in data:
                for entry in data.get('content_ratings', {}).get('results', []):
                    if entry.get('iso_3166_1') == 'US':
                        cert = (entry.get('rating') or '').strip()
                        if cert:
                            return cert
        return ""

    def get_parental_color(self, rating):
        r = str(rating).upper().strip()
        if r in ('R', 'NC-17', 'TV-MA', '18', 'PEGI-18'):
            return "\\c00FF0000"
        elif r in ('PG-13', 'TV-14', '16', 'PEGI-16'):
            return "\\c00FF8C00"
        elif r in ('PG', 'TV-PG', '12', 'PEGI-12'):
            return "\\c00FFD700"
        elif r in ('G', 'TV-G', 'TV-Y', 'TV-Y7', '0', '6'):
            return "\\c0032CD32"
        return "\\c00AAAAAA"

    def process_data(self, data, request_key=None):
        try:
            if request_key is not None and request_key != self.current_request_key:
                return

            is_tmdb = 'title' in data or 'name' in data
            raw_title = data.get('title') or data.get(
                'name') if is_tmdb else data.get('Title')
            raw_title = str(raw_title) if raw_title else ""

            raw_year = ""
            if is_tmdb:
                release = data.get('release_date') or data.get(
                    'first_air_date')
                if release:
                    raw_year = release.split('-')[0]
            else:
                raw_year = str(data.get('Year', ''))

            raw_rating = ""
            if is_tmdb and data.get('vote_average'):
                try:
                    raw_rating = "{:.1f}".format(float(data['vote_average']))
                except Exception:
                    raw_rating = str(data['vote_average'])
            elif not is_tmdb and data.get('imdbRating') and data.get('imdbRating') != "N/A":
                raw_rating = str(data['imdbRating'])

            raw_genre = ""
            if is_tmdb and data.get('genres'):
                raw_genre = ", ".join([g['name'] for g in data['genres']])
            elif not is_tmdb:
                raw_genre = str(data.get('Genre', '')).replace("N/A", "")

            raw_director, raw_writer, raw_cast_list = "", "", []
            if is_tmdb and data.get('credits'):
                crew, cast = data['credits'].get(
                    'crew', []), data['credits'].get('cast', [])
                directors = [m['name']
                             for m in crew if m.get('job') == 'Director']
                writers = [m['name']
                           for m in crew if m.get('department') == 'Writing']
                if directors:
                    raw_director = ", ".join(directors)
                if writers:
                    raw_writer = ", ".join(writers)
                if cast:
                    raw_cast_list = [m['name'] for m in cast]
            elif not is_tmdb:
                raw_director = str(data.get('Director', '')).replace("N/A", "")
                raw_writer = str(data.get('Writer', '')).replace("N/A", "")
                actors_str = str(data.get('Actors', '')).replace("N/A", "")
                if actors_str:
                    raw_cast_list = [a.strip() for a in actors_str.split(',')]

            raw_country = ""
            if is_tmdb and data.get('production_countries'):
                raw_country = ", ".join([c['name']
                                        for c in data['production_countries']])
            elif not is_tmdb:
                raw_country = str(data.get('Country', '')).replace("N/A", "")

            rt_val = data.get('runtime') or data.get('Runtime')
            raw_runtime = str(rt_val).replace("N/A", "") if rt_val else ""
            raw_plot = str(data.get('overview') or data.get(
                'Plot') or "").replace("N/A", "")

            raw_release_date, raw_budget, raw_revenue, raw_tagline, raw_companies = "", "0", "0", "", ""
            if is_tmdb:
                raw_release_date = str(data.get('release_date') or data.get(
                    'first_air_date') or "").strip()
                raw_tagline = str(data.get('tagline', '')
                                  ).replace("N/A", "").strip()
                raw_budget = str(data.get('budget', 0) or "0")
                raw_revenue = str(data.get('revenue', 0) or "0")
                comps = data.get('production_companies', [])
                if comps:
                    raw_companies = ", ".join([c['name'] for c in comps[:2]])

            rt_min = 0
            if raw_runtime:
                nums = findall(r'\d+', raw_runtime)
                if nums:
                    rt_min = int(nums[0])
            formatted_runtime = "{rt}min".format(
                rt=rt_min) if rt_min > 0 else "N/A"

            start_str, end_str = "", ""
            begin_time = self.canal[1] if hasattr(
                self, "canal") and self.canal and len(self.canal) > 1 else None
            if begin_time:
                try:
                    start_tm = time.localtime(begin_time)
                    start_str = time.strftime("%H:%M", start_tm)
                    if rt_min > 0:
                        end_str = time.strftime(
                            "%H:%M", time.localtime(begin_time + (rt_min * 60)))
                except Exception:
                    pass

            raw_parental = self._extract_rating(data)
            if not raw_parental and not self.is_emc:
                clean_title = self.get_search_title(
                    self.canal[5], self.canal[4], self.canal[3])
                if hasattr(self, "storage_path"):
                    storage_path = getattr(self, "storage_path", IMOVIE_FOLDER)
                    parent_json_file = join(
                        storage_path, "{} parental.json".format(clean_title))
                    if exists(parent_json_file) and getsize(parent_json_file) > 0:
                        try:
                            with open(parent_json_file, "r") as f:
                                raw_parental = self._extract_rating(
                                    json_load(f))
                        except Exception:
                            pass

            raw_parental = str(raw_parental).upper().strip()

            display = str(getattr(self, "display_type", "full")
                          ).strip().lower()
            new_text = ""

            if display == "full":
                info_lines = []
                if raw_title:
                    info_lines.append("{}: {}".format(_('Title'), raw_title))
                if raw_year:
                    info_lines.append("{}: {}".format(_('Year'), raw_year))
                if raw_rating:
                    info_lines.append(
                        "{}: {}/10".format(_('Rating'), raw_rating))
                if raw_parental:
                    info_lines.append("{}: {}".format(
                        _('Rated'), raw_parental))
                if raw_genre:
                    info_lines.append("{}: {}".format(_('Genre'), raw_genre))
                if raw_director:
                    info_lines.append("{}: {}".format(
                        _('Director'), raw_director))
                if raw_writer:
                    info_lines.append("{}: {}".format(_('Writer'), raw_writer))
                if raw_cast_list:
                    info_lines.append("{}: {}".format(
                        _('Cast'), ", ".join(raw_cast_list[:8])))
                if raw_country:
                    info_lines.append("{}: {}".format(
                        _('Country'), raw_country))
                if raw_runtime:
                    info_lines.append("{}: {}".format(
                        _('Runtime'), raw_runtime))
                if raw_plot:
                    short_plot = raw_plot[:157].rsplit(
                        ' ', 1)[0] + "..." if len(raw_plot) > 160 else raw_plot
                    info_lines.append("\n{}: {}".format(_('Plot'), short_plot))
                new_text = "\n".join(
                    line for line in info_lines if line).strip()

            elif display == "short":
                info_lines = []
                if raw_title and raw_year:
                    info_lines.append("{} ({})".format(raw_title, raw_year))
                elif raw_title:
                    info_lines.append(raw_title)
                if raw_genre:
                    info_lines.append(raw_genre.replace(", ", " • "))
                line3 = []
                if raw_rating:
                    line3.append(u"★ {}/10".format(raw_rating))
                if raw_parental:
                    line3.append(raw_parental)
                if raw_runtime:
                    nums = findall(r'\d+', raw_runtime)
                    if nums:
                        mins = int(nums[0])
                        h, m = mins // 60, mins % 60
                        line3.append("{} h {} min".format(h, m)
                                     if h > 0 else "{} min".format(m))
                    else:
                        line3.append(raw_runtime)
                if line3:
                    info_lines.append("   ".join(line3))
                new_text = "\n".join(info_lines).strip()

            elif display == "normal":
                c_title, c_year, c_gold, c_white = "\\c00FF6600", "\\c0032CD32", "\\c00FFD700", "\\c00FFFFFF"
                info_lines = []

                if raw_title and raw_year:
                    info_lines.append("{ttl}{title} {cyr}({year})".format(
                        ttl=c_title, title=raw_title, cyr=c_year, year=raw_year))
                elif raw_title:
                    info_lines.append("{ttl}{title}".format(
                        ttl=c_title, title=raw_title))

                if start_str:
                    info_lines.append("{w}{start}".format(
                        w=c_white, start=start_str))
                if formatted_runtime and formatted_runtime != "N/A":
                    info_lines.append("{w}{dur}".format(
                        w=c_white, dur=formatted_runtime))
                if raw_genre:
                    info_lines.append("{w}{genre}".format(
                        w=c_white, genre=raw_genre))

                rating_line = ""
                if raw_rating:
                    rating_line += "{gold}{rating}/10".format(
                        gold=c_gold, rating=raw_rating)

                if raw_parental:
                    p_color = self.get_parental_color(raw_parental)
                    if rating_line:
                        rating_line += " {w}- {pcolor}{rated}".format(
                            w=c_white, pcolor=p_color, rated=raw_parental)
                    else:
                        rating_line += "{pcolor}{rated}".format(
                            pcolor=p_color, rated=raw_parental)

                if rating_line:
                    info_lines.append(rating_line)
                new_text = "\n".join(info_lines).strip()

            elif display == "poster_right":
                c_lbl, c_val = "\\c0000FF00", "\\c00FFFFFF"
                info_lines = []
                if raw_title:
                    info_lines.append("{lbl}Title :{val} {v}".format(
                        lbl=c_lbl, val=c_val, v=raw_title))
                if raw_tagline:
                    info_lines.append("{lbl}Tagline :{val} {v}".format(
                        lbl=c_lbl, val=c_val, v=raw_tagline))
                if raw_release_date:
                    info_lines.append("{lbl}ReleaseDate :{val} {v}".format(
                        lbl=c_lbl, val=c_val, v=raw_release_date))
                if raw_genre:
                    info_lines.append("{lbl}Genre :{val} {v}".format(
                        lbl=c_lbl, val=c_val, v=raw_genre))
                if raw_rating:
                    info_lines.append(
                        u"{lbl}Rating :{val} \u2605 {v}/10".format(lbl=c_lbl, val=c_val, v=raw_rating))
                if raw_parental:
                    p_color = self.get_parental_color(raw_parental)
                    info_lines.append("{lbl}Rated :{val} {v}".format(
                        lbl=c_lbl, val=p_color, v=raw_parental))

                budget_val = int(raw_budget) if raw_budget.isdigit() else 0
                revenue_val = int(raw_revenue) if raw_revenue.isdigit() else 0
                if budget_val > 0 or revenue_val > 0:
                    mark = ""
                    if budget_val > 0 and revenue_val > 0:
                        if revenue_val > budget_val:
                            mark = " \\c0000FF00[+ Win]"
                        elif revenue_val < budget_val:
                            mark = " \\c00FF0000[- Loss]"
                        else:
                            mark = " \\c00AAAAAA[= Even]"

                    def format_usd(n): return "${:,}".format(
                        n) if n > 0 else "N/A"
                    info_lines.append("{lbl}Budget/Revenue :{val} {b} / {r}{m}".format(
                        lbl=c_lbl, val=c_val, b=format_usd(budget_val), r=format_usd(revenue_val), m=mark))

                if raw_companies:
                    info_lines.append("{lbl}Studio :{val} {v}".format(
                        lbl=c_lbl, val=c_val, v=raw_companies))
                if raw_director:
                    info_lines.append("{lbl}Director :{val} {v}".format(
                        lbl=c_lbl, val=c_val, v=raw_director))
                if raw_writer:
                    info_lines.append("{lbl}Writer :{val} {v}".format(
                        lbl=c_lbl, val=c_val, v=raw_writer))
                new_text = "\n".join(info_lines).strip()

            elif display == "poster_bottom":
                c_time, c_title, c_run, c_dlbl, c_dval = "\\c0000FFFF", "\\c00FFFFFF", "\\c00AAAAAA", "\\c0000FF00", "\\c00FFFFFF"
                info_lines = []
                time_line = "{t}{start} - {end}".format(
                    t=c_time, start=start_str, end=end_str) if start_str and end_str else "{t}{start}".format(t=c_time, start=start_str)

                header_parts = []
                if time_line and start_str:
                    header_parts.append(time_line)
                if raw_title:
                    header_parts.append("{ttl}{val}".format(
                        ttl=c_title, val=raw_title))
                if formatted_runtime != "N/A":
                    header_parts.append("{run}({val})".format(
                        run=c_run, val=formatted_runtime))

                header = " ".join(header_parts).strip()
                if header:
                    info_lines.append(header)
                if raw_plot:
                    info_lines.append("{dlbl}Description:".format(dlbl=c_dlbl))
                    info_lines.append("{dval}{val}".format(
                        dval=c_dval, val=raw_plot))
                new_text = "\n".join(info_lines).strip()

            elif display.startswith("prime"):
                c_prime, c_time, c_run, c_title = "\\c0000FFFF", "\\c00FFFFFF", "\\c00AAAAAA", "\\c00D4AF37"
                num_str = display.replace("prime", "").strip()
                offset = int(num_str) if num_str.isdigit() else 0
                total_offset = offset + self.nxts

                info_lines = []
                if total_offset == 0:
                    info_lines.append("{p}Prime Time".format(p=c_prime))
                else:
                    info_lines.append("{p}Prime Time Next".format(p=c_prime))

                if start_str:
                    info_lines.append("{t}{val}".format(
                        t=c_time, val=start_str))
                if formatted_runtime != "N/A":
                    info_lines.append("{r}{val}".format(
                        r=c_run, val=formatted_runtime))
                if raw_title:
                    info_lines.append("{ttl}{val}".format(
                        ttl=c_title, val=raw_title))
                new_text = "\n".join(info_lines).strip()

            elif display == "plot":
                new_text = raw_plot
            elif display == "genre":
                new_text = raw_genre
            elif display == "title":
                new_text = raw_title
            elif display == "year":
                new_text = raw_year
            elif display == "rating":
                new_text = raw_rating
            elif display in ("parental", "rated"):
                new_text = raw_parental
            elif display == "director":
                new_text = raw_director
            elif display == "writer":
                new_text = raw_writer
            elif display == "country":
                new_text = raw_country
            elif display == "runtime":
                new_text = raw_runtime
            elif display.startswith("cast"):
                num_str = display.replace("cast", "").strip()
                new_text = " - ".join(raw_cast_list[:int(num_str)]) if num_str.isdigit(
                ) and int(num_str) > 0 else " - ".join(raw_cast_list)

            if not new_text:
                self.current_request_key = None
                self._clear_display()
                return

            if new_text == self.text:
                self.current_request_key = None
                return

            self.text = new_text
            self.current_request_key = None
            if getattr(self, "timer", None):
                self.timer.start(100, True)

        except Exception as e:
            safe_log("AglareInfoEvents Data processing error: {}".format(
                str(e)), "ERROR")
            self.current_request_key = None
            self._clear_display()
