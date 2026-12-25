"""Generate Linyuan & Xiaogang Air Quality + Weather (Temp/Humidity) HTML Dashboards for GitHub Pages."""
import html as htmlmod
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import datetime, timedelta, timezone

import news_ui
import rss_pipeline

TZ = timezone(timedelta(hours=8))
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(BASE_DIR, "dist")
OM_CACHE_FILE = os.path.join(BASE_DIR, "openmeteo_cache.json")
MOENV_HIST_FILE = os.path.join(BASE_DIR, "moenv_history.json")

# Coordinates are official public MOENV monitoring station coordinates (or CWA township center where no station exists).
DISTRICTS = [
    {
        "id": "linyuan",
        "filename": "index.html",
        "title": "高雄市林園區",
        "cwa_town": "林園區",
        "cwa_dataset": "F-D0047-065",
        "moenv_station": "林園",
        "moenv_note": "",
        "station_badge": "林園",
        "coord_label": "環境部官方「林園」測站公開座標",
        "lat": 22.4795,
        "lon": 120.41175,
    },
    {
        "id": "xiaogang",
        "filename": "xiaogang.html",
        "title": "高雄市小港區",
        "cwa_town": "小港區",
        "cwa_dataset": "F-D0047-065",
        "moenv_station": "小港",
        "moenv_note": "",
        "station_badge": "小港",
        "coord_label": "環境部官方「小港」測站公開座標",
        "lat": 22.565832,
        "lon": 120.33774,
    },
    {
        "id": "qianzhen",
        "filename": "qianzhen.html",
        "title": "高雄市前鎮區",
        "cwa_town": "前鎮區",
        "cwa_dataset": "F-D0047-065",
        "moenv_station": "前鎮",
        "moenv_note": "",
        "station_badge": "前鎮",
        "coord_label": "環境部官方「前鎮」測站公開座標",
        "lat": 22.605386,
        "lon": 120.307564,
    },
    {
        "id": "fengshan",
        "filename": "fengshan.html",
        "title": "高雄市鳳山區",
        "cwa_town": "鳳山區",
        "cwa_dataset": "F-D0047-065",
        "moenv_station": "鳳山",
        "moenv_note": "（鳳山站屬交通測站，設在路邊，數值會受車流影響）",
        "station_badge": "鳳山（交通測站）",
        "coord_label": "環境部官方「鳳山」測站公開座標",
        "lat": 22.627392,
        "lon": 120.358083,
    },
    {
        # No MOENV station in 鳥松. 鳳山 is slightly closer (3.7 km vs 4.6 km) but is a roadside
        # traffic station, so the general station 仁武 is used as the reference instead.
        "id": "niaosong",
        "filename": "niaosong.html",
        "title": "高雄市鳥松區",
        "cwa_town": "鳥松區",
        "cwa_dataset": "F-D0047-065",
        "moenv_station": "仁武",
        "moenv_note": "（無鳥松站，採鄰近仁武一般測站參考）",
        "station_badge": "仁武（代用）",
        "coord_label": "高雄市鳥松區公開座標",
        "lat": 22.659919,
        "lon": 120.364579,
    },
    {
        "id": "daliao",
        "filename": "daliao.html",
        "title": "高雄市大寮區",
        "cwa_town": "大寮區",
        "cwa_dataset": "F-D0047-065",
        "moenv_station": "大寮",
        "moenv_note": "",
        "station_badge": "大寮",
        "coord_label": "環境部官方「大寮」測站公開座標",
        "lat": 22.564137,
        "lon": 120.42531,
    },
    {
        "id": "donggang",
        "filename": "donggang.html",
        "title": "屏東縣東港鎮",
        "cwa_town": "東港鎮",
        "cwa_dataset": "F-D0047-033",
        "moenv_station": "林園",
        "moenv_note": "（無東港站，採鄰近林園站參考）",
        "station_badge": "林園（代用）",
        "coord_label": "屏東縣東港鎮公開座標",
        "lat": 22.468431,
        "lon": 120.446219,
    },
]


def get_env(name):
    val = os.environ.get(name)
    if val:
        return val.strip()
    if sys.platform == "win32":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
                return str(winreg.QueryValueEx(k, name)[0]).strip()
        except FileNotFoundError:
            return None
    return None


def fetch_json(url, retries=3):
    last_err = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=45) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
            last_err = e
            if attempt < retries - 1:
                time.sleep(1.5 * (attempt + 1))
    raise last_err


def fetch_moenv_all():
    key = get_env("MOENV_API_KEY")
    if not key:
        raise RuntimeError("MOENV_API_KEY 未設定")
    params = urllib.parse.urlencode({"api_key": key, "format": "json", "limit": "200"})
    data = fetch_json(f"https://data.moenv.gov.tw/api/v2/aqx_p_432?{params}")
    recs = data if isinstance(data, list) else data.get("records", [])
    return {r.get("sitename"): r for r in recs if r.get("sitename")}


def update_moenv_history(moenv_all, now_dt):
    """Maintain 48h rolling MOENV station snapshots for yesterday-same-hour comparison."""
    hist = {}
    if os.path.exists(MOENV_HIST_FILE):
        try:
            with open(MOENV_HIST_FILE, "r", encoding="utf-8") as f:
                hist = json.load(f)
        except Exception:
            hist = {}

    cutoff_ts = (now_dt - timedelta(hours=48)).timestamp()
    cur_ts = now_dt.timestamp()
    for st, rec in (moenv_all or {}).items():
        if st not in {d["moenv_station"] for d in DISTRICTS}:
            continue
        snaps = [s for s in hist.get(st, []) if s.get("ts", 0) >= cutoff_ts]
        # Avoid duplicate entries within 45 mins
        if not snaps or abs(cur_ts - snaps[-1].get("ts", 0)) >= 2700:
            try:
                aqi_v = float(rec.get("aqi"))
            except (TypeError, ValueError):
                aqi_v = None
            try:
                pm25_v = float(rec.get("pm2.5"))
            except (TypeError, ValueError):
                pm25_v = None
            try:
                wind_v = float(rec.get("wind_speed"))
            except (TypeError, ValueError):
                wind_v = None
            snaps.append({"ts": cur_ts, "pub": rec.get("publishtime", ""), "aqi": aqi_v, "pm25": pm25_v, "wind": wind_v})
        hist[st] = snaps

    try:
        with open(MOENV_HIST_FILE, "w", encoding="utf-8") as f:
            json.dump(hist, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"WARN: failed to save moenv_history.json: {e}", file=sys.stderr)
    return hist


def find_yday_moenv(hist, station, now_dt):
    """Find snapshot closest to 24h ago (within 22h..26h window)."""
    target_ts = (now_dt - timedelta(hours=24)).timestamp()
    best = None
    best_dist = 999999
    for s in hist.get(station, []):
        dist = abs(s.get("ts", 0) - target_ts)
        if dist <= 2 * 3600 and dist < best_dist:
            best = s
            best_dist = dist
    return best


def fetch_cwa_72h(town_name, dataset_id="F-D0047-065"):
    key = get_env("CWA_API_KEY")
    if not key:
        raise RuntimeError("CWA_API_KEY 未設定")
    params = urllib.parse.urlencode({"Authorization": key, "LocationName": town_name, "format": "JSON"})
    data = fetch_json(f"https://opendata.cwa.gov.tw/api/v1/rest/datastore/{dataset_id}?{params}")
    locs = data["records"]["Locations"][0]["Location"]
    if not locs:
        raise RuntimeError(f"CWA 查無 {town_name} 資料")
    loc = locs[0]
    elems = {we["ElementName"]: we["Time"] for we in loc["WeatherElement"]}
    daily = defaultdict(lambda: {"t": [], "rh": [], "hours": set()})
    for item in elems.get("溫度", []):
        d = item["DataTime"][:10]
        daily[d]["t"].append(float(item["ElementValue"][0]["Temperature"]))
        daily[d]["hours"].add(int(item["DataTime"][11:13]))
    for item in elems.get("相對濕度", []):
        d = item["DataTime"][:10]
        daily[d]["rh"].append(float(item["ElementValue"][0]["RelativeHumidity"]))
    out = []
    today_str = datetime.now(TZ).date().isoformat()
    today_wx = ""
    for item in elems.get("天氣現象", []):
        if item.get("StartTime", "").startswith(today_str):
            today_wx = item["ElementValue"][0].get("Weather", "")
            break
    if not today_wx and elems.get("天氣現象"):
        today_wx = elems["天氣現象"][0]["ElementValue"][0].get("Weather", "")
    today_pops = []
    for item in elems.get("3小時降雨機率", []):
        if item.get("StartTime", "").startswith(today_str):
            try:
                today_pops.append(float(item["ElementValue"][0]["ProbabilityOfPrecipitation"]))
            except (TypeError, ValueError, KeyError, IndexError):
                pass
    if not today_pops and elems.get("3小時降雨機率"):
        try:
            today_pops.append(float(elems["3小時降雨機率"][0]["ElementValue"][0]["ProbabilityOfPrecipitation"]))
        except (TypeError, ValueError, KeyError, IndexError):
            pass
    today_pop = int(round(max(today_pops))) if today_pops else None
    for d in sorted(daily.keys()):
        ts, rhs, hrs = daily[d]["t"], daily[d]["rh"], daily[d]["hours"]
        # The forecast starts at the current hour, so today (and the last day) only cover part of
        # the day. A partial-day mean is biased (e.g. afternoon-only is several degrees too warm),
        # so only days covering roughly 00:00-23:00 are used.
        if not hrs or min(hrs) > 1 or max(hrs) < 21:
            continue
        out.append({
            "date": d,
            "t_avg": round(sum(ts) / len(ts), 1) if ts else None,
            "t_min": round(min(ts), 1) if ts else None,
            "t_max": round(max(ts), 1) if ts else None,
            "rh_avg": round(sum(rhs) / len(rhs), 1) if rhs else None,
        })
    return out, (today_wx or "多雲"), today_pop


def fetch_weather_daily(lat, lon, start_date, end_date):
    url = (
        f"https://archive-api.open-meteo.com/v1/archive"
        f"?latitude={lat}&longitude={lon}"
        f"&start_date={start_date}&end_date={end_date}"
        f"&daily=temperature_2m_mean,temperature_2m_max,temperature_2m_min,relative_humidity_2m_mean,precipitation_sum"
        f"&timezone=Asia%2FTaipei"
    )
    d = fetch_json(url)["daily"]
    out = {}
    for i, dt in enumerate(d["time"]):
        out[dt] = {
            "t_mean": d["temperature_2m_mean"][i],
            "t_max": d["temperature_2m_max"][i],
            "t_min": d["temperature_2m_min"][i],
            "rh_mean": d["relative_humidity_2m_mean"][i],
            "rain": d["precipitation_sum"][i] or 0.0,
        }
    return out


def fetch_forecast_daily(lat, lon):
    """Open-Meteo forecast daily means (past 7 days + next 4 days), full 24h per day.

    Used for "today vs yesterday" so both sides come from the same source and cover a whole day,
    and to fill the few most recent days the archive API has not published yet.
    """
    url = (
        f"https://api.open-meteo.com/v1/forecast"
        f"?latitude={lat}&longitude={lon}"
        f"&daily=temperature_2m_mean,temperature_2m_max,temperature_2m_min,relative_humidity_2m_mean"
        f"&past_days=7&forecast_days=4"
        f"&timezone=Asia%2FTaipei"
    )
    d = fetch_json(url)["daily"]
    out = {}
    for i, dt in enumerate(d["time"]):
        out[dt] = {
            "t_mean": d["temperature_2m_mean"][i],
            "t_max": d["temperature_2m_max"][i],
            "t_min": d["temperature_2m_min"][i],
            "rh_mean": d["relative_humidity_2m_mean"][i],
        }
    return out


def fetch_aq_daily(lat, lon, start_date, end_date):
    url = (
        f"https://air-quality-api.open-meteo.com/v1/air-quality"
        f"?latitude={lat}&longitude={lon}"
        f"&start_date={start_date}&end_date={end_date}"
        f"&hourly=pm2_5,pm10,us_aqi,ozone"
        f"&timezone=Asia%2FTaipei"
    )
    h = fetch_json(url)["hourly"]
    agg = defaultdict(lambda: {"pm25": [], "pm10": [], "aqi": [], "o3": []})
    for t, p25, p10, aqi, o3 in zip(h["time"], h["pm2_5"], h["pm10"], h["us_aqi"], h["ozone"]):
        dt = t[:10]
        if p25 is not None: agg[dt]["pm25"].append(p25)
        if p10 is not None: agg[dt]["pm10"].append(p10)
        if aqi is not None: agg[dt]["aqi"].append(aqi)
        if o3 is not None: agg[dt]["o3"].append(o3)
    out = {}
    for dt, v in agg.items():
        out[dt] = {
            "pm25": round(sum(v["pm25"]) / len(v["pm25"]), 1) if v["pm25"] else None,
            "pm10": round(sum(v["pm10"]) / len(v["pm10"]), 1) if v["pm10"] else None,
            "aqi": round(sum(v["aqi"]) / len(v["aqi"]), 1) if v["aqi"] else None,
            "o3_max": round(max(v["o3"]), 1) if v["o3"] else None,
        }
    return out


def load_om_cache():
    try:
        with open(OM_CACHE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def cached_daily(cache, key, fetch, cfg, start_date, end_date, today):
    """Two years of daily history without refetching it every run (Open-Meteo has a daily quota).

    Days older than 10 days no longer change, so they come from the cache; only the rest is fetched.
    Returns (data, error); on an error the cached days are still used.
    """
    settled = (today - timedelta(days=10)).isoformat()
    slot = f"{key}:{cfg['lat']},{cfg['lon']}"
    entry = cache.get(slot) or {}
    known = entry.get("days", {}) if entry.get("start") == start_date else {}
    begin = min((datetime.fromisoformat(max(known)).date() + timedelta(days=1)).isoformat(), settled) if known else start_date
    try:
        fresh = fetch(cfg["lat"], cfg["lon"], begin, end_date)
    except Exception as e:
        return dict(known), e
    merged = {**known, **fresh}
    cache[slot] = {"start": start_date, "days": {
        d: v for d, v in merged.items() if d < settled and any(x is not None for x in v.values())}}
    return merged, None


def avg(vals):
    v = [x for x in vals if x is not None]
    return round(sum(v) / len(v), 1) if v else None


def delta_pill(diff, unit, invert_good=False, label_prefix="昨日"):
    if diff is None:
        return '<span class="pill pill-neutral">無昨日對比</span>'
    if abs(diff) < 0.05:
        return f'<span class="pill pill-neutral">持平（較{label_prefix}）</span>'
    is_up = diff > 0
    arrow = "▲" if is_up else "▼"
    if invert_good:
        cls = "pill-warn" if is_up else "pill-good"
    else:
        cls = "pill-info"
    return f'<span class="pill {cls}">{arrow} {diff:+.1f}{unit}（較{label_prefix}）</span>'


def weather_svg(wx_text):
    """High-resolution inline SVG icon for weather condition."""
    wx = wx_text or "多雲"
    if "雷" in wx:
        return '''<svg class="hi-icon" viewBox="0 0 64 64" xmlns="http://www.w3.org/2000/svg">
  <defs><linearGradient id="cg" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#94a3b8"/><stop offset="100%" stop-color="#475569"/></linearGradient></defs>
  <path d="M18 42h28a10 10 0 0 0 2-19.8A14 14 0 0 0 21 18a11 11 0 0 0-3 24z" fill="url(#cg)"/>
  <polygon points="33,38 26,50 32,50 29,60 40,46 34,46" fill="#facc15"/>
</svg>'''
    if "雨" in wx:
        return '''<svg class="hi-icon" viewBox="0 0 64 64" xmlns="http://www.w3.org/2000/svg">
  <defs><linearGradient id="cg2" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#cbd5e1"/><stop offset="100%" stop-color="#64748b"/></linearGradient></defs>
  <path d="M18 38h28a10 10 0 0 0 2-19.8A14 14 0 0 0 21 14a11 11 0 0 0-3 24z" fill="url(#cg2)"/>
  <path d="M23 43l-3 9M33 43l-3 9M43 43l-3 9" stroke="#3b82f6" stroke-width="3" stroke-linecap="round"/>
</svg>'''
    if "晴" in wx and ("雲" in wx or "陰" in wx):
        return '''<svg class="hi-icon" viewBox="0 0 64 64" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <radialGradient id="sg" cx="50%" cy="50%" r="50%"><stop offset="0%" stop-color="#fde047"/><stop offset="100%" stop-color="#f97316"/></radialGradient>
    <linearGradient id="cg3" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#ffffff"/><stop offset="100%" stop-color="#cbd5e1"/></linearGradient>
  </defs>
  <circle cx="24" cy="24" r="11" fill="url(#sg)"/>
  <g stroke="#f59e0b" stroke-width="2.4" stroke-linecap="round">
    <line x1="24" y1="6" x2="24" y2="10"/><line x1="11" y1="11" x2="14" y2="14"/>
    <line x1="6" y1="24" x2="10" y2="24"/><line x1="37" y1="11" x2="34" y2="14"/>
  </g>
  <path d="M22 48h26a9 9 0 0 0 1.8-17.8A12.5 12.5 0 0 0 25 27a9.5 9.5 0 0 0-3 21z" fill="url(#cg3)" stroke="#94a3b8" stroke-width="1"/>
</svg>'''
    if "晴" in wx:
        return '''<svg class="hi-icon" viewBox="0 0 64 64" xmlns="http://www.w3.org/2000/svg">
  <defs><radialGradient id="sun" cx="50%" cy="50%" r="50%"><stop offset="0%" stop-color="#fef08a"/><stop offset="65%" stop-color="#facc15"/><stop offset="100%" stop-color="#ea580c"/></radialGradient></defs>
  <circle cx="32" cy="32" r="15" fill="url(#sun)"/>
  <g stroke="#f59e0b" stroke-width="3" stroke-linecap="round">
    <line x1="32" y1="6" x2="32" y2="12"/><line x1="32" y1="52" x2="32" y2="58"/>
    <line x1="6" y1="32" x2="12" y2="32"/><line x1="52" y1="32" x2="58" y2="32"/>
    <line x1="13.6" y1="13.6" x2="17.8" y2="17.8"/><line x1="46.2" y1="46.2" x2="50.4" y2="50.4"/>
    <line x1="50.4" y1="13.6" x2="46.2" y2="17.8"/><line x1="17.8" y1="46.2" x2="13.6" y2="50.4"/>
  </g>
</svg>'''
    return '''<svg class="hi-icon" viewBox="0 0 64 64" xmlns="http://www.w3.org/2000/svg">
  <defs><linearGradient id="cloud" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#f1f5f9"/><stop offset="100%" stop-color="#94a3b8"/></linearGradient></defs>
  <path d="M16 46h32a11 11 0 0 0 2.2-21.8A15 15 0 0 0 20 20a12 12 0 0 0-4 26z" fill="url(#cloud)" stroke="#94a3b8" stroke-width="1.2"/>
</svg>'''


def wind_info_html(deg_str, speed_str):
    """Render wind direction compass arrow + Chinese direction + speed."""
    try:
        deg = float(deg_str)
        dirs = ["北", "北北東", "東北", "東北東", "東", "東南東", "東南", "南南東",
                "南", "南南西", "西南", "西南西", "西", "西北西", "西北", "北北西"]
        idx = int((deg + 11.25) // 22.5) % 16
        d_txt = f"{dirs[idx]}風（從{dirs[idx]}吹來，{deg:.0f}°）"
        flow_deg = (deg + 180) % 360
        arrow = (
            f'<svg style="width:14px;height:14px;display:inline-block;vertical-align:-2px;margin-right:3px;'
            f'transform:rotate({flow_deg:.0f}deg);" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">'
            f'<path d="M12 2L17 19L12 15L7 19Z" fill="currentColor"/></svg>'
        )
        return f"{arrow}{d_txt} ｜ 風速 {speed_str} m/s"
    except (TypeError, ValueError):
        return f"風速 {speed_str} m/s"


def aqi_color_style(val, kind="aqi"):
    """Return (css_color, level_label, bar_pct) based on Taiwan AQI or PM2.5 thresholds."""
    try:
        v = float(val)
    except (TypeError, ValueError):
        return "var(--text)", "", 0
    if kind == "aqi":
        if v <= 50:
            c, lbl = "#16a34a", "良好"
        elif v <= 100:
            c, lbl = "#ca8a04", "普通"
        elif v <= 150:
            c, lbl = "#ea580c", "敏感族群不健康"
        elif v <= 200:
            c, lbl = "#dc2626", "對所有族群不健康"
        else:
            c, lbl = "#9333ea", "非常不健康"
        pct = max(0, min(100, (v / 250.0) * 100))
        return c, lbl, pct
    else:  # pm25 (ug/m3)
        if v <= 15.4:
            c, lbl = "#16a34a", "良好"
        elif v <= 35.4:
            c, lbl = "#ca8a04", "普通"
        elif v <= 54.4:
            c, lbl = "#ea580c", "敏感族群不健康"
        elif v <= 150.4:
            c, lbl = "#dc2626", "對所有族群不健康"
        else:
            c, lbl = "#9333ea", "非常不健康"
        pct = max(0, min(100, (v / 100.0) * 100))
        return c, lbl, pct


def droplet_svg():
    """High-resolution inline SVG large water droplet."""
    return '''<svg class="hi-icon" viewBox="0 0 64 64" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <linearGradient id="dropG" x1="20%" y1="10%" x2="80%" y2="95%">
      <stop offset="0%" stop-color="#7dd3fc"/>
      <stop offset="55%" stop-color="#3b82f6"/>
      <stop offset="100%" stop-color="#1d4ed8"/>
    </linearGradient>
  </defs>
  <path d="M32 7C32 7 13 28.5 13 40.5A19 19 0 0 0 51 40.5C51 28.5 32 7 32 7Z" fill="url(#dropG)"/>
  <path d="M23 36c0 5.5 3.2 10 7.5 11.5" fill="none" stroke="rgba(255,255,255,0.65)" stroke-width="3" stroke-linecap="round"/>
</svg>'''


def humidity_zone_bar(rh):
    if rh is None:
        return ""
    if rh < 50:
        zone, zcls = "乾燥", "zone-dry"
    elif rh <= 70:
        zone, zcls = "舒適", "zone-comfy"
    else:
        zone, zcls = "潮濕", "zone-humid"
    pct = max(0, min(100, rh))
    return (
        f'<div class="rh-zone-badge {zcls}">{zone}（{rh:.0f}%）</div>'
        f'<div class="rh-bar-wrap">'
        f'<div class="rh-bar">'
        f'<span class="seg-dry" title="乾燥 &lt;50%"></span>'
        f'<span class="seg-comfy" title="舒適 50–70%"></span>'
        f'<span class="seg-humid" title="潮濕 &gt;70%"></span>'
        f'<i class="rh-marker" style="left:{pct:.0f}%"></i>'
        f'</div>'
        f'<div class="rh-labels"><span>乾燥</span><span>舒適</span><span>潮濕</span></div>'
        f'</div>'
    )


def svg_chart(labels, obs_cur, hist_prev, y_min, y_max, unit, color_main="#2563eb", fc_cur=None, fc_start_idx=None, zoomed=False, diff_thresh=None):
    W, H = (760, 290) if zoomed else (920, 270)
    PL, PR, PT, PB = (28, 64, 42, 46) if zoomed else (24, 60, 34, 50)
    PW, PH = W - PL - PR, H - PT - PB
    n = len(labels)

    def xp(i):
        return PL + (i / max(1, n - 1)) * PW

    def yp(val):
        clamped = max(y_min, min(y_max, val))
        return PT + (y_max - clamped) / max(1e-6, (y_max - y_min)) * PH

    parts = []
    if fc_start_idx is not None and 0 <= fc_start_idx < n:
        fx = xp(fc_start_idx)
        fw = (W - PR) - fx
        parts.append(f'<rect x="{fx:.1f}" y="{PT}" width="{fw:.1f}" height="{PH}" fill="var(--fc-band)"/>')
        parts.append(
            f'<line x1="{fx:.1f}" y1="{PT}" x2="{fx:.1f}" y2="{H-PB}" '
            f'stroke="var(--muted)" stroke-width="1" stroke-dasharray="3,3" opacity="0.6"/>'
        )
        parts.append(
            f'<text x="{W - PR - 6:.1f}" y="{PT + 16}" text-anchor="end" '
            f'font-size="{13 if zoomed else 11}" font-weight="700" fill="{color_main}">未來 72h 預估</text>'
        )

    for k in range(5):
        v = y_min + (y_max - y_min) * k / 4
        y = yp(v)
        parts.append(f'<line x1="{PL}" y1="{y:.1f}" x2="{W-PR}" y2="{y:.1f}" stroke="var(--grid)" stroke-width="1"/>')
        parts.append(f'<text x="{W-PR+8}" y="{y+5:.1f}" text-anchor="start" font-size="{13 if zoomed else 11}" fill="var(--muted)">{v:.0f}</text>')
    parts.append(f'<text x="{W-PR+8}" y="{PT-17}" text-anchor="start" font-size="{13 if zoomed else 11}" fill="var(--muted)">{unit.strip()}</text>')

    step_x = 1 if (zoomed or n <= 14) else max(1, n // 9)
    # X-axis labels: first, last and the forecast start are always shown; a stepped label is
    # skipped when it would sit closer than one label width to a label already shown (12-08 fix)
    x_font = 13 if zoomed else 10.5
    x_gap = max((len(str(l)) for l in labels), default=5) * x_font * 0.62 + 6
    must = {0, n - 1} | ({fc_start_idx} if fc_start_idx is not None and 0 <= fc_start_idx < n else set())
    shown = sorted(i for i in must if 0 <= i < n)
    for i in range(n):
        if i in must or i % step_x:
            continue
        if all(abs(xp(i) - xp(j)) >= x_gap for j in shown):
            shown.append(i)
    for i in sorted(shown):
        parts.append(f'<text x="{xp(i):.1f}" y="{H-PB+30}" text-anchor="middle" font-size="{x_font}" fill="var(--muted)">{labels[i]}</text>')

    # In zoomed mode, draw explicit vertical difference bars & delta callouts where |cur - prev| >= diff_thresh
    if zoomed and diff_thresh is not None:
        placed = []  # boxes (x0, y0, x1, y1) of callouts already drawn, so neighbours never touch (12-08 fix)

        def place_callout(x, ymid, text, is_last):
            w = len(text) * 7.2 + 4
            sides = ("left", "right") if is_last else ("right", "left")
            for dy in (0, -15, 15, -30, 30):
                for side in sides:
                    x0 = x - 7 - w if side == "left" else x + 6
                    box = (x0 - 2, ymid + dy - 9, x0 + w + 2, ymid + dy + 7)
                    if box[0] < PL - 4 or box[2] > W - PR + 4 or box[1] < PT - 4 or box[3] > H - PB:
                        continue
                    if all(box[2] <= b[0] or box[0] >= b[2] or box[3] <= b[1] or box[1] >= b[3] for b in placed):
                        placed.append(box)
                        return (x0 + w if side == "left" else x0), ymid + dy, ("end" if side == "left" else "start")
            box = (x + 6, ymid - 9, x + 6 + w, ymid + 7)
            placed.append(box)
            return x + 6, ymid, "start"

        for i in range(n):
            v_cur = obs_cur[i] if obs_cur[i] is not None else (fc_cur[i] if fc_cur else None)
            v_prev = hist_prev[i]
            if v_cur is not None and v_prev is not None and abs(v_cur - v_prev) >= diff_thresh:
                diff = v_cur - v_prev
                x = xp(i)
                y1, y2 = yp(v_cur), yp(v_prev)
                dcol = "#ef4444" if diff > 0 else "#3b82f6"
                parts.append(
                    f'<line x1="{x:.1f}" y1="{y1:.1f}" x2="{x:.1f}" y2="{y2:.1f}" '
                    f'stroke="{dcol}" stroke-width="3.2" opacity="0.45"/>'
                )
                ymid = (y1 + y2) / 2
                short_u = unit.strip()
                if short_u == "μg/m³":
                    short_u = ""
                label = f'{diff:+.1f}{short_u}'
                dx, ty, anchor = place_callout(x, ymid, label, i == n - 1)
                parts.append(
                    f'<text x="{dx:.1f}" y="{ty + 4:.1f}" text-anchor="{anchor}" '
                    f'font-size="11.5" font-weight="700" fill="{dcol}" '
                    f'paint-order="stroke" stroke="var(--card)" stroke-width="4" stroke-linejoin="round">'
                    f'{label}</text>'
                )

    def draw_line(vals, color, dash="", width=2.6, hollow=False, show_vals=False):
        seg = []
        for i, v in enumerate(vals):
            if v is not None:
                seg.append(f"{xp(i):.1f},{yp(v):.1f}")
            elif len(seg) >= 2:
                parts.append(f'<polyline points="{" ".join(seg)}" fill="none" stroke="{color}" stroke-width="{width}" {dash}/>')
                seg = []
            else:
                seg = []
        if len(seg) >= 2:
            parts.append(f'<polyline points="{" ".join(seg)}" fill="none" stroke="{color}" stroke-width="{width}" {dash}/>')
        for i, v in enumerate(vals):
            if v is not None:
                fill = "var(--card)" if hollow else color
                sw = ' stroke-width="2.2"' if hollow else ""
                r = 4.4 if zoomed else 3.4
                x, y = xp(i), yp(v)
                parts.append(
                    f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{fill}" stroke="{color}"{sw}>'
                    f'<title>{labels[i]}: {v}{unit}</title></circle>'
                )
                if show_vals:
                    # Avoid placing value label directly on top of the 2025 gray reference line
                    lbl_y = y - 10
                    if hist_prev[i] is not None:
                        y_prev = yp(hist_prev[i])
                        if 0 <= (y - y_prev) <= 18:
                            lbl_y = y + 17
                    parts.append(
                        f'<text x="{x:.1f}" y="{lbl_y:.1f}" text-anchor="middle" font-size="12" font-weight="700" fill="{color}" '
                        f'paint-order="stroke" stroke="var(--card)" stroke-width="4" stroke-linejoin="round">'
                        f'{v:.0f}</text>'
                    )

    draw_line(hist_prev, "var(--hist-line)", 'stroke-dasharray="2,3"', 2.1 if zoomed else 1.9, hollow=False, show_vals=False)
    draw_line(obs_cur, color_main, "", 3.2 if zoomed else 2.8, hollow=False, show_vals=zoomed)
    if fc_cur is not None:
        draw_line(fc_cur, color_main, 'stroke-dasharray="7,4"', 3.2 if zoomed else 2.8, hollow=True, show_vals=zoomed)

    wrap_cls = "chart-zoom" if zoomed else "chart-scroll"
    return f'<div class="{wrap_cls}"><svg viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg">{"".join(parts)}</svg></div>'


def build_rss_html(rss_items, district_id):
    ranked = rss_pipeline.sort_items_for_district(rss_items, district_id)
    if not ranked:
        return '<div class="card"><h2>📍 在地活動與民生快訊</h2><p class="sub">目前暫無快訊資料。</p></div>'

    def badge_for(it):
        tags = it.get("district_tags", [])
        labels_map = rss_pipeline.DISTRICT_LABELS
        if district_id in tags:
            lbl = dict(labels_map).get(district_id, district_id)
            b = f'<span class="rtag rtag-core">{lbl}</span>'
        else:
            sub_lbls = [lbl for k, lbl in labels_map if k in tags]
            if sub_lbls:
                b = f'<span class="rtag rtag-sub">{"・".join(sub_lbls)}</span>'
            elif "nearby" in tags:
                b = '<span class="rtag rtag-near">鄰近・市區</span>'
            else:
                b = '<span class="rtag rtag-all">全高雄</span>'
        if it.get("priority_tag"):
            b += f'<span class="rtag rtag-alert">{htmlmod.escape(it["priority_tag"])}</span>'
        return b

    # Local items first, topped up with other fresh ones so the default tab is never nearly empty
    fresh = rss_pipeline.spread_media([it for it in ranked if not it.get("is_old")])
    old = [it for it in ranked if it.get("is_old")]
    local_fresh = [it for it in fresh if rss_pipeline.is_local_item(it, district_id)]
    others = [it for it in fresh if not rss_pipeline.is_local_item(it, district_id)]
    local_fresh += others[:max(0, 5 - len(local_fresh))]
    local_ids = {id(it) for it in local_fresh} | {id(it) for it in old if rss_pipeline.is_local_item(it, district_id)}
    in_local = {id(it) for it in local_fresh[:20]}
    display_items = local_fresh[:20] + [it for it in fresh if id(it) not in in_local][:30] + old[:30]

    rows = []
    for idx, it in enumerate(display_items):
        cat = it.get("category", "notice")
        is_life = "1" if (cat in ("notice", "traffic") or it.get("priority_tag") == "民生提醒") else "0"
        is_local = "1" if id(it) in local_ids else "0"
        title_esc = htmlmod.escape(it.get("title", ""))
        link_esc = htmlmod.escape(it.get("link", "#"))
        media_esc = htmlmod.escape(it.get("media_name") or it.get("source_name") or "")
        pub_s = (it.get("published_at") or "")[:16].replace("T", " ")
        if it.get("end_at"):
            pub_s = f'活動至 {it["end_at"][:10]}'
        loc_s = f' · 📍{htmlmod.escape(it["location"])}' if it.get("location") else ""
        cat_lbl = "活動" if cat == "event" else ("交通" if cat == "traffic" else "民生")
        rows.append(
            f'<a class="rss-item" data-idx="{idx}" data-cat="{cat}" data-life="{is_life}" data-local="{is_local}" '
            f'data-old="{1 if it.get("is_old") else 0}" data-k="{it.get("read_key", "")}" '
            f'href="{link_esc}" target="_blank" rel="noopener noreferrer">'
            f'<div class="rss-top">{badge_for(it)}<span class="rtag rtag-cat">{cat_lbl}</span>'
            f'<span class="rss-meta">{media_esc} · {pub_s}{loc_s}</span></div>'
            f'<div class="rss-title">{title_esc}</div>'
            f'</a>'
        )

    return (
        '<div class="card">'
        '<div class="rss-head"><h2>📍 在地活動與民生快訊</h2>'
        f'<a class="rss-newlink" href="beta/news-{district_id}.html">看新版快訊頁 →</a></div>'
        '<div class="rss-tabs">'
        '<button class="rtab active" onclick="filterRss(\'local\', this)">📍 在地優先</button>'
        '<button class="rtab" onclick="filterRss(\'event\', this)">🎉 活動市集</button>'
        '<button class="rtab" onclick="filterRss(\'notice\', this)">📢 市政與民生</button>'
        '<button class="rtab" onclick="filterRss(\'all\', this)">全部</button>'
        '</div>'
        f'<div class="rss-list" id="rssList">{"".join(rows)}</div>'
        f'<p class="sub" id="rssEmpty" hidden>近 {rss_pipeline.FRESH_DAYS} 天沒有還沒看過的快訊。</p>'
        f'<details class="rss-fold" id="oldBox" hidden><summary>較舊的快訊（<span></span> 則，超過 {rss_pipeline.FRESH_DAYS} 天）</summary><div class="rss-list"></div></details>'
        '<details class="rss-fold" id="readBox" hidden><summary>已看過（<span></span> 則）</summary><div class="rss-list"></div></details>'
        '<div class="rss-tools"><button class="rtab" type="button" onclick="markAllRead()">全部標為已看</button>'
        '<button class="rtab" type="button" id="clearRead" onclick="clearRead()">清除已看紀錄</button></div>'
        '</div>'
    )


def build_district_page(cfg, moenv_all, moenv_hist, rss_items, now_dt, om_cache):
    today = now_dt.date()
    yday = today - timedelta(days=1)
    cur_yr = today.year
    prev_yr = cur_yr - 1
    today_s = today.isoformat()
    yday_s = yday.isoformat()
    fc_end_s = (today + timedelta(days=3)).isoformat()
    prev_yday_s = f"{prev_yr}-{yday.strftime('%m-%d')}"
    build_time_str = now_dt.strftime("%Y-%m-%d %H:%M UTC+8")
    build_ts_ms = int(now_dt.timestamp() * 1000)

    errors = []
    moenv_rt = moenv_all.get(cfg["moenv_station"]) if moenv_all else None
    if not moenv_rt:
        errors.append(f"環境部「{cfg['moenv_station']}」測站資料暫缺")

    try:
        cwa_72h, today_wx, today_pop = fetch_cwa_72h(cfg["cwa_town"], cfg.get("cwa_dataset", "F-D0047-065"))
    except Exception as e:
        cwa_72h, today_wx, today_pop = [], "多雲", None
        errors.append(f"中央氣象署（CWA）72h 預報抓取失敗：{type(e).__name__}")

    wx_all, e = cached_daily(om_cache, "wx", fetch_weather_daily, cfg, f"{prev_yr}-01-01", yday_s, today)
    if e:
        errors.append(f"Open-Meteo 歷史天氣抓取失敗：{type(e).__name__}")
    time.sleep(0.3)

    try:
        om_fc = fetch_forecast_daily(cfg["lat"], cfg["lon"])
    except Exception as e:
        om_fc = {}
        errors.append(f"Open-Meteo 近期預報抓取失敗：{type(e).__name__}")
    time.sleep(0.3)

    aq_all, e = cached_daily(om_cache, "aq", fetch_aq_daily, cfg, f"{prev_yr}-01-01", fc_end_s, today)
    if e:
        errors.append(f"Open-Meteo / CAMS 空品資料抓取失敗：{type(e).__name__}")
    time.sleep(0.3)

    months = [f"{m:02d}" for m in range(1, 13)]
    m_labels = [f"{m}月" for m in range(1, 13)]
    m_prev_pm25, m_cur_pm25 = [], []
    m_prev_aqi, m_cur_aqi = [], []
    m_prev_t, m_cur_t = [], []
    m_prev_rh, m_cur_rh = [], []
    m_prev_rain, m_cur_rain = [], []

    for m in months:
        d_prev = [k for k in wx_all if k.startswith(f"{prev_yr}-{m}-")]
        d_cur = [k for k in wx_all if k.startswith(f"{cur_yr}-{m}-")]
        m_prev_t.append(avg([wx_all[k]["t_mean"] for k in d_prev]))
        m_cur_t.append(avg([wx_all[k]["t_mean"] for k in d_cur]))
        m_prev_rh.append(avg([wx_all[k]["rh_mean"] for k in d_prev]))
        m_cur_rh.append(avg([wx_all[k]["rh_mean"] for k in d_cur]))
        m_prev_rain.append(round(sum(wx_all[k]["rain"] for k in d_prev), 1) if d_prev else None)
        m_cur_rain.append(round(sum(wx_all[k]["rain"] for k in d_cur), 1) if d_cur else None)

        a_prev = [k for k in aq_all if k.startswith(f"{prev_yr}-{m}-")]
        a_cur = [k for k in aq_all if k.startswith(f"{cur_yr}-{m}-") and k <= yday_s]
        m_prev_pm25.append(avg([aq_all[k]["pm25"] for k in a_prev]))
        m_cur_pm25.append(avg([aq_all[k]["pm25"] for k in a_cur]))
        m_prev_aqi.append(avg([aq_all[k]["aqi"] for k in a_prev]))
        m_cur_aqi.append(avg([aq_all[k]["aqi"] for k in a_cur]))

    ytd_prev_wx = [wx_all[k] for k in wx_all if f"{prev_yr}-01-01" <= k <= prev_yday_s]
    ytd_cur_wx = [wx_all[k] for k in wx_all if f"{cur_yr}-01-01" <= k <= yday_s]
    ytd_prev_aq = [aq_all[k] for k in aq_all if f"{prev_yr}-01-01" <= k <= prev_yday_s]
    ytd_cur_aq = [aq_all[k] for k in aq_all if f"{cur_yr}-01-01" <= k <= yday_s]

    def diff_str(a, b, unit="", digits=1):
        if a is None or b is None:
            return "-"
        return f"{a - b:+.{digits}f}{unit}"

    kpi = {
        "t_prev": avg([x["t_mean"] for x in ytd_prev_wx]),
        "t_cur": avg([x["t_mean"] for x in ytd_cur_wx]),
        "rh_prev": avg([x["rh_mean"] for x in ytd_prev_wx]),
        "rh_cur": avg([x["rh_mean"] for x in ytd_cur_wx]),
        "rain_prev": round(sum(x["rain"] for x in ytd_prev_wx), 0) if ytd_prev_wx else None,
        "rain_cur": round(sum(x["rain"] for x in ytd_cur_wx), 0) if ytd_cur_wx else None,
        "pm25_prev": avg([x["pm25"] for x in ytd_prev_aq]),
        "pm25_cur": avg([x["pm25"] for x in ytd_cur_aq]),
        "aqi_prev": avg([x["aqi"] for x in ytd_prev_aq]),
        "aqi_cur": avg([x["aqi"] for x in ytd_cur_aq]),
    }

    recent_mds = []
    cur_d = today - timedelta(days=29)
    end_d = today + timedelta(days=3)
    while cur_d <= end_d:
        recent_mds.append(cur_d.strftime("%m-%d"))
        cur_d += timedelta(days=1)

    fc_start_idx = recent_mds.index(today.strftime("%m-%d"))

    r_pm25_obs, r_pm25_fc, r_pm25_prev = [], [], []
    r_rh_obs, r_rh_fc, r_rh_prev = [], [], []
    r_t_obs, r_t_fc, r_t_prev = [], [], []
    cwa_map = {x["date"]: x for x in cwa_72h}

    for i, md in enumerate(recent_mds):
        d_cur_obj = (today - timedelta(days=29)) + timedelta(days=i)
        k_cur = d_cur_obj.isoformat()
        k_prev = f"{d_cur_obj.year - 1}-{md}"

        r_pm25_prev.append(aq_all.get(k_prev, {}).get("pm25"))
        r_rh_prev.append(wx_all.get(k_prev, {}).get("rh_mean"))
        r_t_prev.append(wx_all.get(k_prev, {}).get("t_mean"))

        pm_v = aq_all.get(k_cur, {}).get("pm25")
        rh_v = wx_all.get(k_cur, {}).get("rh_mean")
        t_v = wx_all.get(k_cur, {}).get("t_mean")
        # Archive lags a few days: fill recent days and today from the Open-Meteo forecast
        # (full-day means); future days prefer CWA full-day forecasts.
        if k_cur > today_s and k_cur in cwa_map:
            rh_v = rh_v if rh_v is not None else cwa_map[k_cur]["rh_avg"]
            t_v = t_v if t_v is not None else cwa_map[k_cur]["t_avg"]
        if rh_v is None:
            rh_v = om_fc.get(k_cur, {}).get("rh_mean")
        if t_v is None:
            t_v = om_fc.get(k_cur, {}).get("t_mean")

        if i <= fc_start_idx:
            r_pm25_obs.append(pm_v)
            r_rh_obs.append(rh_v)
            r_t_obs.append(t_v)
        else:
            r_pm25_obs.append(None)
            r_rh_obs.append(None)
            r_t_obs.append(None)

        if i >= fc_start_idx:
            r_pm25_fc.append(pm_v)
            r_rh_fc.append(rh_v)
            r_t_fc.append(t_v)
        else:
            r_pm25_fc.append(None)
            r_rh_fc.append(None)
            r_t_fc.append(None)

    svg_recent_pm25 = svg_chart(recent_mds, r_pm25_obs, r_pm25_prev, 0, 45, " μg/m³", "var(--c-pm25)", r_pm25_fc, fc_start_idx)
    svg_recent_t = svg_chart(recent_mds, r_t_obs, r_t_prev, 15, 35, "°C", "var(--c-temp)", r_t_fc, fc_start_idx)
    svg_recent_rh = svg_chart(recent_mds, r_rh_obs, r_rh_prev, 55, 95, "%", "var(--c-rh)", r_rh_fc, fc_start_idx)

    # Zoomed-in view: ~2x forecast window (past 6 days + today + 3d forecast = 10 days) for mobile clarity
    z_start = max(0, fc_start_idx - 6)
    z_mds = recent_mds[z_start:]
    z_fc_idx = fc_start_idx - z_start
    z_range_label = f"{z_mds[0]} ～ {z_mds[-1]}"
    svg_zoom_pm25 = svg_chart(z_mds, r_pm25_obs[z_start:], r_pm25_prev[z_start:], 0, 45, " μg/m³", "var(--c-pm25)", r_pm25_fc[z_start:], z_fc_idx, zoomed=True, diff_thresh=5.0)
    svg_zoom_t = svg_chart(z_mds, r_t_obs[z_start:], r_t_prev[z_start:], 15, 35, "°C", "var(--c-temp)", r_t_fc[z_start:], z_fc_idx, zoomed=True, diff_thresh=2.0)
    svg_zoom_rh = svg_chart(z_mds, r_rh_obs[z_start:], r_rh_prev[z_start:], 55, 95, "%", "var(--c-rh)", r_rh_fc[z_start:], z_fc_idx, zoomed=True, diff_thresh=8.0)

    svg_pm25_yr = svg_chart(m_labels, m_cur_pm25, m_prev_pm25, 0, 40, " μg/m³", "var(--c-pm25)")
    svg_temp_yr = svg_chart(m_labels, m_cur_t, m_prev_t, 15, 35, "°C", "var(--c-temp)")
    svg_rh_yr = svg_chart(m_labels, m_cur_rh, m_prev_rh, 60, 90, "%", "var(--c-rh)")

    def rt(field, default="-"):
        val = moenv_rt.get(field) if moenv_rt else None
        return htmlmod.escape(str(val)) if val not in (None, "") else default

    rt_aqi = rt("aqi")
    rt_status = rt("status", "無資料")
    rt_pollutant = rt("pollutant", "")
    rt_pm25 = rt("pm2.5")
    rt_pm25_avg = rt("pm2.5_avg")
    rt_pm10 = rt("pm10")
    rt_time = rt("publishtime", "暫缺")
    rt_wind = rt("wind_speed")
    rt_wind_dir = rt("wind_direc", "")
    wind_html = wind_info_html(rt_wind_dir, rt_wind)

    try:
        aqi_num = float(rt_aqi)
    except (TypeError, ValueError):
        aqi_num = None
    pollutant_html = f'<div class="sub-v">指標：{rt_pollutant}</div>' if (aqi_num is not None and aqi_num > 50 and rt_pollutant) else ""

    yday_snap = find_yday_moenv(moenv_hist, cfg["moenv_station"], now_dt)
    try:
        aqi_diff_yday = round(float(rt_aqi) - yday_snap["aqi"], 1) if (yday_snap and yday_snap.get("aqi") is not None) else None
    except (TypeError, ValueError):
        aqi_diff_yday = None
    try:
        pm25_diff_yday = round(float(rt_pm25) - yday_snap["pm25"], 1) if (yday_snap and yday_snap.get("pm25") is not None) else None
    except (TypeError, ValueError):
        pm25_diff_yday = None

    aqi_delta_html = delta_pill(aqi_diff_yday, "", invert_good=True, label_prefix="昨日同時段") if aqi_diff_yday is not None else '<span class="pill pill-neutral">較昨日資料累積中</span>'
    pm25_delta_html = delta_pill(pm25_diff_yday, " μg/m³", invert_good=True, label_prefix="昨日同時段") if pm25_diff_yday is not None else '<span class="pill pill-neutral">較昨日資料累積中</span>'

    # Today vs yesterday: same source (Open-Meteo forecast), full-day means on both sides.
    today_t = om_fc.get(today_s, {}).get("t_mean")
    today_t_min = om_fc.get(today_s, {}).get("t_min")
    today_t_max = om_fc.get(today_s, {}).get("t_max")
    today_rh = om_fc.get(today_s, {}).get("rh_mean")
    yday_t = om_fc.get(yday_s, {}).get("t_mean")
    yday_rh = om_fc.get(yday_s, {}).get("rh_mean")
    t_diff_yday = round(today_t - yday_t, 1) if (today_t is not None and yday_t is not None) else None
    rh_diff_yday = round(today_rh - yday_rh, 1) if (today_rh is not None and yday_rh is not None) else None
    if today_t_min is not None and today_t_max is not None:
        swing = today_t_max - today_t_min
        swing_badge = ' <span class="pill pill-warn" style="margin:0 0 0 4px;">溫差大</span>' if swing >= 8 else ""
        t_range_html = f'<div class="sub-v">{today_t_min:.0f}° ～ {today_t_max:.0f}°C{swing_badge}</div>'
    else:
        t_range_html = ""
    pop_html = f'<div class="sub-v">🌧️ 降雨機率 {today_pop}%</div>' if today_pop is not None else ""
    aqi_color, _, aqi_pct = aqi_color_style(rt_aqi, "aqi")
    pm25_color, _, pm25_pct = aqi_color_style(rt_pm25, "pm25")
    wx_icon_html = weather_svg(today_wx)
    drop_icon_html = droplet_svg()
    rh_zone_html = humidity_zone_bar(today_rh)
    today_wx_esc = htmlmod.escape(today_wx)

    m_rows = ""
    fmt = lambda v, s="": f"{v}{s}" if v is not None else "-"
    for i, lbl in enumerate(m_labels):
        m_rows += (
            f"<tr><td>{lbl}</td>"
            f"<td>{fmt(m_prev_pm25[i])}</td><td><b>{fmt(m_cur_pm25[i])}</b></td>"
            f"<td>{fmt(m_prev_aqi[i])}</td><td><b>{fmt(m_cur_aqi[i])}</b></td>"
            f"<td>{fmt(m_prev_t[i],'°C')}</td><td><b>{fmt(m_cur_t[i],'°C')}</b></td>"
            f"<td>{fmt(m_prev_rh[i],'%')}</td><td><b>{fmt(m_cur_rh[i],'%')}</b></td>"
            f"<td>{fmt(m_prev_rain[i])}</td><td><b>{fmt(m_cur_rain[i])}</b></td></tr>\n"
        )

    nav_links = []
    for d in DISTRICTS:
        active = "active" if d["id"] == cfg["id"] else ""
        nav_links.append(f'<a class="nav-pill {active}" href="{d["filename"]}">📍 {d["title"][3:]}</a>')
    nav_html = "\n      ".join(nav_links)
    switch_html = news_ui.version_switch("old", f'beta/{cfg["filename"]}')
    geo_targets = json.dumps([{"id": d["id"], "title": d["title"][3:], "file": d["filename"], "lat": d["lat"], "lon": d["lon"]}
                              for d in DISTRICTS], ensure_ascii=False)

    err_banner = ""
    if errors:
        err_items = "；".join(errors)
        err_banner = f'<div class="alert-banner">⚠️ <b>部分資料抓取異常</b>：{err_items}（其餘欄位仍照常顯示）。</div>'

    range_label = f"{recent_mds[0]} ～ {recent_mds[-1]}"
    ytd_label = f"01-01 ～ {yday.strftime('%m-%d')}"
    rss_section_html = build_rss_html(rss_items, cfg["id"])

    html = f"""<!DOCTYPE html>
<html lang="zh-TW">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{cfg['title']} {prev_yr} vs {cur_yr} 空品與天氣溫濕度趨勢</title>
<style>
  :root {{
    --vs-bg: var(--card); --vs-line: var(--border); --vs-on: #2563eb;
    --bg: #f1f5f9;
    --sticky-bg: rgba(241, 245, 249, 0.88);
    --card: #ffffff;
    --text: #0f172a;
    --muted: #64748b;
    --border: #e2e8f0;
    --grid: #e2e8f0;
    --kpi-bg: #f8fafc;
    --live-bg: linear-gradient(135deg, #eff6ff 0%, #f0fdf4 100%);
    --live-border: #2563eb;
    --th-bg: #1e293b;
    --th-text: #ffffff;
    --row-alt: #f8fafc;
    --hist-line: #94a3b8;
    --fc-band: rgba(37, 99, 235, 0.08);
    --c-pm25: #dc2626;
    --c-rh: #2563eb;
    --c-temp: #d97706;
  }}
  @media (prefers-color-scheme: dark) {{
    :root:not([data-theme="light"]) {{
      --bg: #0b1120;
      --sticky-bg: rgba(11, 17, 32, 0.88);
      --card: #111827;
      --text: #f1f5f9;
      --muted: #94a3b8;
      --border: #1f2937;
      --grid: #1e293b;
      --kpi-bg: #1e293b;
      --live-bg: linear-gradient(135deg, #172554 0%, #052e16 100%);
      --live-border: #60a5fa;
      --th-bg: #0f172a;
      --th-text: #e2e8f0;
      --row-alt: #162032;
      --hist-line: #64748b;
      --fc-band: rgba(96, 165, 250, 0.12);
      --c-pm25: #f87171;
      --c-rh: #60a5fa;
      --c-temp: #fbbf24;
    }}
  }}
  :root[data-theme="dark"] {{
    --bg: #0b1120;
    --sticky-bg: rgba(11, 17, 32, 0.88);
    --card: #111827;
    --text: #f1f5f9;
    --muted: #94a3b8;
    --border: #1f2937;
    --grid: #1e293b;
    --kpi-bg: #1e293b;
    --live-bg: linear-gradient(135deg, #172554 0%, #052e16 100%);
    --live-border: #60a5fa;
    --th-bg: #0f172a;
    --th-text: #e2e8f0;
    --row-alt: #162032;
    --hist-line: #64748b;
    --fc-band: rgba(96, 165, 250, 0.12);
    --c-pm25: #f87171;
    --c-rh: #60a5fa;
    --c-temp: #fbbf24;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    font-family: -apple-system, BlinkMacSystemFont, "Microsoft JhengHei", "Segoe UI", sans-serif;
    background: var(--bg);
    color: var(--text);
    max-width: 1080px;
    margin: 16px auto;
    padding: 0 12px 24px;
    transition: background 0.2s, color 0.2s;
  }}
  .top-bar {{
    position: sticky;
    top: 0;
    z-index: 100;
    background: var(--sticky-bg);
    backdrop-filter: blur(10px);
    -webkit-backdrop-filter: blur(10px);
    border-bottom: 1px solid var(--border);
    box-shadow: 0 2px 10px rgba(0,0,0,0.06);
    padding: 8px 10px;
    margin: -16px -12px 14px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
  }}
  .nav-group {{ display: flex; gap: 6px; flex-wrap: wrap; }}
  .nav-pill {{
    text-decoration: none;
    background: var(--card);
    color: var(--text);
    border: 1px solid var(--border);
    border-radius: 999px;
    padding: 5px 12px;
    font-size: 13px;
    font-weight: 600;
    white-space: nowrap;
  }}
  .chart-head {{
    display: flex;
    align-items: center;
    gap: 8px;
    margin: 14px 0 4px;
    flex-wrap: wrap;
  }}
  .chart-head h3 {{
    margin: 0;
    font-size: 15.5px;
    font-weight: 800;
    color: var(--text);
  }}
  .unit-badge {{
    font-size: 11.5px;
    font-weight: 700;
    padding: 2px 8px;
    border-radius: 999px;
    background: var(--kpi-bg);
    border: 1px solid var(--border);
    color: var(--muted);
  }}
  .nav-pill.active {{
    background: var(--live-border);
    color: #fff;
    border-color: var(--live-border);
  }}
  .card {{
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 18px;
    margin-bottom: 16px;
    box-shadow: 0 2px 8px rgba(0,0,0,0.06);
  }}
  .live-card {{
    background: var(--live-bg);
    border: 2px solid var(--live-border);
    box-shadow: 0 4px 16px rgba(37, 99, 235, 0.14);
  }}
  .alert-banner {{
    background: rgba(239, 68, 68, 0.14);
    border: 1px solid #ef4444;
    color: var(--text);
    border-radius: 10px;
    padding: 10px 14px;
    font-size: 13px;
    margin-bottom: 14px;
    line-height: 1.5;
  }}
  h1 {{ font-size: 20px; margin: 0 0 4px; line-height: 1.3; }}
  h2 {{ font-size: 16px; margin: 0 0 8px; line-height: 1.35; }}
  .sub {{ color: var(--muted); font-size: 12.5px; margin: 0 0 10px; line-height: 1.5; }}
  .note-box {{
    font-size: 12px;
    color: var(--muted);
    background: var(--kpi-bg);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 8px 12px;
    margin-top: 10px;
    line-height: 1.55;
  }}
  .theme-btn {{
    background: var(--card);
    color: var(--text);
    border: 1px solid var(--border);
    border-radius: 999px;
    padding: 6px 12px;
    font-size: 12px;
    cursor: pointer;
    white-space: nowrap;
  }}
  .live-badge {{
    display: inline-flex;
    align-items: center;
    gap: 6px;
    font-size: 12.5px;
    font-weight: 700;
    color: var(--live-border);
    margin-bottom: 10px;
  }}
  .live-dot {{
    width: 8px; height: 8px; border-radius: 50%;
    background: #22c55e;
    box-shadow: 0 0 0 4px rgba(34, 197, 94, 0.25);
  }}
  .live-grid {{
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 10px;
  }}
  .live-item {{
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 12px 10px;
    text-align: center;
  }}
  .live-item .v {{ font-size: 22px; font-weight: 800; }}
  .live-item .l {{ font-size: 11.5px; color: var(--muted); margin-bottom: 4px; }}
  .live-item .sub-v {{ font-size: 12px; color: var(--muted); margin-top: 4px; }}
  .station-badge {{
    display: inline-block;
    font-size: 11px;
    color: var(--muted);
    background: var(--kpi-bg);
    border: 1px solid var(--border);
    border-radius: 999px;
    padding: 1px 8px;
    margin: 2px 0 4px;
  }}
  .hi-icon {{ width: 52px; height: 52px; margin: 2px auto 4px; display: block; }}
  .aqi-scale {{
    position: relative;
    height: 7px;
    border-radius: 999px;
    background: linear-gradient(90deg, #22c55e 0%, #eab308 35%, #ef4444 70%, #9333ea 100%);
    margin: 6px auto 4px;
    max-width: 150px;
  }}
  .rh-zone-badge {{
    display: inline-block;
    font-size: 11px;
    font-weight: 700;
    padding: 2px 8px;
    border-radius: 999px;
    margin-top: 4px;
  }}
  .zone-dry {{ background: rgba(245, 158, 11, 0.18); color: #d97706; }}
  .zone-comfy {{ background: rgba(34, 197, 94, 0.18); color: #16a34a; }}
  .zone-humid {{ background: rgba(59, 130, 246, 0.18); color: #2563eb; }}
  .rh-bar-wrap {{ max-width: 150px; margin: 6px auto 0; }}
  .rh-bar {{
    position: relative;
    display: flex;
    height: 7px;
    border-radius: 999px;
    overflow: visible;
    background: var(--border);
  }}
  .seg-dry {{ width: 50%; background: #f59e0b; border-radius: 999px 0 0 999px; opacity: 0.75; }}
  .seg-comfy {{ width: 20%; background: #22c55e; opacity: 0.85; }}
  .seg-humid {{ width: 30%; background: #3b82f6; border-radius: 0 999px 999px 0; opacity: 0.85; }}
  .rh-marker {{
    position: absolute;
    top: -3px;
    width: 4px;
    height: 13px;
    background: var(--text);
    border-radius: 2px;
    transform: translateX(-50%);
  }}
  .rh-labels {{
    display: flex;
    justify-content: space-between;
    font-size: 10px;
    color: var(--muted);
    margin-top: 3px;
  }}
  .pill {{
    display: inline-block;
    font-size: 11px;
    font-weight: 700;
    padding: 2px 7px;
    border-radius: 999px;
    margin-top: 5px;
  }}
  .pill-good {{ background: rgba(34,197,94,0.16); color: #16a34a; }}
  .pill-warn {{ background: rgba(239,68,68,0.16); color: #ef4444; }}
  .pill-info {{ background: rgba(59,130,246,0.16); color: #3b82f6; }}
  .pill-neutral {{ background: rgba(148,163,184,0.2); color: var(--muted); }}
  .kpis {{
    display: grid;
    grid-template-columns: repeat(5, 1fr);
    gap: 10px;
    margin-bottom: 14px;
  }}
  .kpi {{
    background: var(--kpi-bg);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 12px 8px;
    text-align: center;
  }}
  .kpi .v {{ font-size: 19px; font-weight: 700; }}
  .kpi .d {{ font-size: 12px; color: var(--muted); margin-top: 3px; }}
  .kpi .l {{ font-size: 11px; color: var(--muted); margin-top: 4px; }}
  .legend {{
    display: flex;
    gap: 14px;
    font-size: 12px;
    color: var(--muted);
    margin: 6px 0 4px;
    flex-wrap: wrap;
  }}
  .line-swatch {{
    display: inline-block;
    width: 18px;
    height: 0;
    vertical-align: middle;
    margin-right: 5px;
    border-top: 3px solid;
  }}
  .line-dashed {{ border-top-style: dashed; }}
  .line-dotted {{ border-top-style: dotted; border-top-width: 2.5px; }}
  details.hist-box {{
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 14px 18px;
    margin-bottom: 16px;
  }}
  details.hist-box > summary {{
    cursor: pointer;
    font-size: 15px;
    font-weight: 700;
    list-style: none;
    display: flex;
    align-items: center;
    justify-content: space-between;
    user-select: none;
  }}
  details.hist-box > summary::-webkit-details-marker {{ display: none; }}
  .hist-hint {{ font-size: 12px; font-weight: 400; color: var(--muted); }}
  .hist-body {{ margin-top: 16px; }}
  .link-grid {{
    display: grid;
    grid-template-columns: repeat(2, 1fr);
    gap: 10px;
    margin-top: 12px;
  }}
  .ext-link {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    background: var(--kpi-bg);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 12px 14px;
    color: var(--text);
    text-decoration: none;
    font-size: 13.5px;
    font-weight: 600;
  }}
  .ext-link:hover {{ border-color: var(--live-border); }}
  .ext-sub {{ font-size: 11.5px; font-weight: 400; color: var(--muted); display: block; margin-top: 2px; }}
  .license-footer {{
    font-size: 12px;
    color: var(--muted);
    line-height: 1.65;
    padding: 12px 16px;
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 12px;
  }}
  .license-footer a {{ color: var(--live-border); }}
  svg {{ display: block; width: 100%; height: auto; }}
  .table-wrap {{
    overflow-x: auto;
    -webkit-overflow-scrolling: touch;
    border-radius: 8px;
  }}
  table {{ width: 100%; border-collapse: collapse; font-size: 12.5px; min-width: 680px; }}
  th, td {{ border: 1px solid var(--border); padding: 7px 6px; text-align: center; white-space: nowrap; }}
  th {{ background: var(--th-bg); color: var(--th-text); }}
  tr:nth-child(even) {{ background: var(--row-alt); }}
  .chart-scroll {{ overflow-x: auto; -webkit-overflow-scrolling: touch; }}
  {news_ui.SWITCH_CSS}
  .rss-head {{ display: flex; justify-content: space-between; align-items: baseline; gap: 8px; flex-wrap: wrap; }}
  .rss-newlink {{ font-size: 13px; font-weight: 700; color: var(--live-border); }}
  .rss-fold {{ margin-top: 10px; border-top: 1px solid var(--border); }}
  .rss-fold > summary {{ cursor: pointer; padding: 11px 2px; font-size: 13px; font-weight: 700; color: var(--muted); }}
  .rss-tools {{ display: flex; gap: 8px; flex-wrap: wrap; margin-top: 12px; }}
  .rss-item.is-read {{ opacity: 0.62; }}
  .rss-tabs {{ display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 12px; }}
  .rtab {{
    background: var(--kpi-bg);
    color: var(--text);
    border: 1px solid var(--border);
    border-radius: 999px;
    padding: 5px 12px;
    font-size: 12.5px;
    font-weight: 600;
    cursor: pointer;
  }}
  .rtab.active {{
    background: var(--live-border);
    color: #fff;
    border-color: var(--live-border);
  }}
  #rssList {{ scroll-margin-top: 110px; }}
  .rss-list {{ display: flex; flex-direction: column; gap: 8px; }}
  .rss-item {{
    display: block;
    text-decoration: none;
    color: var(--text);
    background: var(--kpi-bg);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 10px 12px;
  }}
  .rss-item:hover {{ border-color: var(--live-border); }}
  .rss-top {{ display: flex; align-items: center; gap: 6px; flex-wrap: wrap; margin-bottom: 4px; }}
  .rss-meta {{ font-size: 11.5px; color: var(--muted); margin-left: auto; }}
  .rss-title {{ font-size: 13.5px; font-weight: 600; line-height: 1.45; }}
  .rtag {{
    font-size: 11px; font-weight: 700; padding: 1px 7px; border-radius: 999px;
  }}
  .rtag-core {{ background: rgba(37, 99, 235, 0.16); color: var(--live-border); }}
  .rtag-sub {{ background: rgba(16, 185, 129, 0.16); color: #16a34a; }}
  .rtag-near {{ background: rgba(245, 158, 11, 0.16); color: #d97706; }}
  .rtag-all {{ background: rgba(148, 163, 184, 0.2); color: var(--muted); }}
  .rtag-alert {{ background: rgba(239, 68, 68, 0.18); color: #ef4444; }}
  .rtag-cat {{ background: var(--card); border: 1px solid var(--border); color: var(--muted); font-weight: 500; }}
  @media (max-width: 720px) {{
    .chart-scroll svg {{ min-width: 600px; }}
    .chart-scroll svg text {{ font-size: 17px; }}
    body {{ margin: 0 auto; padding: 0 10px 20px; }}
    .top-bar {{ margin: 0 -10px 12px; padding: 6px 10px; gap: 6px; }}
    .nav-group {{ flex-wrap: nowrap; overflow-x: auto; -webkit-overflow-scrolling: touch; max-width: 100%; scrollbar-width: none; padding-bottom: 2px; }}
    .nav-group::-webkit-scrollbar {{ display: none; }}
    .nav-pill {{ padding: 4px 10px; font-size: 12.5px; }}
    .theme-btn {{ padding: 4px 9px; font-size: 11.5px; }}
    .card, details.hist-box {{ padding: 14px; border-radius: 12px; }}
    h1 {{ font-size: 18px; }}
    h2 {{ font-size: 15px; }}
    .live-grid {{ grid-template-columns: repeat(2, 1fr); }}
    .kpis {{ grid-template-columns: repeat(2, 1fr); }}
    .kpis .kpi:last-child {{ grid-column: span 2; }}
    .link-grid {{ grid-template-columns: 1fr; }}
    .live-item .v {{ font-size: 20px; }}
  }}
</style>
</head>
<body>
<div class="top-bar">
  <div class="nav-group">
    {nav_html}
  </div>
  <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;">
    {switch_html}
    <button class="theme-btn" id="geoBtn" onclick="detectNearest()">📍 定位切換</button>
    <button class="theme-btn" id="themeBtn" onclick="cycleTheme()">🌓 主題：自動</button>
  </div>
</div>

<div id="staleBanner" class="alert-banner" style="display:none;"></div>
{err_banner}

<div class="card live-card">
  <h1>{cfg['title']} 空品與天氣溫濕度趨勢</h1>
  <p class="sub">資料時間：<b>{rt_time}</b> ｜ 頁面更新：{build_time_str}</p>
  <div class="live-badge"><span class="live-dot"></span> 即時現況（對比昨日）</div>
  <div class="live-grid">
    <div class="live-item">
      <div class="l">即時 AQI（{rt_status}）</div>
      <div class="station-badge">測站：{cfg.get('station_badge', cfg['moenv_station'])}</div>
      <div class="v" style="color:{aqi_color};font-size:28px;">{rt_aqi}</div>
      <div class="aqi-scale" title="綠(良) → 黃(普) → 紅(害) → 紫(極害)"><i class="rh-marker" style="left:{aqi_pct:.0f}%"></i></div>
      {pollutant_html}
      <div class="sub-v">PM10: {rt_pm10}</div>
      <div class="sub-v">{wind_html}</div>
      {aqi_delta_html}
    </div>
    <div class="live-item">
      <div class="l">即時 PM2.5</div>
      <div class="v" style="color:{pm25_color}">{rt_pm25} <span style="font-size:13px">μg/m³</span></div>
      <div class="aqi-scale" title="綠(良) → 黃(普) → 紅(害) → 紫(極害)"><i class="rh-marker" style="left:{pm25_pct:.0f}%"></i></div>
      <div class="sub-v">移動平均 {rt_pm25_avg} μg/m³</div>
      {pm25_delta_html}
    </div>
    <div class="live-item">
      <div class="l">今日天氣與均溫（{today_wx_esc}・預報）</div>
      {wx_icon_html}
      <div class="v" style="color:var(--c-temp)">{today_t if today_t is not None else '-'}°C</div>
      {t_range_html}
      {pop_html}
      {delta_pill(t_diff_yday, "°C")}
    </div>
    <div class="live-item">
      <div class="l">今日均濕</div>
      {drop_icon_html}
      <div class="v" style="color:var(--c-rh)">{today_rh if today_rh is not None else '-'}%</div>
      {rh_zone_html}
      {delta_pill(rh_diff_yday, "%")}
    </div>
  </div>
</div>

<div class="card">
  <h2>1. 放大檢視：近期現況 ＋ 未來 72h 預估趨勢（{z_range_label}）</h2>
  <p class="sub" style="margin-bottom:8px;">數值顯性標示於折線上方；垂直色線標出與去年同期差異顯著處（溫差 ≥2°C、濕差 ≥8%、PM2.5 差 ≥5）</p>
  <div class="chart-head"><h3>🌫️ PM2.5 細懸浮微粒趨勢</h3><span class="unit-badge">單位：µg/m³</span></div>
  <div class="legend">
    <span><i class="line-swatch" style="border-color:var(--c-pm25)"></i>{cur_yr} 現況</span>
    <span><i class="line-swatch line-dashed" style="border-color:var(--c-pm25)"></i>{cur_yr} 未來 72h 預估</span>
    <span><i class="line-swatch line-dotted" style="border-color:var(--hist-line)"></i>{prev_yr} 同期參考</span>
  </div>
  {svg_zoom_pm25}

  <div class="chart-head"><h3>🌡️ 氣溫變化趨勢</h3><span class="unit-badge">單位：°C</span></div>
  <div class="legend">
    <span><i class="line-swatch" style="border-color:var(--c-temp)"></i>{cur_yr} 氣溫現況</span>
    <span><i class="line-swatch line-dashed" style="border-color:var(--c-temp)"></i>{cur_yr} 72h 氣溫預估</span>
    <span><i class="line-swatch line-dotted" style="border-color:var(--hist-line)"></i>{prev_yr} 同期參考</span>
  </div>
  {svg_zoom_t}

  <div class="chart-head"><h3>💧 相對濕度趨勢</h3><span class="unit-badge">單位：%</span></div>
  <div class="legend">
    <span><i class="line-swatch" style="border-color:var(--c-rh)"></i>{cur_yr} 濕度現況</span>
    <span><i class="line-swatch line-dashed" style="border-color:var(--c-rh)"></i>{cur_yr} 72h 濕度預估</span>
    <span><i class="line-swatch line-dotted" style="border-color:var(--hist-line)"></i>{prev_yr} 同期參考</span>
  </div>
  {svg_zoom_rh}
</div>

<details class="hist-box">
  <summary>
    <span>▼ 近 30 天完整現況 ＋ 未來 72h 預估趨勢（{range_label}）</span>
    <span class="hist-hint">點擊展開／收合</span>
  </summary>
  <div class="hist-body">
    <div class="chart-head" style="margin-top:0;"><h3>🌫️ PM2.5 細懸浮微粒趨勢</h3><span class="unit-badge">單位：µg/m³</span></div>
    <div class="legend">
      <span><i class="line-swatch" style="border-color:var(--c-pm25)"></i>{cur_yr} 現況</span>
      <span><i class="line-swatch line-dashed" style="border-color:var(--c-pm25)"></i>{cur_yr} 未來 72h 預估</span>
      <span><i class="line-swatch line-dotted" style="border-color:var(--hist-line)"></i>{prev_yr} 同期參考</span>
    </div>
    {svg_recent_pm25}

    <div class="chart-head"><h3>🌡️ 氣溫變化趨勢</h3><span class="unit-badge">單位：°C</span></div>
    <div class="legend">
      <span><i class="line-swatch" style="border-color:var(--c-temp)"></i>{cur_yr} 氣溫現況</span>
      <span><i class="line-swatch line-dashed" style="border-color:var(--c-temp)"></i>{cur_yr} 72h 氣溫預估</span>
      <span><i class="line-swatch line-dotted" style="border-color:var(--hist-line)"></i>{prev_yr} 同期參考</span>
    </div>
    {svg_recent_t}

    <div class="chart-head"><h3>💧 相對濕度趨勢</h3><span class="unit-badge">單位：%</span></div>
    <div class="legend">
      <span><i class="line-swatch" style="border-color:var(--c-rh)"></i>{cur_yr} 濕度現況</span>
      <span><i class="line-swatch line-dashed" style="border-color:var(--c-rh)"></i>{cur_yr} 72h 濕度預估</span>
      <span><i class="line-swatch line-dotted" style="border-color:var(--hist-line)"></i>{prev_yr} 同期參考</span>
    </div>
    {svg_recent_rh}
  </div>
</details>

{rss_section_html}

<details class="hist-box">
  <summary>
    <span>▼ 歷史資訊（{prev_yr} vs {cur_yr} 年度對照、累積降雨量與月度趨勢）</span>
    <span class="hist-hint">點擊展開／收合</span>
  </summary>
  <div class="hist-body">
    <div class="kpis">
      <div class="kpi"><div class="v">{fmt(kpi['pm25_cur'])}</div><div class="d">{prev_yr}: {fmt(kpi['pm25_prev'])} ({diff_str(kpi['pm25_cur'], kpi['pm25_prev'])})</div><div class="l">年均 PM2.5（模型估算）</div></div>
      <div class="kpi"><div class="v">{fmt(kpi['aqi_cur'])}</div><div class="d">{prev_yr}: {fmt(kpi['aqi_prev'])} ({diff_str(kpi['aqi_cur'], kpi['aqi_prev'])})</div><div class="l">年均 AQI（美國算法・模型估算）</div></div>
      <div class="kpi"><div class="v">{fmt(kpi['t_cur'],'°C')}</div><div class="d">{prev_yr}: {fmt(kpi['t_prev'],'°C')} ({diff_str(kpi['t_cur'], kpi['t_prev'], '°C')})</div><div class="l">年均氣溫</div></div>
      <div class="kpi"><div class="v">{fmt(kpi['rh_cur'],'%')}</div><div class="d">{prev_yr}: {fmt(kpi['rh_prev'],'%')} ({diff_str(kpi['rh_cur'], kpi['rh_prev'], '%')})</div><div class="l">年均濕度</div></div>
      <div class="kpi"><div class="v">{fmt(kpi['rain_cur'],'mm')}</div><div class="d">{prev_yr}: {fmt(kpi['rain_prev'],'mm')} ({diff_str(kpi['rain_cur'], kpi['rain_prev'], 'mm', 0)})</div><div class="l">累積降雨量 ({ytd_label})</div></div>
    </div>

    <h2>2. {prev_yr} vs {cur_yr} 全年月度 PM2.5 趨勢</h2>
    <div class="legend"><span><i class="line-swatch" style="border-color:var(--c-pm25)"></i>{cur_yr}</span><span><i class="line-swatch line-dotted" style="border-color:var(--hist-line)"></i>{prev_yr}</span></div>
    {svg_pm25_yr}

    <h2 style="margin-top:16px;">3. {prev_yr} vs {cur_yr} 全年月度氣溫與濕度趨勢</h2>
    <div class="legend"><span><i class="line-swatch" style="border-color:var(--c-temp)"></i>{cur_yr} 氣溫</span><span><i class="line-swatch line-dotted" style="border-color:var(--hist-line)"></i>{prev_yr} 同期</span></div>
    {svg_temp_yr}
    <div class="legend" style="margin-top:12px;"><span><i class="line-swatch" style="border-color:var(--c-rh)"></i>{cur_yr} 濕度</span><span><i class="line-swatch line-dotted" style="border-color:var(--hist-line)"></i>{prev_yr} 同期</span></div>
    {svg_rh_yr}

    <h2 style="margin-top:16px;">4. {prev_yr} vs {cur_yr} 各月統計對照表（截至 {yday.strftime('%m-%d')}）</h2>
    <div class="table-wrap">
      <table>
        <thead>
          <tr><th>月份</th><th>{prev_yr} PM2.5</th><th>{cur_yr} PM2.5</th><th>{prev_yr} US AQI</th><th>{cur_yr} US AQI</th><th>{prev_yr} 均溫</th><th>{cur_yr} 均溫</th><th>{prev_yr} 濕度</th><th>{cur_yr} 濕度</th><th>{prev_yr} 雨量</th><th>{cur_yr} 雨量</th></tr>
        </thead>
        <tbody>{m_rows}</tbody>
      </table>
    </div>
  </div>
</details>

<details class="hist-box">
  <summary>
    <span>▼ 官方監測與資料來源連結（CWB / CWA、空氣品質監測網）</span>
    <span class="hist-hint">點擊展開／收合</span>
  </summary>
  <div class="link-grid">
    <a class="ext-link" href="https://www.cwa.gov.tw/" target="_blank" rel="noopener noreferrer">
      <span>🌤️ 中央氣象署首頁（CWA / 原 CWB）<span class="ext-sub">https://www.cwa.gov.tw/</span></span>
      <span>↗</span>
    </a>
    <a class="ext-link" href="https://airtw.moenv.gov.tw/" target="_blank" rel="noopener noreferrer">
      <span>🍃 環境部空氣品質監測網（AIRTW）<span class="ext-sub">https://airtw.moenv.gov.tw/</span></span>
      <span>↗</span>
    </a>
  </div>
</details>

<details class="hist-box">
  <summary>
    <span>▼ 技術說明與授權聲明（指標口徑、資料來源、測站座標）</span>
    <span class="hist-hint">點擊展開／收合</span>
  </summary>
  <div class="hist-body">
    <div class="note-box" style="margin-top:0;margin-bottom:12px;">
      • <b>指標口徑與風向說明</b>：上方「即時現況」中的 AQI、PM2.5 與風向（<code>wind_direc</code>）為環境部「{cfg['moenv_station']}」測站實測值{cfg.get('moenv_note','')}（台灣 AQI 計算基準），氣象上「風向＝風從哪裡來」，箭頭指向風吹往的方向；「較昨日同時段」變化量採本系統保留的環境部 48 小時滾動實測快照（與 24 小時前 ±2 小時內測值比對）；「今日天氣與均溫（預報）」、下方歷史趨勢、年均值及「氣溫／濕度較昨日」則採 Open-Meteo / 歐盟 CAMS 全球模式格點估算（空品採 US AQI），兩者計算基準與空間尺度不同，僅供趨勢參考。<br>
      • <b>座標與更新頻率</b>：模型格點採用{cfg['coord_label']}（{cfg['lat']}°N, {cfg['lon']}°E），非個人位置；頁面約每 2 小時自動更新一次，偶爾會延後。若點擊「📍 定位切換」，位置僅於您裝置瀏覽器本機比對最近分頁，不會上傳或儲存。
    </div>
    <div class="license-footer">
      <b>資料來源與授權聲明：</b><br>
      • 氣象預報（<code>{cfg.get('cwa_dataset','F-D0047-065')}</code>）：資料取自 <b>交通部中央氣象署（CWA）開放資料</b>，依 <a href="https://data.gov.tw/license" target="_blank" rel="noopener noreferrer">政府資料開放授權條款第 1 版</a> 授權使用。<br>
      • 測站實測（<code>aqx_p_432</code>）：資料取自 <b>環境部（MOENV）環境資料開放平臺</b>，依 <a href="https://data.gov.tw/license" target="_blank" rel="noopener noreferrer">政府資料開放授權條款第 1 版</a> 授權使用。<br>
      • 歷史氣候與空品模式估算：資料取自 <a href="https://open-meteo.com/" target="_blank" rel="noopener noreferrer">Open-Meteo</a>（依 <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noopener noreferrer">CC BY 4.0</a> 授權）；其中空氣品質歷史與預報資料源自 <b>歐盟 Copernicus 大氣監測服務（CAMS）</b> 全球模式。<br>
      • 在地活動與民生快訊：{"整合 <b>Google 新聞 RSS</b> 與各媒體公開 RSS（屏東東港、大鵬灣與鄰近高屏生活圈之在地活動與民生快訊，僅顯示清洗後標題並連回原文，著作權屬各原發布媒體）。" if cfg["id"] == "donggang" else "整合 <b>Google 新聞 RSS</b>、<b>中央社、自由時報、ETtoday、Newtalk、中華日報、台灣線報、焦點傳媒</b>公開 RSS（僅顯示清洗後標題並連回原文，著作權屬各原發布媒體）、<b>高雄旅遊網開放資料</b>（<code>EventNgisXML</code>）及 <b>高雄市政府市政新聞開放資料</b>（依 <a href=\"https://data.gov.tw/license\" target=\"_blank\" rel=\"noopener noreferrer\">政府資料開放授權條款第 1 版</a> 授權使用）。"}
    </div>
  </div>
</details>

<script>
const MODES = ["auto", "light", "dark"];
const LABELS = {{ auto: "🌓 主題：自動", light: "☀️ 主題：淺色", dark: "🌙 主題：深色" }};
function applyTheme(mode) {{
  const root = document.documentElement;
  if (mode === "auto") root.removeAttribute("data-theme");
  else root.setAttribute("data-theme", mode);
  document.getElementById("themeBtn").textContent = LABELS[mode];
}}
function cycleTheme() {{
  const cur = localStorage.getItem("themeMode") || "auto";
  const next = MODES[(MODES.indexOf(cur) + 1) % MODES.length];
  localStorage.setItem("themeMode", next);
  applyTheme(next);
}}
applyTheme(localStorage.getItem("themeMode") || "auto");
document.querySelectorAll(".chart-scroll").forEach(el => {{ el.scrollLeft = el.scrollWidth; }});

{news_ui.READ_JS}
let rssMode = "local";
const RSS_ALL = Array.from(document.querySelectorAll("#rssList .rss-item"));
const RSS_CAP = {{ local: 10, event: 12, notice: 12, all: 25 }};
function drawRss() {{
  const list = document.getElementById("rssList");
  if (!list) return;
  const oldBox = document.getElementById("oldBox"), readBox = document.getElementById("readBox");
  const groups = {{ fresh: [], old: [], read: [] }};
  RSS_ALL.forEach(el => {{
    const d = el.dataset;
    const match = rssMode === "all" || (rssMode === "local" && d.local === "1")
      || (rssMode === "event" && d.cat === "event") || (rssMode === "notice" && d.life === "1");
    const seen = NewsRead.has(d.k);
    el.classList.toggle("is-read", seen);
    if (match) groups[seen ? "read" : (d.old === "1" ? "old" : "fresh")].push(el);
  }});
  groups.fresh = groups.fresh.slice(0, RSS_CAP[rssMode]);
  list.replaceChildren(...groups.fresh);
  document.getElementById("rssEmpty").hidden = groups.fresh.length > 0;
  [[oldBox, groups.old], [readBox, groups.read]].forEach(([box, els]) => {{
    box.hidden = !els.length;
    box.querySelector("summary span").textContent = els.length;
    box.querySelector(".rss-list").replaceChildren(...els);
  }});
  document.getElementById("clearRead").hidden = !NewsRead.size();
}}
function filterRss(mode, btn) {{
  document.querySelectorAll(".rss-tabs .rtab").forEach(b => b.classList.remove("active"));
  if (btn) btn.classList.add("active");
  rssMode = mode;
  drawRss();
}}
function markAllRead() {{
  NewsRead.add(Array.from(document.querySelectorAll("#rssList .rss-item")).map(el => el.dataset.k));
  drawRss();
}}
function clearRead() {{ NewsRead.clear(); drawRss(); }}
drawRss();
NewsRead.watch(".rss-item");
const navOn = document.querySelector(".nav-pill.active");
if (navOn) navOn.parentElement.scrollLeft = navOn.offsetLeft - 60;

(function checkStale() {{
  const buildMs = {build_ts_ms};
  const ageHrs = (Date.now() - buildMs) / 3600000;
  if (ageHrs > 6) {{
    const el = document.getElementById("staleBanner");
    el.style.display = "block";
    el.innerHTML = "⚠️ <b>資料可能不是最新</b>：本頁已有 " + Math.floor(ageHrs) + " 小時沒有更新（最後更新：{build_time_str}），即時數值與預報可能和現在有落差。出門前請以 "
      + '<a href="https://www.cwa.gov.tw/" target="_blank" rel="noopener noreferrer">中央氣象署</a>、'
      + '<a href="https://airtw.moenv.gov.tw/" target="_blank" rel="noopener noreferrer">環境部空氣品質監測網</a> 的最新資訊為準。';
  }}
}})();

function detectNearest() {{
  const btn = document.getElementById("geoBtn");
  if (!navigator.geolocation) {{
    btn.textContent = "❌ 裝置不支援定位";
    return;
  }}
  btn.textContent = "⏳ 定位中...";
  navigator.geolocation.getCurrentPosition(
    pos => {{
      const lat = pos.coords.latitude;
      const lon = pos.coords.longitude;
      const targets = {geo_targets};
      let best = targets[0], bestD = Infinity;
      targets.forEach(t => {{
        const dLat = (lat - t.lat);
        const dLon = (lon - t.lon) * Math.cos(lat * Math.PI / 180);
        const d = dLat * dLat + dLon * dLon;
        if (d < bestD) {{ bestD = d; best = t; }}
      }});
      if (best.id === "{cfg['id']}") {{
        btn.textContent = "✅ 已在最近區（" + best.title + "）";
        setTimeout(() => {{ btn.textContent = "📍 定位切換"; }}, 3000);
      }} else {{
        window.location.href = best.file;
      }}
    }},
    () => {{
      btn.textContent = "⚠️ 定位未授權";
      setTimeout(() => {{ btn.textContent = "📍 定位切換"; }}, 3000);
    }},
    {{ enableHighAccuracy: false, timeout: 8000, maximumAge: 300000 }}
  );
}}
</script>
</body>
</html>"""
    out_path = os.path.join(OUT_DIR, cfg["filename"])
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"Generated {out_path} (errors={len(errors)})")

    # Trial page (dist/beta/). Isolated: any failure here leaves the page above untouched.
    try:
        import beta_page
        try:
            wind_diff_yday = round(float(rt_wind) - yday_snap["wind"], 1) if (yday_snap and yday_snap.get("wind") is not None) else None
        except (TypeError, ValueError):
            wind_diff_yday = None
        beta_page.write_district_page(OUT_DIR, {
            "cfg": cfg, "districts": DISTRICTS, "errors": errors,
            "build_time_str": build_time_str, "rt_time": rt_time,
            "rt_aqi": rt_aqi, "rt_status": rt_status, "rt_pm25": rt_pm25, "rt_pm25_avg": rt_pm25_avg,
            "rt_wind": rt_wind, "rt_wind_dir": rt_wind_dir,
            "aqi_color": aqi_color, "aqi_pct": aqi_pct,
            "aqi_diff_yday": aqi_diff_yday, "pm25_diff_yday": pm25_diff_yday, "wind_diff_yday": wind_diff_yday,
            "today_wx": today_wx, "today_pop": today_pop, "today_t": today_t,
            "today_t_min": today_t_min, "today_t_max": today_t_max, "today_rh": today_rh,
            "t_diff_yday": t_diff_yday, "rh_diff_yday": rh_diff_yday,
            "wx_icon_html": wx_icon_html, "drop_icon_html": drop_icon_html,
            "zoom": {
                "labels": z_mds, "today_idx": z_fc_idx,
                "pm25_obs": r_pm25_obs[z_start:], "pm25_fc": r_pm25_fc[z_start:], "pm25_prev": r_pm25_prev[z_start:],
                "t_obs": r_t_obs[z_start:], "t_fc": r_t_fc[z_start:], "t_prev": r_t_prev[z_start:],
                "rh_obs": r_rh_obs[z_start:], "rh_fc": r_rh_fc[z_start:], "rh_prev": r_rh_prev[z_start:],
            },
        })
    except Exception as e:
        print(f"WARN: beta page for {cfg['id']} failed: {type(e).__name__}: {e}", file=sys.stderr)
        with open(out_path, "w", encoding="utf-8") as f:  # no new-version page this time: do not link to a 404
            f.write(html.replace(switch_html, ""))
    try:
        import beta_page
        beta_page.write_news_page(OUT_DIR, {
            "cfg": cfg, "districts": DISTRICTS, "build_time_str": build_time_str,
            "news_ranked": rss_pipeline.sort_items_for_district(rss_items, cfg["id"]),
        })
    except Exception as e:
        print(f"WARN: beta news page for {cfg['id']} failed: {type(e).__name__}: {e}", file=sys.stderr)
    return errors


def main():
    now_dt = datetime.now(TZ)
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(os.path.join(OUT_DIR, ".nojekyll"), "w", encoding="utf-8") as f:
        f.write("")

    moenv_all = {}
    moenv_ok = True
    try:
        moenv_all = fetch_moenv_all()
    except Exception as e:
        moenv_ok = False
        print(f"WARN: MOENV fetch failed: {type(e).__name__}", file=sys.stderr)

    moenv_hist = update_moenv_history(moenv_all, now_dt)

    rss_items, rss_errs = [], []
    try:
        rss_items, rss_errs = rss_pipeline.run_pipeline(now_dt.date())
    except Exception as e:
        print(f"WARN: RSS pipeline failed: {type(e).__name__}", file=sys.stderr)

    all_errors = []
    om_cache = load_om_cache()
    for cfg in DISTRICTS:
        errs = build_district_page(cfg, moenv_all, moenv_hist, rss_items, now_dt, om_cache)
        all_errors.extend(errs)
    try:
        with open(OM_CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(om_cache, f, ensure_ascii=False)
    except OSError as e:
        print(f"WARN: failed to save openmeteo_cache.json: {e}", file=sys.stderr)

    # Only fail the workflow if all major sources failed on every district
    if not moenv_ok and len(all_errors) >= len(DISTRICTS) * 3:
        raise SystemExit("All data sources failed; aborting deploy.")


if __name__ == "__main__":
    main()
