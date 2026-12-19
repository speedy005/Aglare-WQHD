#!/usr/bin/python
# # Aglare-FHD / Aglare-WQHD # #
###################################
# # __author__ = "Lululla"      # #
# # __copyright__ = "AGP Team"  # #
# # __modified_by__ = "MNASR"   # #
###################################

# Standard library
import json
import re
import shutil
from glob import glob as glob_glob
from os import listdir, makedirs, remove, stat
from os.path import abspath, dirname, exists, join
from pathlib import Path
from time import localtime, mktime

# Enigma2 Components
from Components.ActionMap import ActionMap, HelpableActionMap
from Components.AVSwitch import AVSwitch
from Components.config import (
    ConfigNothing,
    ConfigSelection,
    ConfigSubsection,
    NoSave,
    config,
    configfile,
    getConfigListEntry,
)
from Components.ConfigList import ConfigListScreen
from Components.Label import Label
from Components.Pixmap import Pixmap

# Enigma2 core
from enigma import ePicLoad, eTimer, loadPic  # type: ignore

# Third-party libraries
from PIL import Image, ImageDraw, ImageFont  # type: ignore

# Enigma2 Screens
from Screens.ChoiceBox import ChoiceBox
from Screens.MessageBox import MessageBox
from Screens.Screen import Screen
from Screens.Standby import TryQuitMainloop
from Screens.VirtualKeyBoard import VirtualKeyBoard

# Enigma2 Tools
from Tools.Directories import fileExists
from twisted.internet import reactor  # type: ignore

# Enigma2 Plugins
from Plugins.Plugin import PluginDescriptor

# Plugin-local imports
from . import _

try:
    from . import SYSTEM_DIR
except (ImportError, AttributeError):
    SYSTEM_DIR = dirname(abspath(__file__))
from .Aglare_Substitute import AglareTitleSubstituteScreen
from .AglareImageBrowser import AglareImageBrowserScreen
from .api_config import BG_COLOR_CHOICES, TRANSPARENCY_CHOICES, ApiKeyManager, cfg
from .DownloadControl import startBackdropAutoDB, startPosterAutoDB
from .resolution_converter import (
    ATV_SKINS, SUPPORTED_SKINS, WQHD_SKIN, is_wqhd, sample_dir, skin_name,
)
from .update import PluginUpdater

skinversion = ""
api_key_manager = ApiKeyManager()
version = "8.6"


ECM_COMBO_CHOICES = [
    ("source prov caid ecm_time", _("Source + Prov + Caid + ECM Time")),
    (
        "source prov caid server port ecm_time",
        _("Source + Prov + Caid + Server + Port + ECM Time"),
    ),
    ("source caid reader ecm_time", _("Source + Caid + Reader + ECM Time")),
    (
        "source prov caid protocol server port ecm_time",
        _("Source + Prov + Caid + Protocol + Server + Port + ECM Time"),
    ),
    (
        "source caid reader protocol server port ecm_time",
        _("Source +  Caid + Reader + Protocol + Server + Port + ECM Time"),
    ),
    (
        "caid reader protocol server ecm_time",
        _("Caid + Reader + Protocol + Server + ECM Time"),
    ),
    ("caid protocol server ecm_time", _("Caid + Protocol + Server + ECM Time")),
]


def ensure_myemupara_config():
    if not hasattr(config.plugins, "Aglare"):
        config.plugins.Aglare = ConfigSubsection()

    if not hasattr(config.plugins.Aglare, "myemupara"):
        config.plugins.Aglare.myemupara = ConfigSelection(
            default="source prov caid ecm_time", choices=ECM_COMBO_CHOICES
        )

    if not hasattr(cfg, "myemupara"):
        cfg.myemupara = config.plugins.Aglare.myemupara

    return cfg.myemupara


ensure_myemupara_config()


def calcTime(hours, minutes):
    now_time = localtime()
    ret_time = mktime(
        (
            now_time.tm_year,
            now_time.tm_mon,
            now_time.tm_mday,
            hours,
            minutes,
            0,
            now_time.tm_wday,
            now_time.tm_yday,
            now_time.tm_isdst,
        )
    )
    return ret_time


def isMountedInRW(mount_point):
    with open("/proc/mounts", "r") as f:
        for line in f:
            parts = line.split()
            if len(parts) > 1 and parts[1] == mount_point:
                return True
    return False


path_poster = "/tmp/poster"
patch_backdrop = "/tmp/backdrop"

if exists("/media/usb") and isMountedInRW("/media/usb"):
    path_poster = "/media/usb/poster"
    patch_backdrop = "/media/usb/backdrop"

elif exists("/media/hdd") and isMountedInRW("/media/hdd"):
    path_poster = "/media/hdd/poster"
    patch_backdrop = "/media/hdd/backdrop"

elif exists("/media/mmc") and isMountedInRW("/media/mmc"):
    path_poster = "/media/mmc/poster"
    patch_backdrop = "/media/mmc/backdrop"

""" end assign path """

# constants
cur_skin = skin_name(config.skin.primary_skin.value)
fullurl = None


# Mapping of color values to directory names
COLOR_DIR_MAPPING = {
    "color0": "Default",
    "color1": "Black",
    "color2": "Brown",
    "color3": "Green",
    "color4": "Magenta",
    "color5": "Blue",
    "color6": "Red",
    "color7": "Purple",
    "color8": "Green2",
    "color9": "Mix1",
    "colorcustom": "Default",
    "colorcustom2": "Default",
    # Add more mappings as needed
}


class AglareSetup(ConfigListScreen, Screen):
    def __init__(self, session):
        if is_wqhd():
            self.skin = f"""
                <screen name="AglareSetup" position="213,293" size="2133,907" title="{cur_skin} Skin Controler" backgroundColor="back">
                    <widget name="key_red" font="Regular; 32" foregroundColor="#00ff4A3C" halign="center" position="27,827" size="160,53" transparent="1" />
                    <widget name="key_green" font="Regular; 32" foregroundColor="#0056C856" halign="center" position="413,827" size="160,53" transparent="1" />
                    <widget name="key_yellow" font="Regular; 32" foregroundColor="#00fbff3c" halign="center" position="800,827" size="160,53" transparent="1" />
                    <widget name="key_blue" font="Regular; 32" foregroundColor="#00403cff" halign="center" position="1147,827" size="160,53" transparent="1" />
                    <widget name="Preview" position="1409,195" size="664,373" zPosition="1" />
                    <widget name="ColorPreview" position="1940,27" size="133,133" zPosition="2" />
                    <widget name="config" font="Regular; 32" itemHeight="67" position="7,7" scrollbarMode="showOnDemand" size="1320,804" />
                    <widget name="description" position="1409,593" size="664,200" font="Regular; 32" foregroundColor="white" backgroundColor="#12000000" transparent="0" valign="top" halign="left" />
                </screen>
            """
        else:
            self.skin = f"""
                <screen name="AglareSetup" position="160,220" size="1600,680" title="{cur_skin} Skin Controler" backgroundColor="back">
                    <widget name="key_red" font="Regular; 24" foregroundColor="#00ff4A3C" halign="center" position="20,620" size="120,40" transparent="1" />
                    <widget name="key_green" font="Regular; 24" foregroundColor="#0056C856" halign="center" position="310,620" size="120,40" transparent="1" />
                    <widget name="key_yellow" font="Regular; 24" foregroundColor="#00fbff3c" halign="center" position="600,620" size="120,40" transparent="1" />
                    <widget name="key_blue" font="Regular; 24" foregroundColor="#00403cff" halign="center" position="860,620" size="120,40" transparent="1" />
                    <widget name="Preview" position="1057,146" size="498,280" zPosition="1" />
                    <widget name="ColorPreview" position="1455,20" size="100,100" zPosition="2" />
                    <widget name="config" font="Regular; 24" itemHeight="50" position="5,5" scrollbarMode="showOnDemand" size="990,600" />
                    <widget name="description" position="1057,445" size="498,150" font="Regular; 24" foregroundColor="white" backgroundColor="#12000000" transparent="0" valign="top" halign="left" />
                </screen>
            """
        Screen.__init__(self, session)
        self.session = session
        self.version = skinversion
        self.skinFile = join("/usr/share/enigma2", cur_skin, "skin.xml")
        print(f"self.skinFile: {self.skinFile}")

        self.previewFiles = sample_dir(cur_skin, cfg.Resolution.value)
        self["epg_actions"] = ActionMap(
            ["SetupActions", "ColorActions", "EPGSelectActions"],
            {
                "epg": self.openTitleSubstitution,
            },
            -2,
        )
        self.colorPresetDir = "/etc/enigma2/aglare"
        self.export_custom1_colors_action = None
        self.import_custom1_colors_choice = None
        self.export_custom2_colors_action = None
        self.import_custom2_colors_choice = None
        self["key_red"] = Label(_("Cancel"))
        self["key_green"] = Label(_("Save"))
        self["key_yellow"] = Label(_("Update"))
        self["key_blue"] = Label(_("Renderer"))
        self["Preview"] = Pixmap()
        self["ColorPreview"] = Pixmap()
        self["description"] = Label("")
        self.onChangedEntry = []
        self.setup_title = cur_skin
        list = []
        section = (
            "--------------------------( GENERAL SKIN  SETUP )-----------------------"
        )
        list.append(getConfigListEntry(section))
        section = (
            "--------------------------( APIKEY SKIN SETUP )-----------------------"
        )
        list.append(getConfigListEntry(section))
        ConfigListScreen.__init__(
            self, list, session=self.session, on_change=self.changedEntry
        )
        self["actions"] = HelpableActionMap(
            self,
            "AglareActions",
            {
                "left": self.keyLeft,
                "right": self.keyRight,
                "down": self.keyDown,
                "up": self.keyUp,
                "cancel": self.keyExit,
                "red": self.keyExit,
                "green": self.keySave,
                "yellow": self.checkforUpdate,
                "ok": self.keyRun,
                "info": self.info,
                "blue": self.openRenderers,
                "tv": self.Checkskin,
                "back": self.keyExit,
                "text": self.KeyText,
                "showVirtualKeyboard": self.KeyText,
            },
            -1,
        )
        self.createSetup()
        self.PicLoad = ePicLoad()
        self.Scale = AVSwitch().getFramebufferScale()
        self.previewRefreshTimer = eTimer()
        try:
            self.previewRefreshTimer_conn = self.previewRefreshTimer.timeout.connect(
                self._delayed_preview_refresh
            )
        except BaseException:
            self.previewRefreshTimer.callback.append(
                self._delayed_preview_refresh)
        self.onLayoutFinish.append(self.ShowPicture)
        self.onLayoutFinish.append(self.ShowColorPreview)
        self.onLayoutFinish.append(self.__layoutFinished)
        self.onLayoutFinish.append(self.updateDescription)

    def openRenderers(self):
        self.session.openWithCallback(
            self.rendererSelected,
            ChoiceBox,
            title="Select Renderer to Download",
            list=[("Poster", "Poster"), ("Backdrop",
                                         "Backdrop"), ("Logo", "Logo")],
        )

    def rendererSelected(self, result):
        if result:
            import NavigationInstance

            current_service = (
                NavigationInstance.instance.getCurrentlyPlayingServiceReference()
            )
            self.session.open(AglareImageBrowserScreen,
                              current_service, result[1])

    def openTitleSubstitution(self):
        self.session.open(AglareTitleSubstituteScreen)

    def __layoutFinished(self):
        self.setTitle(self.setup_title)

    def passs(self, foo):
        pass

    def KeyText(self):
        sel = self["config"].getCurrent()
        if not sel:
            return

        key = (
            self._current_config_key() if hasattr(self, "_current_config_key") else None
        )
        current_text = self["config"].getCurrent()[1].value

        if key in (
            "odem1",
            "odem2",
            "odem3",
            "odem4",
            "odem5",
            "odem6",
            "odem7",
            "odem8",
            "odem9",
            "odem10",
            "odem11",
            "odem12",
            "odem13",
            "odem14",
            "odem15",
            "odem16",
        ):
            current_text = (current_text or "").strip()
            if current_text:
                current_text = self._normalize_color_input(current_text)
                if not current_text.startswith("#"):
                    current_text = "#" + current_text
            else:
                current_text = "#"
        elif key and key.endswith("_color1"):
            current_text = self._normalize_rgb6_input(current_text, "000000")
        elif key and key.endswith("_alpha1"):
            current_text = self._normalize_pct_input(current_text, "0")

        self.session.openWithCallback(
            self.VirtualKeyBoardCallback,
            VirtualKeyBoard,
            title=self["config"].getCurrent()[0],
            text=current_text,
        )

    def _normalize_color_input(self, value):
        value = (value or "").strip()
        if not value:
            return "#"
        if not value.startswith("#"):
            value = "#" + value
        hex_part = value[1:]
        if re.match(r"^[0-9A-Fa-f]{6}$", hex_part):
            return "#" + "00" + hex_part.lower()
        if re.match(r"^[0-9A-Fa-f]{8}$", hex_part):
            return "#" + hex_part.lower()
        return value

    def _is_valid_color_input(self, value):
        return bool(re.match(r"^#[0-9A-Fa-f]{8}$", value or ""))

    def _alpha_percent_from_color(self, value):
        value = self._normalize_preview_color(value, "#00080b11")
        try:
            alpha = int(value[1:3], 16)
            percent = int(round((alpha / 255.0) * 100))
            return percent
        except Exception:
            return 0

    def _delayed_preview_refresh(self):
        self._refresh_preview_after_color_edit()

    def _refresh_preview_after_color_edit(self):
        try:
            idx = self["config"].getCurrentIndex()
        except Exception:
            idx = None

        try:
            current = self["config"].getCurrent()
            if current:
                self["config"].invalidate(current)
        except Exception:
            pass

        self.updateDescription()
        self.ShowPicture()
        self.ShowColorPreview()

        try:
            if idx is not None:
                prev_idx = max(0, idx - 1)
                self["config"].setCurrentIndex(prev_idx)
                self.ShowPicture()
                self["config"].setCurrentIndex(idx)
                self["config"].invalidate(self["config"].getCurrent())
        except Exception as e:
            print("refresh preview error:", e)

        self.updateDescription()
        self.ShowPicture()

    def VirtualKeyBoardCallback(self, callback=None):
        if callback is None:
            return

        current = self["config"].getCurrent()
        if not current or len(current) <= 1:
            return

        key = (
            self._current_config_key() if hasattr(self, "_current_config_key") else None
        )
        old_value = current[1].value
        value = callback

        if key in (
            "odem1",
            "odem2",
            "odem3",
            "odem4",
            "odem5",
            "odem6",
            "odem7",
            "odem8",
            "odem9",
            "odem10",
            "odem11",
            "odem12",
            "odem13",
            "odem14",
            "odem15",
            "odem16",
        ):
            value = self._normalize_color_input(callback)
            if not self._is_valid_color_input(value):
                self.session.open(
                    MessageBox,
                    _(
                        "Invalid color value. Use #RRGGBB or #AARRGGBB, for example ff0000 or #80ff0000"
                    ),
                    MessageBox.TYPE_ERROR,
                    timeout=5,
                )
                try:
                    current[1].value = old_value
                    self["config"].invalidate(current)
                except Exception:
                    pass
                self.ShowPicture()
                self.ShowColorPreview()
                return
        elif key and key.endswith("_color1"):
            value = self._normalize_rgb6_input(callback, "")
            if not re.match(r"^[0-9a-f]{6}$", value or ""):
                self.session.open(
                    MessageBox,
                    _(
                        "Invalid color value. Use exactly 6 hex digits, for example ff0000"
                    ),
                    MessageBox.TYPE_ERROR,
                    timeout=5,
                )
                try:
                    current[1].value = old_value
                    self["config"].invalidate(current)
                except Exception:
                    pass
                self.ShowPicture()
                self.ShowColorPreview()
                return
        elif key and key.endswith("_alpha1"):
            value = self._normalize_pct_input(callback, old_value)

        current[1].value = value
        try:
            current[1].save()
        except Exception:
            pass
        self["config"].invalidate(current)

        if (
            key
            in (
                "odem1",
                "odem2",
                "odem3",
                "odem4",
                "odem5",
                "odem6",
                "odem7",
                "odem8",
                "odem9",
                "odem10",
                "odem11",
                "odem12",
                "odem13",
                "odem14",
                "odem15",
                "odem16",
            )
            and cfg.colorSelector.value == "colorcustom"
        ):
            self.ShowPicture()
            try:
                self.previewRefreshTimer.start(50, True)
            except Exception:
                self._refresh_preview_after_color_edit()
        else:
            self.ShowPicture()
        return

    def getCurrentDescription(self):

        try:
            idx = self["config"].getCurrentIndex()
            entry = self["config"].list[idx]

            if entry and len(entry) > 2 and entry[2]:
                return str(entry[2])

            return _("No description available for this option.")
        except Exception as e:
            print("getCurrentDescription error:", e)
            return ""

    def updateDescription(self):
        text = self.getCurrentDescription()
        print("DESCRIPTION:", text)  # debug
        self["description"].setText(text)

    def _custom1_slots(self):
        return list(range(1, 17))

    def _custom1_color_key(self, idx):
        return f"odem{idx}_color1"

    def _custom1_alpha_key(self, idx):
        return f"odem{idx}_alpha1"

    def _normalize_rgb6_input(self, value, fallback="000000"):
        value = (value or "").strip().lower().replace("#", "")
        return value if re.match(r"^[0-9a-f]{6}$", value) else fallback

    def _normalize_pct_input(self, value, fallback="0"):
        value = (value or "").strip()
        if re.match(r"^\d{1,3}$", value):
            return str(max(0, min(100, int(value))))
        return str(fallback)

    def _percent_to_alpha_hex(self, pct_text):
        pct = int(self._normalize_pct_input(pct_text, "0"))
        return f"{int(round((pct / 100.0) * 255)):02X}"

    def _custom1_combined_value(self, idx):
        return "#{}{}".format(
            self._percent_to_alpha_hex(
                getattr(cfg, self._custom1_alpha_key(idx)).value
            ),
            self._normalize_rgb6_input(
                getattr(cfg, self._custom1_color_key(idx)).value, "000000"
            ),
        )

    def _sync_custom1_hex_values(self):
        if cfg.colorSelector.value != "colorcustom":
            return
        for idx in self._custom1_slots():
            getattr(
                cfg, f"odem{idx}").value = self._custom1_combined_value(idx)

    def _color_description_map(self):
        return {
            1: _("Screen background upper color."),
            2: _("Screen background middle color."),
            3: _("Screen background lower color."),
            4: _("Buttons background color."),
            5: _("List background color."),
            6: _("Rounded icon background upper color."),
            7: _("Rounded icon background lower color."),
            8: _("Menu selector middle color."),
            9: _("Menu selector upper and lower color."),
            10: _("Infobar lower color."),
            11: _("Infobar upper color."),
            12: _("Second Infobar background color."),
            13: _("Progress bar background color."),
            14: _("Screen icon background left color."),
            15: _("Screen icon background right color."),
            16: _("window title foreground."),
        }

    def _custom2_slots(self):
        return list(range(1, 17))

    def _custom2_color_key(self, idx):
        return f"odem{idx}_color2"

    def _custom2_alpha_key(self, idx):
        return f"odem{idx}_alpha2"

    def _combine_argb(self, alpha_hex, rgb_hex):
        alpha_hex = (alpha_hex or "00").strip().upper()
        rgb_hex = (rgb_hex or "000000").strip().lower().replace("#", "")
        if len(alpha_hex) != 2:
            alpha_hex = "00"
        if len(rgb_hex) != 6:
            rgb_hex = "000000"
        return f"#{alpha_hex}{rgb_hex}"

    def _custom2_combined_value(self, idx):
        return self._combine_argb(
            getattr(cfg, self._custom2_alpha_key(idx)).value,
            getattr(cfg, self._custom2_color_key(idx)).value,
        )

    def _sync_custom2_hex_values(self):
        if cfg.colorSelector.value != "colorcustom2":
            return
        for idx in self._custom2_slots():
            getattr(
                cfg, f"odem{idx}").value = self._custom2_combined_value(idx)

    def _custom_color_keys(self):
        return [
            "odem1",
            "odem2",
            "odem3",
            "odem4",
            "odem5",
            "odem6",
            "odem7",
            "odem8",
            "odem9",
            "odem10",
            "odem11",
            "odem12",
            "odem13",
            "odem14",
            "odem15",
            "odem16",
        ]

    def _ensure_color_preset_dir(self):
        try:
            if not exists(self.colorPresetDir):
                makedirs(self.colorPresetDir)
            return True
        except Exception as e:
            self.session.open(
                MessageBox,
                _("Could not create preset folder: {}").format(str(e)),
                MessageBox.TYPE_ERROR,
                timeout=5,
            )
            return False

    def _sanitize_preset_name(self, name):
        name = (name or "").strip()
        name = re.sub(r"[^A-Za-z0-9._-]+", "_", name)
        name = name.strip("._-")
        return name

    def _preset_mode_suffix(self, mode):
        """Return the requested filename suffix.

        Keep the ``custum`` spelling for compatibility with the filename format
        requested by the skin maintainer, for example:
        ``night_custum1_color.json`` and ``night_custum2_color.json``.
        """
        if mode == "colorcustom2":
            return "_custum2_color.json"
        return "_custum1_color.json"

    def _preset_mode_label(self, mode):
        return "Custom2" if mode == "colorcustom2" else "Custom1"

    def _mode_from_payload(self, payload):
        mode = str(payload.get("mode", "") or "").strip()
        preset_type = str(payload.get("type", "") or "").strip().lower()
        if mode in ("colorcustom", "colorcustom2"):
            return mode
        if preset_type == "aglare_custom2_colors":
            return "colorcustom2"
        if preset_type == "aglare_custom1_colors":
            return "colorcustom"
        return ""

    def _preset_matches_mode(self, path, mode):
        filename = Path(path).name.lower()
        suffix = self._preset_mode_suffix(mode)
        if filename.endswith(suffix):
            return True

        # Compatibility with presets produced by older plugin versions.
        try:
            with open(path, "r") as f:
                payload = json.load(f)
            payload_mode = self._mode_from_payload(payload)
            if payload_mode:
                return payload_mode == mode
            if mode == "colorcustom2":
                return bool(payload.get("custom2_values") or payload.get("custom2"))
            return bool(payload.get("custom1") or payload.get("colors"))
        except Exception:
            return False

    def _get_color_preset_choices(self, mode):
        try:
            if not exists(self.colorPresetDir):
                return [
                    (
                        "",
                        _("No saved {} color styles").format(
                            self._preset_mode_label(mode)
                        ),
                    )
                ]
            files = sorted(
                [x for x in listdir(self.colorPresetDir)
                 if x.lower().endswith(".json")]
            )
            matching = [
                x
                for x in files
                if self._preset_matches_mode(join(self.colorPresetDir, x), mode)
            ]
            if not matching:
                return [
                    (
                        "",
                        _("No saved {} color styles").format(
                            self._preset_mode_label(mode)
                        ),
                    )
                ]
            return [(join(self.colorPresetDir, f), f) for f in matching]
        except Exception:
            return [
                (
                    "",
                    _("No saved {} color styles").format(
                        self._preset_mode_label(mode)),
                )
            ]

    def _build_current_color_payload(self):
        data = {}
        for key in self._custom_color_keys():
            data[key] = getattr(cfg, key).value
        return data

    def _build_current_custom1_payload(self):
        data = {}
        for idx in self._custom1_slots():
            data[self._custom1_color_key(idx)] = getattr(
                cfg, self._custom1_color_key(idx)
            ).value
            data[self._custom1_alpha_key(idx)] = getattr(
                cfg, self._custom1_alpha_key(idx)
            ).value
        return data

    def _choice_display_name(self, choices, current_value):
        current_value = str(current_value or "").strip()
        for value, label in choices:
            if str(value).strip().lower() == current_value.lower():
                return str(label)
        return current_value

    def _build_current_custom2_payload(self, use_display_names=True):
        """Build Custom2 payload.

        Custom2 is presented as named selections in JSON. A second machine-safe
        block is also exported so imports remain reliable if translations change.
        """
        data = {}
        for idx in self._custom2_slots():
            color_key = self._custom2_color_key(idx)
            alpha_key = self._custom2_alpha_key(idx)
            color_value = getattr(cfg, color_key).value
            alpha_value = getattr(cfg, alpha_key).value
            if use_display_names:
                data[color_key] = self._choice_display_name(
                    BG_COLOR_CHOICES, color_value
                )
                data[alpha_key] = self._choice_display_name(
                    TRANSPARENCY_CHOICES, alpha_value
                )
            else:
                data[color_key] = color_value
                data[alpha_key] = alpha_value
        return data

    def _resolve_choice_value(self, raw_value, choices, fallback):
        """Resolve either a stored selector key or its visible name."""
        if isinstance(raw_value, dict):
            candidates = [
                raw_value.get("value"),
                raw_value.get("name"),
                raw_value.get("label"),
            ]
        else:
            candidates = [raw_value]

        normalized_choices = []
        for value, label in choices:
            normalized_choices.append((str(value).strip(), str(label).strip()))

        for candidate in candidates:
            if candidate is None:
                continue
            candidate = str(candidate).strip()
            candidate_no_hash = candidate.replace("#", "")
            for value, label in normalized_choices:
                if (
                    candidate.lower() == value.lower()
                    or candidate_no_hash.lower() == value.lower()
                ):
                    return value
                if candidate.lower() == label.lower():
                    return value
        return fallback

    def _apply_imported_custom1_payload(self, payload):
        changed = False
        for idx in self._custom1_slots():
            ck = self._custom1_color_key(idx)
            ak = self._custom1_alpha_key(idx)
            if ck in payload:
                getattr(cfg, ck).value = self._normalize_rgb6_input(
                    str(payload[ck]), "000000"
                )
                changed = True
            if ak in payload:
                getattr(cfg, ak).value = self._normalize_pct_input(
                    str(payload[ak]), "0"
                )
                changed = True
        if changed:
            cfg.colorSelector.value = "colorcustom"
            self._sync_custom1_hex_values()
        return changed

    def _apply_imported_custom2_payload(self, payload):
        changed = False
        for idx in self._custom2_slots():
            color_key = self._custom2_color_key(idx)
            alpha_key = self._custom2_alpha_key(idx)
            color_entry = getattr(cfg, color_key)
            alpha_entry = getattr(cfg, alpha_key)
            if color_key in payload:
                color_entry.value = self._resolve_choice_value(
                    payload[color_key], BG_COLOR_CHOICES, color_entry.value
                )
                changed = True
            if alpha_key in payload:
                alpha_entry.value = self._resolve_choice_value(
                    payload[alpha_key], TRANSPARENCY_CHOICES, alpha_entry.value
                )
                changed = True
        if changed:
            cfg.colorSelector.value = "colorcustom2"
            self._sync_custom2_hex_values()
        return changed

    def _apply_imported_combined_colors(self, colors, mode):
        """Import legacy combined #AARRGGBB values into the selected custom mode."""
        changed = False
        for idx in self._custom1_slots():
            key = f"odem{idx}"
            if key not in colors:
                continue
            value = self._normalize_color_input(str(colors[key]))
            if not self._is_valid_color_input(value):
                continue
            alpha_hex = value[1:3].upper()
            rgb_hex = value[3:9].lower()
            if mode == "colorcustom2":
                color_entry = getattr(cfg, self._custom2_color_key(idx))
                alpha_entry = getattr(cfg, self._custom2_alpha_key(idx))
                color_entry.value = self._resolve_choice_value(
                    rgb_hex, BG_COLOR_CHOICES, color_entry.value
                )
                alpha_entry.value = self._resolve_choice_value(
                    alpha_hex, TRANSPARENCY_CHOICES, alpha_entry.value
                )
            else:
                getattr(cfg, self._custom1_color_key(idx)).value = rgb_hex
                pct = int(round((int(alpha_hex, 16) / 255.0) * 100))
                getattr(cfg, self._custom1_alpha_key(idx)).value = str(pct)
            changed = True

        if changed:
            cfg.colorSelector.value = mode
            if mode == "colorcustom2":
                self._sync_custom2_hex_values()
            else:
                self._sync_custom1_hex_values()
        return changed

    def _refresh_import_choice(self, choice_entry, mode):
        if choice_entry is None:
            return
        choices = self._get_color_preset_choices(mode)
        current = choice_entry.value if hasattr(choice_entry, "value") else ""
        valid_values = [v for v, _ in choices]
        if current not in valid_values:
            current = choices[0][0]
        choice_entry.setChoices(choices, default=current)

    def _refresh_import_choices(self):
        self._refresh_import_choice(
            self.import_custom1_colors_choice, "colorcustom")
        self._refresh_import_choice(
            self.import_custom2_colors_choice, "colorcustom2")

    def _strip_known_preset_suffix(self, preset_name):
        for suffix in (
            "_custum1_color",
            "_custum2_color",
            "_custom1_color",
            "_custom2_color",
            "_color",
        ):
            if preset_name.lower().endswith(suffix):
                return preset_name[: -len(suffix)]
        return preset_name

    def _export_color_style_named(self, preset_name, mode):
        preset_name = self._sanitize_preset_name(preset_name)
        if not preset_name:
            self.session.open(
                MessageBox, _("Invalid preset name."), MessageBox.TYPE_ERROR, timeout=4
            )
            return

        if preset_name.lower().endswith(".json"):
            preset_name = preset_name[:-5]
        preset_name = self._strip_known_preset_suffix(preset_name)
        preset_name += self._preset_mode_suffix(mode)

        if not self._ensure_color_preset_dir():
            return

        if mode == "colorcustom2":
            self._sync_custom2_hex_values()
            payload = {
                "name": preset_name,
                "type": "aglare_custom2_colors",
                "version": 3,
                "mode": "colorcustom2",
                "colors": self._build_current_color_payload(),
                "custom2": self._build_current_custom2_payload(use_display_names=True),
                "custom2_values": self._build_current_custom2_payload(
                    use_display_names=False
                ),
            }
        else:
            self._sync_custom1_hex_values()
            payload = {
                "name": preset_name,
                "type": "aglare_custom1_colors",
                "version": 3,
                "mode": "colorcustom",
                "colors": self._build_current_color_payload(),
                "custom1": self._build_current_custom1_payload(),
            }

        out_path = join(self.colorPresetDir, preset_name)
        try:
            with open(out_path, "w") as f:
                json.dump(payload, f, indent=2, sort_keys=True)
            self._refresh_import_choices()
            self.createSetup()
            self.session.open(
                MessageBox,
                _("{} color style exported to {}").format(
                    self._preset_mode_label(mode), out_path
                ),
                MessageBox.TYPE_INFO,
                timeout=4,
            )
        except Exception as e:
            self.session.open(
                MessageBox,
                _("Export failed: {}").format(str(e)),
                MessageBox.TYPE_ERROR,
                timeout=5,
            )

    def _ask_export_color_style_name(self, mode):
        self.session.openWithCallback(
            lambda name: self._export_color_style_named(name, mode),
            VirtualKeyBoard,
            title=_("Enter {} color style name").format(
                self._preset_mode_label(mode)),
            text="",
        )

    def _import_selected_color_style(self, mode):
        choices = self._get_color_preset_choices(mode)
        valid_choices = [(label, value) for value, label in choices if value]
        if not valid_choices:
            self.session.open(
                MessageBox,
                _("No saved {} color style available to import.").format(
                    self._preset_mode_label(mode)
                ),
                MessageBox.TYPE_INFO,
                timeout=4,
            )
            return

        choice_list = [(label, value) for label, value in valid_choices]
        self.session.openWithCallback(
            lambda choice: self._on_color_style_selected(choice, mode),
            ChoiceBox,
            title=_("Select {} color style to import").format(
                self._preset_mode_label(mode)
            ),
            list=choice_list,
        )

    def _save_imported_color_values(self, mode):
        try:
            cfg.colorSelector.save()
        except Exception:
            pass

        for idx in self._custom1_slots():
            try:
                getattr(cfg, f"odem{idx}").save()
            except Exception:
                pass

        for idx in self._custom1_slots():
            try:
                if mode == "colorcustom2":
                    getattr(cfg, self._custom2_color_key(idx)).save()
                    getattr(cfg, self._custom2_alpha_key(idx)).save()
                else:
                    getattr(cfg, self._custom1_color_key(idx)).save()
                    getattr(cfg, self._custom1_alpha_key(idx)).save()
            except Exception:
                pass

        try:
            configfile.save()
        except Exception:
            pass

    def _on_color_style_selected(self, choice, mode):
        if not choice:
            return
        preset_path = choice[1]
        try:
            with open(preset_path, "r") as f:
                payload = json.load(f)

            imported = False
            if mode == "colorcustom2":
                custom2_payload = payload.get("custom2_values") or payload.get(
                    "custom2", {}
                )
                if custom2_payload:
                    imported = self._apply_imported_custom2_payload(
                        custom2_payload)
            else:
                custom1_payload = payload.get("custom1", {})
                if custom1_payload:
                    imported = self._apply_imported_custom1_payload(
                        custom1_payload)

            if not imported:
                imported = self._apply_imported_combined_colors(
                    payload.get("colors", payload), mode
                )

            if not imported:
                raise ValueError(
                    _("{} preset data was not found in this file.").format(
                        self._preset_mode_label(mode)
                    )
                )

            self._save_imported_color_values(mode)
            self.createSetup()
            self.ShowPicture()
            self.ShowColorPreview()
            self.session.open(
                MessageBox,
                _("Imported {} color style: {}").format(
                    self._preset_mode_label(mode), Path(preset_path).name
                ),
                MessageBox.TYPE_INFO,
                timeout=4,
            )
        except Exception as e:
            self.session.open(
                MessageBox,
                _("Import failed: {}").format(str(e)),
                MessageBox.TYPE_ERROR,
                timeout=5,
            )

    def _current_config_key(self):
        current = self["config"].getCurrent()
        if not current or len(current) < 2:
            return None

        entry = current[1]
        for key in (
            "colorSelector",
            "odem1",
            "odem2",
            "odem3",
            "odem4",
            "odem5",
            "odem6",
            "odem7",
            "odem8",
            "odem9",
            "odem10",
            "odem11",
            "odem12",
            "odem13",
            "odem14",
            "odem15",
            "odem16",
            "odem1_color1",
            "odem1_alpha1",
            "odem2_color1",
            "odem2_alpha1",
            "odem3_color1",
            "odem3_alpha1",
            "odem4_color1",
            "odem4_alpha1",
            "odem5_color1",
            "odem5_alpha1",
            "odem6_color1",
            "odem6_alpha1",
            "odem7_color1",
            "odem7_alpha1",
            "odem8_color1",
            "odem8_alpha1",
            "odem9_color1",
            "odem9_alpha1",
            "odem10_color1",
            "odem10_alpha1",
            "odem11_color1",
            "odem11_alpha1",
            "odem12_color1",
            "odem12_alpha1",
            "odem13_color1",
            "odem13_alpha1",
            "odem14_color1",
            "odem14_alpha1",
            "odem15_color1",
            "odem15_alpha1",
            "odem16_color1",
            "odem16_alpha1",
            "odem1_color2",
            "odem1_alpha2",
            "odem2_color2",
            "odem2_alpha2",
            "odem3_color2",
            "odem3_alpha2",
            "odem4_color2",
            "odem4_alpha2",
            "odem5_color2",
            "odem5_alpha2",
            "odem6_color2",
            "odem6_alpha2",
            "odem7_color2",
            "odem7_alpha2",
            "odem8_color2",
            "odem8_alpha2",
            "odem9_color2",
            "odem9_alpha2",
            "odem10_color2",
            "odem10_alpha2",
            "odem11_color2",
            "odem11_alpha2",
            "odem12_color2",
            "odem12_alpha2",
            "odem13_color2",
            "odem13_alpha2",
            "odem14_color2",
            "odem14_alpha2",
            "odem15_color2",
            "odem15_alpha2",
            "odem16_color2",
            "odem16_alpha2",
        ):
            try:
                if getattr(cfg, key) is entry:
                    return key
            except Exception:
                pass
        return None

    def _is_custom_color_preview_entry(self):
        key = self._current_config_key()
        return key in (
            "colorSelector",
            "odem1",
            "odem2",
            "odem3",
            "odem4",
            "odem5",
            "odem6",
            "odem7",
            "odem8",
            "odem9",
            "odem10",
            "odem11",
            "odem12",
            "odem13",
            "odem14",
            "odem15",
            "odem16",
            "odem1_color1",
            "odem1_alpha1",
            "odem2_color1",
            "odem2_alpha1",
            "odem3_color1",
            "odem3_alpha1",
            "odem4_color1",
            "odem4_alpha1",
            "odem5_color1",
            "odem5_alpha1",
            "odem6_color1",
            "odem6_alpha1",
            "odem7_color1",
            "odem7_alpha1",
            "odem8_color1",
            "odem8_alpha1",
            "odem9_color1",
            "odem9_alpha1",
            "odem10_color1",
            "odem10_alpha1",
            "odem11_color1",
            "odem11_alpha1",
            "odem12_color1",
            "odem12_alpha1",
            "odem13_color1",
            "odem13_alpha1",
            "odem14_color1",
            "odem14_alpha1",
            "odem15_color1",
            "odem15_alpha1",
            "odem16_color1",
            "odem16_alpha1",
            "odem1_color2",
            "odem1_alpha2",
            "odem2_color2",
            "odem2_alpha2",
            "odem3_color2",
            "odem3_alpha2",
            "odem4_color2",
            "odem4_alpha2",
            "odem5_color2",
            "odem5_alpha2",
            "odem6_color2",
            "odem6_alpha2",
            "odem7_color2",
            "odem7_alpha2",
            "odem8_color2",
            "odem8_alpha2",
            "odem9_color2",
            "odem9_alpha2",
            "odem10_color2",
            "odem10_alpha2",
            "odem11_color2",
            "odem11_alpha2",
            "odem12_color2",
            "odem12_alpha2",
            "odem13_color2",
            "odem13_alpha2",
            "odem14_color2",
            "odem14_alpha2",
            "odem15_color2",
            "odem15_alpha2",
            "odem16_color2",
            "odem16_alpha2",
        )

    def _normalize_preview_color(self, value, fallback):
        value = (value or "").strip()
        if len(value) == 9 and value.startswith("#"):
            return value
        return fallback

    def _hex_to_preview_rgb(self, value, fallback):
        value = self._normalize_preview_color(value, fallback)
        try:
            r = int(value[3:5], 16)
            g = int(value[5:7], 16)
            b = int(value[7:9], 16)
            return (r, g, b)
        except Exception:
            return (32, 32, 32)

    def _load_preview_font(self, size=24):
        font_candidates = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/DejaVuSans.ttf",
        ]
        for font_path in font_candidates:
            try:
                if fileExists(font_path):
                    return ImageFont.truetype(font_path, size)
            except Exception:
                pass
        try:
            return ImageFont.load_default()
        except Exception:
            return None

    def _draw_preview_text_center(
        self, draw, text, y, width=498, fill=(255, 255, 255), size=24
    ):
        font = self._load_preview_font(size)
        try:
            bbox = draw.textbbox((0, 0), text, font=font)
            text_w = bbox[2] - bbox[0]
        except Exception:
            text_w = len(text) * max(6, int(size * 0.6))
        x = max(0, int((width - text_w) / 2))
        try:
            draw.text((x, y), text, fill=fill, font=font)
        except Exception:
            draw.text((x, y), text, fill=fill)

    def _get_preview_color_value(self):
        key = self._current_config_key()
        fallback_map = {
            "odem1": "#00080b11",
            "odem2": "#002d3d5b",
            "odem3": "#00222e47",
            "odem4": "#001a2336",
            "odem5": "#00171a1c",
            "odem6": "#0028343b",
            "odem7": "#003e4b53",
            "odem8": "#00283752",
            "odem9": "#004d5e7c",
            "odem10": "#001d283c",
            "odem11": "#441d283c",
            "odem12": "#10171a1c",
            "odem13": "#005a5a5a",
            "odem14": "#0023314c",
            "odem15": "#000c101b",
            "odem16": "#00ededed",
        }

        if key in fallback_map:
            return self._normalize_preview_color(
                getattr(cfg, key).value, fallback_map[key]
            ), key

        for idx in self._custom1_slots():
            if key in (self._custom1_color_key(idx), self._custom1_alpha_key(idx)):
                return self._custom1_combined_value(idx), f"odem{idx}"

        for idx in self._custom2_slots():
            if key in (self._custom2_color_key(idx), self._custom2_alpha_key(idx)):
                return self._custom2_combined_value(idx), f"odem{idx}"

        if cfg.colorSelector.value == "colorcustom":
            return self._custom1_combined_value(1), "odem1"
        if cfg.colorSelector.value == "colorcustom2":
            return self._custom2_combined_value(1), "odem1"

        return self._normalize_preview_color(cfg.odem1.value, "#00080b11"), "odem1"

    def _get_dynamic_preview_path(self):
        preview_path = "/tmp/aglare_dynamic_preview.png"
        color_value, color_key = self._get_preview_color_value()
        rgb = self._hex_to_preview_rgb(color_value, "#00080b11")
        if is_wqhd():
            image = Image.new("RGB", (664, 373), rgb)
            draw = ImageDraw.Draw(image)

            # Border
            draw.rectangle((0, 0, 663, 372), outline=(255, 255, 255), width=3)
            draw.rectangle((8, 8, 655, 364), outline=(0, 0, 0), width=1)

            # Text background strip
            strip_fill = (0, 0, 0)
            draw.rectangle((24, 21, 640, 139), fill=strip_fill)
            draw.rectangle((24, 237, 640, 349), fill=strip_fill)

            alpha_percent = self._alpha_percent_from_color(color_value)

            self._draw_preview_text_center(
                draw, "COLOR PREVIEW", 32, width=664, size=40
            )
            self._draw_preview_text_center(
                draw, f"{color_key} = {color_value}", 77, width=664, size=32
            )
            self._draw_preview_text_center(
                draw, f"Transparency: {alpha_percent}%", 259, width=664, size=35
            )
            self._draw_preview_text_center(
                draw, "0% = fully visible, 100% = max alpha", 301, width=664, size=24
            )
        else:
            image = Image.new("RGB", (498, 280), rgb)
            draw = ImageDraw.Draw(image)

            # Border
            draw.rectangle((0, 0, 497, 279), outline=(255, 255, 255), width=2)
            draw.rectangle((6, 6, 491, 273), outline=(0, 0, 0), width=1)

            # Text background strip
            strip_fill = (0, 0, 0)
            draw.rectangle((18, 16, 480, 104), fill=strip_fill)
            draw.rectangle((18, 178, 480, 262), fill=strip_fill)

            alpha_percent = self._alpha_percent_from_color(color_value)

            self._draw_preview_text_center(
                draw, "COLOR PREVIEW", 24, width=498, size=30
            )
            self._draw_preview_text_center(
                draw, f"{color_key} = {color_value}", 58, width=498, size=24
            )
            self._draw_preview_text_center(
                draw, f"Transparency: {alpha_percent}%", 194, width=498, size=26
            )
            self._draw_preview_text_center(
                draw, "0% = fully visible, 100% = max alpha", 226, width=498, size=18
            )

        image.save(preview_path, "PNG")
        return preview_path

    def _get_screen_preview_for_current_color(self):
        key = self._current_config_key()
        if not key:
            return None
        m = re.match(r"odem(\d+)(?:_(?:color1|alpha1|color2|alpha2))?$", key)
        if not m:
            return None
        path = f"{SYSTEM_DIR}/screens/odem{m.group(1)}.jpg"
        if fileExists(path):
            return convert_image(path)
        return None

    def _get_color_chip_preview_path(self):
        preview_path = "/tmp/aglare_color_chip_preview.png"
        color_value, _ = self._get_preview_color_value()
        rgb = self._hex_to_preview_rgb(color_value, "#00080b11")
        if is_wqhd():
            image = Image.new("RGB", (133, 133), rgb)
            draw = ImageDraw.Draw(image)
            draw.rectangle((0, 0, 132, 132), outline=(255, 255, 255), width=3)
        else:
            image = Image.new("RGB", (100, 100), rgb)
            draw = ImageDraw.Draw(image)
            draw.rectangle((0, 0, 99, 99), outline=(255, 255, 255), width=2)

        image.save(preview_path, "PNG")
        return preview_path

    def _sync_infobar_dependents_for_style(self):
        current_style = cfg.InfobarStyle.value
        if current_style == "infobar_base6":
            cfg.InfobarECM.value = "infobar_ecm_off"
            cfg.InfobarPosterx.value = "infobar_posters_posterx_off"
            cfg.InfobarXtraevent.value = "infobar_posters_xtraevent_off"
        elif current_style == "infobar_base5":
            cfg.InfobarECM.value = "infobar_ecm_off"
            if cfg.InfobarPosterx.value not in (
                "infobar_posters_posterx_off",
                "infobar_posters_posterx_cd1",
                "infobar_posters_posterx_cd2",
            ):
                cfg.InfobarPosterx.value = "infobar_posters_posterx_off"
            if cfg.InfobarXtraevent.value not in (
                "infobar_posters_xtraevent_off",
                "infobar_posters_xtraevent_cd",
            ):
                cfg.InfobarXtraevent.value = "infobar_posters_xtraevent_off"

    def createSetup(self):
        try:
            self.editListEntry = None
            self.export_custom1_colors_action = None
            self.import_custom1_colors_choice = None
            self.export_custom2_colors_action = None
            self.import_custom2_colors_choice = None
            is_ecm_on = cfg.InfobarECM.value == "infobar_ecm_on"

            current_style = cfg.InfobarStyle.value
            is_style5_cd = current_style == "infobar_base5"
            is_style6_default = current_style == "infobar_base6"

            if current_style in ("infobar_base5", "infobar_base6"):
                self._sync_infobar_dependents_for_style()

            is_ecm_on = cfg.InfobarECM.value == "infobar_ecm_on"

            if is_style6_default:
                posterx_choices = [
                    ("infobar_posters_posterx_off", _("OFF")),
                ]
            elif is_style5_cd:
                posterx_choices = [
                    ("infobar_posters_posterx_off", _("OFF")),
                    ("infobar_posters_posterx_cd1", _("CD1")),
                    ("infobar_posters_posterx_cd2", _("CD2")),
                ]
            elif is_ecm_on:
                posterx_choices = [
                    ("infobar_posters_posterx_off", _("OFF")),
                    ("infobar_posters_posterx_ecm", _("1 poster")),
                ]
            else:
                posterx_choices = [
                    ("infobar_posters_posterx_off", _("OFF")),
                    ("infobar_posters_posterx_on", _("ON")),
                    ("infobar_posters_posterx_on_all1", _("ALL1")),
                    ("infobar_posters_posterx_on_all2", _("ALL2")),
                ]

            if cfg.InfobarPosterx.value not in [v for v, _ in posterx_choices]:
                cfg.InfobarPosterx.value = posterx_choices[0][0]
            cfg.InfobarPosterx.setChoices(posterx_choices)

            # Handle InfobarXtraevent choices
            if is_style6_default:
                xtraevent_choices = [
                    ("infobar_posters_xtraevent_off", _("OFF")),
                ]
            elif is_style5_cd:
                xtraevent_choices = [
                    ("infobar_posters_xtraevent_off", _("OFF")),
                    ("infobar_posters_xtraevent_cd", _("CD")),
                ]
            elif is_ecm_on:
                xtraevent_choices = [
                    ("infobar_posters_xtraevent_off", _("OFF")),
                    ("infobar_posters_xtraevent_ecm", _("1 poster")),
                ]
            else:
                xtraevent_choices = [
                    ("infobar_posters_xtraevent_off", _("OFF")),
                    ("infobar_posters_xtraevent_on", _("ON")),
                ]
                if current_style == "infobar_base1":
                    xtraevent_choices.append(
                        ("infobar_posters_xtraevent_info", _("Backdrop"))
                    )

            if cfg.InfobarXtraevent.value not in [v for v, _ in xtraevent_choices]:
                cfg.InfobarXtraevent.value = xtraevent_choices[0][0]
            cfg.InfobarXtraevent.setChoices(xtraevent_choices)

            # Handle InfobarStyle choices
            infobar_style_choices = [
                ("infobar_base1", _("Default")),
                ("infobar_base2", _("Style2")),
                ("infobar_base3", _("Style3")),
                ("infobar_base4", _("Style4")),
                ("infobar_base5", _("Style5 CD")),
                ("infobar_base6", _("Style6")),
                ("infobar_base7", _("Style7")),
            ]

            if current_style not in [v for v, _ in infobar_style_choices]:
                cfg.InfobarStyle.value = "infobar_base1"
            cfg.InfobarStyle.setChoices(infobar_style_choices)

            list = []
            section = "-------------------------( GENERAL SKIN  SETUP )------------------------"
            list.append((_(section), NoSave(ConfigNothing())))
            list.append(
                getConfigListEntry(
                    _("Skin Resolution:"),
                    cfg.Resolution,
                    _("Select the skin resolution. Requires GUI restart."),
                )
            )
            list.append(
                getConfigListEntry(
                    _("Color Style:"),
                    cfg.colorSelector,
                    _(
                        "Select main color of the skin. Custom = write RGB hex and transparency percent. Custom2 = choose predefined color and transparency."
                    ),
                )
            )
            list.append(
                getConfigListEntry(
                    _("Enable WebUI:"),
                    cfg.webui_enabled,
                    _("Enable or disable WebUI interface (port %d by default).") % cfg.webui_port.value,
                )
            )
            if cfg.webui_enabled.value:
                list.append(
                    getConfigListEntry(
                        _("WebUI Port:"),
                        cfg.webui_port,
                        _("Port used by WebUI server (default: 4004)."),
                    )
                )
            desc_map = self._color_description_map()
            if cfg.colorSelector.value == "colorcustom":
                section = " ----------( Start Of Colors )----------"
                list.append((_(section), NoSave(ConfigNothing())))
                for idx in self._custom1_slots():
                    list.append(
                        getConfigListEntry(
                            _("  odem{} color").format(idx),
                            getattr(cfg, self._custom1_color_key(idx)),
                            desc_map.get(idx, ""),
                        )
                    )
                    list.append(
                        getConfigListEntry(
                            _("  odem{} transparency %").format(idx),
                            getattr(cfg, self._custom1_alpha_key(idx)),
                            _(
                                "Transparency percent for odem{}. 0 = OFF, 100 = fully transparent."
                            ).format(idx),
                        )
                    )
                self.export_custom1_colors_action = NoSave(ConfigNothing())
                self.import_custom1_colors_choice = ConfigSelection(
                    default="", choices=self._get_color_preset_choices("colorcustom")
                )
                list.append(
                    getConfigListEntry(
                        _("  Export Custom1 colors (OK)"),
                        self.export_custom1_colors_action,
                        _(
                            "Export Custom1 color values to /etc/enigma2/aglare as <name>_custum1_color.json."
                        ),
                    )
                )
                list.append(
                    getConfigListEntry(
                        _("  Import Custom1 colors"),
                        self.import_custom1_colors_choice,
                        _(
                            "Select a saved Custom1 JSON color style from /etc/enigma2/aglare, then press OK to import it."
                        ),
                    )
                )
                section = " ----------( End Of Colors )----------"
                list.append((_(section), NoSave(ConfigNothing())))
            elif cfg.colorSelector.value == "colorcustom2":
                section = " ----------( Start Of Colors )----------"
                list.append((_(section), NoSave(ConfigNothing())))
                for idx in self._custom2_slots():
                    list.append(
                        getConfigListEntry(
                            _("  odem{} color").format(idx),
                            getattr(cfg, self._custom2_color_key(idx)),
                            desc_map.get(idx, ""),
                        )
                    )
                    list.append(
                        getConfigListEntry(
                            _("  odem{} transparency").format(idx),
                            getattr(cfg, self._custom2_alpha_key(idx)),
                            _("Select transparency for odem{}.").format(idx),
                        )
                    )
                self.export_custom2_colors_action = NoSave(ConfigNothing())
                self.import_custom2_colors_choice = ConfigSelection(
                    default="", choices=self._get_color_preset_choices("colorcustom2")
                )
                list.append(
                    getConfigListEntry(
                        _("  Export Custom2 colors (OK)"),
                        self.export_custom2_colors_action,
                        _(
                            "Export Custom2 named color and transparency selections to /etc/enigma2/aglare as <name>_custum2_color.json."
                        ),
                    )
                )
                list.append(
                    getConfigListEntry(
                        _("  Import Custom2 colors"),
                        self.import_custom2_colors_choice,
                        _(
                            "Select a saved Custom2 JSON color style from /etc/enigma2/aglare, then press OK to import it."
                        ),
                    )
                )
                section = " ----------( End Of Colors )----------"
                list.append((_(section), NoSave(ConfigNothing())))
            list.append(
                getConfigListEntry(
                    _("Select Your Font:"), cfg.FontStyle, _(
                        "Select font style.")
                )
            )
            list.append(getConfigListEntry(_("Skin Style:"), cfg.skinSelector))
            list.append(
                getConfigListEntry(
                    _("Animation Style"), cfg.anim_style, _(
                        "Select Animation Style")
                )
            )
            list.append(
                getConfigListEntry(
                    _("Animation Speed"), cfg.anim_speed, _(
                        "Select Animation Speed")
                )
            )
            list.append(
                getConfigListEntry(
                    _("VolumeBar Style:"), cfg.VolumeBar, _(
                        "Select volume style.")
                )
            )

            section = "-------------------------( INFOBAR SETUP )-----------------------------"
            list.append((_(section), NoSave(ConfigNothing())))
            list.append(
                getConfigListEntry(
                    _("InfoBar Style:"),
                    cfg.InfobarStyle,
                    _(
                        "Select infobar style. Style5 forces ECM off and allows only OFF/CD for PosterX and Xtraevent. Style6 forces OFF for ECM, PosterX, and Xtraevent."
                    ),
                )
            )
            list.append(
                getConfigListEntry(
                    _("InfoBar ECM:"), cfg.InfobarECM, _(
                        "ON/OFF ECM in infobar style.")
                )
            )
            list.append(
                getConfigListEntry(
                    _("InfoBar PosterX:"), cfg.InfobarPosterx, _(
                        "Select posterx.")
                )
            )
            list.append(
                getConfigListEntry(
                    _("InfoBar Xtraevent:"),
                    cfg.InfobarXtraevent,
                    _("Select xtraevent."),
                )
            )
            list.append(
                getConfigListEntry(
                    _("InfoBar Date:"), cfg.InfobarDate, _(
                        "Shows date on infobar.")
                )
            )
            list.append(
                getConfigListEntry(
                    _("InfoBar Weather:"),
                    cfg.InfobarWeather,
                    _("Shows weather on infobar."),
                )
            )
            list.append(
                getConfigListEntry(
                    _("SecondInfobar Style:"),
                    cfg.SecondInfobarStyle,
                    _("Select second infobar style."),
                )
            )
            list.append(
                getConfigListEntry(
                    _("SecondInfobar Weather:"),
                    cfg.SecondInfobarWeather,
                    _("Shows weather on second infobar."),
                )
            )
            list.append(
                getConfigListEntry(
                    _("SecondInfobar Posterx:"),
                    cfg.SecondInfobarPosterx,
                    _("Select posterx."),
                )
            )
            list.append(
                getConfigListEntry(
                    _("SecondInfobar Xtraevent:"),
                    cfg.SecondInfobarXtraevent,
                    _("Select xtraevent."),
                )
            )

            section = "---------------------( CHANNEL SELECTION SETUP )-----------------------"
            list.append((_(section), NoSave(ConfigNothing())))
            list.append(
                getConfigListEntry(
                    _("ChannelSelection Style:"),
                    cfg.ChannSelector,
                    _("Select channel selection screen style."),
                )
            )
            list.append(
                getConfigListEntry(
                    _("ChannelSelectionPIG Style:"),
                    cfg.ChannSelectorPIG,
                    _("Select channel selection PIG screen style."),
                )
            )
            list.append(
                getConfigListEntry(
                    _("EventView Style:"),
                    cfg.EventView,
                    _("Select event view screen style."),
                )
            )

            section = "-----------------------( EVENT DISPLAY TOGGLES )-----------------------"
            list.append((_(section), NoSave(ConfigNothing())))
            list.append(
                getConfigListEntry(
                    _("Enable Poster:"),
                    cfg.show_poster,
                    _("Enable or disable the display of posters."),
                )
            )
            list.append(
                getConfigListEntry(
                    _("Enable Backdrop:"),
                    cfg.show_backdrop,
                    _("Enable or disable the display of backdrops."),
                )
            )
            list.append(
                getConfigListEntry(
                    _("Enable Logo:"),
                    cfg.show_logo,
                    _("Enable or disable the display of channel/event logos."),
                )
            )
            list.append(
                getConfigListEntry(
                    _("Enable Rating Star:"),
                    cfg.show_stars,
                    _(
                        "This operation enable the display of rating stars for events, based on the selected rating source."
                    ),
                )
            )
            list.append(
                getConfigListEntry(
                    _("Enable Parental Icons:"),
                    cfg.info_parental_mode,
                    _(
                        "Show parental guidance icons on events to indicate content rating and age suitability."
                    ),
                )
            )
            list.append(
                getConfigListEntry(
                    _("Enable Display InfoEvents:"),
                    cfg.info_display_mode,
                    _(
                        "Enable the display of extended event information, including full cast, crew, plot details, and other metadata, in the info widget."
                    ),
                )
            )
            list.append(
                getConfigListEntry(
                    _("Enable Display Genre icons:"),
                    cfg.genre_source,
                    _(
                        "Show icons representing the genre of each event (e.g., action, comedy, drama)"
                    ),
                )
            )
            list.append(
                getConfigListEntry(
                    _("Enable Cast:"),
                    cfg.show_cast,
                    _("Enable or disable the display of cast pictures."),
                )
            )
            list.append(
                getConfigListEntry(
                    _("Enable Cast Info:"),
                    cfg.show_cast_info,
                    _("Enable or disable the display of cast name."),
                )
            )
            list.append(
                getConfigListEntry(
                    _("Enable Company:"),
                    cfg.show_company,
                    _("Enable or disable the display of production companies."),
                )
            )

            section = "--------------------------( Special Appearance )-----------------------"
            list.append((_(section), NoSave(ConfigNothing())))
            list.append(
                getConfigListEntry(
                    _("Channel Foreground Color:"),
                    cfg.ChannForegroundColor,
                    _("Select channel list foreground color."),
                )
            )
            list.append(
                getConfigListEntry(
                    _("Channel Selected Foreground Color:"),
                    cfg.ChannForegroundColorSelected,
                    _("Select channel list selected foreground color."),
                )
            )
            list.append(
                getConfigListEntry(
                    _("Channel Description Color:"),
                    cfg.ChannServiceDescriptionColor,
                    _("Select channel list description color."),
                )
            )
            list.append(
                getConfigListEntry(
                    _("Channel Selected Description Color:"),
                    cfg.ChannServiceDescriptionColorSelected,
                    _("Select channel list se;ected description color."),
                )
            )
            list.append(
                getConfigListEntry(
                    _("Channel Scrollbar Foreground Color:"),
                    cfg.ChannScrollbarForegroundColor,
                    _("Select channel list scrollbar foreground color."),
                )
            )
            list.append(
                getConfigListEntry(
                    _("ECM Short Format:"),
                    cfg.myemupara,
                    _(
                        "Select which ECM fields are shown when the skin uses Short MYEMUPARA."
                    ),
                )
            )
            list.append(
                getConfigListEntry(
                    _("Bitrate Unit:"),
                    cfg.bitrate_unit,
                    _("Choose whether bitrate is shown in Kb/s or Mb/s."),
                )
            )

            section = "--------------------------( EMC DISPLAY TOGGLES )-----------------------"
            list.append((_(section), NoSave(ConfigNothing())))
            list.append(
                getConfigListEntry(
                    _("EMC screens Style:"), cfg.Emc, _("Select EMC style.")
                )
            )
            list.append(
                getConfigListEntry(
                    _("Enable Display XMC Poster:"),
                    cfg.xemc_poster,
                    _("Show poster from movie in local folder"),
                )
            )
            list.append(
                getConfigListEntry(
                    _("Enable Display XMC Backdrop:"),
                    cfg.xemc_backdrop,
                    _("Show backdrop from movie in local folder"),
                )
            )
            list.append(
                getConfigListEntry(
                    _("Enable Display XMC Logo:"),
                    cfg.xemc_logo,
                    _("Show logo from movie in local folder"),
                )
            )
            list.append(
                getConfigListEntry(
                    _("Enable Display XMC Info:"),
                    cfg.xemc_info,
                    _("Show info from movie in local folder"),
                )
            )
            list.append(
                getConfigListEntry(
                    _("Enable Display XMC Star:"),
                    cfg.xemc_star,
                    _("Show star from movie in local folder"),
                )
            )
            list.append(
                getConfigListEntry(
                    _("Enable Display XMC Cast:"),
                    cfg.xemc_cast,
                    _("Show cast from movie in local folder"),
                )
            )
            list.append(
                getConfigListEntry(
                    _("Enable Display XMC Parental:"),
                    cfg.xemc_parental,
                    _("Show parental from movie in local folder"),
                )
            )

            section = (
                "--------------------------( Special Plugins )-----------------------"
            )
            list.append((_(section), NoSave(ConfigNothing())))
            list.append(
                getConfigListEntry(
                    _("Support SubsSupport Skins:"),
                    cfg.Subssupportskins,
                    _("ON/OFF SubsSupport Skins."),
                )
            )
            list.append(
                getConfigListEntry(
                    _("Support E2iplayer Skins:"),
                    cfg.E2iplayerskins,
                    _("ON/OFF E2iplayer Skins."),
                )
            )

            section = "--------------------------( UTILITY SKIN SETUP )------------------------"
            list.append((_(section), NoSave(ConfigNothing())))
            list.append(
                getConfigListEntry(
                    _("Remove all png (poster - backdrop) (OK)"),
                    cfg.png,
                    _(
                        "This operation remove all png from folder device (Poster-Backdrop)"
                    ),
                )
            )

            section = "---------------------------( APIKEY SKIN SETUP )------------------------"
            list.append((_(section), NoSave(ConfigNothing())))
            list.append(
                getConfigListEntry(
                    "API KEY SETUP:", cfg.actapi, _("Settings Apikey Server")
                )
            )

            if cfg.actapi.value:
                for api in api_key_manager.API_CONFIG:
                    upper = api.upper()
                    list.append(
                        getConfigListEntry(
                            f"{upper}:",
                            getattr(cfg, api),
                            _(f"Activate/Deactivate {upper}"),
                        )
                    )

                    if getattr(cfg, api).value:
                        cfg_ap = api_key_manager.API_CONFIG[api]
                        list.append(
                            getConfigListEntry(
                                f"-- Load Key {upper}",
                                cfg_ap["load_action"],
                                _(f"Load from /tmp/{api}key.txt"),
                            )
                        )
                        list.append(
                            getConfigListEntry(
                                f"-- Set key {upper}",
                                cfg_ap["config_entry"],
                                _(f"Personal API key for {upper}"),
                            )
                        )
                section = "------------------------------------------------------------------------"
                list.append((_(section), NoSave(ConfigNothing())))
                if cfg.actapi.value:
                    list.append(
                        getConfigListEntry(
                            "Use Cache on download:",
                            cfg.cache,
                            _(
                                "Enable or disable caching during event download to speed up repeated searches."
                            ),
                        )
                    )
                    list.append(
                        getConfigListEntry(
                            _("Download Poster Size"),
                            cfg.download_poster_size,
                            _("Select Poster Size"),
                        )
                    )
                    list.append(
                        getConfigListEntry(
                            _("Download Backdrop Size"),
                            cfg.download_backdrop_size,
                            _("Select Backdrop Size"),
                        )
                    )
                    list.append(
                        getConfigListEntry(
                            _("Download now poster"),
                            cfg.download_now_poster,
                            _("Start downloading poster immediately"),
                        )
                    )
                    list.append(
                        getConfigListEntry(
                            _("Automatic download of poster"),
                            cfg.pstdown,
                            _(
                                "Automatically fetch posters for favorite events based on EPG"
                            ),
                        )
                    )
                    if cfg.pstdown.value is True:
                        list.append(
                            getConfigListEntry(
                                _("Set Time our - minute for Poster download"),
                                cfg.pscan_time,
                                _(
                                    "Configure the delay time (in minutes) before starting the automatic poster download"
                                ),
                            )
                        )
                    list.append(
                        getConfigListEntry(
                            _("Download now backdrop"),
                            cfg.download_now_backdrop,
                            _("Start downloading backdrop immediately"),
                        )
                    )
                    list.append(
                        getConfigListEntry(
                            _("Automatic download of backdrop"),
                            cfg.bkddown,
                            _(
                                "Automatically fetch backdrop for favorite events based on EPG"
                            ),
                        )
                    )
                    if cfg.bkddown.value is True:
                        list.append(
                            getConfigListEntry(
                                _("Set Time our - minute for Backdrop download"),
                                cfg.bscan_time,
                                _(
                                    "Configure the delay time (in minutes) before starting the automatic poster download"
                                ),
                            )
                        )

            self["config"].list = list
            self["config"].l.setList(list)
            self.updateDescription()
        except KeyError:
            print("keyError")

    def Checkskin(self):
        self.session.openWithCallback(
            self.Checkskin2,
            MessageBox,
            _(
                "[Checkskin] This operation checks if the skin has its components (not guaranteed)...\nDo you really want to continue?"
            ),
            MessageBox.TYPE_YESNO,
        )

    def Checkskin2(self, answer):
        if answer:
            from .addons import checkskin

            self.check_module = eTimer()
            check = checkskin.check_module_skin()
            try:
                self.check_module_conn = self.check_module.timeout.connect(
                    check)
            except BaseException:
                self.check_module.callback.append(check)
            self.check_module.start(100, True)
            self.openVi()

    def openVi(self, callback=""):
        from .addons.File_Commander import File_Commander

        user_log = "/tmp/my_debug.log"
        if fileExists(user_log):
            self.session.open(File_Commander, user_log)

    def GetPicturePath(self):
        PicturePath = (
            f"{SYSTEM_DIR}/screens/default.jpg"
        )

        if self._is_custom_color_preview_entry() and cfg.colorSelector.value in (
            "colorcustom",
            "colorcustom2",
        ):
            custom_screen = self._get_screen_preview_for_current_color()
            if custom_screen:
                return custom_screen
            return convert_image(PicturePath)

        current = self["config"].getCurrent()
        returnValue = current[1].value if current and len(
            current) > 1 else None
        if not isinstance(returnValue, str):
            return convert_image(PicturePath)

        path = (
            f"{SYSTEM_DIR}/screens/"
            + returnValue
            + ".jpg"
        )
        if fileExists(path):
            return convert_image(path)
        return convert_image(PicturePath)

    def UpdatePicture(self):
        self.onLayoutFinish.append(self.ShowPicture)

    def ShowPicture(self, data=None):
        if self["Preview"].instance:
            size = self["Preview"].instance.size()
            if size.isNull():
                if is_wqhd():
                    size.setWidth(664)
                    size.setHeight(373)
                else:
                    size.setWidth(498)
                    size.setHeight(280)

            pixmapx = self.GetPicturePath()
            if not fileExists(pixmapx):
                print("Immagine non trovata:", pixmapx)
                return
            png = loadPic(pixmapx, size.width(), size.height(), 0, 0, 0, 1)
            self["Preview"].instance.setPixmap(png)

    def ShowColorPreview(self, data=None):
        if self["ColorPreview"].instance:
            size = self["ColorPreview"].instance.size()
            if size.isNull():
                if is_wqhd():
                    size.setWidth(133)
                    size.setHeight(133)
                else:
                    size.setWidth(100)
                    size.setHeight(100)
            pixmapx = self._get_color_chip_preview_path()
            if not fileExists(pixmapx):
                return
            png = loadPic(pixmapx, size.width(), size.height(), 0, 0, 0, 1)
            self["ColorPreview"].instance.setPixmap(png)

    def DecodePicture(self, PicInfo=None):
        ptr = self.PicLoad.getData()
        if ptr is not None:
            self["Preview"].instance.setPixmap(ptr)
            self["Preview"].instance.show()

    def UpdateComponents(self):
        self.UpdatePicture()

    def info(self):
        from .webui import get_receiver_ip
        ip = get_receiver_ip()
        port = cfg.webui_port.value if hasattr(cfg, "webui_port") else 4004
        web_link = f"http://{ip}:{port}/" if (hasattr(cfg, "webui_enabled") and cfg.webui_enabled.value) else _("Disabled")
        aboutbox = self.session.open(
            MessageBox,
            _(
                "Setup Aglare Skin\nfor {0} v.{1}\n\nby Lululla @2020\n\nSupport forum on linuxsat-support.com\n\nSkinner creator: Odem2014\n\nWebUI Interface:\n{2}"
            ).format(self.setup_title, version, web_link),
            MessageBox.TYPE_INFO,
        )
        aboutbox.setTitle(_("Setup Aglare Skin Info"))

    def removPng(self):
        self.session.openWithCallback(
            self.removPng2,
            MessageBox,
            _(
                "[RemovePng] This operation will remove all PNGs from the device folder (Poster-Backdrop)...\nDo you really want to continue?"
            ),
            MessageBox.TYPE_YESNO,
        )

    def removPng2(self, result):
        if result:
            print("from remove png......")
            removePng()
            print("png are removed")
            aboutbox = self.session.open(
                MessageBox, _(
                    "All png are removed from folder!"), MessageBox.TYPE_INFO
            )
            aboutbox.setTitle(_("Info..."))

    def keyRun(self):
        sel = self["config"].getCurrent()[1]
        if not sel:
            return

        action_map = {
            cfg.png: self.handle_png,
            **{
                getattr(cfg, f"load_{api}_api"): lambda x=api: self.handle_api_load(x)
                for api in api_key_manager.API_CONFIG
            },
            **{
                getattr(cfg, f"{api}_api"): self.KeyText
                for api in api_key_manager.API_CONFIG
            },
            cfg.download_now_poster: lambda: self.handle_download_now_poster(),
            cfg.download_now_backdrop: lambda: self.handle_download_now_backdrop(),
        }

        handler = action_map.get(sel)
        if handler:
            handler()
            return

        if (
            self.export_custom1_colors_action is not None
            and sel is self.export_custom1_colors_action
        ):
            self._ask_export_color_style_name("colorcustom")
            return

        if (
            self.import_custom1_colors_choice is not None
            and sel is self.import_custom1_colors_choice
        ):
            self._import_selected_color_style("colorcustom")
            return

        if (
            self.export_custom2_colors_action is not None
            and sel is self.export_custom2_colors_action
        ):
            self._ask_export_color_style_name("colorcustom2")
            return

        if (
            self.import_custom2_colors_choice is not None
            and sel is self.import_custom2_colors_choice
        ):
            self._import_selected_color_style("colorcustom2")
            return

        key = (
            self._current_config_key() if hasattr(self, "_current_config_key") else None
        )
        if key in (
            "odem1",
            "odem2",
            "odem3",
            "odem4",
            "odem5",
            "odem6",
            "odem7",
            "odem8",
            "odem9",
            "odem10",
            "odem11",
            "odem12",
            "odem13",
            "odem14",
            "odem15",
            "odem16",
        ) or (key and (key.endswith("_color1") or key.endswith("_alpha1"))):
            self.KeyText()

    def handle_download_now_poster(self):
        try:
            current_session = self.session

            cfg.download_now_poster.value = False
            cfg.download_now_poster.save()

            # Collect all enabled providers, including non-API-key providers
            enabled_providers = {}
            using_default_keys = False

            for api, cfgdata in api_key_manager.API_CONFIG.items():
                enabled = getattr(config.plugins.Aglare, api).value
                api_value = cfgdata["config_entry"].value
                is_default = api_value == cfgdata["default_key"]

                if enabled:
                    enabled_providers[api] = True
                    if is_default:
                        using_default_keys = True

            # TMDB is the only enabled provider

            if not enabled_providers:
                raise ValueError(_("No active providers enabled"))

            if using_default_keys:
                current_session.open(
                    MessageBox,
                    _(
                        "Warning: You are using default API keys!\nWe strongly recommend configuring your own API keys in the plugin settings."
                    ),
                    MessageBox.TYPE_INFO,
                    timeout=5,
                )

            current_session.open(
                MessageBox,
                _(
                    "Poster download will start in 2 minutes.\nYou can safely exit this menu."
                ),
                MessageBox.TYPE_INFO,
                timeout=5,
            )

            def _start_download(session_ref=current_session):
                try:
                    startPosterAutoDB(enabled_providers, session=session_ref)
                except Exception as e:
                    reactor.callFromThread(
                        session_ref.open,
                        MessageBox,
                        _("Error: {}").format(str(e)),
                        MessageBox.TYPE_ERROR,
                    )

            reactor.callLater(120, reactor.callInThread, _start_download)

        except Exception as e:
            self.session.open(
                MessageBox,
                _("Poster download error: {}").format(str(e)),
                MessageBox.TYPE_ERROR,
            )

    def handle_download_now_backdrop(self):
        try:
            current_session = self.session

            cfg.download_now_backdrop.value = False
            cfg.download_now_backdrop.save()

            # Get all enabled providers, including non-API-key providers
            enabled_providers = {}
            using_default_keys = False

            for api, cfgdata in api_key_manager.API_CONFIG.items():
                enabled = getattr(config.plugins.Aglare, api).value
                api_value = cfgdata["config_entry"].value
                is_default = api_value == cfgdata["default_key"]

                if enabled:
                    enabled_providers[api] = True
                    if is_default:
                        using_default_keys = True

            # TMDB is the only enabled provider

            if not enabled_providers:
                raise ValueError(_("No active providers enabled"))

            if using_default_keys:
                current_session.open(
                    MessageBox,
                    _(
                        "Warning: You are using default API keys!\nWe strongly recommend configuring your own API keys in the plugin settings."
                    ),
                    MessageBox.TYPE_INFO,
                    timeout=5,
                )

            current_session.open(
                MessageBox,
                _(
                    "Backdrop download will start in 2 minutes.\nYou can safely exit this menu."
                ),
                MessageBox.TYPE_INFO,
                timeout=5,
            )

            def _start_download(session_ref=current_session):
                try:
                    startBackdropAutoDB(enabled_providers, session=session_ref)
                except Exception as e:
                    reactor.callFromThread(
                        session_ref.open,
                        MessageBox,
                        _("Error: {}").format(str(e)),
                        MessageBox.TYPE_ERROR,
                    )

            reactor.callLater(120, reactor.callInThread, _start_download)

        except Exception as e:
            self.session.open(
                MessageBox,
                _("Backdrop download error: {}").format(str(e)),
                MessageBox.TYPE_ERROR,
            )

    def handle_api_load(self, api, answer=None):
        cfg = api_key_manager.API_CONFIG[api]
        api_file = f"/tmp/{api}key.txt"
        skin_file = getattr(api_key_manager, f"{api}_skin")

        if answer is None:
            if fileExists(api_file):
                file_info = stat(api_file)
                if file_info.st_size > 0:
                    self.session.openWithCallback(
                        lambda answer: self.handle_api_load(api, answer),
                        MessageBox,
                        _("Import key {0} from {1}?").format(
                            api.upper(), api_file),
                    )
                else:
                    self.session.open(
                        MessageBox,
                        _("The file %s is empty.") % api_file,
                        MessageBox.TYPE_INFO,
                        timeout=4,
                    )
            else:
                self.session.open(
                    MessageBox,
                    _("The file %s was not found.") % api_file,
                    MessageBox.TYPE_INFO,
                    timeout=4,
                )
        elif answer:
            try:
                with open(api_file, "r") as f:
                    fpage = f.readline().strip()

                if not fpage:
                    raise ValueError(_("Key empty"))

                with open(skin_file, "w") as t:
                    t.write(fpage)

                cfg["config_entry"].setValue(fpage)
                cfg["config_entry"].save()

                self.session.open(
                    MessageBox,
                    _("%s key imported!") % api.upper(),
                    MessageBox.TYPE_INFO,
                    timeout=4,
                )

            except Exception as e:
                self.session.open(
                    MessageBox,
                    _("Error {0}: {1}").format(api.upper(), str(e)),
                    MessageBox.TYPE_ERROR,
                    timeout=4,
                )

        self.createSetup()

    def handleKeyActions(self):
        self.createSetup()
        self.ShowPicture()
        self.ShowColorPreview()
        sel = self["config"].getCurrent()[1]
        if not sel:
            return

        download_actions = {
            cfg.download_now_poster: self.handle_download_now_poster,
            cfg.download_now_backdrop: self.handle_download_now_backdrop,
            cfg.png: self.handle_png,
        }

        if sel in download_actions:
            sel.value = True
            sel.save()
            download_actions[sel]()
            return
        reset_map = {
            cfg.png: (cfg.png, self.handle_png),
            **{
                getattr(cfg, "load_%s_api" % api): (
                    getattr(cfg, "load_%s_api" % api),
                    self.make_api_handler(api),
                )
                for api in api_key_manager.API_CONFIG
            },
        }

        entry_data = reset_map.get(sel)
        if entry_data:
            config_entry, handler = entry_data
            config_entry.setValue(0)
            config_entry.save()
            handler()

    def make_api_handler(self, api):
        def handler():
            self.handle_api_load(api)

        return handler

    def handle_png(self):
        self.removPng()
        cfg.png.setValue(0)
        cfg.png.save()

    def keyLeft(self):
        ConfigListScreen.keyLeft(self)
        self.handleKeyActions()
        self.updateDescription()

    def keyRight(self):
        ConfigListScreen.keyRight(self)
        self.handleKeyActions()
        self.updateDescription()

    def keyDown(self):
        self["config"].instance.moveSelection(self["config"].instance.moveDown)
        self.createSetup()
        self.ShowPicture()
        self.ShowColorPreview()
        self.updateDescription()

    def keyUp(self):
        self["config"].instance.moveSelection(self["config"].instance.moveUp)
        self.createSetup()
        self.ShowPicture()
        self.ShowColorPreview()
        self.updateDescription()

    def changedEntry(self):
        self._sync_custom1_hex_values()
        self._sync_custom2_hex_values()
        self.updateDescription()
        self.ShowPicture()
        self.ShowColorPreview()
        for x in self.onChangedEntry:
            x()

    def getCurrentValue(self):
        if self["config"].getCurrent() and len(self["config"].getCurrent()) > 0:
            return str(self["config"].getCurrent()[1].getText())
        return ""

    def getCurrentEntry(self):
        return self["config"].getCurrent() and self["config"].getCurrent()[0] or ""

    def createSummary(self):
        from Screens.Setup import SetupSummary

        return SetupSummary

    def normalize_hex_color(self, value, fallback):
        value = (value or "").strip()
        if len(value) == 9 and value.startswith("#"):
            return value
        return fallback

    def apply_custom_head_colors(self, content):
        """Apply custom color values to head-color0.xml content."""
        if cfg.colorSelector.value == "colorcustom":
            self._sync_custom1_hex_values()
        elif cfg.colorSelector.value == "colorcustom2":
            self._sync_custom2_hex_values()
        color_map = {
            "wpuc": self.normalize_hex_color(cfg.odem1.value, "#00080b11"),
            "wpmc": self.normalize_hex_color(cfg.odem2.value, "#002d3d5b"),
            "wplc": self.normalize_hex_color(cfg.odem3.value, "#00222e47"),
            "buttonsc": self.normalize_hex_color(cfg.odem4.value, "#001a2336"),
            "mcolor2": self.normalize_hex_color(cfg.odem5.value, "#00171a1c"),
            "mcolor3": self.normalize_hex_color(cfg.odem6.value, "#0028343b"),
            "mcolor4": self.normalize_hex_color(cfg.odem7.value, "#003e4b53"),
            "mcolor5": self.normalize_hex_color(cfg.odem8.value, "#00283752"),
            "mcolor6": self.normalize_hex_color(cfg.odem9.value, "#004d5e7c"),
            "mcolor7": self.normalize_hex_color(cfg.odem12.value, "#10171a1c"),
            "igsdt": self.normalize_hex_color(cfg.odem11.value, "#441d283c"),
            "igsd": self.normalize_hex_color(cfg.odem10.value, "#001d283c"),
            "progbg": self.normalize_hex_color(cfg.odem13.value, "#005a5a5a"),
            "sidec1": self.normalize_hex_color(cfg.odem14.value, "#0023314c"),
            "sidec2": self.normalize_hex_color(cfg.odem15.value, "#000c101b"),
            "chselfg": self.normalize_hex_color(cfg.odem16.value, "#00ededed"),
        }

        for color_name, color_value in color_map.items():
            pattern = r'(<color\s+name="%s"\s+value=")[^"]*("\s*/>)' % re.escape(
                color_name
            )
            content = re.sub(pattern, r"\1%s\2" % color_value, content)

        return content

    def modify_skin_templates_colors(self, content):
        fg_color = cfg.ChannForegroundColor.value
        fg_selected_color = cfg.ChannForegroundColorSelected.value
        desc_color = cfg.ChannServiceDescriptionColor.value
        desc_selected_color = cfg.ChannServiceDescriptionColorSelected.value

        template_pattern = re.compile(
            r'(<template\b(?=[^>]*component="serviceList")(?=[^>]*screens="ChannelSelectionDefault")(?=[^>]*name="(?:Default|2 Lines)")[^>]*>)(.*?)(</template>)',
            re.DOTALL,
        )

        def patch_attr(block, tag_name, must_have, attr_name, new_value):
            pattern = re.compile(
                r'(<%s\b(?=[^>]*%s)[^>]*\b%s=")[^"]*(")'
                % (tag_name, must_have, attr_name),
                re.DOTALL,
            )
            return re.sub(pattern, r"\1%s\2" % new_value, block)

        def patch_template_body(body):
            # Channel/service name colors can inherit from any mode block in ChannelSelectionDefault templates
            for mode_name in ("services", "other", "bouquets"):
                body = patch_attr(
                    body,
                    "mode",
                    'name="%s"' % mode_name,
                    "foregroundColorSelected",
                    fg_selected_color,
                )
                body = patch_attr(
                    body, "mode", 'name="%s"' % mode_name, "foregroundColor", fg_color
                )

            # Description colors come from Title1 entries inside these templates
            body = patch_attr(
                body,
                "text",
                'index="Title1"',
                "foregroundColorSelected",
                desc_selected_color,
            )
            body = patch_attr(
                body, "text", 'index="Title1"', "foregroundColor", desc_color
            )
            return body

        if re.search(template_pattern, content):
            return re.sub(
                template_pattern,
                lambda m: m.group(
                    1) + patch_template_body(m.group(2)) + m.group(3),
                content,
            )
        return content

    def modify_channel_colors(self, content):
        fg_color = cfg.ChannForegroundColor.value
        fg_selected_color = cfg.ChannForegroundColorSelected.value
        desc_color = cfg.ChannServiceDescriptionColor.value
        desc_selected_color = cfg.ChannServiceDescriptionColorSelected.value
        scrollbar_fg_color = cfg.ChannScrollbarForegroundColor.value

        start_marker = "channelselectionmodification:start"
        end_marker = "channelselectionmodification:end"
        single_marker = "channelselectionmodification/"

        # Compile regex patterns
        pattern_start_end = re.compile(
            rf"(<!--\s*{re.escape(start_marker)}\s*-->)(.*?)(<!--\s*{re.escape(end_marker)}\s*-->)",
            re.DOTALL | re.IGNORECASE,
        )
        pattern_single = re.compile(
            rf"(<!--\s*{re.escape(single_marker)}\s*-->)(.*?)(<!--\s*{re.escape(single_marker)}\s*-->)",
            re.DOTALL | re.IGNORECASE,
        )

        def patch_widget_attributes(w_tag):
            # 1. Remove existing color attributes so they don't duplicate
            w_tag = re.sub(r'\s+scrollbarForegroundColor="[^"]*"', "", w_tag)
            w_tag = re.sub(r'\s+foregroundColor="[^"]*"', "", w_tag)
            w_tag = re.sub(r'\s+foregroundColorSelected="[^"]*"', "", w_tag)
            w_tag = re.sub(r'\s+colorServiceDescription="[^"]*"', "", w_tag)
            w_tag = re.sub(
                r'\s+colorServiceDescriptionSelected="[^"]*"', "", w_tag)

            # 2. Setup the new attributes
            new_attrs = f' scrollbarForegroundColor="{scrollbar_fg_color}" foregroundColor="{fg_color}" foregroundColorSelected="{fg_selected_color}" colorServiceDescription="{desc_color}" colorServiceDescriptionSelected="{desc_selected_color}"'

            # 3. Inject them securely right before the closing bracket of the tag
            if w_tag.endswith("/>"):
                return w_tag[:-2] + new_attrs + " />"
            else:
                return w_tag[:-1] + new_attrs + ">"

        def apply_replacements_to_block(match):
            prefix = match.group(1)
            block = match.group(2)
            suffix = match.group(3)

            # Patch any <widget ...> found inside the marker block
            block = re.sub(
                r"<widget[^>]+>", lambda m: patch_widget_attributes(
                    m.group(0)), block
            )
            return prefix + block + suffix

        has_markers = False

        # Apply to start/end marker blocks
        if pattern_start_end.search(content):
            content = pattern_start_end.sub(
                apply_replacements_to_block, content)
            has_markers = True

        # Apply to single marker blocks
        if pattern_single.search(content):
            content = pattern_single.sub(apply_replacements_to_block, content)
            has_markers = True

        # Fallback: If no markers exist in the XML at all, search for the main list widget directly
        if not has_markers:
            content = re.sub(
                r'<widget[^>]+name="list"[^>]*>',
                lambda m: patch_widget_attributes(m.group(0)),
                content,
            )

        return content

    def keySave(self):
        self._sync_infobar_dependents_for_style()
        self._sync_custom1_hex_values()
        self._sync_custom2_hex_values()
        if not skinversion:
            self.session.open(
                MessageBox,
                "Skin version file missing or invalid.",
                MessageBox.TYPE_ERROR,
            )
            self.close()
            return

        self.version = skinversion
        print(f"version skin: {self.version}")

        def load_xml_to_skin_lines(file_path):
            try:
                with open(file_path, "r") as file:
                    return file.readlines()
            except FileNotFoundError:
                print("File not found:", file_path)
                return []

        if not fileExists(self.version):
            print(f"File not found: {self.version}")
            for x in self["config"].list:
                if len(x) > 1:
                    print(f"Cancelling {x[1]}")
                    x[1].cancel()
            self.close()
            return

        print("File exists, proceeding with saving...")
        for x in self["config"].list:
            if len(x) > 1:
                print(f"Saving {x[1]}")
                x[1].save()

        cfg.save()
        configfile.save()

        try:
            if hasattr(cfg, "webui_enabled") and not cfg.webui_enabled.value:
                from .webui import stop_webui
                stop_webui()
            else:
                from .webui import restart_webui
                restart_webui()
        except Exception as e:
            print(f"[Aglare] WebUI toggle error: {e}")

        try:
            cur_skin = skin_name(config.skin.primary_skin.value)
            self.previewFiles = sample_dir(cur_skin, cfg.Resolution.value)
            skin_lines = []

            # Select head file
            if cfg.colorSelector.value in ("colorcustom", "colorcustom2"):
                head_file = "head-color0"
                self._sync_custom2_hex_values()
            else:
                head_file = "head-" + cfg.colorSelector.value

            xml_files = [
                head_file,
                "font-" + cfg.FontStyle.value,
                "infobar-" + cfg.InfobarStyle.value,
                "infobar-" + cfg.InfobarECM.value,
                "infobar-" + cfg.InfobarPosterx.value,
                "infobar-" + cfg.InfobarXtraevent.value,
                "infobar-" + cfg.InfobarDate.value,
                "infobar-" + cfg.InfobarWeather.value,
                "secondinfobar-" + cfg.SecondInfobarStyle.value,
                "secondinfobar-" + cfg.SecondInfobarWeather.value,
                "secondinfobar-" + cfg.SecondInfobarPosterx.value,
                "secondinfobar-" + cfg.SecondInfobarXtraevent.value,
                "eventview-" + cfg.EventView.value,
                "vol-" + cfg.VolumeBar.value,
                "emc-" + cfg.Emc.value,
                "subssupport-" + cfg.Subssupportskins.value,
                "e2iplayer-" + cfg.E2iplayerskins.value,
            ]

            # Load head + font + infobar + secondinfobar
            # indexes 0..11
            for index, filename in enumerate(xml_files[:12]):
                file_path = self.previewFiles + filename + ".xml"

                if index == 0 and cfg.colorSelector.value in (
                    "colorcustom",
                    "colorcustom2",
                ):
                    try:
                        with open(file_path, "r") as f:
                            head_content = f.read()
                        head_content = self.apply_custom_head_colors(
                            head_content)
                        skin_lines.extend(head_content.splitlines(True))
                    except Exception as e:
                        print(
                            f"Error processing custom head file {file_path}: {e}")
                else:
                    skin_lines.extend(load_xml_to_skin_lines(file_path))

            # Special management for channellists
            if cur_skin in ATV_SKINS:
                color_value = cfg.colorSelector.value

                if color_value in COLOR_DIR_MAPPING:
                    color_dir = COLOR_DIR_MAPPING[color_value]
                    window_color_dir = (
                        f"/usr/share/enigma2/{cur_skin}/main/windowcolor/w_{color_dir}/"
                    )
                    window_dest_dir = f"/usr/share/enigma2/{cur_skin}/window/"

                    if exists(window_color_dir):
                        for filename in listdir(window_color_dir):
                            if filename.endswith((".png", ".jpg")):
                                w_src_file = join(window_color_dir, filename)
                                w_dest_file = join(window_dest_dir, filename)
                                try:
                                    shutil.copy2(w_src_file, w_dest_file)
                                except Exception as e:
                                    print(
                                        f"Error copying {w_src_file} to {w_dest_file}: {e}"
                                    )
                    else:
                        print(
                            f"Source directory does not exist: {window_color_dir}")

                channellist_file = (
                    self.previewFiles
                    + "channellist-"
                    + cfg.ChannSelector.value
                    + ".xml"
                )
                try:
                    with open(channellist_file, "r") as f:
                        channellist_content = f.read()
                    channellist_content = self.modify_channel_colors(
                        channellist_content
                    )
                    skin_lines.extend(channellist_content.splitlines(True))
                except FileNotFoundError:
                    print(
                        f"Channel selection file not found: {channellist_file}")

                channellistpig_file = (
                    self.previewFiles
                    + "channellistpig-"
                    + cfg.ChannSelectorPIG.value
                    + ".xml"
                )
                try:
                    with open(channellistpig_file, "r") as f:
                        channellistpig_content = f.read()
                    print("Applying channel colors to PIG:", channellistpig_file)
                    channellistpig_content = self.modify_channel_colors(
                        channellistpig_content
                    )
                    skin_lines.extend(channellistpig_content.splitlines(True))
                except FileNotFoundError:
                    print(
                        f"Channel selection PIG file not found: {channellistpig_file}"
                    )

            else:  # Aglare-FHD-PLI
                channellist_file = (
                    self.previewFiles
                    + "channellist-"
                    + cfg.ChannSelector.value
                    + ".xml"
                )
                try:
                    with open(channellist_file, "r") as f:
                        channellist_content = f.read()
                    channellist_content = self.modify_channel_colors(
                        channellist_content
                    )
                    skin_lines.extend(channellist_content.splitlines(True))
                except FileNotFoundError:
                    print(
                        f"Channel selection file not found: {channellist_file}")

                channellistpig_file = (
                    self.previewFiles
                    + "channellistpig-"
                    + cfg.ChannSelectorPIG.value
                    + ".xml"
                )
                try:
                    with open(channellistpig_file, "r") as f:
                        channellistpig_content = f.read()
                    print("Applying channel colors to PIG:", channellistpig_file)
                    channellistpig_content = self.modify_channel_colors(
                        channellistpig_content
                    )
                    skin_lines.extend(channellistpig_content.splitlines(True))
                except FileNotFoundError:
                    print(
                        f"Channel selection PIG file not found: {channellistpig_file}"
                    )

            # Load remaining files: eventview, vol, e2iplayer
            # indexes 12..14
            for filename in xml_files[12:]:
                skin_lines.extend(
                    load_xml_to_skin_lines(
                        self.previewFiles + filename + ".xml")
                )

            # Load base last
            base_file = "base1.xml" if cfg.skinSelector.value == "base1" and cur_skin != WQHD_SKIN else "base.xml"
            skin_lines.extend(load_xml_to_skin_lines(
                self.previewFiles + base_file))

            print(f"Writing to file: {self.skinFile}")
            with open(self.skinFile, "w") as xFile:
                xFile.writelines(skin_lines)

            # ----- RESOLUTION TEMPLATE COPYING -----
            main_skin_dir = f"/usr/share/enigma2/{cur_skin}/"

            for t_file in ["skin_templates.xml", "skinTemplates.xml"]:
                src_template = join(self.previewFiles, t_file)
                dest_template = join(main_skin_dir, t_file)
                if exists(src_template):
                    try:
                        shutil.copy2(src_template, dest_template)
                        print(
                            f"Copied resolution template: {src_template} to {dest_template}"
                        )
                    except Exception as e:
                        print(f"Error copying template {t_file}: {e}")
                else:
                    print(f"Template source not found: {src_template}")
            # ----------------------------------------

            # Apply custom colors to the freshly copied skinTemplates.xml
            skin_templates_file = join(main_skin_dir, "skinTemplates.xml")
            print("skinTemplates target:", skin_templates_file)
            if fileExists(skin_templates_file):
                try:
                    with open(skin_templates_file, "r") as tf:
                        templates_content = tf.read()
                    original_templates_content = templates_content
                    templates_content = self.modify_skin_templates_colors(
                        templates_content
                    )
                    if templates_content != original_templates_content:
                        with open(skin_templates_file, "w") as tf:
                            tf.write(templates_content)
                        print("Patched skinTemplates colors:",
                              skin_templates_file)
                    else:
                        print(
                            "skinTemplates present but no matching ChannelSelectionDefault templates were changed:",
                            skin_templates_file,
                        )
                except Exception as e:
                    print(
                        f"Error patching skinTemplates colors {skin_templates_file}: {e}"
                    )
            else:
                print("skinTemplates.xml not found:", skin_templates_file)

        except Exception as e:
            self.session.open(
                MessageBox,
                _("Error by processing the skin file: {}").format(str(e)),
                MessageBox.TYPE_ERROR,
            )
            return

        # Attempt dynamic skin reload without restarting the GUI
        try:
            with open("/etc/.restore_skins", "w") as f:
                pass

            from skin import reloadSkins

            reloadSkins()

            if hasattr(self, "session") and hasattr(self.session, "reloadDialogs"):
                self.session.reloadDialogs()

            self.session.open(
                MessageBox,
                _("Skin updated and reloaded successfully."),
                MessageBox.TYPE_INFO,
                timeout=3,
            )
            self.close()

        except Exception as reload_err:
            print("Dynamic reload failed:", reload_err)
            # Fallback to manual restart if dynamic reloading fails on the current image
            restartbox = self.session.openWithCallback(
                self.restartGUI,
                MessageBox,
                _(
                    "Skin updated but dynamic reload failed. GUI needs a restart.\nDo you want to Restart the GUI now?"
                ),
                MessageBox.TYPE_YESNO,
            )
            restartbox.setTitle(_("Restart GUI now?"))

    def restartGUI(self, answer):
        if answer is True:
            self.session.open(TryQuitMainloop, 3)
        else:
            self.close()

    def checkforUpdate(self):
        """Check for updates using the isolated update module."""
        self.updater = PluginUpdater(
            self.session,
            cur_skin=self.setup_title,
            version=version,
            url=fullurl,
            manual=True,
        )

    def keyExit(self):
        self.close()


def removePng():
    # Print message indicating the start of PNG and JPG file removal
    print("Removing PNG and JPG files...")
    if exists(path_poster):
        png_files = glob_glob(join(path_poster, "*.png"))
        jpg_files = glob_glob(join(path_poster, "*.jpg"))
        json_file = glob_glob(join(path_poster, "*.json"))
        files_to_remove = png_files + jpg_files + json_file

        if not files_to_remove:
            print("No PNG or JPG files found in the folder " + path_poster)

        for file in files_to_remove:
            try:
                remove(file)
                print("Removed: " + file)
            except Exception as e:
                print("Error removing " + file + ": " + str(e))
    else:
        print("The folder " + path_poster + " does not exist.")

    if exists(patch_backdrop):
        png_files_backdrop = glob_glob(join(patch_backdrop, "*.png"))
        jpg_files_backdrop = glob_glob(join(patch_backdrop, "*.jpg"))
        json_file_backdrop = glob_glob(join(path_poster, "*.json"))
        files_to_remove_backdrop = (
            png_files_backdrop + jpg_files_backdrop + json_file_backdrop
        )

        if not files_to_remove_backdrop:
            print("No PNG or JPG files found in the folder " + patch_backdrop)
        else:
            for file in files_to_remove_backdrop:
                try:
                    remove(file)
                    print("Removed: " + file)
                except Exception as e:
                    print("Error removing " + file + ": " + str(e))
    else:
        print("The folder " + patch_backdrop + " does not exist.")


def session_start(reason, **kwargs):
    if reason == 1:
        from .webui import stop_webui
        return stop_webui(shutdown=True)
    sess = reason if hasattr(reason, "open") or hasattr(reason, "desktop") else kwargs.get("session")
    try:
        from .webui import start_webui
        start_webui(session=sess, startup=True)
    except Exception as e:
        print(f"[Aglare] WebUI session_start error: {e}")


def autostart(reason, **kwargs):
    if reason == 0:
        try:
            from .webui import start_webui
            start_webui(startup=True)
        except Exception as e:
            print(f"[Aglare] WebUI autostart error: {e}")
    elif reason == 1:
        try:
            from .webui import stop_webui
            stop_webui(shutdown=True)
        except Exception:
            pass


def main(session, **kwargs):
    global skinversion, destr, fullurl, cur_skin
    try:
        if hasattr(cfg, "webui_enabled") and cfg.webui_enabled.value:
            from .webui import start_webui
            start_webui(session=session)
        else:
            from .webui import stop_webui
            stop_webui()
    except Exception as e:
        print(f"[Aglare] WebUI startup error: {e}")

    cur_skin = skin_name(config.skin.primary_skin.value)

    if cur_skin in ATV_SKINS:
        skinversion = join("/usr/share/enigma2", cur_skin, "." + cur_skin)
        destr = "update.json"
        fullurl = "https://raw.githubusercontent.com/popking159/skins/main/aglareatv/update.json"
    elif cur_skin == "Aglare-FHD-PLI":
        skinversion = join("/usr/share/enigma2", cur_skin, ".Aglare-FHD-PLI")
        destr = "update.json"
        fullurl = "https://raw.githubusercontent.com/popking159/skins/main/aglarepli/update.json"
    else:
        # Just show the message and exit - no callback needed
        session.open(
            MessageBox,
            _("Skin not supported.\nPlugin closed."),
            MessageBox.TYPE_ERROR,
            timeout=5,
        )
        return
    session.open(AglareSetup)


def Plugins(**kwargs):
    display_skin = cur_skin if cur_skin in SUPPORTED_SKINS else (WQHD_SKIN if is_wqhd() else "Aglare-FHD")

    return [
        PluginDescriptor(
            where=PluginDescriptor.WHERE_SESSIONSTART,
            fnc=session_start,
        ),
        PluginDescriptor(
            where=PluginDescriptor.WHERE_AUTOSTART,
            fnc=autostart,
        ),
        PluginDescriptor(
            name="Setup Aglare",
            description=_("Customization tool for %s Skin") % display_skin,
            where=PluginDescriptor.WHERE_PLUGINMENU,
            icon="logo.png",
            fnc=main,
        ),
    ]


def remove_exif(image_path):
    with Image.open(image_path) as img:
        img.save(image_path, "PNG")


def convert_image(image):
    path = image
    img = Image.open(path)
    img.save(path, "PNG")
    return image
