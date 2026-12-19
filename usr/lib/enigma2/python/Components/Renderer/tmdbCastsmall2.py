# -*- coding: utf-8 -*-
# by digiteng...05.2024, 10.2024
# <widget source="session.CurrentService" render="xtraCastsmall" noWrap="1" 
# castNum="0" castNameColor="#ffffff" castCaracterColor="#999999" castNameFont="Console; 14" castCaracterFont="Regular; 12" 
# position="80,455" size="154,462" zPosition="1" backgroundColor="background" transparent="1" />

from __future__ import absolute_import
from Components.Renderer.Renderer import Renderer
from enigma import ePoint, eWidget, eSize, eLabel, gFont, ePixmap, eEPGCache, loadJPG
from skin import parseColor
from Components.config import config

import re
import os
import time
# --------------------------- Logfile -------------------------------


from datetime import datetime, timedelta
from shutil import copyfile
from os import remove
from os.path import isfile



########################### log file loeschen ##################################

myfile="/tmp/tmdb2_renderer_CastSmall2.log"

## If file exists, delete it ##
if isfile(myfile):
    remove(myfile)
############################## File copieren ############################################
# fuer py2 die int und str anweisung raus genommen und das Grad zeichen

###########################  log file anlegen ##################################
# kitte888 logfile anlegen die eingabe in logstatus



logstatus = "off"
if config.plugins.tmdb2.logFiles.value:
    logstatus = "on"
else:
    logstatus = "off"
#________________________________________________________________________________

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
logout(data="start")



class tmdbCastsmall2(Renderer):
    def __init__(self):
        logout(data="init")
        Renderer.__init__(self)
        # self.epgcache = eEPGCache.getInstance()
        self.castNamefontType = "Regular"
        self.castNamefontSize = 25
        self.castCaracterfontType = "Regular"
        self.castCaracterfontSize = 25
        self.csx, self.csy = 200,30
        self.cpx, self.cpy = 0,0
        self.foregroundColor = "#ffffff"
        self.backgroundColor = "#000000"
        self.castNameColor = "#99ccff"
        self.castCaracterColor = "#1edb76"
        self.castNamenumber = 1

    def applySkin(self, desktop, screen):
        logout(data="applySkin")
        attribs = self.skinAttributes[:]
        for attrib, value in self.skinAttributes:
            if attrib == 'backgroundColor':
                self.backgroundColor = value
            if attrib == 'castNameColor':
                self.castNameColor = value
            if attrib == 'castCaracterColor':
                self.castCaracterColor = value
            if attrib == 'castNum':
                self.castNamenumber = '1'
                #self.castNamenumber = str(int(value)).zfill(2)
            if attrib == 'castNameFont':
                self.castNamefontType = value.split(";")[0]
                self.castNamefontSize = value.split(";")[1]
            if attrib == 'castCaracterFont':
                self.castCaracterfontType = value.split(";")[0]
                self.castCaracterfontSize = value.split(";")[1]
            if attrib == 'size':
                self.csx = int(value.split(",")[0])
                self.csy = int(value.split(",")[1])
                logout(data="csx")
                logout(data=str(self.csx))
                logout(data="csy")
                logout(data=str(self.csy))
            if attrib == 'position':
                self.cpx = int(value.split(",")[0])
                self.cpy = int(value.split(",")[1])
                logout(data="cpx")
                logout(data=str(self.cpx))
                logout(data="cpy")
                logout(data=str(self.cpy))


        self.skinAttributes = attribs
############################# das ist wichtig das er changed erkennt ########################
        triggerChanged = [self.CHANGED_DEFAULT]
        self.changed(triggerChanged)
#############################################################################################
        return Renderer.applySkin(self, desktop, screen)

    GUI_WIDGET = eWidget
    def changed(self, what):
        logout(data="changed")
        if not self.instance:
            return
        if what[0] == self.CHANGED_CLEAR:
            return
        self.castName.hide()
        self.castNamePic.hide()
        self.castCaracter.hide()
        ref=""
        evnt=""
        events=True
        #event = self.source.event
        if events:
            logout(data="events")
            try:
                #evnt = event.getEventName()
                #evntNm = REGEX.sub('', evnt).strip()
                cf=""
                cNm=""
                #logout(data="name")
                #logout(data=str(evnt))
                pathLoc = "/tmp/tmdb/01"
                #castsFolder = "{}{}".format(pathLoc, self.castNamenumber)
                castsFolder = "{}".format(pathLoc)
                #logout(data="name")
                #logout(data=str(evntNm))
                logout(data="pathLoc")
                logout(data=str(pathLoc))
                logout(data="castsFolder")
                logout(data=str(castsFolder))


                if os.path.isdir(castsFolder):
                    logout(data="dir vorhanden suchen jpg")
                    #castFiles = sorted(os.listdir(castsFolder))
                    castFiles = sorted([file for file in os.listdir(castsFolder) if file.endswith(".jpg")])
                    logout(data="jpg file")
                    logout(data=str(castFiles))

                    file_name = castFiles  # Sicherstellen, dass castFiles nicht in einer Liste ist
                    if isinstance(file_name, list):
                        file_name = file_name[0]  # Liste auflösen

                    file_path = "{}/{}".format(castsFolder, file_name)
                    #self.castNamePic.setPixmapFromFile(file_path)
                    self.castNamePic.setPixmap(loadJPG("{}".format(file_path)))
                    logout(data="csy")
                    logout(data=str(self.csy))
                    #self.csy = self.csy / 4 * 3
                    logout(data="csy1")
                    logout(data=str(self.csy))
                    ################################### bild groesse in y , hier minus 30 unten schwarz
                    self.castNamePic.resize(eSize(self.csx -60, self.csy -90))
                    logout(data="csy1a")
                    logout(data=str(self.csy))
                    self.castNamePic.move(ePoint(30,35))
                    logout(data="csy2")
                    logout(data=str(self.castNamePic))

                    self.castNamePic.setTransparent(1)
                    self.castNamePic.setZPosition(3)
                    self.castNamePic.setScale(1)
                    self.castNamePic.setAlphatest(2)
                    self.castNamePic.show()
###############################################################################################################################
                    # Dateiname ohne Pfad und Dateiendung extrahieren
                    cf = file_name.rsplit("/", 1)[-1]  # Falls Pfadangaben dabei sind
                    cf = cf.rsplit(".", 1)[0]  # Entfernt ".jpg" oder andere Endungen

                    # Namen und Charakter trennen
                    if "(" in cf and ")" in cf:
                        parts = cf[3:].split("(")
                        cName = parts[0].strip()
                        cCrctr = parts[1].replace(")", "").strip()
                    else:
                        cName = cf[3:].strip()  # Falls kein Charaktername vorhanden ist
                        cCrctr = ""
########################################################## name vom schauspieler oben blau ######################################################################
                    self.castName.setText(cName)
                    self.castName.setBackgroundColor(parseColor(self.backgroundColor))
                    self.castName.setForegroundColor(parseColor(self.castNameColor))
                    self.castName.resize(eSize(self.csx, int(self.castNamefontSize) + 4))
                    logout(data="csy4")
                    logout(data=str(self.csy))

                    #self.castName.move(ePoint(0, (self.csy // 2 + 70 )))
                    #self.castName.move(ePoint((self.csx // 2) - (self.castName.getSize().width() // 2), self.csy // 2))
                    self.castName.move(ePoint(0, (+ 4)))
                    logout(data="csy5")
                    logout(data=str(self.castName.move))
                    logout(data="csy6")
                    logout(data=str(self.csy))
                    self.castName.setFont(gFont(self.castNamefontType, int(self.castNamefontSize)))
                    self.castName.setHAlign(eLabel.alignCenter)
                    self.castName.setTransparent(1)
                    self.castName.setZPosition(99)
                    self.castName.show()
###################################################### name als schauspieler im film unten gruen #########################################################
                    self.castCaracter.setText(cCrctr)
                    self.castCaracter.setBackgroundColor(parseColor(self.backgroundColor))
                    self.castCaracter.setForegroundColor(parseColor(self.castCaracterColor))
                    self.castCaracter.resize(eSize(self.csx, self.csy // 2))
                    logout(data="csy7")
                    logout(data=str(self.csy))
                    self.castCaracter.move(ePoint(0, (self.csy - 55 )))
                    #self.castCaracter.move(ePoint(0, (self.csy + 50)))
                    logout(data="csy8")
                    logout(data=str(self.castCaracter.move))
                    logout(data="csy9")
                    logout(data=str(self.csy))
                    self.castCaracter.setFont(gFont(self.castCaracterfontType, int(self.castCaracterfontSize)))
                    self.castCaracter.setHAlign(eLabel.alignCenter)
                    self.castCaracter.setTransparent(1)
                    self.castCaracter.setZPosition(99)
                    self.castCaracter.show()
                else:
                    logout(data="cast jpg file nicht vorhanden im cast ordner")
                    self.castName.hide()
                    self.castNamePic.hide()
                    self.castCaracter.hide()


            except Exception as err:
                logout(data="file error ")
               
        else:
            logout(data="file nicht vorhanden 3")
            self.castName.hide()
            self.castNamePic.hide()
            self.castCaracter.hide()
            return

    def GUIcreate(self, parent):
        logout(data="GUIcreate")
        self.instance = eWidget(parent)
        self.castName = eLabel(self.instance)
        self.castCaracter = eLabel(self.instance)
        self.castNamePic = ePixmap(self.instance)

    def GUIdelete(self):
        logout(data="GUIdelete")
        self.castName = None
        self.castCaracter = None
        self.castNamePic = None
