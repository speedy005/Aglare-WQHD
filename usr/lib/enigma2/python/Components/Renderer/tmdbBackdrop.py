# -*- coding: utf-8 -*-
# by digiteng...08.2020 - 11.2021
# <widget source="session.Event_Now" render="tmdbBackdrop" position="0,0" size="185,278" zPosition="1" />
from __future__ import absolute_import
from Components.Renderer.Renderer import Renderer
from enigma import ePixmap, eEPGCache, loadJPG, loadPNG
from Components.config import config
import requests
from requests.utils import quote
import os
import re
import json

# --------------------------- Logfile -------------------------------

from datetime import datetime
from shutil import copyfile
from os import remove
from os.path import isfile

########################### log file loeschen ##################################

myfile = "/tmp/tmdb2_renderer_Backdrop.log"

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
logout(data="start")


tvdb_api = "a99d487bb3426e5f3a60dea6d3d3c7ef"

try:
    import sys

    PY3 = sys.version_info[0]
    if PY3 == 3:
        from builtins import str
        from builtins import range
        from builtins import object
        from configparser import ConfigParser
        from _thread import start_new_thread
    else:
        from ConfigParser import ConfigParser
        from thread import start_new_thread
except:
    pass

try:
    from Components.Language import language

    lang = language.getLanguage()
    lang = lang[:2]
except:
    try:
        lang = config.osd.language.value[:-3]
    except:
        lang = "en"

lang_path = r"/usr/lib/enigma2/python/Plugins/Extensions/tmdb2/languages"
try:
    lng = ConfigParser()
    if PY3 == 3:
        lng.read(lang_path, encoding='utf8')
    else:
        lng.read(lang_path)
    lng.get(lang, "0")
except:
    try:
        lang = "en"
        lng = ConfigParser()
        if PY3 == 3:
            lng.read(lang_path, encoding='utf8')
        else:
            lng.read(lang_path)
    except:
        pass

epgcache = eEPGCache.getInstance()




REGEX = re.compile(
    r'([\(\[]).*?([\)\]])|'
    r'(: odc.\d+)|'
    r'(\d+: odc.\d+)|'
    r'(\d+ odc.\d+)|(:)|'

    r'!|'
    r'/.*|'
    r'\|\s[0-9]+\+|'
    r'[0-9]+\+|'
    r'\s\d{4}\Z|'
    r'([\(\[\|].*?[\)\]\|])|'
    r'(\"|\"\.|\"\,|\.)\s.+|'
    r'\"|:|'
    r'\*|'
    r'Премьера\.\s|'
    r'(х|Х|м|М|т|Т|д|Д)/ф\s|'
    r'(х|Х|м|М|т|Т|д|Д)/с\s|'
    r'\s(с|С)(езон|ерия|-н|-я)\s.+|'
    r'\s\d{1,3}\s(ч|ч\.|с\.|с)\s.+|'
    r'\.\s\d{1,3}\s(ч|ч\.|с\.|с)\s.+|'
    r'\s(ч|ч\.|с\.|с)\s\d{1,3}.+|'
    r'\d{1,3}(-я|-й|\sс-н).+|'
    r'\sح\s*\d+|'  # Entfernt Episodennummern in arabischen Serien
    r'\sج\s*\d+|'  # Entfernt Staffelangaben in arabischen Serien
    r'\sم\s*\d+|'  # Entfernt weitere Staffelangaben in arabischen Serien
    r'\d+$'  # Entfernt Zahlen am Ende
    , re.DOTALL)


class tmdbBackdrop(Renderer):

    def __init__(self):
        Renderer.__init__(self)
        ############################# das ist wichtig das er changed erkennt ########################
        triggerChanged = [self.CHANGED_DEFAULT]
        self.changed(triggerChanged)

        #############################################################################################

    GUI_WIDGET = ePixmap

    def changed(self, what):
        logout(data="changed")
        #if not self.instance:
        #    return
        #else:
        logout(data="changed ist png vorhanden")

        if what[0] != self.CHANGED_CLEAR:
            evnt = ''
            pstrNm = ''
            evntNm = ''
            try:
                event = self.source.event
                logout(data=str(event))
                if event:
                    logout(data="if event")
                    evnt = event.getEventName()
                    logout(data=str(evnt))

                    # hier live: entfernen
                    Name = evnt.replace('\xc2\x86', '').replace('\xc2\x87', '').replace("live: ", "").replace("LIVE ", "")
                    evnt = Name.replace("live: ", "").replace("LIVE ", "").replace("LIVE: ", "").replace("live ",
                                                                                                         "")
                    logout(data="name live rausnehmen")
                    logout(data=evnt)

                    evnt = Name


                    evntNm = REGEX.sub('', evnt).strip()
                    logout(data=str(evntNm))
                    pstrNm = "/tmp/tmdb/backdrop.jpg"
                    logout(data=str(pstrNm))
                    if os.path.exists(pstrNm):
                        logout(data="png vorhanden")
                        self.instance.setPixmap(loadJPG(pstrNm))
                        self.instance.setScale(1)
                        self.instance.show()
                        logout(data="changed ende png vorhanden ")


                    else:
                        logout(data="no path")
                        #self.instance.hide()
                else:
                    logout(data="no event")
                    #self.instance.hide()
                return
            except:
                logout(data="except ")
                #self.instance.hide()
                return
        else:
            logout(data="nichts changed")
            #self.instance.hide()
            return
