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

myfile="/tmp/tmdb2_renderer_CircleProgress.log"

## If file exists, delete it ##
if isfile(myfile):
    remove(myfile)
############################## File copieren ############################################


###########################  log file anlegen ##################################
# kitte888 logfile anlegen die eingabe in logstatus

logstatus = "off"
if config.plugins.tmdb2.logFiles.value:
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
logout(data="start")


class tmdbCircleProgress(Renderer):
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
        #self.scale = int(2)
        attribs = self.skinAttributes[:]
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
        self.skinAttributes = attribs


        self.prgrsPxmp.setScale(self.scale)
        self.prgrsPxmp.setBackgroundColor(parseColor(self.backgroundColor))
        self.prgrsPxmp.resize(eSize(self.szX, self.szY))
        self.prgrsPxmp.setZPosition(2)
        self.prgrsPxmp.setTransparent(1)
        self.prgrsPxmp.setAlphatest(2)


        self.prgrsPxmpBack.setScale(self.scale)
        self.prgrsPxmpBack.setBackgroundColor(parseColor(self.backgroundColor))
        self.prgrsPxmpBack.resize(eSize(self.szX, self.szY))
        self.prgrsPxmpBack.setTransparent(1)
        self.prgrsPxmpBack.setAlphatest(2)
        self.prgrsPxmpBack.setZPosition(5)

        self.prgrsBack.setBackgroundColor(parseColor(self.backgroundColor))
        self.prgrsBack.resize(eSize(self.szX, self.szY))
        self.prgrsBack.move(ePoint(0, 0))
        self.prgrsBack.setTransparent(0)
        self.prgrsBack.setZPosition(0)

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
            return
        if what[0] == self.CHANGED_CLEAR:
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
                if val >= 0 and val <= 50:
                    logout(data="------------------------------------------ 0 - 50 ")

                    x = 0
                    y = (float(50) / float(self.szY) ) * 100
                    y = ((float(val) / float(self.szY)) * float(self.szY)) / y * 100
                    y = int(-y)

                    p = (self.szY / 2 - self.szY / 4) + (self.szY / 20)
                    s = (self.szY / 4) + (self.szY / 10)
                    f = (self.szY / 3)

                    self.prgrsText.setText(str(val))
                    self.prgrsText.setBackgroundColor(parseColor(self.backgroundColor))
                    self.prgrsText.resize(eSize(self.szX, int(s)))
                    self.prgrsText.move(ePoint(0, int(p)))
                    self.prgrsText.setFont(gFont("Regular", int(f)))
                    self.prgrsText.setHAlign(eLabel.alignCenter)
                    self.prgrsText.setTransparent(1)
                    self.prgrsText.setZPosition(99)
                    self.prgrsText.show()

                    self.prgrsVal.setBackgroundColor(parseColor(self.backgroundColor))
                    self.prgrsVal.resize(eSize(int(self.szX / 2), self.szY ))
                    self.prgrsVal.move(ePoint(x, y))
                    self.prgrsVal.setTransparent(0)
                    self.prgrsVal.setZPosition(5)
                    self.prgrsVal.show()

                    self.prgrsValR.setBackgroundColor(parseColor(self.backgroundColor))
                    self.prgrsValR.resize(eSize(int(self.szX / 2), self.szY))
                    self.prgrsValR.move(ePoint(int(self.szX / 2), 0))
                    self.prgrsValR.setTransparent(0)
                    self.prgrsValR.setZPosition(3)
                    self.prgrsValR.show()
                    self.prgrsPxmp.show()
                    self.prgrsPxmpBack.show()


                elif val >= 51 and val <= 100:
                    logout(data="------------------------------------------- 51 - 100")

                    x = self.szX // 2
                    y = (float(50) / float(self.szY) ) * 100
                    y = (float(val) / float(self.szY) * float(self.szY)) / y * 100
                    y = y - self.szY + self.szY / 10
                    y = int(y)

                    p = (self.szY / 2-self.szY / 4)+(self.szY / 20)
                    s = (self.szY / 4)+(self.szY / 10)
                    f = (self.szY / 3)

                    self.prgrsText.setText(str(val))
                    self.prgrsText.setBackgroundColor(parseColor(self.backgroundColor))
                    self.prgrsText.resize(eSize(self.szX, int(s)))
                    self.prgrsText.move(ePoint(0, int(p)))
                    self.prgrsText.setFont(gFont("Regular", int(f)))
                    self.prgrsText.setHAlign(eLabel.alignCenter)
                    self.prgrsText.setTransparent(1)
                    self.prgrsText.setZPosition(99)
                    self.prgrsText.show()

                    self.prgrsValR.clearBackgroundColor()
                    self.prgrsValR.hide()
                    self.prgrsVal.clearBackgroundColor()
                    self.prgrsVal.setBackgroundColor(parseColor(self.backgroundColor))
                    self.prgrsVal.resize(eSize(x, self.szY))
                    self.prgrsVal.move(ePoint(x, y))
                    self.prgrsVal.setTransparent(0)
                    self.prgrsVal.setZPosition(3)
                    self.prgrsVal.show()
                    self.prgrsPxmp.show()
                    self.prgrsPxmpBack.show()
                    logout(data="-------------------------------------------------------------- ende 51 - 100")

                else:
                    logout(data="-------------------------------------------------------------- ende 1 - 50 ")
                    return
            else:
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
