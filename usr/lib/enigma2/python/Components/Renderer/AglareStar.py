#!/usr/bin/python
# -*- coding: utf-8 -*-
###################################
# # __author__ = "Lululla"      # #
# # __copyright__ = "AGP Team"  # #
# # __modified_by__ = "MNASR"   # #
###################################
from __future__ import absolute_import, print_function
"""
AGLARE Star renderer - cache only mode
Reads rating from cached JSON in IMOVIE_FOLDER or EMC_INFO_FOLDER and renders one-widget stars.
Supports ChannelSelection, infobar now/next, EPG-style screens, and Enhanced Movie Center.
"""

from json import load as json_load
from os import remove, makedirs
from os.path import exists, getsize, join
from threading import Lock
from re import sub
from datetime import datetime
import urllib3

from Components.Renderer.Renderer import Renderer
from Components.VariableValue import VariableValue

from enigma import eEPGCache, eSlider, eTimer, loadPNG, loadJPG, eServiceCenter  # type: ignore
from Components.Sources.Event import Event
from Components.Sources.EventInfo import EventInfo
from Components.Sources.CurrentService import CurrentService
from Components.Sources.ServiceEvent import ServiceEvent
import NavigationInstance
from ServiceReference import ServiceReference

from Plugins.Extensions.Aglare.api_config import cfg
from .Aglare_Utils import IMOVIE_FOLDER
from .Aglare_lib import build_search_title, clean_search_title, smart_capitalize_title, should_skip_title
from .AglareEMCBase import EMC_ROOT, EMC_INFO_FOLDER, ensure_emc_dirs, build_emc_search_title, is_video_file

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

if not IMOVIE_FOLDER.endswith("/"):
    IMOVIE_FOLDER += "/"

epgcache = eEPGCache.getInstance()
epgcache.load()

# =================================================================
# CONFIGURABLE DEBUG FLAG
# Set to True to enable logging. Log file: /tmp/aglarelog/AglareStar.log
# =================================================================
DEBUG = True


def safe_log(msg, level="INFO"):
    """Dedicated logger that writes directly to /tmp/aglarelog/AglareStar.log"""
    if DEBUG or level == "ERROR":
        try:
            log_dir = "/tmp/aglarelog"
            if not exists(log_dir):
                makedirs(log_dir)
            with open(join(log_dir, "AglareStar.log"), "a") as f:
                f.write("{} [{}] {}\n".format(datetime.now().strftime(
                    "%Y-%m-%d %H:%M:%S"), level.upper(), msg))
        except Exception:
            pass


class AglareStar(VariableValue, Renderer):
    GUI_WIDGET = eSlider
    sources = ["Service", "ServiceEvent"]

    def __init__(self):
        Renderer.__init__(self)
        VariableValue.__init__(self)

        self.lock = Lock()
        self.__start = 0
        self.__end = 100
        self.epgcache = eEPGCache.getInstance()

        self.pxmp = None
        self.szX = 200
        self.szY = 20

        self.storage_path = IMOVIE_FOLDER
        self.is_emc = False
        self.current_key = None

        self.pending_info_file = ""
        self.pending_title = ""
        self.retry_count = 0
        self.max_retries = 6
        self.retry_interval_ms = 5000

        self.nxts = 0
        self.canal = [None] * 6
        self.oldCanal = None
        self.last_channel = None

        self.adsl = True

        self._json_timer = eTimer()
        try:
            self._json_timer_conn = self._json_timer.timeout.connect(
                self._retry_json_read)
        except AttributeError:
            self._json_timer.callback.append(self._retry_json_read)

        safe_log("AglareStar Renderer initialized", "INFO")

    def get_search_title(self, title, shortdesc="", fulldesc=""):
        try:
            result = build_search_title(
                title or "", shortdesc or "", fulldesc or "")
            return smart_capitalize_title(result)
        except Exception:
            return smart_capitalize_title(clean_search_title(title or ""))

    def _get_skin_star_background(self):
        # Hardcoded to the plugin folder
        return "/usr/lib/enigma2/python/Plugins/Extensions/Aglare/stars/star_back.png"

    def _get_skin_filled_pixmap(self):
        # Respect absolute paths explicitly declared in the skin XML
        if getattr(self, "pxmp", None) and str(self.pxmp).startswith("/"):
            return self.pxmp

        # Otherwise, force the hardcoded plugin folder path
        return "/usr/lib/enigma2/python/Plugins/Extensions/Aglare/stars/star.png"

    def _hide_star(self):
        try:
            if self.instance:
                self.instance.hide()
        except Exception:
            pass

    def _reset_star(self):
        try:
            if self.instance:
                self.instance.setRange(0, 100)
                self.instance.setValue(0)
                self.instance.hide()
        except Exception:
            pass

    def applySkin(self, desktop, screen):
        attribs = []

        # Pass 1: Identify if this is an EMC widget
        for attrib, value in self.skinAttributes:
            if attrib == "emc":
                self.is_emc = (str(value).lower() == "on")
                if self.is_emc:
                    self.storage_path = EMC_INFO_FOLDER
                    ensure_emc_dirs(EMC_ROOT)

        # Pass 2: Apply standard attributes
        for attrib, value in self.skinAttributes:
            if attrib == 'emc':
                continue
            elif attrib == 'size':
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
                try:
                    if not exists(self.storage_path):
                        makedirs(self.storage_path, exist_ok=True)
                except Exception as e:
                    safe_log("Failed to create star path {}: {}".format(
                        self.storage_path, str(e)), "ERROR")
            else:
                attribs.append((attrib, value))

        self.skinAttributes = attribs
        return Renderer.applySkin(self, desktop, screen)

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

    def changed(self, what):
        if not self.instance:
            return

        if what[0] == self.CHANGED_CLEAR:
            if self._json_timer.isActive():
                self._json_timer.stop()
            self.oldCanal = None
            self.current_key = None
            self.pending_info_file = ""
            self.pending_title = ""
            self._reset_star()
            return

        if self.is_emc:
            if not cfg.xemc_star.value:
                if self._json_timer.isActive():
                    self._json_timer.stop()
                self._hide_star()
                return
            self._handle_emc_changed()
        else:
            if not cfg.show_stars.value:
                if self._json_timer.isActive():
                    self._json_timer.stop()
                self._hide_star()
                return
            self._handle_live_changed()

    def _handle_emc_changed(self):
        source = self.source
        service = None
        movie_path = None
        service_handler = eServiceCenter.getInstance()

        try:
            if hasattr(source, "__class__"):
                class_name = source.__class__.__name__

                if class_name == "EMCServiceEvent":
                    service = getattr(source, "service", None)
                    if service:
                        try:
                            movie_path = service.getPath()
                        except Exception:
                            movie_path = None

                elif class_name == "EMCCurrentService":
                    try:
                        service = source.getCurrentService()
                    except Exception:
                        service = None
                    if service:
                        try:
                            movie_path = service.getPath()
                        except Exception:
                            movie_path = None

            if not movie_path:
                if isinstance(source, ServiceEvent):
                    service = source.getCurrentService()
                    movie_path = service.getPath() if service else None
                elif isinstance(source, CurrentService):
                    service = source.getCurrentServiceRef()
                    movie_path = service.getPath() if service else None
                elif isinstance(source, EventInfo):
                    service = NavigationInstance.instance.getCurrentlyPlayingServiceReference()
                    movie_path = service.getPath() if service else None

            if not movie_path:
                service = NavigationInstance.instance.getCurrentlyPlayingServiceReference()
                if service:
                    info = service_handler.info(service)
                    if info:
                        movie_path = service.getPath()

            if not movie_path or not is_video_file(movie_path):
                self._hide_star()
                return

            if movie_path == getattr(self, "current_key", None):
                return

            self.current_key = movie_path
            self._reset_star()

            self.pending_title = build_emc_search_title(movie_path)
            base = self.storage_path if str(self.storage_path).endswith(
                "/") else str(self.storage_path) + "/"
            self.pending_info_file = "{}{}.json".format(
                base, self.pending_title)
            self.retry_count = 0

            self._start_json_retry()

        except Exception as e:
            safe_log("AglareStar EMC infos error: {}".format(str(e)), "ERROR")
            self._hide_star()

    def _handle_live_changed(self):
        try:
            if not self._resolve_event_from_source() or not self.canal[5]:
                self.oldCanal = None
                self._hide_star()
                return

            curCanal = "%s-%s-%s" % (self.nxts, self.canal[1], self.canal[2])
            if curCanal == self.oldCanal:
                return

            self.oldCanal = curCanal
            self.last_channel = self.canal[2]
            self._reset_star()
            self.pending_title = self.get_search_title(
                self.canal[5], self.canal[4], self.canal[3])

            skip_title, skip_word = should_skip_title(self.pending_title)
            if skip_title:
                safe_log("AglareStar skipping title: original='{}' | matched='{}'".format(
                    self.canal[2], skip_word))
                self._hide_star()
                return

            base = self.storage_path if str(self.storage_path).endswith(
                "/") else str(self.storage_path) + "/"
            self.pending_info_file = "{}{}.json".format(
                base, self.pending_title)
            self.retry_count = 0

            self._start_json_retry()

        except Exception as e:
            safe_log("AglareStar live infos error: {}".format(str(e)), "ERROR")
            self.oldCanal = None

    def _start_json_retry(self):
        if self._json_timer.isActive():
            self._json_timer.stop()
        self._json_timer.start(100, True)

    def _retry_json_read(self):
        try:
            if not self.instance:
                return

            if self.is_emc:
                current_title = getattr(self, "current_key", None)
            else:
                current_title = self.canal[2] if self.canal and len(
                    self.canal) > 2 else self.last_channel

            if not current_title:
                self.retry_count += 1
                if self.retry_count < self.max_retries:
                    self._json_timer.start(self.retry_interval_ms, True)
                else:
                    self._hide_star()
                return

            info_file = self.pending_info_file
            if not info_file:
                self._hide_star()
                return

            if exists(info_file):
                try:
                    if getsize(info_file) > 0:
                        with open(info_file, "r") as f:
                            data = json_load(f)
                        self.process_data(data)
                        return
                except Exception as e:
                    safe_log("AglareStar invalid json, removing: {} | error={}".format(
                        info_file, str(e)), "WARNING")
                    try:
                        remove(info_file)
                    except Exception:
                        pass

            self._hide_star()
            self.retry_count += 1
            if self.retry_count < self.max_retries:
                self._json_timer.start(self.retry_interval_ms, True)
            else:
                self._hide_star()

        except Exception as e:
            safe_log("AglareStar _retry_json_read error: {}".format(
                str(e)), "ERROR")
            self._hide_star()

    def process_data(self, data):
        try:
            self._delayed_ui_update(data)
        except Exception as e:
            safe_log("AglareStar process_data error: {}".format(str(e)), "ERROR")

    def _load_image_robustly(self, path):
        """Safely loads an image, handling PNG/JPG differences for older boxes"""
        if not path or not exists(path):
            return None

        if path.lower().endswith(".png"):
            return loadPNG(path)
        return loadJPG(path)

    def _delayed_ui_update(self, data):
        try:
            if not self.instance:
                return

            if self.is_emc:
                current_title = getattr(self, "current_key", None)
                if not current_title:
                    return
            else:
                current_title = self.canal[2] if self.canal and len(
                    self.canal) > 2 else self.last_channel
                if not current_title or current_title != self.last_channel:
                    return

            rating = data.get('vote_average', 0)

            if not rating and data.get('imdbRating') not in (None, '', 'N/A'):
                try:
                    rating = float(data.get('imdbRating'))
                except Exception:
                    rating = 0

            try:
                rtng = min(int(float(rating) * 10), 100) if rating else 0
            except Exception:
                rtng = 0

            if rtng <= 0:
                self._hide_star()
                return

            if rtng > 100:
                rtng = 100

            filled_pix = self._get_skin_filled_pixmap()
            background_pix = self._get_skin_star_background()

            img_fill = self._load_image_robustly(filled_pix)
            img_bg = self._load_image_robustly(background_pix)

            if not img_fill:
                safe_log(
                    "Aborting star drawing because filled pixmap is missing", "ERROR")
                self._hide_star()
                return

            with self.lock:
                self.instance.setRange(0, 100)

                # --- FIX: Force OpenBH to honor transparency ---
                if hasattr(self.instance, "setTransparent"):
                    try:
                        self.instance.setTransparent(True)
                    except Exception:
                        pass

                # Apply explicit alphatest blend modes (1 = BLEND)
                if hasattr(self.instance, "setAlphatest"):
                    try:
                        self.instance.setAlphatest(1)  # ALPHATEST_BLEND
                    except Exception:
                        try:
                            self.instance.setAlphatest(2)
                        except Exception:
                            pass

                self.instance.setPixmap(img_fill)

                # Some OpenATV/Enigma2 cores support setBackgroundPixmap on eSlider, some don't
                if img_bg and hasattr(self.instance, "setBackgroundPixmap"):
                    try:
                        self.instance.setBackgroundPixmap(img_bg)
                    except Exception:
                        pass

                self.instance.setValue(rtng)
                self.instance.show()

        except Exception as e:
            safe_log("AglareStar UI update skipped: {}".format(str(e)), "ERROR")

    def postWidgetCreate(self, instance):
        if self.instance is not None:
            self.instance.setRange(self.__start, self.__end)

    def setRange(self, range):
        (self.__start, self.__end) = range
        if self.instance is not None:
            self.instance.setRange(self.__start, self.__end)

    def getRange(self):
        return self.__start, self.__end
