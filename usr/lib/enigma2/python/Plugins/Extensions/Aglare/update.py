#!/usr/bin/python
# -*- coding: utf-8 -*-
"""
##############################################################################
Online Update and Installer Module for Aglare Skin
Handles checking remote update.json, downloading, and installing updates.
##############################################################################
"""

import json
import re
import ssl
import threading
from os import remove, system as os_system
from os.path import exists
from urllib.request import Request, urlopen

from Components.config import config
from Components.Label import Label
from Components.Sources.Progress import Progress
from Components.Sources.StaticText import StaticText
from Screens.Console import Console
from Screens.MessageBox import MessageBox
from Screens.Screen import Screen
from Screens.Standby import TryQuitMainloop
from Tools.Directories import fileExists
from Tools.Downloader import downloadWithProgress

try:
    from enigma import eTimer  # type: ignore
except Exception:
    eTimer = None

from . import _
from .resolution_converter import WQHD_SKIN, is_wqhd, skin_name

DEFAULT_VERSION = "8.6"
UPDATE_URLS = {
    WQHD_SKIN: "https://raw.githubusercontent.com/popking159/skins/main/aglareatv/update.json",
    "Aglare-FHD": "https://raw.githubusercontent.com/popking159/skins/main/aglareatv/update.json",
    "Aglare-FHD-PLI": "https://raw.githubusercontent.com/popking159/skins/main/aglarepli/update.json",
}
DEFAULT_UPDATE_URL = "https://raw.githubusercontent.com/popking159/skins/main/aglareatv/update.json"


def normalize_github_url(url):
    """Normalize GitHub blob URLs to raw user content URLs."""
    if not url:
        return ""
    url = str(url).strip()
    if "github.com" in url and "/blob/" in url:
        url = url.replace(
            "github.com", "raw.githubusercontent.com").replace("/blob/", "/")
    if "raw.githubusercontent.com/popking159/skins/aglareatv/main/" in url:
        url = url.replace(
            "raw.githubusercontent.com/popking159/skins/aglareatv/main/",
            "raw.githubusercontent.com/popking159/skins/main/aglareatv/",
        )
    return url


def is_newer(local, remote):
    try:
        local_parts = [int(x) for x in re.findall(r"\d+", str(local))]
        remote_parts = [int(x) for x in re.findall(r"\d+", str(remote))]
        return remote_parts > local_parts
    except Exception:
        return False


def is_equal(local, remote):
    try:
        local_parts = [int(x) for x in re.findall(r"\d+", str(local))]
        remote_parts = [int(x) for x in re.findall(r"\d+", str(remote))]
        return remote_parts == local_parts
    except Exception:
        return str(local).strip() == str(remote).strip()


class AglareUpdater(Screen):
    """Download and install IPK package with on-screen progress bar."""

    def __init__(self, session, updateurl):
        self.session = session
        if is_wqhd():
            skin = """
                <screen name="AglareUpdater" position="center,center" size="1120,347" flags="wfBorder" backgroundColor="background">
                    <widget name="status" position="27,13" size="1067,93" transparent="1" font="Regular; 53" foregroundColor="foreground" backgroundColor="background" valign="center" halign="left" noWrap="1" />
                    <widget source="progress" render="Progress" position="27,160" size="1067,27" transparent="1" borderWidth="0" foregroundColor="white" backgroundColor="background" />
                    <widget source="progresstext" render="Label" position="279,219" zPosition="2" font="Regular; 37" halign="center" transparent="1" size="533,93" foregroundColor="foreground" backgroundColor="background" />
                </screen>
                """
        else:
            skin = """
                <screen name="AglareUpdater" position="center,center" size="840,260" flags="wfBorder" backgroundColor="background">
                    <widget name="status" position="20,10" size="800,70" transparent="1" font="Regular; 40" foregroundColor="foreground" backgroundColor="background" valign="center" halign="left" noWrap="1" />
                    <widget source="progress" render="Progress" position="20,120" size="800,20" transparent="1" borderWidth="0" foregroundColor="white" backgroundColor="background" />
                    <widget source="progresstext" render="Label" position="209,164" zPosition="2" font="Regular; 28" halign="center" transparent="1" size="400,70" foregroundColor="foreground" backgroundColor="background" />
                </screen>
                """
        self.skin = skin
        Screen.__init__(self, session)
        self.updateurl = updateurl
        print("[AglareUpdater] updateurl:", self.updateurl)
        self["status"] = Label()
        self["progress"] = Progress()
        self["progresstext"] = StaticText()
        self.downloading = False
        self.last_recvbytes = 0
        self.error_message = None
        self.download = None
        self.aborted = False
        self.startUpdate()

    def startUpdate(self):
        self["status"].setText(_("Downloading Aglare..."))
        self.dlfile = "/tmp/aglare.ipk"
        print("[AglareUpdater] dlfile:", self.dlfile)
        self.download = downloadWithProgress(self.updateurl, self.dlfile)
        self.download.addProgress(self.downloadProgress)
        self.download.start().addCallback(self.downloadFinished).addErrback(
            self.downloadFailed
        )

    def downloadFinished(self, string=""):
        self["status"].setText(_("Installing updates..."))
        package_path = "/tmp/aglare.ipk"
        if fileExists(package_path):
            os_system(f"opkg install {package_path}")
            os_system("sync")
            if exists(package_path):
                remove(package_path)
            os_system("sync")

            restartbox = self.session.openWithCallback(
                self.restartGUI,
                MessageBox,
                _("Aglare update was done!\nDo you want to restart the GUI now?"),
                MessageBox.TYPE_YESNO,
            )
            restartbox.setTitle(_("Restart GUI now?"))
        else:
            self["status"].setText(_("Update package not found!"))
            self.session.open(
                MessageBox,
                _("The update file was not found in /tmp.\nUpdate aborted."),
                MessageBox.TYPE_ERROR,
            )

    def downloadFailed(self, failure_instance=None, error_message=""):
        text = _("Error downloading files!")
        if error_message == "" and failure_instance is not None:
            error_message = failure_instance.getErrorMessage()
            text += ": " + error_message
        self["status"].setText(text)

    def downloadProgress(self, recvbytes, totalbytes):
        if totalbytes == 0:
            pct = 0
        else:
            pct = int(100 * recvbytes / float(totalbytes))

        self["status"].setText(_("Download in progress…"))
        self["progress"].value = pct
        self[
            "progresstext"
        ].text = f"{recvbytes // 1024} of {totalbytes // 1024 if totalbytes else 0} kB ({pct:.2f} %)"
        self.last_recvbytes = recvbytes

    def restartGUI(self, answer=False):
        if answer is True:
            self.session.open(TryQuitMainloop, 3)
        else:
            self.close()


class PluginUpdater:
    """
    Manages asynchronous checking of update.json and triggers
    installation either via shell script or IPK downloader screen.
    """

    def __init__(self, session, cur_skin=None, version=None, url=None, manual=True):
        self.session = session
        self.manual = manual
        self.version = version or DEFAULT_VERSION
        self.cur_skin = cur_skin or skin_name(config.skin.primary_skin.value)

        if url:
            self.url = normalize_github_url(url)
        else:
            self.url = UPDATE_URLS.get(self.cur_skin, DEFAULT_UPDATE_URL)

        self.update_data = None
        self.check_finished = False
        self.error_message = None

        threading.Thread(target=self._check_remote, daemon=True).start()

        if eTimer is not None:
            self.timer = eTimer()
            try:
                self.timer.timeout.connect(self._poll_result)
            except AttributeError:
                self.timer.callback.append(self._poll_result)
            self.timer.start(200, False)
        else:
            # Fallback if eTimer is unavailable
            self._poll_result()

    def _check_remote(self):
        try:
            req = Request(
                self.url,
                headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
                },
            )
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            try:
                response = urlopen(req, timeout=10, context=ctx)
            except TypeError:
                response = urlopen(req, timeout=10)

            data = response.read().decode("utf-8")

            try:
                with open("/tmp/update.json", "w", encoding="utf-8") as f:
                    f.write(data)
            except Exception:
                pass

            try:
                self.update_data = json.loads(data)
            except Exception:
                parts = data.strip().split("#", 1)
                self.update_data = {
                    "version": parts[0].strip(),
                    "script_url": parts[1].strip() if len(parts) > 1 else "",
                }
        except Exception as e:
            self.error_message = str(e)

        self.check_finished = True

    def _poll_result(self):
        if not self.check_finished:
            return

        if eTimer is not None and hasattr(self, "timer") and self.timer:
            self.timer.stop()

        if self.error_message:
            if self.manual:
                self.session.open(
                    MessageBox,
                    _("Update check failed: {}").format(self.error_message),
                    MessageBox.TYPE_ERROR,
                )
            return

        if not self.update_data:
            if self.manual:
                self.session.open(
                    MessageBox,
                    _("No update data available."),
                    MessageBox.TYPE_ERROR,
                )
            return

        version_server = str(self.update_data.get("version", "")).strip()
        changelog = str(self.update_data.get("changelog", "")).strip()

        if is_equal(self.version, version_server):
            if self.manual:
                self.session.open(
                    MessageBox,
                    _("You already have the latest version ({}).").format(
                        self.version),
                    MessageBox.TYPE_INFO,
                )
        elif is_newer(self.version, version_server):
            changelog_text = f"\n\n{changelog}" if changelog else ""
            self.session.openWithCallback(
                self._on_user_choice,
                MessageBox,
                _(
                    "Server version: {}\nInstalled version: {}{}\n\n"
                    "A newer build is available – update now?"
                ).format(version_server, self.version, changelog_text),
                MessageBox.TYPE_YESNO,
            )
        else:
            if self.manual:
                self.session.open(
                    MessageBox,
                    _("Local build ({}) is newer than server build ({}).").format(
                        self.version, version_server
                    ),
                    MessageBox.TYPE_INFO,
                )

    def _on_user_choice(self, answer):
        if not answer:
            return

        script_url = normalize_github_url(
            self.update_data.get("script_url") or "")
        package_url = normalize_github_url(
            self.update_data.get("package_url")
            or self.update_data.get("ipk_url")
            or self.update_data.get("url")
            or self.update_data.get("deb_url")
            or ""
        )

        if script_url:
            if script_url.endswith(".ipk"):
                self.session.open(AglareUpdater, script_url)
            else:
                cmd = (
                    f"if command -v curl >/dev/null 2>&1; then "
                    f"curl -kfsSL {script_url} | (command -v bash >/dev/null 2>&1 && bash || sh); "
                    f"elif command -v wget >/dev/null 2>&1; then "
                    f"wget --no-check-certificate -qO - {script_url} | (command -v bash >/dev/null 2>&1 && bash || sh); "
                    f"else opkg update >/dev/null 2>&1 && opkg install curl >/dev/null 2>&1 && "
                    f"curl -kfsSL {script_url} | (command -v bash >/dev/null 2>&1 && bash || sh); fi"
                )
                self.session.openWithCallback(
                    self._prompt_restart_gui,
                    Console,
                    title=_("Updating Aglare..."),
                    cmdlist=[cmd],
                    closeOnSuccess=False,
                )
        elif package_url:
            self.session.open(AglareUpdater, package_url)
        else:
            self.session.open(
                MessageBox,
                _("No update package or installer script specified in update.json."),
                MessageBox.TYPE_ERROR,
            )

    def _prompt_restart_gui(self, *args):
        restartbox = self.session.openWithCallback(
            self._restart_gui,
            MessageBox,
            _("Aglare update was done!\nDo you want to restart the GUI now?"),
            MessageBox.TYPE_YESNO,
        )
        restartbox.setTitle(_("Restart GUI now?"))

    def _restart_gui(self, answer=False):
        if answer is True:
            self.session.open(TryQuitMainloop, 3)


# Convenience alias matching other plugins
SkinUpdater = PluginUpdater
