# by digiteng...11.2020, 04.2022, 08.2024
# ---------------------------------------------------  thanks digiteng
# <widget render="xtraTMDBratingCircleProgress"
# source="session.FrontendStatus"
# position="1260,760"
# size="60,60"
# backgroundColor="#15202b"
# mode="TMDBrating"
# scale="2"
# pixmapCircle="/usr/lib/enigma2/python/Plugins/Extensions/tmdb2/pic/circleProgress/prgrs150blue1.png"
# pixmapCircleBack="/usr/lib/enigma2/python/Plugins/Extensions/tmdb2/pic/circleProgress/prgrs150back.png"
# zPosition="3"
# transparent="1" />

from __future__ import absolute_import
from Components.Renderer.Renderer import Renderer
from enigma import ePixmap, ePoint, eWidget, eLabel, eSize, loadPNG, gFont
from skin import parseColor
import os
import re
import json
from Components.Converter.Poll import Poll
from Components.config import config
import NavigationInstance

# --------------------------- Logfile -------------------------------
from datetime import datetime
import codecs
from shutil import copyfile
from os import remove
from os.path import isfile

import inspect
#from usr/lib/enigma2/python/Plugins/Extensions/tmdb2/tmdb import fid
########################### log file loeschen ##################################

myfile="/tmp/tmdb2_renderer_Progress.log"

## If file exists, delete it ##
if isfile(myfile):
    remove(myfile)
############################## File copieren ############################################


###########################  log file anlegen ##################################
# kitte888 logfile anlegen die eingabe in logstatus

logstatus = "off"
if config.plugins.tmdb2.logFiles.value == True:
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


# so muss das commando aussehen , um in den file zu schreiben
logout(data="start - log value")

logout(data=str(config.plugins.tmdb2.logFiles.value))


class tmdbProgress(Renderer):
    def __init__(self):
        logout(data="---------------------------------------------------------------- init")
        Renderer.__init__(self)
        #Poll.__init__(self)
        self.scale = 0
        #self.poll_interval = 8
        #self.poll_enabled = True
        ############################# das ist wichtig das er changed erkennt ########################
        triggerChanged = [self.CHANGED_DEFAULT]
        self.changed(triggerChanged)

    #############################################################################################


    def applySkin(self, desktop, screen):
        logout(data="------------------------------------------------------------- applySkin")
        custom_attribs = {'mode', 'scale', 'pixmapCircle', 'pixmapCircleBack'}
        # die damit es zu keien fehler meldungen kommt attribute , weil die das image nicht kennt
        attribs = []
        for (attrib, value) in self.skinAttributes:
            if attrib == 'size':
                self.szX = int(value.split(',')[0])
                self.szY = int(value.split(',')[1])
            elif attrib == 'backgroundColor':
                self.backgroundColor = value
            elif attrib == 'mode':
                self.mode = value
            elif attrib == 'scale':
                self.scale = int(value)
            elif attrib == 'pixmapCircle':
                self.pixmapCirclex = value
            elif attrib == 'pixmapCircleBack':
                self.pixmapCircleBack = value

            # Nur behalten, wenn nicht Custom
            if attrib not in custom_attribs:
                attribs.append((attrib, value))

        self.skinAttributes = attribs
        logout(data="array liste")
        logout(data="skinAttributes (rest): %s" % str(self.skinAttributes))
        logout(data="array liste")
        logout(data="skinAttributes (self): %s" % str(attribs))

        #sterne
        self.prgrsPxmp.setScale(self.scale)
        self.prgrsPxmp.setBackgroundColor(parseColor(self.backgroundColor))
        self.prgrsPxmp.resize(eSize(self.szX, self.szY))
        self.prgrsPxmp.setTransparent(1)
        self.prgrsPxmp.setAlphatest(2)
        self.prgrsPxmp.setZPosition(2)
        #hintergrund
        self.prgrsPxmpBack.setScale(self.scale)
        self.prgrsPxmpBack.setBackgroundColor(parseColor(self.backgroundColor))
        self.prgrsPxmpBack.resize(eSize(self.szX, self.szY))
        self.prgrsPxmpBack.setTransparent(1)
        self.prgrsPxmpBack.setAlphatest(2)
        self.prgrsPxmpBack.setZPosition(5)

        #self.prgrsBack.setBackgroundColor(parseColor(self.backgroundColor))
        #self.prgrsBack.resize(eSize(self.szX, self.szY))
        #self.prgrsBack.move(ePoint(0, 0))
        #self.prgrsBack.setTransparent(0)
        #self.prgrsBack.setZPosition(0)

        self.prgrsText.setBackgroundColor(parseColor(self.backgroundColor))
        self.prgrsVal.setBackgroundColor(parseColor(self.backgroundColor))
        self.prgrsValR.setBackgroundColor(parseColor(self.backgroundColor))
        ret = Renderer.applySkin(self, desktop, screen)
        return ret
##################################################################################################
    GUI_WIDGET = eWidget
    def changed(self, what):
        logout(data="------------------------------------------------------------------ changed")
        logout(data=str(what))
        caller_frame = inspect.currentframe().f_back
        caller_name = inspect.getframeinfo(caller_frame).function
        log_message = "Die Funktion getText() wurde von {} aufgerufen.".format(caller_name)
        logout(data=str(log_message))

        if not self.instance:
            logout(data="not self instance return")
            return
        if what[0] == self.CHANGED_CLEAR:
            logout(data="not self instance what clear")
            logout(data=str(what))
            return

        logout(data="------------------------------------------------------------------ changed 2")
        try:
            logout(data="try")
            logout(data=str(self.pixmapCirclex))
            logout(data=str(self.pixmapCircleBack))
            self.prgrsPxmp.setPixmap(loadPNG("{}".format(self.pixmapCirclex)))
            self.prgrsPxmpBack.setPixmap(loadPNG("{}".format(self.pixmapCircleBack)))
            val = 0.1 # default

            rating_json = "/tmp/tmdb/vote.txt"
            logout(data="rating")
            logout(data=str(rating_json))
            if os.path.exists(rating_json):
                logout(data="******************************** file vorhanden")
                with open(rating_json) as f:
                    read_json = json.load(f)
                    logout(data="rating json")
                    logout(data=str(read_json))
                    val = read_json * 10
                    logout(data="rating x 10")
                    logout(data=str(val))
            else:
                logout(data="******************************* file nicht vorhanden")
            logout(data="val abfrage")
            if val >= 0 :
                logout(data="-------------------------------- val gefunden")
                val = int(val)
                x, y = 0, 0
                if val >= 0 and val <= 100:
                    logout(data="------------------------------------------ 0 - 100 ")

                    #x = self.szX // 2
                    logout(data="x und y ")
                    x = self.szX
                    y = self.szY
                    logout(data=str(x))
                    logout(data=str(y))
                    x1 = self.szX / 100
                    x = x1 * val
                    logout(data="x vote wert")
                    logout(data=str(x))

                    #xs = self.szX - x
                    xs = int(self.szX - x)      #muss eine ganz zahl sein nicht mit 65.0
                    logout(data="x rest wert")
                    logout(data=str(xs))
                    logout(data="show ")
                    #self.prgrsVal.clearBackgroundColor()
                    #self.prgrsVal.setBackgroundColor(parseColor(self.backgroundColor))
                    self.prgrsVal.resize(eSize(xs, self.szY))
                    logout(data="show 1")
                    self.prgrsVal.move(ePoint(x, 0))
                    logout(data="show 2")
                    self.prgrsVal.setTransparent(0)
                    logout(data="show 3")
                    self.prgrsVal.setZPosition(7)
                    logout(data="show 4")
                    self.prgrsVal.show()
                    logout(data="show 5")
                    self.prgrsPxmp.show()               # sollten die sterne sein
                    logout(data="show 6")
                    self.prgrsPxmpBack.show()          # sollte dei background sterne sein
                    logout(data="show ende")

                elif val >= 101 and val <= 102:
                    logout(data="------------------------------------------- 101 - 102")



                else:
                    logout(data="-------------------------------------------------------------- ende 1 - 50 ")
                    return
            else:
                logout(data="hide")
                self.prgrsText.hide()
                self.prgrsVal.hide()
                self.prgrsValR.hide()
                self.prgrsPxmp.hide()
                self.prgrsPxmpBack.hide()
                self.prgrsVal.resize(eSize(self.szX, self.szY))
                self.prgrsVal.move(ePoint(0,0))
                self.prgrsVal.setTransparent(0)
                self.prgrsVal.setZPosition(3)
                self.prgrsVal.show()
                logout(data="-------------------------------------------------------------- ende wert ist 0 ")

        except Exception as err:
            logout(data="-------------------------------------------------------------- error ")

##############################################################################################################

    def GUIcreate(self, parent):
        logout(data="-------------------------------------------------------------- GUIcreate")
        self.instance = eWidget(parent)
        self.prgrsVal = eLabel(self.instance)
        self.prgrsValR = eLabel(self.instance)
        self.prgrsText = eLabel(self.instance)
        self.prgrsBack = eLabel(self.instance)
        self.prgrsPxmp = ePixmap(self.instance)
        self.prgrsPxmpBack = ePixmap(self.instance)

    def GUIdelete(self):
        logout(data="-------------------------------------------------------------- GUIdelete")
        self.prgrsVal = None
        self.prgrsValR = None
        self.prgrsText = None
        self.prgrsBack = None
        self.prgrsPxmp = None
        self.prgrsPxmpBack = None
