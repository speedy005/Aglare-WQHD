# -*- coding: utf-8 -*-
# by digiteng...04.2024
from __future__ import absolute_import
from Components.Converter.Converter import Converter
from Components.Element import cached
from Components.config import config
import re
import os
import json
from enigma import iPlayableService
# from Components.Converter.Poll import Poll
from Tools.xtraTool import REGEX, pathLoc
pathLoc = config.plugins.xtrvnt.loc.value
import datetime

class xtraInfo2(Converter):
	def __init__(self, type):
		Converter.__init__(self, type)
		# Poll.__init__(self)
		self.type = type
		# self.poll_interval = 1000
		# self.poll_enabled = True

	@cached
	def getText(self):
		event = self.source.event
		if event:
			evnt = event.getEventName()
			evntNm = REGEX.sub('', evnt).strip()
			rating_json = "{}xtraEvent/infos/{}.json".format(pathLoc, evntNm)
			fd = "{}{}{}".format(event.getEventName(), event.getShortDescription(), event.getExtendedDescription())
			evnt = []
			if config.plugins.xtrvnt.xtraInfoSource.value == "TMDB":
				rating_json = "{}xtraEvent/infos/{}.json".format(pathLoc, evntNm)
				if os.path.exists(rating_json):
					with open(rating_json) as f:
						read_json = json.load(f)
				else:
					return
				if str(self.type).startswith("\c"):
					keyColor = self.type.split(",")[0]
					keyColorB = self.type.split(",")[1]
				else:
					keyColor = "\c00??????"
					keyColorB = "\c00??????"
				try:
					if "\n" in self.type:
						if "Title" in self.type:
							try:
								titl = read_json["title"]
								evnt.append(titl)
							except:
								pass
						if "Description" in self.type:
							try:
								if "desc" in str(read_json):
									descr = read_json["desc"]
									evnt.append("{}Description :{}".format(keyColor, keyColorB))
									evnt.append(descr)
								else:
									evnt.append("{}Description :{}".format(keyColor, keyColorB))
									evnt.append(fd)
							except:
								pass
						if "Actors" in self.type:
							try:
								evnt.append("{}Actors :{}".format(keyColor, keyColorB))
								for i in range(len(read_json["actors"].keys())):
									actr = list(read_json["actors"].keys())[i]
									evnt.append("{}".format(actr))
							except:
								pass
						if "Crews" in self.type:
							try:
								evnt.append("{}Crews :{}".format(keyColor, keyColorB))
								for i in range(len(read_json["crews"].keys())):
									actr = list(read_json["crews"].keys())[i]
									evnt.append("{}".format(actr))
							except:
								pass
						if "Genre" in self.type:
							try:
								evnt.append("{}Genre :{}".format(keyColor, keyColorB))
								actr = read_json["genre"]
								evnt.append("{}".format(actr))
							except:
								pass
						tc = "\n".join(evnt)
						return tc
				except Exception as err:
					from Tools.xtraTool import errorlog
					errorlog(err, __file__)
				try:
					if "Compact" in self.type:
						try:
							# evnt.append("{}Genre :{}".format(keyColor, keyColorB))
							gnr = read_json["genre"]
							evnt.append("{}".format(gnr))
						except: pass
						try:
							# evnt.append("{}Duration :{}".format(keyColor, keyColorB))
							dr = read_json["duration"]
							evnt.append("{}min".format(dr))
						except: pass
						try:
							# evnt.append("{}Rated :{}".format(keyColor, keyColorB))
							rt = read_json["rated"]
							evnt.append("{}".format(rt))
						except: pass
						try:
							# evnt.append("{}rYear :{}".format(keyColor, keyColorB))
							rd = read_json["release_date"]
							evnt.append("{}".format(rd.split("-")[0]))
						except:
							try:
								ad = read_json["AirDate"]
								evnt.append("{}".format(ad.split("-")[0]))
							except: pass
						try:
							# evnt.append("{}rYear :{}".format(keyColor, keyColorB))
							cou = read_json["countries"]
							evnt.append("{}".format(cou))
						except: pass
						tc = " \c00d6fd91● \c00eeeeee".join(evnt)
						return tc
				except Exception as err:
					from Tools.xtraTool import errorlog
					errorlog(err, __file__)

			elif config.plugins.xtrvnt.xtraInfoSource.value == "IMDB":
				rating_json = "{}xtraEvent/imdb/{}/{}_info.json".format(pathLoc, evntNm, evntNm)
				if os.path.exists(rating_json):
					with open(rating_json) as f:
						read_json = json.load(f)
				else:
					return
				if str(self.type).startswith("\c"):
					keyColor = self.type.split(",")[0]
					keyColorB = self.type.split(",")[1]
				else:
					keyColor = "\c00??????"
					keyColorB = "\c00??????"
				if "Title" in self.type:
					try:
						evnt.append("{}Title : {}{}".format(keyColor, keyColorB, read_json["primaryTitle"]))
					except:pass
				if "Description" in self.type:
					try:
						evnt.append("{}Description :{}{}".format(keyColor, keyColorB, read_json["plot"]))
					except:pass
				if "Director" in self.type:
					try:
						d=[]
						drjs=read_json["directors"]
						[d.append(drjs[i]["displayName"]) for i in range(len(drjs))]
						evnt.append("{}Directors : {}{}".format(keyColor, keyColorB, ", ".join(d)))
					except:pass
				if "Writers" in self.type:
					try:
						w=[]
						wjs=read_json["writers"]
						[w.append(wjs[i]["displayName"]) for i in range(len(wjs))]
						evnt.append("{}Writers : {}{}".format(keyColor, keyColorB, ", ".join(w)))
					except:pass
				if "Actors" in self.type:
					try:
						a=[]
						ajs=read_json["stars"]
						[a.append(ajs[i]["displayName"]) for i in range(len(ajs))]
						evnt.append("{}Actors : {}{}".format(keyColor, keyColorB, ", ".join(a)))
					except:pass
				if "Genre" in self.type:
					try:
						evnt.append(f"{str(read_json["genres"]).replace("[", "").replace("]", "").replace("'", "").replace('"', '')}")
					except:pass
				if "Duration" in self.type:
					try:
						evnt.append(f"{datetime.timedelta(seconds=read_json["runtimeSeconds"])}")
					except:pass
				if "Rated" in self.type or "Rating" in self.type:
					try:
						evnt.append(f"{read_json["rating"]["aggregateRating"]}({read_json["rating"]["voteCount"]})")
					except:pass
				if "releaseYear" in self.type or "Year" in self.type:
					try:
						if "endYear" in read_json:
							evnt.append(f"{read_json["startYear"]}-{read_json["endYear"]}")
						else:
							evnt.append(f"{read_json["startYear"]}")
					except:pass
				if "type" in self.type:
					try:
						evnt.append(f"{read_json["type"]}")
					except:pass
				if " " in self.type:
					tc = "\n".join(evnt)
				elif "•" in self.type:
					tc = " • ".join(evnt)
				else:
					tc = " ".join(evnt)
				return tc
		else:
			return
	text = property(getText)
	
	# def changed(self, what):
		# if what[0] == self.CHANGED_POLL:
			# Converter.changed(self, what)