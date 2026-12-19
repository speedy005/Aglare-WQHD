# -*- coding: utf-8 -*-
from __future__ import absolute_import
from datetime import datetime, timezone
import math

try:
    from Components.Converter.Converter import Converter
except Exception:
    class Converter(object):
        CHANGED_POLL = 2
        def __init__(self, type): self.type = type

_MISSING = object()

# Plugin paths confirmed from Foreca1/plugin.py.
PLUGIN_PATH = "/usr/lib/enigma2/python/Plugins/Extensions/Foreca1"
WEATHER_ANIM_PATH = PLUGIN_PATH + "/animated_icons"
WIND_DIRECTION_ANIM_PATH = WEATHER_ANIM_PATH + "/windspeed"
WIND_SPEED_ANIM_PATH = WEATHER_ANIM_PATH + "/wind_speed2"

ALIASES = {
    "temperature": ("temperature","temp","current_temp","currentTemperature","value"),
    "temp": ("temperature","temp","current_temp","currentTemperature","value"),
    "feels_like": ("feels_like","feelslike","feelsLike","apparent_temperature","apparentTemperature"),
    "dewpoint": ("dewpoint","dew_point","dewPoint"),
    "humidity": ("humidity","relative_humidity","relativeHumidity","rh"),
    "wind_speed": ("wind_speed","windSpeed","windspeed","wind"),
    "wind_gust": ("wind_gust","gust","wind_gust_speed","maxwind"),
    "wind_direction": ("wind_direction","windDirection","wind_dir","direction"),
    "pressure": ("pressure","air_pressure","airPressure","barometric_pressure"),
    "precipitation": ("precipitation","precip","rain","rain_amount","precipitation_amount"),
    "rain_probability": ("rain_probability","rainProbability","rainp","probability_of_rain"),
    "snow_probability": ("snow_probability","snowProbability","snowp","probability_of_snow"),
    "snowfall": ("snowfall","snow","snow_amount"),
    "uv_index": ("uv_index","uv","uvi","uvIndex"),
    "aqi": ("aqi","air_quality_index","airQualityIndex"),
    "description": ("description","weather_description","condition","text","summary"),
    "symbol": ("symbol","weather_symbol","icon","weather_icon"),
    "solar_radiation": ("solar_radiation","solarRadiation","solar"),
    "day_length": ("day_length","daylength","dayLength"),
    "min_temp": ("min_temp","minimum_temperature","minimumTemperature","temp_min"),
    "max_temp": ("max_temp","maximum_temperature","maximumTemperature","temp_max"),
    "sunrise": ("sunrise","sun_rise"),
    "sunset": ("sunset","sun_set"),
    "updated": ("updated","updated_time","last_updated","timestamp"),
    "station": ("station","station_name","name"),
    "visibility": ("visibility","visibility_km","vis"),
    "date": ("date","day","forecast_date","forecastDate","valid_date","validDate","datetime","date_time"),
    "time": ("time","datetime","date_time","valid_time","validTime"),
}

MOON_ALIASES = {
    "rise_time": ("rise_time","moonrise","moon_rise","rise"),
    "set_time": ("set_time","moonset","moon_set","set"),
    "phase": ("phase","phase_name","name"),
    "illumination": ("illumination","illuminated","illumination_percent"),
    "distance": ("distance","distance_km","moon_distance"),
    "azimuth": ("azimuth","moon_azimuth"),
    "rise_azimuth": ("rise_azimuth","moonrise_azimuth"),
    "set_azimuth": ("set_azimuth","moonset_azimuth"),
    "transit_time": ("transit_time","moon_transit"),
    "transit_altitude": ("transit_altitude","moon_transit_altitude"),
    "magnitude": ("magnitude","moon_magnitude"),
    "angular_diameter": ("angular_diameter","moon_angular_diameter"),
    "age": ("age","moon_age"),
    "trend": ("trend","phase_trend"),
    "icon_number": ("icon_number","moon_icon","icon"),
    "icon_path": ("icon_path","moon_icon_path"),
}


def _get(obj, path, default=_MISSING):
    if obj is None: return default
    cur = obj
    if not path: return cur
    for part in str(path).split("."):
        if isinstance(cur, dict):
            if part in cur: cur = cur[part]
            else:
                try: cur = cur[int(part)]
                except Exception: return default
        elif isinstance(cur, (list, tuple)):
            try: cur = cur[int(part)]
            except Exception: return default
        else:
            if hasattr(cur, part): cur = getattr(cur, part)
            elif hasattr(cur, "get"):
                try: cur = cur.get(part, default)
                except Exception: return default
            else: return default
    return cur


def _first(obj, names, default=_MISSING):
    for name in names:
        value = _get(obj, name, _MISSING)
        if value is not _MISSING and value is not None: return value
    return default


def _number(value):
    try: return float(value)
    except Exception: return None


def _date(value):
    if isinstance(value, datetime): return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, (int, float)):
        try: return datetime.fromtimestamp(float(value), tz=timezone.utc)
        except Exception: return None
    if isinstance(value, str):
        s = value.strip().replace("Z", "+00:00")
        try:
            d = datetime.fromisoformat(s)
            return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
        except Exception: pass
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%d.%m.%Y", "%d.%m.%Y %H:%M"):
            try: return datetime.strptime(s, fmt).replace(tzinfo=timezone.utc)
            except Exception: pass
    return None


def compass(value):
    n = _number(value)
    if n is None: return str(value) if value is not None else ""
    dirs = ("N","NNE","NE","ENE","E","ESE","SE","SSE","S","SSW","SW","WSW","W","WNW","NW","NNW")
    return dirs[int(((n % 360.0) + 11.25) / 22.5) % 16]


def DtoJD(dt):
    if not isinstance(dt, datetime): raise TypeError("DtoJD expects datetime")
    if dt.tzinfo is None: dt = dt.replace(tzinfo=timezone.utc)
    return dt.timestamp() / 86400.0 + 2440587.5


def _phase_fraction(jd):
    return ((jd - 2451550.25972) / 29.530588853) % 1.0


def JDLunarPhase(jd):
    f = _phase_fraction(jd)
    if f < 0.0625 or f >= 0.9375: return "New Moon"
    if f < 0.1875: return "Waxing Crescent"
    if f < 0.3125: return "First Quarter"
    if f < 0.4375: return "Waxing Gibbous"
    if f < 0.5625: return "Full Moon"
    if f < 0.6875: return "Waning Gibbous"
    if f < 0.8125: return "Last Quarter"
    return "Waning Crescent"


def LunarIllum(jd):
    return (1.0 - math.cos(2.0 * math.pi * _phase_fraction(jd))) * 50.0


def LunarPos(jd):
    # Display-grade lunar distance approximation; plugin/API data wins when present.
    dist = 384400.0 + 25000.0 * math.sin(math.radians((jd - 2451550.25972) / 27.55455 * 360.0))
    return {"distance": dist}


def phase_icon_number(jd):
    return int(round(_phase_fraction(jd) * 100.0)) % 101


class ForecaWeatherConverter(Converter):
    """Generic Foreca converter.

    Syntax: field[:format]
    Examples: current.temperature:C, day0.max_temp:C, day4.rain_probability:%,
              moon.phase, moon.icon_number:integer, day2.wind_direction:compass.
    """
    CHANGED_POLL = 2

    def __init__(self, type):
        self.type = type.strip()
        try: super(ForecaWeatherConverter, self).__init__(type)
        except Exception: pass
        parts = self.type.split(":", 1)
        self.field = parts[0].strip()
        self.fmt = parts[1].strip() if len(parts) > 1 else "text"

    def _source(self):
        source = getattr(self, "source", None)
        if source is None: return None
        # Enigma2 Source objects commonly expose one of these payload attributes.
        for attr in ("raw", "raw_response", "api_response", "raw_data", "data", "weather", "value", "last_response", "current"):
            value = getattr(source, attr, _MISSING)
            if value is not _MISSING and value is not None: return value
        # A Foreca1 Screen exposes forecast arrays directly.  Convert those arrays
        # into day0..day4 records so every skin widget can bind independently.
        if hasattr(source, "f_date") or hasattr(source, "f_symb"):
            def arr(name, i, default=None):
                a = getattr(source, name, None)
                try: return a[i] if a is not None else default
                except Exception: return default
            days = []
            for i in range(5):
                days.append({
                    "date": arr("f_date", i, ""), "time": arr("f_time", i, ""),
                    "symbol": arr("f_symb", i, ""), "temperature": arr("f_cur_temp", i, ""),
                    "feels_like": arr("f_flike_temp", i, ""), "wind_direction": arr("f_wind", i, ""),
                    "wind_speed": arr("f_wind_speed", i, ""), "precipitation": arr("f_precipitation", i, ""),
                    "humidity": arr("f_rel_hum", i, ""), "description": arr("f_day", i, ""),
                })
            return {"daily": days, "current": {
                "temperature": getattr(source, "cur_temp", ""),
                "feels_like": getattr(source, "fl_temp", ""),
                "dewpoint": getattr(source, "dewpoint", ""),
                "humidity": getattr(source, "hum", ""),
                "wind_speed": getattr(source, "wind_speed", ""),
                "wind_gust": getattr(source, "wind_gust", ""),
                "wind_direction": getattr(source, "wind", ""),
                "precipitation": getattr(source, "rain_mm", ""),
                "rain_probability": getattr(source, "rainp", ""),
                "snow_probability": getattr(source, "snowp", ""),
                "pressure": getattr(source, "pressure", ""),
                "uv_index": getattr(source, "uvi", ""),
                "aqi": getattr(source, "aqi", ""),
                "symbol": getattr(source, "pic", ""),
                "description": getattr(source, "town", ""),
                "sunrise": getattr(source, "sunrise", ""),
                "sunset": getattr(source, "sunset", ""),
                "day_length": getattr(source, "daylen", ""),
                "solar_radiation": getattr(source, "solar", ""),
                "updated": getattr(source, "updated", ""),
                "station": getattr(source, "f_town", getattr(source, "town", "")),
            }}
        return source

    def _daily(self, data):
        for key in ("daily", "forecast", "days", "daily_forecast"):
            value = _get(data, key, _MISSING)
            if isinstance(value, (list, tuple)) and value: return value
        for i in range(5):
            if _get(data, "day%d" % i, _MISSING) is not _MISSING:
                return [_get(data, "day%d" % j, {}) for j in range(5)]
        return []

    def _resolve_day(self, data, field):
        try:
            prefix, rest = field.split(".", 1)
            if prefix.startswith("day") and prefix[3:].isdigit():
                idx = int(prefix[3:]); days = self._daily(data)
                return _get(days[idx], rest, _MISSING) if idx < len(days) else _MISSING
        except Exception: pass
        return _MISSING

    def _moon_info(self, when=None):
        dt = when or datetime.now(timezone.utc)
        jd = DtoJD(dt); f = _phase_fraction(jd)
        return {
            "phase": JDLunarPhase(jd),
            "illumination": LunarIllum(jd),
            "distance": LunarPos(jd)["distance"],
            "trend": 1 if f < 0.5 else -1,
            "age": f * 29.530588853,
            "icon_number": phase_icon_number(jd),
        }

    def resolve(self, data):
        if data is None: return ""
        # Direct path first.
        value = _get(data, self.field, _MISSING)
        if value is not _MISSING: return value
        value = self._resolve_day(data, self.field)
        if value is not _MISSING: return value

        if self.field.startswith("current."):
            value = _get(data, self.field[8:], _MISSING)
            if value is not _MISSING: return value

        if self.field.startswith("moon."):
            key = self.field[5:]
            moon = _first(data, ("moon", "moon_data", "moon_info"), _MISSING)
            if moon is not _MISSING:
                value = _first(moon, MOON_ALIASES.get(key, (key,)), _MISSING)
                if value is not _MISSING: return value
            info = self._moon_info()
            if key in info: return info[key]

        names = ALIASES.get(self.field, (self.field,))
        value = _first(data, names, _MISSING)
        if value is not _MISSING: return value
        for container in ("current", "weather", "data"):
            obj = _get(data, container, _MISSING)
            if obj is not _MISSING:
                value = _first(obj, names, _MISSING)
                if value is not _MISSING: return value
        return ""

    def _format(self, value):
        if value is None or value is _MISSING: return ""
        fmt = self.fmt.lower()
        if fmt in ("raw", "text", "string", "description"): return str(value)
        n = _number(value)
        if fmt in ("number", "float"): return "" if n is None else ("%.2f" % n).rstrip("0").rstrip(".")
        if fmt in ("integer", "int"): return "" if n is None else str(int(round(n)))
        if fmt in ("c", "°c"): return "" if n is None else "%.1f °C" % n
        if fmt in ("f", "°f"): return "" if n is None else "%.1f °F" % (n * 9 / 5 + 32)
        if fmt == "k": return "" if n is None else "%.1f K" % (n + 273.15)
        if fmt in ("km/h", "kmh"): return "" if n is None else "%.1f km/h" % n
        if fmt in ("m/s", "ms"): return "" if n is None else "%.1f m/s" % (n / 3.6)
        if fmt == "mph": return "" if n is None else "%.1f mph" % (n / 1.609344)
        if fmt in ("knots", "kt"): return "" if n is None else "%.1f kn" % (n / 1.852)
        if fmt == "beaufort":
            if n is None: return ""
            return str(int(min(12, max(0, round(((n / 3.6) / 0.836) ** (2.0 / 3.0) / 2.0)))) )
        if fmt in ("hpa", "mb"): return "" if n is None else "%.0f hPa" % n
        if fmt == "inhg": return "" if n is None else "%.2f inHg" % (n * 0.0295299831)
        if fmt == "mmhg": return "" if n is None else "%.0f mmHg" % (n * 0.750061683)
        if fmt == "kpa": return "" if n is None else "%.1f kPa" % (n / 10.0)
        if fmt == "mm": return "" if n is None else "%.1f mm" % n
        if fmt == "in": return "" if n is None else "%.2f in" % (n / 25.4)
        if fmt in ("percent", "%"): return "" if n is None else "%.0f%%" % n
        if fmt == "compass": return compass(value)
        if fmt in ("time", "localtime"):
            d = _date(value); return d.strftime("%H:%M") if d else str(value)
        if fmt == "date":
            d = _date(value); return d.strftime("%d.%m.%Y") if d else str(value)
        if fmt in ("weekday", "dayname"):
            d = _date(value); return d.strftime("%A") if d else str(value)
        if fmt in ("weekday_short", "day_short"):
            d = _date(value); return d.strftime("%a") if d else str(value)
        if fmt in ("date_short", "shortdate"):
            d = _date(value); return d.strftime("%d.%m.") if d else str(value)
        if fmt in ("datetime", "date_time"):
            d = _date(value); return d.strftime("%d.%m.%Y %H:%M") if d else str(value)
        return str(value)

    @property
    def text(self): return self._format(self.resolve(self._source()))
    @property
    def value(self):
        value = self.resolve(self._source())
        try: return float(value)
        except Exception: return 0.0
    @property
    def boolean(self): return bool(self.resolve(self._source()))

WeatherConverter = ForecaWeatherConverter
