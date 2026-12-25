"""RSS & OpenData local events/life notice pipeline for Linyuan & Xiaogang."""
import email.utils
import hashlib
import html as htmlmod
import json
import os
import re
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

TZ = timezone(timedelta(hours=8))
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CACHE_FILE = os.path.join(BASE_DIR, "rss_cache.json")
FEED_TIMEOUT = 7
FRESH_DAYS = 3        # news older than this is folded under 「較舊」 on the pages
MAX_PER_MEDIA = 2     # per section: further items from the same outlet move behind other outlets


def _gnews(query):
    return ("https://news.google.com/rss/search?q=" + urllib.parse.quote(query)
            + "&hl=zh-TW&gl=TW&ceid=TW:zh-Hant")


def _media(fid, name, url):
    """An outlet's own nationwide feed: keep only titles naming our area, and keep them for 7 days.

    These feeds list only the newest 10-100 items, so what we already collected is merged from the cache.
    """
    return {"id": fid, "name": name, "category": "notice", "type": "rss", "is_gnews": False,
            "is_official": False, "is_media": True, "max_age_days": 7, "url": url}


# Reserved for future Facebook Page RSS feeds (e.g. generated via RSS.app)
CUSTOM_FB_RSS = []

RSS_FEEDS = [
    {
        "id": "gnews_local_events",
        "name": "在地活動快訊",
        "category": "event",
        "type": "rss",
        "is_gnews": True,
        "is_official": False,
        "url": (
            "https://news.google.com/rss/search?q="
            + urllib.parse.quote("高雄 (林園 OR 小港 OR 小港社教館) (活動 OR 市集 OR 導覽 OR 展覽 OR 節慶 OR 音樂 OR 講座 OR 親子) -車禍 -酒駕 -詐騙 -房價 -預售屋 -建案 when:30d")
            + "&hl=zh-TW&gl=TW&ceid=TW:zh-Hant"
        ),
    },
    {
        "id": "gnews_local_life",
        "name": "在地民生警報",
        "category": "notice",
        "type": "rss",
        "is_gnews": True,
        "is_official": False,
        "max_age_days": 14,
        "url": (
            "https://news.google.com/rss/search?q="
            + urllib.parse.quote("高雄 (林園 OR 小港) (停水 OR 停電 OR 空品 OR 異味 OR 交通管制) -車禍 -酒駕 -詐騙 -房價 -政治 when:14d")
            + "&hl=zh-TW&gl=TW&ceid=TW:zh-Hant"
        ),
    },
    {
        "id": "gnews_donggang_local",
        "name": "東港在地快訊",
        "category": "event",
        "type": "rss",
        "is_gnews": True,
        "is_official": False,
        "url": (
            "https://news.google.com/rss/search?q="
            + urllib.parse.quote("屏東 (東港 OR 大鵬灣) (活動 OR 市集 OR 慶典 OR 導覽 OR 停水 OR 停電) when:30d -車禍 -酒駕 -詐騙 -房價")
            + "&hl=zh-TW&gl=TW&ceid=TW:zh-Hant"
        ),
    },
    {
        "id": "gnews_kaohsiung_major_events",
        "name": "高雄重大活動",
        "category": "event",
        "type": "rss",
        "is_gnews": True,
        "is_official": False,
        "url": (
            "https://news.google.com/rss/search?q="
            + urllib.parse.quote("(高雄 OR 夢時代 OR 駁二 OR 衛武營 OR 高雄巨蛋 OR 流行音樂中心) (氣球展 OR 燈會 OR 跨年 OR 音樂節 OR 展覽 OR 市集 OR 煙火 OR 嘉年華) -車禍 -酒駕 -詐騙 -房價 -預售屋 -建案 when:30d")
            + "&hl=zh-TW&gl=TW&ceid=TW:zh-Hant"
        ),
    },
    {
        # 高雄市立社會教育館 is in 小港 (學府路), but news calls it 「高市社教館」 without 高雄/小港, so the local query missed it (12-08)
        "id": "gnews_xiaogang_social_edu",
        "name": "社教館活動",
        "category": "event",
        "type": "rss",
        "is_gnews": True,
        "is_official": False,
        "url": (
            "https://news.google.com/rss/search?q="
            + urllib.parse.quote("(社教館 OR 社會教育館) (高市 OR 高雄) when:30d")
            + "&hl=zh-TW&gl=TW&ceid=TW:zh-Hant"
        ),
    },
    {
        "id": "gnews_new_districts",
        "name": "鳳山前鎮鳥松快訊",
        "category": "notice",
        "type": "rss",
        "is_gnews": True,
        "is_official": False,
        "max_age_days": 14,
        "url": _gnews("高雄 (鳳山 OR 前鎮 OR 鳥松 OR 澄清湖 OR 衛武營) -車禍 -酒駕 -詐騙 -房價 -預售屋 -建案 when:14d"),
    },
    {
        "id": "gnews_south_recent",
        "name": "南高雄近日快訊",
        "category": "notice",
        "type": "rss",
        "is_gnews": True,
        "is_official": False,
        "max_age_days": 7,
        "url": _gnews("高雄 (林園 OR 小港 OR 大寮) -車禍 -酒駕 -詐騙 -房價 -預售屋 -建案 when:4d"),
    },
    {
        "id": "gnews_city_alerts",
        "name": "高雄民生警報",
        "category": "notice",
        "type": "rss",
        "is_gnews": True,
        "is_official": False,
        "max_age_days": 7,
        "url": _gnews("高雄 (停水 OR 停電 OR 交通管制 OR 空品) -車禍 -酒駕 -詐騙 when:4d"),
    },
    _media("cna_local", "中央社", "https://feeds.feedburner.com/rsscna/local"),
    _media("cna_life", "中央社", "https://feeds.feedburner.com/rsscna/lifehealth"),
    _media("ltn_all", "自由時報", "https://news.ltn.com.tw/rss/all.xml"),
    _media("ettoday_local", "ETtoday新聞雲", "https://feeds.feedburner.com/ettoday/local"),
    _media("ettoday_travel", "ETtoday新聞雲", "https://feeds.feedburner.com/ettoday/travel"),
    _media("newtalk_local", "Newtalk新聞", "https://newtalk.tw/rss/category/14"),
    _media("newtalk_life", "Newtalk新聞", "https://newtalk.tw/rss/category/5"),
    _media("cdns", "中華日報", "https://www.cdns.com.tw/rss"),
    _media("taiwanreports", "台灣線報", "https://taiwanreports.com/feed"),
    _media("focusnews", "焦點傳媒", "https://focusnews.com.tw/feed/"),
    {
        "id": "khh_travel_events",
        "name": "高雄旅遊網",
        "category": "event",
        "type": "khh_xml",
        "is_gnews": False,
        "is_official": True,
        "url": "https://khh.travel/zh-tw/OpenData/EventNgisXML",
    },
    {
        "id": "kcg_news",
        "name": "高市府市政新聞",
        "category": "notice",
        "type": "rss",
        "is_gnews": False,
        "is_official": True,
        "url": "https://www.kcg.gov.tw/OpenData.aspx?SN=D33B55D537402BAA",
    },
]

LIFE_WHITELIST = [
    "停水", "停電", "空品", "空氣品質", "異味", "惡臭", "毒氣",
    "外洩", "交通管制", "改道", "停班停課", "防災", "疏散",
]

BLACKLIST = {
    "crime_and_accidents": [
        "車禍", "酒駕", "撞死", "身亡", "亡命", "墜樓", "輕生", "自殺",
        "通緝", "詐騙", "詐團", "車手", "毒品", "吸毒", "販毒", "竊盜",
        "偷竊", "搶劫", "鬥毆", "砍人", "槍擊", "暴力", "性侵", "猥褻",
        "跟騷", "家暴", "起訴", "判刑", "收押", "羈押", "警匪", "逮捕",
        "落網", "移送", "法辦", "兇嫌", "嫌犯", "命案", "棄屍",
        "交保", "賄選", "揚言", "遭判", "累犯", "檢舉", "炸彈",
        "刑警", "手銬", "反詐", "續押", "聲押", "槍殺", "遺體", "奪命", "不治", "劫獄",
        "失蹤", "落海", "死亡", "遭砍", "弊案",
    ],
    "real_estate_and_ads": [
        "房價", "預售屋", "建案", "實價登錄", "重劃區", "每坪", "單坪",
        "開價", "房市", "買房", "賣房", "租屋", "豪宅", "捷運宅", "代銷",
        "房貸", "坪數", "交屋", "完銷", "賞屋", "物件", "房仲", "推案",
        "台積電概念", "土地標售", "法拍屋",
    ],
    "politics_and_noise": [
        "罷免", "藍綠", "政黨", "選戰", "民調", "互嗆", "砲轟", "開嗆",
        "口水戰", "八卦", "外遇", "出軌", "離婚", "星座", "運勢",
        "大樂透", "威力彩", "今彩539", "中獎", "彩券", "開獎",
        "造勢", "國民黨", "民進黨", "民眾黨", "藍營", "綠營", "團結之夜", "選舉補助款", "選前之夜",
        "拜票", "催票", "力挺", "好彩頭", "車隊", "助陣", "早市", "起家厝", "回防",
        "車掃", "陪掃", "掃街", "掃市場", "聲援", "應援席", "競選", "參選", "選前", "選情",
        "補選", "徵召", "派系", "即戰力", "立委", "空降",
    ],
    "entertainment_and_airport": [
        "接機", "送機", "追星", "粉絲", "手燈", "立牌", "偶像", "韓星",
        "抵台", "返日", "帥氣", "現身小港機場", "開唱", "演唱會", "遊記",
        "專機", "阿米",
    ],
}
ALL_BLACKLIST = [w for words in BLACKLIST.values() for w in words]

# Out-of-county false-positive locations (hard drop, never exempted by whitelist)
OUT_OF_COUNTY_BLACKLIST = [
    "圓林園", "幻旅林園", "樂林園", "林家花園", "林本源", "林園神助攻",
    "板橋", "新北", "林口", "彰化", "員林", "台中", "台北",
]

KW_LINYUAN = ["林園", "中芸", "汕尾", "海洋濕地公園", "林園濕地", "清水巖", "林園工業區", "林園夜市"]
KW_XIAOGANG = ["小港", "大林蒲", "紅毛港", "鳳鼻頭", "小港社教館", "社教館", "社會教育館", "臨海工業區", "高雄國際機場"]
KW_DALIAO = ["大寮", "輔英", "大發工業區", "和發", "鳳林"]
KW_DONGGANG = ["東港", "東隆宮", "華僑市場", "大鵬灣", "新園"]
KW_FENGSHAN = ["鳳山", "衛武營", "五甲", "大東文化", "大東藝術", "鳳儀書院"]
KW_QIANZHEN = ["前鎮", "草衙", "夢時代", "高雄展覽館", "SKM Park", "高圖總館"]
KW_NIAOSONG = ["鳥松", "澄清湖", "高雄長庚", "高雄圓山", "正修科大", "正修科技大學"]
KW_NEARBY = ["鳳山", "衛武營", "前鎮", "草衙"]
KW_CITY_MAJOR = ["夢時代", "駁二", "流行音樂中心", "高雄展覽館", "高雄巨蛋", "氣球展", "SKM Park"]
DISTRICT_KW = {
    "linyuan": KW_LINYUAN, "xiaogang": KW_XIAOGANG, "daliao": KW_DALIAO, "donggang": KW_DONGGANG,
    "fengshan": KW_FENGSHAN, "qianzhen": KW_QIANZHEN, "niaosong": KW_NIAOSONG,
}
DISTRICT_LABELS = [("linyuan", "林園"), ("xiaogang", "小港"), ("qianzhen", "前鎮"), ("fengshan", "鳳山"),
                   ("niaosong", "鳥松"), ("daliao", "大寮"), ("donggang", "東港")]
# Neighbouring districts and their ranking weight (own district = 100)
NEIGHBORS = {
    "linyuan": {"xiaogang": 70, "daliao": 70, "donggang": 70},
    "xiaogang": {"linyuan": 70, "daliao": 70, "qianzhen": 70},
    "daliao": {"linyuan": 70, "xiaogang": 70, "donggang": 70, "fengshan": 70},
    "donggang": {"linyuan": 70, "daliao": 70, "xiaogang": 50},
    "fengshan": {"qianzhen": 70, "niaosong": 70, "daliao": 70, "xiaogang": 50},
    "qianzhen": {"xiaogang": 70, "fengshan": 70},
    "niaosong": {"fengshan": 70, "daliao": 50, "qianzhen": 30},
}
# A nationwide outlet feed item must name one of these in its title
KW_AREA = ["高雄", "高市", "大鵬灣", "東隆宮"] + [k for k in KW_LINYUAN + KW_XIAOGANG + KW_DALIAO
           + KW_FENGSHAN + KW_QIANZHEN + KW_NIAOSONG + ["東港"] if k not in ("鳳林", "和發", "五甲")]
KW_LIFE_PRIORITY = ["停水", "停電", "空品", "異味", "交通管制"]

TIER1_MEDIA = ["中央社", "自由時報", "聯合報", "公視", "高雄市政府", "衛生局", "台灣電力", "台水"]
AGGREGATOR_MEDIA = ["Yahoo", "LINE TODAY", "MSN", "PChome"]

ENTITY_RE = re.compile(
    r"(登革熱|\d+\s*週年|小港醫院|林園醫院|氣球展|大港開唱|微醺大飯店|停電|停水|空品|異味|聖誕派對|紅豆花田|大海開吃|畢業美展|無人船)"
)

KW_CAT_LIFE = ["登革熱", "疫情", "防災", "停水", "停電", "空品", "異味", "疏散", "遷村"]
KW_CAT_TRAFFIC = ["航班", "機場", "交通管制", "改道", "捷運", "輕軌", "高鐵", "台鐵", "班機", "施工前說明會"]
# An event title wins over traffic words found only in the summary or address (e.g. 「捷運站步行」 in 紅豆花田季, 12-08)
EVENT_TITLE_RE = re.compile(r"(花田季|活動季|文化季|藝術季|生活節|音樂節|嘉年華|市集|派對|音樂會|演唱|展覽|特展|導覽|講座|工作坊|親子|燈會|煙火|跨年|聖誕|耶誕)")

MEDIA_SUFFIX_RE = re.compile(r"\s*[-－—|｜]\s*([^-－—|｜]+)$")
PREFIX_BRACKET_RE = re.compile(r"【.*?】|\[.*?\]|（.*?）")
PREFIX_WORD_RE = re.compile(r"^(快訊|獨家|影|圖|更新)[／/：:\s]+")
PUNCT_SPACE_RE = re.compile(r"[\s\W_]+", re.UNICODE)
HTML_TAG_RE = re.compile(r"<[^>]+>")


def strip_html(text):
    if not text:
        return ""
    cleaned = HTML_TAG_RE.sub(" ", htmlmod.unescape(text))
    return re.sub(r"\s+", " ", cleaned).strip()


def split_media_suffix(title):
    t = (title or "").strip()
    m = MEDIA_SUFFIX_RE.search(t)
    if m:
        clean = t[:m.start()].strip()
        media = m.group(1).strip()
        if clean:
            return clean, media
    return t, ""


def normalize_title_for_dedup(clean_title):
    # Strip any secondary media/section suffixes too
    s = re.sub(r"\s*[-－—|｜]\s*[^-－—|｜]+$", "", clean_title or "")
    s = PREFIX_BRACKET_RE.sub("", s)
    s = PREFIX_WORD_RE.sub("", s).strip()
    s = PUNCT_SPACE_RE.sub("", s).lower()
    return s


def bigrams(s):
    if len(s) < 2:
        return {s} if s else set()
    return {s[i:i + 2] for i in range(len(s) - 1)}


VENUE_RE = re.compile(r"(\w{2}分館|社教館|社會教育館)")  # specific venues only; a bare 圖書館 would merge different branches
SEASON_RE = re.compile(r"(聖誕|耶誕|跨年|春節|元宵|中秋|端午|兒童節|母親節)")


def extract_entities(text):
    ents = {re.sub(r"\s+", "", m) for m in ENTITY_RE.findall(text or "")}
    # Same venue + same holiday = one event however the title is worded (高市圖小港分館聖誕派對 ×3, 12-08).
    # These "@" entities also merge across a 7-day window, because outlets report the same event days apart.
    seasons = {"聖誕" if s == "耶誕" else s for s in SEASON_RE.findall(text or "")}
    for v in set(VENUE_RE.findall(text or "")):
        venue = "社教館" if v == "社會教育館" else v
        for s in seasons:
            ents.add("@" + venue + s)
    return ents


def is_similar_title(norm_a, norm_b, ent_a=None, ent_b=None, same_media=False):
    if not norm_a or not norm_b:
        return False
    if norm_a == norm_b:
        return True
    if ent_a and ent_b and (ent_a & ent_b):
        return True
    if (len(norm_a) >= 6 and norm_a in norm_b) or (len(norm_b) >= 6 and norm_b in norm_a):
        return True
    bg_a, bg_b = bigrams(norm_a), bigrams(norm_b)
    union = bg_a | bg_b
    if not union:
        return False
    j = len(bg_a & bg_b) / len(union)
    if j >= 0.30:
        return True
    # Catch same-media rewrites of the same event (e.g. LIFE 生活網 publishing multiple variants)
    if same_media and j >= 0.20 and len(bg_a & bg_b) >= 4:
        return True
    return False


def parse_dt(dt_str):
    if not dt_str:
        return None
    s = dt_str.strip()
    try:
        dt = email.utils.parsedate_to_datetime(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=TZ)
        return dt.astimezone(TZ)
    except Exception:
        pass
    for fmt in ("%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%S", "%Y/%m/%d %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%Y/%m/%d"):
        try:
            dt = datetime.strptime(s[:19], fmt)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=TZ)
            return dt.astimezone(TZ)
        except Exception:
            continue
    return None


def tag_proximity(item):
    hay = f"{item.get('title', '')} {item.get('summary', '')} {item.get('location', '')}"
    tags = []
    for did, kws in DISTRICT_KW.items():
        if any(k in hay for k in kws):
            tags.append(did)
    if any(k in hay for k in KW_NEARBY):
        tags.append("nearby")
    if any(k in hay for k in KW_CITY_MAJOR) or item.get("feed_id") == "gnews_kaohsiung_major_events":
        tags.append("city_major")
    item["district_tags"] = tags

    # Normalize category so health/epidemic/disaster -> notice ([民生]) and flights/MRT/traffic -> traffic ([交通])
    title = item.get("title", "")
    if any(k in hay for k in KW_CAT_LIFE):
        item["category"] = "notice"
    elif EVENT_TITLE_RE.search(title) and not any(k in title for k in KW_CAT_TRAFFIC):
        item["category"] = "event"
    elif any(k in hay for k in KW_CAT_TRAFFIC):
        item["category"] = "traffic"

    if any(k in hay for k in KW_LIFE_PRIORITY):
        item["priority_tag"] = "民生提醒"
        item["life_boost"] = 15
    else:
        item["priority_tag"] = ""
        item["life_boost"] = 0
    return item


def is_blacklisted(title, summary):
    hay = f"{title} {summary}"
    if any(o in hay for o in OUT_OF_COUNTY_BLACKLIST):
        return True
    if any(w in hay for w in LIFE_WHITELIST):
        return False
    return any(b in hay for b in ALL_BLACKLIST)


def source_rank_score(item):
    score = 0
    if item.get("is_official"):
        score += 100
    media = item.get("media_name", "") or item.get("source_name", "")
    if any(m in media for m in TIER1_MEDIA):
        score += 20
    if any(m.lower() in media.lower() for m in AGGREGATOR_MEDIA):
        score -= 20
    return score


def parse_rss_feed(feed_cfg, raw_bytes):
    root = ET.fromstring(raw_bytes.decode("utf-8", errors="replace"))
    items = []
    # Support RSS 2.0 (<item>) and Atom (<entry>)
    rss_items = root.findall(".//item")
    if rss_items:
        for el in rss_items:
            raw_title = (el.findtext("title") or "").strip()
            link = (el.findtext("link") or "").strip()
            pub_raw = (el.findtext("pubDate") or el.findtext("{http://purl.org/dc/elements/1.1/}date") or "").strip()
            desc = strip_html(el.findtext("description") or "")
            src_el = el.find("source")
            src_txt = (src_el.text or "").strip() if src_el is not None else ""
            raw_title = strip_html(raw_title)
            clean_title, media_suffix = (raw_title, "") if feed_cfg.get("is_media") else split_media_suffix(raw_title)
            media_name = media_suffix or (feed_cfg["name"] if feed_cfg.get("is_media") else src_txt or feed_cfg["name"])
            dt = parse_dt(pub_raw)
            items.append({
                "feed_id": feed_cfg["id"],
                "source_name": feed_cfg["name"],
                "category": feed_cfg["category"],
                "is_gnews": feed_cfg.get("is_gnews", False),
                "is_official": feed_cfg.get("is_official", False),
                "title": clean_title,
                "raw_title": raw_title,
                "media_name": media_name,
                "summary": desc[:220],
                "location": "",
                "link": link,
                "published_at": dt.isoformat() if dt else "",
                "pub_ts": dt.timestamp() if dt else 0.0,
            })
    else:
        ns = {"a": "http://www.w3.org/2005/Atom"}
        for el in root.findall(".//a:entry", ns):
            raw_title = (el.findtext("a:title", "", ns) or "").strip()
            link_el = el.find("a:link", ns)
            link = link_el.attrib.get("href", "") if link_el is not None else ""
            pub_raw = el.findtext("a:updated", "", ns) or el.findtext("a:published", "", ns)
            desc = strip_html(el.findtext("a:summary", "", ns) or el.findtext("a:content", "", ns) or "")
            clean_title, media_suffix = split_media_suffix(raw_title)
            dt = parse_dt(pub_raw)
            items.append({
                "feed_id": feed_cfg["id"],
                "source_name": feed_cfg["name"],
                "category": feed_cfg["category"],
                "is_gnews": feed_cfg.get("is_gnews", False),
                "is_official": feed_cfg.get("is_official", False),
                "title": clean_title,
                "raw_title": raw_title,
                "media_name": media_suffix or feed_cfg["name"],
                "summary": desc[:220],
                "location": "",
                "link": link,
                "published_at": dt.isoformat() if dt else "",
                "pub_ts": dt.timestamp() if dt else 0.0,
            })
    return items


def parse_khh_xml(feed_cfg, raw_bytes, today_date):
    root = ET.fromstring(raw_bytes.decode("utf-8", errors="replace"))
    items = []
    for info in root.findall(".//Info"):
        a = info.attrib
        end_dt = parse_dt(a.get("End", ""))
        if end_dt is None or end_dt.date() < today_date:
            continue
        start_dt = parse_dt(a.get("Start", ""))
        chg_dt = parse_dt(a.get("Changetime", ""))
        ref_dt = start_dt or chg_dt or end_dt
        name = (a.get("Name") or "").strip()
        loc = (a.get("Location") or "").strip()
        if loc.lower() == "to see the official site":
            loc = ""
        addr = (a.get("Add") or "").strip()
        location_full = " ".join(x for x in [addr, loc] if x).strip()
        desc = strip_html(a.get("Description") or "")
        if desc == "無":
            desc = ""
        link = (a.get("Website") or "").strip() or "https://khh.travel/zh-tw/event/calendarevent"
        items.append({
            "feed_id": feed_cfg["id"],
            "source_name": feed_cfg["name"],
            "category": feed_cfg["category"],
            "is_gnews": False,
            "is_official": True,
            "title": name,
            "raw_title": name,
            "media_name": "高雄旅遊網",
            "summary": desc[:220],
            "location": location_full,
            "link": link,
            "published_at": ref_dt.isoformat() if ref_dt else "",
            "end_at": end_dt.isoformat(),
            "pub_ts": ref_dt.timestamp() if ref_dt else 0.0,
        })
    return items


def deduplicate_items(items):
    """Deduplicate items within 48h using normalized Bigram Jaccard >= 0.50."""
    # Sort best-priority first so group representative is chosen naturally, or compare all pairs
    groups = []
    for item in items:
        item["_norm"] = normalize_title_for_dedup(item["title"])
        item["_ent"] = extract_entities(item["title"])
        item["_rank"] = source_rank_score(item)
        item["_dates"] = title_dates(item["title"], item.get("pub_ts"))

    # Sort descending by (_rank, pub_ts, len(title)) so highest-priority becomes representative
    ordered = sorted(items, key=lambda x: (x["_rank"], x.get("pub_ts", 0.0), len(x.get("title", ""))), reverse=True)
    kept = []
    removed_gnews = 0
    for cand in ordered:
        is_dup = False
        for rep in kept:
            # 「12/21 停水」 and 「12/24 停水」 are different notices
            if cand["_dates"] and rep["_dates"] and not (cand["_dates"] & rep["_dates"]):
                continue
            gap = abs(cand.get("pub_ts", 0.0) - rep.get("pub_ts", 0.0))
            if gap <= 48 * 3600:
                same_m = bool(cand.get("media_name") and cand.get("media_name") == rep.get("media_name"))
                if is_similar_title(cand["_norm"], rep["_norm"], cand["_ent"], rep["_ent"], same_m):
                    is_dup = True
                    break
            elif gap <= 7 * 86400 and any(e.startswith("@") for e in (cand["_ent"] & rep["_ent"])):
                is_dup = True
                break
        if is_dup:
            if cand.get("is_gnews"):
                removed_gnews += 1
        else:
            kept.append(cand)

    for item in kept:
        item.pop("_norm", None)
        item.pop("_ent", None)
        item.pop("_rank", None)
        item.pop("_dates", None)
    return kept, removed_gnews


TITLE_DATE_RE = re.compile(r"(?<![\d/.])(1[0-2]|0?[1-9])(?:/|月)(3[01]|[12]\d|0?[1-9])(?![\d/%])")


def title_dates(title, pub_ts):
    """Dates such as 12/24 or 12月24日 in a title, placed in the year closest to publication."""
    if not pub_ts:
        return set()
    pub = datetime.fromtimestamp(pub_ts, TZ).date()
    out = set()
    for m, d in TITLE_DATE_RE.findall(title or ""):
        cands = []
        for y in (pub.year - 1, pub.year, pub.year + 1):
            try:
                cands.append(pub.replace(year=y, month=int(m), day=int(d)))
            except ValueError:
                pass
        if cands:
            out.add(min(cands, key=lambda c: abs((c - pub).days)))
    return out


def is_old_item(item, now_ts):
    """True when the item should be folded: older than FRESH_DAYS and not about something still ahead."""
    if item.get("end_at"):  # official event listing: current until the event ends
        return False
    today = datetime.fromtimestamp(now_ts, TZ).date()
    ahead = [(d - today).days for d in title_dates(item.get("title", ""), item.get("pub_ts"))]
    if ahead and max(ahead) < -14:  # an old story re-dated by the feed, e.g. 「說明會10/8召開」 dated 12/22
        return True
    if now_ts - item.get("pub_ts", 0.0) <= FRESH_DAYS * 86400:
        return False
    return not any(0 <= n <= 30 for n in ahead)


def read_key(item):
    """Stable id for the reader's 「已看過」 record; title based, because feed links can change."""
    base = normalize_title_for_dedup(item.get("title", "")) or item.get("link", "")
    return hashlib.sha1(base.encode("utf-8")).hexdigest()[:10]


def is_local_item(item, district_id):
    tags = item.get("district_tags", [])
    if district_id in tags:
        return True
    if "city_major" in tags:
        return False
    if any(t in tags for t in NEIGHBORS.get(district_id, {})):
        return True
    return district_id != "donggang" and "nearby" in tags


def spread_media(items, per_media=MAX_PER_MEDIA):
    """Keep the order, but move an outlet's 3rd and later items behind the other outlets."""
    count, first, later = {}, [], []
    for it in items:
        m = it.get("media_name") or it.get("source_name") or ""
        count[m] = count.get(m, 0) + 1
        (first if count[m] <= per_media else later).append(it)
    return first + later


def load_cache():
    if not os.path.exists(CACHE_FILE):
        return {}
    try:
        with open(CACHE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_cache(cache):
    try:
        with open(CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"WARN: failed to save rss cache: {e}", file=sys.stderr)


def run_pipeline(today_date=None):
    if today_date is None:
        today_date = datetime.now(TZ).date()

    feeds = list(RSS_FEEDS)
    for idx, fb_url in enumerate(CUSTOM_FB_RSS):
        if fb_url:
            feeds.append({
                "id": f"custom_fb_{idx+1}",
                "name": "粉專快訊",
                "category": "event",
                "type": "rss",
                "is_gnews": False,
                "is_official": False,
                "url": fb_url,
            })

    cache = load_cache()
    all_raw = []
    gnews_raw_count = 0
    gnews_blacklisted = 0
    feed_errors = []

    for cfg in feeds:
        fid = cfg["id"]
        try:
            req = urllib.request.Request(cfg["url"], headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=FEED_TIMEOUT) as resp:
                raw_bytes = resp.read()
            if cfg["type"] == "khh_xml":
                parsed = parse_khh_xml(cfg, raw_bytes, today_date)
            else:
                parsed = parse_rss_feed(cfg, raw_bytes)
            if cfg.get("is_media"):
                parsed = [it for it in parsed if any(k in it["title"] for k in KW_AREA)]
                have = {it["link"] for it in parsed}
                floor = datetime.now(TZ).timestamp() - cfg["max_age_days"] * 86400
                parsed += [it for it in cache.get(fid, []) if it["link"] not in have and it.get("pub_ts", 0) >= floor]
            cache[fid] = parsed
        except Exception as e:
            feed_errors.append(f"{cfg['name']}({type(e).__name__})")
            parsed = cache.get(fid, [])
            print(f"WARN: feed {fid} failed ({type(e).__name__}), using {len(parsed)} cached items", file=sys.stderr)

        max_days = cfg.get("max_age_days", 30)
        cutoff_ts = (datetime.combine(today_date, datetime.min.time(), tzinfo=TZ) - timedelta(days=max_days)).timestamp()
        for it in parsed:
            # Drop stale news older than max_days (14d for local life notices, 30d for others; keep ongoing khh_xml events whose End >= today)
            if cfg["type"] != "khh_xml":
                if not it.get("pub_ts") or it["pub_ts"] < cutoff_ts:
                    continue
            if it.get("is_gnews"):
                gnews_raw_count += 1
                if is_blacklisted(it.get("title", ""), it.get("summary", "")):
                    gnews_blacklisted += 1
                    continue
            else:
                # Also drop out-of-county false positives if any non-official feed matches
                if cfg.get("is_media") and is_blacklisted(it.get("title", ""), ""):
                    continue
                if not it.get("is_official") and any(o in f"{it.get('title','')} {it.get('summary','')}" for o in OUT_OF_COUNTY_BLACKLIST):
                    continue
            tag_proximity(it)
            all_raw.append(it)

    save_cache(cache)

    deduped, removed_gnews = deduplicate_items(all_raw)
    now_ts = datetime.now(TZ).timestamp()
    for it in deduped:
        it["is_old"] = is_old_item(it, now_ts)
        it["read_key"] = read_key(it)
    gnews_kept = sum(1 for x in deduped if x.get("is_gnews"))
    print(
        f"RSS Stats: Google News 原始 {gnews_raw_count} 筆 → 黑名單過濾 {gnews_blacklisted} 筆 "
        f"→ 去重移除 {removed_gnews} 筆 → 最終保留 {gnews_kept} 筆（總計含官方來源共 {len(deduped)} 筆，"
        f"{FRESH_DAYS} 天內或進行中 {sum(1 for x in deduped if not x['is_old'])} 筆，媒體 {len({x.get('media_name') for x in deduped})} 家）"
    )
    return deduped, feed_errors


def sort_items_for_district(items, district_id):
    """Fresh items first; inside each group own district, then neighbours, then newest."""
    near = NEIGHBORS.get(district_id, {})

    def base_weight(it):
        tags = it.get("district_tags", [])
        if district_id in tags:
            w = 100
        else:
            w = max((near[t] for t in tags if t in near), default=0)
            if not w and "nearby" in tags and "city_major" not in tags:
                w = 30
            elif not w and "city_major" in tags:
                w = 5
        return w + it.get("life_boost", 0)

    return sorted(items, key=lambda it: (not it.get("is_old"), base_weight(it), it.get("pub_ts", 0.0)), reverse=True)
