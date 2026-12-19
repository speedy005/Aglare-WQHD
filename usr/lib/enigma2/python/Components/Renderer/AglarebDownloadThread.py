#!/usr/bin/python
# -*- coding: utf-8 -*-
###################################
# # __author__ = "Lululla"      # #
# # __copyright__ = "AGP Team"  # #
# # __modified_by__ = "MNASR"   # #
###################################
from __future__ import absolute_import, print_function

# Standard library
from os import remove, makedirs
from os.path import exists, getsize, join, splitext
from re import compile, findall, sub, IGNORECASE
from threading import Thread
from json import loads as json_loads
from unicodedata import normalize
from time import sleep
from datetime import datetime
import threading
import urllib3
import logging

# Third-party libraries
from PIL import Image  # pyright: ignore[reportMissingImports]
from requests import codes
from requests.exceptions import HTTPError
from functools import lru_cache

# Enigma2 specific
from Components.config import config

# Local imports
from .Aglare_lib import split_title_and_year
from .Aglare_apikeys import tmdb_api
from Plugins.Extensions.Aglare.api_config import cfg
from .Aglare_Requests import request_agent

# ========================
# DISABLE URLLIB3 DEBUG LOGS
# ========================
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
logging.getLogger("urllib3").setLevel(logging.WARNING)
logging.getLogger("requests").setLevel(logging.WARNING)

# =========================================================
# CONFIGURABLE DEBUG FLAG
# Set to True to enable logging. Log file: /tmp/aglarelog/AglarebDownloadThread.log
# =========================================================
DEBUG = True


def safe_log(msg, level="INFO"):
    if DEBUG or level in ["ERROR", "WARNING"]:
        try:
            log_dir = "/tmp/aglarelog"
            if not exists(log_dir):
                makedirs(log_dir)
            with open(join(log_dir, "AglarebDownloadThread.log"), "a") as f:
                f.write("{} [{}] {}\n".format(datetime.now().strftime(
                    "%Y-%m-%d %H:%M:%S"), level.upper(), msg))
        except Exception:
            pass


global my_cur_skin, srch

try:
    lng = config.osd.language.value[:-3]
except BaseException:
    lng = 'en'
    pass


isz = "1280,720"


class AglarebDownloadThread(Thread):

    def __init__(self, *args, **kwargs):
        Thread.__init__(self)
        self._stop_event = threading.Event()
        self.search_year = ""
        self.checkMovie = [
            "film", "movie", "фильм", "кино", "ταινία",
            "película", "cinéma", "cine", "cinema", "filma"
        ]
        self.checkTV = [
            "serial", "series", "serie", "serien", "série", "séries",
            "serious", "folge", "episodio", "episode", "épisode",
            "l'épisode", "ep.", "animation", "staffel", "soap", "doku",
            "tv", "talk", "show", "news", "factual", "entertainment",
            "telenovela", "dokumentation", "dokutainment", "documentary",
            "informercial", "information", "sitcom", "reality", "program",
            "magazine", "mittagsmagazin", "т/с", "м/с", "сезон", "с-н",
            "эпизод", "сериал", "серия", "actualité", "discussion",
            "interview", "débat", "émission", "divertissement", "jeu",
            "magasine", "information", "météo", "journal", "sport",
            "culture", "infos", "feuilleton", "téléréalité", "société",
            "clips", "concert", "santé", "éducation", "variété"
        ]

        if config.plugins.Aglare.cache.value:
            self.search_tmdb = lru_cache(maxsize=100)(self.search_tmdb)

    def _extract_year(self, description):
        try:
            years = findall(r'\b(?:19|20)\d{2}\b', description)
            if years:
                valid_years = [int(y) for y in years if 1900 <= int(y) <= 2100]
                if valid_years:
                    return str(max(valid_years))
            return ""
        except Exception:
            return ""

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

    def checkType(self, title, shortdesc, fulldesc, original_title=""):
        fd = shortdesc.splitlines()[0] if shortdesc else fulldesc.splitlines()[
            0] if fulldesc else ''
        text = "{} {} {}".format(
            original_title or title or "", shortdesc or "", fulldesc or "").lower()

        # --- FIX 1: Removed 'global srch' to prevent Thread Race Conditions ---
        srch = "multi"

        title_lower = str(original_title or title or "").lower().strip()

        # --- FIX 2: Restricted regex to \d{1,3} to prevent matching 4-digit years like 1987 ---
        if compile(r'\s+-\s*\d{1,3}$').search(title_lower):
            srch = "tv"
            return srch, fd
        if compile(r'\b\d{1,2}\s*-\s*\d{1,3}$').search(title_lower):
            srch = "tv"
            return srch, fd
        if compile(r'\b\d{1,2}x\d{1,4}$').search(title_lower):
            srch = "tv"
            return srch, fd

        # --- NEW CZECH/SLOVAK EPISODE PATTERN ---
        # Matches events ending with "(21)" or "i (21)" (Roman numerals), ignoring years like (2000)
        if compile(r'(?:\s+[ivxlcdm]{1,4})?\s*\(\d{1,3}\)$').search(title_lower):
            srch = "tv"
            return srch, fd
        # ----------------------------------------

        tv_patterns = [
            r'\bseason\s*\d+\b', r'\bs\d+\s*e\d+\b', r'\bepisode\s*\d+\b',
            r'\bepisodio\s*\d+\b', r'\bstagione\s*\d+\b', r'\bep\.?\s*\d+\b',
            r'\bج\s*\d+\b', r'\bح\s*\d+\b', r'\bجزء\s*\d+\b',
            r'\bحلقة\s*\d+\b', r'\bالموسم\s*\d+\b', r'\bالحلقة\s*\d+\b',
            r'\bodc\.?\s*\d+\b', r'\bodcinek\s*\d+\b',
            r'\b\d{1,2}\s*-\s*\d{1,3}\b', r'\b\d{1,2}x\d{1,4}\b',
            r'\s+-\s*\d{1,3}\b'  # Restricted to 1-3 digits to ignore years
        ]

        # --- FIX 3: Added Arabic keyword for Movie (فيلم) ---
        movie_patterns = [
            r'\bfilm\b', r'\bmovie\b', r'\bpel[íi]cula\b', r'\bcinema\b',
            r'\bcin[eé]ma\b', r'\bфильм\b', r'\bkino\b', r'\bfilma\b', r'\bفيلم\b'
        ]

        for pattern in tv_patterns:
            if compile(pattern, IGNORECASE).search(text):
                srch = "tv"
                return srch, fd
        for pattern in movie_patterns:
            if compile(pattern, IGNORECASE).search(text):
                srch = "movie"
                return srch, fd
        return srch, fd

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

            backdrop_path = each.get('backdrop_path')
            if media_type not in ['movie', 'serie'] or not backdrop_path:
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

            # --- ENHANCED TIE-BREAKER ---
            try:
                popularity = float(each.get('popularity', 0))
                vote_count = int(each.get('vote_count', 0))

                # 1. Popularity (Max 50 points): Helps trending/new TV shows beat old obscure movies
                score += min(popularity, 50)

                # 2. Vote Count (Max 120 points): Strongly favors blockbuster movies over classic TV shows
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

    def search_tmdb(self, dwn_backdrop, title, shortdesc, fulldesc, year=None, channel=None, api_key=None, original_title=""):
        def _strip_year_for_search(t):
            t = str(t).strip()
            t = sub(r"\s*[\(\[]\s*(?:19|20)\d{2}\s*[\)\]]\s*", " ", t)
            t = sub(r"(?<!^)\s+(?:19|20)\d{2}\s*$", "", t)
            return sub(r"\s+", " ", t).strip()

        tmdb_api_key = api_key or tmdb_api
        if not tmdb_api_key:
            return False, "No API key"

        try:
            if not dwn_backdrop or not title:
                return False, "Invalid input parameters"

            clean_input_title = title.replace(
                "+", " ").replace('–', '').strip()

            forced_year = ""
            split_title = clean_input_title
            try:
                split_title, forced_year = split_title_and_year(
                    clean_input_title)
            except Exception:
                forced_year = ""
                split_title = clean_input_title

            local_title_safe = _strip_year_for_search(split_title)
            if not local_title_safe:
                return False, "Invalid title after cleaning"

            srch, fd = self.checkType(
                title, shortdesc, fulldesc, original_title)
            search_language = self._get_tmdb_search_language(local_title_safe)

            desc_year = ""
            if not year:
                desc_year = self._extract_year(fd)
                year = desc_year

            if forced_year and not year:
                year = forced_year

            local_search_year = year or ""

            old_title_safe = getattr(self, "title_safe", None)
            old_search_year = getattr(self, "search_year", None)
            self.title_safe = local_title_safe
            self.search_year = local_search_year

            url = f"https://api.themoviedb.org/3/search/{srch}"
            params = {
                "api_key": tmdb_api_key,
                "language": search_language,
                "query": local_title_safe
            }

            # --- NEW: Properly handle the year parameter for TV shows ---
            if year:
                if srch in ("movie", "multi"):
                    params["year"] = year
                elif srch == "tv":
                    params["first_air_date_year"] = year
            # ------------------------------------------------------------

            try:
                safe_log("[tmdb] title flow | original='{}' | final='{}' | year='{}' | channel='{}' | srch='{}' | fd='{}'".format(
                    str(original_title or title or ""), str(
                        local_title_safe or ""), str(year or ""), str(channel or ""), str(srch), str(fd)
                ), "INFO")
            except Exception:
                pass

            response = request_agent.smart_request(
                url, params=params, verify=False)
            safe_log("[tmdb] search link | url={}".format(
                response.url), "INFO")
            response.raise_for_status()

            if response.status_code == codes.ok:
                data = response.json()
                if data and data.get('results'):
                    rank_year = local_search_year
                    if srch == "tv":
                        rank_year = ""
                    success, msg = self.downloadData2(
                        data, dwn_backdrop,
                        title_safe=local_title_safe, srch=srch, search_year=rank_year
                    )
                    if success:
                        return success, msg

                # --- TMDB YEAR FALLBACK ---
                if "year" in params or "first_air_date_year" in params:
                    safe_log(
                        "[tmdb] No results with year '{}', retrying without year".format(year), "INFO")

                    if "year" in params:
                        del params["year"]
                    if "first_air_date_year" in params:
                        del params["first_air_date_year"]

                    fallback_response = request_agent.smart_request(
                        url, params=params, verify=False)
                    if fallback_response.status_code == codes.ok:
                        fallback_data = fallback_response.json()
                        if fallback_data and fallback_data.get('results'):
                            return self.downloadData2(
                                fallback_data, dwn_backdrop,
                                title_safe=local_title_safe, srch=srch, search_year=""
                            )

                safe_log("No results found on TMDB", "WARNING")
                return False, "No results"

        except HTTPError as e:
            if e.response is not None and e.response.status_code == 404:
                return False, "No results found on TMDb"
            safe_log("TMDb HTTP error: " + str(e), "ERROR")
            return False, "HTTP error during TMDb search"
        except Exception as e:
            safe_log("TMDb search error: " + str(e), "ERROR")
            return False, "Unexpected error during TMDb search"
        finally:
            try:
                self.title_safe = old_title_safe
                self.search_year = old_search_year
            except Exception:
                pass

    def downloadData2(self, data, dwn_backdrop, title_safe="", srch="multi", search_year=""):
        if not data.get('results'):
            return False, "No results"

        if isinstance(data, bytes):
            data = data.decode("utf-8", errors="ignore")
        data_json = data if isinstance(data, dict) else json_loads(data)

        old_title_safe = getattr(self, "title_safe", None)
        old_search_year = getattr(self, "search_year", None)
        self.title_safe = title_safe or ""
        self.search_year = search_year or ""

        try:
            results = data_json.get('results', [])
            best, best_score = self._select_best_tmdb_result(
                results, title_safe, srch, search_year
            )

            if not best or best_score < 0:
                safe_log(
                    "No valid TMDB result after ranking (Score too low or negative)", "WARNING")
                return False, "No valid result"

            title = best.get('name', best.get('title', ''))
            backdrop_path = best.get('backdrop_path')

            # --- Fetch user's configured backdrop size ---
            b_size = cfg.download_backdrop_size.value

            # --- FIX 1: Use HTTPS instead of HTTP ---
            backdrop = f"https://image.tmdb.org/t/p/{b_size}{backdrop_path}"
            if not backdrop.strip():
                backdrop = f"https://image.tmdb.org/t/p/original{backdrop_path}"

            try:
                # --- NEW: Added backdrop_size to the log output ---
                safe_log("[tmdb] selected result | title='{}' | media_type='{}' | score='{}' | backdrop_path='{}' | backdrop_size='{}'".format(
                    str(title or ""), str(best.get('media_type', '') or ""), str(best_score), str(backdrop_path or ""), str(b_size)), "INFO")
            except Exception:
                pass

            if backdrop.strip():
                # --- FIX 2: Remove callInThread to wait for the download to finish ---
                self.saveBackdrop(backdrop, dwn_backdrop)

                if exists(dwn_backdrop):
                    return True, f"[SUCCESS] backdrop match: {title}"

            return False, "[SKIP] No valid Result"

        finally:
            self.title_safe = old_title_safe
            self.search_year = old_search_year

    def saveBackdrop(self, url, filepath):
        if not url:
            return False

        # Ensure filepath matches the .jpg extension used by atomic_download
        filepath = splitext(filepath)[0] + '.jpg'

        lock = threading.Lock()
        with lock:
            if exists(filepath):
                if request_agent.validate_image(filepath) and getsize(filepath) > 1024:
                    return True
                try:
                    remove(filepath)
                except BaseException:
                    pass

            for attempt in range(3):
                try:
                    success, msg = request_agent.atomic_download(url, filepath)

                    if success and request_agent.validate_image(filepath):
                        safe_log(f"Successfully saved: {url}", "DEBUG")
                        return True
                    else:
                        if exists(filepath):
                            remove(filepath)
                        raise ValueError(
                            f"Download failed or corrupted: {msg}")

                except Exception as e:
                    safe_log(
                        f"Backdrop download failed attempt {attempt + 1}: {str(e)}", "WARNING")
                    sleep(2 * (attempt + 1))
            return False

    def resizeBackdrop(self, dwn_backdrop):
        try:
            img = Image.open(dwn_backdrop)
            width, height = img.size
            ratio = float(width) // float(height)
            new_height = int(isz.split(",")[1])
            new_width = int(ratio * new_height)
            try:
                rimg = img.resize((new_width, new_height), Image.LANCZOS)
            except BaseException:
                rimg = img.resize((new_width, new_height), Image.ANTIALIAS)
            img.close()
            rimg.save(dwn_backdrop)
            rimg.close()
        except Exception:
            pass

    def verifyBackdrop(self, dwn_backdrop):
        try:
            img = Image.open(dwn_backdrop)
            img.verify()
            if img.format != "JPEG":
                remove(dwn_backdrop)
                return False
        except Exception:
            try:
                remove(dwn_backdrop)
            except BaseException:
                pass
            return False
        return True

    def UNAC(self, string):
        string = normalize('NFD', string)
        string = sub(r"u0026", "&", string)
        string = sub(r"u003d", "=", string)
        string = sub(r'[\u0300-\u036f]', '', string)
        string = sub(r"[,!?\.\"]", ' ', string)
        return sub(r'\s+', ' ', string).strip()

    def PMATCH(self, textA, textB):
        if not textB or textB == '' or not textA or textA == '':
            return 0
        if textA == textB or textA.replace(" ", "") == textB.replace(" ", ""):
            return 100
        lId = len(textA.replace(" ", "")) if len(textA) > len(
            textB) else len(textB.replace(" ", ""))
        textA = textA.split()
        cId = sum(len(id) for id in textA if id in textB)
        return 100 * cId // lId
