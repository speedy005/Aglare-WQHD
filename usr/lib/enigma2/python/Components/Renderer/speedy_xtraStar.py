# -*- coding: utf-8 -*-
# by digiteng
# mod by mnasr...03.2026
# patched for TMDB star support + stronger title cleaning
# <widget source="ServiceEvent" render="speedy_xtraStar" position="750,390" size="200,20" alphatest="blend" transparent="1" zPosition="3" />
# or
# <widget source="ServiceEvent" render="speedy_xtraStar" pixmap="speedy_xtra/star.png" position="750,390" size="200,20" alphatest="blend" transparent="1" zPosition="3" />

from __future__ import absolute_import
from Plugins.Extensions.speedy_xtraEvent import compat as _sxe
from Components.Renderer.Renderer import Renderer
from Components.VariableValue import VariableValue
from Components.config import config
from enigma import ePoint, eWidget, eSize, eSlider, loadPNG
from Plugins.Extensions.speedy_xtraEvent.speedy_xtraTitleHelper import *

import re
import json
import os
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




myfile=dir_path + "/star.log"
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

# ----------------------------- This is what the command must look like to write to the file.  ------------------------------
logout(data="start speedy_xtraStar")
pathLoc = _sxe.base_directory()

star = _sxe.resource("pic/star/star.png")
starBackgrund = _sxe.resource("pic/star/star_back.png")

def get_star_rating_from_json(data):
    """
    Priority:
    1) dedicated TMDB star json -> {"star": "..."}
    2) OMDB info json -> {"imdbRating": "..."}
    3) TMDB details json -> {"vote_average": ...}
    """
    try:
        if not isinstance(data, dict):
            return None

        if data.get("star") not in (None, ""):
            return float(data.get("star"))

        if data.get("imdbRating") not in (None, "", "N/A"):
            return float(data.get("imdbRating"))

        if data.get("vote_average") not in (None, ""):
            return float(data.get("vote_average"))

    except:
        pass

    return None

class speedy_xtraStar(VariableValue, Renderer):
    GUI_WIDGET = eWidget

    def __init__(self):
        Renderer.__init__(self)
        VariableValue.__init__(self)
        self.star = None
        self.pxmp = None
        self.szX = 200
        self.szY = 20

    def applySkin(self, desktop, screen):
        attribs = self.skinAttributes[:]
        for attrib, value in self.skinAttributes:
            if attrib == 'size':
                self.szX = int(value.split(',')[0])
                self.szY = int(value.split(',')[1])
            elif attrib == 'pixmap':
                self.pxmp = value

        self.skinAttributes = attribs
        return Renderer.applySkin(self, desktop, screen)

    def changed(self, what):
        if not self.instance:
            return

        if what[0] == self.CHANGED_CLEAR:
            if self.star:
                self.star.hide()
            return

        event = self.source.event
        if not event:
            if self.star:
                self.star.hide()
            return

        try:
            evnt = event.getEventName()
            logout(data="event")
            logout(data=str(evnt))
            evnt = safe_str(evnt).replace('\xc2\x86', '').replace('\xc2\x87', '')
            evntNm = clean_search_title(evnt)

            if not evntNm:
                self.star.hide()
                return

            try:
                prefer_tmdb = bool(config.plugins.speedy_xtraEvent.tmdb.value)
            except:
                prefer_tmdb = True

            rating_files = get_star_json_candidates(pathLoc, evntNm, prefer_tmdb=prefer_tmdb)

            rating_value = None

            for rating_json in rating_files:
                if os.path.exists(rating_json):
                    try:
                        with open(rating_json) as f:
                            data = json.load(f)

                        rating_value = get_star_rating_from_json(data)
                        if rating_value is not None:
                            break
                    except:
                        pass

            if rating_value is None:
                self.star.hide()
                return

            rtng = int(10 * float(rating_value))
            if rtng < 0:
                rtng = 0
            if rtng > 100:
                rtng = 100

            self.star.setValue(rtng)

            if self.pxmp is None or self.pxmp == "":
                _sxe.set_pixmap(self.star, loadPNG(star))
                self.star.setBackgroundPixmap(loadPNG(starBackgrund))
            else:
                _sxe.set_pixmap(self.star, loadPNG(self.pxmp))
                self.star.setBackgroundPixmap(loadPNG(starBackgrund))

            self.star.move(ePoint(0, 0))
            self.star.resize(eSize(self.szX, self.szY))
            self.star.setAlphatest(2)
            self.star.setRange(0, 100)
            self.star.show()

        except:
            self.star.hide()
            return

    def GUIcreate(self, parent):
        self.instance = eWidget(parent)
        self.star = eSlider(self.instance)