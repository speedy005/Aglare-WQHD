# -*- coding: utf-8 -*-
# Aglare_FHDxtraPoster
#
# Stable version:
# - loadJPG() for maximum Enigma2 compatibility
# - GUI operations only from renderer/mainloop
# - background downloads
# - atomic .part downloads
# - TMDB poster limited to w342
# - duplicate download protection
# - stale download protection
# - safe logging

from __future__ import absolute_import

from Components.Renderer.Renderer import Renderer
from enigma import ePixmap, eEPGCache, loadJPG, eTimer
from Components.config import config

import os
import re
import json
import threading
import sys

from datetime import datetime

from Plugins.Extensions.speedy_xtraEvent.skins.xtraSkins import *
from Plugins.Extensions.speedy_xtraEvent.xtraTitleHelper import *
from Plugins.Extensions.speedy_xtraEvent.user_agents import *


# ============================================================================
# PYTHON
# ============================================================================

PY3 = sys.version_info[0] == 3

try:
    if PY3:
        from builtins import str
        from builtins import range
        from builtins import object
        from configparser import ConfigParser
        from _thread import start_new_thread
        from urllib.parse import quote
    else:
        from ConfigParser import ConfigParser
        from thread import start_new_thread
        from urllib import quote
except Exception:
    pass


# ============================================================================
# REQUESTS
# ============================================================================

try:
    import requests
except Exception as err:
    requests = None
    print("xtraPoster: requests import error:", err)


# ============================================================================
# LOGGING
# ============================================================================

dir_path = "/tmp/xtraevent"

try:
    if not os.path.exists(dir_path):
        os.makedirs(dir_path)
except Exception as e:
    print("xtraPoster: error creating log dir:", e)

myfile = os.path.join(dir_path, "poster.log")

try:
    logstatus = "on" if config.plugins.xtraEvent.logFiles.value else "off"
except Exception:
    logstatus = "off"

_log_lock = threading.Lock()


def write_log(msg):
    if logstatus != "on":
        return

    try:
        with _log_lock:
            with open(myfile, "a") as log:
                log.write(
                    datetime.now().strftime(
                        "%Y/%d/%m, %H:%M:%S.%f"
                    )
                    + ": "
                    + str(msg)
                    + "\n"
                )
    except Exception:
        pass


def logout(data):
    write_log(data)


logout("xtraPoster start")


# ============================================================================
# API CONFIGURATION
# ============================================================================
#
# Do NOT hardcode exposed API keys here.
# Use the plugin configuration instead.
#

try:
    tmdb_api = config.plugins.xtraEvent.tmdbAPI.value
except Exception:
    tmdb_api = "3c3efcf47c3577558812bb9d64019d65"

try:
    tvdb_api = config.plugins.xtraEvent.tvdbAPI.value
except Exception:
    tvdb_api = "a99d487bb3426e5f3a60dea6d3d3c7ef"

try:
    fanart_api = config.plugins.xtraEvent.fanartAPI.value
except Exception:
    fanart_api = "6d231536dea4318a88cb2520ce89473b"
except:
    fanart_api = "6d231536dea4318a88cb2520ce89473b"


# ============================================================================
# HEADERS
# ============================================================================

def get_headers():

    try:
        ua = get_random_ua()

        if ua:
            return {
                "User-Agent": ua
            }

    except Exception as err:
        logout(
            "get_headers error={}".format(err)
        )

    return {
        "User-Agent":
            "Mozilla/5.0 "
            "(Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 "
            "(KHTML, like Gecko) "
            "Chrome/120.0 Safari/537.36"
    }


headers = get_headers()


# ============================================================================
# LANGUAGE
# ============================================================================

try:

    from Components.Language import language

    lang = language.getLanguage()
    lang = lang[:2]

except Exception:

    try:
        lang = config.osd.language.value[:-3]
    except Exception:
        lang = "en"


# ============================================================================
# EPG
# ============================================================================

try:
    epgcache = eEPGCache.getInstance()
except Exception:
    epgcache = None


# ============================================================================
# PATH
# ============================================================================

try:
    pathLoc = config.plugins.xtraEvent.loc.value
except Exception:
    pathLoc = ""


# ============================================================================
# DOWNLOAD GUARD
# ============================================================================

_active_poster_downloads = set()
_active_poster_downloads_lock = threading.Lock()


def build_poster_download_key(title):

    try:
        return safe_str(title).strip().lower()
    except Exception:
        try:
            return str(title).strip().lower()
        except Exception:
            return ""


def try_mark_poster_download_active(key):

    if not key:
        return False

    try:

        with _active_poster_downloads_lock:

            if key in _active_poster_downloads:
                return False

            _active_poster_downloads.add(key)
            return True

    except Exception as err:

        logout(
            "download lock error={}".format(err)
        )

        return False


def unmark_poster_download_active(key):

    if not key:
        return

    try:

        with _active_poster_downloads_lock:
            _active_poster_downloads.discard(key)

    except Exception:
        pass


# ============================================================================
# RENDERER
# ============================================================================

class Aglare_FHDxtraPoster(Renderer):

    GUI_WIDGET = ePixmap

    # Maximum JPEG download.
    # Poster braucht normalerweise deutlich weniger.
    MAX_POSTER_SIZE = 5 * 1024 * 1024

    # Wait before GUI refresh after download.
    DOWNLOAD_REFRESH_DELAY = 100

    def __init__(self):

        Renderer.__init__(self)

        self.last_name = ""

        # Current event.
        self.current_event = ""

        # Changes every time the event changes.
        self.event_token = 0

        # Download result waiting for GUI thread.
        self.pending_download_title = None
        self.pending_download_path = None
        self.pending_download_token = 0

        self._destroyed = False

        # ------------------------------------------------------------
        # Timer belongs to renderer/mainloop.
        # ------------------------------------------------------------

        self.downloadTimer = eTimer()

        try:
            self.downloadTimer.callback.append(
                self._download_finished_mainloop
            )
        except Exception as err:

            logout(
                "timer callback error={}".format(err)
            )

    # ========================================================================
    # CLEANUP
    # ========================================================================

    def __del__(self):

        self._destroyed = True

        try:
            self.downloadTimer.stop()
        except Exception:
            pass

    # ========================================================================
    # LANGUAGE
    # ========================================================================

    def _search_language(self):

        try:

            from Components.Language import language

            lng_code = language.getLanguage()

            if lng_code:
                return lng_code[:2]

        except Exception:
            pass

        try:
            return config.osd.language.value[:-3]
        except Exception:
            return "en"

    # ========================================================================
    # TITLE
    # ========================================================================

    def _clean_title(self, evnt):

        try:

            name = evnt

            name = name.replace(
                '\xc2\x86',
                ''
            )

            name = name.replace(
                '\xc2\x87',
                ''
            )

        except Exception:

            name = evnt

        try:
            name = REGEX.sub('', name)
        except Exception:
            pass

        try:
            return name.strip()
        except Exception:
            return name

    # ========================================================================
    # PATHS
    # ========================================================================

    def _poster_dir(self):

        return "{}xtraEvent/poster".format(
            pathLoc
        )

    def _dummy_dir(self):

        return "{}xtraEvent/poster/dummy".format(
            pathLoc
        )

    def _poster_path(self, title):

        return "{}/{}.jpg".format(
            self._poster_dir(),
            title
        )

    def _dummy_path(self, title):

        return "{}/{}.jpg".format(
            self._dummy_dir(),
            title
        )

    # ========================================================================
    # DIRECTORIES
    # ========================================================================

    def _ensure_dirs(self):

        try:

            poster_dir = self._poster_dir()

            if not os.path.exists(poster_dir):
                os.makedirs(poster_dir)

        except Exception as err:

            logout(
                "mkdir poster error={}".format(err)
            )

    # ========================================================================
    # SHOW POSTER
    # ========================================================================

    def _show_poster(self, poster_path):

        try:

            if not self.instance:
                return False

            if not os.path.isfile(poster_path):
                return False

            filesize = os.path.getsize(
                poster_path
            )

            if filesize <= 0:
                return False

            # Safety limit for local files.
            if filesize > self.MAX_POSTER_SIZE:

                logout(
                    "poster rejected because file is too large: {} bytes".format(
                        filesize
                    )
                )

                return False

            # --------------------------------------------------------
            # IMPORTANT:
            #
            # loadJPG() is intentionally back.
            #
            # It worked with your original renderer.
            #
            # The worker thread NEVER calls this function.
            # --------------------------------------------------------

            pixmap = loadJPG(
                poster_path
            )

            if not pixmap:

                logout(
                    "loadJPG returned empty pixmap: {}".format(
                        poster_path
                    )
                )

                return False

            self.instance.setPixmap(
                pixmap
            )

            self.instance.setScale(
                1
            )

            self.instance.show()

            logout(
                "poster shown: {}".format(
                    poster_path
                )
            )

            return True

        except Exception as err:

            logout(
                "show poster error={}".format(
                    err
                )
            )

            return False

    # ========================================================================
    # SHOW DUMMY
    # ========================================================================

    def _show_dummy(self, title):

        try:

            dummy = self._dummy_path(
                title
            )

            if not os.path.isfile(dummy):
                return False

            return self._show_poster(
                dummy
            )

        except Exception as err:

            logout(
                "show dummy error={}".format(
                    err
                )
            )

            return False

    # ========================================================================
    # ON DEMAND
    # ========================================================================

    def _is_ondemand_enabled(self):

        try:

            return bool(
                config.plugins.xtraEvent
                .onDemandPosterDownload.value
            )

        except Exception:

            return False

    # ========================================================================
    # INFO JSON
    # ========================================================================

    def _info_candidates(self, title):

        try:

            prefer_tmdb = bool(
                config.plugins.xtraEvent.tmdb.value
            )

        except Exception:

            prefer_tmdb = True

        try:

            candidates = get_info_json_candidates(
                pathLoc,
                title,
                prefer_tmdb=prefer_tmdb
            )

        except Exception as err:

            logout(
                "info candidates error={}".format(
                    err
                )
            )

            candidates = []

        return candidates

    # ========================================================================
    # ELCINEMA
    # ========================================================================

    def _elcinema_json_poster_download(
        self,
        title,
        dest
    ):

        try:

            for json_path in self._info_candidates(
                title
            ):

                if not os.path.isfile(json_path):
                    continue

                try:

                    with open(
                        json_path,
                        "r",
                        encoding="utf-8"
                    ) as handle:

                        data = json.load(handle)

                except TypeError:

                    with open(
                        json_path,
                        "r"
                    ) as handle:

                        data = json.load(handle)

                provider = safe_str(
                    data.get(
                        "provider",
                        ""
                    )
                ).lower()

                poster_url = (
                    safe_str(
                        data.get(
                            "poster",
                            ""
                        )
                    )
                    or
                    safe_str(
                        data.get(
                            "poster_path",
                            ""
                        )
                    )
                )

                if (
                    provider == "elcinema"
                    and poster_url
                ):

                    logout(
                        "[ELCINEMA] {}".format(
                            poster_url
                        )
                    )

                    return self._download_file(
                        poster_url,
                        dest
                    )

        except Exception as err:

            logout(
                "elcinema json error={}".format(
                    err
                )
            )

        return False

    # ========================================================================
    # DOWNLOAD
    # ========================================================================

    def _download_file(
        self,
        url,
        dest
    ):

        if not requests:
            return False

        if not url:
            return False

        temp_dest = dest + ".part"

        try:

            logout(
                "download url={}".format(
                    url
                )
            )

            try:

                if os.path.exists(temp_dest):
                    os.remove(temp_dest)

            except Exception:
                pass

            r = requests.get(
                url,
                stream=True,
                allow_redirects=True,
                timeout=(5, 15),
                headers=headers
            )

            if r.status_code != 200:

                logout(
                    "download HTTP status={}".format(
                        r.status_code
                    )
                )

                try:
                    r.close()
                except Exception:
                    pass

                return False

            # --------------------------------------------------------
            # Content-Length check.
            # --------------------------------------------------------

            try:

                content_length = int(
                    r.headers.get(
                        "Content-Length",
                        "0"
                    )
                )

                if (
                    content_length >
                    self.MAX_POSTER_SIZE
                ):

                    logout(
                        "download rejected, Content-Length={}".format(
                            content_length
                        )
                    )

                    r.close()

                    return False

            except Exception:
                pass

            total = 0

            with open(
                temp_dest,
                "wb"
            ) as f:

                for chunk in r.iter_content(
                    chunk_size=32768
                ):

                    if not chunk:
                        continue

                    total += len(chunk)

                    if total > self.MAX_POSTER_SIZE:

                        logout(
                            "download aborted size limit"
                        )

                        try:
                            r.close()
                        except Exception:
                            pass

                        try:
                            os.remove(
                                temp_dest
                            )
                        except Exception:
                            pass

                        return False

                    f.write(chunk)

            try:
                r.close()
            except Exception:
                pass

            if (
                not os.path.isfile(temp_dest)
                or
                os.path.getsize(temp_dest) <= 0
            ):

                try:
                    os.remove(temp_dest)
                except Exception:
                    pass

                return False

            # --------------------------------------------------------
            # Atomic rename.
            # --------------------------------------------------------

            try:

                if os.path.exists(dest):
                    os.remove(dest)

            except Exception:
                pass

            os.rename(
                temp_dest,
                dest
            )

            logout(
                "download saved={} size={}".format(
                    dest,
                    total
                )
            )

            return True

        except Exception as err:

            logout(
                "download error={}".format(
                    err
                )
            )

            try:

                if os.path.exists(temp_dest):
                    os.remove(temp_dest)

            except Exception:
                pass

            return False

    # ========================================================================
    # TMDB
    # ========================================================================

    def _tmdb_download(
        self,
        title,
        dest
    ):

        try:

            if not config.plugins.xtraEvent.tmdb.value:
                return False

        except Exception:
            return False

        if not tmdb_api:
            logout(
                "TMDB API key missing"
            )
            return False

        try:

            srch = (
                config.plugins.xtraEvent
                .searchType.value
            )

        except Exception:

            srch = "multi"

        if not srch:
            srch = "multi"

        search_lang = self._search_language()

        queries = []

        if quote:

            try:

                if config.plugins.xtraEvent.searchLang.value:

                    queries.append(
                        "https://api.themoviedb.org/3/search/"
                        "{}?api_key={}&query={}&language={}".format(
                            srch,
                            tmdb_api,
                            quote(title),
                            search_lang
                        )
                    )

            except Exception:
                pass

            queries.append(
                "https://api.themoviedb.org/3/search/"
                "{}?api_key={}&query={}".format(
                    srch,
                    tmdb_api,
                    quote(title)
                )
            )

            if srch != "multi":

                queries.append(
                    "https://api.themoviedb.org/3/search/"
                    "multi?api_key={}&query={}".format(
                        tmdb_api,
                        quote(title)
                    )
                )

        seen = set()

        for url_tmdb in queries:

            if url_tmdb in seen:
                continue

            seen.add(url_tmdb)

            try:

                logout(
                    "[TMDB] query={}".format(
                        url_tmdb
                    )
                )

                response = requests.get(
                    url_tmdb,
                    timeout=(5, 10),
                    headers=headers
                )

                data = response.json()

                results = data.get(
                    "results",
                    []
                )

                if not results:
                    continue

                poster = results[0].get(
                    "poster_path"
                )

                if not poster:
                    continue

                # ----------------------------------------------------
                # HARD LIMIT:
                #
                # Your widget is only 185x278.
                #
                # Never download "original" here.
                # ----------------------------------------------------

                p_size = "w342"

                img_url = (
                    "https://image.tmdb.org/t/p/"
                    "{}{}".format(
                        p_size,
                        poster
                    )
                )

                if self._download_file(
                    img_url,
                    dest
                ):

                    logout(
                        "[TMDB] success {}".format(
                            p_size
                        )
                    )

                    return True

            except Exception as err:

                logout(
                    "[TMDB] error={}".format(
                        err
                    )
                )

        return False

    # ========================================================================
    # TVDB
    # ========================================================================

    def _tvdb_download(
        self,
        title,
        dest
    ):

        try:

            if not config.plugins.xtraEvent.tvdb.value:
                return False

        except Exception:
            return False

        if not tvdb_api:
            return False

        try:

            url_tvdb = (
                "https://thetvdb.com/api/GetSeries.php"
                "?seriesname={}".format(
                    quote(title)
                )
            )

            response = requests.get(
                url_tvdb,
                timeout=(5, 10),
                headers=headers
            )

            text = response.text

            ids = re.findall(
                r"<seriesid>(.*?)</seriesid>",
                text
            )

            if not ids:
                return False

            series_id = ids[0]

            search_lang = self._search_language()

            url_tvdb = (
                "https://thetvdb.com/api/"
                "{}/series/{}/{}".format(
                    tvdb_api,
                    series_id,
                    search_lang
                )
            )

            response = requests.get(
                url_tvdb,
                timeout=(5, 10),
                headers=headers
            )

            text = response.text

            posters = re.findall(
                r"<poster>(.*?)</poster>",
                text
            )

            if not posters:
                return False

            poster = posters[0]

            if not poster:
                return False

            img_url = (
                "https://artworks.thetvdb.com/banners/"
                "{}".format(
                    poster
                )
            )

            try:

                if (
                    config.plugins.xtraEvent
                    .TVDBpostersize.value
                    == "thumbnail"
                ):

                    img_url = img_url.replace(
                        ".jpg",
                        "_t.jpg"
                    )

            except Exception:
                pass

            return self._download_file(
                img_url,
                dest
            )

        except Exception as err:

            logout(
                "[TVDB] error={}".format(
                    err
                )
            )

        return False

    # ========================================================================
    # TVMAZE
    # ========================================================================

    def _maze_download(
        self,
        title,
        dest
    ):

        try:

            if not config.plugins.xtraEvent.maze.value:
                return False

        except Exception:
            return False

        try:

            url_maze = (
                "http://api.tvmaze.com/search/shows"
                "?q={}".format(
                    quote(title)
                )
            )

            response = requests.get(
                url_maze,
                timeout=(5, 10),
                headers=headers
            )

            data = response.json()

            if not data:
                return False

            img_url = (
                data[0]
                .get("show", {})
                .get("image", {})
                .get("medium")
            )

            if not img_url:
                return False

            return self._download_file(
                img_url,
                dest
            )

        except Exception as err:

            logout(
                "[MAZE] error={}".format(
                    err
                )
            )

        return False

    # ========================================================================
    # DOWNLOAD POSTER
    # ========================================================================

    def _download_poster(
        self,
        title,
        dest
    ):

        logout(
            "download start title={}".format(
                title
            )
        )

        try:

            if should_skip_event(title):

                logout(
                    "skip event={}".format(
                        title
                    )
                )

                return False

        except Exception:
            pass

        self._ensure_dirs()

        if os.path.isfile(dest):

            try:

                if os.path.getsize(dest) > 0:
                    return True

            except Exception:
                pass

        ok = False

        try:
            is_arabic = contains_arabic_text(
                title
            )
        except Exception:
            is_arabic = False

        # Arabic -> ElCinema
        if is_arabic:

            try:

                ok = (
                    self._elcinema_json_poster_download(
                        title,
                        dest
                    )
                )

            except Exception as err:

                logout(
                    "elcinema error={}".format(
                        err
                    )
                )

        # TMDB
        if not ok:

            try:

                ok = self._tmdb_download(
                    title,
                    dest
                )

            except Exception as err:

                logout(
                    "tmdb error={}".format(
                        err
                    )
                )

        # ElCinema fallback
        if not ok and not is_arabic:

            try:

                ok = (
                    self._elcinema_json_poster_download(
                        title,
                        dest
                    )
                )

            except Exception:
                pass

        # TVDB
        if not ok:

            try:

                ok = self._tvdb_download(
                    title,
                    dest
                )

            except Exception as err:

                logout(
                    "tvdb error={}".format(
                        err
                    )
                )

        # TVMaze
        if not ok:

            try:

                ok = self._maze_download(
                    title,
                    dest
                )

            except Exception as err:

                logout(
                    "maze error={}".format(
                        err
                    )
                )

        logout(
            "download result title={} ok={}".format(
                title,
                ok
            )
        )

        return ok

    # ========================================================================
    # DOWNLOAD FINISHED - MAINLOOP
    # ========================================================================

    def _download_finished_mainloop(self):

        if self._destroyed:
            return

        title = self.pending_download_title
        path = self.pending_download_path
        token = self.pending_download_token

        self.pending_download_title = None
        self.pending_download_path = None
        self.pending_download_token = 0

        if not title or not path:
            return

        # Event changed meanwhile.
        if token != self.event_token:

            logout(
                "download result ignored: old token"
            )

            return

        if self.current_event != title:

            logout(
                "download result ignored: event changed"
            )

            return

        if not os.path.isfile(path):

            logout(
                "download result missing: {}".format(
                    path
                )
            )

            return

        try:

            if os.path.getsize(path) <= 0:
                return

        except Exception:
            return

        # ------------------------------------------------------------
        # This function is executed through eTimer.
        #
        # GUI operation is therefore no longer performed by the
        # download worker.
        # ------------------------------------------------------------

        self._show_poster(
            path
        )

    # ========================================================================
    # START DOWNLOAD
    # ========================================================================

    def _start_download(
        self,
        title,
        poster_path,
        download_key,
        token
    ):

        if not start_new_thread:

            unmark_poster_download_active(
                download_key
            )

            return

        def worker():

            ok = False

            try:

                ok = self._download_poster(
                    title,
                    poster_path
                )

            except Exception as err:

                logout(
                    "worker error={}".format(
                        err
                    )
                )

            finally:

                unmark_poster_download_active(
                    download_key
                )

            # --------------------------------------------------------
            # NEVER use self.instance here.
            # NEVER call loadJPG here.
            # --------------------------------------------------------

            if not ok:
                return

            try:

                if not os.path.isfile(
                    poster_path
                ):
                    return

                self.pending_download_title = title
                self.pending_download_path = poster_path
                self.pending_download_token = token

                # Hand result back to Enigma2 mainloop.
                self.downloadTimer.start(
                    self.DOWNLOAD_REFRESH_DELAY,
                    True
                )

            except Exception as err:

                logout(
                    "worker completion error={}".format(
                        err
                    )
                )

        try:

            start_new_thread(
                worker,
                ()
            )

        except Exception as err:

            logout(
                "start_new_thread error={}".format(
                    err
                )
            )

            unmark_poster_download_active(
                download_key
            )

    # ========================================================================
    # CHANGED
    # ========================================================================

    def changed(self, what):

        logout(
            "changed called"
        )

        if self._destroyed:
            return

        if not self.instance:
            return

        # ------------------------------------------------------------
        # Every changed() gets a new token.
        # ------------------------------------------------------------

        self.event_token += 1

        current_token = self.event_token

        # ------------------------------------------------------------
        # CLEAR
        # ------------------------------------------------------------

        try:

            if what[0] == self.CHANGED_CLEAR:

                self.current_event = ""
                self.last_name = ""

                try:
                    self.downloadTimer.stop()
                except Exception:
                    pass

                self.pending_download_title = None
                self.pending_download_path = None
                self.pending_download_token = 0

                self.instance.hide()

                return

        except Exception:
            pass

        # ------------------------------------------------------------
        # Event
        # ------------------------------------------------------------

        try:

            event = self.source.event

            if not event:

                self.current_event = ""
                self.instance.hide()

                return

            evnt = event.getEventName()

            if not evnt:

                self.current_event = ""
                self.instance.hide()

                return

            evntNm = self._clean_title(
                evnt
            )

            if not evntNm:

                self.current_event = ""
                self.instance.hide()

                return

            # --------------------------------------------------------
            # Skip event
            # --------------------------------------------------------

            try:

                if should_skip_event(
                    evntNm
                ):

                    self.current_event = evntNm
                    self.instance.hide()

                    return

            except Exception:
                pass

            self.current_event = evntNm

            poster_path = self._poster_path(
                evntNm
            )

            # --------------------------------------------------------
            # Existing poster.
            #
            # This happens immediately.
            # --------------------------------------------------------

            if os.path.isfile(
                poster_path
            ):

                try:

                    if os.path.getsize(
                        poster_path
                    ) > 0:

                        self.last_name = evntNm

                        self._show_poster(
                            poster_path
                        )

                        return

                except Exception:
                    pass

            # --------------------------------------------------------
            # Dummy
            # --------------------------------------------------------

            if not self._show_dummy(
                evntNm
            ):

                self.instance.hide()

            # --------------------------------------------------------
            # Download disabled
            # --------------------------------------------------------

            if not self._is_ondemand_enabled():
                return

            # --------------------------------------------------------
            # Prevent duplicate download.
            # --------------------------------------------------------

            download_key = (
                build_poster_download_key(
                    evntNm
                )
            )

            if not try_mark_poster_download_active(
                download_key
            ):

                logout(
                    "download already active: {}".format(
                        evntNm
                    )
                )

                return

            # --------------------------------------------------------
            # Worker
            # --------------------------------------------------------

            self._start_download(
                evntNm,
                poster_path,
                download_key,
                current_token
            )

        except Exception as err:

            logout(
                "changed error={}".format(
                    err
                )
            )

            try:
                self.instance.hide()
            except Exception:
                pass