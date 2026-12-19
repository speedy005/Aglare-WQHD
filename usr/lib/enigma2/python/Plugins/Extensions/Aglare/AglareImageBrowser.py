"""Aglare image browser for exploring and saving downloaded media assets."""

# pylint: disable=missing-module-docstring,missing-function-docstring,
# pylint: disable=missing-class-docstring,invalid-name,broad-exception-caught,
# pylint: disable=too-many-instance-attributes,too-many-locals,too-many-branches,
# pylint: disable=too-many-statements,line-too-long,import-error,
# pylint: disable=import-outside-toplevel,ungrouped-imports,
# pylint: disable=unused-argument,attribute-defined-outside-init,
# pylint: disable=consider-using-f-string,unspecified-encoding

import json
import os
import re
import shutil
import threading
from datetime import datetime

from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.Pixmap import Pixmap
from enigma import eEPGCache, ePicLoad, eTimer  # type: ignore
from Screens.MessageBox import MessageBox
from Screens.Screen import Screen
from .resolution_converter import pixels, screen_xml

try:
    from urllib.parse import quote
    from urllib.request import Request, urlopen
except ImportError:
    from urllib import quote

    from urllib2 import Request, urlopen  # type: ignore

from Components.config import config
from . import _
from .api_config import cfg

try:
    from Components.Renderer.Aglare_lib import (
        build_search_title,
        clean_search_title,
        quoteEventName,
        smart_capitalize_title,
        split_title_and_year,
    )
except ImportError:

    def build_search_title(t, s, f):
        return t

    def clean_search_title(t):
        return t

    def smart_capitalize_title(t):
        return t

    def split_title_and_year(t):
        return t, ""

    def quoteEventName(t):
        return quote(t)


try:
    lng = config.osd.language.value[:-3]
except Exception:
    lng = "en"

# =========================================================================================
# DEVELOPMENT LOGGER
# =========================================================================================
LOG_DIR = "/var/volatile/tmp/csslog/Aglare_download"
LOG_FILE = os.path.join(LOG_DIR, "AglareBrowser.log")


def write_log(msg):
    try:
        if not os.path.exists(LOG_DIR):
            os.makedirs(LOG_DIR, exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(
                "[{}] {}\n".format(datetime.now().strftime(
                    "%Y-%m-%d %H:%M:%S"), msg)
            )
    except Exception:
        pass


# Helper functions identical to the Renderer Thread Logic
def _extract_year(description):
    try:
        year_matches = re.findall(r"19\d{2}|20\d{2}", description)
        return year_matches[0] if year_matches else ""
    except Exception:
        return ""


def checkType(shortdesc, fulldesc):
    fd = ""
    if shortdesc and shortdesc.strip():
        fd = shortdesc.splitlines()[0]
    elif fulldesc and fulldesc.strip():
        fd = fulldesc.splitlines()[0]

    text = "{} {}".format(shortdesc or "", fulldesc or "").lower()
    tv_patterns = [
        r"\bseason\s*\d+\b",
        r"\bs\d+\s*e\d+\b",
        r"\bepisode\s*\d+\b",
        r"\bep\.?\s*\d+\b",
        r"\bج\s*\d+\b",
        r"\bح\s*\d+\b",
    ]
    movie_patterns = [r"\bfilm\b", r"\bmovie\b", r"\bcinema\b", r"\bفيلم\b"]

    srch = "multi"
    for pattern in tv_patterns:
        if re.search(pattern, text, re.IGNORECASE):
            return "tv", fd
    for pattern in movie_patterns:
        if re.search(pattern, text, re.IGNORECASE):
            return "movie", fd
    return srch, fd


class AglareImageBrowserScreen(Screen):
    skin = screen_xml("""
        <screen name="AglareImageBrowserScreen" position="center,center" size="1200,800" title="Image Browser v8.6" flags="wfNoBorder" backgroundColor="#232c39">
            <widget name="title_label" position="20,15" size="1160,40" font="Regular;30" halign="center" valign="center" foregroundColor="#FF6D00" backgroundColor="#232c39" transparent="1" />
            <widget name="event_label" position="20,60" size="1160,35" font="Regular;24" halign="center" valign="center" backgroundColor="#232c39" transparent="1" />
            <widget name="preview_image" position="300,105" size="600,450" alphatest="blend" zPosition="1" backgroundColor="#232c39" transparent="1" />
            <widget name="info_label" position="20,570" size="1160,35" font="Regular;24" halign="center" valign="center" foregroundColor="#00c8ff" backgroundColor="#232c39" transparent="1" />

            <!-- Colored buttons & extra buttons -->
            <widget name="key_red" position="30,715" size="150,42" backgroundColor="#232c39" font="Regular;22" halign="center" valign="center" />
            <eLabel name="" position="30,760" size="150,5" backgroundColor="red" cornerRadius="2" />
            <widget name="key_green" position="195,715" size="150,42" backgroundColor="#232c39" font="Regular;22" halign="center" valign="center" />
            <eLabel name="" position="195,760" size="150,5" backgroundColor="green" cornerRadius="2" />
            <widget name="key_yellow" position="360,715" size="150,42" backgroundColor="#232c39" font="Regular;22" halign="center" valign="center" />
            <eLabel name="" position="360,760" size="150,5" backgroundColor="yellow" cornerRadius="2" />
            <widget name="key_blue" position="525,715" size="150,42" backgroundColor="#232c39" font="Regular;22" halign="center" valign="center" />
            <eLabel name="" position="525,760" size="150,5" backgroundColor="blue" cornerRadius="2" />
            <widget name="key_menu" position="690,715" size="145,42" font="Regular;20" halign="center" valign="center" foregroundColor="#5BC0DE" backgroundColor="#1A222C" cornerRadius="6" />
            <widget name="key_info" position="845,715" size="145,42" font="Regular;20" halign="center" valign="center" foregroundColor="#5BC0DE" backgroundColor="#1A222C" cornerRadius="6" />
            <widget name="version_label" position="1000,715" size="170,42" font="Regular;20" halign="center" valign="center" foregroundColor="#a0a0a0" backgroundColor="#1A222C" cornerRadius="6" />
        </screen>
    """)

    def __init__(self, session, service, rtype):
        Screen.__init__(self, session)
        self.service = service
        self.rtype = rtype
        self.current_event_idx = 0
        self.current_img_idx = 0
        self.image_paths = []
        self.download_done = False
        self.error_msg = ""
        self.events = []
        self.save_title = ""
        self.thread = None

        self["title_label"] = Label(_("%s Downloader v%s") % (self.rtype, "8.6"))
        self["event_label"] = Label(_("Loading..."))
        self["info_label"] = Label(_("Navigate events, then press OK to Search"))
        self["preview_image"] = Pixmap()

        self["key_red"] = Label(_("Cancel"))
        self["key_green"] = Label(_("Save Image"))
        self["key_yellow"] = Label(_("Prev Event"))
        self["key_blue"] = Label(_("Next Event"))
        self["key_menu"] = Label(_("MENU: Close"))
        self["key_info"] = Label(_("INFO: Info"))
        self["version_label"] = Label("v8.6")

        self["actions"] = ActionMap(
            ["SetupActions", "ColorActions", "DirectionActions", "AglareActions", "EPGSelectActions", "InfobarActions"],
            {
                "red": self.close,
                "cancel": self.close,
                "menu": self.close,
                "info": self.close,
                "green": self.saveImage,
                "ok": self.start_fetch,
                "yellow": self.prevEvent,
                "blue": self.nextEvent,
                "left": self.prevImage,
                "right": self.nextImage,
                "nextBouq": self.nextRtype,  # Channel Up button
                "prevBouq": self.prevRtype,  # Channel Down button
            },
            -1,
        )

        self.timer = eTimer()
        self.timer.callback.append(self.check_download)
        self.onLayoutFinish.append(self.load_events)

    def load_events(self):
        if not self.service:
            self["event_label"].setText(_("No Channel Selected"))
            return
        epgcache = eEPGCache.getInstance()
        evts = epgcache.lookupEvent(
            ["IBDCTESX", (self.service.toString(), 0, -1, 1440)]
        )
        if evts:
            self.events = sorted(evts, key=lambda x: x[1])
        if not self.events:
            self["event_label"].setText(_("No EPG Data"))
            return
        self.load_current_event()

    def load_current_event(self):
        self.current_event_idx = max(self.current_event_idx, 0)
        if self.current_event_idx >= len(self.events):
            self.current_event_idx = len(self.events) - 1

        evt = self.events[self.current_event_idx]
        event_name = evt[4] or ""
        self["event_label"].setText(event_name)

        # Reset view state awaiting search
        self.image_paths = []
        self["preview_image"].hide()
        self["info_label"].setText(_("Navigate events, then press OK to Search"))

    def nextRtype(self):
        self.changeRtype(1)

    def prevRtype(self):
        self.changeRtype(-1)

    def changeRtype(self, direction):
        # Define the available render types
        rtypes = ["Poster", "Backdrop", "Logo"]

        try:
            current_idx = rtypes.index(self.rtype)
        except ValueError:
            current_idx = 0

        # Cycle to the next or previous type
        new_idx = (current_idx + direction) % len(rtypes)
        self.rtype = rtypes[new_idx]

        # Update the UI to reflect the change
        self["title_label"].setText(_("%s Downloader v%s") % (self.rtype, "8.6"))
        self["info_label"].setText(
            _("Switched to %s. Press OK to Search") % self.rtype)

        # Clear the current preview so it doesn't show old images
        self.image_paths = []
        self["preview_image"].hide()

    def prevEvent(self):
        if self.current_event_idx > 0:
            self.current_event_idx -= 1
            self.load_current_event()

    def nextEvent(self):
        if self.current_event_idx < len(self.events) - 1:
            self.current_event_idx += 1
            self.load_current_event()

    def prevImage(self):
        if self.image_paths and self.current_img_idx > 0:
            self.current_img_idx -= 1
            self.update_preview()

    def nextImage(self):
        if self.image_paths and self.current_img_idx < len(self.image_paths) - 1:
            self.current_img_idx += 1
            self.update_preview()

    def start_fetch(self):
        self["info_label"].setText(_("Searching TMDB..."))
        self["preview_image"].hide()
        self.download_done = False
        self.image_paths = []
        self.current_img_idx = 0
        self.error_msg = ""
        self.thread = threading.Thread(target=self.fetch_thread)
        self.thread.daemon = True
        self.thread.start()
        self.timer.start(200, False)

    def check_download(self):
        if self.download_done:
            self.timer.stop()
            if self.error_msg:
                self["info_label"].setText(self.error_msg)
            else:
                self.update_preview()

    def update_preview(self):
        if not self.image_paths:
            return
        path = self.image_paths[self.current_img_idx]
        self["info_label"].setText(
            _("Image %d/%d (< / >) - Press GREEN to Save")
            % (self.current_img_idx + 1, len(self.image_paths))
        )

        picload = ePicLoad()
        picload.setPara((pixels(600), pixels(450), 1, 1, False, 1, "#00000000"))
        if picload.startDecode(path, 0, 0, False) == 0:
            ptr = picload.getData()
            if ptr:
                self["preview_image"].instance.setPixmap(ptr)
                self["preview_image"].show()

    def fetch_thread(self):
        try:
            write_log("==========================================")
            write_log(f"Starting {self.rtype} Search...")

            api_key = cfg.tmdb_api.value
            if not api_key:
                self.error_msg = _("No TMDB API Key Configured")
                write_log(self.error_msg)
                self.download_done = True
                return

            # --- 1. SAFETY CHECK: Ensure EPG exists ---
            if (
                getattr(self, "events", None) is None
                or not self.events
                or self.current_event_idx >= len(self.events)
            ):
                self.error_msg = _("No EPG data available to search.")
                write_log(self.error_msg)
                self.download_done = True
                return

            # --- 2. SAFE TUPLE EXTRACTION ---
            evt = self.events[self.current_event_idx]
            tuple_len = len(evt)

            # Safely grab the fields without assuming a fixed tuple length
            event_name = evt[4] if tuple_len > 4 else (
                evt[3] if tuple_len > 3 else "")
            ext_desc = evt[5] if tuple_len > 5 else ""
            short_desc = evt[6] if tuple_len > 6 else ""

            event_name = event_name or ""
            short_desc = short_desc or ""
            ext_desc = ext_desc or ""
            # --------------------------------

            # 1. Clean Title
            try:
                clean_input_title = build_search_title(
                    event_name, short_desc, ext_desc)
                clean_input_title = smart_capitalize_title(clean_input_title)
            except Exception:
                clean_input_title = smart_capitalize_title(
                    clean_search_title(event_name)
                )

            # 2. Split Year
            try:
                split_title, forced_year = split_title_and_year(
                    clean_input_title)
            except Exception:
                split_title, forced_year = clean_input_title, ""

            title_safe = re.sub(
                r"\s*[\(\[]\s*(?:19|20)\d{2}\s*[\)\]]\s*", " ", split_title
            )
            title_safe = re.sub(r"(?<!^)\s+(?:19|20)\d{2}\s*$", "", title_safe)
            title_safe = re.sub(r"\s+", " ", title_safe).strip()

            write_log(f"Final Event Name (title_safe): '{title_safe}'")

            # 3. Check Type & Year
            srch, fd = checkType(short_desc, ext_desc)
            desc_year = _extract_year(fd)
            year = forced_year or desc_year

            # 4. Construct Exact URL
            url = f"https://api.themoviedb.org/3/search/{srch}?api_key={api_key}&query={quoteEventName(title_safe)}"
            if year and srch in ("movie", "multi"):
                url += f"&year={year}"

            write_log(f"Search Link: {url}")

            req = Request(url, headers={"User-Agent": "Mozilla/5.0"})
            data = json.loads(urlopen(req, timeout=5).read().decode("utf-8"))

            if not data.get("results"):
                self.error_msg = f"No results found on TMDB for '{title_safe}'"
                write_log(self.error_msg)
                self.download_done = True
                return

            # Filter valid movie/tv results (drop "person" profiles, etc.)
            valid_results = []
            for r in data.get("results", []):
                m_type = str(
                    r.get("media_type", srch if srch != "multi" else "movie")
                ).lower()
                if m_type == "serie":
                    m_type = "tv"
                if m_type in ("movie", "tv"):
                    r["media_type"] = m_type
                    valid_results.append(r)

            if not valid_results:
                self.error_msg = f"No movie/tv results found on TMDB for '{title_safe}'"
                write_log(self.error_msg)
                self.download_done = True
                return

            # Take Best/First Valid Result
            res = valid_results[0]
            media_type = res["media_type"]
            item_id = res.get("id")

            write_log(f"Matched item_id: {item_id} | media_type: {media_type}")

            # 5. Fetch Images with Priority Languages
            img_url = f"https://api.themoviedb.org/3/{media_type}/{item_id}/images?api_key={api_key}"
            img_url += "&include_image_language=en,ar,fr,de,null"

            write_log(f"Images Link: {img_url}")

            req_img = Request(img_url, headers={"User-Agent": "Mozilla/5.0"})
            img_data = json.loads(
                urlopen(req_img, timeout=5).read().decode("utf-8"))

            key_map = {"Poster": "posters",
                       "Backdrop": "backdrops", "Logo": "logos"}
            images = img_data.get(key_map[self.rtype], [])

            if not images:
                self.error_msg = f"No {self.rtype}s found for '{title_safe}'"
                write_log(self.error_msg)
                self.download_done = True
                return

            # Log language distribution
            lang_counts = {}
            for img in images:
                lang = img.get("iso_639_1")
                lang_key = lang if lang else "null"
                lang_counts[lang_key] = lang_counts.get(lang_key, 0) + 1

            write_log(f"Total {self.rtype}s found per language: {lang_counts}")

            # Sort explicitly by language priority: English -> Arabic -> French -> German -> Null
            lang_priority = ["en", "ar", "fr", "de", "null"]

            def get_lang_rank(img):
                lang = img.get("iso_639_1")
                lang_key = lang if lang else "null"
                try:
                    return lang_priority.index(lang_key)
                except ValueError:
                    return 99

            images.sort(key=get_lang_rank)
            images = images[:10]

            tmp_folder = "/tmp/Aglare_download/" + self.rtype
            if not os.path.exists(tmp_folder):
                os.makedirs(tmp_folder)

            ext = ".png" if self.rtype == "Logo" else ".jpg"
            paths = []

            # 6. Apply Exact Same Resolutions as the Renderer Downloaders
            res_prefix = (
                "w185"
                if self.rtype == "Poster"
                else "w780"
                if self.rtype == "Backdrop"
                else "w500"
            )

            for i, img in enumerate(images):
                file_path = os.path.join(tmp_folder, f"img_{i}{ext}")
                dl_url = "https://image.tmdb.org/t/p/{}{}".format(
                    res_prefix, img["file_path"]
                )

                with open(file_path, "wb") as f:
                    f.write(
                        urlopen(
                            Request(dl_url, headers={
                                    "User-Agent": "Mozilla/5.0"}),
                            timeout=5,
                        ).read()
                    )
                paths.append(file_path)

            self.image_paths = paths
            self.save_title = title_safe
            self.error_msg = ""
            self.download_done = True
            write_log(f"Successfully downloaded {len(paths)} images to cache.")

        except Exception as e:
            self.error_msg = _("Error: %s") % str(e)
            write_log(self.error_msg)
            self.download_done = True

    def saveImage(self):
        if not self.image_paths or self.current_img_idx >= len(self.image_paths):
            return

        src = self.image_paths[self.current_img_idx]
        ext = ".png" if self.rtype == "Logo" else ".jpg"

        try:
            from Components.Renderer.Aglare_Utils import (
                BACKDROP_FOLDER,
                LOGO_FOLDER,
                POSTER_FOLDER,
            )
        except ImportError:
            POSTER_FOLDER = "/media/hdd/poster/"
            BACKDROP_FOLDER = "/media/hdd/backdrop/"
            LOGO_FOLDER = "/media/hdd/logo/"

        if self.rtype == "Poster":
            dest_dir = POSTER_FOLDER
        elif self.rtype == "Backdrop":
            dest_dir = BACKDROP_FOLDER
        else:
            dest_dir = LOGO_FOLDER

        if not os.path.exists(dest_dir):
            os.makedirs(dest_dir)

        dest = os.path.join(dest_dir, self.save_title + ext)

        shutil.copy2(src, dest)
        write_log(f"User saved selected image to: {dest}")
        self.session.open(
            MessageBox, _("Saved successfully to:\n%s") % dest, MessageBox.TYPE_INFO
        )
