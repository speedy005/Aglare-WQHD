#!/usr/bin/python
# -*- coding: utf-8 -*-
from __future__ import absolute_import, print_function
from Components.config import config
from pathlib import Path
from threading import Lock
from os import makedirs
from os.path import exists, join
from datetime import datetime

# Initialize thread lock for API access synchronization
api_lock = Lock()

# =========================================================
# CONFIGURABLE DEBUG FLAG
# Set to True to enable logging. Log file: /tmp/aglarelog/AglareApiKeys.log
# =========================================================
DEBUG = True


def safe_log(msg, level="INFO"):
    if DEBUG or level in ["ERROR", "WARNING", "CRITICAL"]:
        try:
            log_dir = "/tmp/aglarelog"
            if not exists(log_dir):
                makedirs(log_dir)
            with open(join(log_dir, "AglareApiKeys.log"), "a") as f:
                f.write("{} [{}] {}\n".format(datetime.now().strftime(
                    "%Y-%m-%d %H:%M:%S"), level.upper(), msg))
        except Exception:
            pass


# Pre-define globals so imports never fail even if config loading crashes
tmdb_api = "3c3efcf47c3577558812bb9d64019d65"
API_KEYS = {
    "tmdb_api": tmdb_api,
}


def _load_api_keys():
    global tmdb_api
    try:
        # Hardcoded path to the custom TMDB key file inside the plugin folder
        key_file = Path(
            "/usr/lib/enigma2/python/Plugins/Extensions/Aglare/tmdb_key")
        keys_loaded = False

        with api_lock:
            if key_file.exists():
                try:
                    with open(str(key_file), "r") as f:
                        key_val = f.read().strip()
                    if key_val:
                        API_KEYS["tmdb_api"] = key_val
                        keys_loaded = True
                except Exception:
                    pass

            # Explicitly assign loaded API keys to global variables
            tmdb_api = API_KEYS["tmdb_api"]

            # Synchronize with Enigma2's configuration registry
            if hasattr(config.plugins, "Aglare") and hasattr(config.plugins.Aglare, "tmdb_api"):
                config.plugins.Aglare.tmdb_api.value = tmdb_api
                try:
                    config.plugins.Aglare.save()
                except Exception:
                    pass

        return keys_loaded

    except Exception as e:
        safe_log("[API Config] Critical error loading keys: {}".format(
            str(e)), "ERROR")
        return False


# Trigger initialization
if not _load_api_keys():
    safe_log("[API Config] Using default API keys", "WARNING")
