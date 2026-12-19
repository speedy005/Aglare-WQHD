#!/usr/bin/python
# -*- coding: utf-8 -*-
###################################
# # __author__ = "Lululla"      # #
# # __copyright__ = "AGP Team"  # #
# # __modified_by__ = "MNASR"   # #
###################################
from __future__ import absolute_import, print_function

# ========================
# SYSTEM IMPORTS
# ========================
from sys import version_info
from os import (
    makedirs,
    statvfs,
    listdir,
    remove,
    access,
    W_OK,
    system,
    stat,
    chmod,
    getuid
)
from os.path import (
    join,
    exists,
    isfile,
    dirname,
    getsize,
    getmtime,
    basename,
    isdir
)
from pathlib import Path
import tempfile
import time
from time import ctime
from datetime import datetime
from unicodedata import normalize
from re import sub, S, I, search
from threading import Lock as threading_Lock

# ========================
# ENIGMA SPECIFIC IMPORTS
# ========================
from Components.config import config

# Check Python version
PY3 = version_info[0] >= 3

# =========================================================
# CLEAN LOGS ON GUI RESTART / STARTUP
# =========================================================
try:
    log_dir = "/tmp/aglarelog"
    if exists(log_dir):
        for f in listdir(log_dir):
            if f.endswith(".log") or ".log." in f:
                remove(join(log_dir, f))
    else:
        makedirs(log_dir)
except Exception:
    pass

# =========================================================
# CONFIGURABLE DEBUG FLAG FOR AGLARE UTILS
# Set to True to enable logging. Log file: /tmp/aglarelog/AglareUtils.log
# =========================================================
DEBUG = True


def safe_log(msg, level="INFO"):
    """Dedicated lightweight logger that writes directly to /tmp/aglarelog/AglareUtils.log"""
    if DEBUG or level in ["ERROR", "WARNING", "CRITICAL"]:
        try:
            log_dir = "/tmp/aglarelog"
            if not exists(log_dir):
                makedirs(log_dir)
            with open(join(log_dir, "AglareUtils.log"), "a") as f:
                f.write("{} [{}] {}\n".format(datetime.now().strftime(
                    "%Y-%m-%d %H:%M:%S"), level.upper(), msg))
        except Exception:
            pass


safe_log("AGLARE Utils initialized & old logs cleared", "INFO")

# ================ START GUI CONFIGURATION ===============

# Initialize skin paths
cur_skin = join(config.skin.primary_skin.value,
                "skin.xml").replace('/skin.xml', '')
noposter = join("/usr/share/enigma2", cur_skin, "noposter.jpg")
nobackdrop = join("/usr/share/enigma2", cur_skin, "nobackdrop.png")

# Active services configuration
ACTIVE_SERVICES = [
    '_search_tmdb',  # Main service
]

lng = "en"
try:
    lng = config.osd.language.value[:-3]
except BaseException:
    lng = "en"

# ================ START TEXT MANAGER ===============


def clean_epg_text(text):
    """Centralized text cleaning for EPG data"""
    if not text:
        return ""
    text = str(text).replace('\xc2\x86', '').replace('\xc2\x87', '')
    return text.encode('utf-8', 'ignore') if not PY3 else text


def clean_filename(title):
    """Sanitize title for use as filename."""
    if not title:
        return "no_title"

    if not isinstance(title, (str, bytes)):
        try:
            title = str(title)
        except Exception:
            return "no_title"

    try:
        if isinstance(title, bytes):
            title = title.decode('utf-8', errors='ignore')

        original_title = title

        try:
            title = normalize('NFKD', title)
            title = title.encode('ascii', 'ignore').decode('ascii')
            if not title.strip():
                title = original_title
        except Exception:
            title = original_title

        title = sub(r'[^\w\s-]', '_', title)
        title = sub(r'[\s-]+', '_', title)
        title = sub(r'_+', '_', title)
        title = title.strip('_')
        clean_title = title.lower()[:100]

        return clean_title if clean_title else "no_title"
    except Exception:
        return "no_title"


CHAR_REPLACEMENTS = {
    "$": "s", "@": "at", "€": "", "&": "", "£": "", "¢": "", "¥": "",
    "©": "", "®": "", "™": "", "°": "", "¡": "", "¿": "", "§": "",
    "¶": "", "•": "", "–": "", "—": "", "“": "", "”": "", "‘": "",
    "’": "", "«": "", "»": "", "/": "", ":": " ", "*": "", "?": "",
    "!": "", "#": "", "~": "", "^": "", "=": "", "(": "", ")": "",
    "[": "", "]": "", '"': "", "live:": "", "Х/Ф": "", "М/Ф": "",
    "Х/ф": "", "18+": "", "16+": "", "12+": "", "7+": "", "6+": "",
    "0+": "", "+": "", "المسلسل العربي": "", "مسلسل": "", "برنامج": "",
    "فيلم وثائقى": "", "حفل": ""
}


def cleanText(text):
    cutlist = [
        '720p', '1080p', '1080i', 'PAL', 'HDTV', 'HDTVRiP', 'HDRiP', 'Web-DL', 'WEBHDTV', 'WebHD', 'WEBHDTVRiP',
        'WEBHDRiP', 'WEBRiP', 'ITUNESHD', 'DVDR', 'DVDR5', 'DVDR9', 'DVDRiP', 'BDRiP', 'BLURAY',
        'x264', 'h264', 'AVC', 'AC3', 'AC3D', 'AC3MD', 'DTS', 'DTSD', 'DD51', 'XViD', 'DIVX',
        'UNRATED', 'RETAIL', 'COMPLETE', 'INTERNAL', 'REPACK', 'SYNC',
        'GERMAN', 'ENGLiSH', 'DUBBED', 'LINE.DUBBED',
        'WS', 'LD', 'MiC', 'MD', 'TS', 'DVDSCR', 'UNCUT', 'ANiME', 'DL'
    ]

    text = text.replace('.wmv', '').replace('.flv', '').replace('.ts', '').replace('.m2ts', '').replace(
        '.mkv', '').replace('.avi', '').replace('.mpeg', '').replace('.mpg', '').replace('.iso', '').replace('.mp4', '')

    for word in cutlist:
        text = sub(r'(\_|\-|\.|\+)' + word +
                   r'(\_|\-|\.|\+)', '+', text, flags=I)

    text = text.replace('.', ' ').replace('-', ' ').replace('_', ' ').replace('+', '').replace(" Director's Cut", "").replace(" director's cut", "").replace(
        "[Uncut]", "").replace("Uncut", "").replace("Elokuva: ", "").replace("Uusi Kino: ", "").replace("Kino Klassikko: ", "").replace("Kino Suomi: ", "").replace("Kino: ", "")

    text_split = text.split()
    if text_split and text_split[0].lower() in ("new:", "live:"):
        text_split.pop(0)
    text = " ".join(text_split)

    if search(r'[Ss][\d]+[Ee][\d]+', text):
        text = sub(r'[Ss][\d]+[Ee][\d]+.*[\w]+', '', text, flags=S | I)

    text = sub(r'\(.*\)', '', text).rstrip()
    return text


# ================ START MEDIASTORAGE CONFIGURATION ===============

def check_disk_space(path, min_space_mb, media_type=None, purge_strategy="oldest_first"):
    try:
        if not exists(path):
            path = "/tmp"

        stat = statvfs(path)
        free_mb = (stat.f_bavail * stat.f_frsize) / (1024 * 1024.0)

        if free_mb >= min_space_mb:
            return True

        safe_log("check_disk_space Low space in {}: {:.1f}MB < {}MB".format(
            path, free_mb, min_space_mb), "WARNING")

        if media_type:
            return free_up_space(
                path=path,
                min_space_mb=min_space_mb,
                media_type=media_type,
                strategy=purge_strategy
            )
        return False

    except Exception as e:
        safe_log("check_disk_space Space check failed: {}".format(str(e)), "ERROR")
        return False


def free_up_space(path, min_space_mb, media_type, strategy="oldest_first"):
    try:
        files = []
        for f in listdir(path):
            filepath = join(path, f)
            if isfile(filepath):
                files.append({
                    "path": filepath,
                    "size": getsize(filepath),
                    "mtime": getmtime(filepath)
                })

        if strategy == "oldest_first":
            files.sort(key=lambda x: x["mtime"])
        else:
            files.sort(key=lambda x: x["size"], reverse=True)

        freed_mb = 0
        for file_info in files:
            if check_disk_space(path, min_space_mb, media_type=None):
                break

            try:
                file_mb = file_info["size"] / (1024 * 1024.0)
                remove(file_info["path"])
                freed_mb += file_mb
                safe_log("free_up_space Purged {}: {} ({:.1f}MB, {})".format(media_type, basename(
                    file_info['path']), file_mb, ctime(file_info['mtime'])), "INFO")
            except Exception as e:
                safe_log("free_up_space Purge failed for {}: {}".format(
                    file_info['path'], str(e)), "ERROR")

        success = check_disk_space(path, min_space_mb, media_type=None)
        safe_log("free_up_space Freed {:.1f}MB for {}. Success: {}".format(
            freed_mb, media_type, success), "INFO")
        return success

    except Exception as e:
        safe_log("free_up_space Space purge failed: {}".format(str(e)), "ERROR")
        return False


def validate_media_path(path, media_type, min_space_mb=None):
    try:
        if not exists(path):
            makedirs(path)

        if not access(path, W_OK):
            raise PermissionError("Path not writable: {}".format(path))

        if min_space_mb is not None:
            stat = statvfs(path)
            free_mb = (stat.f_bavail * stat.f_frsize) / (1024 * 1024.0)
            if free_mb < min_space_mb:
                raise OSError("Insufficient space: {}MB < {}MB".format(
                    free_mb, min_space_mb))

        return path

    except Exception as e:
        safe_log("validate_media_path Validation failed: {}".format(
            str(e)), "ERROR")
        fallback = "/tmp/{}".format(media_type)
        if not exists(fallback):
            makedirs(fallback)
        return fallback


class MediaStorage:
    def __init__(self):
        self.poster_folder = self._init_storage('poster')
        self.backdrop_folder = self._init_storage('backdrop')
        self.imovie_folder = self._init_storage('imovie')
        self.logo_folder = self._init_storage('logo')
        self.company_folder = self._init_storage('company')

    def _get_mount_points(self, media_type):
        return [
            ("/media/hdd", "/media/hdd/{}".format(media_type)),
            ("/media/usb", "/media/usb/{}".format(media_type)),
            ("/media/mmc", "/media/mmc/{}".format(media_type)),
            ("/media/nas", "/media/nas/{}".format(media_type)),
            ("/mnt/media", "/mnt/media/{}".format(media_type)),
            ("/media/network", "/media/net/{}".format(media_type)),
            ("/tmp", "/tmp/{}".format(media_type)),
            ("/var/tmp", "/var/tmp/{}".format(media_type))
        ]

    def _check_disk_space(self, path, min_space=50):
        try:
            stat = statvfs(path)
            return (stat.f_bavail * stat.f_frsize) / (1024 * 1024.0) > min_space
        except BaseException:
            return False

    def _init_storage(self, media_type):
        for base_path, folder in self._get_mount_points(media_type):
            if exists(base_path) and access(base_path, W_OK):
                if self._check_disk_space(base_path):
                    try:
                        if not exists(folder):
                            makedirs(folder)
                        safe_log("MediaStorage Using {} storage: {}".format(
                            media_type, folder), "INFO")
                        return folder
                    except OSError as e:
                        safe_log("MediaStorage Create folder failed: {}".format(
                            str(e)), "WARNING")

        fallback = "/tmp/{}".format(media_type)
        try:
            if not exists(fallback):
                makedirs(fallback)
            safe_log("MediaStorage Using fallback storage: {}".format(
                fallback), "WARNING")
            return fallback
        except OSError as e:
            safe_log("MediaStorage All storage options failed: {}".format(
                str(e)), "CRITICAL")
            raise RuntimeError(
                "MediaStorage No valid {} storage available".format(media_type))


# MediaStorage Configuration
try:
    media_config = MediaStorage()
    POSTER_FOLDER = media_config.poster_folder
    BACKDROP_FOLDER = media_config.backdrop_folder
    IMOVIE_FOLDER = media_config.imovie_folder
    LOGO_FOLDER = media_config.logo_folder
    COMPANY_FOLDER = media_config.company_folder
except Exception as e:
    safe_log("MediaStorage initialization failed: {}".format(str(e)), "CRITICAL")
    raise


def delete_old_files_if_low_disk_space(MEDIA_FOLDER, min_free_space_mb=50, max_age_days=30):
    try:
        from shutil import disk_usage
        total, used, free = disk_usage(MEDIA_FOLDER)
        free_space_mb = free / (1024 ** 2)

        if free_space_mb < min_free_space_mb:
            safe_log("{}: Low disk space: {:.2f} MB available. Deleting old files...".format(
                MEDIA_FOLDER, free_space_mb), "WARNING")

            current_time = time.time()
            age_limit = max_age_days * 86400

            for filename in listdir(MEDIA_FOLDER):
                file_path = join(MEDIA_FOLDER, filename)

                if isfile(file_path):
                    file_age = current_time - getmtime(file_path)

                    if file_age > age_limit:
                        remove(file_path)
                        safe_log("{}: Deleted {}, it was {:.2f} days old.".format(
                            MEDIA_FOLDER, filename, file_age / 86400), "DEBUG")
        else:
            safe_log("{}: Sufficient disk space: {:.2f} MB available. No files will be deleted.".format(
                MEDIA_FOLDER, free_space_mb), "INFO")

    except Exception as e:
        safe_log("Error while checking disk space or deleting old files: {}".format(
            str(e)), "CRITICAL")


delete_old_files_if_low_disk_space(
    POSTER_FOLDER, min_free_space_mb=50, max_age_days=30)
delete_old_files_if_low_disk_space(
    BACKDROP_FOLDER, min_free_space_mb=50, max_age_days=30)
delete_old_files_if_low_disk_space(
    IMOVIE_FOLDER, min_free_space_mb=50, max_age_days=30)
delete_old_files_if_low_disk_space(
    LOGO_FOLDER, min_free_space_mb=50, max_age_days=30)
delete_old_files_if_low_disk_space(
    COMPANY_FOLDER, min_free_space_mb=50, max_age_days=30)


def create_secure_log_dir():
    base_tmp = tempfile.gettempdir()
    target_dir = join(base_tmp, "aglarelog")

    try:
        if not exists(target_dir):
            makedirs(target_dir)
            chmod(target_dir, 0o700)
        else:
            chmod(target_dir, 0o700)

        if not isdir(target_dir):
            return tempfile.mkdtemp(prefix="aglarelog_")

        if stat(target_dir).st_uid != getuid():
            return tempfile.mkdtemp(prefix="aglarelog_")

        return target_dir

    except (OSError, Exception):
        return tempfile.mkdtemp(prefix="aglarelog_")


secure_log_dir = create_secure_log_dir()


# ================ START MEMORY CONFIGURATION ================

def MemClean():
    try:
        safe_log("Clear system memory caches", "INFO")
        system('sync')
        system('echo 1 > /proc/sys/vm/drop_caches')
        system('echo 2 > /proc/sys/vm/drop_caches')
        system('echo 3 > /proc/sys/vm/drop_caches')
    except BaseException:
        pass


# ================ START SERVICE API CONFIGURATION ===============

api_lock = threading_Lock()

tmdb_api = "3c3efcf47c3577558812bb9d64019d65"
thetvdb_api = "a99d487bb3426e5f3a60dea6d3d3c7ef"
omdb_api = "cb1d9f55"
fanart_api = "6d231536dea4318a88cb2520ce89473b"

API_KEYS = {
    "tmdb_api": tmdb_api,
    "thetvdb_api": thetvdb_api,
    "omdb_api": omdb_api,
    "fanart_api": fanart_api,
}


def _load_api_keys():
    try:
        safe_log("Load API keys from skin configuration files", "INFO")
        cur_skin = config.skin.primary_skin.value.replace('/skin.xml', '')
        skin_path = Path("/usr/share/enigma2/{}".format(cur_skin))

        key_files = {
            "tmdb_api": skin_path / "tmdb_api",
            "thetvdb_api": skin_path / "thetvdb_api",
            "omdb_api": skin_path / "omdb_api",
            "fanart_api": skin_path / "fanart_api",
        }

        for key_name, file_path in key_files.items():
            if file_path.exists():
                with open(str(file_path), "r") as f:
                    API_KEYS[key_name] = f.read().strip()

        globals().update(API_KEYS)
        return True

    except Exception as e:
        safe_log("[API Keys] Loading error: {}".format(str(e)), "WARNING")
        return False


_load_api_keys()
