"""Render razor-sharp 1280x720 (16:9) Troll Calicut University YouTube thumbnails.

Supports two families:
1) Daily News broadcast styles (`navy`, `card`) — multi-bullet board on sunny
   University of Calicut gate + students reading newspaper.
2) 5 bold single-update hero styles (matching the channel's 5 high-CTR reference
   designs, 100% free via HTML/CSS + Playwright/Chromium with zero AI spelling typos):
   - `news_paper`: Navy header, torn paper card, crimson brush, calendar badge, laptop mock
   - `blue_calendar`: Sky-blue campus gradient, navy/yellow hero box, red-top calendar, check pill
   - `student_breaking`: Cheering Kerala student, BREAKING NEWS ribbon, slanted crimson hero
   - `green_orange_campus`: Happy student group with laptop, green+orange brush, calendar, checklist pill
   - `glow_mobile_student`: Smiling student checking phone, crimson brush + 3D gold title, bell pill
"""

from __future__ import annotations

import base64
import hashlib
import html
import re
from pathlib import Path
from typing import Iterable

ROOT = Path(__file__).resolve().parent
BG_PATH = ROOT / "assets" / "yt_daily_bg.jpg"
CU_GATE_PATH = ROOT / "assets" / "cu_gate.png"
TCU_SEAL_PATH = ROOT / "assets" / "tcu_seal.png"
HERO_CHEER_PATH = ROOT / "assets" / "yt_hero_student_cheer.jpg"
HERO_GROUP_PATH = ROOT / "assets" / "yt_hero_group_laptop.jpg"
HERO_GIRL_PATH = ROOT / "assets" / "yt_hero_girl_phone.jpg"

HERO_STYLES: tuple[str, ...] = (
    "glow_mobile_student",
    "student_breaking",
    "news_paper",
    "blue_calendar",
    "green_orange_campus",
)

_DATA_URI_CACHE: dict[str, str] = {}

_FONTS_LINK = (
    '<link rel="preconnect" href="https://fonts.googleapis.com" />'
    '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />'
    '<link href="https://fonts.googleapis.com/css2?family=Baloo+Chettan+2:wght@700;800'
    '&family=Anek+Malayalam:wdth,wght@100..125,700..800'
    '&family=Noto+Sans+Malayalam:wght@700;800;900'
    '&family=Poppins:ital,wght@0,800;0,900;1,800;1,900&display=swap" rel="stylesheet" />'
)

_SEM_ENGLISH_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"ഒന്നാം\s*(?:സെമസ്റ്റർ|സെം)", "1ST SEMESTER"),
    (r"രണ്ടാം\s*(?:സെമസ്റ്റർ|സെം)", "2ND SEMESTER"),
    (r"മൂന്നാം\s*(?:സെമസ്റ്റർ|സെം)", "3RD SEMESTER"),
    (r"നാലാം\s*(?:സെമസ്റ്റർ|സെം)", "4TH SEMESTER"),
    (r"അഞ്ചാം\s*(?:സെമസ്റ്റർ|സെം)", "5TH SEMESTER"),
    (r"ആറാം\s*(?:സെമസ്റ്റർ|സെം)", "6TH SEMESTER"),
    (r"ഏഴാം\s*(?:സെമസ്റ്റർ|സെം)", "7TH SEMESTER"),
    (r"എട്ടാം\s*(?:സെമസ്റ്റർ|സെം)", "8TH SEMESTER"),
    (r"ഫസ്റ്റ്\s*(?:സെമസ്റ്റർ|സെം)", "1ST SEMESTER"),
    (r"സെക്കൻഡ്\s*(?:സെമസ്റ്റർ|സെം)", "2ND SEMESTER"),
    (r"തേർഡ്\s*(?:സെമസ്റ്റർ|സെം)", "3RD SEMESTER"),
    (r"ഫോർത്ത്\s*(?:സെമസ്റ്റർ|സെം)", "4TH SEMESTER"),
    (r"ഫിഫ്ത്ത്\s*(?:സെമസ്റ്റർ|സെം)", "5TH SEMESTER"),
    (r"സിക്സ്ത്ത്\s*(?:സെമസ്റ്റർ|സെം)", "6TH SEMESTER"),
    (r"\b(\d)(?:st|nd|rd|th)\s+sem(?:ester)?\b", r"\1 SEMESTER"),
)


def _format_thumb_terms(text: str) -> str:
    """Convert Malayalam semester ordinals to crisp, punchy English for thumbnails."""
    out = text or ""
    out = re.sub(r"\b1\s+SEMESTER\b", "1ST SEMESTER", out, flags=re.IGNORECASE)
    for pat, repl in _SEM_ENGLISH_PATTERNS:
        out = re.sub(pat, repl, out, flags=re.IGNORECASE)
    out = re.sub(r"\b1\s+SEMESTER\b", "1ST SEMESTER", out)
    out = re.sub(r"\b2\s+SEMESTER\b", "2ND SEMESTER", out)
    out = re.sub(r"\b3\s+SEMESTER\b", "3RD SEMESTER", out)
    out = re.sub(r"\b([4-8])\s+SEMESTER\b", r"\1TH SEMESTER", out)
    return out

_ML_MONTH_MAP = {
    "ജനുവരി": "JAN", "ഫെബ്രുവരി": "FEB", "മാർച്ച്": "MAR", "ഏപ്രിൽ": "APR",
    "മെയ്": "MAY", "ജൂൺ": "JUN", "ജൂലൈ": "JUL", "ഓഗസ്റ്റ്": "AUG",
    "സെപ്റ്റംബർ": "SEP", "ഒക്ടോബർ": "OCT", "നവംബർ": "NOV", "ഡിസംബർ": "DEC",
    "january": "JAN", "february": "FEB", "march": "MAR", "april": "APR",
    "may": "MAY", "june": "JUN", "july": "JUL", "august": "AUG",
    "september": "SEP", "october": "OCT", "november": "NOV", "december": "DEC",
    "jan": "JAN", "feb": "FEB", "mar": "MAR", "apr": "APR",
    "jun": "JUN", "jul": "JUL", "aug": "AUG", "sep": "SEP",
    "oct": "OCT", "nov": "NOV", "dec": "DEC",
}

_HERO_KEYWORDS: tuple[tuple[str, str], ...] = (
    ("റിസൾട്ട്", "RESULT UPDATE"),
    ("ഫലം", "RESULT UPDATE"),
    ("result", "RESULT UPDATE"),
    ("ടൈംടേബിൾ", "EXAM TIMETABLE"),
    ("timetable", "EXAM TIMETABLE"),
    ("time table", "EXAM TIMETABLE"),
    ("റിവാലുവേഷൻ", "REVALUATION"),
    ("revaluation", "REVALUATION"),
    ("ഹാൾടിക്കറ്റ്", "HALL TICKET"),
    ("hall ticket", "HALL TICKET"),
    ("നോട്ടിഫിക്കേഷൻ", "NOTIFICATION"),
    ("notification", "NOTIFICATION"),
    ("അറിയിപ്പ്", "IMPORTANT NOTICE"),
    ("പരീക്ഷ", "EXAM UPDATE"),
    ("exam", "EXAM UPDATE"),
    ("അലോട്ട്മെന്റ്", "ALLOTMENT"),
    ("അഡ്മിഷൻ", "ADMISSION UPDATE"),
)

_MEGAPHONE_SVG = """<svg viewBox="0 0 64 64" width="64" height="64" xmlns="http://www.w3.org/2000/svg">
  <g transform="rotate(-14 32 32)">
    <path d="M12 27 L42 13 L42 47 L12 37 Z" fill="#FFFFFF" stroke="#1E293B" stroke-width="2.5" stroke-linejoin="round"/>
    <path d="M42 13 L48 10 L48 50 L42 47 Z" fill="#DC1E24" stroke="#7F1D1D" stroke-width="2" stroke-linejoin="round"/>
    <path d="M7 26 L14 26 L14 38 L7 38 Z" rx="3" fill="#DC1E24" stroke="#7F1D1D" stroke-width="2"/>
    <path d="M16 37 L22 52 L15 54 L10 38 Z" fill="#B91C1C" stroke="#7F1D1D" stroke-width="2" stroke-linejoin="round"/>
    <line x1="53" y1="20" x2="60" y2="15" stroke="#FFE600" stroke-width="4" stroke-linecap="round"/>
    <line x1="54" y1="30" x2="62" y2="30" stroke="#FFE600" stroke-width="4" stroke-linecap="round"/>
    <line x1="53" y1="40" x2="60" y2="45" stroke="#FFE600" stroke-width="4" stroke-linecap="round"/>
  </g>
</svg>"""

_BELL_SVG = """<svg viewBox="0 0 24 24" width="28" height="28" fill="#FFFFFF" xmlns="http://www.w3.org/2000/svg">
  <path d="M12 2a2 2 0 0 0-2 2v.3A7 7 0 0 0 5 11v4.5L3.3 17.2a1 1 0 0 0 .7 1.8h16a1 1 0 0 0 .7-1.8L19 15.5V11a7 7 0 0 0-5-6.7V4a2 2 0 0 0-2-2zm-2 18a2 2 0 0 0 4 0h-4z"/>
</svg>"""

_CHECKLIST_SVG = """<svg viewBox="0 0 36 36" width="34" height="34" xmlns="http://www.w3.org/2000/svg">
  <rect x="4" y="4" width="28" height="28" rx="6" fill="#FFFFFF" stroke="#06214D" stroke-width="2.5"/>
  <path d="M9 12l2.5 2.5L16 10" fill="none" stroke="#16A34A" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>
  <line x1="19" y1="12.5" x2="27" y2="12.5" stroke="#0F172A" stroke-width="2.4" stroke-linecap="round"/>
  <path d="M9 20l2.5 2.5L16 18" fill="none" stroke="#16A34A" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>
  <line x1="19" y1="20.5" x2="27" y2="20.5" stroke="#0F172A" stroke-width="2.4" stroke-linecap="round"/>
  <path d="M9 27l2 2 3.5-3.5" fill="none" stroke="#16A34A" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"/>
  <line x1="19" y1="27.5" x2="25" y2="27.5" stroke="#0F172A" stroke-width="2.2" stroke-linecap="round"/>
</svg>"""


def _file_data_uri(path: Path, mime: str) -> str:
    key = str(path)
    if key in _DATA_URI_CACHE:
        return _DATA_URI_CACHE[key]
    raw = path.read_bytes()
    uri = f"data:{mime};base64," + base64.b64encode(raw).decode("ascii")
    _DATA_URI_CACHE[key] = uri
    return uri


def _bg_data_uri() -> str:
    return _file_data_uri(BG_PATH, "image/jpeg")


def _seal_uri() -> str:
    return _file_data_uri(TCU_SEAL_PATH, "image/png")


def _gate_uri() -> str:
    return _file_data_uri(CU_GATE_PATH, "image/png")


def _short_bullet(text: str, max_len: int = 62) -> str:
    cleaned = re.sub(r"\s+", " ", (text or "")).strip()
    if len(cleaned) <= max_len:
        return cleaned
    return cleaned[: max_len - 1].rsplit(" ", 1)[0].strip(" ,:-") + "…"


def _trim_words(text: str, max_chars: int) -> str:
    cleaned = re.sub(r"[*🚨📢🤔📌🔔➡️✅]+", " ", text or "")
    cleaned = re.sub(r"https?://\S+", "", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .,:;-–—")
    if len(cleaned) <= max_chars:
        return cleaned
    return cleaned[: max_chars - 1].rsplit(" ", 1)[0].strip(" .,:;-–—") + "…"


def pick_hero_style(seed_text: str) -> str:
    """Deterministically rotate across the 5 bold non-Daily-News thumbnail styles."""
    digest = hashlib.sha1((seed_text or "tcu").encode("utf-8")).digest()
    return HERO_STYLES[digest[0] % len(HERO_STYLES)]


def _extract_calendar_badge(text: str, date_badge: str) -> tuple[str, str]:
    low = (text or "").lower()
    # Range like "ജനുവരി 4 മുതൽ 15 വരെ" or "January 4 to 15"
    for name, abbr in _ML_MONTH_MAP.items():
        if name in low:
            m_rng = re.search(rf"{re.escape(name)}\s+(\d{{1,2}})\s*(?:മുതൽ|to|-|–)\s*(\d{{1,2}})", low)
            if m_rng:
                return abbr, f"{m_rng.group(1)}–{m_rng.group(2)}"
            m_single = re.search(rf"{re.escape(name)}\s+(\d{{1,2}})", low)
            if m_single:
                return abbr, m_single.group(1)
    # Fallback to date_badge e.g. "02 JAN 2027"
    m_db = re.search(r"(\d{1,2})\s+([A-Za-z]{3})", date_badge or "")
    if m_db:
        return m_db.group(2).upper(), m_db.group(1)
    return "NEW", "UPDATE"


def _split_real_sentences(text: str) -> list[str]:
    """Split on newlines or .!? followed by whitespace, never inside initials like എസ്.എഫ്.ഐ."""
    raw_parts = re.split(r"(?:\n+|(?<=[.!?])\s+)", text or "")
    # Merge pieces where previous piece ends with a short dotted initial (e.g. എസ്.എഫ്.)
    out: list[str] = []
    for p in raw_parts:
        clean = p.strip(" \t\r\n,:;-–—")
        if not clean:
            continue
        if out and len(clean) <= 10 and re.search(r"[.!?]$", out[-1]) and len(out[-1].split()[-1]) <= 6:
            out[-1] = f"{out[-1]} {clean}"
        else:
            out.append(clean.rstrip("."))
    return [x.strip(" .,:;-–—") for x in out if x.strip(" .,:;-–—")]


def _extract_hero_parts(raw_lines: list[str], sub_label: str, date_badge: str) -> dict[str, str]:
    cleaned_lines = []
    for x in raw_lines:
        if not x or not x.strip():
            continue
        s = re.sub(r"[*🚨📢🤔📌🔔➡️✅]+", " ", x)
        s = re.sub(r"https?://\S+", "", s)
        s = re.sub(r"[ \t]+", " ", s).strip()
        if s:
            cleaned_lines.append(s)
    full_multiline = "\n".join(cleaned_lines)
    full = re.sub(r"\s+", " ", full_multiline).strip()

    # Preserve newlines when splitting so title line stays intact on news posts
    clauses = _split_real_sentences(full_multiline)
    primary = clauses[0] if clauses else "കാലിക്കറ്റ് യൂണിവേഴ്സിറ്റി പുതിയ അപ്ഡേറ്റ്"
    secondary = clauses[1] if len(clauses) > 1 else ""
    tertiary = clauses[2] if len(clauses) > 2 else ""

    # Include campus/election keywords locally without disturbing global tuple order
    extra_keywords = (
        ("യൂണിയൻ തിരഞ്ഞെടുപ്പ്", "CAMPUS ELECTION"),
        ("തിരഞ്ഞെടുപ്പ്", "ELECTION UPDATE"),
        ("യൂണിയൻ", "CAMPUS NEWS"),
    )
    kicker = sub_label.upper().strip() or "LATEST UPDATE"
    hero_word = ""
    line1 = ""
    for kw, kick in (*_HERO_KEYWORDS, *extra_keywords):
        idx = primary.lower().find(kw.lower())
        if idx != -1:
            kicker = kick
            before = primary[:idx].strip(" .,:;-")
            match_word = primary[idx : idx + len(kw)].strip()
            after = primary[idx + len(kw) :].strip(" .,:;-")
            if before:
                line1 = _trim_words(before, 28)
                hero_word = _trim_words(match_word, 16)
                if after and len(after) >= 12:
                    secondary = after
                elif after and not secondary:
                    secondary = after
            else:
                # Keyword is at start of headline — put remainder cleanly as highlight/line2
                line1 = _trim_words(match_word, 26)
                if after:
                    if not secondary:
                        secondary = after
                    hero_word = _trim_words(after.split()[-1], 16)
                    if len(after.split()) <= 3:
                        hero_word = _trim_words(after, 18)
                else:
                    hero_word = "അപ്ഡേറ്റ്"
            break

    if not hero_word:
        words = primary.split()
        if len(words) >= 3:
            split = max(1, len(words) - 1)
            line1 = _trim_words(" ".join(words[:split]), 28)
            hero_word = _trim_words(words[-1], 16)
        elif len(words) == 2:
            line1 = _trim_words(words[0], 20)
            hero_word = _trim_words(words[1], 16)
        else:
            line1 = "കാലിക്കറ്റ് യൂണിവേഴ്സിറ്റി"
            hero_word = _trim_words(primary or "അപ്ഡേറ്റ്", 16)

    # Extra guard: never allow a tiny dotted fragment as the main hero word
    if len(hero_word.strip(".")) <= 2:
        hero_word = "അപ്ഡേറ്റ്"

    highlight = _trim_words(secondary, 44) if secondary else ""
    if not highlight:
        m_dt = re.search(
            r"((?:ജനുവരി|ഫെബ്രുവരി|മാർച്ച്|ഏപ്രിൽ|മെയ്|ജൂൺ|ജൂലൈ|ഓഗസ്റ്റ്|സെപ്റ്റംബർ|ഒക്ടോബർ|നവംബർ|ഡിസംബർ)\s+\d{1,2}[^.,!?]{0,22})",
            full,
        )
        if m_dt:
            highlight = _trim_words(m_dt.group(1), 42)
        elif date_badge:
            highlight = f"{date_badge} • പ്രധാന അപ്ഡേറ്റ്"
        else:
            highlight = "പുതിയ പ്രധാന അപ്ഡേറ്റ്"

    if "സപ്ലി" in full or "ഇംപ്രൂവ്" in full or "റെഗുലർ" in full:
        footer = "റെഗുലർ • സപ്ലിമെന്ററി • ഇംപ്രൂവ്മെന്റ്"
    elif "3-വർഷ" in full or "4-വർഷ" in full or "fyugp" in full.lower():
        footer = "3-വർഷ • 4-വർഷ പ്രോഗ്രാമുകൾ"
    elif "തിരഞ്ഞെടുപ്പ്" in full or "വോട്ടെണ്ണൽ" in full or "വോട്ടെടുപ്പ്" in full:
        m_poll = re.search(r"((?:ജനുവരി|ഫെബ്രുവരി|മാർച്ച്|ഏപ്രിൽ|മെയ്|ജൂൺ|ജൂലൈ|ഓഗസ്റ്റ്|സെപ്റ്റംബർ|ഒക്ടോബർ|നവംബർ|ഡിസംബർ)\s+\d{1,2}-ന്)", full)
        footer = f"{m_poll.group(1)} വോട്ടെടുപ്പ് • കൂടുതൽ വിവരങ്ങൾ ഉടൻ" if m_poll else "കാലിക്കറ്റ് യൂണിവേഴ്സിറ്റി ക്യാമ്പസ് വാർത്ത"
    elif tertiary:
        footer = _trim_words(tertiary, 50)
    elif "ഘട്ടം ഘട്ട" in full:
        footer = "ഘട്ടം ഘട്ടമായി പ്രസിദ്ധീകരിക്കും"
    else:
        footer = "കൂടുതൽ വിവരങ്ങൾ ഉടൻ അറിയാൻ ഫോളോ ചെയ്യൂ"

    line1 = _format_thumb_terms(line1)
    hero_word = _format_thumb_terms(hero_word)
    cal_month, cal_day = _extract_calendar_badge(full, date_badge)
    return {
        "line1": line1,
        "hero": hero_word,
        "highlight": highlight,
        "footer": footer,
        "kicker": kicker,
        "cal_month": cal_month,
        "cal_day": cal_day,
    }


def _header_brand_html(dark_bg: bool = True) -> str:
    seal = _seal_uri()
    txt_col = "#FFFFFF" if dark_bg else "#06214D"
    div_col = "rgba(255,255,255,0.65)" if dark_bg else "rgba(6,33,77,0.45)"
    ul_col = "#FFE600" if dark_bg else "#EAB308"
    return f"""
    <div style="display:flex;align-items:center;gap:14px;">
      <img src="{seal}" style="width:76px;height:76px;border-radius:50%;background:#FFFFFF;padding:2px;box-shadow:0 4px 16px rgba(0,0,0,0.35);object-fit:cover;"/>
      <div style="width:3px;height:62px;background:{div_col};border-radius:2px;"></div>
      <div style="display:flex;flex-direction:column;">
        <div style="font-family:'Poppins',sans-serif;font-weight:900;font-size:27px;line-height:1.02;color:{txt_col};letter-spacing:0.4px;text-shadow:{'0 3px 10px rgba(0,0,0,0.5)' if dark_bg else 'none'};">CALICUT<br/>UNIVERSITY</div>
        <div style="height:4px;width:136px;background:{ul_col};border-radius:99px;margin-top:4px;transform:rotate(-1.2deg);"></div>
      </div>
    </div>"""


def _build_hero_html(style: str, parts: dict[str, str], top_label: str) -> str:
    line1 = html.escape(parts["line1"])
    hero = html.escape(parts["hero"])
    highlight = html.escape(parts["highlight"])
    footer = html.escape(parts["footer"])
    kicker = html.escape(parts["kicker"])
    cal_m = html.escape(parts["cal_month"])
    cal_d = html.escape(parts["cal_day"])
    l1_size = 64 if len(parts["line1"]) <= 14 else 56 if len(parts["line1"]) <= 20 else 48 if len(parts["line1"]) <= 26 else 42
    hero_size = 128 if len(parts["hero"]) <= 9 else 104 if len(parts["hero"]) <= 14 else 82

    # 1) glow_mobile_student — cinematic dark navy + smiling girl checking phone + 3D gold hero word
    if style == "glow_mobile_student":
        bg = _file_data_uri(HERO_GIRL_PATH, "image/jpeg")
        return f"""<!doctype html><html lang="ml"><head><meta charset="utf-8"/>{_FONTS_LINK}
<style>
  * {{ box-sizing:border-box; margin:0; padding:0; }}
  html,body {{ width:1280px; height:720px; overflow:hidden; background:#030b1a; }}
  .canvas {{ position:relative; width:1280px; height:720px; background:url("{bg}") center/cover no-repeat; }}
  .glow {{ position:absolute; left:110px; top:275px; width:520px; height:90px; background:radial-gradient(ellipse, rgba(255,214,0,0.48) 0%, rgba(255,140,0,0) 70%); filter:blur(10px); }}
  .brand {{ position:absolute; left:34px; top:24px; z-index:5; }}
  .kicker {{ position:absolute; left:38px; top:128px; z-index:5; background:linear-gradient(90deg,#B91C1C,#E11D48); color:#FFF; font-family:'Poppins',sans-serif; font-weight:900; font-size:21px; letter-spacing:1px; padding:5px 18px; border-radius:6px; transform:skewX(-10deg) rotate(-1.5deg); box-shadow:0 6px 18px rgba(0,0,0,0.45); }}
  .stack {{ position:absolute; left:34px; top:176px; width:775px; z-index:5; }}
  .line1 {{ display:inline-block; background:linear-gradient(95deg,#990000 0%,#DC141C 60%,#990000 100%); color:#FFF; font-family:'Poppins','Baloo Chettan 2','Noto Sans Malayalam',sans-serif; font-weight:900; font-size:{l1_size}px; line-height:1.18; padding:12px 34px 16px; border-radius:14px; transform:rotate(-1.8deg) skewX(-6deg); box-shadow:0 12px 28px rgba(0,0,0,0.55); border:2px solid rgba(255,255,255,0.18); text-shadow:0 4px 12px rgba(0,0,0,0.5); }}
  .hero-wrap {{ position:relative; display:flex; align-items:center; gap:10px; margin-top:4px; margin-left:6px; }}
  .hero {{ font-family:'Poppins','Baloo Chettan 2','Noto Sans Malayalam',sans-serif; font-weight:900; font-size:{hero_size}px; line-height:1.12;
    background:linear-gradient(180deg,#FFF8A6 0%,#FFD600 45%,#FF9900 100%); -webkit-background-clip:text; -webkit-text-fill-color:transparent;
    filter:drop-shadow(0 6px 0 #5C1900) drop-shadow(0 12px 22px rgba(0,0,0,0.75)); transform:rotate(-1.5deg); padding-right:10px; }}
  .sub-strip {{ margin-top:14px; display:flex; align-items:center; gap:16px; background:linear-gradient(95deg,#FFE600 0%,#FFD000 92%,#FFB700 100%); padding:14px 26px 14px 18px; border-radius:14px; max-width:740px; transform:rotate(-1deg); box-shadow:0 14px 30px rgba(0,0,0,0.55); }}
  .cal {{ width:86px; min-width:86px; background:#FFF; border-radius:12px; overflow:hidden; box-shadow:0 6px 14px rgba(0,0,0,0.3); text-align:center; border:3px solid #1E293B; }}
  .cal-h {{ background:#DC1E24; color:#FFF; font-family:'Poppins',sans-serif; font-weight:800; font-size:16px; padding:3px 0; }}
  .cal-b {{ color:#0F172A; font-family:'Poppins',sans-serif; font-weight:900; font-size:28px; padding:6px 0; line-height:1.05; }}
  .hl-txt {{ font-family:'Poppins','Baloo Chettan 2','Noto Sans Malayalam',sans-serif; font-weight:900; font-size:38px; line-height:1.2; color:#7A0000; }}
  .foot {{ position:absolute; left:34px; bottom:28px; z-index:5; display:flex; align-items:center; gap:14px; background:linear-gradient(90deg,rgba(12,12,18,0.94),rgba(50,6,12,0.94)); border:3.5px solid #DC1E24; border-radius:999px; padding:8px 30px 8px 10px; box-shadow:0 10px 26px rgba(0,0,0,0.6),0 0 22px rgba(220,30,36,0.45); max-width:760px; }}
  .bell {{ width:50px; height:50px; min-width:50px; border-radius:50%; background:linear-gradient(135deg,#EF4444,#B91C1C); display:flex; align-items:center; justify-content:center; box-shadow:0 4px 12px rgba(220,30,36,0.6); }}
  .foot-t {{ color:#FFF; font-family:'Poppins','Baloo Chettan 2','Noto Sans Malayalam',sans-serif; font-weight:800; font-size:29px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
</style></head><body><div class="canvas">
  <div class="glow"></div>
  <div class="brand">{_header_brand_html(dark_bg=True)}</div>
  <div class="kicker">{kicker}</div>
  <div class="stack">
    <div class="line1">{line1}</div>
    <div class="hero-wrap"><div class="hero">{hero}</div><div style="margin-top:-18px;">{_MEGAPHONE_SVG}</div></div>
    <div class="sub-strip">
      <div class="cal"><div class="cal-h">{cal_m}</div><div class="cal-b">{cal_d}</div></div>
      <div class="hl-txt">{highlight}</div>
    </div>
  </div>
  <div class="foot"><div class="bell">{_BELL_SVG}</div><div class="foot-t">{footer}</div></div>
</div></body></html>"""

    # 2) student_breaking — cheering student left + slanted crimson block + yellow brush
    if style == "student_breaking":
        bg = _file_data_uri(HERO_CHEER_PATH, "image/jpeg")
        return f"""<!doctype html><html lang="ml"><head><meta charset="utf-8"/>{_FONTS_LINK}
<style>
  * {{ box-sizing:border-box; margin:0; padding:0; }}
  html,body {{ width:1280px; height:720px; overflow:hidden; background:#140308; }}
  .canvas {{ position:relative; width:1280px; height:720px; background:url("{bg}") center/cover no-repeat; }}
  .brand {{ position:absolute; left:30px; top:22px; z-index:5; }}
  .mega {{ position:absolute; left:446px; top:28px; z-index:6; transform:rotate(-8deg); }}
  .ribbon {{ position:absolute; left:520px; top:42px; z-index:5; background:linear-gradient(90deg,#B91C1C,#E11D48); border:3px solid #FFE600; color:#FFE600; font-family:'Poppins',sans-serif; font-weight:900; font-style:italic; font-size:32px; padding:4px 26px; transform:skewX(-12deg) rotate(-2deg); box-shadow:0 10px 24px rgba(0,0,0,0.5); letter-spacing:1px; }}
  .hero-block {{ position:absolute; left:355px; top:122px; width:885px; z-index:4; background:linear-gradient(125deg,rgba(155,10,16,0.96) 0%,rgba(90,4,10,0.95) 100%); border:3px solid rgba(255,230,0,0.65); border-radius:22px; padding:20px 30px 28px; transform:skewX(-5deg) rotate(-1deg); box-shadow:0 20px 46px rgba(0,0,0,0.65); text-align:center; }}
  .line1 {{ font-family:'Poppins','Baloo Chettan 2','Noto Sans Malayalam',sans-serif; font-weight:900; font-size:{l1_size + 4}px; line-height:1.18; color:#FFFFFF; text-shadow:0 5px 12px rgba(0,0,0,0.55); transform:skewX(5deg); }}
  .hero-pill {{ display:inline-block; margin-top:10px; background:linear-gradient(90deg,#FFF000,#FFD000); border-radius:16px; padding:6px 46px 10px; transform:skewX(5deg) rotate(-1deg); box-shadow:0 10px 24px rgba(0,0,0,0.45); }}
  .hero {{ font-family:'Poppins','Baloo Chettan 2','Noto Sans Malayalam',sans-serif; font-weight:900; font-size:{hero_size - 8}px; line-height:1.12; color:#111827; }}
  .sub-row {{ position:absolute; left:372px; top:438px; width:855px; z-index:5; display:flex; align-items:center; gap:18px; background:linear-gradient(90deg,#FFF000,#FFD600); border:4px solid #FFFFFF; border-radius:16px; padding:12px 24px; box-shadow:0 14px 32px rgba(0,0,0,0.55); }}
  .cal {{ width:88px; min-width:88px; background:#FFF; border-radius:12px; overflow:hidden; text-align:center; border:3px solid #1E293B; }}
  .cal-h {{ background:#DC1E24; color:#FFF; font-family:'Poppins',sans-serif; font-weight:800; font-size:16px; padding:3px 0; }}
  .cal-b {{ color:#0F172A; font-family:'Poppins',sans-serif; font-weight:900; font-size:28px; padding:6px 0; }}
  .hl-txt {{ font-family:'Poppins','Baloo Chettan 2','Noto Sans Malayalam',sans-serif; font-weight:900; font-size:40px; line-height:1.18; color:#7F1D1D; }}
  .foot {{ position:absolute; left:355px; right:36px; bottom:26px; z-index:5; display:flex; align-items:center; justify-content:center; gap:14px; background:rgba(6,22,52,0.95); border:3.5px solid #FFE600; border-radius:999px; padding:10px 28px; box-shadow:0 10px 28px rgba(0,0,0,0.6); }}
  .foot-t {{ color:#FFFFFF; font-family:'Poppins','Baloo Chettan 2','Noto Sans Malayalam',sans-serif; font-weight:800; font-size:30px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
</style></head><body><div class="canvas">
  <div class="brand">{_header_brand_html(dark_bg=True)}</div>
  <div class="mega">{_MEGAPHONE_SVG}</div>
  <div class="ribbon">BREAKING NEWS</div>
  <div class="hero-block">
    <div class="line1">{line1}</div>
    <div class="hero-pill"><div class="hero">{hero}</div></div>
  </div>
  <div class="sub-row">
    <div class="cal"><div class="cal-h">{cal_m}</div><div class="cal-b">{cal_d}</div></div>
    <div class="hl-txt">{highlight}</div>
  </div>
  <div class="foot">{_CHECKLIST_SVG}<div class="foot-t">{footer}</div></div>
</div></body></html>"""

    # 3) news_paper — navy header + torn cream center card + crimson brush + UoC gate
    if style == "news_paper":
        gate = _gate_uri()
        return f"""<!doctype html><html lang="ml"><head><meta charset="utf-8"/>{_FONTS_LINK}
<style>
  * {{ box-sizing:border-box; margin:0; padding:0; }}
  html,body {{ width:1280px; height:720px; overflow:hidden; background:#06214D; }}
  .canvas {{ position:relative; width:1280px; height:720px; background:url("{gate}") center/cover no-repeat; }}
  .tint {{ position:absolute; inset:0; background:linear-gradient(180deg,rgba(6,33,77,0.88) 0%,rgba(6,33,77,0.22) 22%,rgba(255,255,255,0.10) 65%,rgba(6,33,77,0.72) 100%); }}
  .top-bar {{ position:absolute; left:0; right:0; top:0; height:128px; z-index:4; background:linear-gradient(90deg,#06214D 0%,#0B357A 58%,#16213E 100%); display:flex; align-items:center; justify-content:space-between; padding:0 30px; box-shadow:0 8px 24px rgba(0,0,0,0.45); }}
  .news-strip {{ background:#EFECE1; color:#1E293B; padding:10px 28px; transform:rotate(-2deg); border-radius:4px; box-shadow:0 6px 16px rgba(0,0,0,0.35); border:1px solid #D6D0BE; }}
  .news-t {{ font-family:'Georgia',serif; font-weight:900; font-size:34px; letter-spacing:0.3px; color:#111827; line-height:1.05; }}
  .news-s {{ font-family:'Poppins',sans-serif; font-weight:700; font-size:12px; letter-spacing:1.8px; color:#334155; text-align:center; }}
  .kicker-wrap {{ display:flex; align-items:center; gap:8px; }}
  .kicker {{ background:linear-gradient(90deg,#B91C1C,#DC1E24); color:#FFF; font-family:'Poppins',sans-serif; font-weight:900; font-style:italic; font-size:28px; line-height:1.05; padding:10px 24px; border-radius:8px; transform:rotate(-2deg) skewX(-8deg); border:2px solid #FFE600; box-shadow:0 6px 18px rgba(0,0,0,0.4); text-align:center; }}
  .paper-card {{ position:absolute; left:86px; right:86px; top:146px; height:294px; z-index:5; background:linear-gradient(180deg,#F7F3E6 0%,#EDE6D3 100%); border-radius:20px; border:5px solid #FFFFFF; box-shadow:0 18px 42px rgba(0,0,0,0.48); display:flex; flex-direction:column; align-items:center; justify-content:center; padding:14px 36px; transform:rotate(-0.8deg); }}
  .line1 {{ font-family:'Poppins','Baloo Chettan 2','Noto Sans Malayalam',sans-serif; font-weight:900; font-size:{l1_size + 10}px; line-height:1.18; color:#09152B; text-align:center; }}
  .hero-brush {{ margin-top:8px; background:linear-gradient(95deg,#990000 0%,#D9141C 52%,#8A0000 100%); padding:6px 66px 12px; border-radius:16px 42px 16px 42px; transform:rotate(-1deg); box-shadow:0 10px 24px rgba(138,0,0,0.45); }}
  .hero {{ font-family:'Poppins','Baloo Chettan 2','Noto Sans Malayalam',sans-serif; font-weight:900; font-size:{hero_size - 8}px; line-height:1.12; color:#FFFFFF; text-shadow:0 4px 10px rgba(0,0,0,0.4); }}
  .ul-yellow {{ width:320px; height:7px; background:#FFE600; border-radius:99px; margin-top:-6px; transform:rotate(-1deg); }}
  .sub-band {{ position:absolute; left:46px; right:46px; top:458px; height:142px; z-index:5; display:flex; align-items:center; gap:24px; background:linear-gradient(90deg,#FFF000 0%,#FFD600 100%); border:5px solid #FFFFFF; border-radius:20px; padding:14px 28px; box-shadow:0 16px 36px rgba(0,0,0,0.45); }}
  .cal {{ width:126px; min-width:126px; background:#FFF; border-radius:14px; overflow:hidden; text-align:center; border:4px solid #0F172A; transform:rotate(-4deg); box-shadow:0 8px 18px rgba(0,0,0,0.3); }}
  .cal-h {{ background:#DC1E24; color:#FFF; font-family:'Poppins',sans-serif; font-weight:900; font-size:20px; padding:4px 0; }}
  .cal-b {{ color:#0F172A; font-family:'Poppins',sans-serif; font-weight:900; font-size:38px; padding:8px 0; line-height:1.0; }}
  .hl-txt {{ font-family:'Poppins','Baloo Chettan 2','Noto Sans Malayalam',sans-serif; font-weight:900; font-size:44px; line-height:1.18; color:#8A0000; }}
  .foot {{ position:absolute; left:120px; right:120px; bottom:20px; z-index:6; display:flex; align-items:center; justify-content:center; gap:14px; background:linear-gradient(90deg,#06214D,#0C3B87,#06214D); border:4px solid #FFE600; border-radius:999px; padding:10px 30px; box-shadow:0 10px 26px rgba(0,0,0,0.55); }}
  .foot-t {{ color:#FFFFFF; font-family:'Poppins','Baloo Chettan 2','Noto Sans Malayalam',sans-serif; font-weight:800; font-size:30px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
</style></head><body><div class="canvas">
  <div class="tint"></div>
  <div class="top-bar">
    {_header_brand_html(dark_bg=True)}
    <div class="news-strip"><div class="news-t">University News</div><div class="news-s">CALICUT UNIVERSITY UPDATES</div></div>
    <div class="kicker-wrap">{_MEGAPHONE_SVG}<div class="kicker">{kicker}</div></div>
  </div>
  <div class="paper-card">
    <div class="line1">{line1}</div>
    <div class="hero-brush"><div class="hero">{hero}</div></div>
    <div class="ul-yellow"></div>
  </div>
  <div class="sub-band">
    <div class="cal"><div class="cal-h">{cal_m}</div><div class="cal-b">{cal_d}</div></div>
    <div class="hl-txt">{highlight}</div>
  </div>
  <div class="foot">{_CHECKLIST_SVG}<div class="foot-t">{footer}</div></div>
</div></body></html>"""

    # 4) blue_calendar — clean sky-blue + UoC gate + navy top box + tilted yellow crimson hero
    if style == "blue_calendar":
        gate = _gate_uri()
        return f"""<!doctype html><html lang="ml"><head><meta charset="utf-8"/>{_FONTS_LINK}
<style>
  * {{ box-sizing:border-box; margin:0; padding:0; }}
  html,body {{ width:1280px; height:720px; overflow:hidden; background:#DBEAFE; }}
  .canvas {{ position:relative; width:1280px; height:720px; background:url("{gate}") 260px center/cover no-repeat; }}
  .grad {{ position:absolute; inset:0; background:linear-gradient(100deg,rgba(240,248,255,0.98) 0%,rgba(219,239,255,0.96) 44%,rgba(191,226,255,0.40) 74%,rgba(59,130,246,0.22) 100%); }}
  .brand {{ position:absolute; left:32px; top:24px; z-index:5; }}
  .hero-left {{ position:absolute; left:30px; top:146px; width:820px; z-index:5; }}
  .navy-box {{ display:inline-block; background:linear-gradient(95deg,#06214D 0%,#0E3A85 100%); color:#FFFFFF; font-family:'Poppins','Baloo Chettan 2','Noto Sans Malayalam',sans-serif; font-weight:900; font-size:{l1_size + 6}px; line-height:1.18; padding:16px 34px 20px; border-radius:20px; border:4px solid #FFFFFF; box-shadow:0 14px 30px rgba(6,33,77,0.35); }}
  .yellow-row {{ display:flex; align-items:center; gap:12px; margin-top:-8px; margin-left:6px; }}
  .yellow-box {{ background:linear-gradient(95deg,#FFF000,#FFD000); border:4px solid #FFFFFF; border-radius:16px; padding:6px 46px 12px; transform:rotate(-2.2deg) skewX(-6deg); box-shadow:0 14px 28px rgba(0,0,0,0.26); }}
  .hero {{ font-family:'Poppins','Baloo Chettan 2','Noto Sans Malayalam',sans-serif; font-weight:900; font-size:{hero_size - 6}px; line-height:1.1; color:#9B0000; }}
  .cal-card {{ position:absolute; right:36px; top:198px; width:292px; z-index:6; background:#FFFFFF; border-radius:22px; border:5px solid #FFFFFF; overflow:hidden; box-shadow:0 20px 44px rgba(6,33,77,0.35); transform:rotate(3deg); text-align:center; }}
  .cal-h {{ background:linear-gradient(90deg,#B91C1C,#E11D48); color:#FFFFFF; font-family:'Poppins',sans-serif; font-weight:900; font-size:34px; padding:12px 0; letter-spacing:1.2px; }}
  .cal-b {{ padding:22px 10px 26px; color:#06214D; font-family:'Poppins',sans-serif; font-weight:900; font-size:78px; line-height:1.0; }}
  .cal-f {{ background:#FEF08A; color:#991B1B; font-family:'Poppins',sans-serif; font-weight:800; font-size:20px; padding:8px 10px; }}
  .red-pill {{ position:absolute; left:30px; top:486px; max-width:910px; z-index:6; background:linear-gradient(90deg,#8B0000,#D9141C,#8B0000); border:4px solid #FFFFFF; border-radius:999px; padding:14px 36px; box-shadow:0 14px 28px rgba(139,0,0,0.38); }}
  .red-pill-t {{ color:#FFFFFF; font-family:'Poppins','Baloo Chettan 2','Noto Sans Malayalam',sans-serif; font-weight:900; font-size:40px; line-height:1.18; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
  .white-pill {{ position:absolute; left:30px; bottom:24px; max-width:980px; z-index:6; display:flex; align-items:center; gap:14px; background:#FFFFFF; border:4px solid #0284C7; border-radius:999px; padding:10px 30px 10px 14px; box-shadow:0 12px 26px rgba(6,33,77,0.22); }}
  .chk {{ width:44px; height:44px; min-width:44px; border-radius:50%; background:#16A34A; color:#FFF; font-weight:900; font-size:28px; display:flex; align-items:center; justify-content:center; }}
  .foot-t {{ color:#06214D; font-family:'Poppins','Baloo Chettan 2','Noto Sans Malayalam',sans-serif; font-weight:900; font-size:30px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
</style></head><body><div class="canvas">
  <div class="grad"></div>
  <div class="brand">{_header_brand_html(dark_bg=False)}</div>
  <div class="hero-left">
    <div class="navy-box">{line1}</div>
    <div class="yellow-row">{_MEGAPHONE_SVG}<div class="yellow-box"><div class="hero">{hero}</div></div></div>
  </div>
  <div class="cal-card">
    <div class="cal-h">{cal_m}</div>
    <div class="cal-b">{cal_d}</div>
    <div class="cal-f">{kicker}</div>
  </div>
  <div class="red-pill"><div class="red-pill-t">{highlight}</div></div>
  <div class="white-pill"><div class="chk">✓</div><div class="foot-t">{footer}</div></div>
</div></body></html>"""

    # 5) green_orange_campus — vibrant white/green/orange + 3 happy Kerala students with laptop
    bg = _file_data_uri(HERO_GROUP_PATH, "image/jpeg")
    return f"""<!doctype html><html lang="ml"><head><meta charset="utf-8"/>{_FONTS_LINK}
<style>
  * {{ box-sizing:border-box; margin:0; padding:0; }}
  html,body {{ width:1280px; height:720px; overflow:hidden; background:#FFFFFF; }}
  .canvas {{ position:relative; width:1280px; height:720px; background:url("{bg}") center/cover no-repeat; }}
  .green-stripe {{ position:absolute; left:620px; right:-50px; bottom:-50px; height:180px; background:linear-gradient(115deg,#15803D 0%,#EA580C 100%); opacity:0.94; transform:rotate(-2.5deg); border-radius:40px 0 0 0; z-index:1; }}
  .brand {{ position:absolute; left:30px; top:22px; z-index:5; }}
  .yt-pill {{ position:absolute; right:28px; top:24px; z-index:5; display:flex; align-items:center; gap:10px; background:rgba(15,23,42,0.88); color:#FFFFFF; padding:8px 18px; border-radius:14px; font-family:'Poppins',sans-serif; font-weight:800; font-size:16px; line-height:1.1; box-shadow:0 8px 20px rgba(0,0,0,0.3); }}
  .yt-dot {{ width:38px; height:26px; background:#FF0000; border-radius:7px; display:flex; align-items:center; justify-content:center; font-size:13px; }}
  .hero-area {{ position:absolute; left:30px; top:126px; width:830px; z-index:5; }}
  .green-brush {{ display:inline-block; background:linear-gradient(95deg,#0B5D27 0%,#15803D 100%); color:#FFFFFF; font-family:'Poppins','Baloo Chettan 2','Noto Sans Malayalam',sans-serif; font-weight:900; font-size:{l1_size + 4}px; line-height:1.18; padding:12px 38px 16px; border-radius:18px 34px 18px 34px; transform:rotate(-1.8deg); box-shadow:0 12px 28px rgba(11,93,39,0.38); border:3px solid #FFFFFF; }}
  .orange-row {{ display:flex; align-items:center; gap:10px; margin-top:-6px; margin-left:4px; }}
  .orange-brush {{ background:linear-gradient(95deg,#EA580C 0%,#F97316 100%); border-radius:20px 38px 20px 38px; padding:4px 48px 12px; transform:rotate(-1.8deg); box-shadow:0 14px 30px rgba(234,88,12,0.42); border:3px solid #FFFFFF; }}
  .hero {{ font-family:'Poppins','Baloo Chettan 2','Noto Sans Malayalam',sans-serif; font-weight:900; font-size:{hero_size - 6}px; line-height:1.12; color:#FFF000; paint-order:stroke fill; -webkit-text-stroke:10px #5C1900; text-shadow:0 6px 0 #7C2D12,0 10px 18px rgba(0,0,0,0.42); }}
  .cal-card {{ position:absolute; right:30px; top:138px; width:316px; z-index:6; background:#FFFFFF; border-radius:24px; border:5px solid #FFFFFF; overflow:hidden; box-shadow:0 22px 44px rgba(0,0,0,0.28); transform:rotate(-2deg); text-align:center; }}
  .cal-h {{ background:linear-gradient(90deg,#DC2626,#B91C1C); color:#FFFFFF; font-family:'Poppins',sans-serif; font-weight:900; font-size:32px; padding:12px 0; }}
  .cal-b {{ padding:18px 12px 12px; color:#0F172A; font-family:'Poppins',sans-serif; font-weight:900; font-size:74px; line-height:1.0; }}
  .cal-sub {{ margin:0 14px 16px; background:#FEF08A; color:#7F1D1D; font-family:'Poppins','Baloo Chettan 2','Noto Sans Malayalam',sans-serif; font-weight:900; font-size:24px; line-height:1.22; padding:10px 12px; border-radius:12px; }}
  .foot {{ position:absolute; right:30px; bottom:26px; width:640px; z-index:6; display:flex; align-items:center; gap:14px; background:#FFFBEB; border:4px solid #15803D; border-radius:999px; padding:10px 26px 10px 16px; box-shadow:0 14px 30px rgba(0,0,0,0.32); }}
  .foot-t {{ color:#0F172A; font-family:'Poppins','Baloo Chettan 2','Noto Sans Malayalam',sans-serif; font-weight:900; font-size:29px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
</style></head><body><div class="canvas">
  <div class="green-stripe"></div>
  <div class="brand">{_header_brand_html(dark_bg=False)}</div>
  <div class="yt-pill"><div class="yt-dot">▶</div><div>TROLL CALICUT<br/>UNIVERSITY</div></div>
  <div class="hero-area">
    <div class="green-brush">{line1}</div>
    <div class="orange-row">{_MEGAPHONE_SVG}<div class="orange-brush"><div class="hero">{hero}</div></div></div>
  </div>
  <div class="cal-card">
    <div class="cal-h">{cal_m}</div>
    <div class="cal-b">{cal_d}</div>
    <div class="cal-sub">{highlight}</div>
  </div>
  <div class="foot">{_CHECKLIST_SVG}<div class="foot-t">{footer}</div></div>
</div></body></html>"""


def _format_headline_html(raw: str, idx: int) -> str:
    escaped = html.escape(_short_bullet(raw, 62))
    if idx % 2 == 1:
        parts = escaped.split()
        if len(parts) >= 4:
            split_at = max(2, len(parts) // 2)
            return (
                " ".join(parts[:split_at])
                + ' <span class="hl">'
                + " ".join(parts[split_at:])
                + "</span>"
            )
    return escaped


def build_thumbnail_html(
    headlines: Iterable[str],
    top_label: str = "CALICUT UNIVERSITY",
    sub_label: str = "DAILY NEWS",
    date_badge: str = "",
    style: str = "navy",
) -> str:
    items = [h.strip() for h in headlines if h and h.strip()][:5]
    if not items:
        items = ["ഇന്നത്തെ പ്രധാന കാലിക്കറ്റ് യൂണിവേഴ്സിറ്റി വാർത്തകൾ & അപ്ഡേറ്റുകൾ"]

    # New 5 bold single-update hero styles
    if style in HERO_STYLES:
        parts = _extract_hero_parts(items, sub_label=sub_label, date_badge=date_badge)
        return _build_hero_html(style=style, parts=parts, top_label=top_label)

    n = len(items)
    if n <= 2:
        font_px = 39
        pad_v = 26
    elif n == 3:
        font_px = 33
        pad_v = 22
    elif n == 4:
        font_px = 28
        pad_v = 18
    else:
        font_px = 24
        pad_v = 14

    rows_html = "\n".join(
        f'''
        <div class="bullet-row" style="padding:{pad_v}px 0;">
          <div class="sq"></div>
          <div class="bt" style="font-size:{font_px}px;">{_format_headline_html(h, i)}</div>
        </div>
        '''
        for i, h in enumerate(items)
    )

    badge_html = (
        f'<div class="date-badge">{html.escape(date_badge)}</div>' if date_badge else ""
    )

    bg_uri = _bg_data_uri()

    if style == "card":
        return f"""<!doctype html>
<html lang="ml">
<head>
<meta charset="utf-8" />
{_FONTS_LINK}
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{ width: 1280px; height: 720px; overflow: hidden; background: #04132e; }}
  .canvas {{
    position: relative; width: 1280px; height: 720px;
    background: url("{bg_uri}") center center / cover no-repeat;
  }}
  .shade {{
    position: absolute; inset: 0;
    background: linear-gradient(90deg, rgba(0,0,0,0.02) 0%, rgba(0,0,0,0.06) 44%, rgba(3,15,38,0.65) 100%);
  }}
  .banner {{
    position: absolute; top: 34px; right: 28px; width: 730px; z-index: 4;
    display: flex; flex-direction: column; align-items: flex-end;
    transform: skewX(-10deg) rotate(-1.5deg);
    filter: drop-shadow(0 12px 24px rgba(0,0,0,0.55));
  }}
  .b-top {{
    background: linear-gradient(90deg, #06214D 0%, #0A3981 100%);
    border: 4px solid #FFE600; border-bottom: none;
    color: #FFFFFF; padding: 10px 30px; border-radius: 14px 14px 4px 4px;
    font-family: 'Poppins', sans-serif; font-weight: 900; font-style: italic;
    font-size: 46px; line-height: 1.04; letter-spacing: 0.5px;
    text-shadow: 0 3px 10px rgba(0,0,0,0.45);
  }}
  .b-sub {{
    margin-top: -4px; margin-right: 12px;
    background: linear-gradient(90deg, #FFD400 0%, #FFE600 100%);
    color: #071936; padding: 8px 34px; border-radius: 8px;
    border: 4px solid #FFFFFF;
    font-family: 'Poppins', sans-serif; font-weight: 900; font-style: italic;
    font-size: 52px; line-height: 1.0; letter-spacing: 1px;
  }}
  .card {{
    position: absolute; right: 24px; bottom: 28px; width: 530px; top: 205px; z-index: 3;
    background: rgba(8, 16, 30, 0.90);
    border: 3.5px solid #FFE600; border-radius: 22px;
    padding: 18px 26px; display: flex; flex-direction: column; justify-content: center;
    box-shadow: 0 18px 40px rgba(0,0,0,0.55);
  }}
  .bullet-row {{
    display: flex; align-items: flex-start; gap: 16px;
    border-bottom: 1.5px solid rgba(255,255,255,0.28);
  }}
  .bullet-row:last-child {{ border-bottom: none; }}
  .sq {{
    width: 18px; height: 18px; min-width: 18px; margin-top: 11px;
    background: #FFE600; border-radius: 3px;
    box-shadow: 0 0 10px rgba(255,230,0,0.55);
  }}
  .bt {{
    color: #FFFFFF; font-family: 'Noto Sans Malayalam', 'Poppins', sans-serif;
    font-weight: 800; line-height: 1.28;
    text-shadow: 0 2px 6px rgba(0,0,0,0.55);
  }}
  .hl {{ color: #FFE600; }}
  .date-badge {{
    position: absolute; left: 26px; top: 24px; z-index: 4;
    background: #C6141A; color: #FFFFFF; border: 3px solid #FFE600;
    border-radius: 999px; padding: 8px 22px;
    font-family: 'Poppins', sans-serif; font-weight: 800; font-size: 22px;
    letter-spacing: 0.5px; box-shadow: 0 8px 18px rgba(0,0,0,0.45);
  }}
</style>
</head>
<body>
<div class="canvas">
  <div class="shade"></div>
  {badge_html}
  <div class="banner">
    <div class="b-top">{html.escape(top_label)}</div>
    <div class="b-sub">{html.escape(sub_label)}</div>
  </div>
  <div class="card">{rows_html}</div>
</div>
</body>
</html>"""

    # Default "navy" style — Daily News multi-bullet broadcast
    return f"""<!doctype html>
<html lang="ml">
<head>
<meta charset="utf-8" />
{_FONTS_LINK}
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{ width: 1280px; height: 720px; overflow: hidden; background: #04132e; }}
  .canvas {{
    position: relative; width: 1280px; height: 720px;
    background: url("{bg_uri}") -55px center / cover no-repeat;
  }}
  .right-panel {{
    position: absolute; top: 0; right: 0; bottom: 0; width: 515px; z-index: 2;
    background: linear-gradient(155deg, rgba(4,24,62,0.96) 0%, rgba(7,35,84,0.97) 55%, rgba(2,14,38,0.98) 100%);
    clip-path: polygon(10% 0, 100% 0, 100% 100%, 0% 100%);
    box-shadow: -14px 0 36px rgba(0,0,0,0.45);
  }}
  .right-accent {{
    position: absolute; top: 0; right: 0; bottom: 0; width: 523px; z-index: 1;
    background: linear-gradient(180deg, #FFE600 0%, #FFB800 100%);
    clip-path: polygon(10% 0, 100% 0, 100% 100%, 0% 100%);
  }}
  .bullets {{
    position: absolute; top: 24px; bottom: 24px; right: 26px; width: 440px; z-index: 3;
    display: flex; flex-direction: column; justify-content: center;
  }}
  .bullet-row {{
    display: flex; align-items: flex-start; gap: 15px;
    border-bottom: 1.5px solid rgba(255,255,255,0.28);
  }}
  .bullet-row:last-child {{ border-bottom: none; }}
  .sq {{
    width: 17px; height: 17px; min-width: 17px; margin-top: 10px;
    background: #FFE600; border-radius: 2px;
    box-shadow: 0 0 10px rgba(255,230,0,0.6);
  }}
  .bt {{
    color: #FFFFFF; font-family: 'Noto Sans Malayalam', 'Poppins', sans-serif;
    font-weight: 800; line-height: 1.28;
    text-shadow: 0 2px 6px rgba(0,0,0,0.5);
  }}
  .hl {{ color: #FFE600; }}
  .banner {{
    position: absolute; left: 26px; bottom: 26px; z-index: 4;
    transform: skewX(-10deg);
    filter: drop-shadow(0 12px 24px rgba(0,0,0,0.6));
  }}
  .b-top {{
    display: inline-block;
    background: linear-gradient(90deg, #B90F17 0%, #E01E26 100%);
    border-left: 8px solid #FFE600;
    border-top: 3px solid #FFE600;
    border-right: 3px solid #FFE600;
    color: #FFFFFF; padding: 10px 28px 8px 24px;
    font-family: 'Poppins', sans-serif; font-weight: 900; font-style: italic;
    font-size: 48px; line-height: 1.02; letter-spacing: 0.4px;
    text-shadow: 0 4px 10px rgba(0,0,0,0.45);
  }}
  .b-sub {{
    display: table; margin-top: -2px; margin-left: 52px;
    background: linear-gradient(90deg, #06214D 0%, #0C3B87 100%);
    border: 4px solid #FFE600;
    color: #FFFFFF; padding: 6px 34px 8px 34px;
    font-family: 'Poppins', sans-serif; font-weight: 900; font-style: italic;
    font-size: 52px; line-height: 1.0; letter-spacing: 1px;
    text-shadow: 0 3px 8px rgba(0,0,0,0.4);
  }}
  .date-badge {{
    position: absolute; left: 24px; top: 24px; z-index: 4;
    background: #C6141A; color: #FFFFFF; border: 3px solid #FFE600;
    border-radius: 999px; padding: 7px 20px;
    font-family: 'Poppins', sans-serif; font-weight: 800; font-size: 21px;
    letter-spacing: 0.5px; box-shadow: 0 8px 18px rgba(0,0,0,0.45);
  }}
</style>
</head>
<body>
<div class="canvas">
  {badge_html}
  <div class="right-accent"></div>
  <div class="right-panel"></div>
  <div class="bullets">{rows_html}</div>
  <div class="banner">
    <div class="b-top">{html.escape(top_label)}</div>
    <div class="b-sub">{html.escape(sub_label)}</div>
  </div>
</div>
</body>
</html>"""


def render_yt_thumbnail(
    headlines: Iterable[str],
    output_path: Path,
    top_label: str = "CALICUT UNIVERSITY",
    sub_label: str = "DAILY NEWS",
    date_badge: str = "",
    style: str = "navy",
) -> Path:
    from playwright.sync_api import sync_playwright

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    html_str = build_thumbnail_html(
        headlines=headlines,
        top_label=top_label,
        sub_label=sub_label,
        date_badge=date_badge,
        style=style,
    )
    html_file = output_path.with_suffix(".html")
    html_file.write_text(html_str, encoding="utf-8")

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
        page.set_content(html_str, wait_until="networkidle")
        page.evaluate("() => document.fonts.ready")
        page.wait_for_timeout(450)
        page.screenshot(path=str(output_path), full_page=False)
        browser.close()

    return output_path


if __name__ == "__main__":
    out = ROOT / "output" / "preview_yt_thumb.png"
    render_yt_thumbnail(
        headlines=[
            "മൂന്നാം സെമസ്റ്റർ റിസൾട്ട്. ജനുവരി 4 മുതൽ 15 വരെ പ്രതീക്ഷ. റെഗുലർ, സപ്ലിമെന്ററി, ഇംപ്രൂവ്മെന്റ് ഘട്ടം ഘട്ടമായി പ്രസിദ്ധീകരിക്കും."
        ],
        output_path=out,
        sub_label="RESULT UPDATE",
        date_badge="02 JAN 2027",
        style="glow_mobile_student",
    )
    print("Rendered:", out)
