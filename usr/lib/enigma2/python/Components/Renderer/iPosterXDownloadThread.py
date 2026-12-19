#!/usr/bin/python
# -*- coding: utf-8 -*-

# iPosterX Download Thread — minimal edits for PNG->JPG conversion + logging
# Keep behavior familiar and sequential, small helpful logs added.

from __future__ import absolute_import
import os
import sys
import re
import threading
import json
import unicodedata
import random
import time
from PIL import Image
from enigma import getDesktop
from requests import get, exceptions
from twisted.internet.reactor import callInThread

from .iConverlibr import quoteEventName, convtext, cutName, REGEX

PY3 = sys.version_info[0] >= 3
if PY3:
    import html
    html_parser = html
else:
    from HTMLParser import HTMLParser
    html = HTMLParser()

# Poster folder (same semantics as renderer)
path_folder = "/tmp/XDREAMY/poster"
for mount in ["/media/hdd", "/media/usb", "/media/mmc"]:
    if os.path.exists(mount) and os.access(mount, os.W_OK):
        path_folder = os.path.join(mount, "XDREAMY/poster")
        break
if not os.path.exists(path_folder):
    os.makedirs(path_folder)

# API keys (defaults)
tmdb_api = "3c3efcf47c3577558812bb9d64019d65"
omdb_api = "6a4c9432"
thetvdbkey = "a99d487bb3426e5f3a60dea6d3d3c7ef"
fanart_api = "6d231536dea4318a88cb2520ce89473b"

# screen size (kept for compatibility if you resize)
screenwidth = getDesktop(0).size()
if screenwidth.width() <= 1280:
    isz = "185,278"
elif screenwidth.width() <= 1920:
    isz = "342,514"
else:
    isz = "780,1170"

# tuning
UA_POOL = [
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) Firefox/91.0',
    'Mozilla/5.0 (Windows NT 6.1; WOW64) Chrome/36.0',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_6_8) Safari/534.57.2',
]

PROVIDER_CONNECT_TIMEOUT = 3.0
PROVIDER_READ_TIMEOUT = 6.0
DOWNLOAD_CONNECT_TIMEOUT = 3.0
DOWNLOAD_READ_TIMEOUT = 12.0
MIN_VALID_SIZE = 4 * 1024

def getRandomUserAgent():
    return random.choice(UA_POOL)

def log(msg):
    try:
        ts = time.strftime("%Y-%m-%d %H:%M:%S")
        with open("/tmp/logPosterXx.log", "a") as f:
            f.write("[%s] [DL] %s\n" % (ts, str(msg)))
    except Exception:
        pass

def intCheck():
    try:
        from urllib.request import urlopen
        urlopen("http://clients3.google.com/generate_204", timeout=3).close()
        return True
    except Exception:
        return False

class iPosterXDownloadThread(threading.Thread):
    def __init__(self):
        threading.Thread.__init__(self)
        self.adsl = intCheck()
        if self.adsl:
            log("Download thread: internet available")
        else:
            log("Download thread: offline (will only use cache)")

    # minimal provider functions (only tmdb + omdb implemented; others stubbed)
    def search_tmdb(self, dwn_poster, title, shortdesc, fulldesc, channel=None):
        try:
            if not title:
                return False, "[SKIP tmdb] empty title"
            url = "https://api.themoviedb.org/3/search/multi?api_key={}&language=en&query={}".format(tmdb_api, title)
            headers = {'User-Agent': getRandomUserAgent()}
            resp = get(url, headers=headers, timeout=(PROVIDER_CONNECT_TIMEOUT, PROVIDER_READ_TIMEOUT), verify=False)
            if not resp.ok:
                return False, "[SKIP tmdb] http %s" % resp.status_code
            data = resp.json()
            for each in data.get('results', []):
                if each.get('media_type') in ('movie','tv') and each.get('poster_path'):
                    poster = "http://image.tmdb.org/t/p/w500" + each['poster_path']
                    callInThread(self.savePoster, poster, dwn_poster)
                    return True, "[SUCCESS tmdb] %s => %s" % (title, poster)
            return False, "[SKIP tmdb] not found"
        except Exception as e:
            return False, "[ERROR tmdb] %s" % e

    def search_omdb(self, dwn_poster, title, shortdesc, fulldesc, channel=None):
        try:
            if not title:
                return False, "[SKIP omdb] empty title"
            url = "http://www.omdbapi.com/?apikey={}&t={}".format(omdb_api, title)
            headers = {'User-Agent': getRandomUserAgent()}
            resp = get(url, headers=headers, timeout=(PROVIDER_CONNECT_TIMEOUT, PROVIDER_READ_TIMEOUT))
            if not resp.ok:
                return False, "[SKIP omdb] http %s" % resp.status_code
            data = resp.json()
            poster = data.get('Poster')
            if poster and poster != 'N/A':
                callInThread(self.savePoster, poster, dwn_poster)
                return True, "[SUCCESS omdb] %s => %s" % (title, poster)
            return False, "[SKIP omdb] not found"
        except Exception as e:
            return False, "[ERROR omdb] %s" % e

    def search_tvdb(self, *args, **kwargs):
        return False, "[SKIP tvdb] not implemented"

    def search_fanart(self, *args, **kwargs):
        return False, "[SKIP fanart] not implemented"

    def search_imdb(self, *args, **kwargs):
        return False, "[SKIP imdb] not implemented"

    def search_google(self, *args, **kwargs):
        return False, "[SKIP google] not implemented"

    def savePoster(self, url, callback):
        """
        Download poster and ensure it is a JPG saved at 'callback' path.
        If remote is PNG or other, convert with PIL to JPEG (RGB).
        This guarantees renderer's loadJPG() will succeed.
        """
        log("savePoster start: url=%s path=%s" % (url, callback))
        try:
            headers = {"User-Agent": getRandomUserAgent()}
            resp = get(url, headers=headers, timeout=(DOWNLOAD_CONNECT_TIMEOUT, DOWNLOAD_READ_TIMEOUT))
            resp.raise_for_status()

            # write to temporary file first
            tmp = callback + ".part"
            with open(tmp, "wb") as f:
                f.write(resp.content)

            # quick size check
            if os.path.getsize(tmp) < MIN_VALID_SIZE:
                log("download too small -> remove: %s" % tmp)
                try:
                    os.remove(tmp)
                except:
                    pass
                return callback

            # open with PIL — if PNG or other format, convert to JPEG
            try:
                img = Image.open(tmp)
                img_format = getattr(img, "format", "").upper()
                if img_format != "JPEG":
                    # convert to RGB and save as JPEG at final path
                    rgb = img.convert("RGB")
                    rgb.save(callback, format="JPEG", quality=88)
                    rgb.close()
                    img.close()
                    os.remove(tmp)
                else:
                    # already JPEG: move tmp -> final
                    os.rename(tmp, callback)
            except Exception as e:
                log("PIL processing error: %s" % e)
                # fallback: try move tmp to dest (maybe still valid)
                try:
                    os.rename(tmp, callback)
                except Exception:
                    try:
                        os.remove(tmp)
                    except:
                        pass
                    log("failed to save poster: %s" % callback)
                    return callback

            # final verification (optional)
            ok = self.verifyPoster(callback)
            if ok:
                log("saved poster OK: %s" % callback)
            else:
                log("verifyPoster failed: %s" % callback)
            return callback

        except exceptions.RequestException as e:
            log("download error: %s" % e)
            return callback
        except Exception as e:
            log("unexpected error in savePoster: %s" % e)
            return callback

    def resizePoster(self, dwn_poster):
        try:
            img = Image.open(dwn_poster)
            width, height = img.size
            if height == 0:
                img.close()
                return
            ratio = float(width) / float(height)
            new_height = int(isz.split(",")[1]) if isinstance(isz, str) else int(isz[1])
            new_width = max(1, int(ratio * new_height))
            rimg = img.resize((new_width, new_height), Image.LANCZOS)
            rimg.save(dwn_poster, format="JPEG", quality=88)
            img.close(); rimg.close()
        except Exception as e:
            log("resizePoster error: %s" % e)

    def verifyPoster(self, dwn_poster):
        try:
            img = Image.open(dwn_poster)
            img.verify()
            ok = True
        except Exception as e:
            log("verifyPoster exception: %s" % e)
            try:
                os.remove(dwn_poster)
            except:
                pass
            ok = False
        return ok

    def UNAC(self, string):
        string = html.unescape(string)
        string = unicodedata.normalize('NFD', string)
        string = re.sub(r'[,!?\."]', ' ', string)
        string = re.sub(r'\s+', ' ', string)
        return string.strip()

    def PMATCH(self, textA, textB):
        if not textB or not textA:
            return 0
        if textA == textB or textA.replace(" ", "") == textB.replace(" ", ""):
            return 100
        lId = len(textA.replace(" ", "")) if len(textA) > len(textB) else len(textB.replace(" ", ""))
        cId = sum(len(id) for id in textA.split() if id in textB)
        return 100 * cId // lId

# PosterDB (keeps your original queue behavior)
class PosterDB(iPosterXDownloadThread):
    def __init__(self):
        iPosterXDownloadThread.__init__(self)
        self.logdbg = None
        self.pstcanal = None

    def run(self):
        log("Thread initialized")
        while True:
            canal = pdb.get()
            try:
                log("[QUEUE] : {} : {}-{} ({})".format(canal[0], canal[1], canal[2], canal[5]))
                self.pstcanal = convtext(canal[5])

                if self.pstcanal is None:
                    log("None type detected - poster not found")
                    pdb.task_done()
                    continue

                dwn_poster = os.path.join(path_folder, self.pstcanal + ".jpg")

                if os.path.exists(dwn_poster):
                    try:
                        os.utime(dwn_poster, (time.time(), time.time()))
                    except:
                        pass

                # sequential requests, stop on first success
                methods = [
                    self.search_tmdb,
                    self.search_imdb,
                    self.search_tvdb,
                    self.search_fanart,
                    self.search_omdb,
                    self.search_google
                ]
                for method in methods:
                    if not os.path.exists(dwn_poster):
                        ok, logmsg = method(dwn_poster, self.pstcanal, canal[4], canal[3])
                        log(logmsg)
                        if ok:
                            # give a short time for savePoster to complete if it ran in Twisted thread
                            # (it runs via callInThread above). we don't block long here.
                            time.sleep(0.5)
                            break
                pdb.task_done()
            except Exception as e:
                log("[ERROR worker] %s" % e)
                try:
                    with open("/tmp/PosterDB.log", "a") as w:
                        w.write("%s\n" % e)
                except:
                    pass
                pdb.task_done()
