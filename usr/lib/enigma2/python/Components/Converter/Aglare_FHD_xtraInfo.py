
# -*- coding: utf-8 -*-
# xtraInfo PRO - Modern Edition
# Based on original work by digiteng
# Modern color edition - 2026

from __future__ import absolute_import

import os
import re
import json

from Components.Converter.Converter import Converter
from Components.Element import cached
from Components.config import config

try:
    from Components.Converter.xtraEventGenre import getGenreStringSub
except ImportError:
    def getGenreStringSub(genre, subgenre):
        return str(genre)

try:
    from Plugins.Extensions.xtraEvent.xtraTool import REGEX
except ImportError:
    REGEX = re.compile(r'[^\w\s]', re.UNICODE)

try:
    from Plugins.Extensions.xtraEvent.xtraTool import errorlog
except ImportError:
    try:
        from Tools.xtraTool import errorlog
    except ImportError:
        def errorlog(err, file):
            print("[xtraInfo PRO] %s: %s" % (file, err))


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

try:
    PATH_LOC = config.plugins.xtrvnt.loc.value
except Exception:
    PATH_LOC = "/etc/enigma2/"

BASE_PATH = os.path.join(PATH_LOC, "xtraEvent")


# --------------------------------------------------
# MODERN COLOR PALETTE
# --------------------------------------------------

COLORS = {
    "Title":        "2DD4BF",  # 🟦 Türkis
    "Year":         "60A5FA",  # 🔵 Hellblau
    "Rated":        "FB923C",  # 🟠 Orange
    "Genre":        "4ADE80",  # 🟢 Grün
    "Country":      "C084FC",  # 🟣 Violett
    "Duration":     "22D3EE",  # 🩵 Cyan
    "SE":           "FBBF24",  # 🟡 Gelb
    "ReleaseDate":  "60A5FA",  # 🔵 Hellblau
    "Tagline":      "F472B6",  # 🩷 Pink
    "Budget":       "A78BFA",  # 🟣 Flieder
    "Revenue":      "34D399",  # 🟢 Mint
    "Actors":       "FB923C",  # 🟠 Orange
    "Director":     "F472B6",  # 🩷 Pink
    "Creator":      "F472B6",  # 🩷 Pink
    "Casts":        "FB923C",  # 🟠 Orange
    "Description":  "D1D5DB",  # ⚪ Hellgrau
    "TMDB":         "60A5FA",  # 🔵 Hellblau
    "IMDB":         "FBBF24",  # 🟡 Gelb
    "TotalSeasons": "A78BFA",  # 🟣 Flieder
    "Episodes":     "A78BFA",  # 🟣 Flieder
    "Type":         "22D3EE",  # 🩵 Cyan
}

# ==========================================================
# FARBREferenz – HEX-CODES MIT FARBPUNKTEN
# ==========================================================

# 🔴 ROT
# "FF0000"  # 🔴 Reinrot
# "EF4444"  # 🔴 Modernes Rot
# "F87171"  # 🩷 Korallenrot
# "DC2626"  # 🔴 Dunkelrot

# 🟠 ORANGE
# "FB923C"  # 🟠 Orange
# "F97316"  # 🟠 Dunkelorange
# "EA580C"  # 🟠 Rostorange

# 🟡 GELB & GOLD
# "FDE047"  # 🟡 Sonnengelb
# "FBBF24"  # 🟡 Goldgelb
# "D4AF37"  # 🟡 Gold

# 🟢 GRÜN
# "4ADE80"  # 🟢 Hellgrün
# "22C55E"  # 🟢 Grün
# "34D399"  # 🟢 Mint
# "16A34A"  # 🟢 Dunkelgrün
# "A3E635"  # 🟢 Limette

# 🩵 CYAN & TÜRKIS
# "22D3EE"  # 🩵 Cyan
# "06B6D4"  # 🩵 Türkisblau
# "2DD4BF"  # 🩵 Türkis

# 🔵 BLAU
# "93C5FD"  # 🔵 Eisblau
# "60A5FA"  # 🔵 Hellblau
# "3B82F6"  # 🔵 Blau
# "2563EB"  # 🔵 Royalblau
# "1D4ED8"  # 🔵 Dunkelblau

# 🟣 VIOLETT & LILA
# "C084FC"  # 🟣 Lavendel
# "A78BFA"  # 🟣 Flieder
# "8B5CF6"  # 🟣 Violett
# "7C3AED"  # 🟣 Dunkelviolett

# 🩷 PINK & MAGENTA
# "F9A8D4"  # 🩷 Zartrosa
# "F472B6"  # 🩷 Pink
# "EC4899"  # 🩷 Magenta
# "DB2777"  # 🩷 Dunkelpink

# ⚪ WEISS & GRAU
# "FFFFFF"  # ⚪ Weiß
# "E5E7EB"  # ⚪ Hellgrau
# "D1D5DB"  # ⚪ Grau
# "9CA3AF"  # ⚪ Mittelgrau
# "6B7280"  # ⚫ Dunkelgrau
# "374151"  # ⚫ Anthrazit
# "111827"  # ⚫ Fast Schwarz


COLORS["Title"] = "2DD4BF"


# --------------------------------------------------
# CONVERTER
# --------------------------------------------------

class Aglare_FHD_xtraInfo(Converter):

    def __init__(self, type):
        Converter.__init__(self, type)

        self.type = type or ""

        # Comma, semicolon and space support
        self.params = set(
            x.lower().strip()
            for x in re.split(r'[,;\s]+', self.type)
            if x.strip()
        )

    # --------------------------------------------------
    # PARAMETER
    # --------------------------------------------------

    def has(self, name):
        return name.lower() in self.params

    # --------------------------------------------------
    # EVENT NAME
    # --------------------------------------------------

    def clean_name(self, name):
        try:
            return REGEX.sub("", name).strip()
        except Exception:
            return name.strip()

    # --------------------------------------------------
    # JSON PATHS
    # --------------------------------------------------

    def get_paths(self, event_name):

        name = self.clean_name(event_name)

        return {
            "tmdb": os.path.join(
                BASE_PATH, "tmdb", "infos",
                name + ".json"
            ),

            "imdb": os.path.join(
                BASE_PATH, "imdb", "casts",
                name, name + "_info.json"
            ),

            "info": os.path.join(
                BASE_PATH, "infos",
                name + ".json"
            )
        }

    # --------------------------------------------------
    # JSON READER
    # --------------------------------------------------

    def read_json(self, filename):

        try:
            if os.path.isfile(filename):
                with open(filename, "r") as f:
                    return json.load(f)
        except Exception as err:
            errorlog(err, __file__)

        return {}

    def get_data(self, event_name):

        paths = self.get_paths(event_name)

        return (
            self.read_json(paths["tmdb"]),
            self.read_json(paths["imdb"]),
            self.read_json(paths["info"])
        )

    # --------------------------------------------------
    # COLORED TEXT
    # --------------------------------------------------

    def colored(self, label, value):

        if value is None:
            return ""

        value = str(value).strip()

        if not value:
            return ""

        color = COLORS.get(label, "FFFFFF")

        return "\\c00%s%s: %s" % (
            color, label, value
        )

    def add(self, result, label, value):

        text = self.colored(label, value)

        if text:
            result.append(text)

    # --------------------------------------------------
    # EPG DESCRIPTION
    # --------------------------------------------------

    def get_description(self, event):

        try:
            return "{}\n{}\n{}".format(
                event.getEventName() or "",
                event.getShortDescription() or "",
                event.getExtendedDescription() or ""
            )
        except Exception:
            return ""

    # --------------------------------------------------
    # TITLE
    # --------------------------------------------------

    def get_title(self, event, tmdb, imdb):

        return (
            tmdb.get("title")
            or tmdb.get("name")
            or imdb.get("orjTitle")
            or event.getEventName()
        )

    # --------------------------------------------------
    # AGE RATING
    # --------------------------------------------------

    def get_rated(self, event, tmdb, info):

        # Movie certification
        try:
            results = tmdb.get(
                "release_dates", {}
            ).get("results", [])

            for country in results:
                if country.get("iso_3166_1") == "US":
                    for date in country.get("release_dates", []):
                        cert = date.get("certification")
                        if cert:
                            return cert
        except Exception:
            pass

        # TV certification
        try:
            results = tmdb.get(
                "content_ratings", {}
            ).get("results", [])

            for country in results:
                if country.get("iso_3166_1") == "US":
                    rating = country.get("rating")
                    if rating:
                        return rating
        except Exception:
            pass

        # Local information
        for key in ("rated", "certification"):
            if info.get(key):
                return info[key]

        # EPG
        description = self.get_description(event)

        patterns = [
            r'\bFSK\s*(\d{1,2})\b',
            r'\bab\s*(\d{1,2})\b',
            r'\+(\d{1,2})\b',
            r'Od lat:\s*(\d+)',
            r'\b(TP)\b'
        ]

        for pattern in patterns:
            match = re.search(
                pattern, description, re.IGNORECASE
            )

            if match:
                value = match.group(1)

                if value.upper() == "TP":
                    return "0"

                return value + "+"

        try:
            parental = event.getParentalData()
            if parental:
                age = parental.getRating()
                if age:
                    return str(age) + "+"
        except Exception:
            pass

        return None

    # --------------------------------------------------
    # DURATION
    # --------------------------------------------------

    def get_duration(self, event, tmdb, info):

        runtime = tmdb.get("runtime")

        if runtime is None:
            runtime = info.get("runtime")

        if runtime:
            try:
                hours, minutes = divmod(int(runtime), 60)
                return "%02dh:%02dm" % (hours, minutes)
            except Exception:
                pass

        try:
            duration = int(event.getDuration() // 60)

            if duration > 0:
                return "%d min" % duration
        except Exception:
            pass

        match = re.search(
            r'(\d+)\s*(?:Min|Minuten|min)',
            self.get_description(event),
            re.IGNORECASE
        )

        if match:
            return match.group(1) + " min"

        return None

    # --------------------------------------------------
    # GENRE
    # --------------------------------------------------

    def get_genre(self, event, tmdb, info):

        genres = tmdb.get("genres") or info.get("genres")

        if genres:
            try:
                names = [
                    x.get("name", "")
                    for x in genres
                    if isinstance(x, dict)
                ]

                if names:
                    return ", ".join(x for x in names if x)
            except Exception:
                pass

        try:
            genres = event.getGenreDataList()

            if genres:
                genre = genres[0]
                return getGenreStringSub(
                    genre[0], genre[1]
                )
        except Exception:
            pass

        return None

    # --------------------------------------------------
    # COUNTRY
    # --------------------------------------------------

    def get_country(self, tmdb, info):

        countries = (
            tmdb.get("production_countries")
            or info.get("production_countries")
        )

        if countries:
            try:
                names = []

                for country in countries:
                    if isinstance(country, dict):
                        value = (
                            country.get("iso_3166_1")
                            or country.get("name")
                        )
                        if value:
                            names.append(value)

                if names:
                    return ", ".join(names)
            except Exception:
                pass

        value = info.get("countries") or info.get("country")

        if isinstance(value, list):
            return ", ".join(str(x) for x in value)

        return value

    # --------------------------------------------------
    # SEASON / EPISODE
    # --------------------------------------------------

    def get_season_episode(self, description):

        patterns = [
            r'(\d+)\.\s*Staffel,\s*Folge\s*(\d+)',
            r'T(\d+)\s*Ep\.?\s*(\d+)',
            r'S(\d+)\s*E(\d+)',
            r'Staffel\s*(\d+).*?Folge\s*(\d+)',
        ]

        for pattern in patterns:

            match = re.search(
                pattern, description, re.IGNORECASE
            )

            if match:
                season = match.group(1)
                episode = match.group(2)

                return "S{}E{}".format(
                    season.zfill(2),
                    episode.zfill(2)
                )

        return None

    # --------------------------------------------------
    # RELEASE DATE
    # --------------------------------------------------

    def get_release_date(self, tmdb, info):

        for data in (tmdb, info):

            for key in (
                "release_date",
                "first_air_date",
                "last_air_date",
                "AirDate"
            ):
                value = data.get(key)

                if value:
                    return value

        return None

    def get_year(self, event, tmdb, info):

        release = self.get_release_date(tmdb, info)

        if release:
            match = re.search(r'\b(19\d{2}|20\d{2})\b', str(release))

            if match:
                return match.group(1)

        match = re.search(
            r'\b(19\d{2}|20\d{2})\b',
            self.get_description(event)
        )

        if match:
            return match.group(1)

        return None

    # --------------------------------------------------
    # RATINGS
    # --------------------------------------------------

    def get_imdb_rating(self, imdb, info):

        rating = imdb.get("rating")

        if rating is None:
            rating = info.get("imdbRating")

        votes = imdb.get("ratingVote")

        if votes is None:
            votes = info.get("imdbRatingVote")

        return rating, votes

    def get_tmdb_rating(self, tmdb, info):

        rating = tmdb.get("vote_average")

        if rating is None:
            rating = info.get("tmdbRating")

        votes = tmdb.get("vote_count")

        if votes is None:
            votes = info.get("tmdbVote")

        return rating, votes

    def rating_text(self, rating, votes):

        try:
            text = "%.1f/10" % float(rating)

            if votes is not None:
                text += " (%s Stimmen)" % votes

            return text

        except Exception:
            return None

    # --------------------------------------------------
    # ACTORS
    # --------------------------------------------------

    def get_actors(self, tmdb, imdb):

        actors = imdb.get("actors")

        if isinstance(actors, dict):
            return ", ".join(list(actors.keys())[:3])

        if isinstance(actors, list):
            names = []

            for actor in actors[:3]:
                if isinstance(actor, dict):
                    names.append(actor.get("name", ""))
                else:
                    names.append(str(actor))

            return ", ".join(x for x in names if x)

        cast = tmdb.get("credits", {}).get("cast", [])

        names = [
            x.get("name", "")
            for x in cast[:3]
            if isinstance(x, dict)
        ]

        return ", ".join(x for x in names if x)

    # --------------------------------------------------
    # DIRECTOR
    # --------------------------------------------------

    def get_director(self, tmdb, info):

        creators = tmdb.get("created_by", [])

        if creators:
            names = [
                x.get("name", "")
                for x in creators
            ]

            return ", ".join(x for x in names if x)

        crew = tmdb.get(
            "credits", {}
        ).get("crew", [])

        directors = [
            x.get("name", "")
            for x in crew
            if x.get("job") == "Director"
        ]

        if directors:
            return ", ".join(directors)

        return info.get("director")

    # --------------------------------------------------
    # MAIN TEXT
    # --------------------------------------------------

    @cached
    def getText(self):

        try:
            event = self.source.event

            if not event:
                return ""

            event_name = event.getEventName() or ""

            tmdb, imdb, info = self.get_data(event_name)

            description = self.get_description(event)

            result = []

            # TITLE
            if self.has("title"):
                self.add(
                    result, "Title",
                    self.get_title(event, tmdb, imdb)
                )

            # YEAR
            if self.has("year") or self.has("airdate"):
                self.add(
                    result, "Year",
                    self.get_year(event, tmdb, info)
                )

            # RELEASE DATE
            if self.has("releasedate"):
                self.add(
                    result, "ReleaseDate",
                    self.get_release_date(tmdb, info)
                )

            # RATED
            if self.has("rated"):
                self.add(
                    result, "Rated",
                    self.get_rated(event, tmdb, info)
                )

            # GENRE
            if self.has("genre"):
                self.add(
                    result, "Genre",
                    self.get_genre(event, tmdb, info)
                )

            # COUNTRY
            if self.has("country") or self.has("countries"):
                self.add(
                    result, "Country",
                    self.get_country(tmdb, info)
                )

            # DURATION
            if self.has("duration"):
                self.add(
                    result, "Duration",
                    self.get_duration(event, tmdb, info)
                )

            # SEASON / EPISODE
            if self.has("se"):
                self.add(
                    result, "SE",
                    self.get_season_episode(description)
                )

            # DIRECTOR
            if self.has("director"):
                self.add(
                    result, "Director",
                    self.get_director(tmdb, info)
                )

            # ACTORS
            if self.has("actors"):
                self.add(
                    result, "Actors",
                    self.get_actors(tmdb, imdb)
                )

            # TAGLINE
            if self.has("tagline"):
                self.add(
                    result, "Tagline",
                    tmdb.get("tagline") or info.get("tagline")
                )

            # DESCRIPTION
            if self.has("description"):
                self.add(
                    result, "Description",
                    tmdb.get("overview")
                    or info.get("overview")
                    or description
                )

            # BUDGET
            if self.has("budget"):
                self.add(
                    result, "Budget",
                    tmdb.get("budget") or info.get("budget")
                )

            # REVENUE
            if self.has("revenue"):
                self.add(
                    result, "Revenue",
                    tmdb.get("revenue") or info.get("revenue")
                )

            # SEASONS
            if self.has("totalseasons") or self.has("totalepisodes"):
                self.add(
                    result, "TotalSeasons",
                    tmdb.get("number_of_seasons")
                    or info.get("number_of_seasons")
                )

            # EPISODE COUNT
            if self.has("episodes"):
                self.add(
                    result, "Episodes",
                    tmdb.get("number_of_episodes")
                    or info.get("number_of_episodes")
                )

            # TMDB
            if self.has("tmdb") or self.has("rating"):
                rating, votes = self.get_tmdb_rating(tmdb, info)

                self.add(
                    result, "TMDB",
                    self.rating_text(rating, votes)
                )

            # IMDb
            if self.has("imdb"):
                rating, votes = self.get_imdb_rating(imdb, info)

                self.add(
                    result, "IMDB",
                    self.rating_text(rating, votes)
                )

            # OUTPUT
            if "•" in self.type:
                return " • ".join(result)

            return "\n".join(result)

        except Exception as err:
            errorlog(err, __file__)
            return ""

    text = property(getText)

    # --------------------------------------------------
    # RATING PROGRESS VALUE
    # --------------------------------------------------

    @cached
    def getValue(self):

        try:
            event = self.source.event

            if not event:
                return 0

            if not self.has("ratingprogress"):
                return 0

            tmdb, imdb, info = self.get_data(
                event.getEventName() or ""
            )

            if self.has("imdb"):
                rating, votes = self.get_imdb_rating(
                    imdb, info
                )
            else:
                rating, votes = self.get_tmdb_rating(
                    tmdb, info
                )

            if rating is None:
                return 0

            value = int(round(float(rating) * 10))

            return max(0, min(100, value))

        except Exception as err:
            errorlog(err, __file__)
            return 0

    value = property(getValue)

    range = 100

    # --------------------------------------------------
    # ENIGMA2 UPDATE
    # --------------------------------------------------

    def changed(self, what):
        Converter.changed(self, what)
