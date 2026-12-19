#!/usr/bin/python
# -*- coding: utf-8 -*-
###################################
# # __author__ = "Lululla"      # #
# # __copyright__ = "AGP Team"  # #
# # __created_by__ = "MNASR"    # #
###################################
from __future__ import absolute_import, print_function
from os import remove, makedirs, rename
from os.path import exists, getsize, dirname, join, splitext
from re import compile, findall, sub, IGNORECASE
from threading import Thread
from time import sleep
from datetime import datetime
import threading
import urllib3
import logging

from requests import codes
from requests.exceptions import HTTPError
from functools import lru_cache
from PIL import Image  # pyright: ignore[reportMissingImports]

from Components.config import config
from .Aglare_apikeys import tmdb_api
from .Aglare_lib import split_title_and_year
from .Aglare_Requests import request_agent

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
logging.getLogger("urllib3").setLevel(logging.WARNING)
logging.getLogger("requests").setLevel(logging.WARNING)

# =========================================================
# CONFIGURABLE DEBUG FLAG
# Set to True to enable logging. Log file: /tmp/aglarelog/AglarelDownloadThread.log
# =========================================================
DEBUG = True


def safe_log(msg, level="INFO"):
    if DEBUG or level in ["ERROR", "WARNING"]:
        try:
            log_dir = "/tmp/aglarelog"
            if not exists(log_dir):
                makedirs(log_dir)
            with open(join(log_dir, "AglarelDownloadThread.log"), "a") as f:
                f.write("{} [{}] {}\n".format(datetime.now().strftime(
                    "%Y-%m-%d %H:%M:%S"), level.upper(), msg))
        except Exception:
            pass


try:
    lng = config.osd.language.value[:-3]
except BaseException:
    lng = 'en'

global srch


class AglarelDownloadThread(Thread):
    def __init__(self, *args, **kwargs):
        Thread.__init__(self)
        self._stop_event = threading.Event()
        self.search_year = ""
        if config.plugins.Aglare.cache.value:
            self.search_tmdb_logo = lru_cache(
                maxsize=250)(self.search_tmdb_logo)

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

    def _build_logo_language_list(self, title, srch=None):
        langs = []
        if self._contains_arabic(title):
            langs.extend(["ar", "null"])
        else:
            langs.extend([lng, "en", "null", "ar"])

        result = []
        for lang in langs:
            lang = str(lang or "").strip()
            if not lang:
                continue
            if lang not in result:
                result.append(lang)

        return result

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

            image_path = each.get('poster_path') or each.get('backdrop_path')

            # --- FIX: Strictly enforce image requirement BEFORE overriding media_type ---
            if not image_path:
                continue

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

    def _select_best_tmdb_logo(self, logos, preferred_langs=None):
        best = None
        best_score = -1
        preferred_langs = preferred_langs or [lng, "en", "ar", "null"]

        for logo in logos:
            file_path = logo.get("file_path", "")
            if not file_path:
                continue

            score = 0
            iso = logo.get("iso_639_1")
            iso_key = "null" if iso is None else str(iso).lower()

            if iso_key in preferred_langs:
                score += 200 - (preferred_langs.index(iso_key) * 30)

            if file_path.lower().endswith(".png"):
                score += 80

            try:
                score += min(int(logo.get("vote_count", 0)), 20)
                score += min(float(logo.get("vote_average", 0)) * 5, 50)
            except Exception:
                pass

            try:
                score += min(int(logo.get("width", 0)) // 20, 50)
            except Exception:
                pass

            if score > best_score:
                best_score = score
                best = logo

        return best, best_score

    def search_tmdb_logo(self, dwn_logo, title, shortdesc, fulldesc, year=None, channel=None, api_key=None, original_title=""):
        def _strip_year_for_search(t):
            t = str(t).strip()
            t = sub(r"\s*[\(\[]\s*(?:19|20)\d{2}\s*[\)\]]\s*", " ", t)
            t = sub(r"(?<!^)\s+(?:19|20)\d{2}\s*$", "", t)
            return sub(r"\s+", " ", t).strip()

        tmdb_api_key = api_key or tmdb_api
        if not tmdb_api_key:
            return False, "No API key"

        try:
            if not dwn_logo or not title:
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

            url = f"https://api.themoviedb.org/3/search/{srch}"
            params = {
                "api_key": tmdb_api_key,
                "language": search_language,
                "query": local_title_safe
            }

            # --- FIX: Properly assign TV show years to query parameters ---
            if year:
                if srch in ("movie", "multi"):
                    params["year"] = year
                elif srch == "tv":
                    params["first_air_date_year"] = year

            safe_log("[tmdb-logo] title flow | original='{}' | final='{}' | year='{}' | channel='{}'".format(
                str(original_title or title or ""), str(
                    local_title_safe or ""), str(year or ""), str(channel or "")
            ), "INFO")

            response = request_agent.smart_request(
                url, params=params, verify=False)
            safe_log(
                "[tmdb-logo] search link | url={}".format(response.url), "INFO")

            if response.status_code == codes.ok:
                data = response.json()
                if data and data.get('results'):
                    rank_year = local_search_year
                    if srch == "tv":
                        rank_year = ""
                    success, msg = self._process_logo_data(
                        data, dwn_logo, local_title_safe, rank_year, clean_input_title, srch, tmdb_api_key)
                    if success:
                        return success, msg

                # --- FIX: TMDB YEAR FALLBACK to clear first_air_date_year as well ---
                if "year" in params or "first_air_date_year" in params:
                    safe_log(
                        "[tmdb-logo] No results with year '{}', retrying without year".format(year), "INFO")

                    if "year" in params:
                        del params["year"]
                    if "first_air_date_year" in params:
                        del params["first_air_date_year"]

                    fallback_response = request_agent.smart_request(
                        url, params=params, verify=False)
                    if fallback_response.status_code == codes.ok:
                        fallback_data = fallback_response.json()
                        if fallback_data and fallback_data.get('results'):
                            return self._process_logo_data(fallback_data, dwn_logo, local_title_safe, "", clean_input_title, srch, tmdb_api_key)
                # --------------------------

                safe_log("No results found on TMDB for logo", "WARNING")
                return False, "No results"

        except HTTPError as e:
            safe_log("TMDb logo HTTP error: " + str(e), "ERROR")
            return False, "HTTP error during TMDb logo search"
        except Exception as e:
            safe_log("TMDb logo search error: " + str(e), "ERROR")
            return False, "Unexpected error during TMDb logo search"

    def _process_logo_data(self, data, dwn_logo, local_title_safe, search_year, clean_input_title, srch, tmdb_api_key):
        best, best_score = self._select_best_tmdb_result(
            data.get("results", []), local_title_safe, srch, search_year
        )
        if not best or best_score < 0:
            safe_log("No valid TMDB result after ranking for logo", "WARNING")
            return False, "No valid result"

        media_type = str(best.get("media_type", "")).lower()
        if not media_type:
            media_type = "tv" if srch in ("tv", "serie") else "movie"
        if media_type == "serie":
            media_type = "tv"

        item_id = best.get("id")
        if not item_id:
            return False, "Missing TMDB id"

        preferred_langs = self._build_logo_language_list(
            clean_input_title, srch)

        images_url = "https://api.themoviedb.org/3/{}/{}/images?api_key={}&include_image_language={}".format(
            media_type, item_id, tmdb_api_key, ",".join(preferred_langs)
        )
        safe_log("[tmdb-logo] images link | url={}".format(images_url), "INFO")

        img_response = request_agent.smart_request(images_url, verify=False)
        images_data = img_response.json()
        logos = images_data.get("logos", [])

        if not logos:
            safe_log("[tmdb-logo] no logos with language filter | langs='{}' | retrying without language filter".format(
                ",".join(preferred_langs)), "WARNING")

            fallback_images_url = "https://api.themoviedb.org/3/{}/{}/images?api_key={}&include_image_language=".format(
                media_type, item_id, tmdb_api_key)
            safe_log(
                "[tmdb-logo] fallback images link | url={}".format(fallback_images_url), "INFO")

            fallback_response = request_agent.smart_request(
                fallback_images_url, verify=False)
            fallback_images_data = fallback_response.json()
            logos = fallback_images_data.get("logos", [])

        if not logos:
            safe_log("[tmdb-logo] no logos found even after fallback", "WARNING")
            return False, "No logos found"

        best_logo, logo_score = self._select_best_tmdb_logo(
            logos, preferred_langs)
        if not best_logo:
            return False, "No valid logo"

        file_path = best_logo.get("file_path", "")
        logo_url = "https://image.tmdb.org/t/p/w500{}".format(file_path)
        safe_log("[tmdb-logo] selected result | title='{}' | original_title='{}' | score='{}' | logo_score='{}' | logo_path='{}'".format(
            str(best.get('name', best.get('title', '')) or ""),
            str(best.get('original_name', best.get('original_title', '')) or ""),
            str(best_score), str(logo_score), str(file_path)
        ), "INFO")

        # --- FIX: Ensure the variable ends in .png before passing to saveLogo ---
        dwn_logo = splitext(dwn_logo)[0] + '.png'

        success = self.saveLogo(logo_url, dwn_logo)
        if success and exists(dwn_logo):
            return True, "[SUCCESS] Logo match"

        return False, "Logo download failed"

    def saveLogo(self, url, filepath):
        if not url:
            return False

        # Ensure filepath ends with .png
        filepath = splitext(filepath)[0] + '.png'

        lock = threading.Lock()
        with lock:
            try:
                folder = dirname(filepath)
                if folder and not exists(folder):
                    makedirs(folder, exist_ok=True)
            except Exception as e:
                safe_log("Failed to create logo folder {}: {}".format(
                    dirname(filepath), str(e)), "ERROR")
                return False

            # Custom validation for PNG header
            def is_valid_png(path):
                try:
                    with open(path, "rb") as f:
                        return f.read(8) == b'\x89PNG\r\n\x1a\n'
                except Exception:
                    return False

            if exists(filepath):
                if is_valid_png(filepath) and getsize(filepath) > 100:
                    return True
                try:
                    remove(filepath)
                except Exception:
                    pass

            for attempt in range(3):
                temp_file = filepath + ".tmp"
                try:
                    # Request with explicit PNG accept header
                    headers = {'Accept': 'image/png,image/*;q=0.8',
                               'Accept-Encoding': 'gzip, deflate'}
                    response = request_agent.smart_request(
                        url, stream=True, headers=headers)

                    with open(temp_file, "wb") as f:
                        for chunk in response.iter_content(chunk_size=8192):
                            if chunk:
                                f.write(chunk)

                    # If the downloaded file is a valid PNG, just rename it
                    if is_valid_png(temp_file):
                        rename(temp_file, filepath)
                    else:
                        # Cloudflare might have sent a WebP. Convert it to PNG and keep transparency.
                        with Image.open(temp_file) as img:
                            img.save(filepath, 'PNG')
                        remove(temp_file)

                    if exists(filepath) and is_valid_png(filepath) and getsize(filepath) > 100:
                        safe_log(
                            "Successfully saved logo: {} -> {}".format(url, filepath), "DEBUG")
                        return True
                    else:
                        raise ValueError("Invalid PNG file")

                except Exception as e:
                    if exists(filepath):
                        try:
                            remove(filepath)
                        except Exception:
                            pass
                    if exists(temp_file):
                        try:
                            remove(temp_file)
                        except Exception:
                            pass

                    safe_log("Logo attempt {} failed: {}".format(
                        attempt + 1, str(e)), "DEBUG")
                    sleep(2 * (attempt + 1))

            return False
