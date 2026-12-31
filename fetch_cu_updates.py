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


def fetch_all_updates() -> List[CuUpdate]:
    """Fetch all official CU feeds safely — one slow portal never blocks the rest."""
    fetchers = [
        ("results", fetch_results),
        ("notifications", fetch_pb_notifications),
        ("timetables", fetch_pb_timetables),
        ("news", fetch_uoc_news),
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
    for u in updates[:12]:
        print(f"[{u.category.upper()}] ({u.published_date or 'Latest'}) {u.title[:90]} -> {u.url}")
