# -*- coding: utf-8 -*-
# by digiteng...07.2020, 11.2020, 11.2021, 12.2024
from __future__ import absolute_import
from Components.Converter.Converter import Converter
from Components.Element import cached
from Components.config import config
from Components.Converter.xtraEventGenre import getGenreStringSub
import re
import json
import os

# Safe Import für REGEX und errorlog
try:
    from Plugins.Extensions.xtraEvent.xtraTool import REGEX
except ImportError:
    REGEX = re.compile(r'[^\w\s]')

try:
    from Plugins.Extensions.xtraEvent.xtraTool import errorlog
except ImportError:
    try:
        from Tools.xtraTool import errorlog
    except ImportError:
        def errorlog(err, file):
            print("[xtraInfo] Error in %s: %s" % (file, err))

# Pfad aus Config auslesen
try:
    pathLoc = config.plugins.xtrvnt.loc.value
except Exception:
    pathLoc = "/etc/enigma2/"

keyColorA = "\c0000????"
keyColorB = "\c00ffffff"
imdbRating = "IMDB Rating"
tmdbRatingFull = "Rating"
imdbRating2 = "RatingSimple"
tmdbRating = "Rating"
Year = "AirDate"
Country = "Countries"
tmdbRatingValue = imdbRatingValue = "RatingProgress"


class xtraInfo(Converter):
    def __init__(self, type):
        Converter.__init__(self, type)
        self.type = type

    @cached
    def getText(self):
        event = self.source.event
        if event:
            evnt = event.getEventName()
            evntNm = REGEX.sub('', evnt).strip()
            fd = "{}\n{}\n{}".format(event.getEventName(), event.getShortDescription(), event.getExtendedDescription())
            evnt = []
            
            if "Color" in self.type:
                col = self.type.split(";")
                for i in range(len(col)):
                    if "Color" in col[i]:
                        keyColorA = col[i].split(":")[1].split(",")[0]
                        keyColorB = col[i].split(":")[1].split(",")[1]
            else:
                keyColorA = "\c0000????"
                keyColorB = "\c00ffffff"

            read_json = {}
            if "TMDB" in self.type:
                rating_json = "{}xtraEvent/tmdb/infos/{}.json".format(pathLoc, evntNm)
                if os.path.exists(rating_json):
                    with open(rating_json) as f:
                        read_json = json.load(f)
                else:
                    evnt = []

            elif "IMDB" in self.type:
                rating_json = "{}xtraEvent/imdb/casts/{}/{}_info.json".format(pathLoc, evntNm, evntNm)
                if os.path.exists(rating_json):
                    with open(rating_json) as f:
                        read_json = json.load(f)
                else:
                    evnt = []

            else:
                rating_json = "{}xtraEvent/infos/{}.json".format(pathLoc, evntNm)
                if os.path.exists(rating_json):
                    with open(rating_json) as f:
                        read_json = json.load(f)
                else:
                    evnt = []

            if "Title" in self.type:
                try:
                    if "TMDB" in self.type:
                        title = read_json['title']
                        evnt.append("{}Title : {}{}".format(keyColorA, keyColorB, title))
                    elif "IMDB" in self.type:
                        title = read_json['orjTitle']
                        evnt.append("{}Title : {}{}".format(keyColorA, keyColorB, title))
                except Exception:
                    evnt.append("{}Title : {}{}".format(keyColorA, keyColorB, event.getEventName()))

            if "Rated" in self.type:
                try:
                    rtd = None
                    try:
                        if "release_dates" in read_json:
                            rtd = [read_json["release_dates"]["results"][i]["release_dates"][0]["certification"] for i in range(len(read_json["release_dates"]["results"])) if read_json["release_dates"]["results"][i]["iso_3166_1"] == "US"]
                        elif "content_ratings" in read_json:
                            rtd = [read_json["content_ratings"]["results"][i]["rating"] for i in range(len(read_json["content_ratings"]["results"])) if read_json["content_ratings"]["results"][i]["iso_3166_1"] == "US"]
                            evnt.append("{}Rated : {}{}".format(keyColorA, keyColorB, rtd[0]))
                    except Exception:
                        if rtd is None:
                            parentName = ''
                            prs = ['[aA]b ((\d+))', '[+]((\d+))', 'Od lat: ((\d+))', '(\d+)[+]', '(TP)', '[-](\d+)']
                            for i in prs:
                                prr = re.search(i, fd)
                                if prr:
                                    parentName = prr.group(1)
                                    parentName = parentName.replace('7', '6').replace('10', '12').replace('TP', '0')
                                    evnt.append("{}Rated : {}{}+".format(keyColorA, keyColorB, parentName))
                                    break
                            if parentName == '':
                                try:
                                    rating = event.getParentalData()
                                    if rating:
                                        age = rating.getRating()
                                        evnt.append("{}Rated : {}{}+".format(keyColorA, keyColorB, age))
                                except Exception:
                                    pass
                except Exception:
                    pass

            if "Duration" in self.type:
                try:
                    if "runtime" in str(read_json):
                        hours, mins = divmod(read_json["runtime"], 60)
                        duration = f"{hours:02d}h:{mins:02d}m"
                        evnt.append("{}Duration : {}{}".format(keyColorA, keyColorB, duration))
                    else:
                        drtn = round(event.getDuration() // 60)
                        if drtn > 0:
                            evnt.append("{}Duration : {}{}min".format(keyColorA, keyColorB, drtn))
                        else:
                            prs = re.findall(r' \d+ Min', fd)
                            if prs:
                                drtn = round(prs[0])
                                evnt.append("{}Duration : {}{}min".format(keyColorA, keyColorB, drtn))
                except Exception:
                    pass

            if "Genre" in self.type:
                try:
                    if "genres" in str(read_json):
                        gg = [read_json["genres"][i]["name"] for i in range(len(read_json["genres"]))]
                        genre = str(gg).replace("[", "").replace("]", "").replace("'", "").replace('"', '')
                        evnt.append("{}Genre : {}{}".format(keyColorA, keyColorB, genre))
                    else:
                        genres = event.getGenreDataList()
                        if genres:
                            genre = genres[0]
                            evnt.append("{}Genre : {}{}".format(keyColorA, keyColorB, getGenreStringSub(genre[0], genre[1])))
                except Exception:
                    pass

            if "totalEpisodes" in self.type:
                try:
                    if "number_of_seasons" in str(read_json):
                        te = read_json["number_of_seasons"]
                        evnt.append("{}Total Episodes : {}".format(keyColorA, keyColorB, te))
                except Exception:
                    pass

            if "SE" in self.type:
                try:
                    prs = ['(\d+). Staffel, Folge (\d+)', 'T(\d+) Ep.(\d+)', '"Episodio (\d+)" T(\d+)', '(\d+).* \(odc. (\d+).*\)']
                    for i in prs:
                        seg = re.search(i, fd)
                        if seg:
                            s = seg.group(1).zfill(2)
                            e = seg.group(2).zfill(2)
                            evnt.append("{}SE : {}S{}E{}".format(keyColorA, keyColorB, s, e))
                except Exception:
                    pass

            if "ReleaseDate" in self.type or "Year" in self.type:
                try:
                    if "release_date" in str(read_json):
                        rd = read_json["release_date"]
                        evnt.append("{}ReleaseDate : {}{}".format(keyColorA, keyColorB, rd))
                    elif "last_air_date" in str(read_json):
                        rd = read_json["last_air_date"]
                        evnt.append("{}Last Air Date : {}{}".format(keyColorA, keyColorB, rd))
                except Exception:
                    pass

            if "AirDate" in self.type or "Year" in self.type:
                try:
                    fd_clean = fd.replace('(', '').replace(')', '')
                    fdl = ['\d{4} [A-Z]+', '[A-Z]*,.* \d{4}', '[A-Z]+ \d{4}', '[A-Z][a-z]+\s\d{4}', '\+\d+\s\d{4}']
                    for i in fdl:
                        year = re.findall(i, fd_clean)
                        if year:
                            year = re.sub(r'\(.*?\)|\.|\+\d+', ' ', year[0]).strip()
                            evnt.append("{}AirDate : {}{}".format(keyColorA, keyColorB, year))
                            break
                except Exception:
                    pass

            if "Tagline" in self.type:
                try:
                    if "tagline" in str(read_json):
                        rd = read_json["tagline"]
                        evnt.append(" {}{}".format(keyColorB, rd))
                except Exception:
                    pass

            if "Budget" in self.type:
                try:
                    if "budget" in str(read_json):
                        rd = read_json["budget"]
                        evnt.append("{}Budget : {}{}".format(keyColorA, keyColorB, rd))
                except Exception:
                    pass

            if "Revenue" in self.type:
                try:
                    if "revenue" in str(read_json):
                        rd = read_json["revenue"]
                        evnt.append("{}Revenue : {}{}".format(keyColorA, keyColorB, rd))
                except Exception:
                    pass

            if "Countries" in self.type or "Country" in self.type:
                try:
                    if "production_countries" in str(read_json):
                        rd = read_json["production_countries"][0]["iso_3166_1"]
                        evnt.append("{}Countries : {}{}".format(keyColorA, keyColorB, rd))
                except Exception:
                    pass

            if "Actors" in self.type:
                try:
                    for i in range(3):
                        actr = list(read_json["actors"].keys())[i]
                        evnt.append("{}Actors :{}{}".format(keyColorA, keyColorB, actr))
                except Exception:
                    pass

            if "Director" in self.type:
                try:
                    if "created_by" in str(read_json):
                        rd = read_json["created_by"][0]["name"]
                        evnt.append("{}Creator : {}{}".format(keyColorA, keyColorB, rd))
                    else:
                        idc = read_json["credits"]["crew"]
                        dr = [idc[i]["name"] for i in range(len(idc)) if idc[i]["job"] == "Director"]
                        drc = str(dr).replace("[", "").replace("]", "").replace("'", "").replace('"', '')
                        evnt.append("{}Director : {}{}".format(keyColorA, keyColorB, drc))
                except Exception:
                    pass

            if "Crews" in self.type or "Casts" in self.type:
                try:
                    idc = read_json["credits"]["cast"]
                    cr = [idc[i]["name"] for i in range(3)]
                    crw = str(cr).replace("[", "").replace("]", "").replace("'", "").replace('"', '')
                    evnt.append("{}Casts :{}{}".format(keyColorA, keyColorB, crw))
                except Exception:
                    pass

            if "Description" in self.type:
                try:
                    if "TMDB" in self.type:
                        descr = read_json["overview"]
                        evnt.append("{}Description :{}{}".format(keyColorA, keyColorB, descr))
                    else:
                        evnt.append("{}Description :{}{}".format(keyColorA, keyColorB, fd))
                except Exception:
                    evnt.append("{}Description :{}{}".format(keyColorA, keyColorB, fd))

            if "TMDB" in self.type:
                if "Rating" in self.type:
                    try:
                        TMDBrating = int(10 * float(round(read_json["vote_average"], 1)))
                        TMDBvote = read_json["vote_count"]
                        evnt.append("{}TMDB : {}{}%({})".format(keyColorA, keyColorB, TMDBrating, TMDBvote))
                    except Exception:
                        pass
                elif "RatingSimple" in self.type:
                    try:
                        tmdbRating = int(10 * float(round(read_json["vote_average"], 1)))
                        evnt.append("{}".format(tmdbRating))
                    except Exception:
                        pass
            elif "IMDB" in self.type and "Rating" in self.type:
                try:
                    json_imdb = "{}xtraEvent/imdb/casts/{}/{}_info.json".format(pathLoc, evntNm, evntNm)
                    json_tmdb = "{}xtraEvent/infos/{}.json".format(pathLoc, evntNm)
                    if os.path.exists(json_imdb):
                        with open(json_imdb) as f:
                            read_json_imdb = json.load(f)
                        IMDBrating = read_json_imdb["rating"]
                        IMDBvote = read_json_imdb["ratingVote"]
                        evnt.append("{}IMDB : {}{}({})".format(keyColorA, keyColorB, IMDBrating, IMDBvote))
                    elif os.path.exists(json_tmdb):
                        with open(json_tmdb) as f:
                            read_json_tmdb = json.load(f)
                        IMDBratingg = read_json_tmdb["imdbRating"]
                        IMDBvotee = read_json_tmdb["imdbRatingVote"]
                        evnt.append("{}IMDB : {}{}({})".format(keyColorA, keyColorB, IMDBratingg, IMDBvotee))
                except Exception as err:
                    errorlog(err, __file__)

            elif "IMDB" in self.type and "RatingSimple" in self.type:
                try:
                    json_imdb = "{}xtraEvent/imdb/casts/{}/{}_info.json".format(pathLoc, evntNm, evntNm)
                    json_tmdb = "{}xtraEvent/infos/{}.json".format(pathLoc, evntNm)
                    if os.path.exists(json_imdb):
                        with open(json_imdb) as f:
                            read_json_imdb = json.load(f)
                        IMDBrating = read_json_imdb["rating"]
                        IMDBvote = read_json_imdb["ratingVote"]
                        evnt.append("{}\n{}".format(IMDBrating, IMDBvote))
                    elif os.path.exists(json_tmdb):
                        with open(json_tmdb) as f:
                            read_json_tmdb = json.load(f)
                        IMDBratingg = read_json_tmdb["imdbRating"]
                        IMDBvotee = read_json_tmdb["imdbRatingVote"]
                        evnt.append("{}\n{}".format(IMDBratingg, IMDBvotee))
                except Exception:
                    pass
            else:
                if self.type == "imdbRating":
                    try:
                        json_imdb = "{}xtraEvent/imdb/casts/{}/{}_info.json".format(pathLoc, evntNm, evntNm)
                        json_tmdb = "{}xtraEvent/infos/{}.json".format(pathLoc, evntNm)
                        if os.path.exists(json_imdb):
                            with open(json_imdb) as f:
                                read_json_imdb = json.load(f)
                            IMDBrating = read_json_imdb["rating"]
                            IMDBvote = read_json_imdb["ratingVote"]
                            evnt.append("{}IMDB : {}{}({})".format(keyColorA, keyColorB, IMDBrating, IMDBvote))
                        elif os.path.exists(json_tmdb):
                            with open(json_tmdb) as f:
                                read_json_tmdb = json.load(f)
                            IMDBratingg = read_json_tmdb["imdbRating"]
                            IMDBvotee = read_json_tmdb["imdbRatingVote"]
                            evnt.append("{}IMDB : {}{}({})".format(keyColorA, keyColorB, IMDBratingg, IMDBvotee))
                    except Exception as err:
                        errorlog(err, __file__)
                elif "Rating" in self.type:
                    try:
                        TMDBrating = int(read_json["tmdbRating"]) * 10
                        TMDBvote = read_json["tmdbVote"]
                        evnt.append("{}TMDB : {}{}%({})".format(keyColorA, keyColorB, TMDBrating, TMDBvote))
                    except Exception:
                        pass
                elif "RatingSimple" in self.type:
                    try:
                        tmdbRating = read_json["tmdbRating"]
                        evnt.append("{}".format(tmdbRating))
                    except Exception:
                        pass

            if " " in self.type:
                tc = "\n".join(evnt)
            elif "•" in self.type:
                tc = " • ".join(evnt)
            else:
                tc = "\n".join(evnt)
            return tc
        return ""

    text = property(getText)

    @cached
    def getValue(self):
        event = self.source.event
        if event:
            evnt = event.getEventName()
            evntNm = REGEX.sub('', evnt).strip()
            try:
                if "RatingProgress" in self.type:
                    if "IMDB" in self.type:
                        try:
                            rating_json = "{}xtraEvent/imdb/casts/{}/{}_info.json".format(pathLoc, evntNm, evntNm)
                            if os.path.exists(rating_json):
                                with open(rating_json) as f:
                                    read_json = json.load(f)
                                imdbRatingValue = read_json["rating"]
                                if imdbRatingValue:
                                    return int(10 * (float(imdbRatingValue)))
                                else:
                                    return 0
                            else:
                                rating_json = "{}xtraEvent/infos/{}.json".format(pathLoc, evntNm)
                                if os.path.exists(rating_json):
                                    with open(rating_json) as f:
                                        read_json = json.load(f)
                                    imdbRatingValue = read_json["imdbRating"]
                                    if imdbRatingValue:
                                        return int(10 * (float(imdbRatingValue)))
                                    else:
                                        return 0
                        except Exception:
                            return 0
                    elif "TMDB" in self.type:
                        try:
                            rating_json = "{}xtraEvent/tmdb/infos/{}.json".format(pathLoc, evntNm)
                            if os.path.exists(rating_json):
                                with open(rating_json) as f:
                                    read_json = json.load(f)
                            else:
                                return 0
                            tmdbRatingValue = int(10 * float(round(read_json["vote_average"], 1)))
                            if tmdbRatingValue:
                                return tmdbRatingValue
                            else:
                                return 0
                        except Exception:
                            return 0
            except Exception:
                return 0
        return 0

    value = property(getValue)
    range = 100

    def changed(self, what):
        if what[0] == self.CHANGED_POLL:
            Converter.changed(self, what)