"""Use Aglare's own moon images even when OAWeather has no image pack."""
from os.path import basename, isfile, join, splitext

from Components.Renderer.Renderer import Renderer
from enigma import ePixmap

MOON_DIR = "/usr/share/enigma2/Aglare-WQHD/moonphases"
PHASES = ("new_moon", "waxing_crescent", "first_quarter", "waxing_gibbous",
          "full_moon", "waning_gibbous", "last_quarter", "waning_crescent")


def moon_file(source):
    name = splitext(basename(str(getattr(source, "text", "") or "")))[0].strip().lower()
    name = name.replace("-", "_").replace(" ", "_")
    if name == "third_quarter":
        name = "last_quarter"
    if name in PHASES:
        path = join(MOON_DIR, name + ".png")
        if isfile(path):
            return path
    # Retain OAWeather's image for installations using other naming schemes.
    path = getattr(source, "iconfilename", "")
    return path if path and isfile(path) else ""


class AglareWQHDMoon(Renderer):
    GUI_WIDGET = ePixmap

    def postWidgetCreate(self, instance):
        self._shown = None
        self.changed((self.CHANGED_DEFAULT,))

    def changed(self, what):
        if self.instance is None:
            return
        path = "" if what[0] == self.CHANGED_CLEAR else moon_file(self.source)
        if not path:
            self._shown = None
            self.instance.hide()
        elif path != self._shown:
            self.instance.setPixmapFromFile(path)
            self.instance.show()
            self._shown = path
