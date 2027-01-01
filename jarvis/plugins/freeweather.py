"""Weather without an API key: Open-Meteo (forecast) + ip-api (city when none is given).

A stand-in for the AMap weather tool (jarvis/plugins/amap.py) on a PC that has no AMap Web-service key.
When an AMap key IS configured its get_weather is registered first, so this one is simply ignored.
"""
import json
import time
import urllib.parse
import urllib.request
from datetime import datetime

_cache = {}

# WMO weather codes -> Chinese description
WMO = {0: "晴", 1: "晴间多云", 2: "多云", 3: "阴", 45: "雾", 48: "雾凇",
       51: "毛毛雨", 53: "毛毛雨", 55: "毛毛雨", 56: "冻毛毛雨", 57: "冻毛毛雨",
       61: "小雨", 63: "中雨", 65: "大雨", 66: "冻雨", 67: "冻雨",
       71: "小雪", 73: "中雪", 75: "大雪", 77: "雪粒",
       80: "阵雨", 81: "阵雨", 82: "强阵雨", 85: "阵雪", 86: "强阵雪",
       95: "雷阵雨", 96: "雷阵雨伴冰雹", 99: "强雷阵雨伴冰雹"}
DIRS = ["北", "东北", "东", "东南", "南", "西南", "西", "西北"]


def _get(url, timeout=12):
    req = urllib.request.Request(url, headers={"User-Agent": "Jarvis/2.0.4 (+freeweather)"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def _place(city):
    if not city:
        ip = _get("http://ip-api.com/json/?lang=zh-CN")
        if ip.get("status") == "success" and ip.get("lat") is not None:
            return {"name": ip.get("city") or ip.get("regionName") or "", "lat": ip["lat"], "lon": ip["lon"]}
        raise RuntimeError("could not locate the city from the IP address")
    g = _get("https://geocoding-api.open-meteo.com/v1/search?" + urllib.parse.urlencode(
        {"name": city, "count": 1, "language": "zh", "format": "json"}))
    if not g.get("results"):
        raise RuntimeError(f"could not find the city {city}")
    r = g["results"][0]
    return {"name": r.get("name") or city, "lat": r["latitude"], "lon": r["longitude"]}


def weather(city=""):
    p = _place(city)
    hit = _cache.get(p["name"])
    if hit and time.time() - hit[0] < 600:
        return hit[1]
    url = "https://api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode({
        "latitude": p["lat"], "longitude": p["lon"],
        "current": "temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m,wind_direction_10m",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min",
        "timezone": "auto", "forecast_days": 4, "wind_speed_unit": "ms"})
    d = _get(url)
    cur = d["current"]
    days = []
    for i, day in enumerate(d["daily"]["time"][:4]):
        wd = datetime.strptime(day, "%Y-%m-%d").weekday()
        days.append({"date": day, "week": str((wd + 1) % 7),
                     "day": WMO.get(d["daily"]["weather_code"][i], ""),
                     "high": f'{d["daily"]["temperature_2m_max"][i]:.0f}',
                     "low": f'{d["daily"]["temperature_2m_min"][i]:.0f}'})
    wk = cur.get("wind_speed_10m") or 0
    deg = cur.get("wind_direction_10m") or 0
    out = {"ok": True, "city": p["name"], "now": WMO.get(cur.get("weather_code"), ""),
           "temp": f'{cur["temperature_2m"]:.0f}', "feels_like": f'{cur.get("apparent_temperature", cur["temperature_2m"]):.0f}',
           "humidity": f'{cur.get("relative_humidity_2m", "")}',
           "wind": f'{DIRS[int(((deg + 22.5) % 360) // 45)]}风 {wk:.0f} m/s',
           "days": days, "source": "Open-Meteo"}
    _cache[p["name"]] = (time.time(), out)
    return out


def tools():
    return [{"type": "function", "function": {
        "name": "get_weather",
        "description": "Weather now and the next 3 days. Without a city: the user's own city.",
        "parameters": {"type": "object", "properties": {"city": {"type": "string"}}}}}]


def provide():
    return [(t, lambda **a: weather(a.get("city", ""))) for t in tools()], \
        " For weather use get_weather."
