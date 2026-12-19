"""Aglare skin geometry and selection shared by Enigma2 and WebUI."""
import os
import re
import sys
from os.path import dirname, abspath, join, isfile

SYSTEM_DIR = dirname(abspath(__file__))
SCALE_FACTOR = 4.0 / 3.0
WQHD_SKIN = "Aglare-WQHD"
ATV_SKINS = ("Aglare-FHD", WQHD_SKIN)
SUPPORTED_SKINS = ATV_SKINS + ("Aglare-FHD-PLI",)


def skin_name(value):
    name = str(value or "").strip().rstrip("/")
    if name.endswith("/skin.xml"):
        name = name[:-9]
    prefix = "/usr/share/enigma2/"
    return name[len(prefix):] if name.startswith(prefix) else name


def is_wqhd():
    from enigma import getDesktop
    size = getDesktop(0).size()
    return (size.width(), size.height()) == (2560, 1440)


def pixels(value):
    return round(value * SCALE_FACTOR) if is_wqhd() else value


def screen_xml(xml):
    return convert_xml_to_wqhd(xml) if is_wqhd() else xml


def resolution_for(name, selected):
    # A previous FHD setting must never downscale the dedicated WQHD skin.
    return "WQHD" if name == WQHD_SKIN else selected


def sample_dir(name, selected):
    if resolution_for(name, selected) != "WQHD":
        return join(SYSTEM_DIR, "sample_FHD") + "/"
    if name == WQHD_SKIN:
        if not ensure_wqhd_sample_files():
            raise FileNotFoundError("Incomplete Aglare-WQHD templates")
        return join(SYSTEM_DIR, "sample_WQHD") + "/"
    # Preserve the original manual WQHD option in the two FHD editions.
    target = join(SYSTEM_DIR, "sample_WQHD_legacy")
    if not _generate(target, "Aglare-FHD", False, False):
        raise FileNotFoundError("Missing Aglare source templates")
    return target + "/"


def scale_val(val_str, factor=SCALE_FACTOR):
    try:
        return str(round(float(val_str) * factor))
    except ValueError:
        return val_str


def scale_comma_values(value, factor=SCALE_FACTOR):
    # Preserve anchors, signs, percentages and relative coordinates such as e-54.
    return re.sub(r"(?<![\d.])\d+(?![\d.%])",
                  lambda m: scale_val(m[0], factor) if int(m[0]) else m[0], value)


def scale_font_spec(value, factor=SCALE_FACTOR):
    return re.sub(r"(?<=;)(\s*)(\d+)",
                  lambda m: m[1] + scale_val(m[2], factor), value)



PIXELS = set("""
xres yres size position height offset shadowOffset textOffset padding textPadding
cornerRadius borderWidth scrollbarWidth scrollbarRadius scrollbarBorderWidth
scrollbarSliderBorderWidth itemHeight itemWidth itemSpacing itemCornerRadius
itemCornerRadiusSelected spacing serviceItemHeight fieldMargins iconMargin iconsWidth
itemsDistances colPosition colposition columnsCompactDescription columnsOriginal
compactColumn dateWidth fontSizesCompact fontSizesMinimal partIconeShiftCompact
partIconeShiftMinimal partIconeShiftOriginal pbarHeight pbarLargeWidth posDuration
posEvent postxt posyBegin posyEvent progressBarWidth progressPercentWidth
progressbarBorderWidth progressbarHeight rowHeight rowSplit rowSplit1 rowSplit2
satPosLeft setPict setTemp setTempUnits setTime setWind setWindPict setWindUnits
sizey spaceIconeText spaceRight splitPosition text1Pos text2Pos text3Pos text4Pos
treeDescription
""".split())
FIXED = {'AllowUserDatesAndTimes','AboutHddSplit','VirtualKeyBoardAlignment',
         'VirtualKeyboardAlignment','PluginBrowserDescColor','PluginBrowserDownloadDescColor',
         'VirtualKeyboardShiftColors','InformationColors'}

PIXELS.update("resolution picOffset CoolIconSize fontHeight gap space".split())

def wqhd_renderers(text):
    """Match the renderer names used by the native Aglare-WQHD screens."""
    for old, new in (("AglareStar", "AgpSEMC"), ("AglareCast", "AgpCEMC"),
                     ("AglareLogo", "AgpLEMC"), ("AglareBackdrop", "AgpBEMC"),
                     ("AglareParental", "AgpParentalEMC"), ("speedy_xtraPoster", "AgpPEMC")):
        text = text.replace(f'render="{old}" emc="on"', f'render="{new}"')
    text = text.replace('render="AglareInfoEvents" emc="on" display="poster_right"', 'render="AgpIEMC"')
    text = text.replace('type="AglareMediaInfo"', 'type="AgpMediaInfo"')
    text = text.replace('render="AglareStar"', 'render="AgpStarX"')
    text = text.replace('render="AglareLogo"', 'render="AglareLogoX"')
    return text.replace('render="AglareBackdrop"', 'render="AglareBackdropX"')


def convert_xml_to_wqhd(xml_content, factor=SCALE_FACTOR, skin=WQHD_SKIN):
    """Scale a source fragment once. Fragments can open or close a screen."""
    if not xml_content:
        return ""
    def dimensions(value):
        return scale_comma_values(value, factor)

    def convert_tag(match):
        tag = match[0]
        param = re.search(r'<parameter\s+name=["\']([^"\']+)', tag)

        def attribute(a):
            key, sep, quote, value = a.groups()
            if key in PIXELS or re.fullmatch(r'Cool\w*(?:Pos|Size|SizeSa|Width|Height)', key):
                value = dimensions(value)
            elif key == 'value' and param and param[1] not in FIXED:
                value = dimensions(value)
            elif 'font' in key.lower() and ';' in value:
                value = scale_font_spec(value, factor)
            elif key == 'pointer':
                path, colon, xy = value.rpartition(':')
                value = path + colon + dimensions(xy)
            return key + sep + quote + value + quote
        return re.sub(r'\b(\w+)(\s*=\s*)(["\'])(.*?)\3', attribute, tag, flags=re.S)

    def template(m):
        block = re.sub(r'\b(?:pos|size)\s*=\s*\(\s*-?\d+(?:\s*,\s*-?\d+)?\s*\)',
                       lambda a: dimensions(a[0]), m[0])
        for expr in (r'\bgFont\s*\(\s*["\'][^"\']+["\']\s*,\s*',
                     r'["\']item(?:Height|Width)["\']\s*:\s*',
                     r'["\']\s*:\s*\(\s*(?=\d+\s*,\s*\[)',
                     r'\b(?:border_width|borderWidth|cornerRadius)\s*=\s*'):
            block = re.sub('(' + expr + r')(\d+)', lambda a: a[1] + dimensions(a[2]), block)
        return block

    text = xml_content.replace('Aglare-FHD', skin)
    if skin == WQHD_SKIN:
        text = wqhd_renderers(text)
        text = text.replace('filename="skin_templates.xml"', 'filename="Aglare-WQHD/skin_templates.xml"')
        text = text.replace('/usr/share/enigma2/Estuary/weather_icons/small/', '/usr/share/enigma2/Aglare-WQHD/weather_icons/')
    text = re.sub(r'<[a-zA-Z]\w*(?:[^<>"\']|"[^"]*"|\'[^\']*\')*>', convert_tag, text)
    text = re.sub(r'<convert type="TemplatedMultiContent"[^>]*>.*?</convert>', template, text, flags=re.S)
    # The four source dialog applets store their geometry in Python literals.
    return re.sub(r'<applet\b.*?</applet>', lambda a: re.sub(
        r'(?<![.\w])\d{2,}\b', lambda n: scale_val(n[0], factor), a[0]), text, flags=re.S)


def _generate(target, skin, force, packaged):
    source = join(SYSTEM_DIR, "sample_FHD")
    if not os.path.isdir(source):
        return False
    os.makedirs(target, exist_ok=True)
    for name in sorted(os.listdir(source)):
        if not name.endswith(".xml"):
            continue
        src, dst = join(source, name), join(target, name)
        # Native screens, templates and themes contain hand-edited WQHD content.
        # Neither installation timestamps nor a forced rebuild may erase these.
        if packaged and (name in NATIVE_FILES or name.startswith("head-")):
            if not isfile(dst):
                return False
            continue
        if not force and isfile(dst) and (packaged or os.stat(dst).st_mtime >= os.stat(src).st_mtime):
            continue
        with open(src, encoding="utf-8") as fp:
            content = convert_xml_to_wqhd(fp.read(), skin=skin)
        with open(dst, "w", encoding="utf-8") as fp:
            fp.write(content)
    return True


NATIVE_FILES = {f"secondinfobar-secondinfobar_base{style}.xml" for style in (1, 2, 3, 4, 7)} | {
                "infobar-infobar_OAweather.xml", "secondinfobar-secondinfobar_OAweather.xml",
                "secondinfobar-secondinfobar_MSNweather.xml", "base.xml", "infobar-infobar_base3.xml", "skin_templates.xml", "skinTemplates.xml",
                "subssupport-subssupport_skin_on.xml", "emc-emcscreen_default.xml"}


def ensure_wqhd_sample_files(force=False):
    return _generate(join(SYSTEM_DIR, "sample_WQHD"), WQHD_SKIN, force, True)


if __name__ == "__main__":
    sys.exit(0 if ensure_wqhd_sample_files("--force" in sys.argv) else 1)

