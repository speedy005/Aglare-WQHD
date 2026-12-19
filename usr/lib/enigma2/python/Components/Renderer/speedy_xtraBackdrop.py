# -*- coding: utf-8 -*-
# by digiteng...04.2020 - 11.2020 - 11.2021
# mod by mnasr...03.2026
# patched with guarded auto-download + logging
# <widget source="ServiceEvent" render="speedy_xtraBackdrop" position="785,75" size="300,170" zPosition="2" />

from __future__ import absolute_import
from Plugins.Extensions.speedy_xtraEvent import compat as _sxe
from Components.Renderer.Renderer import Renderer
from enigma import ePixmap, loadJPG, eServiceCenter
from Components.config import config

import os
import re
import json
import threading


from Plugins.Extensions.speedy_xtraEvent.speedy_xtraTitleHelper import *
from Plugins.Extensions.speedy_xtraEvent.speedy_xtraEventAgents import *

# --------------------------- Logfile -------------------------------
from datetime import datetime
from os import remove
from os.path import isfile

dir_path = "/tmp/speedy_xtraEvent"

try:
    if not os.path.exists(dir_path):
        os.makedirs(dir_path)
        print("Directory has been created:", dir_path)
    else:
        print("Directory already exists:", dir_path)
except Exception as e:
    print("Error creating directory:", e)

myfile = dir_path + "/backdrop.log"
if isfile(myfile):
    remove(myfile)

logstatus = "off"
if config.plugins.speedy_xtraEvent.logFiles.value == True:
    logstatus = "on"
else:
    logstatus = "off"


def write_log(msg):
    if logstatus == 'on':
        try:
            with open(myfile, "a") as log:
                log.write(datetime.now().strftime("%Y/%d/%m, %H:%M:%S.%f") + ": " + str(msg) + "\n")
        except:
            pass


def logout(data):
    if logstatus == 'on':
        write_log(data)


logout(data="start backdrop renderer")

# --------------------------- Picon paths -------------------------------
piconPath = ""
paths = (
    '/media/hdd/picon/', '/media/usb/picon/', '/media/mmc/picon/',
    '/usr/share/enigma2/picon/', '/picon/', '/media/sda1/picon/',
    '/media/sda2/picon/', '/media/sda3/picon/'
)
for path in paths:
    if os.path.isdir(path):
        piconPath = path
        break

# --------------------------- APIs -------------------------------
if config.plugins.speedy_xtraEvent.tmdbAPI.value != "":
    tmdb_api = config.plugins.speedy_xtraEvent.tmdbAPI.value
else:
    tmdb_api = ""

if config.plugins.speedy_xtraEvent.tvdbAPI.value != "":
    tvdb_api = config.plugins.speedy_xtraEvent.tvdbAPI.value
else:
    tvdb_api = ""

try:
    if config.plugins.speedy_xtraEvent.fanartAPI.value != "":
        fanart_api = config.plugins.speedy_xtraEvent.fanartAPI.value
    else:
        fanart_api = ""
except:
    fanart_api = ""

# --------------------------- Py2 / Py3 -------------------------------
try:
    import sys
    PY3 = sys.version_info[0]
    if PY3 == 3:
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
except:
    pass

try:
    import requests
except Exception as err:
    logout(data="requests import error: {}".format(err))

def get_headers():
    try:
        ua = get_random_ua()
        #logout(data="user-agent selected={}".format(ua))
        return {"User-Agent": ua}
    except Exception as err:
        logout(data="get_headers fallback error={}".format(err))
        return {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"}

headers = get_headers()
logout(data="user-agent selected={}".format(headers))

try:
    from Components.Language import language
    lang = language.getLanguage()
    lang = lang[:2]
except:
    try:
        lang = config.osd.language.value[:-3]
    except:
        lang = "en"

lang_path = _sxe.resource("speedy_xtraEvent.languages")
try:
    lng = ConfigParser()
    if PY3 == 3:
        lng.read(lang_path, encoding='utf8')
    else:
        lng.read(lang_path)
    lng.get(lang, "0")
except:
    try:
        lang = "en"
        lng = ConfigParser()
        if PY3 == 3:
            lng.read(lang_path, encoding='utf8')
        else:
            lng.read(lang_path)
    except:
        pass

pathLoc = _sxe.base_directory()

# --------------------------- global guard -------------------------------
_active_backdrop_downloads = set()
_active_backdrop_downloads_lock = threading.Lock()


def build_backdrop_download_key(title):
    try:
        return safe_str(title).lower()
    except:
        return str(title)


def try_mark_backdrop_download_active(key):
    try:
        with _active_backdrop_downloads_lock:
            if key in _active_backdrop_downloads:
                return False
            _active_backdrop_downloads.add(key)
            return True
    except Exception as err:
        logout(data="try_mark_backdrop_download_active error={}".format(err))
        return False


def unmark_backdrop_download_active(key):
    try:
        with _active_backdrop_downloads_lock:
            _active_backdrop_downloads.discard(key)
    except Exception as err:
        logout(data="unmark_backdrop_download_active error={}".format(err))


class speedy_xtraBackdrop(Renderer):
    GUI_WIDGET = ePixmap

    def __init__(self):
        Renderer.__init__(self)
        self.last_name = ""

    # --------------------------- helpers -------------------------------

    def _search_language(self):
        try:
            from Components.Language import language
            lng_code = language.getLanguage()
            return lng_code[:2]
        except:
            try:
                return config.osd.language.value[:-3]
            except:
                return "en"

    def _clean_title(self, evnt):
        try:
            name = evnt.replace('\xc2\x86', '').replace('\xc2\x87', '')
        except:
            name = evnt
        return clean_search_title(name)

    def _backdrop_dir(self):
        return "{}speedy_xtraEvent/backdrop".format(pathLoc)

    def _dummy_dir(self):
        return "{}speedy_xtraEvent/backdrop/dummy".format(pathLoc)

    def _backdrop_path(self, title):
        return "{}/{}.jpg".format(self._backdrop_dir(), title)

    def _dummy_path(self, title):
        return "{}/{}.jpg".format(self._dummy_dir(), title)

    def _ensure_dirs(self):
        try:
            if not os.path.exists(self._backdrop_dir()):
                os.makedirs(self._backdrop_dir())
        except Exception as err:
            logout(data="mkdir backdrop dir error: {}".format(err))

    def _show_backdrop(self, backdrop_path):
        try:
            if self.instance and os.path.exists(backdrop_path):
                _sxe.set_pixmap(self.instance, loadJPG(backdrop_path))
                self.instance.setScale(1)
                self.instance.show()
                logout(data="backdrop shown: {}".format(backdrop_path))
                return True
        except Exception as err:
            logout(data="show backdrop error: {}".format(err))
        return False

    def _show_dummy(self, title):
        try:
            dummy = self._dummy_path(title)
            if os.path.exists(dummy):
                _sxe.set_pixmap(self.instance, loadJPG(dummy))
                self.instance.setScale(1)
                self.instance.show()
                logout(data="dummy shown: {}".format(dummy))
                return True
        except Exception as err:
            logout(data="show dummy error: {}".format(err))
        return False

    def _is_ondemand_enabled(self):
        try:
            return config.plugins.speedy_xtraEvent.onDemandBackdropDownload.value
        except:
            return False

    def _download_file(self, url, dest):
        try:
            logout(data="download file url={}".format(url))
            r = requests.get(url, stream=True, allow_redirects=True, timeout=(5, 10), headers=headers)
            if r.status_code != 200:
                logout(data="download file bad status={}".format(r.status_code))
                return False

            with open(dest, 'wb') as f:
                f.write(r.content)

            if os.path.exists(dest) and os.path.getsize(dest) > 0:
                logout(data="download file saved={}".format(dest))
                return True

            logout(data="download file saved empty")
            try:
                os.remove(dest)
            except:
                pass
            return False

        except Exception as err:
            logout(data="download file error: {}".format(err))
            try:
                if os.path.exists(dest):
                    os.remove(dest)
            except:
                pass
            return False

    def _tmdb_download(self, title, dest):
        if not config.plugins.speedy_xtraEvent.tmdb_backdrop.value:
            logout(data="tmdb backdrop disabled")
            return False

        try:
            srch = config.plugins.speedy_xtraEvent.searchType.value
        except:
            srch = "multi"

        if not srch:
            srch = "multi"

        search_lang = self._search_language()
        queries = []

        try:
            if config.plugins.speedy_xtraEvent.searchLang.value:
                queries.append(
                    "https://api.themoviedb.org/3/search/{}?api_key={}&query={}&language={}".format(
                        srch, tmdb_api, quote(title), search_lang
                    )
                )
        except:
            pass

        queries.append(
            "https://api.themoviedb.org/3/search/{}?api_key={}&query={}".format(
                srch, tmdb_api, quote(title)
            )
        )

        if srch != "multi":
            queries.append("https://api.themoviedb.org/3/search/multi?api_key={}&query={}".format(tmdb_api, quote(title)))

        seen = set()
        for url_tmdb in queries:
            if url_tmdb in seen:
                continue
            seen.add(url_tmdb)
            try:
                logout(data="[TMDB] query={}".format(url_tmdb))
                data = requests.get(url_tmdb, timeout=(5, 10), headers=headers).json()
                results = data.get("results", [])
                if not results:
                    logout(data="[TMDB] no results")
                    continue

                backdrop = results[0].get("backdrop_path")
                logout(data="[TMDB] backdrop={}".format(backdrop))
                if backdrop:
                    b_size = config.plugins.speedy_xtraEvent.TMDBbackdropsize.value
                    img_url = "https://image.tmdb.org/t/p/{}{}".format(b_size, backdrop)
                    if self._download_file(img_url, dest):
                        logout(data="[TMDB] success")
                        return True
            except Exception as err:
                logout(data="[TMDB] error: {}".format(err))

        return False

    def _tvdb_download(self, title, dest):
        if not config.plugins.speedy_xtraEvent.tvdb_backdrop.value:
            logout(data="tvdb backdrop disabled")
            return False

        try:
            url_tvdb = "https://thetvdb.com/api/GetSeries.php?seriesname={}".format(quote(title))
            logout(data="[TVDB] search={}".format(url_tvdb))
            url_read = requests.get(url_tvdb, timeout=(5, 10), headers=headers).text
            ids = re.findall('<seriesid>(.*?)</seriesid>', url_read)
            if not ids:
                logout(data="[TVDB] no series id")
                return False

            series_id = ids[0]
            search_lang = self._search_language()
            url_tvdb = "https://thetvdb.com/api/{}/series/{}/{}".format(tvdb_api, series_id, search_lang)
            logout(data="[TVDB] data={}".format(url_tvdb))
            url_read = requests.get(url_tvdb, timeout=(5, 10), headers=headers).text
            backdrops = re.findall('<fanart>(.*?)</fanart>', url_read)
            if not backdrops:
                logout(data="[TVDB] no fanart field")
                return False

            backdrop = backdrops[0]
            if not backdrop:
                logout(data="[TVDB] empty fanart field")
                return False

            img_url = "https://artworks.thetvdb.com/banners/{}".format(backdrop)
            try:
                if config.plugins.speedy_xtraEvent.TVDBbackdropsize.value == "thumbnail":
                    img_url = img_url.replace(".jpg", "_t.jpg")
            except:
                pass

            if self._download_file(img_url, dest):
                logout(data="[TVDB] success")
                return True

        except Exception as err:
            logout(data="[TVDB] error: {}".format(err))

        return False

    def _extra_download(self, title, dest):
        if not config.plugins.speedy_xtraEvent.extra.value:
            logout(data="extra backdrop disabled")
            return False
        # keep placeholder for exact old plugin order
        return False

    def _extra2_download(self, title, dest):
        if not config.plugins.speedy_xtraEvent.extra2.value:
            logout(data="extra2 backdrop disabled")
            return False
        # keep placeholder for exact old plugin order
        return False

    def _download_backdrop(self, title, dest):
        logout(data="auto download start title={}".format(title))
        logout(data="auto download dest={}".format(dest))

        try:
            if should_skip_event(title):
                logout(data="backdrop skip event={}".format(title))
                return
        except Exception as err:
            logout(data="backdrop skip check error={}".format(err))

        self._ensure_dirs()

        if os.path.exists(dest):
            logout(data="backdrop already exists, skip download")
            return

        ok = False

        # same provider order style as backdrop bulk logic:
        # EXTRA -> TMDB -> TVDB -> EXTRA2
        if not ok:
            try:
                ok = self._extra_download(title, dest)
            except Exception as err:
                logout(data="extra outer error: {}".format(err))

        if not ok:
            try:
                ok = self._tmdb_download(title, dest)
            except Exception as err:
                logout(data="tmdb outer error: {}".format(err))

        if not ok:
            try:
                ok = self._tvdb_download(title, dest)
            except Exception as err:
                logout(data="tvdb outer error: {}".format(err))

        if not ok:
            try:
                ok = self._extra2_download(title, dest)
            except Exception as err:
                logout(data="extra2 outer error: {}".format(err))

        if ok:
            logout(data="auto download success for {}".format(title))
        else:
            logout(data="auto download failed for {}".format(title))

    # --------------------------- renderer -------------------------------

    def changed(self, what):
        logout(data="changed called")
        try:
            logout(data="changed what={}".format(what))
        except:
            pass

        if not self.instance:
            logout(data="no instance")
            return

        if what[0] == self.CHANGED_CLEAR:
            logout(data="changed clear")
            self.instance.hide()
            return

        evnt = ''
        pstrNm = ''
        evntNm = ''

        try:
            event = self.source.event
            logout(data="event={}".format(event))

            if not event:
                logout(data="no event")
                self.showPicon()
                return

            evnt = event.getEventName()
            logout(data="event raw={}".format(evnt))

            if not evnt:
                logout(data="empty event name")
                self.showPicon()
                return

            evntNm = self._clean_title(evnt)
            logout(data="event cleaned={}".format(evntNm))

            if not evntNm:
                logout(data="clean title empty")
                self.showPicon()
                return

            if should_skip_event(evntNm):
                logout(data="speedy_xtraBackdrop skipped event={}".format(evntNm))
                self.showPicon()
                return

            pstrNm = self._backdrop_path(evntNm)
            logout(data="backdrop expected path={}".format(pstrNm))
            logout(data="backdrop exists={}".format(os.path.exists(pstrNm)))

            if os.path.exists(pstrNm):
                self.last_name = evntNm
                self._show_backdrop(pstrNm)
                return

            if self._show_dummy(evntNm):
                logout(data="dummy displayed")
            else:
                logout(data="no dummy available")
                self.showPicon()

            if not self._is_ondemand_enabled():
                logout(data="speedy_xtraBackdrop on-demand backdrop download disabled")
                return

            download_key = build_backdrop_download_key(evntNm)
            if not try_mark_backdrop_download_active(download_key):
                logout(data="speedy_xtraBackdrop download already active for {}".format(evntNm))
                return

            def run_backdrop_download():
                try:
                    self._download_backdrop(evntNm, pstrNm)
                except Exception as err:
                    logout(data="run_backdrop_download error={}".format(err))
                finally:
                    unmark_backdrop_download_active(download_key)
                    logout(data="speedy_xtraBackdrop cleared active download for {}".format(evntNm))

            start_new_thread(run_backdrop_download, ())

        except Exception as err:
            logout(data="changed error={}".format(err))
            self.showPicon()
            return

    def showPicon(self):
        logout(data="show Picon")
        ref = ""
        ChNm = ""
        try:
            import NavigationInstance
            ref = NavigationInstance.instance.getCurrentlyPlayingServiceReference()
            ChNm = eServiceCenter.getInstance().info(ref).getName(ref)
            ChNm = ChNm.replace('\xc2\x86', '').replace('\xc2\x87', '')
            ChNm = ChNm.lower().replace('&', 'and').replace('+', 'plus').replace('*', 'star').replace(' ', '').replace('.', '')

            picName = "{}{}.png".format(piconPath, ChNm)
            picName = picName.strip()
            if os.path.exists(picName):
                self.instance.setScale(2)
                self.instance.setPixmapFromFile(picName)
                self.instance.setAlphatest(2)
                self.instance.show()

            elif not os.path.exists(picName):
                picName = "{}{}.png".format(piconPath, str(ref).replace(':', '_'))
                picName = picName.replace('_.png', '.png')
                if os.path.exists(picName):
                    self.instance.setScale(2)
                    self.instance.setPixmapFromFile(picName)
                    self.instance.setAlphatest(2)
                    self.instance.show()
                else:
                    picName = _sxe.resource("pic/picon_default.png")
                    self.instance.setScale(2)
                    self.instance.setPixmapFromFile(picName)
                    self.instance.setAlphatest(2)
                    self.instance.show()
        except Exception as err:
            with open("/tmp/speedy_xtra_error.log", "a+") as f:
                f.write("speedy_xtraBackdrop(Renderer) /picon, %s\n\n" % err)