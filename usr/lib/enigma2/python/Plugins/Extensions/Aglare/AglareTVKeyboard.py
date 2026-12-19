#!/usr/bin/python
from enigma import (  # type: ignore
    RT_HALIGN_CENTER,
    RT_VALIGN_CENTER,
    eListboxPythonMultiContent,
    eTimer,
    gFont,
)
from Screens.Screen import Screen
from .resolution_converter import pixels, screen_xml
from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.MenuList import MenuList

from . import _


def get_theme_color_hex():
    try:
        from Components.config import config
        c = config.plugins.Aglare.ChannForegroundColorSelected.value
        if c and c.startswith("#"):
            return int(c[1:], 16)
    except Exception:
        pass
    return 0xFF6D00  # Aglare signature accent color


KEYS_NORMAL = [
    "1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "-", "=",
    "q", "w", "e", "r", "t", "y", "u", "i", "o", "p", "[", "]",
    "a", "s", "d", "f", "g", "h", "j", "k", "l", ";", "'", "\\",
    "`", "z", "x", "c", "v", "b", "n", "m", ",", ".", "/", "@",
    "SHIFT", "SPACE", "CLEAR", "BACK", "EXIT", "OK"
]

KEYS_SHIFT = [
    "!", "@", "#", "$", "%", "^", "&", "*", "(", ")", "_", "+",
    "Q", "W", "E", "R", "T", "Y", "U", "I", "O", "P", "{", "}",
    "A", "S", "D", "F", "G", "H", "J", "K", "L", ":", '"', "|",
    "~", "Z", "X", "C", "V", "B", "N", "M", "<", ">", "?", "@",
    "SHIFT", "SPACE", "CLEAR", "BACK", "EXIT", "OK"
]

KEYS_ARABIC = [
    "1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "-", "=",
    "ض", "ص", "ث", "ق", "ف", "غ", "ع", "ه", "خ", "ح", "ج", "د",
    "ش", "س", "ي", "ب", "ل", "ا", "ت", "ن", "م", "ك", "ط", "ذ",
    "ئ", "ء", "ؤ", "ر", "لا", "ى", "ة", "و", "ز", "ظ", ",", ".",
    "SHIFT", "SPACE", "CLEAR", "BACK", "EXIT", "OK"
]


def build_kbd_row(keys_slice, row_start_idx, selected_key, theme_hex, shift_mode):
    res = [keys_slice]
    x = 0
    h = pixels(76)
    gap = pixels(2)
    radius = pixels(10)

    bg_normal = 0x222C38
    bg_sel = theme_hex
    bg_special = 0x344254

    for i, key in enumerate(keys_slice):
        idx = row_start_idx + i
        is_selected = (idx == selected_key)

        # Bottom row has 6 keys, other rows have 12 keys (98 * 12 = 1176, 196 * 6 = 1176)
        w = 196 if key in ("SHIFT", "SPACE", "CLEAR", "BACK", "EXIT", "OK") else 98

        if is_selected:
            bg = bg_sel
            fg = 0xFFFFFF
        else:
            if key == "SHIFT":
                bg = 0x1B5EBE  # Blue
                fg = 0xFFFFFF
            elif key == "BACK":
                bg = 0xB58900  # Yellow
                fg = 0xFFFFFF
            elif key == "OK":
                bg = 0x1F771F  # Green
                fg = 0xFFFFFF
            elif key == "EXIT":
                bg = 0x9F1313  # Red
                fg = 0xFFFFFF
            elif key in ("SPACE", "CLEAR"):
                bg = bg_special
                fg = 0xEEEEEE
            else:
                bg = bg_normal
                fg = 0xE0E0E0

        disp = "" if key == "SPACE" else key
        if key == "BACK":
            disp = "Del"
        if key == "CLEAR":
            disp = "Clr"

        if key == "SHIFT":
            if shift_mode == 0:
                disp = "ABC"
            elif shift_mode == 1:
                disp = "عربي"
            else:
                disp = "abc"

        # Round shared boundaries so each row ends at the same pixel.
        left = pixels(x) + gap
        width = pixels(x + w) - left - gap
        # Rounded rectangle for button
        res.append((eListboxPythonMultiContent.TYPE_RECT, left, gap, width, h - 2 * gap,
                   bg, bg, 0, None, None, radius, 15))
        # Text label
        res.append((eListboxPythonMultiContent.TYPE_TEXT, left, gap, width, h - 2 * gap, 0,
                   RT_HALIGN_CENTER | RT_VALIGN_CENTER, disp, fg, fg, bg, bg))
        x += w

    return res


class AglareTVKeyboard(Screen):
    skin = screen_xml("""
    <screen name="AglareTVKeyboard" position="center,center" size="1920,1080" flags="wfNoBorder" backgroundColor="transparent">
        <eLabel position="0,0" size="1920,1080" backgroundColor="#CC0B0E14" zPosition="-2" />
        <eLabel position="320,80" size="1280,920" backgroundColor="#1A222C" cornerRadius="22" zPosition="-1" />
        <eLabel position="320,80" size="1280,920" borderWidth="2" borderColor="#2E3B4E" cornerRadius="22" zPosition="-1" />

        <widget name="header" position="372,110" size="1176,55" font="Regular;42" halign="left" valign="center" foregroundColor="#FFFFFF" transparent="1" />

        <eLabel position="372,180" size="1176,80" backgroundColor="#232C39" cornerRadius="14" zPosition="0" />
        <widget name="text" position="395,180" size="1130,80" font="Regular;42" halign="left" valign="center" foregroundColor="#FFD700" backgroundColor="#232C39" transparent="1" zPosition="1" />

        <widget name="list" position="372,285" size="1176,400" scrollbarMode="showNever" transparent="1" />

        <!-- Remote Control Colored Buttons Legend -->
        <eLabel position="372,740" size="270,54" backgroundColor="#9F1313" cornerRadius="12" zPosition="1" />
        <widget name="key_red" position="372,740" zPosition="2" size="270,54" font="Regular;26" halign="center" valign="center" foregroundColor="#FFFFFF" transparent="1" />

        <eLabel position="674,740" size="270,54" backgroundColor="#1F771F" cornerRadius="12" zPosition="1" />
        <widget name="key_green" position="674,740" zPosition="2" size="270,54" font="Regular;26" halign="center" valign="center" foregroundColor="#FFFFFF" transparent="1" />

        <eLabel position="976,740" size="270,54" backgroundColor="#B58900" cornerRadius="12" zPosition="1" />
        <widget name="key_yellow" position="976,740" zPosition="2" size="270,54" font="Regular;26" halign="center" valign="center" foregroundColor="#FFFFFF" transparent="1" />

        <eLabel position="1278,740" size="270,54" backgroundColor="#1B5EBE" cornerRadius="12" zPosition="1" />
        <widget name="key_blue" position="1278,740" zPosition="2" size="270,54" font="Regular;26" halign="center" valign="center" foregroundColor="#FFFFFF" transparent="1" />
    </screen>
    """)

    def __init__(self, session, title=_("Virtual Keyboard"), text=""):
        Screen.__init__(self, session)
        self.session = session
        self.text = text or ""
        self.title_text = _(title) if title else _("Virtual Keyboard")
        self.shift_mode = 0  # 0=Lowercase, 1=Uppercase, 2=Arabic
        self.selected_key = 0

        self["header"] = Label(self.title_text)
        self["text"] = Label(self.text + " |")

        # UI Legend
        self["key_red"] = Label(_("Cancel"))
        self["key_green"] = Label(_("OK"))
        self["key_yellow"] = Label(_("Delete"))
        self["key_blue"] = Label(_("Language"))

        self["list"] = MenuList(
            [], enableWrapAround=False, content=eListboxPythonMultiContent)
        self["list"].l.setFont(0, gFont("Regular", pixels(34)))
        self["list"].l.setItemHeight(pixels(78))

        # Map Remote Control actions
        self["actions"] = ActionMap(["SetupActions", "ColorActions", "DirectionActions", "NumberActions"], {
            "ok": self.ok_clicked,
            "cancel": self.close_cancel,
            "left": self.move_left,
            "right": self.move_right,
            "up": self.move_up,
            "down": self.move_down,
            "red": self.close_cancel,
            "green": self.save,
            "yellow": self.backspace,
            "blue": self.toggle_shift,
            "0": lambda: self.key_num("0"),
            "1": lambda: self.key_num("1"),
            "2": lambda: self.key_num("2"),
            "3": lambda: self.key_num("3"),
            "4": lambda: self.key_num("4"),
            "5": lambda: self.key_num("5"),
            "6": lambda: self.key_num("6"),
            "7": lambda: self.key_num("7"),
            "8": lambda: self.key_num("8"),
            "9": lambda: self.key_num("9"),
        }, -1)

        # Blinking Cursor Timer
        self.cursor_timer = eTimer()
        try:
            self.cursor_timer_conn = self.cursor_timer.timeout.connect(self.blink_cursor)
        except AttributeError:
            self.cursor_timer.callback.append(self.blink_cursor)
        self.cursor_timer.start(500, False)
        self.show_cursor = True

        self.onLayoutFinish.append(self.update_list)

    def key_num(self, n):
        self.text += str(n)
        self.update_text()

    def blink_cursor(self):
        self.show_cursor = not self.show_cursor
        self.update_text()

    def update_text(self):
        cursor = " |" if self.show_cursor else "  "
        self["text"].setText(self.text + cursor)

    def update_list(self):
        theme_hex = get_theme_color_hex()

        if self.shift_mode == 0:
            keys = KEYS_NORMAL
        elif self.shift_mode == 1:
            keys = KEYS_SHIFT
        else:
            keys = KEYS_ARABIC

        list_data = []
        list_data.append(build_kbd_row(
            keys[0:12], 0, self.selected_key, theme_hex, self.shift_mode))
        list_data.append(build_kbd_row(
            keys[12:24], 12, self.selected_key, theme_hex, self.shift_mode))
        list_data.append(build_kbd_row(
            keys[24:36], 24, self.selected_key, theme_hex, self.shift_mode))
        list_data.append(build_kbd_row(
            keys[36:48], 36, self.selected_key, theme_hex, self.shift_mode))
        list_data.append(build_kbd_row(
            keys[48:54], 48, self.selected_key, theme_hex, self.shift_mode))

        self["list"].setList(list_data)

    # --- Grid Navigation Math ---
    def move_left(self):
        self.selected_key = 53 if self.selected_key == 0 else self.selected_key - 1
        self.update_list()

    def move_right(self):
        self.selected_key = 0 if self.selected_key == 53 else self.selected_key + 1
        self.update_list()

    def move_up(self):
        if self.selected_key >= 48:
            col = self.selected_key - 48
            self.selected_key = 36 + (col * 2)
        elif self.selected_key >= 12:
            self.selected_key -= 12
        else:
            col = self.selected_key // 2
            self.selected_key = 48 + col
        self.update_list()

    def move_down(self):
        if self.selected_key < 36:
            self.selected_key += 12
        elif self.selected_key < 48:
            col = self.selected_key - 36
            self.selected_key = 48 + (col // 2)
        else:
            col = self.selected_key - 48
            self.selected_key = col * 2
        self.update_list()

    # --- Actions ---
    def toggle_shift(self):
        self.shift_mode = (self.shift_mode + 1) % 3
        self.update_list()

    def backspace(self):
        if len(self.text) > 0:
            self.text = self.text[:-1]
            self.update_text()

    def save(self):
        self.cursor_timer.stop()
        self.close(self.text)

    def close_cancel(self):
        self.cursor_timer.stop()
        self.close(None)

    def ok_clicked(self):
        if self.shift_mode == 0:
            keys = KEYS_NORMAL
        elif self.shift_mode == 1:
            keys = KEYS_SHIFT
        else:
            keys = KEYS_ARABIC

        key = keys[self.selected_key]

        if key == "EXIT":
            self.close_cancel()
        elif key == "OK":
            self.save()
        elif key == "BACK":
            self.backspace()
        elif key == "CLEAR":
            self.text = ""
            self.update_text()
        elif key == "SHIFT":
            self.toggle_shift()
        elif key == "SPACE":
            self.text += " "
            self.update_text()
        else:
            self.text += key
            self.update_text()


# Compatibility aliases
VirtualKeyBoard = AglareTVKeyboard
AglareTVKeyboard = AglareTVKeyboard
CssTVKeyboard = AglareTVKeyboard
LukaTVKeyboard = AglareTVKeyboard

