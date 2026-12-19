#!/usr/bin/python
# -*- coding: utf-8 -*-
###################################
# # __author__ = "Lululla"      # #
# # __copyright__ = "AGP Team"  # #
# # __created_by__ = "MNASR"    # #
###################################
from __future__ import absolute_import, print_function

from json import load as json_load
from os import makedirs, remove
from os.path import exists, getsize, join
from threading import Thread
from datetime import datetime
from twisted.internet import reactor  # type: ignore

from enigma import ePixmap, loadJPG, eTimer, eServiceCenter  # type: ignore

# Enigma2 safely loads PNGs using loadPNG (required for transparent logos)
try:
    from enigma import loadPNG  # pyright: ignore[reportMissingImports]
except ImportError:
    loadPNG = loadJPG

from Components.Renderer.Renderer import Renderer
from Components.Sources.EventInfo import EventInfo
from Components.Sources.CurrentService import CurrentService
from Components.Sources.ServiceEvent import ServiceEvent
import NavigationInstance

from Plugins.Extensions.Aglare.api_config import cfg
from .Aglare_Utils import IMOVIE_FOLDER, COMPANY_FOLDER
from .Aglare_lib import build_search_title, clean_search_title, smart_capitalize_title, should_skip_title
from .AglareEMCBase import EMC_ROOT, EMC_INFO_FOLDER, ensure_emc_dirs, build_emc_search_title, is_video_file

if not IMOVIE_FOLDER.endswith("/"):
    IMOVIE_FOLDER += "/"

# =========================================================
# CONFIGURABLE DEBUG FLAG
# Set to True to enable logging. Log file: /tmp/aglarelog/AglareCompany.log
# =========================================================
DEBUG = True


def safe_log(msg, level="INFO"):
    if DEBUG or level in ["ERROR", "WARNING", "DEBUG"]:
        try:
            log_dir = "/tmp/aglarelog"
            if not exists(log_dir):
                makedirs(log_dir)
            with open(join(log_dir, "AglareCompany.log"), "a") as f:
                f.write("{} [{}] {}\n".format(datetime.now().strftime(
                    "%Y-%m-%d %H:%M:%S"), level.upper(), msg))
        except Exception:
            pass


class AglareCompany(Renderer):
    GUI_WIDGET = ePixmap

    def __init__(self):
        Renderer.__init__(self)
        self.storage_path = IMOVIE_FOLDER
        self.logo_path = COMPANY_FOLDER
        self.company_index = 0
        self.is_emc = False

        self.last_event = None
        self.current_image = ""
        self.current_json = ""
        self.retry_count = 0
        self.max_retries = 6
        self.retry_interval = 5000

        self.timer = eTimer()
        try:
            self.timer_conn = self.timer.timeout.connect(
                self._retry_show_or_reload)
        except AttributeError:
            self.timer.callback.append(self._retry_show_or_reload)

        if not exists(self.logo_path):
            try:
                makedirs(self.logo_path, exist_ok=True)
            except Exception:
                pass
        safe_log("AglareCompany Renderer initialized", "INFO")

    def applySkin(self, desktop, parent):
        attribs = []
        for attrib, value in self.skinAttributes:
            if attrib == "emc":
                self.is_emc = (str(value).lower() == "on")
                if self.is_emc:
                    self.storage_path = EMC_INFO_FOLDER
                    self.logo_path = COMPANY_FOLDER
                    ensure_emc_dirs(EMC_ROOT)
                    if not exists(self.logo_path):
                        try:
                            makedirs(self.logo_path, exist_ok=True)
                        except Exception:
                            pass

        for attrib, value in self.skinAttributes:
            if attrib == "emc":
                continue
            elif attrib == "path":
                self.storage_path = str(value)
                if not self.storage_path.endswith("/"):
                    self.storage_path += "/"
            elif attrib == "logopath":
                self.logo_path = str(value)
                if not exists(self.logo_path):
                    try:
                        makedirs(self.logo_path, exist_ok=True)
                    except Exception:
                        pass
            elif attrib == "company":
                try:
                    self.company_index = int(value)
                except Exception:
                    self.company_index = 0
            else:
                attribs.append((attrib, value))

        self.skinAttributes = attribs
        return Renderer.applySkin(self, desktop, parent)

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

        if self.is_emc:
            if not getattr(cfg, 'xemc_info', cfg.show_company).value:
                self.instance.hide()
                return
            self._handle_emc_changed(what)
        else:
            if not cfg.show_company.value:
                self.instance.hide()
                return
            self._handle_live_changed(what)

    def _handle_emc_changed(self, what):
        safe_log("EMC Mode triggered in changed()", "DEBUG")
        if what and what[0] == self.CHANGED_CLEAR:
            self.last_event = None
            self.current_image = ""
            self.current_json = ""
            self.retry_count = 0
            if self.timer.isActive():
                self.timer.stop()
            self.instance.hide()
            return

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

            if movie_path == self.last_event:
                return

            self.last_event = movie_path
            self.instance.hide()

            title = build_emc_search_title(movie_path)
            self.current_json = join(self.storage_path, "%s.json" % title)
            self.retry_count = 0
            self._load_or_retry()

        except Exception as e:
            safe_log("AglareCompany EMC error: {}".format(str(e)), "ERROR")
            self.instance.hide()

    def _handle_live_changed(self, what):
        if what is None or (what and what[0] == self.CHANGED_CLEAR):
            self.last_event = None
            self.current_image = ""
            self.current_json = ""
            self.retry_count = 0
            if self.timer.isActive():
                self.timer.stop()
            self.instance.hide()
            return

        self.event = getattr(self.source, "event", None)
        if not self.event:
            self.last_event = None
            if self.timer.isActive():
                self.timer.stop()
            self.instance.hide()
            return

        name = self.event.getEventName()
        begin = self.event.getBeginTime()
        if not name or begin is None:
            self.last_event = None
            if self.timer.isActive():
                self.timer.stop()
            self.instance.hide()
            return

        current_event_hash = name + str(begin)
        if current_event_hash != self.last_event:
            self.last_event = current_event_hash
            if self.timer.isActive():
                self.timer.stop()
            self.instance.hide()

            short_desc = self.event.getShortDescription() or ""
            ext_desc = self.event.getExtendedDescription() or ""

            clean_title = self.get_search_title(
                name.replace('\xc2\x86', '').replace('\xc2\x87', ''),
                short_desc,
                ext_desc
            )

            skip_title, skip_word = should_skip_title(clean_title)
            if skip_title:
                safe_log("AglareCompany skipping title: original='{}' | matched='{}'".format(
                    name, skip_word), "DEBUG")
                self.instance.hide()
                return

            self.current_json = join(
                self.storage_path, "{}.json".format(clean_title))
            self.retry_count = 0
            self._load_or_retry()

    def _safe_filename(self, text):
        try:
            name = str(text or "").strip()
            if not name:
                return ""
            for ch in ['/', '\\', ':', '*', '?', '"', '<', '>', '|', "'"]:
                name = name.replace(
                    ch, "_" if ch in ['/', '\\', ':', '*', '|'] else "")
            return " ".join(name.split())
        except Exception:
            return ""

    def _load_or_retry(self):
        try:
            if not exists(self.current_json) or getsize(self.current_json) <= 0:
                self._retry_later()
                return

            with open(self.current_json, "r") as f:
                data = json_load(f)

            raw_companies_list = data.get("production_companies") or []
            companies_list = [
                c for c in raw_companies_list if c.get("logo_path")]

            if len(companies_list) <= self.company_index:
                self.instance.hide()
                return

            company_item = companies_list[self.company_index]
            logo_path = str(company_item.get("logo_path") or "").strip()
            if not logo_path or logo_path.lower() == "none":
                self.instance.hide()
                return

            company_name = str(company_item.get("name") or "").strip()
            safe_company = self._safe_filename(company_name)
            if not safe_company:
                self.instance.hide()
                return

            ext = ".png" if logo_path.lower().endswith(".png") else ".jpg"
            self.current_image = join(
                self.logo_path, "%s%s" % (safe_company, ext))

            alt_ext = ".jpg" if ext == ".png" else ".png"
            alt_image = join(self.logo_path, "%s%s" % (safe_company, alt_ext))
            if exists(alt_image):
                try:
                    remove(alt_image)
                except Exception:
                    pass

            if exists(self.current_image) and getsize(self.current_image) > 100:
                self._show_image(self.current_image)
                return

            image_url = "https://image.tmdb.org/t/p/w300%s" % logo_path
            Thread(target=self._download_image, args=(
                image_url, self.current_image), daemon=True).start()

        except Exception as e:
            safe_log("AglareCompany load error: {}".format(str(e)), "ERROR")
            self._retry_later()

    def _retry_later(self):
        self.retry_count += 1
        if self.retry_count < self.max_retries:
            if self.timer.isActive():
                self.timer.stop()
            self.timer.start(self.retry_interval, True)
        else:
            self.instance.hide()

    def _retry_show_or_reload(self):
        self._load_or_retry()

    def _process_image_background(self, image_path):
        """Uses Python PIL to replace transparent backgrounds with solid white"""
        try:
            from PIL import Image  # type: ignore
            with Image.open(image_path) as img:
                if img.mode in ('RGBA', 'LA') or (img.mode == 'P' and 'transparency' in img.info):
                    img = img.convert("RGBA")
                    # Create a solid white background image
                    bg = Image.new('RGBA', img.size, (255, 255, 255, 255))
                    # Paste the transparent logo on top of the white background
                    bg.paste(img, mask=img)
                    # Convert down to RGB to permanently drop the alpha channel
                    bg = bg.convert('RGB')
                    bg.save(image_path)
                    safe_log("Added white background to transparent PNG: {}".format(
                        image_path), "DEBUG")
        except Exception as e:
            safe_log("Image background processing skipped or failed: {}".format(
                str(e)), "DEBUG")

    def _download_image(self, url, image_file):
        try:
            import urllib.request
            req = urllib.request.Request(
                url, headers={'User-Agent': 'Mozilla/5.0'})
            data = urllib.request.urlopen(req, timeout=10).read()
            with open(image_file, "wb") as f:
                f.write(data)

            safe_log("Download completed. Saved to: '{}'".format(
                image_file), "DEBUG")

            # ---> Apply White Background Fix <---
            self._process_image_background(image_file)

            self.retry_count = 0
            try:
                reactor.callFromThread(self.timer.start, 100, True)
            except Exception:
                self.timer.start(100, True)

        except Exception as e:
            safe_log("AglareCompany image download error: {}".format(
                str(e)), "ERROR")
            if exists(image_file):
                try:
                    remove(image_file)
                except Exception:
                    pass
            try:
                reactor.callFromThread(self._retry_later)
            except Exception:
                self._retry_later()

    def _show_image(self, image_file):
        try:
            if exists(image_file) and getsize(image_file) > 100:
                if image_file.lower().endswith('.png'):
                    pix = loadPNG(image_file)
                else:
                    pix = loadJPG(image_file)

                if pix:
                    self.instance.setPixmap(pix)
                    self.instance.setScale(1)
                    self.instance.show()
                else:
                    self.instance.hide()
            else:
                self.instance.hide()
        except Exception as e:
            safe_log("AglareCompany show image error: {}".format(str(e)), "ERROR")
            self.instance.hide()
