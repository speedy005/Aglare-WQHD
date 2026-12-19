"""Aglare title substitution utility for EPG title overrides."""

# pylint: disable=missing-module-docstring,missing-function-docstring,
# pylint: disable=missing-class-docstring,invalid-name,broad-exception-caught,
# pylint: disable=too-many-instance-attributes,too-many-public-methods,
# pylint: disable=too-many-branches,too-many-locals,too-many-nested-blocks,
# pylint: disable=too-many-statements,line-too-long,import-error,
# pylint: disable=ungrouped-imports,unused-argument,redefined-builtin,
# pylint: disable=consider-using-f-string,unspecified-encoding,
# pylint: disable=arguments-differ

import json
import os
import sys
from datetime import datetime

from Components.ActionMap import ActionMap
from Components.config import (
    ConfigSelection,
    ConfigSubsection,
    ConfigText,
    config,
    configfile,
    getConfigListEntry,
)
from Components.ConfigList import ConfigListScreen
from Components.Label import Label
from Components.MenuList import MenuList
from enigma import eEPGCache  # type: ignore
from Screens.LocationBox import LocationBox
from Screens.MessageBox import MessageBox
from Screens.Screen import Screen
from .resolution_converter import screen_xml
try:
    from .AglareTVKeyboard import AglareTVKeyboard as VirtualKeyBoard
except ImportError:
    from Screens.VirtualKeyBoard import VirtualKeyBoard

from . import _

# Handle Python 2/3 urllib differences
try:
    from urllib.parse import quote
    from urllib.request import Request, urlopen
except ImportError:
    from urllib import quote

    from urllib2 import Request, urlopen  # type: ignore

try:
    from Components.Renderer.Aglare_lib import (
        build_search_title,
        clean_search_title,
        smart_capitalize_title,
    )
except ImportError:

    def build_search_title(t, s="", f=""):
        return t

    def clean_search_title(t):
        return t

    def smart_capitalize_title(t):
        return t


try:
    from Components.Renderer.Aglare_Utils import (
        BACKDROP_FOLDER,
        IMOVIE_FOLDER,
        LOGO_FOLDER,
        POSTER_FOLDER,
    )
except ImportError:
    POSTER_FOLDER = "/media/hdd/poster"
    BACKDROP_FOLDER = "/media/hdd/backdrop"
    LOGO_FOLDER = "/media/hdd/logo"
    IMOVIE_FOLDER = "/media/hdd/imovie"

# Initialize Global Configuration
if not hasattr(config.misc, "AglareSubstitute"):
    config.misc.AglareSubstitute = ConfigSubsection()

if not hasattr(config.misc.AglareSubstitute, "backup_dir"):
    config.misc.AglareSubstitute.backup_dir = ConfigText(
        default="/etc/enigma2/aglare", fixed_size=False
    )

if not hasattr(config.misc.AglareSubstitute, "search_method"):
    config.misc.AglareSubstitute.search_method = ConfigSelection(
        default="web",
        choices=[("web", _("Default Search (No API)")), ("api", _("API Key Search"))],
    )

if not hasattr(config.misc.AglareSubstitute, "name_preference"):
    config.misc.AglareSubstitute.name_preference = ConfigSelection(
        default="original_name",
        choices=[
            ("name", _("Standard Name (Translated)")),
            ("original_name", _("Original Name (Native)")),
        ],
    )


def write_sub_log(msg):
    """Writes log messages specifically for the substitution tool."""
    log_dir = "/var/volatile/tmp/aglarelog"
    log_file = os.path.join(log_dir, "aglare_substitute.log")
    try:
        if not os.path.exists(log_dir):
            os.makedirs(log_dir, exist_ok=True)
        with open(log_file, "a", encoding="utf-8") as log_handle:
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            log_handle.write(f"[{timestamp}] {msg}\n")
    except Exception:
        pass


class AglareSubSettingsScreen(ConfigListScreen, Screen):
    skin = screen_xml("""
        <screen name="AglareSubSettingsScreen" position="center,center" size="1200,800" title="Substitution Settings v8.6" flags="wfNoBorder" backgroundColor="#232c39">
  <!-- Title Header Bar -->
  <widget name="title_label" position="30,15" size="1140,40" font="Regular;30" foregroundColor="#FF6D00" backgroundColor="#232c39" transparent="1" />
  <!-- Config widget -->
  <widget name="config" position="30,65" size="1140,635" itemHeight="45" font="Regular;28" itemCornerRadius="8" itemCornerRadiusSelected="8" itemGradientSelected="#FF6D00,#FF6D00,#FF6D00,vertical" scrollbarMode="showOnDemand" scrollbarForegroundColor="#FF6D00" scrollbarBorderColor="#FF6D00" scrollbarWidth="10" scrollbarBorderWidth="1" scrollbarRadius="5" />
  <!-- Colored buttons & extra buttons -->
  <widget name="key_red" position="30,715" size="160,42" backgroundColor="#232c39" font="Regular;24" halign="center" valign="center" />
  <eLabel name="" position="30,760" size="160,5" backgroundColor="red" cornerRadius="2" />
  <widget name="key_green" position="210,715" size="160,42" backgroundColor="#232c39" font="Regular;24" halign="center" valign="center" />
  <eLabel name="" position="210,760" size="160,5" backgroundColor="green" cornerRadius="2" />
  <widget name="key_yellow" position="390,715" size="160,42" backgroundColor="#232c39" font="Regular;24" halign="center" valign="center" />
  <eLabel name="" position="390,760" size="160,5" backgroundColor="yellow" cornerRadius="2" />
  <widget name="key_blue" position="570,715" size="160,42" backgroundColor="#232c39" font="Regular;24" halign="center" valign="center" />
  <eLabel name="" position="570,760" size="160,5" backgroundColor="blue" cornerRadius="2" />
  <widget name="key_menu" position="750,715" size="130,42" font="Regular;20" halign="center" valign="center" foregroundColor="#5BC0DE" backgroundColor="#1A222C" cornerRadius="6" />
  <widget name="key_info" position="890,715" size="130,42" font="Regular;20" halign="center" valign="center" foregroundColor="#5BC0DE" backgroundColor="#1A222C" cornerRadius="6" />
  <widget name="key_epg" position="1030,715" size="140,42" font="Regular;20" halign="center" valign="center" foregroundColor="#5BC0DE" backgroundColor="#1A222C" cornerRadius="6" />
</screen>
    """)

    def __init__(self, session):
        Screen.__init__(self, session)
        self.session = session

        self["title_label"] = Label(_("Substitution Settings v8.6"))
        self["key_red"] = Label(_("Cancel"))
        self["key_green"] = Label(_("Save"))
        self["key_yellow"] = Label(_("Cancel"))
        self["key_blue"] = Label(_("Select"))
        self["key_menu"] = Label(_("MENU: Close"))
        self["key_info"] = Label(_("INFO: Help"))
        self["key_epg"] = Label(_("EPG: Close"))

        self.folder_config = config.misc.AglareSubstitute.backup_dir
        self.search_config = config.misc.AglareSubstitute.search_method
        self.name_pref_config = config.misc.AglareSubstitute.name_preference

        self.list = [
            getConfigListEntry(_("Search Method"), self.search_config),
            getConfigListEntry(_("Title Preference"), self.name_pref_config),
            getConfigListEntry(
                _("Backup Folder (Press OK to change)"), self.folder_config
            ),
        ]

        ConfigListScreen.__init__(self, self.list, session=self.session)

        self["setupActions"] = ActionMap(
            [
                "SetupActions",
                "ColorActions",
                "OkCancelActions",
                "EPGSelectActions",
                "InfobarActions",
            ],
            {
                "red": self.cancel,
                "green": self.save,
                "yellow": self.cancel,
                "blue": self.keyOK,
                "cancel": self.cancel,
                "ok": self.keyOK,
                "menu": self.cancel,
                "info": self.cancel,
                "epg": self.cancel,
            },
            -2,
        )

    def keyOK(self):
        current = self["config"].getCurrent()
        if current and current[1] == self.folder_config:
            self.session.openWithCallback(
                self.locationCallback,
                LocationBox,
                windowTitle=_("Select Backup Folder"),
                text=_("Select Folder"),
                currDir=self.folder_config.value,
            )

    def locationCallback(self, path):
        if path is not None:
            self.folder_config.value = path
            self["config"].invalidateCurrent()

    def save(self):
        self.search_config.save()
        self.name_pref_config.save()
        self.folder_config.save()
        configfile.save()
        self.close(True)

    def cancel(self):
        self.search_config.cancel()
        self.name_pref_config.cancel()
        self.folder_config.cancel()
        self.close(False)


class AglareTitleSubstituteScreen(Screen):
    original_title: str
    editable_title: str

    skin = screen_xml("""
        <screen name="AglareTitleSubstituteScreen" position="center,center" size="1200,800" title="EPG Title Substitution v8.6" flags="wfNoBorder" backgroundColor="#232c39">
  <!-- Title Header Bar -->
  <widget name="title_label" position="30,15" size="1140,36" font="Regular;28" foregroundColor="#FF6D00" backgroundColor="#232c39" transparent="1" />
  <!-- Event Info Fields -->
  <widget name="original_label" position="30,58" size="260,34" font="Regular;24" halign="left" valign="center" foregroundColor="#a0a0a0" transparent="1" />
  <widget name="original_name" position="300,58" size="870,34" font="Regular;24" halign="left" valign="center" foregroundColor="#ffffff" transparent="1" />
  <widget name="editable_label" position="30,95" size="260,34" font="Regular;24" halign="left" valign="center" foregroundColor="#a0a0a0" transparent="1" />
  <widget name="editable_name" position="300,95" size="870,34" font="Regular;24" halign="left" valign="center" foregroundColor="#FFD700" transparent="1" />
  <!-- Results List -->
  <widget name="results_list" position="30,135" size="1140,560" itemHeight="45" font="Regular;28" itemCornerRadius="8" itemCornerRadiusSelected="8" itemGradientSelected="#FF6D00,#FF6D00,#FF6D00,vertical" scrollbarMode="showOnDemand" scrollbarForegroundColor="#FF6D00" scrollbarBorderColor="#FF6D00" scrollbarWidth="10" scrollbarBorderWidth="1" scrollbarRadius="5" />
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
  <widget name="key_epg" position="1000,715" size="170,42" font="Regular;20" halign="center" valign="center" foregroundColor="#5BC0DE" backgroundColor="#1A222C" cornerRadius="6" />
</screen>
    """)

    def __init__(self, session):
        Screen.__init__(self, session)
        self.session = session
        self.original_title = ""
        self.editable_title = ""

        self["title_label"] = Label(_("EPG Title Substitution v8.6"))
        self["key_red"] = Label(_("Edit Query"))
        self["key_green"] = Label(_("Search TMDb"))
        self["key_yellow"] = Label(_("Delete Info"))
        self["key_blue"] = Label(_("Skip Event"))
        self["key_menu"] = Label(_("MENU: Set"))
        self["key_info"] = Label(_("INFO: Del Sub"))
        self["key_epg"] = Label(_("EPG: Del Sub"))

        self["original_label"] = Label(_("Event Name (< / >):"))
        self["editable_label"] = Label(_("Search Query:"))

        self["original_name"] = Label("")
        self["editable_name"] = Label("")

        self.search_results = []
        self["results_list"] = MenuList([])

        self.loadEvents()
        self.updateEventDisplay()

        self["actions"] = ActionMap(
            [
                "OkCancelActions",
                "ColorActions",
                "DirectionActions",
                "SetupActions",
                "EPGSelectActions",
                "InfobarActions",
            ],
            {
                "cancel": self.handleExit,
                "red": self.openKeyboard,
                "green": self.searchTMDb,
                "yellow": self.deleteEventInfo,
                "blue": self.toggleSkipEvent,
                "ok": self.saveSubstitution,
                "menu": self.openSettings,
                "info": self.removeSubstitution,
                "epg": self.removeSubstitution,
                "up": self.goUp,
                "down": self.goDown,
                "left": self.prevEvent,
                "right": self.nextEvent,
            },
            -1,
        )

        self.tmdb_api_key = getattr(getattr(getattr(config.plugins, "Aglare", None), "tmdb_api", None), "value", "")
        self.pending_save = None

    def loadEvents(self):
        """Fetches events for the current service to allow navigation."""
        self.events_list = []
        self.current_event_index = 0

        ref = self.session.nav.getCurrentlyPlayingServiceReference()
        if ref:
            epgcache = eEPGCache.getInstance()
            if epgcache is not None:
                events = epgcache.lookupEvent(["T", (ref.toString(), 1, -1, 1440)])
                if events:
                    seen = set()
                    for evt in events:
                        if evt and evt[0]:
                            name = evt[0].strip()
                            if name and name not in seen:
                                self.events_list.append(name)
                                seen.add(name)

        if not self.events_list:
            service = self.session.nav.getCurrentService()
            info = service and service.info()
            event = info and info.getEvent(0)
            if event:
                name = event.getEventName()
                self.events_list = [name.strip() if name else "No Event"]
            else:
                self.events_list = ["No Event"]

    def isEventSkipped(self, title):
        backup_dir = config.misc.AglareSubstitute.backup_dir.value
        json_path = os.path.join(backup_dir, "skip.json")
        if os.path.exists(json_path):
            try:
                with open(json_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    return title.lower().strip() in [x.lower().strip() for x in data]
            except Exception:
                pass
        return False

    def getExistingSubstitution(self, title):
        backup_dir = config.misc.AglareSubstitute.backup_dir.value
        json_path = os.path.join(backup_dir, "substitutions.json")
        if os.path.exists(json_path):
            try:
                with open(json_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    for item in data:
                        if item[0].lower().strip() == title.lower().strip():
                            return item
            except Exception:
                pass
        return None

    def updateEventDisplay(self):
        """Updates the labels and button states when navigating between events."""
        self.original_title = self.events_list[self.current_event_index]
        self.editable_title = self.original_title

        self["original_name"].setText(self.original_title)
        self["editable_name"].setText(self.editable_title)

        # Update Blue button label dynamically (Skip / Un-Skip)
        if self.isEventSkipped(self.original_title):
            self["key_blue"].setText(_("Un-Skip Event"))
        else:
            self["key_blue"].setText(_("Skip Event"))

        self.search_results = []
        self["results_list"].setList([])

    def nextEvent(self):
        if self.current_event_index < len(self.events_list) - 1:
            self.current_event_index += 1
            self.updateEventDisplay()

    def prevEvent(self):
        if self.current_event_index > 0:
            self.current_event_index -= 1
            self.updateEventDisplay()

    def openSettings(self):
        self.session.open(AglareSubSettingsScreen)

    def openKeyboard(self):
        self.session.openWithCallback(
            self.keyboardCallback,
            VirtualKeyBoard,
            title=_("Edit Search Query"),
            text=self.editable_title,
        )

    def keyboardCallback(self, res):
        if res is not None:
            self.editable_title = res.strip()
            self["editable_name"].setText(self.editable_title)

    def goUp(self):
        self["results_list"].up()

    def goDown(self):
        self["results_list"].down()

    def searchTMDb(self):
        if not self.editable_title or self.editable_title == "No Event":
            return

        search_mode = config.misc.AglareSubstitute.search_method.value
        name_pref = config.misc.AglareSubstitute.name_preference.value

        if search_mode == "api":
            url = f"https://api.themoviedb.org/3/search/multi?api_key={self.tmdb_api_key}&query={quote(self.editable_title)}"
            write_sub_log(
                f"Initiating TMDb API Key search for query: '{self.editable_title}'"
            )
            headers = {"User-Agent": "Mozilla/5.0"}
        else:
            url = f"https://www.themoviedb.org/search/trending?query={quote(self.editable_title)}"
            write_sub_log(
                f"Initiating TMDb Web Search (No API) for query: '{self.editable_title}'"
            )
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/114.0.0.0 Safari/537.36",
                "Accept": "application/json, text/javascript, */*; q=0.01",
                "X-Requested-With": "XMLHttpRequest",
            }

        try:
            req = Request(url, headers=headers)
            response = urlopen(req, timeout=5).read()
            data = json.loads(response.decode("utf-8"))

            self.search_results = []
            display_list = []

            results = data.get("results", [])
            write_sub_log(f"Search returned {len(results)} total items.")

            for item in results:
                if not isinstance(item, dict):
                    continue

                media_type = item.get("media_type", "")
                if media_type in ("movie", "tv"):
                    if name_pref == "original_name":
                        title = (
                            item.get("original_title")
                            or item.get("original_name")
                            or item.get("title")
                            or item.get("name")
                        )
                    else:
                        title = item.get("title") or item.get("name")

                    year = (
                        item.get("release_date", "")[:4]
                        or item.get("first_air_date", "")[:4]
                    )

                    if title:
                        display_text = f"{title} ({year})" if year else title
                        display_list.append(display_text)
                        self.search_results.append((title, year))

            if display_list:
                self["results_list"].setList(display_list)
            else:
                self["results_list"].setList(["No results found"])
                self.search_results = []

        except Exception as e:
            write_sub_log(f"Search Error: {e!s}")
            self["results_list"].setList(["Search Error: " + str(e)])

    # =========================================================================
    # 1. DELETE INFO (YELLOW BUTTON)
    # =========================================================================
    def deleteEventInfo(self):
        if not self.original_title or self.original_title in (
            "No Event",
            "No Information",
        ):
            return

        clean_name = smart_capitalize_title(clean_search_title(self.original_title))
        self.session.openWithCallback(
            self.deleteEventInfoCallback,
            MessageBox,
            _(
                "Are you sure you want to delete all Poster, Backdrop, Logo, and Info files for:\n\n'{}' ?"
            ).format(clean_name),
            MessageBox.TYPE_YESNO,
        )

    def deleteEventInfoCallback(self, confirmed):
        if not confirmed:
            return

        # 1. Gather the exact title variations used for files
        titles_to_clean = set()
        titles_to_clean.add(self.original_title)

        c_title = clean_search_title(self.original_title)
        s_title = smart_capitalize_title(c_title)
        b_title = build_search_title(self.original_title)

        titles_to_clean.update([c_title, s_title, b_title])

        # 2. Target the specific folders (including IMOVIE_FOLDER for the JSONs)
        target_dirs = [POSTER_FOLDER, BACKDROP_FOLDER, LOGO_FOLDER, IMOVIE_FOLDER]
        extensions = [".jpg", ".jpeg", ".png", ".json", ".txt", ".meta"]

        deleted_count = 0
        write_sub_log(f"Initiating file deletion for event: '{self.original_title}'")

        for folder in target_dirs:
            if not folder or not os.path.exists(folder):
                continue

            for title in titles_to_clean:
                if not title:
                    continue

                for ext in extensions:
                    target_file = os.path.join(folder, title + ext)
                    if os.path.exists(target_file):
                        try:
                            os.remove(target_file)
                            deleted_count += 1
                            write_sub_log(f"Deleted file: {target_file}")
                        except Exception as e:
                            write_sub_log(f"Failed to delete {target_file}: {e}")

        self.session.open(
            MessageBox,
            _("Deleted {} cached file(s) for '{}'").format(
                deleted_count, self.original_title
            ),
            MessageBox.TYPE_INFO,
            timeout=4,
        )

    # =========================================================================
    # 2. SKIP / REVERSE SKIP (BLUE BUTTON)
    # =========================================================================
    def toggleSkipEvent(self):
        original_clean = self.original_title.lower().strip()
        if not original_clean or original_clean in ("no event", "no information"):
            return

        backup_dir = config.misc.AglareSubstitute.backup_dir.value
        json_path = os.path.join(backup_dir, "skip.json")

        if not os.path.exists(backup_dir):
            try:
                os.makedirs(backup_dir)
            except Exception as e:
                self.session.open(
                    MessageBox,
                    _("Directory creation error: ") + str(e),
                    MessageBox.TYPE_ERROR,
                )
                return

        data = []
        if os.path.exists(json_path):
            try:
                with open(json_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
            except Exception:
                data = []

        # Check if already skipped -> Reverse Skip
        if original_clean in [x.lower().strip() for x in data]:
            data = [x for x in data if x.lower().strip() != original_clean]
            write_sub_log(f"Reverse Skip: Removed '{original_clean}' from skip.json")
            msg = _("Event removed from skip.json (Un-Skipped)!")
        else:
            data.append(original_clean)
            write_sub_log(f"Skip: Added '{original_clean}' to skip.json")
            msg = _("Event added to skip.json successfully!")

        try:
            with open(json_path, "w", encoding="utf-8") as f:
                if sys.version_info[0] >= 3:
                    json.dump(data, f, indent=4, ensure_ascii=False)
                else:
                    json.dump(data, f, indent=4)

            self.updateEventDisplay()
            self.session.open(MessageBox, msg, MessageBox.TYPE_INFO, timeout=3)
        except Exception as e:
            self.session.open(
                MessageBox, _("JSON Write Error: ") + str(e), MessageBox.TYPE_ERROR
            )

    # =========================================================================
    # 3. REMOVE SUBSTITUTION (EPG / INFO KEY)
    # =========================================================================
    def removeSubstitution(self):
        sub_entry = self.getExistingSubstitution(self.original_title)
        if not sub_entry:
            self.session.open(
                MessageBox,
                _("No active substitution found for:\n'{}'").format(
                    self.original_title
                ),
                MessageBox.TYPE_INFO,
                timeout=3,
            )
            return

        orig, repl, method = sub_entry
        self.session.openWithCallback(
            self.removeSubstitutionCallback,
            MessageBox,
            _("Remove substitution rule?\n\n'{}' -> '{}' [{}]").format(
                orig, repl, method
            ),
            MessageBox.TYPE_YESNO,
        )

    def removeSubstitutionCallback(self, confirmed):
        if not confirmed:
            return

        backup_dir = config.misc.AglareSubstitute.backup_dir.value
        json_path = os.path.join(backup_dir, "substitutions.json")

        if not os.path.exists(json_path):
            return

        original_clean = self.original_title.lower().strip()
        try:
            with open(json_path, "r", encoding="utf-8") as f:
                data = json.load(f)

            new_data = [
                item for item in data if item[0].lower().strip() != original_clean
            ]

            with open(json_path, "w", encoding="utf-8") as f:
                if sys.version_info[0] >= 3:
                    json.dump(new_data, f, indent=4, ensure_ascii=False)
                else:
                    json.dump(new_data, f, indent=4)

            write_sub_log(f"Removed substitution rule for: '{original_clean}'")
            self.session.open(
                MessageBox,
                _("Substitution removed successfully!"),
                MessageBox.TYPE_INFO,
                timeout=3,
            )
        except Exception as e:
            self.session.open(
                MessageBox,
                _("Failed to remove substitution: ") + str(e),
                MessageBox.TYPE_ERROR,
            )

    # =========================================================================
    # 4. SAVE SUBSTITUTION (OK BUTTON)
    # =========================================================================
    def saveSubstitution(self):
        if not self.search_results:
            return

        selected_index = self["results_list"].getSelectedIndex()
        if selected_index < 0 or selected_index >= len(self.search_results):
            return

        tmdb_title, _tmdb_year = self.search_results[selected_index]

        original_clean = self.original_title.lower().strip()
        tmdb_clean = tmdb_title.lower().strip()
        editable_clean = self.editable_title.lower().strip()

        replacement_value = tmdb_clean
        method = "replace" if original_clean == editable_clean else "set"

        self.pending_save = (original_clean, replacement_value, method)

        if self.getExistingSubstitution(self.original_title):
            self.session.openWithCallback(
                self.overrideCallback,
                MessageBox,
                _(
                    "This event name already exists in substitutions.json.\nDo you want to override it?"
                ),
                MessageBox.TYPE_YESNO,
            )
        else:
            self.writeToJson(override=False)

    def overrideCallback(self, answer):
        if answer:
            self.writeToJson(override=True)
        else:
            write_sub_log("Save cancelled by user (duplicate entry rejected).")

    def writeToJson(self, override):
        orig, replacement, method = self.pending_save
        backup_dir = config.misc.AglareSubstitute.backup_dir.value

        if not os.path.exists(backup_dir):
            try:
                os.makedirs(backup_dir)
            except Exception as e:
                self.session.open(
                    MessageBox,
                    _("Directory creation error: ") + str(e),
                    MessageBox.TYPE_ERROR,
                )
                return

        json_path = os.path.join(backup_dir, "substitutions.json")
        data = []

        if os.path.exists(json_path):
            try:
                with open(json_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
            except Exception:
                pass

        if override:
            for item in data:
                if item[0].lower().strip() == orig.lower().strip():
                    item[1] = replacement
                    item[2] = method
                    break
            write_sub_log(
                f"Overrode entry in JSON -> Original: '{orig}' | Target: '{replacement}'"
            )
        else:
            data.append([orig, replacement, method])
            write_sub_log(
                f"Saved entry to JSON -> Original: '{orig}' | Target: '{replacement}'"
            )

        try:
            with open(json_path, "w", encoding="utf-8") as f:
                if sys.version_info[0] >= 3:
                    json.dump(data, f, indent=4, ensure_ascii=False)
                else:
                    json.dump(data, f, indent=4)

            self.session.open(
                MessageBox,
                _("Substitution saved to JSON successfully!"),
                MessageBox.TYPE_INFO,
                timeout=3,
            )
        except Exception as e:
            self.session.open(
                MessageBox, _("JSON Write Error: ") + str(e), MessageBox.TYPE_ERROR
            )

    def handleExit(self):
        self.close()
