"""Fetch ALL major University of Calicut updates from official portals:
1. Exam Results & Revaluation (results.uoc.ac.in/getlist.php)
2. Pareeksha Bhavan Notifications, Postponements, Cancellations & Re-exams
3. Examination Time Tables (pareekshabhavan.uoc.ac.in/?page=timetable)
4. University General News & Announcements (www.uoc.ac.in/index.php/see-all-news)
"""

from __future__ import annotations

import hashlib
import html
import re
from dataclasses import dataclass
from typing import List

import requests

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    ),
}

RESULTS_URL = "https://results.uoc.ac.in/getlist.php"
PB_NOTIF_URL = "https://pareekshabhavan.uoc.ac.in/?page=notifications"
PB_TT_URL = "https://pareekshabhavan.uoc.ac.in/?page=timetable"
UOC_NEWS_URL = "https://www.uoc.ac.in/index.php/see-all-news"


@dataclass
class CuUpdate:
    item_id: str
    dedup_key: str
    category: str  # result | revaluation | postponement | timetable | notification | news
    title: str
    published_date: str
    source: str
    url: str


_TAG_RE = re.compile(r"<[^>]+>")


def _clean_text(raw: str) -> str:
    txt = _TAG_RE.sub("", raw)
    txt = html.unescape(txt)
    txt = re.sub(r"\s+", " ", txt).strip()
    return txt


def _dedup_key(title: str) -> str:
    norm = re.sub(r"[^a-z0-9\u0d00-\u0d7f]+", " ", title.lower()).strip()
    return hashlib.sha1(norm.encode("utf-8")).hexdigest()[:14]


def _classify(default_cat: str, title: str) -> str:
    low = title.lower()
    if any(k in low for k in ("postpon", "cancel", "re-exam", "re exam", "reschedul", "defer")):
        return "postponement"
    if "revaluation" in low or "scrutiny" in low:
        return "revaluation"
    if "time table" in low or "timetable" in low:
        return "timetable"
    if "revised notification" in low and default_cat == "timetable":
        return "postponement"
    if default_cat == "timetable" and any(k in low for k in ("expression of interest", "eoi", "notification", "position list")):
        return "notification"
    return default_cat


_RESULT_ROW_RE = re.compile(
    r"<tr>\s*<td><a[^>]*\bid=['\"](?P<id>\d+)['\"][^>]*>(?P<title>.*?)</a></td>"
    r"\s*<td>(?P<date>[^<]+)</td>\s*</tr>",
    re.IGNORECASE | re.DOTALL,
)


def fetch_results(limit: int = 10, timeout: int = 20) -> List[CuUpdate]:
    hdr = {**HEADERS, "Referer": "https://results.uoc.ac.in/"}
    resp = requests.post(RESULTS_URL, data={"cour_id": "ALL", "start": "0"}, headers=hdr, timeout=timeout)
    resp.raise_for_status()
    items: List[CuUpdate] = []
    for m in _RESULT_ROW_RE.finditer(resp.text):
        title = _clean_text(m.group("title"))
        pub_date = _clean_text(m.group("date"))
        if not title:
            continue
        cat = _classify("result", title)
        items.append(
            CuUpdate(
                item_id=f"res_{m.group('id')}",
                dedup_key=_dedup_key(title),
                category=cat,
                title=title,
                published_date=pub_date,
                source="CU Results Portal",
                url="https://results.uoc.ac.in/",
            )
        )
        if len(items) >= limit:
            break
    return items


_PB_NOTIF_RE = re.compile(
    r"notification-card[\s\S]*?<h4[^>]*>(?P<title>[\s\S]*?)</h4>"
    r"[\s\S]*?<span[^>]*>\s*(?P<date>\d{1,2}\s+[A-Za-z]{3}\s+\d{4})\s*</span>"
    r"[\s\S]*?<a[^>]*href=['\"](?P<href>[^'\"]+)['\"]",
    re.IGNORECASE,
)


def fetch_pb_notifications(limit: int = 10, timeout: int = 20) -> List[CuUpdate]:
    resp = requests.get(PB_NOTIF_URL, headers=HEADERS, timeout=timeout)
    resp.raise_for_status()
    items: List[CuUpdate] = []
    for m in _PB_NOTIF_RE.finditer(resp.text):
        title = _clean_text(m.group("title"))
        pub_date = _clean_text(m.group("date"))
        href = html.unescape(m.group("href").strip())
        if href.startswith("/"):
            href = "https://pareekshabhavan.uoc.ac.in" + href
        if not title:
            continue
        dk = _dedup_key(title)
        cat = _classify("notification", title)
        items.append(
            CuUpdate(
                item_id=f"not_{dk}",
                dedup_key=dk,
                category=cat,
                title=title,
                published_date=pub_date,
                source="Pareeksha Bhavan Notifications",
                url=href or PB_NOTIF_URL,
            )
        )
        if len(items) >= limit:
            break
    return items


_PB_TT_RE = re.compile(
    r"timetable-card[\s\S]*?<h4[^>]*>(?P<title>[\s\S]*?)</h4>"
    r"[\s\S]*?(?:<span[^>]*>\s*(?P<date>\d{1,2}\s+[A-Za-z]{3}\s+\d{4})\s*</span>)?"
    r"[\s\S]*?<a[^>]*href=['\"](?P<href>[^'\"]+)['\"]",
    re.IGNORECASE,
)


def fetch_pb_timetables(limit: int = 10, timeout: int = 20) -> List[CuUpdate]:
    resp = requests.get(PB_TT_URL, headers=HEADERS, timeout=timeout)
    resp.raise_for_status()
    items: List[CuUpdate] = []
    for m in _PB_TT_RE.finditer(resp.text):
        title = _clean_text(m.group("title"))
        pub_date = _clean_text(m.group("date") or "")
        href = html.unescape(m.group("href").strip())
        if href.startswith("/"):
            href = "https://pareekshabhavan.uoc.ac.in" + href
        if not title:
            continue
        dk = _dedup_key(title)
        cat = _classify("timetable", title)
        items.append(
            CuUpdate(
                item_id=f"tt_{dk}",
                dedup_key=dk,
                category=cat,
                title=title,
                published_date=pub_date,
                source="Pareeksha Bhavan Time Table",
                url=href or PB_TT_URL,
            )
        )
        if len(items) >= limit:
            break
    return items


_UOC_NEWS_RE = re.compile(
    r"<a[^>]+href=['\"](?P<href>/index\.php/see-all-news/item/\d+[^'\"]*)['\"][^>]*>(?P<title>[\s\S]*?)</a>",
    re.IGNORECASE,
)


def fetch_uoc_news(limit: int = 8, timeout: int = 20) -> List[CuUpdate]:
    resp = requests.get(UOC_NEWS_URL, headers=HEADERS, timeout=timeout)
    resp.raise_for_status()
    items: List[CuUpdate] = []
    seen_hrefs = set()
    for m in _UOC_NEWS_RE.finditer(resp.text):
        href = "https://www.uoc.ac.in" + html.unescape(m.group("href").strip())
        title = _clean_text(m.group("title"))
        if not title or len(title) < 12 or href in seen_hrefs:
            continue
        seen_hrefs.add(href)
        id_m = re.search(r"/item/(\d+)", href)
        nid = id_m.group(1) if id_m else _dedup_key(title)
        cat = _classify("news", title)
        items.append(
            CuUpdate(
                item_id=f"news_{nid}",
                dedup_key=_dedup_key(title),
                category=cat,
                title=title,
                published_date="",
                source="University of Calicut News",
                url=href,
            )
        )
        if len(items) >= limit:
            break
    return items


CDOE_NOTIF_URL = "https://cdoe.uoc.ac.in/notification/"
ADMISSION_NEWS_URL = "https://admission.uoc.ac.in/admissionnews"

_MEDIA_RELEVANCE_RE = re.compile(
    r"(കാലിക്കറ്റ്\s*(സർവകലാശാല|യൂണിവേഴ്സിറ്റി|വി\.?\s*സി|സർവ്വകലാശാല)|"
    r"calicut\s*university|university\s*of\s*calicut|തേഞ്ഞിപ്പലം\s*സർവകലാശാല|"
    r"പരീക്ഷാഭവൻ|pareeksha\s*bhavan|\bfyugp\b|\bpgcap\b|\bugcap\b|\bcdoe\b)",
    re.IGNORECASE,
)
_MEDIA_GENERIC_RE = re.compile(
    r"^\s*(calicut\s*university|university\s*of\s*calicut|കാലിക്കറ്റ്\s*(സർവകലാശാല|യൂണിവേഴ്സിറ്റി)|news|home)\s*$",
    re.IGNORECASE,
)


def fetch_cdoe_notifications(limit: int = 5, timeout: int = 20) -> List[CuUpdate]:
    """Fetch Distance Education / CDOE notifications (cdoe.uoc.ac.in has a legacy SSL cert)."""
    import urllib3
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    resp = requests.get(CDOE_NOTIF_URL, headers=HEADERS, timeout=timeout, verify=False)
    resp.raise_for_status()
    items: List[CuUpdate] = []
    seen_hrefs = set()
    for m in re.finditer(r"<a[^>]+href=['\"](?P<href>[^'\"]+\.pdf)['\"][^>]*>(?P<title>[\s\S]*?)</a>", resp.text, re.IGNORECASE):
        href = html.unescape(m.group("href").strip())
        if "cdoe.uoc.ac.in/wp-content/uploads/" not in href or href in seen_hrefs:
            continue
        title = _clean_text(m.group("title"))
        if not title or len(title) < 16:
            continue
        seen_hrefs.add(href)
        ym = re.search(r"/uploads/(\d{4})/(\d{2})/", href)
        pub_date = f"{ym.group(1)}-{ym.group(2)}" if ym else ""
        # Skip stale archived notices older than the current/previous month
        if ym:
            from datetime import datetime, timezone
            now_utc = datetime.now(timezone.utc)
            months_old = (now_utc.year - int(ym.group(1))) * 12 + (now_utc.month - int(ym.group(2)))
            if months_old > 1:
                continue
        dk = _dedup_key(title)
        cat = _classify("notification", f"CDOE {title}")
        items.append(
            CuUpdate(
                item_id=f"cdoe_{dk}",
                dedup_key=dk,
                category=cat,
                title=title if "cdoe" in title.lower() or "online" in title.lower() else f"CDOE (Distance): {title}",
                published_date=pub_date,
                source="CDOE (Distance Education)",
                url=href,
            )
        )
        if len(items) >= limit:
            break
    return items


def fetch_admission_news(limit: int = 5, timeout: int = 20) -> List[CuUpdate]:
    """Fetch official Calicut University Admission / Entrance / CAP updates."""
    resp = requests.get(ADMISSION_NEWS_URL, headers=HEADERS, timeout=timeout)
    resp.raise_for_status()
    items: List[CuUpdate] = []
    seen_hrefs = set()
    for m in re.finditer(r"<a[^>]+href=['\"](?P<href>[^'\"]*downloads/[^'\"]+\.pdf)['\"][^>]*>(?P<title>[\s\S]*?)</a>", resp.text, re.IGNORECASE):
        href = html.unescape(m.group("href").strip())
        if not href.startswith("http"):
            href = "https://admission.uoc.ac.in/" + href.lstrip("/")
        if href in seen_hrefs:
            continue
        title = _clean_text(m.group("title"))
        if not title or len(title) < 14:
            continue
        seen_hrefs.add(href)
        dk = _dedup_key(title)
        cat = _classify("notification", title)
        items.append(
            CuUpdate(
                item_id=f"adm_{dk}",
                dedup_key=dk,
                category=cat,
                title=title,
                published_date="",
                source="CU Admission Portal",
                url=href,
            )
        )
        if len(items) >= limit:
            break
    return items


def fetch_cu_media_news(limit: int = 5, max_age_hours: int = 24, timeout: int = 15) -> List[CuUpdate]:
    """Fetch fresh Calicut University news from Mathrubhumi, Manorama, Madhyamam, Asianet, OneIndia, Samakalika Malayalam, DoolNews, Zayan & SelectYourUniversity via Google News RSS."""
    import email.utils
    import xml.etree.ElementTree as ET
    from datetime import datetime, timedelta, timezone
    from urllib.parse import quote

    ist = timezone(timedelta(hours=5, minutes=30))
    cutoff = datetime.now(ist) - timedelta(hours=max_age_hours)
    queries = [
        (
            '("Calicut University" OR "University of Calicut") '
            '(site:mathrubhumi.com OR site:manoramaonline.com OR site:madhyamam.com '
            'OR site:asianetnews.com OR site:malayalam.oneindia.com '
            'OR site:samakalikamalayalam.com OR site:doolnews.com '
            'OR site:zayan.in OR site:selectyouruniversity.com)',
            "en", "IN:en",
        ),
        (
            '("കാലിക്കറ്റ് സർവകലാശാല" OR "കാലിക്കറ്റ് യൂണിവേഴ്സിറ്റി") '
            '(site:mathrubhumi.com OR site:manoramaonline.com OR site:madhyamam.com '
            'OR site:asianetnews.com OR site:malayalam.oneindia.com '
            'OR site:samakalikamalayalam.com OR site:doolnews.com)',
            "ml", "IN:ml",
        ),
        ('"Calicut University"', "en", "IN:en"),
        ('"കാലിക്കറ്റ് സർവകലാശാല"', "ml", "IN:ml"),
        ('"കാലിക്കറ്റ് യൂണിവേഴ്സിറ്റി"', "ml", "IN:ml"),
    ]
    items: List[CuUpdate] = []
    seen_norm = set()

    for q, hl, ceid in queries:
        rss_url = f"https://news.google.com/rss/search?q={quote(q + ' when:2d')}&hl={hl}&gl=IN&ceid={ceid}"
        try:
            resp = requests.get(rss_url, headers=HEADERS, timeout=timeout)
            if resp.status_code != 200 or not resp.text:
                continue
            root = ET.fromstring(resp.text)
        except Exception:
            continue

        for it in root.findall(".//item"):
            raw_title = _clean_text(it.findtext("title") or "")
            link = (it.findtext("link") or "").strip()
            pub_raw = (it.findtext("pubDate") or "").strip()
            src = _clean_text(it.findtext("source") or "Kerala News")
            try:
                dt_ist = email.utils.parsedate_to_datetime(pub_raw).astimezone(ist)
            except Exception:
                continue
            if dt_ist < cutoff:
                continue
            clean_title = re.sub(r"\s*-\s*[^-]+$", "", raw_title).strip() if " - " in raw_title else raw_title
            if _MEDIA_GENERIC_RE.match(clean_title) or len(clean_title) < 18:
                continue
            if not _MEDIA_RELEVANCE_RE.search(raw_title):
                continue
            dk = _dedup_key(clean_title)
            if dk in seen_norm:
                continue
            seen_norm.add(dk)
            items.append(
                CuUpdate(
                    item_id=f"media_{dk}",
                    dedup_key=dk,
                    category="news",
                    title=f"{clean_title} ({src})",
                    published_date=dt_ist.strftime("%Y-%m-%d"),
                    source=src,
                    url=link,
                )
            )
            if len(items) >= limit:
                return items
    return items


def fetch_all_updates() -> List[CuUpdate]:
    """Fetch all official CU feeds + verified Manorama/Mathrubhumi/Kerala CU news safely."""
    fetchers = [
        ("results", fetch_results),
        ("notifications", fetch_pb_notifications),
        ("timetables", fetch_pb_timetables),
        ("cdoe", fetch_cdoe_notifications),
        ("admissions", fetch_admission_news),
        ("news", fetch_uoc_news),
        ("media_news", fetch_cu_media_news),
    ]
    all_items: List[CuUpdate] = []
    seen_dk = set()
    for name, fn in fetchers:
        try:
            batch = fn()
            print(f"Fetched {len(batch)} items from {name}")
            for it in batch:
                if it.dedup_key in seen_dk:
                    continue
                seen_dk.add(it.dedup_key)
                all_items.append(it)
        except Exception as exc:
            print(f"[WARN] Failed fetching {name}: {exc}")
    return all_items


if __name__ == "__main__":
    updates = fetch_all_updates()
    for u in updates[:25]:
        print(f"[{u.category.upper()}] ({u.published_date or 'Latest'}) [{u.source}] {u.title[:85]}")
