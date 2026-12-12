"""Trial (beta) page: liquid / embossed redesign, written to dist/beta/.

update.py calls write_district_page() after each original page is written,
inside try/except, so any problem here never affects the original pages.
Uses only values update.py has already computed; fetches nothing itself.
"""
import html as htmlmod
import os
import shutil

BETA_DIR_NAME = "beta"
ASSET_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "beta_assets")

WIND_ALERT_MS = 2.0  # show the wind note when today differs from yesterday by >= 2 m/s

CSS = """
:root{
  --bg:#dfe9f3;--text:#0f172a;--muted:#64748b;--link:#2563eb;
  --glass:rgba(255,255,255,0.55);--glass-border:rgba(255,255,255,0.75);
  --glass-shadow:inset 0 1px 0 rgba(255,255,255,0.95),inset 0 -10px 20px rgba(37,99,235,0.05),0 14px 34px rgba(15,23,42,0.10);
  --emboss:#eef3f8;--emboss-shadow:7px 7px 16px rgba(148,163,184,0.45),-7px -7px 16px rgba(255,255,255,0.95),inset 0 1px 0 #fff;
  --emboss-press:inset 5px 5px 12px rgba(148,163,184,0.45),inset -5px -5px 12px rgba(255,255,255,0.9);
  --bar:rgba(255,255,255,0.45);--bar-border:rgba(255,255,255,0.7);
  --btn:#ffffff;--btn-border:#e2e8f0;--btn-on:#2563eb;--divider:#eef2f6;
  --bg-image:url(bg.jpg);--blob-op:0.55;--b1:#93c5fd;--b2:#5eead4;--b3:#c4b5fd;--b4:#7dd3fc;
  --c-pm25:#c2410c;--c-temp:#b45309;--c-rh:#1d4ed8;--c-prev:#94a3b8;
  --band-good:#dcfce7;--band-mid:#fef3c7;--band-bad:#ffedd5;--band-humid:#dbeafe;
  --ref:rgba(100,116,139,0.5);--dot-fill:#ffffff;--halo:rgba(255,255,255,0.85);--axis:#94a3b8;
  --pill-up-bg:rgba(249,115,22,0.14);--pill-up:#c2410c;
  --pill-down-bg:rgba(34,197,94,0.16);--pill-down:#15803d;
  --pill-flat-bg:rgba(148,163,184,0.18);--pill-flat:#475569;
  --pill-info-bg:rgba(59,130,246,0.12);--pill-info:#1d4ed8;
  --alert-bg:rgba(234,179,8,0.14);--alert:#92400e;
  --err-bg:rgba(239,68,68,0.12);--err:#b91c1c;
}
@media (prefers-color-scheme: dark){
  :root{
    --bg:#0b1220;--text:#e2e8f0;--muted:#94a3b8;--link:#60a5fa;
    --glass:rgba(15,23,42,0.58);--glass-border:rgba(148,163,184,0.18);
    --glass-shadow:inset 0 1px 0 rgba(255,255,255,0.08),inset 0 -10px 24px rgba(59,130,246,0.08),0 16px 38px rgba(0,0,0,0.45);
    --emboss:#152033;--emboss-shadow:7px 7px 16px rgba(0,0,0,0.55),-6px -6px 14px rgba(148,163,184,0.06),inset 0 1px 0 rgba(255,255,255,0.07);
    --emboss-press:inset 5px 5px 12px rgba(0,0,0,0.55),inset -4px -4px 10px rgba(148,163,184,0.06);
    --bar:rgba(11,18,32,0.6);--bar-border:rgba(148,163,184,0.15);
    --btn:#1e293b;--btn-border:#334155;--btn-on:#3b82f6;--divider:rgba(148,163,184,0.16);
    --bg-image:linear-gradient(rgba(11,18,32,0.80),rgba(11,18,32,0.80)),url(bg.jpg);
    --blob-op:0.45;--b1:#1d4ed8;--b2:#0f766e;--b3:#6d28d9;--b4:#0369a1;
    --c-pm25:#fb923c;--c-temp:#fbbf24;--c-rh:#60a5fa;--c-prev:#64748b;
    --band-good:rgba(34,197,94,0.12);--band-mid:rgba(234,179,8,0.13);--band-bad:rgba(249,115,22,0.14);--band-humid:rgba(59,130,246,0.16);
    --ref:rgba(148,163,184,0.45);--dot-fill:#0b1220;--halo:rgba(11,18,32,0.85);--axis:#475569;
    --pill-up-bg:rgba(249,115,22,0.2);--pill-up:#fdba74;
    --pill-down-bg:rgba(34,197,94,0.18);--pill-down:#4ade80;
    --pill-flat-bg:rgba(148,163,184,0.18);--pill-flat:#cbd5e1;
    --pill-info-bg:rgba(59,130,246,0.2);--pill-info:#93c5fd;
    --alert-bg:rgba(234,179,8,0.16);--alert:#fde68a;
    --err-bg:rgba(239,68,68,0.18);--err:#fca5a5;
  }
}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font-family:-apple-system,BlinkMacSystemFont,"Microsoft JhengHei","Segoe UI",sans-serif}
a{color:var(--link)}
.bgimg{position:fixed;inset:0;background:var(--bg-image) center bottom/cover no-repeat;z-index:-2}
.blobs{position:fixed;inset:0;width:100%;height:100%;pointer-events:none;z-index:-1;opacity:var(--blob-op)}
.wrap{max-width:1080px;margin:0 auto;padding:0 12px 32px}
.topbar{position:sticky;top:0;z-index:5;background:var(--bar);backdrop-filter:blur(16px);-webkit-backdrop-filter:blur(16px);border-bottom:1px solid var(--bar-border);padding:8px 10px;margin:0 -12px 14px;display:flex;gap:6px;flex-wrap:wrap}
.tab{display:inline-flex;align-items:center;min-height:36px;text-decoration:none;background:var(--btn);color:var(--text);border:1px solid var(--btn-border);border-radius:999px;padding:0 12px;font-size:13px;font-weight:600}
.tab.on{background:var(--btn-on);border-color:var(--btn-on);color:#fff}
.trial{font-size:12.5px;color:var(--muted);margin:0 4px 12px}
.glass{position:relative;overflow:hidden;background:var(--glass);backdrop-filter:blur(18px) saturate(160%);-webkit-backdrop-filter:blur(18px) saturate(160%);border:1px solid var(--glass-border);box-shadow:var(--glass-shadow);border-radius:30px;padding:22px 22px 44px;margin-bottom:20px}
.emboss{background:var(--emboss);box-shadow:var(--emboss-shadow)}
h1{font-size:20px;margin:0 0 4px}
h2{font-size:17px;margin:0}
.meta{color:var(--muted);font-size:12.5px;margin:0 0 10px}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:10px}
.card{border-radius:22px;padding:16px 12px;text-align:center}
.lbl{font-size:12px;color:var(--muted)}
.big{font-size:30px;font-weight:800}
.big small{font-size:13px}
.sub{font-size:12px;color:var(--muted)}
.hi-icon{width:52px;height:52px;display:block;margin:2px auto 4px}
.aqibar{position:relative;height:7px;border-radius:999px;max-width:150px;margin:6px auto 4px;background:linear-gradient(90deg,#22c55e 0%,#eab308 35%,#ef4444 70%,#9333ea 100%)}
.aqibar i{position:absolute;top:-3px;width:4px;height:13px;background:var(--text);border-radius:2px}
.pill{display:inline-block;margin-top:5px;font-size:11px;font-weight:700;padding:2px 7px;border-radius:999px}
.pill-up{background:var(--pill-up-bg);color:var(--pill-up)}
.pill-down{background:var(--pill-down-bg);color:var(--pill-down)}
.pill-flat{background:var(--pill-flat-bg);color:var(--pill-flat)}
.pill-info{background:var(--pill-info-bg);color:var(--pill-info)}
.windnote{margin-top:8px;font-size:12px;line-height:1.45;font-weight:600;padding:6px 10px;border-radius:12px;background:var(--alert-bg);color:var(--alert)}
.errnote{font-size:12.5px;padding:8px 12px;border-radius:14px;background:var(--err-bg);color:var(--err);margin:0 0 10px}
.wave{position:absolute;left:0;right:0;bottom:0;width:100%;height:34px;pointer-events:none}
.trend-head{display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:4px}
.prevbtn{min-height:36px;border-radius:999px;border:1px solid var(--btn-border);background:var(--btn);color:var(--text);padding:0 12px;font:inherit;font-size:12.5px;cursor:pointer}
body.show-prev .prevbtn{background:var(--pill-info-bg)}
.cap{color:var(--muted);font-size:11.5px;margin:0 0 6px}
.row{display:grid;grid-template-columns:1fr;gap:6px;padding:12px 0;border-top:1px solid var(--divider)}
.row-h{display:flex;flex-wrap:wrap;align-items:baseline;gap:4px 12px}
.row-n{font-size:14px;font-weight:700;color:var(--muted)}
.row-v{font-size:22px;font-weight:800}
.row-v small{font-size:12px;font-weight:600;color:var(--muted)}
.row svg{width:100%;height:auto;display:block}
.row text{fill:var(--muted);paint-order:stroke;stroke:var(--halo);stroke-width:5px;stroke-linejoin:round}
.row text.strong{fill:var(--text);font-weight:700}
.prev-line{display:none}
body.show-prev .prev-line{display:inline}
.linkrow{display:flex;align-items:center;gap:14px;text-decoration:none;color:var(--text);border-radius:999px;padding:16px 24px;margin-bottom:14px}
.linkrow b{font-size:16px}
.linkrow span.d{display:block;font-size:12.5px;color:var(--muted);margin-top:3px}
.foot{font-size:12px;color:var(--muted);margin:14px 2px 0}
button,a,.emboss{transition:transform .12s ease,box-shadow .18s ease,filter .18s ease;-webkit-tap-highlight-color:transparent}
@keyframes tapflash{0%{filter:brightness(1.18) saturate(1.1)}100%{filter:none}}
button:active,a:active{transform:scale(0.97);animation:tapflash .35s ease-out}
a.emboss:active{box-shadow:var(--emboss-press)}
button:focus-visible,a:focus-visible{outline:2px solid var(--link);outline-offset:2px}
@media (prefers-reduced-motion: reduce){button:active,a:active{transform:none;animation:none}}
"""

WAVE = ('<svg class="wave" aria-hidden="true" viewBox="0 0 600 40" preserveAspectRatio="none">'
        '<path d="M0 22 C 80 4, 160 36, 250 20 S 420 4, 500 18 S 580 30, 600 16 L600 40 L0 40 Z" fill="rgba(96,165,250,0.16)"/>'
        '<path d="M0 30 C 100 16, 190 40, 300 28 S 480 14, 600 28 L600 40 L0 40 Z" fill="rgba(45,212,191,0.14)"/></svg>')

BLOBS = ('<svg class="blobs" aria-hidden="true"><defs><filter id="lq"><feGaussianBlur stdDeviation="60"/></filter></defs>'
         '<g filter="url(#lq)"><circle cx="12%" cy="18%" r="180" style="fill:var(--b1)"/>'
         '<circle cx="88%" cy="35%" r="210" style="fill:var(--b2)"/><circle cx="20%" cy="78%" r="200" style="fill:var(--b3)"/>'
         '<circle cx="80%" cy="90%" r="170" style="fill:var(--b4)"/></g></svg>')

WIND_DIRS = ["北", "北北東", "東北", "東北東", "東", "東南東", "東南", "南南東",
             "南", "南南西", "西南", "西南西", "西", "西北西", "西北", "北北西"]


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _esc(v):
    return htmlmod.escape(str(v)) if v not in (None, "") else "-"


def _pill(diff, unit, label, invert_good=True, prefix=""):
    """Same wording as update.py's delta_pill, as a liquid-style pill."""
    if diff is None:
        return f'<span class="pill pill-flat">{prefix}較{label}資料累積中</span>'
    if abs(diff) < 0.05:
        return f'<span class="pill pill-flat">{prefix}持平（較{label}）</span>'
    arrow = "▲" if diff > 0 else "▼"
    if invert_good:
        cls = "pill-up" if diff > 0 else "pill-down"
    else:
        cls = "pill-info"
    return f'<span class="pill {cls}">{prefix}{arrow} {diff:+.1f}{unit}（較{label}）</span>'


def _wind_text(deg_str, speed_str):
    deg = _num(deg_str)
    spd = _num(speed_str)
    spd_txt = f"{spd:.1f} m/s" if spd is not None else "風速暫缺"
    if deg is None:
        return spd_txt
    return f"{WIND_DIRS[int((deg + 11.25) // 22.5) % 16]}風 {spd_txt}"


def _wind_note(wind_diff):
    if wind_diff is None or abs(wind_diff) < WIND_ALERT_MS:
        return ""
    if wind_diff > 0:
        msg = f"風速比昨日同時段強 {wind_diff:.1f} m/s，騎車和戶外作業注意風勢"
    else:
        msg = f"風速比昨日同時段弱 {abs(wind_diff):.1f} m/s，空氣較不流通，污染物容易累積"
    return f'<div class="windnote">{msg}</div>'


# ---------- trend rows ----------
X0, X1, Y0, Y1 = 8.0, 552.0, 8.0, 106.0

TREND_SPECS = {
    "pm25": {"name": "細懸浮微粒 PM2.5", "icon": "🌫️", "unit": "μg/m³", "color": "var(--c-pm25)",
             "lo": 0, "hi": 45, "fmt": "{:.0f}",
             "bands": [(0, 15.4, "--band-good", "良好 ≤15"), (15.4, 35.4, "--band-mid", "普通 15–35"), (35.4, 45, "--band-bad", "")],
             "refs": [15.4, 35.4]},
    "t": {"name": "氣溫", "icon": "🌡️", "unit": "°C", "color": "var(--c-temp)",
          "lo": 12, "hi": 34, "fmt": "{:.0f}°",
          "bands": [], "refs": [20, 25], "ref_labels": True, "low": True},
    "rh": {"name": "相對濕度", "icon": "💧", "unit": "%", "color": "var(--c-rh)",
           "lo": 40, "hi": 100, "fmt": "{:.0f}%",
           "bands": [(50, 70, "--band-good", "舒適 50–70"), (70, 100, "--band-humid", "潮濕 >70")],
           "refs": [50, 70]},
}


def _y(v, lo, hi):
    v = max(lo, min(hi, v))
    return Y1 - (v - lo) / (hi - lo) * (Y1 - Y0)


def _x(i, n):
    return X0 + (X1 - X0) * (i / (n - 1) if n > 1 else 0.5)


def _poly(points):
    return " ".join(f"{x:.1f},{y:.1f}" for x, y in points)


def _segments(vals, n, lo, hi, start=0, end=None):
    """Polyline strings for the non-None runs of vals[start:end]."""
    end = len(vals) if end is None else end
    runs, cur = [], []
    for i in range(start, end):
        v = vals[i]
        if v is None:
            if len(cur) > 1:
                runs.append(cur)
            cur = []
        else:
            cur.append((_x(i, n), _y(v, lo, hi)))
    if len(cur) > 1:
        runs.append(cur)
    return [_poly(r) for r in runs]


def _day_label(md, idx, today_idx):
    if idx == today_idx:
        return "今天"
    try:
        m, d = md.split("-")
        return f"{int(m)}/{int(d)}"
    except ValueError:
        return md


def trend_row(kind, labels, obs, fc, prev, today_idx):
    s = TREND_SPECS[kind]
    lo, hi = s["lo"], s["hi"]
    n = len(labels)
    parts = []
    labels_late = []  # band / reference labels, drawn after the lines so lines never cover them
    for b_lo, b_hi, var, txt in s["bands"]:
        y_top, y_bot = _y(b_hi, lo, hi), _y(b_lo, lo, hi)
        parts.append(f'<rect x="0" y="{y_top:.1f}" width="560" height="{y_bot - y_top:.1f}" style="fill:var({var})"/>')
        if txt:
            labels_late.append(f'<text x="8" y="{y_top + 17:.1f}" font-size="17">{txt}</text>')
    for r in s["refs"]:
        yr = _y(r, lo, hi)
        parts.append(f'<rect x="0" y="{yr - 0.75:.1f}" width="560" height="1.5" style="fill:var(--ref)"/>')
        if s.get("ref_labels"):
            labels_late.append(f'<text x="8" y="{yr - 5:.1f}" font-size="17">{r:.0f}°</text>')

    now_x = _x(today_idx, n)
    parts.append(f'<line x1="{now_x:.1f}" y1="4" x2="{now_x:.1f}" y2="108" style="stroke:var(--axis)" stroke-dasharray="3 3"/>')

    for seg in _segments(prev, n, lo, hi):
        parts.append(f'<polyline class="prev-line" points="{seg}" fill="none" style="stroke:var(--c-prev)" stroke-width="2" stroke-dasharray="2 5" stroke-linecap="round"/>')
    for seg in _segments(obs, n, lo, hi, 0, today_idx + 1):
        parts.append(f'<polyline points="{seg}" fill="none" style="stroke:{s["color"]}" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/>')
    for seg in _segments(fc, n, lo, hi, today_idx, n):
        parts.append(f'<polyline points="{seg}" fill="none" style="stroke:{s["color"]}" stroke-width="3" stroke-dasharray="7 6" stroke-linecap="round"/>')

    now_v = fc[today_idx] if today_idx < len(fc) and fc[today_idx] is not None else (obs[today_idx] if today_idx < len(obs) else None)
    if now_v is not None:
        parts.append(f'<circle cx="{now_x:.1f}" cy="{_y(now_v, lo, hi):.1f}" r="5" style="fill:{s["color"]}"/>')

    parts.extend(labels_late)

    ahead = [(i, fc[i]) for i in range(today_idx, n) if i < len(fc) and fc[i] is not None]

    def marker(i, v, prefix, above):
        x, y = _x(i, n), _y(v, lo, hi)
        ty = y - 10 if above else y + 22
        ty = max(18, min(104, ty))
        anchor = "end" if x > 500 else ("start" if x < 60 else "middle")
        return (f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" style="fill:var(--dot-fill);stroke:{s["color"]}" stroke-width="2"/>'
                f'<text class="strong" x="{x:.1f}" y="{ty:.1f}" font-size="17" text-anchor="{anchor}">{prefix}{s["fmt"].format(v)}</text>')

    if ahead:
        pi, pv = max(ahead, key=lambda t: t[1])
        parts.append(marker(pi, pv, "高 " if s.get("low") else "", True))
        if s.get("low"):
            li, lv = min(ahead, key=lambda t: t[1])
            if li != pi:
                parts.append(marker(li, lv, "低 ", False))

    for i, md in enumerate(labels):
        anchor = "start" if i == 0 else ("end" if i == n - 1 else "middle")
        parts.append(f'<text x="{_x(i, n):.1f}" y="122" font-size="12" text-anchor="{anchor}">{_day_label(md, i, today_idx)}</text>')

    now_txt = f'{s["fmt"].format(now_v).rstrip("°%")}' if now_v is not None else "-"
    aria = f'{s["name"]}：左邊是過去幾天，「今天」之後是預報'
    return (f'<div class="row"><div class="row-h"><div class="row-n">{s["icon"]} {s["name"]}</div>'
            f'<div class="row-v" style="color:{s["color"]}">{now_txt} <small>{s["unit"]}（今日平均）</small></div></div>'
            f'<svg viewBox="0 0 560 126" role="img" aria-label="{aria}">{"".join(parts)}</svg></div>')


# ---------- page ----------
def render_district_page(ctx):
    cfg = ctx["cfg"]
    tabs = "".join(
        f'<a class="tab{" on" if d["id"] == cfg["id"] else ""}" href="{d["filename"]}">{htmlmod.escape(d["title"])}</a>'
        for d in ctx["districts"]
    )
    errs = ""
    if ctx.get("errors"):
        errs = f'<p class="errnote">部分資料暫時抓不到：{htmlmod.escape("；".join(ctx["errors"]))}。其餘照常顯示。</p>'

    aqi_num = _num(ctx["rt_aqi"])
    aqi_pct = min(98.0, ctx.get("aqi_pct", 0) or 0)
    wx = ctx.get("today_wx") or "多雲"
    t = ctx.get("today_t")
    t_min, t_max = ctx.get("today_t_min"), ctx.get("today_t_max")
    t_range = f"{t_min:.0f}° ～ {t_max:.0f}°" if (t_min is not None and t_max is not None) else ""
    pop = ctx.get("today_pop")
    pop_txt = f"降雨機率 {pop}%" if pop is not None else ""
    t_sub = "・".join(x for x in (t_range, pop_txt) if x)
    rh = ctx.get("today_rh")
    zone = "" if rh is None else ("乾燥" if rh < 50 else ("舒適" if rh <= 70 else "潮濕"))

    card_aqi = (
        f'<div class="emboss card"><div class="lbl">即時 AQI（{ctx["rt_status"]}）</div>'
        f'<div class="big" style="color:{ctx["aqi_color"]}">{ctx["rt_aqi"]}</div>'
        f'<div class="aqibar"><i style="left:{aqi_pct:.0f}%"></i></div>' if aqi_num is not None else
        f'<div class="emboss card"><div class="lbl">即時 AQI</div><div class="big">-</div>'
    )
    card_aqi += (
        f'<div class="sub">測站：{htmlmod.escape(cfg["station_badge"])}・{_wind_text(ctx.get("rt_wind_dir"), ctx.get("rt_wind"))}</div>'
        f'{_pill(ctx.get("aqi_diff_yday"), "", "昨日同時段", prefix="AQI ")}'
        f'{_wind_note(ctx.get("wind_diff_yday"))}</div>'
    )
    card_pm = (
        f'<div class="emboss card"><div class="lbl">即時 PM2.5</div>'
        f'<div class="big" style="color:var(--c-pm25)">{ctx["rt_pm25"]} <small>μg/m³</small></div>'
        f'<div class="sub">移動平均 {ctx["rt_pm25_avg"]} μg/m³</div>'
        f'{_pill(ctx.get("pm25_diff_yday"), "", "昨日同時段")}</div>'
    )
    card_t = (
        f'<div class="emboss card"><div class="lbl">今日天氣與均溫（{htmlmod.escape(wx)}）</div>'
        f'{ctx.get("wx_icon_html", "")}'
        f'<div class="big" style="color:var(--c-temp)">{"-" if t is None else f"{t:.0f}"}°C</div>'
        f'<div class="sub">{t_sub}</div>'
        f'{_pill(ctx.get("t_diff_yday"), "°C", "昨日", invert_good=False)}</div>'
    )
    card_rh = (
        f'<div class="emboss card"><div class="lbl">今日均濕</div>'
        f'{ctx.get("drop_icon_html", "")}'
        f'<div class="big" style="color:var(--c-rh)">{"-" if rh is None else f"{rh:.0f}"}%</div>'
        f'<div class="sub">{zone}</div>'
        f'{_pill(ctx.get("rh_diff_yday"), "%", "昨日", invert_good=False)}</div>'
    )

    z = ctx["zoom"]
    rows = (trend_row("pm25", z["labels"], z["pm25_obs"], z["pm25_fc"], z["pm25_prev"], z["today_idx"])
            + trend_row("t", z["labels"], z["t_obs"], z["t_fc"], z["t_prev"], z["today_idx"])
            + trend_row("rh", z["labels"], z["rh_obs"], z["rh_fc"], z["rh_prev"], z["today_idx"]))

    orig = f'../{cfg["filename"]}'
    title = htmlmod.escape(cfg["title"])
    return f"""<!DOCTYPE html>
<html lang="zh-TW">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<meta name="robots" content="noindex">
<meta name="color-scheme" content="light dark">
<title>{title} 空品與天氣（新版試用）</title>
<style>{CSS}</style>
</head>
<body>
<div class="bgimg" aria-hidden="true"></div>
{BLOBS}
<div class="wrap">
<nav class="topbar" aria-label="切換地區">{tabs}</nav>
<p class="trial">這是新版試用頁，資料和原版相同。<a href="{orig}">回原版頁面</a></p>
{errs}
<div class="glass">
<h1>{title} 空品與天氣溫濕度趨勢</h1>
<p class="meta">測站資料時間：<b>{ctx["rt_time"]}</b> ｜ 頁面更新：{htmlmod.escape(ctx["build_time_str"])}</p>
<div class="cards">{card_aqi}{card_pm}{card_t}{card_rh}</div>
{WAVE}
</div>
<section class="glass" aria-labelledby="h-trend">
<div class="trend-head"><h2 id="h-trend">接下來趨勢</h2>
<button class="prevbtn" type="button" onclick="togglePrev(this)">顯示去年同期</button></div>
<p class="cap">左邊是過去幾天，「今天」之後的虛線是預報，都是每日平均；色帶是等級，一眼看高低就好。</p>
{rows}
{WAVE}
</section>
<a class="emboss linkrow" href="{orig}#rssList"><div style="flex:1"><b>在地活動與民生快訊</b><span class="d">活動市集、市政與民生、停水停電（目前在原版頁面）</span></div>
<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" aria-hidden="true"><path d="M9 5l7 7-7 7"/></svg></a>
<a class="emboss linkrow" href="{orig}"><div style="flex:1"><b>近 30 天、歷史對照與資料來源</b><span class="d">年度對照、月度趨勢、官方連結與授權說明（在原版頁面）</span></div>
<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" aria-hidden="true"><path d="M9 5l7 7-7 7"/></svg></a>
<p class="foot">試用頁和原版一起每 2 小時自動更新。背景圖：Google Flow。</p>
</div>
<script>
function togglePrev(btn){{
  var on = document.body.classList.toggle('show-prev');
  btn.textContent = on ? '隱藏去年同期' : '顯示去年同期';
}}
</script>
</body>
</html>"""


def write_district_page(out_dir, ctx):
    beta_dir = os.path.join(out_dir, BETA_DIR_NAME)
    os.makedirs(beta_dir, exist_ok=True)
    bg_src = os.path.join(ASSET_DIR, "bg.jpg")
    bg_dst = os.path.join(beta_dir, "bg.jpg")
    if os.path.exists(bg_src) and not os.path.exists(bg_dst):
        shutil.copyfile(bg_src, bg_dst)
    page = render_district_page(ctx)  # render first, so a failure leaves no half-written file
    path = os.path.join(beta_dir, ctx["cfg"]["filename"])
    with open(path, "w", encoding="utf-8") as f:
        f.write(page)
    print(f"Generated {path} (beta)")
    return path
