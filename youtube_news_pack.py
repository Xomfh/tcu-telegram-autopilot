"""Automated Malayalam YouTube + NotebookLM (Gemini Notebook) video pack generator for TCU.

Scheduled IST video slots (ALWAYS long-form 16:9 Explainer videos — NEVER Shorts!):
  8:00 AM, 11:00 AM, 1:00 PM, 4:00 PM, 5:00 PM, 8:00 PM IST

At each slot:
- Collects Calicut University news across major Kerala outlets (Manorama, Mathrubhumi,
  Asianet News, MediaOne, News18, DoolNews, Kerala Kaumudi, etc.) + official UoC portals
  from yesterday & today (IST).
- Filters out any item already covered in an earlier video via `seen_news_keys`.
- If NO new updates/news are found for that slot, SKIPS cleanly (no video generated/posted).
- Otherwise bundles all unseen updates into ONE categorized 16:9 Whiteboard Explainer video,
  sends the pack + thumbnail + playable MP4 to personal Telegram DM, and uploads to YouTube.
"""

from __future__ import annotations

import argparse
import email.utils
import hashlib
import json
import os
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional
from urllib.parse import quote

import requests

from fetch_cu_updates import fetch_all_updates

ROOT = Path(__file__).resolve().parent
YT_STATE_FILE = ROOT / "state" / "yt_state.json"
LATEST_BATCH_FILE = ROOT / "output" / "latest_batch.json"
PACKS_DIR = ROOT / "output" / "youtube_packs"

IST = timezone(timedelta(hours=5, minutes=30))
# Scheduled video hours in IST (hour 0-23 -> display label)
VIDEO_SLOTS_IST: dict[int, str] = {
    8: "8:00 AM",
    11: "11:00 AM",
    13: "1:00 PM",
    16: "4:00 PM",
    17: "5:00 PM",
    20: "8:00 PM",
}
YOUTUBE_CHANNEL_URL = "https://www.youtube.com/@trollcalicutuniversity"
STUDY_GROUP_LINK = "https://linktr.ee/troll_calicut_university"

PRIORITY_SOURCES = (
    "manorama",
    "mathrubhumi",
    "asianet",
    "mediaone",
    "news18",
    "doolnews",
    "kerala kaumudi",
    "kaumudi",
    "deshabhimani",
    "madhyamam",
    "the hindu",
    "times of india",
    "new indian express",
    "onmanorama",
    "twentyfour",
    "reporter",
    "malayala manorama",
)

RELEVANCE_RE = re.compile(
    r"(കാലിക്കറ്റ്\s*(സർവകലാശാല|യൂണിവേഴ്സിറ്റി|വി\.?\s*സി|സർവ്വകലാശാല)|"
    r"calicut\s*university|university\s*of\s*calicut|തേഞ്ഞിപ്പലം\s*സർവകലാശാല|"
    r"പരീക്ഷാഭവൻ|pareeksha\s*bhavan|\bfyugp\b|\bpgcap\b|\bugcap\b|\bcdoe\b)",
    re.IGNORECASE,
)

GENERIC_TITLE_RE = re.compile(
    r"^\s*(calicut\s*university|university\s*of\s*calicut|കാലിക്കറ്റ്\s*(സർവകലാശാല|യൂണിവേഴ്സിറ്റി)|news|home)\s*$",
    re.IGNORECASE,
)

DATE_TOKEN_RE = re.compile(
    r"(\d{1,2})[-/.](\d{1,2})[-/.](\d{2,4})|"
    r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})|"
    r"(\d{1,2})\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*,?\s+(\d{4})|"
    r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+(\d{1,2}),?\s+(\d{4})",
    re.IGNORECASE,
)

_MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}


def _load_yt_state() -> dict[str, Any]:
    if not YT_STATE_FILE.exists():
        return {
            "last_daily_date": "",
            "last_daily_count": 0,
            "completed_slots": [],
            "seen_news_keys": [],
        }
    try:
        data = json.loads(YT_STATE_FILE.read_text(encoding="utf-8"))
        return {
            "last_daily_date": str(data.get("last_daily_date", "")),
            "last_daily_count": int(data.get("last_daily_count", 0)),
            "completed_slots": list(data.get("completed_slots", [])),
            "seen_news_keys": list(data.get("seen_news_keys", [])),
        }
    except Exception:
        return {
            "last_daily_date": "",
            "last_daily_count": 0,
            "completed_slots": [],
            "seen_news_keys": [],
        }


def _save_yt_state(state: dict[str, Any]) -> None:
    YT_STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    clean = {
        "last_daily_date": state.get("last_daily_date", ""),
        "last_daily_count": int(state.get("last_daily_count", 0)),
        "completed_slots": list(state.get("completed_slots", []))[-120:],
        "seen_news_keys": list(state.get("seen_news_keys", []))[-600:],
    }
    YT_STATE_FILE.write_text(json.dumps(clean, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _norm_key(text: str) -> str:
    cleaned = re.sub(r"\W+", "", (text or "").lower())
    return hashlib.sha1(cleaned[:120].encode("utf-8")).hexdigest()[:12]


def _parse_item_date(raw: str) -> Optional[datetime.date]:
    if not raw:
        return None
    m = DATE_TOKEN_RE.search(raw)
    if not m:
        return None
    try:
        if m.group(1):
            d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
            if y < 100:
                y += 2000
            return datetime(y, mo, d).date()
        if m.group(4):
            y, mo, d = int(m.group(4)), int(m.group(5)), int(m.group(6))
            return datetime(y, mo, d).date()
        if m.group(7):
            d, mo, y = int(m.group(7)), _MONTHS[m.group(8)[:3].lower()], int(m.group(9))
            return datetime(y, mo, d).date()
        if m.group(10):
            mo, d, y = _MONTHS[m.group(10)[:3].lower()], int(m.group(11)), int(m.group(12))
            return datetime(y, mo, d).date()
    except ValueError:
        return None
    return None


def fetch_kerala_news_for_date(target_date: datetime.date) -> list[dict[str, str]]:
    """Fetch verified Calicut University news published on target_date (IST) from major Kerala outlets."""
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
    seen_titles: set[str] = set()
    items: list[dict[str, str]] = []

    for q, hl, ceid in queries:
        url = f"https://news.google.com/rss/search?q={quote(q + ' when:3d')}&hl={hl}&gl=IN&ceid={ceid}"
        try:
            r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=15)
            if r.status_code != 200 or not r.text:
                continue
            root = ET.fromstring(r.text)
        except Exception:
            continue

        for it in root.findall(".//item"):
            raw_title = (it.findtext("title") or "").strip()
            link = (it.findtext("link") or "").strip()
            pub_raw = (it.findtext("pubDate") or "").strip()
            src = (it.findtext("source") or "").strip()
            try:
                dt_ist = email.utils.parsedate_to_datetime(pub_raw).astimezone(IST)
            except Exception:
                continue
            if dt_ist.date() != target_date:
                continue
            # Remove trailing " - Source Name" for cleaner headline check
            clean_title = re.sub(r"\s*-\s*[^-]+$", "", raw_title).strip() if " - " in raw_title else raw_title
            if GENERIC_TITLE_RE.match(clean_title) or len(clean_title) < 18:
                continue
            if not RELEVANCE_RE.search(raw_title):
                continue

            key = re.sub(r"\W+", "", clean_title.lower())[:55]
            if key in seen_titles:
                continue
            seen_titles.add(key)

            src_low = src.lower()
            is_priority = any(p in src_low for p in PRIORITY_SOURCES)
            items.append(
                {
                    "category": "important_news",
                    "title": clean_title,
                    "source": src or "Kerala News",
                    "date": dt_ist.strftime("%Y-%m-%d %H:%M IST"),
                    "url": link,
                    "priority": "1" if is_priority else "2",
                }
            )

    items.sort(key=lambda x: (x["priority"], x["date"]), reverse=False)
    return items


def fetch_official_updates_for_date(target_date: datetime.date) -> list[dict[str, str]]:
    """Fetch official University of Calicut portal updates matching target_date."""
    out: list[dict[str, str]] = []
    try:
        all_updates = fetch_all_updates()
    except Exception as exc:
        print(f"[WARN] Official portal fetch error for daily YT pack: {type(exc).__name__}")
        return out

    for u in all_updates:
        pdate = _parse_item_date(u.published_date) or _parse_item_date(u.title)
        if pdate != target_date:
            continue
        out.append(
            {
                "category": u.category,
                "title": u.title,
                "source": u.source,
                "date": u.published_date or target_date.strftime("%Y-%m-%d"),
                "url": u.url,
                "priority": "1",
            }
        )
    return out


def _group_sections(items: list[dict[str, str]]) -> dict[str, list[dict[str, str]]]:
    order = [
        ("important_news", "1. പ്രധാന വാർത്തകൾ (Important News)"),
        ("results", "2. പുതിയ റിസൾട്ടുകൾ & റിവാലുവേഷൻ"),
        ("timetable", "3. പരീക്ഷാ ടൈം ടേബിളുകൾ"),
        ("notifications", "4. പരീക്ഷാ / അഡ്മിനിസ്ട്രേറ്റീവ് നോട്ടിഫിക്കേഷനുകൾ"),
        ("other", "5. മറ്റ് അറിയിപ്പുകൾ"),
    ]
    buckets: dict[str, list[dict[str, str]]] = {label: [] for _, label in order}

    for it in items:
        cat = (it.get("category") or "other").lower()
        if cat in ("important_news", "news"):
            buckets[order[0][1]].append(it)
        elif cat in ("result", "results", "revaluation"):
            buckets[order[1][1]].append(it)
        elif cat == "timetable":
            buckets[order[2][1]].append(it)
        elif cat in ("notification", "notifications", "postponement"):
            buckets[order[3][1]].append(it)
        else:
            buckets[order[4][1]].append(it)

    return {k: v for k, v in buckets.items() if v}


def build_pack_files(
    mode: str,
    label_date: str,
    items: list[dict[str, str]],
    slot_label: str = "",
) -> Path:
    now_ist = datetime.now(IST)
    stamp = now_ist.strftime("%Y-%m-%d_%H%M")
    slot_slug = re.sub(r"[^a-z0-9]+", "", slot_label.lower()) if slot_label else ""
    if mode == "daily":
        pack_id = f"{label_date}_slot_{slot_slug}" if slot_slug else f"{label_date}_daily"
    else:
        pack_id = f"{stamp}_update_video"
    pack_dir = PACKS_DIR / pack_id
    pack_dir.mkdir(parents=True, exist_ok=True)

    sections = _group_sections(items)
    total = len(items)
    is_daily = mode == "daily"
    display_slot = slot_label or now_ist.strftime("%I:%M %p").lstrip("0")

    if is_daily:
        heading = f"ട്രോൾ കാലിക്കറ്റ് യൂണിവേഴ്സിറ്റി (TCU) — {display_slot} അപ്ഡേറ്റ്സ് ({label_date})"
        title_opts = [
            f"Calicut University News ({display_slot} | {label_date}) | പ്രധാന വാർത്തകൾ & അപ്ഡേറ്റ്സ്",
            f"കാലിക്കറ്റ് യൂണിവേഴ്സിറ്റി {display_slot} പ്രധാന വാർത്തകൾ | TCU Updates ({label_date})",
            f"CALICUT UNIVERSITY DAILY NEWS | Results, Exams & News ({label_date})",
        ]
        thumb_hook = f"{display_slot}\n{total} അപ്ഡേറ്റ്സ്!"
    else:
        heading = f"ട്രോൾ കാലിക്കറ്റ് യൂണിവേഴ്സിറ്റി (TCU) — ലേറ്റസ്റ്റ് അപ്ഡേറ്റ് ({label_date})"
        first_short = re.sub(r"\s+", " ", items[0]["title"])[:42].strip()
        title_opts = [
            f"Calicut University Update: {first_short}" if total == 1 else f"Calicut University Latest {total} Updates ({label_date}) | TCU",
            f"കാലിക്കറ്റ് യൂണിവേഴ്സിറ്റി പുതിയ അപ്ഡേറ്റ്സ് ({label_date}) | വിശദവിവരങ്ങൾ",
            f"CALICUT UNIVERSITY EXAM & RESULT UPDATE | TCU ({label_date})",
        ]
        thumb_hook = "പുതിയ അപ്ഡേറ്റ്!" if total == 1 else f"{total} പുതിയ\nഅപ്ഡേറ്റ്സ്!"

    # 1. notebooklm_source.md
    src_lines = [
        f"# {heading}",
        "",
        "**ചാനൽ:** Troll Calicut University (TCU)",
        f"**തീയതി:** {label_date} | **സ്ലോട്ട്:** {display_slot} IST | **തയ്യാറാക്കിയ സമയം:** {now_ist.strftime('%Y-%m-%d %H:%M IST')}",
        f"**ആകെ വാർത്തകൾ / അപ്ഡേറ്റുകൾ:** {total} എണ്ണം",
        "",
        "## പ്രധാന ആമുഖം",
        (
            f"{display_slot} ബുള്ളറ്റിനിൽ പ്രമുഖ വാർത്താ ചാനലുകളിലും (മനോരമ, മാതൃഭൂമി, ഏഷ്യാനെറ്റ്, മീഡിയവൺ, ന്യൂസ്18 തുടങ്ങിയവ) "
            f"ഔദ്യോഗിക കാലിക്കറ്റ് യൂണിവേഴ്സിറ്റി പോർട്ടലുകളിലും പുതുതായി വന്ന ആകെ {total} പ്രധാന വാർത്തകളും അപ്ഡേറ്റുകളുമാണ് ഉള്ളത്."
            if is_daily
            else f"കാലിക്കറ്റ് യൂണിവേഴ്സിറ്റിയിൽ നിന്നും ഇപ്പോൾ പുറത്തുവന്ന {total} പുതിയ ഔദ്യോഗിക അപ്ഡേറ്റുകളുടെ വിശദാംശങ്ങളാണ് ഈ വീഡിയോയിൽ."
        ),
        "",
    ]

    chapters = ["00:00 ആമുഖം (Intro)"]
    for sec_title, sec_items in sections.items():
        src_lines.append(f"## {sec_title}")
        chapters.append(f"00:XX {sec_title.split('. ', 1)[-1]}")
        for idx, it in enumerate(sec_items, start=1):
            src_lines.append(f"{idx}. **{it['title']}**")
            src_lines.append(f"   - ഉറവിടം: {it['source']} ({it['date']})")
            if it.get("url"):
                src_lines.append(f"   - ലിങ്ക്: {it['url']}")
        src_lines.append("")

    src_lines.extend(
        [
            "## വിദ്യാർത്ഥികൾക്കുള്ള നിർദ്ദേശം (Outro)",
            "എല്ലാ ഔദ്യോഗിക PDF-കളും ലിങ്കുകളും താഴെ ഡിസ്ക്രിപ്ഷനിലുണ്ട്. "
            f"Study material & WhatsApp groups: {STUDY_GROUP_LINK} (ഒന്നിലധികം group-ൽ join ചെയ്യരുത്!). "
            "ഏറ്റവും പുതിയ കാലിക്കറ്റ് യൂണിവേഴ്സിറ്റി അപ്ഡേറ്റുകൾ ഉടൻ അറിയാൻ Troll Calicut University ചാനൽ സബ്സ്ക്രൈബ് ചെയ്യൂ.",
            "",
        ]
    )
    (pack_dir / "notebooklm_source.md").write_text("\n".join(src_lines), encoding="utf-8")

    # 2. notebooklm_prompt.txt — ALWAYS LONG-FORM EXPLAINER (NEVER SHORT!)
    prompt_text = (
        "SETTINGS (Gemini Notebook / NotebookLM Studio -> Video Overview):\n"
        "- Format: Explainer (നീളമുള്ള 16:9 Landscape വീഡിയോ മാത്രം — Short തിരഞ്ഞെടുക്കരുത്! Target: ~5–6 മിനിറ്റ്)\n"
        "- Visual Style: Whiteboard (നിങ്ങളുടെ ചാനൽ മോഡൽ പോലെ വെളുത്ത ക്യാൻവാസ് + നീല Chapter Slides + sketch icons)\n"
        "- Language: Malayalam (Output Language + Video Overview Language രണ്ടും Malayalam ആക്കുക)\n"
        "- Cinematic തിരഞ്ഞെടുക്കരുത് (അത് English-only ആണ്)\n"
        "- Review producer notes: ON (റണ്ടറിങ്ങിന് മുൻപ് തീയതികളും കോഴ്സുകളും ഒന്ന് പരിശോധിക്കുക)\n"
        "- Monetization Tip: വീഡിയോ 8 മിനിറ്റിലധികം വന്നാൽ YouTube Studio-യിൽ Mid-roll ads കൂടി ON ചെയ്യാം.\n\n"
        "COPY-PASTE STEERING PROMPT:\n"
        f'ഇത് "Troll Calicut University" എന്ന യൂട്യൂബ് ചാനലിന് വേണ്ടിയുള്ള {display_slot + " ന്യൂസ് ബുള്ളറ്റിൻ" if is_daily else "വിശദമായ അപ്ഡേറ്റ് വീഡിയോ"} ആണ്.\n'
        "സോഴ്സിൽ നൽകിയ എല്ലാ വാർത്തകളും അപ്ഡേറ്റുകളും ഒരൊറ്റ നീളമുള്ള Landscape (Explainer) വീഡിയോയിൽ വിഭാഗം തിരിച്ച് ക്രമമായി അവതരിപ്പിക്കുക.\n"
        "- ലളിതവും വ്യക്തവും ഊർജ്ജസ്വലവുമായ സംസാരഭാഷാ മലയാളത്തിൽ വിശദമായി അവതരിപ്പിക്കുക (Short അല്ല, പൂർണ്ണമായ ന്യൂസ് വീഡിയോ ശൈലിയിൽ).\n"
        "- കോഴ്സ് പേരുകൾ, സെമസ്റ്റർ നമ്പർ, അഡ്മിഷൻ വർഷം (ഉദാ: FYUGP, CBCSS, CDOE/SDE), തീയതികൾ, വാർത്താ ഉറവിടം, വെബ്സൈറ്റ് പേരുകൾ (results.uoc.ac.in, pareekshabhavan.uoc.ac.in, uoc.ac.in) എന്നിവ മാറ്റാതെ കൃത്യമായി പറയുക.\n"
        "- ഓരോ പ്രധാന വാർത്തയുടെയും അർത്ഥവും വിദ്യാർത്ഥികൾ ശ്രദ്ധിക്കേണ്ട കാര്യവും വ്യക്തമായി വിശദീകരിക്കുക.\n"
        "- സോഴ്സിൽ ഇല്ലാത്ത ഒരു തീയതിയോ വിവരമോ ഒരിക്കലും സ്വന്തമായി ചേർക്കരുത്.\n"
        "- അവസാനം ഡിസ്ക്രിപ്ഷനിലെ ഔദ്യോഗിക ലിങ്കുകളും Study Material Linktree ലിങ്കും പരിശോധിക്കാൻ ഓർമ്മിപ്പിക്കുക, ഒപ്പം Troll Calicut University ചാനൽ സബ്സ്ക്രൈബ് ചെയ്യാൻ പറയുക.\n"
    )
    (pack_dir / "notebooklm_prompt.txt").write_text(prompt_text, encoding="utf-8")

    # 3. youtube_pack.md
    desc_bullets = "\n".join(f"• {it['title']} ({it['source']})" for it in items[:15])
    official_links = (
        "🔗 Official Portals:\n"
        "• Results: https://results.uoc.ac.in/\n"
        "• Notifications: https://pareekshabhavan.uoc.ac.in/?page=notifications\n"
        "• Time Tables: https://pareekshabhavan.uoc.ac.in/?page=timetable\n"
        "• Main Site: https://www.uoc.ac.in/index.php/see-all-news\n\n"
        f"📚 Study material & WhatsApp groups (ഒന്നിലധികം group-ൽ join ചെയ്യരുത്!):\n{STUDY_GROUP_LINK}\n\n"
        "📱 Telegram Channels:\n"
        "• UG: https://t.me/Troll_Calicut_University\n"
        "• PG / Entrance: https://t.me/UG_PG_Entrance_Assistance_TCU"
    )
    tags = (
        "Calicut University, Calicut University Daily News, Calicut University News Today, "
        "Calicut University Updates, Calicut University Results, Calicut University Exam, "
        "FYUGP Calicut University, CDOE Calicut University, UOC News, Pareeksha Bhavan, "
        "Kerala University News, Troll Calicut University, TCU, കാലിക്കറ്റ് സർവകലാശാല, "
        "കാലിക്കറ്റ് യൂണിവേഴ്സിറ്റി വാർത്തകൾ, Calicut University Notification"
    )
    hashtags = "#CalicutUniversity #CalicutUniversityNews #CalicutUniversityUpdates #FYUGP #CUResults #TrollCalicutUniversity #KeralaEducationNews"

    yt_md = [
        f"# YouTube Upload Pack — {heading}",
        "",
        "## Title Options (ഏറ്റവും മികച്ചത് തിരഞ്ഞെടുക്കാം)",
        f"1. `{title_opts[0]}`",
        f"2. `{title_opts[1]}`",
        f"3. `{title_opts[2]}`",
        "",
        "## Video Type & Monetization Checklist",
        "- **Format:** Regular **16:9 Landscape Video** (NOT Shorts!)",
        "- **YouTube Studio:** Upload → Monetization tab → **ON** ചെയ്യുക (API വഴി ഓട്ടോമാറ്റിക് ആയി ON ചെയ്യാൻ സാധാരണ ചാനലുകൾക്ക് കഴിയില്ല).",
        "- **Mid-roll ads:** വീഡിയോ **8:00+ മിനിറ്റ്** ഉണ്ടെങ്കിൽ Mid-roll placements കൂടി ON ചെയ്യാം.",
        "- **Audience:** `No, it's not made for kids`",
        "",
        "## Thumbnail Direction (1280×720 — 16:9)",
        f"- **Bold Text Hook:** `{thumb_hook.replace(chr(10), ' / ')}`",
        "- *(നിങ്ങളുടെ ചാനൽ തംബ്നെയിൽ മോഡൽ അയച്ചുതന്നാൽ ഇതേ ശൈലിയിൽ ഓട്ടോമാറ്റിക് PNG തംബ്നെയിലും ഉണ്ടാക്കിത്തരാം!)*",
        "",
        "## Description (Copy & Paste)",
        "```text",
        f"{label_date}-ലെ കാലിക്കറ്റ് യൂണിവേഴ്സിറ്റി പ്രധാന വാർത്തകളും ഔദ്യോഗിക അപ്ഡേറ്റുകളും ഒരുമിച്ച്!",
        "",
        "ഈ വീഡിയോയിൽ:",
        desc_bullets,
        "",
        "Chapters (വീഡിയോ റണ്ടർ ചെയ്ത ശേഷം സമയം അപ്ഡേറ്റ് ചെയ്യുക):",
        *chapters,
        "",
        official_links,
        "",
        "Disclaimer: അവസാന തീയതികളും പരീക്ഷാ വിവരങ്ങളും എപ്പോഴും ഔദ്യോഗിക UoC PDF നോട്ടിഫിക്കേഷനിൽ ഉറപ്പുവരുത്തുക.",
        "",
        hashtags,
        "```",
        "",
        "## Tags",
        f"`{tags}`",
        "",
        "## Pinned Comment",
        "```text",
        "ഈ അപ്ഡേറ്റുകളിൽ നിങ്ങളുടെ സെമസ്റ്റർ/കോഴ്സ് ഉണ്ടോ? താഴെ കമന്റ് ചെയ്യൂ! 👇",
        "Study material & WhatsApp groups (ഒന്നിലധികം group-ൽ join ചെയ്യരുത്!):",
        STUDY_GROUP_LINK,
        "```",
        "",
    ]
    (pack_dir / "youtube_pack.md").write_text("\n".join(yt_md), encoding="utf-8")
    (pack_dir / "items.json").write_text(json.dumps(items, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # 4. Render 1280x720 YouTube thumbnail matching the channel's broadcast style
    thumb_path = pack_dir / "thumbnail_1280x720.png"
    try:
        from render_yt_thumbnail import pick_hero_style, render_yt_thumbnail

        thumb_lines = [it["title"] for it in items[:4]]
        date_badge = now_ist.strftime("%d %b %Y").upper()
        try:
            d_obj = datetime.strptime(label_date, "%Y-%m-%d")
            date_badge = d_obj.strftime("%d %b %Y").upper()
        except Exception:
            pass
        thumb_style = "navy" if is_daily else pick_hero_style(f"{label_date}:{thumb_lines[0] if thumb_lines else ''}")
        render_yt_thumbnail(
            headlines=thumb_lines,
            output_path=thumb_path,
            top_label="CALICUT UNIVERSITY",
            sub_label="DAILY NEWS" if is_daily else "LATEST UPDATE",
            date_badge=date_badge,
            style=thumb_style,
        )
        print(f"[INFO] Rendered YouTube thumbnail ({thumb_style}): {thumb_path.name}")
    except Exception as exc:
        print(f"[WARN] Thumbnail render skipped ({type(exc).__name__}: {exc})")

    return pack_dir


def send_pack_to_telegram_dm(
    pack_dir: Path,
    mode: str,
    label_date: str,
    total: int,
    slot_label: str = "",
) -> bool:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        print("[INFO] TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID missing — skipping Telegram DM delivery.")
        return False

    label = (
        f"🎬 {slot_label} IST News Pack"
        if mode == "daily" and slot_label
        else ("🎬 Daily News Pack" if mode == "daily" else "🎬 പുതിയ YouTube Video Pack")
    )
    msg = (
        f"{label} ({label_date})\n"
        f"ആകെ പുതിയ വാർത്തകൾ/അപ്ഡേറ്റുകൾ: {total} എണ്ണം\n"
        "ഫോർമാറ്റ്: Long-form Explainer (Short അല്ല)\n\n"
        "താഴെ അയച്ചിട്ടുള്ള 1280×720 Thumbnail + 3 ഫയലുകൾ Gemini Notebook / NotebookLM-ലും YouTube Studio-യിലും നേരെ ഉപയോഗിക്കാം.\n"
        "YouTube Studio → Monetization ON ചെയ്യാൻ മറക്കരുത്!"
    )
    try:
        requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat_id, "text": msg, "disable_web_page_preview": True},
            timeout=20,
        )
        thumb_path = pack_dir / "thumbnail_1280x720.png"
        if thumb_path.exists():
            with thumb_path.open("rb") as tf:
                requests.post(
                    f"https://api.telegram.org/bot{token}/sendPhoto",
                    data={"chat_id": chat_id, "caption": f"YouTube Thumbnail (1280×720) — {label_date}"},
                    files={"photo": ("thumbnail_1280x720.png", tf)},
                    timeout=30,
                )
            time.sleep(0.5)
        for fname in ("notebooklm_source.md", "notebooklm_prompt.txt", "youtube_pack.md"):
            fpath = pack_dir / fname
            if not fpath.exists():
                continue
            with fpath.open("rb") as fh:
                r = requests.post(
                    f"https://api.telegram.org/bot{token}/sendDocument",
                    data={"chat_id": chat_id, "caption": fname},
                    files={"document": (fname, fh)},
                    timeout=30,
                )
            if r.status_code != 200:
                print(f"[WARN] Telegram sendDocument failed for {fname} ({r.status_code})")
            time.sleep(0.5)
        print(f"[INFO] Sent YouTube pack ({pack_dir.name}) to personal Telegram DM.")
        return True
    except Exception as exc:
        print(f"[WARN] Telegram YouTube pack delivery error: {type(exc).__name__}")
        return False


def _send_video_to_telegram_dm(
    mp4_path: Path,
    label_date: str,
    mode: str,
    slot_label: str = "",
) -> bool:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id or not mp4_path.exists():
        return False
    size_mb = mp4_path.stat().st_size / (1024 * 1024)
    if size_mb > 48:
        print(f"[WARN] Video too large for Telegram Bot API ({size_mb:.1f} MB > 48 MB) — skipping DM video.")
        return False
    label = f"{slot_label} IST News" if (mode == "daily" and slot_label) else ("Daily News" if mode == "daily" else "Latest Update")
    caption = f"🎬 TCU 16:9 YouTube Video ({label} — {label_date}) | Short അല്ല"
    try:
        with mp4_path.open("rb") as vf:
            r = requests.post(
                f"https://api.telegram.org/bot{token}/sendVideo",
                data={
                    "chat_id": chat_id,
                    "caption": caption,
                    "supports_streaming": "true",
                },
                files={"video": (mp4_path.name, vf, "video/mp4")},
                timeout=120,
            )
        if r.status_code == 200 and r.json().get("ok"):
            print(f"[INFO] Sent 16:9 MP4 video ({size_mb:.2f} MB) to personal Telegram DM.")
            return True
        print(f"[WARN] Telegram sendVideo failed ({r.status_code}): {r.text[:200]}")
        return False
    except Exception as exc:
        print(f"[WARN] Telegram sendVideo error: {type(exc).__name__}")
        return False


def _build_yt_hashtags(combined_text: str, is_daily: bool = False) -> tuple[list[str], str, list[str]]:
    """Return (title_hashtags, description_hashtags, extra_video_tags).

    Rules:
    - Always includes #calicutuniversity.
    - Daily News (6 scheduled IST slots) always includes #fyugp (plus #3YearDegree / #PG when present).
    - Non-daily videos include #fyugp, #3YearDegree, and/or #PG based on actual content.
    """
    low = (combined_text or "").lower()
    is_fyugp = is_daily or bool(re.search(r"(fyugp|4[\s\-]*വർഷ|4[\s\-]*year|four[\s\-]*year)", low))
    is_3yr = bool(
        re.search(
            r"(3[\s\-]*വർഷ|3[\s\-]*year|three[\s\-]*year|cbcss|\bb\.?\s*com\b|\bb\.?\s*sc\b|"
            r"\bbba\b|\bbca\b|\bba\b|\bug\b|യുജി|ഡിഗ്രി|ബിരുദ(?!ാനന്തര))",
            low,
        )
    )
    is_pg = bool(
        re.search(
            r"(\bpg\b|\bma\b|\bm\.?\s*sc\b|\bm\.?\s*com\b|\bmba\b|\bmca\b|\bllm\b|"
            r"\bb\.?\s*ed\b|entrance|പിജി|എൻട്രൻസ്|ബിരുദാനന്തര)",
            low,
        )
    )

    title_tags = ["#calicutuniversity"]
    extra_tags: list[str] = []
    if is_fyugp:
        title_tags.append("#fyugp")
        extra_tags.append("FYUGP")
    if is_3yr:
        title_tags.append("#3YearDegree")
        extra_tags.append("3 Year Degree")
    if is_pg:
        title_tags.append("#PG")
        extra_tags.append("PG Calicut University")

    desc_list = list(title_tags)
    desc_list.extend(["#CalicutUniversityNews", "#CalicutUniversityUpdates"])
    if any(k in low for k in ("result", "റിസൾട്ട്", "ഫലം")):
        desc_list.append("#CUResults")
    if any(k in low for k in ("timetable", "time table", "ടൈംടേബിൾ", "exam", "പരീക്ഷ")):
        desc_list.append("#CUExams")
    if any(k in low for k in ("cdoe", "sde", "distance")):
        desc_list.append("#CDOE")
    desc_list.extend(["#PareekshaBhavan", "#TrollCalicutUniversity", "#KeralaStudents"])
    return title_tags, " ".join(dict.fromkeys(desc_list)), extra_tags


def _maybe_render_and_upload_youtube(
    pack_dir: Path,
    mode: str,
    label_date: str,
    items: list[dict[str, str]],
    dry_run: bool = False,
    slot_label: str = "",
) -> Optional[dict[str, str]]:
    is_daily = mode == "daily"
    thumb_path = pack_dir / "thumbnail_1280x720.png"
    mp4_path = pack_dir / "news_video_16x9.mp4"
    source_md = pack_dir / "notebooklm_source.md"
    prompt_file = pack_dir / "notebooklm_prompt.txt"
    slot_tag = f"{slot_label} | " if slot_label else ""

    # 1. Try real Google NotebookLM (Gemini Notebook) Whiteboard Explainer first if configured
    rendered_ok = False
    try:
        from notebooklm_video import generate_notebooklm_video, is_notebooklm_configured

        if is_notebooklm_configured() and source_md.exists():
            raw_prompt = prompt_file.read_text(encoding="utf-8") if prompt_file.exists() else ""
            if "COPY-PASTE STEERING PROMPT:" in raw_prompt:
                steering_prompt = raw_prompt.split("COPY-PASTE STEERING PROMPT:", 1)[1].strip()
            else:
                steering_prompt = raw_prompt.strip()
            nb_title = (
                f"TCU News {label_date} {slot_label}".strip()
                if is_daily
                else f"TCU Update {label_date}"
            )
            rendered_ok = generate_notebooklm_video(
                title=nb_title,
                source_md=source_md,
                prompt_text=steering_prompt,
                output_mp4=mp4_path,
                language="ml",
                style="whiteboard",
                video_format="explainer",
            )
    except Exception as exc:
        print(f"[WARN] NotebookLM auto-video skipped ({type(exc).__name__}: {exc})")

    # 2. Fallback to local 16:9 Malayalam news video renderer if NotebookLM isn't configured or failed
    if not rendered_ok:
        try:
            from make_yt_video import build_yt_video

            build_yt_video(
                items=items,
                label_date=label_date,
                mode=mode,
                output_mp4=mp4_path,
                thumbnail_path=thumb_path if thumb_path.exists() else None,
            )
            print(f"[INFO] Rendered 16:9 fallback MP4: {mp4_path.name} ({mp4_path.stat().st_size // 1024} KB)")
            rendered_ok = True
        except Exception as exc:
            print(f"[WARN] 16:9 fallback video render failed ({type(exc).__name__}: {exc})")
            return None

    if dry_run:
        return {"video_id": "DRY_RUN", "watch_url": "", "monetization_url": "", "privacy": "private"}

    # 3. Always send the playable 16:9 MP4 straight to the owner's Telegram DM (max 50MB Bot API limit)
    _send_video_to_telegram_dm(mp4_path, label_date, mode, slot_label=slot_label)

    # 4. Upload to YouTube only when YT_* secrets are configured
    try:
        from upload_youtube import is_youtube_configured, upload_video_to_youtube
    except Exception as exc:
        print(f"[WARN] YouTube upload module unavailable: {type(exc).__name__}")
        return None

    if not is_youtube_configured():
        print("[INFO] YouTube API secrets not set — skipping automatic YouTube upload.")
        return None

    def _clean_md(raw_s: str) -> str:
        s = (raw_s or "").replace("*", "").replace("_", " ")
        s = re.sub(r"[ \t]+", " ", s)
        s = re.sub(r"\n{3,}", "\n\n", s)
        return s.strip()

    combined_low = " ".join(it["title"] for it in items[:10]).lower()
    title_tags, hashtags, extra_tags = _build_yt_hashtags(combined_low, is_daily=is_daily)

    first_raw = _clean_md(items[0]["title"]).splitlines()[0].strip()
    if len(first_raw) > 64:
        first_short = first_raw[:64].rsplit(" ", 1)[0].strip(" ,:-….")
    else:
        first_short = first_raw

    if is_daily:
        base_title = f"Calicut University Daily News ({slot_tag}{label_date})"
    else:
        base_title = (
            first_short
            if len(items) == 1 and first_short
            else f"Calicut University Latest {len(items)} Updates ({label_date}) | TCU"
        )
    # Append exact program hashtags (#calicutuniversity + #fyugp/#3YearDegree/#PG) when space permits
    suffix = " " + " ".join(title_tags)
    if len(base_title) + len(suffix) <= 98:
        title = base_title + suffix
    elif len(base_title) + len(" #calicutuniversity") <= 98:
        title = base_title + " #calicutuniversity"
    else:
        title = base_title[:98].rsplit(" ", 1)[0].strip(" ,:-|")

    if len(items) == 1:
        body_block = _clean_md(items[0]["title"])
    else:
        body_block = "\n".join(f"• {_clean_md(it['title'])} ({it['source']})" for it in items[:15])

    description = (
        f"{label_date} ({slot_label or 'Latest'} IST)-ലെ കാലിക്കറ്റ് യൂണിവേഴ്സിറ്റി പ്രധാന അപ്ഡേറ്റ്!\n\n"
        f"{body_block}\n\n"
        "📍 Location: University of Calicut, Thenhipalam, Kerala\n\n"
        "🔗 Official Portals:\n"
        "• Results: https://results.uoc.ac.in/\n"
        "• Notifications: https://pareekshabhavan.uoc.ac.in/?page=notifications\n"
        "• Time Tables: https://pareekshabhavan.uoc.ac.in/?page=timetable\n"
        "• Main Site: https://www.uoc.ac.in/index.php/see-all-news\n\n"
        f"📚 Study material & WhatsApp groups (ഒന്നിലധികം group-ൽ join ചെയ്യരുത്!):\n{STUDY_GROUP_LINK}\n\n"
        "📱 Telegram Channels:\n"
        "• UG: https://t.me/Troll_Calicut_University\n"
        "• PG / Entrance: https://t.me/UG_PG_Entrance_Assistance_TCU\n\n"
        f"{hashtags}"
    )
    tags = list(dict.fromkeys([
        "Calicut University", "Calicut University Daily News", "Calicut University News Today",
        "Calicut University Updates", "Calicut University Results", "Calicut University Exam",
        *extra_tags,
        "CDOE Calicut University", "UOC News", "Pareeksha Bhavan",
        "Troll Calicut University", "TCU", "കാലിക്കറ്റ് സർവകലാശാല",
    ]))
    try:
        res = upload_video_to_youtube(
            video_path=mp4_path,
            title=title,
            description=description,
            tags=tags,
            thumbnail_path=thumb_path if thumb_path.exists() else None,
        )
        print(
            f"[INFO] Uploaded YouTube 16:9 video! ID={res['video_id']} "
            f"privacy={res['privacy']} thumb={res['thumbnail_uploaded']} loc={res.get('location_set', 'false')}"
        )
        return res
    except Exception as exc:
        print(f"[WARN] YouTube upload failed ({type(exc).__name__}: {exc})")
        return None


def _notify_yt_uploaded(
    yt_res: dict[str, str],
    label_date: str,
    mode: str,
    slot_label: str = "",
) -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id or not yt_res.get("video_id") or yt_res["video_id"] == "DRY_RUN":
        return
    label = f"{slot_label} IST News" if (mode == "daily" and slot_label) else ("Daily News" if mode == "daily" else "Latest Update")
    msg = (
        f"✅ YouTube 16:9 വീഡിയോ അപ്ലോഡ് ചെയ്തു! ({label} — {label_date})\n"
        f"• Privacy: {yt_res['privacy']}\n"
        f"• Custom Thumbnail: {'Uploaded ✅' if yt_res.get('thumbnail_uploaded') == 'true' else 'Check Studio'}\n"
        "• AI Disclosure: ON ✅\n"
        "• Format: Regular 16:9 Video (Short അല്ല)\n\n"
        f"💰 Monetization ON ആക്കാൻ:\n{yt_res['monetization_url']}\n\n"
        f"🎬 Video Link:\n{yt_res['watch_url']}"
    )
    try:
        requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat_id, "text": msg, "disable_web_page_preview": True},
            timeout=20,
        )
    except Exception:
        pass


def _collect_unseen_updates(state: dict[str, Any], dates: list[datetime.date]) -> tuple[list[dict[str, str]], int, int]:
    """Fetch Kerala media news + official UoC updates across dates, excluding already-seen keys."""
    seen_keys = set(state.get("seen_news_keys", []))
    news_total = 0
    official_total = 0
    combined: list[dict[str, str]] = []

    for d in dates:
        n_items = fetch_kerala_news_for_date(d)
        o_items = fetch_official_updates_for_date(d)
        news_total += len(n_items)
        official_total += len(o_items)
        combined.extend(n_items)
        combined.extend(o_items)

    deduped: list[dict[str, str]] = []
    seen_local: set[str] = set()
    for it in combined:
        k = _norm_key(it["title"])
        if k in seen_local or k in seen_keys:
            continue
        seen_local.add(k)
        deduped.append(it)
    return deduped, news_total, official_total


def run_scheduled_slot(state: dict[str, Any], force: bool = False, dry_run: bool = False) -> int:
    now_ist = datetime.now(IST)
    today = now_ist.date()
    yesterday = (now_ist - timedelta(days=1)).date()
    today_str = today.strftime("%Y-%m-%d")

    if force:
        slot_label = VIDEO_SLOTS_IST.get(now_ist.hour, now_ist.strftime("%I:%M %p").lstrip("0"))
        slot_key = f"{today_str}_manual_{now_ist.strftime('%H%M')}"
    else:
        slot_label = VIDEO_SLOTS_IST.get(now_ist.hour, "")
        if not slot_label or now_ist.minute > 49:
            slots_str = ", ".join(VIDEO_SLOTS_IST.values())
            print(
                f"[INFO] Outside scheduled video slots ({slots_str} IST) "
                f"— now IST: {now_ist.strftime('%H:%M')} — skipping."
            )
            return 0
        slot_key = f"{today_str}_{now_ist.hour:02d}"
        if slot_key in state.get("completed_slots", []):
            print(f"[INFO] Video slot {slot_label} ({slot_key}) already processed today — skipping.")
            return 0

    # Check both yesterday and today (IST) and strictly filter out items already sent in earlier slots
    dates_to_check = [yesterday, today]
    deduped, news_count, official_count = _collect_unseen_updates(state, dates_to_check)

    if not deduped:
        print(
            f"[INFO] No NEW Calicut University updates/news for {slot_label} IST ({today_str}) "
            "— skipping video creation & posting."
        )
        if not dry_run:
            _tok = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
            _cid = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
            if _tok and _cid:
                try:
                    requests.post(
                        f"https://api.telegram.org/bot{_tok}/sendMessage",
                        json={
                            "chat_id": _cid,
                            "text": (
                                f"ℹ️ {slot_label} IST ({today_str}): പുതിയ Calicut University അപ്ഡേറ്റ് / വാർത്ത ഇല്ല.\n"
                                "അതുകൊണ്ട് ഈ സ്ലോട്ടിലെ YouTube വീഡിയോ പബ്ലിഷ് ചെയ്തിട്ടില്ല (skip ചെയ്തു)."
                            ),
                            "disable_web_page_preview": True,
                        },
                        timeout=15,
                    )
                except Exception:
                    pass
            if not force:
                state.setdefault("completed_slots", []).append(slot_key)
                _save_yt_state(state)
        return 0

    pack_dir = build_pack_files("daily", today_str, deduped, slot_label=slot_label)
    print(
        f"[INFO] Built {slot_label} IST YouTube pack: {pack_dir} "
        f"({len(deduped)} NEW unique item(s); scanned {news_count} news + {official_count} official)"
    )
    if not dry_run:
        send_pack_to_telegram_dm(pack_dir, "daily", today_str, len(deduped), slot_label=slot_label)
        yt_res = _maybe_render_and_upload_youtube(
            pack_dir, "daily", today_str, deduped, dry_run=False, slot_label=slot_label
        )
        if yt_res:
            _notify_yt_uploaded(yt_res, today_str, "daily", slot_label=slot_label)

        # Record all covered titles so subsequent slots never duplicate them
        seen_keys = list(state.get("seen_news_keys", []))
        seen_set = set(seen_keys)
        for it in deduped:
            k = _norm_key(it["title"])
            if k not in seen_set:
                seen_keys.append(k)
                seen_set.add(k)
        state["seen_news_keys"] = seen_keys
        state["last_daily_date"] = today_str
        state["last_daily_count"] = len(deduped)
        if not force:
            state.setdefault("completed_slots", []).append(slot_key)
        _save_yt_state(state)
    return 0


def run_daily_9am(state: dict[str, Any], force: bool = False, dry_run: bool = False) -> int:
    """Backward-compatible wrapper pointing to the new 6-slot IST scheduler."""
    return run_scheduled_slot(state, force=force, dry_run=dry_run)


def run_instant_batch(batch_path: Path, dry_run: bool = False) -> int:
    if not batch_path.exists():
        print("[INFO] No latest_batch.json found — skipping instant YouTube pack.")
        return 0
    try:
        items = json.loads(batch_path.read_text(encoding="utf-8"))
    except Exception:
        return 0
    if not items:
        return 0

    now_ist = datetime.now(IST)
    label_date = now_ist.strftime("%Y-%m-%d")
    pack_dir = build_pack_files("instant", label_date, items)
    print(f"[INFO] Built Instant Update YouTube pack: {pack_dir} ({len(items)} item(s))")
    if not dry_run:
        send_pack_to_telegram_dm(pack_dir, "instant", label_date, len(items))
        yt_res = _maybe_render_and_upload_youtube(pack_dir, "instant", label_date, items, dry_run=False)
        if yt_res:
            _notify_yt_uploaded(yt_res, label_date, "instant")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--daily-auto",
        action="store_true",
        help="Run scheduled IST video slot (8 AM, 11 AM, 1 PM, 4 PM, 5 PM, 8 PM) if new updates exist",
    )
    ap.add_argument(
        "--daily-force",
        action="store_true",
        help="Force check & build a video pack now for any unseen updates from yesterday/today",
    )
    ap.add_argument("--instant-batch", type=str, default="", help="Manual path to output/latest_batch.json for instant video pack")
    ap.add_argument("--dry-run", action="store_true", help="Build files locally without sending Telegram DM or updating state")
    args = ap.parse_args()

    state = _load_yt_state()
    if args.daily_force:
        run_scheduled_slot(state, force=True, dry_run=args.dry_run)
    elif args.daily_auto:
        run_scheduled_slot(state, force=False, dry_run=args.dry_run)

    if args.instant_batch:
        run_instant_batch(Path(args.instant_batch), dry_run=args.dry_run)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
