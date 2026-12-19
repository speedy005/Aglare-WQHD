#!/usr/bin/python
# -*- coding: utf-8 -*-
###################################
# # __author__ = "Lululla"      # #
# # __copyright__ = "AGP Team"  # #
# # __created_by__ = "MNASR"    # #
###################################
from __future__ import absolute_import, print_function

from json import load as json_load
from os.path import exists, getsize, join
from os import makedirs
from datetime import datetime

from enigma import eLabel, eTimer, eServiceCenter  # type: ignore
from Components.Renderer.Renderer import Renderer
from Components.Sources.EventInfo import EventInfo
from Components.Sources.CurrentService import CurrentService
from Components.Sources.ServiceEvent import ServiceEvent
import NavigationInstance

from Plugins.Extensions.Aglare.api_config import cfg
from .Aglare_Utils import IMOVIE_FOLDER
from .Aglare_lib import build_search_title, clean_search_title, smart_capitalize_title, should_skip_title
from .AglareEMCBase import EMC_ROOT, EMC_INFO_FOLDER, ensure_emc_dirs, build_emc_search_title, is_video_file

if not IMOVIE_FOLDER.endswith("/"):
    IMOVIE_FOLDER += "/"

# =========================================================
# CONFIGURABLE DEBUG FLAG
# Set to True to enable logging. Log file: /tmp/aglarelog/AglareCastInfo.log
# =========================================================
DEBUG = True


def safe_log(msg, level="INFO"):
    if DEBUG or level in ["ERROR", "WARNING"]:
        try:
            log_dir = "/tmp/aglarelog"
            if not exists(log_dir):
                makedirs(log_dir)
            with open(join(log_dir, "AglareCastInfo.log"), "a") as f:
                f.write("{} [{}] {}\n".format(datetime.now().strftime(
                    "%Y-%m-%d %H:%M:%S"), level.upper(), msg))
        except Exception:
            pass


class AglareCastInfo(Renderer):
    GUI_WIDGET = eLabel

    def __init__(self):
        Renderer.__init__(self)
        self.storage_path = IMOVIE_FOLDER
        self.cast_index = 0
        self.display_mode = "full"  # "full", "name", "character"
        self.is_emc = False

        self.last_event = None
        self.current_json = ""
        self.retry_count = 0
        self.max_retries = 6
        self.retry_interval = 3000

        self.timer = eTimer()
        try:
            self.timer_conn = self.timer.timeout.connect(self._load_or_retry)
        except AttributeError:
            self.timer.callback.append(self._load_or_retry)

    def applySkin(self, desktop, parent):
        attribs = []
        for attrib, value in self.skinAttributes:
            if attrib == "emc":
                self.is_emc = (str(value).lower() == "on")
                if self.is_emc:
                    self.storage_path = EMC_INFO_FOLDER
                    ensure_emc_dirs(EMC_ROOT)

        for attrib, value in self.skinAttributes:
            if attrib == "emc":
                continue
            elif attrib == "path":
                self.storage_path = str(value)
                if not self.storage_path.endswith("/"):
                    self.storage_path += "/"
                if not exists(self.storage_path):
                    try:
                        makedirs(self.storage_path, exist_ok=True)
                    except Exception:
                        pass
            elif attrib == "cast":
                try:
                    self.cast_index = int(value)
                except Exception:
                    self.cast_index = 0
            elif attrib == "display":
                self.display_mode = str(value).strip().lower()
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
            if not cfg.xemc_cast.value:
                self._clear_display()
                return
            self._handle_emc_changed(what)
        else:
            if not cfg.show_cast_info.value:
                self._clear_display()
                return
            self._handle_live_changed(what)

    def _clear_display(self):
        self.text = ""
        try:
            if self.timer.isActive():
                self.timer.stop()
        except Exception:
            pass
        if self.instance:
            self.instance.setText("")
            self.instance.hide()

    def _handle_emc_changed(self, what):
        if what and what[0] == self.CHANGED_CLEAR:
            self.last_event = None
            self.current_json = ""
            self.retry_count = 0
            self._clear_display()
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
                self._clear_display()
                return

            if movie_path == self.last_event:
                return

            self.last_event = movie_path
            self._clear_display()

            title = build_emc_search_title(movie_path)
            self.current_json = join(self.storage_path, "%s.json" % title)
            self.retry_count = 0
            self._load_or_retry()

        except Exception as e:
            safe_log("AglareCastInfo EMC error: {}".format(str(e)), "ERROR")
            self._clear_display()

    def _handle_live_changed(self, what):
        if what is None or (what and what[0] == self.CHANGED_CLEAR):
            self.last_event = None
            self.current_json = ""
            self.retry_count = 0
            self._clear_display()
            return

        self.event = getattr(self.source, "event", None)
        if not self.event:
            self.last_event = None
            self._clear_display()
            return

        name = self.event.getEventName()
        begin = self.event.getBeginTime()
        if not name or begin is None:
            self.last_event = None
            self._clear_display()
            return

        current_event_hash = name + str(begin)
        if current_event_hash != self.last_event:
            self.last_event = current_event_hash
            self._clear_display()

            short_desc = self.event.getShortDescription() or ""
            ext_desc = self.event.getExtendedDescription() or ""

            clean_title = self.get_search_title(
                name.replace('\xc2\x86', '').replace('\xc2\x87', ''),
                short_desc,
                ext_desc
            )

            skip_title, skip_word = should_skip_title(clean_title)
            if skip_title:
                safe_log("AglareCastInfo skipping title: original='{}' | matched='{}'".format(
                    name, skip_word), "INFO")
                return

            self.current_json = join(
                self.storage_path, "{}.json".format(clean_title))
            self.retry_count = 0
            self._load_or_retry()

    def _load_or_retry(self):
        try:
            if not exists(self.current_json) or getsize(self.current_json) <= 0:
                self._retry_later()
                return

            with open(self.current_json, "r") as f:
                data = json_load(f)

            cast_list = ((data.get("credits") or {}).get(
                "cast")) or data.get("cast") or []
            if len(cast_list) <= self.cast_index:
                self._clear_display()
                return

            cast_item = cast_list[self.cast_index]
            actor_name = str(cast_item.get("name") or "").strip()
            character_name = str(cast_item.get("character") or "").strip()

            if not actor_name and not character_name:
                self._clear_display()
                return

            if self.display_mode == "name":
                out_text = actor_name
            elif self.display_mode == "character":
                out_text = character_name
            else:
                if actor_name and character_name:
                    out_text = "{} as {}".format(actor_name, character_name)
                else:
                    out_text = actor_name or character_name

            self.text = out_text
            self.instance.setText(out_text)
            self.instance.show()

        except Exception as e:
            safe_log("AglareCastInfo load error: {}".format(str(e)), "ERROR")
            self._retry_later()

    def _retry_later(self):
        self.retry_count += 1
        if self.retry_count < self.max_retries:
            if self.timer.isActive():
                self.timer.stop()
            self.timer.start(self.retry_interval, True)
        else:
            self._clear_display()
