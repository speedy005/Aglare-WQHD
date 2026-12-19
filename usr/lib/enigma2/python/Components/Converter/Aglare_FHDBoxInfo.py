# -*- coding: utf-8 -*-
#
# Aglare_FHDBoxInfo
# Clean / optimized version
# Python 2 + Python 3 compatible
#

from Components.Converter.Poll import Poll
from Components.Converter.Converter import Converter
from Components.config import config
from Components.Element import cached
from Tools.Directories import fileExists
from Tools.LoadPixmap import LoadPixmap

from os.path import isfile, exists
from os import popen
from time import time

import datetime
import gettext
import json
import math
import os
import re
import socket
import subprocess
import sys


# ============================================================
# Python 2 / Python 3
# ============================================================

if sys.version_info[0] >= 3:
    from urllib.request import urlopen
else:
    from urllib2 import urlopen


# ============================================================
# Dateien / Cache
# ============================================================

MYIPDATA = "/tmp/myipdata.txt"
MYIPFILE = "/tmp/myip.txt"
MYFLAGFILE = "/tmp/myflag.png"
IP_JS_FILE = "/tmp/ip.js"

NOVPNFILE = "/usr/share/enigma2/Aglare-WQHD/samba/novpn.txt"
ISVPNFILE = "/usr/share/enigma2/Aglare-WQHD/samba/isvpn.txt"

IP_CACHE_TIME = 300
IPCHECKER_CACHE_TIME = 3600


# ============================================================
# Übersetzungen
# ============================================================

TRANSLATIONS = {
    "Not available": "Nicht verfügbar",
    "Error": "Fehler",
    "Unknown": "Unbekannt",
    "Python": "Python",
    "core": "Kern",
    "cores": "Kerne",
    "No info": "Keine Info",
    "HDD Temp: %s": "HDD-Temp.: %s",
    "HDD: Standby": "HDD: Standby",
    "N/A": "k. A.",
    "Fan: %s": "Lüfter: %s",
    "day": "Tag",
    "days": "Tage",
    "hour": "Stunde",
    "hours": "Stunden",
    "minute": "Minute",
    "minutes": "Minuten",
    "Time in work: %s": "Laufzeit: %s",
    "CPU Load: %s": "CPU-Auslastung: %s",
    "CPU Speed: %s MHz": "CPU-Takt: %s MHz",
    "Skin: %s": "Skin: %s",
    "Timezone: %s": "Zeitzone: %s",
    "Part of the light: %s": "Tageszeit: %s",
    "GStreamer: %s": "GStreamer: %s",
    "Kernel: %s": "Kernel: %s",
    "CPU Temp: %s": "CPU-Temp.: %s",
    "OpenSSL: %s": "OpenSSL: %s",
}


def _(text):
    if text in TRANSLATIONS:
        return TRANSLATIONS[text]
    return gettext.gettext(text)


# ============================================================
# Hilfsfunktionen
# ============================================================

def safe_read(path, default=""):
    """Liest eine Datei sicher ein."""
    try:
        with open(path, "r") as f:
            return f.read().strip()
    except Exception:
        return default


def safe_remove(path):
    try:
        if os.path.exists(path):
            os.remove(path)
    except Exception:
        pass


def run_command(command, timeout=3):
    """Sicheres Ausführen eines Shell-Kommandos."""
    try:
        process = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            shell=True
        )

        try:
            output = process.communicate(timeout=timeout)[0]
        except TypeError:
            # Python 2
            output = process.communicate()[0]

        if not output:
            return ""

        if not isinstance(output, str):
            output = output.decode("utf-8", "ignore")

        return output.strip()

    except Exception:
        return ""


def get_cpu_count():
    """Ermittelt die Anzahl der logischen CPUs."""
    try:
        count = 0

        if isfile("/proc/cpuinfo"):
            with open("/proc/cpuinfo", "r") as f:
                for line in f:
                    if line.startswith("processor"):
                        count += 1

        return max(1, count)

    except Exception:
        return 1


def get_myipdata():
    """
    Holt öffentliche IP + Land.
    Ergebnis wird 5 Minuten zwischengespeichert.
    """

    try:
        if (
            os.path.exists(MYIPDATA)
            and time() - os.path.getmtime(MYIPDATA) < IP_CACHE_TIME
        ):
            data = json.loads(safe_read(MYIPDATA, "{}"))
        else:
            url = "http://ip-api.com/json/"

            response = urlopen(url, timeout=3)
            raw = response.read()

            if not isinstance(raw, str):
                raw = raw.decode("utf-8", "ignore")

            data = json.loads(raw)

            with open(MYIPDATA, "w") as f:
                json.dump(data, f)

        return (
            data.get("countryCode"),
            data.get("query")
        )

    except Exception:
        return None, None


def get_ipchecker_data():
    """
    IPChecker-Daten.
    Die Datei wird maximal einmal pro Stunde aktualisiert.
    """

    try:
        update = True

        if os.path.exists(IP_JS_FILE):
            if time() - os.path.getmtime(IP_JS_FILE) < IPCHECKER_CACHE_TIME:
                update = False

        if update:
            url = (
                "http://ip-api.com/json/"
                "?fields=status,country,countryCode,region,"
                "regionName,city,zip,lat,lon,isp,org,as,query,"
                "timezone,offset&lang=ger"
            )

            try:
                response = urlopen(url, timeout=4)
                raw = response.read()

                if not isinstance(raw, str):
                    raw = raw.decode("utf-8", "ignore")

                with open(IP_JS_FILE, "w") as f:
                    f.write(raw)

            except Exception:
                pass

        if not os.path.exists(IP_JS_FILE):
            return ["n/a"] * 15

        data = json.loads(safe_read(IP_JS_FILE, "{}"))

        return [
            data.get("status", "n/a"),
            data.get("country", "n/a"),
            data.get("countryCode", "n/a"),
            data.get("region", "n/a"),
            data.get("regionName", "n/a"),
            data.get("city", "n/a"),
            data.get("zip", "n/a"),
            data.get("lat", 0),
            data.get("lon", 0),
            data.get("timezone", "n/a"),
            data.get("isp", "n/a"),
            data.get("org", "n/a"),
            data.get("as", "n/a"),
            data.get("query", "n/a"),
            data.get("offset", 0)
        ]

    except Exception:
        return ["n/a"] * 15


# ============================================================
# Converter
# ============================================================

class Aglare_FHDBoxInfo(Poll, Converter, object):

    Boxtype = 0
    CpuInfo = 1
    HddTemp = 2
    TempInfo = 3
    FanInfo = 4
    Upinfo = 5
    CpuLoad = 6
    CpuSpeed = 7
    SkinInfo = 8
    TimeInfo = 9
    TimeInfo2 = 10
    TimeInfo3 = 11
    TimeInfo4 = 12
    PythonVersion = 13
    GstreamerVersion = 14
    KernelVersion = 15
    OpenSslVersion = 16
    IpLocal = 17

    MyIp = 18
    MyIpCountry = 19
    Flag = 20
    Vpn = 21
    Samba = 22

    Status = 23
    Country = 24
    CountryCode = 25
    Region = 26
    RegionName = 27
    City = 28
    Zipp = 29
    Lat = 30
    Lon = 31
    Timezone = 32
    Isp = 33
    Org = 34
    Aas = 35
    Query = 36
    Wschod = 37
    Zachod = 38
    Szczyt = 39
    Sunday = 40


    # ========================================================
    # Initialisierung
    # ========================================================

    def __init__(self, type):

        Converter.__init__(self, type)
        Poll.__init__(self)

        self.poll_interval = 15000
        self.poll_enabled = True

        self.type_str = str(type)

        self.type = self._get_type(type)

        # interne Caches
        self._ipchecker_cache = None
        self._ipchecker_time = 0

        self._gstreamer = None
        self._openssl = None
        self._kernel = None
        self._local_ip = None

        self._cpu_count = None
        self._cpu_info = None
        self._cpu_speed = None

        self._astro_cache = None
        self._astro_date = None


    # ========================================================
    # Typ-Mapping
    # ========================================================

    def _get_type(self, value):

        mapping = {
            "Boxtype": self.Boxtype,
            "CpuInfo": self.CpuInfo,
            "HddTemp": self.HddTemp,
            "TempInfo": self.TempInfo,
            "FanInfo": self.FanInfo,
            "Upinfo": self.Upinfo,
            "CpuLoad": self.CpuLoad,
            "CpuSpeed": self.CpuSpeed,
            "SkinInfo": self.SkinInfo,
            "TimeInfo": self.TimeInfo,
            "TimeInfo2": self.TimeInfo2,
            "TimeInfo3": self.TimeInfo3,
            "TimeInfo4": self.TimeInfo4,
            "PythonVersion": self.PythonVersion,
            "GstreamerVersion": self.GstreamerVersion,
            "KernelVersion": self.KernelVersion,
            "OpenSslVersion": self.OpenSslVersion,
            "IpLocal": self.IpLocal,
            "Iplocal": self.IpLocal,

            "myip": self.MyIp,
            "c+myip": self.MyIpCountry,
            "flag": self.Flag,
            "vpn": self.Vpn,
            "samba": self.Samba,

            "status": self.Status,
            "country": self.Country,
            "countryCode": self.CountryCode,
            "region": self.Region,
            "regionName": self.RegionName,
            "city": self.City,
            "zipp": self.Zipp,
            "lat": self.Lat,
            "lon": self.Lon,
            "timezone": self.Timezone,
            "isp": self.Isp,
            "org": self.Org,
            "aas": self.Aas,
            "query": self.Query,
            "WSCHOD": self.Wschod,
            "ZACHOD": self.Zachod,
            "SZCZYT": self.Szczyt,
            "SUNDAY": self.Sunday
        }

        return mapping.get(value, value)


    # ========================================================
    # CPU
    # ========================================================

    def get_cpu_count_cached(self):

        if self._cpu_count is None:
            self._cpu_count = get_cpu_count()

        return self._cpu_count


    def get_cpu_load(self):

        try:
            load = os.getloadavg()[0]
            cpus = self.get_cpu_count_cached()

            percent = int((load / float(cpus)) * 100)
            percent = max(0, min(100, percent))

            return _("%s") % ("%d%%" % percent)

        except Exception:
            try:
                value = safe_read("/proc/loadavg").split()[0]
                load = float(value)

                cpus = self.get_cpu_count_cached()
                percent = int((load / float(cpus)) * 100)
                percent = max(0, min(100, percent))

                return "%d%%" % percent

            except Exception:
                return _("N/A")


    def get_cpu_info(self):

        if self._cpu_info is not None:
            return self._cpu_info

        info = ""
        speed = ""

        try:
            with open("/proc/cpuinfo", "r") as f:

                for line in f:

                    if "system type" in line:
                        info = line.split(":", 1)[-1].strip()

                    elif "cpu type" in line:
                        info = line.split(":", 1)[-1].strip()

                    elif "model name" in line:
                        info = line.split(":", 1)[-1].strip()

                    elif "Processor" in line:
                        info = line.split(":", 1)[-1].strip()
                        info = info.replace("Processor ", "")

                    elif "cpu MHz" in line and not speed:
                        speed = line.split(":", 1)[-1].strip()

        except Exception:
            return _("Error")

        if not info:
            info = _("Unknown")

        if not speed:
            speed = self.get_cpu_speed_raw()

        count = self.get_cpu_count_cached()

        core_text = _("cores") if count > 1 else _("core")

        result = "%s, %s MHz (%d %s)" % (
            info,
            speed,
            count,
            core_text
        )

        self._cpu_info = result

        return result


    def get_cpu_speed_raw(self):

        try:
            with open(
                "/sys/devices/system/cpu/cpu0/cpufreq/cpuinfo_max_freq",
                "r"
            ) as f:
                return "%.0f" % (int(f.read().strip()) / 1000.0)

        except Exception:
            pass

        try:
            with open("/proc/cpuinfo", "r") as f:
                for line in f:

                    if "cpu MHz" in line:
                        value = float(line.split(":", 1)[1].strip())
                        return "%.0f" % value

        except Exception:
            pass

        return "-"


    def get_cpu_speed(self):

        if self._cpu_speed is None:
            self._cpu_speed = self.get_cpu_speed_raw()

        return self._cpu_speed


    # ========================================================
    # Temperatur
    # ========================================================

    def get_cpu_temp(self):

        paths = [
            "/proc/stb/fp/temp_sensor_avs",
            "/proc/stb/fp/temp_sensor",
        ]

        for path in paths:

            if exists(path):

                value = safe_read(path)

                if value:
                    return "%s°C" % value

        # Sensor
        try:

            path = "/proc/stb/sensors/temp0/value"

            if exists(path):

                value = safe_read(path)

                unit = safe_read(
                    "/proc/stb/sensors/temp0/unit",
                    "C"
                )

                if value:
                    return "%s°%s" % (value, unit)

        except Exception:
            pass

        # Linux thermal
        try:

            path = "/sys/devices/virtual/thermal/thermal_zone0/temp"

            if exists(path):

                value = int(safe_read(path))

                if value > 1000:
                    value //= 1000

                return "%s°C" % value

        except Exception:
            pass

        # HiSilicon
        try:

            path = "/proc/hisi/msp/pm_cpu"

            if exists(path):

                content = safe_read(path)

                match = re.search(
                    r"temperature\s*=\s*(\d+)",
                    content,
                    re.IGNORECASE
                )

                if match:
                    return "%s°C" % match.group(1)

        except Exception:
            pass

        return _("N/A")


    def get_hdd_temp(self):

        # hwmon
        try:

            for number in range(10):

                path = (
                    "/sys/class/hwmon/"
                    "hwmon%d/temp1_input" % number
                )

                if not exists(path):
                    continue

                value = int(safe_read(path))

                if value > 1000:
                    value //= 1000

                if 10 < value < 100:
                    return "%d°C" % value

        except Exception:
            pass

        # hddtemp
        try:

            value = run_command(
                "hddtemp -n -q /dev/sda 2>/dev/null"
            )

            if value.isdigit():

                temp = int(value)

                if temp > 0:
                    return "%d°C" % temp

        except Exception:
            pass

        # smartctl
        try:

            output = run_command(
                "smartctl -A /dev/sda 2>/dev/null"
            )

            for line in output.splitlines():

                if "temperature" not in line.lower():
                    continue

                match = re.search(r"\b(\d{2,3})\b", line)

                if match:
                    return "%s°C" % match.group(1)

        except Exception:
            pass

        return _("No info")


    # ========================================================
    # Lüfter
    # ========================================================

    def get_fan(self):

        for path in (
            "/proc/stb/fp/fan_speed",
            "/proc/stb/fp/fan_pwm"
        ):

            if exists(path):

                value = safe_read(path)

                if value:
                    return value

        return _("N/A")


    # ========================================================
    # Uptime
    # ========================================================

    def get_uptime(self):

        try:

            seconds = float(
                safe_read("/proc/uptime").split()[0]
            )

            days = int(seconds // 86400)
            hours = int((seconds % 86400) // 3600)
            minutes = int((seconds % 3600) // 60)

            result = ""

            if days:
                result += "%d %s " % (
                    days,
                    _("day") if days == 1 else _("days")
                )

            if result or hours:
                result += "%d %s " % (
                    hours,
                    _("hour") if hours == 1 else _("hours")
                )

            if result or minutes:
                result += "%d %s" % (
                    minutes,
                    _("minute") if minutes == 1 else _("minutes")
                )

            return result.strip()

        except Exception:
            return " "


    # ========================================================
    # Netzwerk
    # ========================================================

    def get_local_ip(self):

        if self._local_ip is not None:
            return self._local_ip

        try:

            route = run_command(
                "ip -4 route show default"
            ).split()

            if len(route) >= 5:

                gateway = route[2]

                sock = socket.socket(
                    socket.AF_INET,
                    socket.SOCK_DGRAM
                )

                sock.connect((gateway, 0))

                ip = sock.getsockname()[0]

                sock.close()

                self._local_ip = ip

                return ip

        except Exception:
            pass

        # Fallback
        try:

            hostname = socket.gethostname()

            ip = socket.gethostbyname(hostname)

            if ip and not ip.startswith("127."):
                self._local_ip = ip
                return ip

        except Exception:
            pass

        return "n/a"


    # ========================================================
    # Box / Image
    # ========================================================

    def get_box_info(self):

        box = _("Unknown")
        software = ""

        try:

            from Components.SystemInfo import BoxInfo

            brand = BoxInfo.getItem("displaybrand") or ""
            model = BoxInfo.getItem("displaymodel") or ""

            if brand.startswith("Maxytec"):
                brand = "Novaler"

            box = ("%s %s" % (brand, model)).strip()

            distro = (
                BoxInfo.getItem("displaydistro") or ""
            ).strip()

            version = (
                BoxInfo.getItem("imgversion")
                or BoxInfo.getItem("imageversion")
                or ""
            ).strip()

            build = (
                BoxInfo.getItem("imagedevbuild")
                or BoxInfo.getItem("imagebuild")
                or BoxInfo.getItem("imgrevision")
                or ""
            ).strip()

            if distro:

                upper = distro.upper()

                if upper == "EGAMI":

                    software = (
                        "Egami %s r%s" % (version, build)
                        if build else
                        "Egami %s" % version
                    )

                elif upper == "TNAP":

                    software = (
                        "%s r%03d" %
                        (version, int(build))
                        if build.isdigit()
                        else version
                    )

                elif upper in (
                    "PURE2",
                    "OPENBH",
                    "OPENVIX",
                    "OPENHDF"
                ):

                    software = (
                        "%s %s %s" %
                        (distro, version, build)
                        if build else
                        "%s %s" %
                        (distro, version)
                    )

                else:

                    software = "%s %s" % (
                        distro,
                        version
                    )

        except Exception:
            pass

        if not box or box == _("Unknown"):

            hostname = safe_read(
                "/etc/hostname"
            )

            if hostname:
                box = hostname

        if not software:

            version_file = "/etc/vtiversion.info"

            if exists(version_file):

                parts = safe_read(
                    version_file
                ).split()

                if len(parts) >= 2:

                    software = (
                        parts[0].split("-")[0]
                        + " "
                        + parts[-1]
                    )

        if not software:
            software = _("Unknown")

        return "%s : %s" % (
            box,
            software
        )


    # ========================================================
    # Python
    # ========================================================

    def get_python_version(self):

        try:

            from Screens.About import about

            return "Python %s" % (
                about.getPythonVersionString()
            )

        except Exception:

            return "Python %d.%d.%d" % (
                sys.version_info[0],
                sys.version_info[1],
                sys.version_info[2]
            )


    # ========================================================
    # GStreamer
    # ========================================================

    def get_gstreamer_version(self):

        if self._gstreamer is not None:
            return self._gstreamer

        try:

            import gi

            gi.require_version(
                "Gst",
                "1.0"
            )

            from gi.repository import Gst

            Gst.init(None)

            version = Gst.version()

            self._gstreamer = "%d.%d.%d" % (
                version[0],
                version[1],
                version[2]
            )

            return self._gstreamer

        except Exception:
            pass

        for command in (
            "gst-launch-1.0 --version",
            "gst-launch --version"
        ):

            output = run_command(command)

            match = re.search(
                r"version\s+([\d.]+)",
                output,
                re.IGNORECASE
            )

            if match:

                self._gstreamer = match.group(1)

                return self._gstreamer

        self._gstreamer = _("Not available")

        return self._gstreamer


    # ========================================================
    # Kernel
    # ========================================================

    def get_kernel_version(self):

        if self._kernel is not None:
            return self._kernel

        value = safe_read("/proc/version")

        if value:

            parts = value.split()

            if len(parts) > 2:
                self._kernel = parts[2]
                return self._kernel

        self._kernel = _("Not available")

        return self._kernel


    # ========================================================
    # OpenSSL
    # ========================================================

    def get_openssl_version(self):

        if self._openssl is not None:
            return self._openssl

        output = run_command(
            "openssl version"
        )

        if output:

            parts = output.split()

            if len(parts) > 1:

                self._openssl = parts[1]

                return self._openssl

        try:

            import ssl

            self._openssl = (
                ssl.OPENSSL_VERSION.split()[1]
            )

            return self._openssl

        except Exception:
            pass

        self._openssl = _("Not available")

        return self._openssl


    # ========================================================
    # Skin
    # ========================================================

    def get_skin(self):

        settings = "/etc/enigma2/settings"

        if not exists(settings):
            return _("Not available")

        try:

            with open(settings, "r") as f:

                for line in f:

                    if "config.skin.primary_skin" in line:

                        value = line.split("=", 1)[1]

                        value = value.replace(
                            "/skin.xml",
                            ""
                        ).strip()

                        return value

        except Exception:
            pass

        return _("Not available")


    # ========================================================
    # Zeitzone
    # ========================================================

    def get_timezone(self, mode):

        try:

            value = config.timezone.val.value

            if mode == 1:

                if value.startswith("(GMT)"):
                    return "+0"

                return value[4:7]

            if mode == 2:

                if value.startswith("(GMT)"):
                    value = "GMT+00:00"

                return _("Timezone: %s") % value[:10]

            if mode == 3:

                if value.startswith("(GMT)"):
                    return "+0"

                return _("Timezone: %s") % value[:20]

        except Exception:
            pass

        return "+0"


    def get_daylight(self):

        try:

            value = config.timezone.area.value

            if not value.startswith("(GMT)"):
                return _("Part of the light: %s") % value[:12]

        except Exception:
            pass

        return "+0"


    # ========================================================
    # VPN / Samba
    # ========================================================

    def get_process_running(self, process_name):

        try:

            import process

            p = process.ProcessList()

            return bool(
                str(
                    p.named(process_name)
                ).strip("[]")
            )

        except Exception:
            return False


    def check_list_file(self, path, country, ip):

        if not exists(path):
            return False

        try:

            prefix = ""

            if ip:
                prefix = ip.split(".")[0] + "."

            with open(path, "r") as f:

                for line in f:

                    line = line.strip()

                    if not line or line.startswith("#"):
                        continue

                    if country and country in line:
                        return True

                    if prefix and line.startswith(prefix):
                        return True

        except Exception:
            pass

        return False


    def get_boolean(self):

        if self.type == self.Samba:

            return self.get_process_running("smbd")

        if self.type == self.Vpn:

            running = self.get_process_running("openvpn")

            if not running:
                return False

            country, ip = get_myipdata()

            if not country or not ip:
                return True

            if self.check_list_file(
                NOVPNFILE,
                country,
                ip
            ):
                return False

            if self.check_list_file(
                ISVPNFILE,
                country,
                ip
            ):
                return True

            return True

        return False


    # ========================================================
    # Flagge
    # ========================================================

    def get_flag(self):

        country, ip = get_myipdata()

        if not country:
            return None

        try:

            need_download = True

            if exists(MYIPFILE):

                old = safe_read(MYIPFILE)

                if old.endswith(country):
                    need_download = False

            if need_download:

                safe_remove(MYFLAGFILE)

                url = (
                    "http://flags.fmcdn.net/data/"
                    "flags/small/%s.png"
                    % country.lower()
                )

                command = (
                    "wget -T 2 -q "
                    "-O '%s' '%s'"
                    % (
                        MYFLAGFILE,
                        url
                    )
                )

                run_command(command, timeout=4)

            if ip:

                with open(MYIPFILE, "w") as f:
                    f.write(
                        "%s|%s" %
                        (ip, country)
                    )

        except Exception:
            pass

        if exists(MYFLAGFILE):
            try:
                return LoadPixmap(MYFLAGFILE)
            except Exception:
                pass

        return None


    # ========================================================
    # Öffentliche IP / Interfaces
    # ========================================================

    def get_ip_text(self):

        text = self.type_str
        prefix = ""

        if text.startswith("n+"):
            interface = text[2:]
            prefix = interface + ": "

            value = run_command(
                "ip -4 address show %s" % interface
            )

            match = re.search(
                r"inet\s+(\d+\.\d+\.\d+\.\d+)",
                value
            )

            if match:
                return prefix + match.group(1)

            return prefix + "---.---.---.---"

        country, ip = get_myipdata()

        if ip:

            if text.startswith("c+") or self.type == self.MyIpCountry:
                return "(%s) %s" % (
                    country or "??",
                    ip
                )

            return ip

        return "---.---.---.---"


    # ========================================================
    # IPChecker
    # ========================================================

    def get_ipchecker(self):

        if (
            self._ipchecker_cache is None
            or time() - self._ipchecker_time > IPCHECKER_CACHE_TIME
        ):

            self._ipchecker_cache = (
                get_ipchecker_data()
            )

            self._ipchecker_time = time()

        return self._ipchecker_cache


    # ========================================================
    # Astro
    # ========================================================

    def get_astro(self, kind):

        data = self.get_ipchecker()

        try:

            latitude = float(data[7])
            longitude = float(data[8])
            offset = float(data[14]) / 3600.0 - 1.0

        except Exception:

            return "n/a"

        today = datetime.date.today()

        if self._astro_date == today and self._astro_cache:
            return self._astro_cache.get(kind, "n/a")

        year = today.year
        month = today.month
        day = today.day

        pi = math.pi
        rad = pi / 180.0

        if month <= 2:
            m = month + 12
            y = year - 1
        else:
            m = month
            y = year

        century = int(y / 100)
        correction = (
            2
            - century
            + int(century / 4)
        )

        julian = (
            int(365.25 * (y + 4716))
            + int(30.6001 * (m + 1))
            + day
            + correction
            - 1524.5
        )

        days = julian - 2451545.0

        g = 357.529 + 0.98560028 * days
        q = 280.459 + 0.98564736 * days

        sun_longitude = (
            q
            + 1.915 * math.sin(g * rad)
            + 0.020 * math.sin(2 * g * rad)
        )

        e = 23.439 - 0.00000036 * days

        ra = (
            math.atan2(
                math.cos(e * rad)
                * math.sin(sun_longitude * rad),
                math.cos(sun_longitude * rad)
            ) / rad
        )

        if ra < 0:
            ra += 360

        declination = (
            math.asin(
                math.sin(e * rad)
                * math.sin(sun_longitude * rad)
            ) / rad
        )

        equation = (
            q - ra
        ) / 15.0

        noon = (
            12.0
            - equation
            - longitude / 15.0
            + offset
            + 1.0
        )

        cos_hour_angle = (
            math.sin(-0.833 * rad)
            - math.sin(latitude * rad)
            * math.sin(declination * rad)
        ) / (
            math.cos(latitude * rad)
            * math.cos(declination * rad)
        )

        sunrise = None
        sunset = None

        if -1 <= cos_hour_angle <= 1:

            hour_angle = (
                math.acos(cos_hour_angle)
                / rad
                / 15.0
            )

            sunrise = noon - hour_angle
            sunset = noon + hour_angle

        def format_time(value):

            if value is None:
                return "n/a"

            value %= 24

            hour = int(value)

            minute = int(
                (value - hour) * 60
            )

            return "%02d:%02d" % (
                hour,
                minute
            )

        result = {
            "sunrise": format_time(sunrise),
            "sunset": format_time(sunset),
            "noon": format_time(noon),
            "daylight": (
                format_time(sunset - sunrise)
                if sunrise is not None and sunset is not None
                else "n/a"
            )
        }

        self._astro_cache = result
        self._astro_date = today

        return result.get(kind, "n/a")


    # ========================================================
    # Hauptausgabe
    # ========================================================

    @cached
    def getText(self):

        try:

            if self.type == self.Boxtype:
                return self.get_box_info()

            if self.type == self.CpuInfo:
                return self.get_cpu_info()

            if self.type == self.HddTemp:
                return _("HDD Temp: %s") % self.get_hdd_temp()

            if self.type == self.TempInfo:
                return _("CPU Temp: %s") % self.get_cpu_temp()

            if self.type == self.FanInfo:
                return _("Fan: %s") % self.get_fan()

            if self.type == self.Upinfo:
                return _("Time in work: %s") % self.get_uptime()

            if self.type == self.CpuLoad:
                return _("CPU Load: %s") % self.get_cpu_load()

            if self.type == self.CpuSpeed:
                return _("CPU Speed: %s MHz") % self.get_cpu_speed()

            if self.type == self.SkinInfo:
                return _("Skin: %s") % self.get_skin()

            if self.type == self.TimeInfo:
                return self.get_timezone(1)

            if self.type == self.TimeInfo2:
                return self.get_timezone(2)

            if self.type == self.TimeInfo3:
                return self.get_timezone(3)

            if self.type == self.TimeInfo4:
                return self.get_daylight()

            if self.type == self.PythonVersion:
                return self.get_python_version()

            if self.type == self.GstreamerVersion:
                return _("GStreamer: %s") % (
                    self.get_gstreamer_version()
                )

            if self.type == self.KernelVersion:
                return _("Kernel: %s") % (
                    self.get_kernel_version()
                )

            if self.type == self.OpenSslVersion:
                return _("OpenSSL: %s") % (
                    self.get_openssl_version()
                )

            if self.type == self.IpLocal:
                return self.get_local_ip()

            # ----------------------------------------------
            # öffentliche / lokale IP
            # ----------------------------------------------

            if (
                self.type in (
                    self.MyIp,
                    self.MyIpCountry
                )
                or self.type_str in (
                    "myip",
                    "c+myip"
                )
                or self.type_str.startswith("n+")
                or self.type_str.startswith("c+")
            ):

                return self.get_ip_text()

            # ----------------------------------------------
            # IPChecker
            # ----------------------------------------------

            if self.type in (
                self.Status,
                self.Country,
                self.CountryCode,
                self.Region,
                self.RegionName,
                self.City,
                self.Zipp,
                self.Lat,
                self.Lon,
                self.Timezone,
                self.Isp,
                self.Org,
                self.Aas,
                self.Query
            ):

                data = self.get_ipchecker()

                values = {
                    self.Status: 0,
                    self.Country: 1,
                    self.CountryCode: 2,
                    self.Region: 3,
                    self.RegionName: 4,
                    self.City: 5,
                    self.Zipp: 6,
                    self.Lat: 7,
                    self.Lon: 8,
                    self.Timezone: 9,
                    self.Isp: 10,
                    self.Org: 11,
                    self.Aas: 12,
                    self.Query: 13
                }

                return str(
                    data[values[self.type]]
                )

            # ----------------------------------------------
            # Astro
            # ----------------------------------------------

            if self.type == self.Wschod:
                return self.get_astro("sunrise")

            if self.type == self.Zachod:
                return self.get_astro("sunset")

            if self.type == self.Szczyt:
                return self.get_astro("noon")

            if self.type == self.Sunday:
                return self.get_astro("daylight")

        except Exception:
            return ""

        return ""


    # ========================================================
    # Boolean / Pixmap
    # ========================================================

    @cached
    def getBoolean(self):
        return self.get_boolean()


    @cached
    def getPixmap(self):

        if self.type == self.Flag:
            return self.get_flag()

        return None


    text = property(getText)
    boolean = property(getBoolean)
    pixmap = property(getPixmap)
