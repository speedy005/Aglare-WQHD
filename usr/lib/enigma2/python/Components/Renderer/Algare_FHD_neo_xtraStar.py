# -*- coding: utf-8 -*-
# by digiteng
# v1 07.2020, 11.2021

# <ePixmap pixmap="xtra/star_b.png" position="560,367" size="200,20" alphatest="blend" zPosition="2" transparent="1" />
# <widget render="xtraStar" source="session.Event_Now" pixmap="xtra/star.png" position="560,367" size="200,20" alphatest="blend" transparent="1" zPosition="3" />
from __future__ import absolute_import
from Components.Renderer.Renderer import Renderer
from Components.VariableValue import VariableValue
from enigma import eSlider
from Components.config import config
import os
import re
import json
from datetime import datetime
import threading

# Logging-Optimierung mit Log-Level
logstatus = "off" if not config.plugins.xtraEvent.logFiles.value else "on"
log_file_path = "/tmp/xtraevent/star.log"

# Sicherstellen, dass das Log-Verzeichnis existiert
os.makedirs("/tmp/xtraevent", exist_ok=True)

def write_log(msg):
    if logstatus == "on":
        with open(log_file_path, "a") as log:
            log.write(f"{datetime.now().strftime('%Y/%d/%m, %H:%M:%S.%f')}: {msg}\n")

def logout(data):
    if logstatus == "on":
        write_log(data)

# RegEx für die Verarbeitung von Event-Namen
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
    r'\sح\s*\d+|'                # Entfernt Episodennummern in arabischen Serien
    r'\sج\s*\d+|'                # Entfernt Staffelangaben in arabischen Serien
    r'\sم\s*\d+|'                # Entfernt weitere Staffelangaben in arabischen Serien
    r'\d+$'                     # Entfernt Zahlen am Ende
, re.DOTALL)

class Algare_FHD_neo_xtraStar(VariableValue, Renderer):
    def __init__(self):
        print("renderer initialized")
        logout("----------------------------------------------------------------------------- init")
        Renderer.__init__(self)
        VariableValue.__init__(self)
        self.__start = 0
        self.__end = 100
        self.cached_data = {}  # Cache für JSON-Daten

    GUI_WIDGET = eSlider

    def get_rating(self, event_name):
        """Versucht, das Rating aus den verschiedenen JSON-Dateien zu extrahieren."""
        if event_name in self.cached_data:
            return self.cached_data[event_name]

        rating = 0  # Defaultwert, falls keine Bewertung gefunden wird
        paths = [
            f"{config.plugins.xtraEvent.loc.value}xtraEvent/infossterne/{event_name}.json",
            f"{config.plugins.xtraEvent.loc.value}xtraEvent/infosomdbsterne/{event_name}.json",
            f"{config.plugins.xtraEvent.loc.value}xtraEvent/infos/{event_name}.json",
            "/usr/lib/enigma2/python/Plugins/Extensions/xtraEvent/default.json"
        ]

        for path in paths:
            if os.path.exists(path):
                with open(path, 'r') as file:
                    data = json.load(file)
                    rating = data.get("vote_average", 0)
                    if rating:
                        rating = int(10 * float(rating))  # Rating auf Skala von 0 bis 100
                    self.cached_data[event_name] = rating
                    return rating
        return rating

    def changed(self, what):
        """Verarbeitet Änderungen des Renderers und aktualisiert den Slider."""
        logout(f"changed: {what}")
        if what[0] == self.CHANGED_CLEAR:
            logout("Clearing slider values.")
            self.range, self.value = (0, 1), 0
            return

        try:
            event = self.source.event
            if event:
                event_name = REGEX.sub('', event.getEventName()).strip()
                logout(f"Processing event: {event_name}")
                rating = self.get_rating(event_name)
                if rating is None or rating == 0:
                    logout("Rating is 0 or None, setting to default value.")
                    rating = 10  # Setze einen Standardwert, falls kein Rating vorhanden ist
                self.range = (0, 100)
                self.value = rating
                logout(f"Rating: {rating}")

                # Slider wird nach der Berechnung des Ratings aktualisiert
                if self.instance:
                    self.instance.setRange(self.range[0], self.range[1])
                    self.instance.setValue(self.value)
                    logout(f"Slider updated with range: {self.range} and value: {self.value}")
            else:
                logout("No event source found.")
        except Exception as e:
            logout(f"Error in 'changed': {str(e)}")

    def postWidgetCreate(self, instance):
        """Initialisiert den Slider mit einem Bereich."""
        logout("postWidgetCreate")
        instance.setRange(self.__start, self.__end)

    def setRange(self, range):
        """Setzt den Wertebereich für den Slider."""
        logout(f"setRange: {range}")
        self.__start, self.__end = range
        if self.instance:
            self.instance.setRange(self.__start, self.__end)

    def getRange(self):
        """Gibt den aktuellen Wertebereich zurück."""
        return self.__start, self.__end

    range = property(getRange, setRange)



