"""Generate Linyuan Air Quality + Weather (Temp/Humidity) HTML Dashboard for GitHub Pages."""
import json
import os
import sys
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import datetime, timedelta, timezone

TZ = timezone(timedelta(hours=8))
LAT, LON = 22.509736, 120.38671
STATION_NAME = "林園"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(BASE_DIR, "dist")
HTML_OUT = os.path.join(OUT_DIR, "index.html")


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


def fetch_json(url):
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=45) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_moenv_realtime():
    key = get_env("MOENV_API_KEY")
    if not key:
        return None
    params = urllib.parse.urlencode({"api_key": key, "format": "json", "limit": "200"})
    data = fetch_json(f"https://data.moenv.gov.tw/api/v2/aqx_p_432?{params}")
    recs = data if isinstance(data, list) else data.get("records", [])
    for r in recs:
        if r.get("sitename") == STATION_NAME:
            return r
    return None


def fetch_cwa_72h():
    key = get_env("CWA_API_KEY")
    if not key:
        return []
    params = urllib.parse.urlencode({"Authorization": key, "LocationName": "林園區", "format": "JSON"})
    data = fetch_json(f"https://opendata.cwa.gov.tw/api/v1/rest/datastore/F-D0047-065?{params}")
    loc = data["records"]["Locations"][0]["Location"][0]
    elems = {we["ElementName"]: we["Time"] for we in loc["WeatherElement"]}
    daily = defaultdict(lambda: {"t": [], "rh": []})
    for item in elems.get("溫度", []):
        d = item["DataTime"][:10]
        daily[d]["t"].append(float(item["ElementValue"][0]["Temperature"]))
    for item in elems.get("相對濕度", []):
        d = item["DataTime"][:10]
        daily[d]["rh"].append(float(item["ElementValue"][0]["RelativeHumidity"]))
    out = []
    for d in sorted(daily.keys()):
        ts, rhs = daily[d]["t"], daily[d]["rh"]
        out.append({
            "date": d,
            "t_avg": round(sum(ts) / len(ts), 1) if ts else None,
            "t_min": round(min(ts), 1) if ts else None,
            "t_max": round(max(ts), 1) if ts else None,
            "rh_avg": round(sum(rhs) / len(rhs), 1) if rhs else None,
        })
    return out


def fetch_weather_daily(start_date, end_date):
    url = (
        f"https://archive-api.open-meteo.com/v1/archive"
        f"?latitude={LAT}&longitude={LON}"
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


def fetch_aq_daily(start_date, end_date):
    url = (
        f"https://air-quality-api.open-meteo.com/v1/air-quality"
        f"?latitude={LAT}&longitude={LON}"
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


def avg(vals):
    v = [x for x in vals if x is not None]
    return round(sum(v) / len(v), 1) if v else None


def delta_pill(diff, unit, invert_good=False):
    if diff is None:
        return ""
    if abs(diff) < 0.05:
        return '<span class="pill pill-neutral">持平</span>'
    is_up = diff > 0
    arrow = "▲" if is_up else "▼"
    if invert_good:
        cls = "pill-warn" if is_up else "pill-good"
    else:
        cls = "pill-info"
    return f'<span class="pill {cls}">{arrow} {diff:+.1f}{unit}</span>'


def svg_chart(labels, obs_cur, hist_prev, y_min, y_max, unit, color_main="#2563eb", fc_cur=None, fc_start_idx=None):
    W, H = 920, 270
    PL, PR, PT, PB = 52, 20, 26, 40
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
            f'<text x="{fx + fw/2:.1f}" y="{PT + 14}" text-anchor="middle" '
            f'font-size="11" font-weight="600" fill="{color_main}">72h 預估趨勢</text>'
        )

    for k in range(5):
        v = y_min + (y_max - y_min) * k / 4
        y = yp(v)
        parts.append(f'<line x1="{PL}" y1="{y:.1f}" x2="{W-PR}" y2="{y:.1f}" stroke="var(--grid)" stroke-width="1"/>')
        parts.append(f'<text x="{PL-6}" y="{y+4:.1f}" text-anchor="end" font-size="11" fill="var(--muted)">{v:.0f}{unit}</text>')

    step_x = 1 if n <= 14 else max(1, n // 9)
    for i, lbl in enumerate(labels):
        if i % step_x == 0 or i == n - 1:
            x = xp(i)
            parts.append(f'<text x="{x:.1f}" y="{H-PB+18}" text-anchor="middle" font-size="10.5" fill="var(--muted)">{lbl}</text>')

    def draw_line(vals, color, dash="", width=2.6, hollow=False):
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
                sw = ' stroke-width="2"' if hollow else ""
                parts.append(
                    f'<circle cx="{xp(i):.1f}" cy="{yp(v):.1f}" r="3.4" fill="{fill}" stroke="{color}"{sw}>'
                    f'<title>{labels[i]}: {v}{unit}</title></circle>'
                )

    draw_line(hist_prev, "var(--hist-line)", 'stroke-dasharray="2,3"', 1.9, hollow=False)
    draw_line(obs_cur, color_main, "", 2.8, hollow=False)
    if fc_cur is not None:
        draw_line(fc_cur, color_main, 'stroke-dasharray="7,4"', 2.8, hollow=True)

    return f'<svg viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg">{"".join(parts)}</svg>'


def main():
    today = datetime.now(TZ).date()
    yday = today - timedelta(days=1)
    cur_yr = today.year
    prev_yr = cur_yr - 1
    today_s = today.isoformat()
    yday_s = yday.isoformat()
    fc_end_s = (today + timedelta(days=3)).isoformat()
    prev_yday_s = f"{prev_yr}-{yday.strftime('%m-%d')}"

    print(f"Building dashboard for {today_s} (comparing {prev_yr} vs {cur_yr})...")
    moenv_rt = fetch_moenv_realtime()
    cwa_72h = fetch_cwa_72h()
    wx_all = fetch_weather_daily(f"{prev_yr}-01-01", yday_s)
    aq_all = fetch_aq_daily(f"{prev_yr}-01-01", fc_end_s)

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

    kpi = {
        "t_prev": avg([x["t_mean"] for x in ytd_prev_wx]),
        "t_cur": avg([x["t_mean"] for x in ytd_cur_wx]),
        "rh_prev": avg([x["rh_mean"] for x in ytd_prev_wx]),
        "rh_cur": avg([x["rh_mean"] for x in ytd_cur_wx]),
        "rain_prev": round(sum(x["rain"] for x in ytd_prev_wx), 0),
        "rain_cur": round(sum(x["rain"] for x in ytd_cur_wx), 0),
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

    fc_start_idx = recent_mds.index(yday.strftime("%m-%d"))

    r_pm25_obs, r_pm25_fc, r_pm25_prev = [], [], []
    r_rh_obs, r_rh_fc, r_rh_prev = [], [], []
    r_t_obs, r_t_fc, r_t_prev = [], [], []
    cwa_map = {x["date"]: x for x in cwa_72h}

    for i, md in enumerate(recent_mds):
        # Handle year boundary cleanly if today is in January
        d_cur_obj = (today - timedelta(days=29)) + timedelta(days=i)
        k_cur = d_cur_obj.isoformat()
        k_prev = f"{d_cur_obj.year - 1}-{md}"

        r_pm25_prev.append(aq_all.get(k_prev, {}).get("pm25"))
        r_rh_prev.append(wx_all.get(k_prev, {}).get("rh_mean"))
        r_t_prev.append(wx_all.get(k_prev, {}).get("t_mean"))

        pm_v = aq_all.get(k_cur, {}).get("pm25")
        rh_v = wx_all.get(k_cur, {}).get("rh_mean")
        t_v = wx_all.get(k_cur, {}).get("t_mean")
        if rh_v is None and k_cur in cwa_map:
            rh_v = cwa_map[k_cur]["rh_avg"]
        if t_v is None and k_cur in cwa_map:
            t_v = cwa_map[k_cur]["t_avg"]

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

    svg_pm25_yr = svg_chart(m_labels, m_cur_pm25, m_prev_pm25, 0, 40, " μg/m³", "var(--c-pm25)")
    svg_temp_yr = svg_chart(m_labels, m_cur_t, m_prev_t, 15, 35, "°C", "var(--c-temp)")
    svg_rh_yr = svg_chart(m_labels, m_cur_rh, m_prev_rh, 60, 90, "%", "var(--c-rh)")

    rt_aqi = moenv_rt.get("aqi", "-") if moenv_rt else "-"
    rt_status = moenv_rt.get("status", "-") if moenv_rt else "-"
    rt_pm25 = moenv_rt.get("pm2.5", "-") if moenv_rt else "-"
    rt_pm10 = moenv_rt.get("pm10", "-") if moenv_rt else "-"
    rt_time = moenv_rt.get("publishtime", today_s) if moenv_rt else today_s
    rt_wind = moenv_rt.get("wind_speed", "-") if moenv_rt else "-"

    today_cwa = cwa_map.get(today_s, {})
    today_t = today_cwa.get("t_avg")
    today_rh = today_cwa.get("rh_avg")
    yday_t = wx_all.get(yday_s, {}).get("t_mean")
    yday_rh = wx_all.get(yday_s, {}).get("rh_mean")
    yday_pm25 = aq_all.get(yday_s, {}).get("pm25")

    try:
        pm25_diff_yday = round(float(rt_pm25) - float(yday_pm25), 1)
    except Exception:
        pm25_diff_yday = None
    t_diff_yday = round(today_t - yday_t, 1) if (today_t is not None and yday_t is not None) else None
    rh_diff_yday = round(today_rh - yday_rh, 1) if (today_rh is not None and yday_rh is not None) else None

    m_rows = ""
    for i, lbl in enumerate(m_labels):
        fmt = lambda v, s="": f"{v}{s}" if v is not None else "-"
        m_rows += (
            f"<tr><td>{lbl}</td>"
            f"<td>{fmt(m_prev_pm25[i])}</td><td><b>{fmt(m_cur_pm25[i])}</b></td>"
            f"<td>{fmt(m_prev_aqi[i])}</td><td><b>{fmt(m_cur_aqi[i])}</b></td>"
            f"<td>{fmt(m_prev_t[i],'°C')}</td><td><b>{fmt(m_cur_t[i],'°C')}</b></td>"
            f"<td>{fmt(m_prev_rh[i],'%')}</td><td><b>{fmt(m_cur_rh[i],'%')}</b></td>"
            f"<td>{fmt(m_prev_rain[i])}</td><td><b>{fmt(m_cur_rain[i])}</b></td></tr>\n"
        )

    range_label = f"{recent_mds[0]} ～ {recent_mds[-1]}"
    ytd_label = f"01-01 ～ {yday.strftime('%m-%d')}"

    html = f"""<!DOCTYPE html>
<html lang="zh-TW">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>高雄市林園區 {prev_yr} vs {cur_yr} 空品與天氣溫濕度趨勢</title>
<style>
  :root {{
    --bg: #f1f5f9;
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
  .header-row {{
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 12px;
    flex-wrap: wrap;
    margin-bottom: 12px;
  }}
  h1 {{ font-size: 20px; margin: 0 0 4px; line-height: 1.3; }}
  h2 {{ font-size: 16px; margin: 0 0 10px; line-height: 1.35; }}
  .sub {{ color: var(--muted); font-size: 12.5px; margin: 0; line-height: 1.45; }}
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
    font-size: 12px;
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
  @media (max-width: 720px) {{
    body {{ margin: 10px auto; padding: 0 10px 20px; }}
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
<div class="card live-card">
  <div class="header-row">
    <div>
      <h1>高雄市林園區 空品與天氣溫濕度趨勢</h1>
      <p class="sub">更新時間：{rt_time}｜MOENV 林園測站 ＋ CWA 72h 預報 ＋ Open-Meteo</p>
    </div>
    <button class="theme-btn" id="themeBtn" onclick="cycleTheme()">🌓 主題：自動</button>
  </div>
  <div class="live-badge"><span class="live-dot"></span> 即時現況(對比昨日均值)</div>
  <div class="live-grid">
    <div class="live-item">
      <div class="l">即時 AQI（{rt_status}）</div>
      <div class="v">{rt_aqi}</div>
      <div class="sub-v">PM10: {rt_pm10} ｜ 風速 {rt_wind} m/s</div>
    </div>
    <div class="live-item">
      <div class="l">即時 PM2.5</div>
      <div class="v" style="color:var(--c-pm25)">{rt_pm25} <span style="font-size:13px">μg/m³</span></div>
      {delta_pill(pm25_diff_yday, " μg/m³", invert_good=True)}
    </div>
    <div class="live-item">
      <div class="l">今日氣溫（CWA）</div>
      <div class="v" style="color:var(--c-temp)">{today_t if today_t is not None else '-'}°C</div>
      {delta_pill(t_diff_yday, "°C")}
    </div>
    <div class="live-item">
      <div class="l">今日相對濕度（CWA）</div>
      <div class="v" style="color:var(--c-rh)">{today_rh if today_rh is not None else '-'}%</div>
      {delta_pill(rh_diff_yday, "%")}
    </div>
  </div>
</div>

<div class="card">
  <h2>1. 近 30 天現況 ＋ 未來 72h 預估趨勢（{range_label}）</h2>
  <div class="legend">
    <span><i class="line-swatch" style="border-color:var(--c-pm25)"></i>{cur_yr} 現況</span>
    <span><i class="line-swatch line-dashed" style="border-color:var(--c-pm25)"></i>{cur_yr} 未來 72h 預估</span>
    <span><i class="line-swatch line-dotted" style="border-color:var(--hist-line)"></i>{prev_yr} 同期歷史</span>
  </div>
  {svg_recent_pm25}

  <div class="legend" style="margin-top:12px;">
    <span><i class="line-swatch" style="border-color:var(--c-temp)"></i>{cur_yr} 氣溫現況</span>
    <span><i class="line-swatch line-dashed" style="border-color:var(--c-temp)"></i>{cur_yr} 72h 氣溫預估（CWA）</span>
    <span><i class="line-swatch line-dotted" style="border-color:var(--hist-line)"></i>{prev_yr} 同期歷史</span>
  </div>
  {svg_recent_t}

  <div class="legend" style="margin-top:12px;">
    <span><i class="line-swatch" style="border-color:var(--c-rh)"></i>{cur_yr} 濕度現況</span>
    <span><i class="line-swatch line-dashed" style="border-color:var(--c-rh)"></i>{cur_yr} 72h 濕度預估（CWA）</span>
    <span><i class="line-swatch line-dotted" style="border-color:var(--hist-line)"></i>{prev_yr} 同期歷史</span>
  </div>
  {svg_recent_rh}
</div>

<details class="hist-box">
  <summary>
    <span>▼ 歷史資訊（{prev_yr} vs {cur_yr} 年度對照、累積降雨量與月度趨勢）</span>
    <span class="hist-hint">點擊展開／收合</span>
  </summary>
  <div class="hist-body">
    <div class="kpis">
      <div class="kpi"><div class="v">{kpi['pm25_cur']}</div><div class="d">{prev_yr}: {kpi['pm25_prev']} ({kpi['pm25_cur']-kpi['pm25_prev']:+.1f})</div><div class="l">年均 PM2.5 (μg/m³)</div></div>
      <div class="kpi"><div class="v">{kpi['aqi_cur']}</div><div class="d">{prev_yr}: {kpi['aqi_prev']} ({kpi['aqi_cur']-kpi['aqi_prev']:+.1f})</div><div class="l">年均 US AQI</div></div>
      <div class="kpi"><div class="v">{kpi['t_cur']}°C</div><div class="d">{prev_yr}: {kpi['t_prev']}°C ({kpi['t_cur']-kpi['t_prev']:+.1f})</div><div class="l">年均氣溫</div></div>
      <div class="kpi"><div class="v">{kpi['rh_cur']}%</div><div class="d">{prev_yr}: {kpi['rh_prev']}% ({kpi['rh_cur']-kpi['rh_prev']:+.1f})</div><div class="l">年均相對濕度</div></div>
      <div class="kpi"><div class="v">{kpi['rain_cur']:.0f}mm</div><div class="d">{prev_yr}: {kpi['rain_prev']:.0f}mm ({kpi['rain_cur']-kpi['rain_prev']:+.0f})</div><div class="l">累積降雨量 ({ytd_label})</div></div>
    </div>

    <h2>2. {prev_yr} vs {cur_yr} 全年月度 PM2.5 歷史趨勢</h2>
    <div class="legend"><span><i class="line-swatch" style="border-color:var(--c-pm25)"></i>{cur_yr}</span><span><i class="line-swatch line-dotted" style="border-color:var(--hist-line)"></i>{prev_yr}</span></div>
    {svg_pm25_yr}

    <h2 style="margin-top:16px;">3. {prev_yr} vs {cur_yr} 全年月度氣溫與相對濕度歷史趨勢</h2>
    <div class="legend"><span><i class="line-swatch" style="border-color:var(--c-temp)"></i>{cur_yr} 氣溫</span><span><i class="line-swatch line-dotted" style="border-color:var(--hist-line)"></i>{prev_yr} 同期</span></div>
    {svg_temp_yr}
    <div class="legend" style="margin-top:12px;"><span><i class="line-swatch" style="border-color:var(--c-rh)"></i>{cur_yr} 濕度</span><span><i class="line-swatch line-dotted" style="border-color:var(--hist-line)"></i>{prev_yr} 同期</span></div>
    {svg_rh_yr}

    <h2 style="margin-top:16px;">4. {prev_yr} vs {cur_yr} 各月統計對照表（截至 {yday.strftime('%m-%d')}）</h2>
    <div class="table-wrap">
      <table>
        <thead>
          <tr><th>月份</th><th>{prev_yr} PM2.5</th><th>{cur_yr} PM2.5</th><th>{prev_yr} AQI</th><th>{cur_yr} AQI</th><th>{prev_yr} 均溫</th><th>{cur_yr} 均溫</th><th>{prev_yr} 濕度</th><th>{cur_yr} 濕度</th><th>{prev_yr} 雨量</th><th>{cur_yr} 雨量</th></tr>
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
</script>
</body>
</html>"""
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(HTML_OUT, "w", encoding="utf-8") as f:
        f.write(html)
    with open(os.path.join(OUT_DIR, ".nojekyll"), "w", encoding="utf-8") as f:
        f.write("")

    print("Generated:", HTML_OUT)


if __name__ == "__main__":
    main()
