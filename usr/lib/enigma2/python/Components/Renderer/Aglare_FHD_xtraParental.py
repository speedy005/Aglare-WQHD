# -*- coding: utf-8 -*-
# by digiteng... (refactored)
from __future__ import absolute_import
from Components.Renderer.Renderer import Renderer
from enigma import ePixmap
from Components.config import config
import re
import json
import os

# Safe Imports für REGEX und pRating
try:
    from Plugins.Extensions.xtraEvent.xtraTool import REGEX, pRating
except ImportError:
    try:
        from Plugins.Extensions.speedy_xtraEvent.xtraTool import REGEX, pRating
    except ImportError:
        try:
            from Tools.xtraTool import REGEX, pRating
        except ImportError:
            REGEX = re.compile(r'[^\w\s]')
            def pRating(rate):
                rate = str(rate).lower()
                if "0" in rate or "tp" in rate: return "0"
                if "6" in rate: return "6"
                if "12" in rate: return "12"
                if "16" in rate: return "16"
                if "18" in rate: return "18"
                return "NA"

PRATE_PATH = "/usr/lib/enigma2/python/Plugins/Extensions/speedy_xtraEvent/pic/parental/"


class Aglare_FHD_xtraParental(Renderer):

    def __init__(self):
        Renderer.__init__(self)

    GUI_WIDGET = ePixmap

    def changed(self, what):
        if not self.instance:
            return

        rate = None
        event = self.source.event if self.source else None

        if event:
            evnt = event.getEventName() or ""
            evntNm = REGEX.sub('', evnt).strip()
            
            try:
                pathLoc = config.plugins.xtrvnt.loc.value
            except Exception:
                pathLoc = "/etc/enigma2/"

            rating_json = os.path.join(pathLoc, "xtraEvent", "infos", "{}.json".format(evntNm))

            # 1. Aus JSON lesen
            if os.path.isfile(rating_json):
                try:
                    with open(rating_json, 'r') as f:
                        read_json = json.load(f)
                        rate = read_json.get("rated") or read_json.get("parentalRating")
                except Exception:
                    rate = None

            # 2. Aus Event-Texten via RegEx parsen
            if not rate:
                short_desc = event.getShortDescription() or ""
                ext_desc = event.getExtendedDescription() or ""
                fd = "{}\n{}".format(short_desc, ext_desc)
                
                prs = [r'[aA]b ((\d+))', r'[+]((\d+))', r'Od lat: ((\d+))', r'(\d+)[+]', r'(TP)', r'[-](\d+)']
                for i in prs:
                    prr = re.search(i, fd)
                    if prr:
                        parentName = prr.group(1)
                        rate = parentName.replace('7', '6').replace('10', '12').replace('TP', '0')
                        break

            # 3. Aus EPG Parental Data lesen
            if not rate:
                try:
                    rating = event.getParentalData()
                    if rating:
                        rate = rating.getRating()
                except Exception:
                    pass

        # Einblenden des passenden Icons
        self.show_rating_icon(rate)

    def show_rating_icon(self, rate):
        rate_file = "FSK_NA.png"
        
        if rate is not None and str(rate).strip() not in ("", "None"):
            try:
                getRate = pRating(str(rate).strip())
            except Exception:
                getRate = "NA"
            rate_file = "FSK_{}.png".format(getRate)

        full_path = os.path.join(PRATE_PATH, rate_file)
        
        # Fallback auf NA, falls Bild-Datei fehlt
        if not os.path.exists(full_path):
            full_path = os.path.join(PRATE_PATH, "FSK_NA.png")

        if os.path.exists(full_path):
            self.instance.setPixmapFromFile(full_path)
            self.instance.setScale(1)
            self.instance.show()
        else:
            self.instance.hide()