# -*- coding: utf-8 -*-
# by digiteng...
# 07.2020 - 11.2020 - 11.2021
# mod by mnasr...03.2026
# <widget render="speedy_xtraParental" source="session.Event_Now" position="0,0" size="60,60" alphatest="blend" zPosition="2" transparent="1" />
from __future__ import absolute_import
from Plugins.Extensions.speedy_xtraEvent import compat as _sxe
from Components.Renderer.Renderer import Renderer
from enigma import ePixmap, loadPNG
from Components.config import config
import re
import json
import os

from Plugins.Extensions.speedy_xtraEvent.speedy_xtraTitleHelper import *
# --------------------------- Logfile -------------------------------

from datetime import datetime
from shutil import copyfile
from os import remove
from os.path import isfile

########################### log file loeschen ##################################
dir_path = "/tmp/speedy_xtraEvent"

try:
    if not os.path.exists(dir_path):
        os.makedirs(dir_path)
        print("Directory has been created:", dir_path)
    else:
        print("Directory already exists:", dir_path)
except Exception as e:
    print("Error creating directory:", e)




myfile=dir_path + "/parental.log"
## If file exists, delete it ##
if isfile(myfile):
    remove(myfile)


logstatus = "off"
if config.plugins.speedy_xtraEvent.logFiles.value == True:
    logstatus = "on"
else:
    logstatus = "off"


# ________________________________________________________________________________

def write_log(msg):
    if logstatus == ('on'):
        with open(myfile, "a") as log:

            log.write(datetime.now().strftime("%Y/%d/%m, %H:%M:%S.%f") + ": " + msg + "\n")

            return
    return

# ****************************  test ON/OFF Logfile ************************************************


def logout(data):
    if logstatus == ('on'):
        write_log(data)
        return
    return


# ----------------------------- so muss das commando aussehen , um in den file zu schreiben  ------------------------------
logout(data="start speedy_xtraParental")


try:
    import sys
    if sys.version_info[0] == 3:
        from builtins import str
except:
    pass

pratePath = _sxe.resource("pic/parental/")
try:
    pathLoc = _sxe.base_directory()
    logout(data="start pathloc")
    logout(data=str(pathLoc))
except:
    pathLoc = _sxe.base_directory()


class speedy_xtraParental(Renderer):

    def __init__(self):
        logout(data="init")

        Renderer.__init__(self)
        self.rateNm = ''

    GUI_WIDGET = ePixmap
    def changed(self, what):
        logout(data="changed")
        if not self.instance:
            return
        else:
            logout(data="rate-prate-parentname")
            rate = ""
            prate = ""
            parentName = ""
            event = self.source.event
            if event:
                logout(data="event")
                fd = "{}{}{}".format(event.getEventName(), event.getShortDescription(), event.getExtendedDescription())
                ppr = [r"[aA]b ((\d+))", r"[+]((\d+))", r"Od lat: ((\d+))"]
                for i in ppr:
                    prr = re.search(i, fd)
                    if prr:
                        logout(data="prr")
                        logout(data=str(prr))
                        try:
                            logout(data="prr1")
                            parentName = prr.group(1)
                            if parentName == "7":
                                parentName = "6"
                            break
                        except:
                            logout(data="prr2")
                            pass
                else:
                    logout(data="event 2")
                    evnt = event.getEventName()
                    logout(data="event")
                    logout(data=str(evnt))
                    evnt = safe_str(evnt).replace('\xc2\x86', '').replace('\xc2\x87', '')
                    evntNm = clean_search_title(evnt)
                    logout(data="evntNm")
                    logout(data=str(evntNm))
                    def map_rating_to_fsk(value):
                        value = str(value or "").strip().upper()
                        if not value:
                            return ""

                        rating_map = {
                            "TV-Y7": "6",
                            "TV-Y": "6",
                            "TV-14": "12",
                            "TV-PG": "16",
                            "TV-G": "0",
                            "TV-MA": "18",
                            "PG-13": "16",
                            "PG": "12",
                            "R": "18",
                            "NC-17": "18",
                            "G": "0",
                            "0": "0",
                            "6": "6",
                            "7": "6",
                            "9": "6",
                            "10": "12",
                            "11": "12",
                            "12": "12",
                            "13": "12",
                            "14": "16",
                            "15": "16",
                            "16": "16",
                            "17": "18",
                            "18": "18",
                        }

                        if value in rating_map:
                            return rating_map[value]

                        match = re.search(r"(\d{1,2})", value)
                        if match:
                            num = int(match.group(1))
                            if num <= 6:
                                return "6" if num else "0"
                            elif num <= 13:
                                return "12"
                            elif num <= 16:
                                return "16"
                            else:
                                return "18"
                        return ""

                    def get_tmdb_rating(data):
                        # TV result: {"results": [{"iso_3166_1": "DE", "rating": "16"}, ...]}
                        if isinstance(data, dict) and isinstance(data.get("results"), list):
                            preferred_countries = ["DE", "US", "GB"]
                            results = data.get("results", [])
                            for country in preferred_countries:
                                for item in results:
                                    if item.get("iso_3166_1") == country and item.get("rating"):
                                        return item.get("rating")
                            for item in results:
                                if item.get("rating"):
                                    return item.get("rating")

                        # Movie result: {"results": [{"iso_3166_1": "DE", "release_dates": [{"certification": "16"}, ...]}]}
                        if isinstance(data, dict) and isinstance(data.get("results"), list):
                            preferred_countries = ["DE", "US", "GB"]
                            results = data.get("results", [])
                            for country in preferred_countries:
                                for item in results:
                                    if item.get("iso_3166_1") == country:
                                        for rel in item.get("release_dates", []):
                                            cert = rel.get("certification")
                                            if cert:
                                                return cert
                            for item in results:
                                for rel in item.get("release_dates", []):
                                    cert = rel.get("certification")
                                    if cert:
                                        return cert

                        return ""

                    try:
                        prefer_tmdb = bool(config.plugins.speedy_xtraEvent.tmdb.value)
                    except:
                        prefer_tmdb = True

                    rating_files = get_rated_json_candidates(pathLoc, evntNm, prefer_tmdb=prefer_tmdb)

                    for rating_json in rating_files:
                        logout(data="rating json")
                        logout(data=str(rating_json))
                        if os.path.exists(rating_json):
                            logout(data="json path check")
                            try:
                                with open(rating_json) as f:
                                    data = json.load(f)

                                # New TMDB dedicated parental json
                                if isinstance(data, dict) and data.get("parental"):
                                    prate = data.get("parental")

                                # OMDB rated json or OMDB info json
                                elif isinstance(data, dict) and data.get("Rated"):
                                    prate = data.get("Rated")

                                else:
                                    prate = ""

                                if prate:
                                    break

                            except Exception as e:
                                logout(data="rating read error: {}".format(str(e)))

                    logout(data="prate")
                    logout(data=str(prate))
                    rate = map_rating_to_fsk(prate)
                    if rate:
                        logout(data="rate leer schreibe parentName")
                        parentName = str(rate)

            self._show_rating(parentName)

    def _show_rating(self, rating):
        # Only the bundled FSK levels have a graphic. Never invent an age.
        choices = (rating, "NA") if rating in ("0", "6", "12", "16", "18") else ("NA",)
        widget = self.instance
        if widget is None:
            return
        for level in choices:
            filename = os.path.join(pratePath, "FSK_{}.png".format(level))
            try:
                if not isfile(filename):
                    continue
                image = loadPNG(filename)
                if not image:
                    continue
                _sxe.set_pixmap(widget, image)
                widget.setScale(1)
                widget.show()
                return
            except Exception:
                # A failed decode or a detached Enigma2 widget must not escape changed().
                continue
        try:
            widget.hide()
        except Exception:
            # The widget may already have been destroyed.
            pass
