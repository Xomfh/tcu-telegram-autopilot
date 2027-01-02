"""Smart Malayalam / Manglish / English student Q&A responder for Troll Calicut University (TCU)."""

from __future__ import annotations

import os
import re
import xml.etree.ElementTree as ET
from typing import Optional

import requests

STUDY_GROUP_LINK = "https://linktr.ee/troll_calicut_university"
STUDY_GROUP_MSG = (
    "ഒന്നിലധികം group-ൽ join ചെയ്യരുത്! 😊\n\n"
    f"Study material & WhatsApp groups:\n{STUDY_GROUP_LINK}"
)

YOUTUBE_CHANNEL_ID = "UCYChuvMXnfud0eDWH3Fdi7w"
YOUTUBE_CHANNEL_URL = "https://www.youtube.com/@trollcalicutuniversity"
YOUTUBE_RSS_URL = f"https://www.youtube.com/feeds/videos.xml?channel_id={YOUTUBE_CHANNEL_ID}"

RESULTS_URL = "https://results.uoc.ac.in/"
PB_NOTIF_URL = "https://pareekshabhavan.uoc.ac.in/?page=notifications"
PB_TT_URL = "https://pareekshabhavan.uoc.ac.in/?page=timetable"
REG_URL = "http://www.cupbonline.uoc.ac.in/CuPbOnline/online_portal/"
ADMISSION_URL = "https://admission.uoc.ac.in/"
CDOE_URL = "https://cdoe.uoc.ac.in/"
UG_TG = "@Troll_Calicut_University"
PG_TG = "@UG_PG_Entrance_Assistance_TCU"

# Order matters: more specific student intents first.
_RULES: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(
            r"(study\s*material|notes?|question\s*paper|prev(?:ious)?\s*(?:year|qp)|"
            r"\bqp\b|\bpyq\b|capsule|short\s*note|handwritten|module\s*\d|"
            r"syllabus|group\s*link|whatsapp|telegram\s*group|"
            r"study\s*group|material|text\s*book|guide|pdf\s*venam|join\s*group|"
            r"നോട്ട്|നോട്സ്|ക്യാപ്സൂൾ|സ്റ്റഡി|മെറ്റീരിയൽ|സിലബസ്|ചോദ്യപേപ്പർ|ഗ്രൂപ്പ്|വാട്സാപ്പ്|വാട്ട്സാപ്പ്|ലിങ്ക്\s*താ)",
            re.IGNORECASE,
        ),
        STUDY_GROUP_MSG,
    ),
    (
        re.compile(
            r"(you\s*tube|\byt\b|video|channel\s*link|യൂട്യൂബ്|വീഡിയോ|ചാനൽ)",
            re.IGNORECASE,
        ),
        "Calicut University അപ്ഡേറ്റുകളും വിശദമായ വീഡിയോകളും കാണാൻ TCU YouTube ചാനൽ:\n"
        f"📺 {YOUTUBE_CHANNEL_URL}\n\n"
        f"Study material groups:\n{STUDY_GROUP_LINK}",
    ),
    (
        re.compile(
            r"(reval|scrutin|photocopy|re-?check|പുനർമൂല്യ|റിവാലുവേഷൻ|സ്ക്രൂട്ടിനി|ഫോട്ടോകോപ്പി)",
            re.IGNORECASE,
        ),
        "റിവാലുവേഷൻ / സ്ക്രൂട്ടിനി അപ്ലൈ ചെയ്യാൻ:\n"
        f"🌐 {REG_URL}\n"
        f"റിസൾട്ട് പരിശോധിക്കാൻ: {RESULTS_URL}\n\n"
        "പുതിയ റിവാലുവേഷൻ ഫലങ്ങൾ വന്നാലുടൻ ഈ പേജിലും Telegram ചാനലുകളിലും അറിയിക്കും!",
    ),
    (
        re.compile(
            r"(hall\s*ticket|admit\s*card|nominal\s*roll|exam\s*cent(?:re|er)|"
            r"ഹാൾ\s*ടിക്കറ്റ്|ഹാൾടിക്കറ്റ്|നോമിനൽ|സെന്റർ)",
            re.IGNORECASE,
        ),
        "ഹാൾടിക്കറ്റും രജിസ്ട്രേഷൻ വിവരങ്ങളും:\n"
        f"🌐 {REG_URL}\n\n"
        "കോളേജ് വഴി ഹാൾടിക്കറ്റ് ലഭിക്കുന്നവർ ഓഫീസിൽ/പോർട്ടലിൽ ഉറപ്പാക്കുക.",
    ),
    (
        re.compile(
            r"(postpon|cancel|reschedul|re-?exam|deferred|മാറ്റിവെ|മാറ്റി\s*വെ|റദ്ദ|മാറിയോ|ക്യാൻസൽ)",
            re.IGNORECASE,
        ),
        "പരീക്ഷ മാറ്റിവെച്ചതോ റദ്ദാക്കിയതോ സംബന്ധിച്ച ഔദ്യോഗിക അറിയിപ്പുകൾ:\n"
        f"🌐 {PB_NOTIF_URL}\n\n"
        f"ഉടൻ അലേർട്ടുകൾക്ക്: {UG_TG} | {PG_TG}",
    ),
    (
        re.compile(
            r"(time\s*table|timetable|exam\s*date|when\s+is\s+exam|schedule|"
            r"ടൈം\s*ടേബിൾ|ടൈംടേബിൾ|പരീക്ഷ\s*എന്ന്|എക്സാ(?:ം|മ്)\s*എന്ന്)",
            re.IGNORECASE,
        ),
        "ഏറ്റവും പുതിയ പരീക്ഷാ ടൈംടേബിൾ PDF:\n"
        f"📅 {PB_TT_URL}\n\n"
        f"UG: {UG_TG} | PG/Entrance: {PG_TG}",
    ),
    (
        re.compile(
            r"(result|mark\s*list|grade\s*card|withheld|captcha|security\s*code|"
            r"pass|fail|റിസൾട്ട്|ഫലം|മാർക്ക്|വന്നോ)",
            re.IGNORECASE,
        ),
        "കാലിക്കറ്റ് യൂണിവേഴ്സിറ്റി പരീക്ഷാഫലങ്ങൾ പരിശോധിക്കാൻ:\n"
        f"🌐 {RESULTS_URL}\n\n"
        "Tip: Security code വായിക്കാൻ പ്രയാസമാണെങ്കിൽ 'Not readable? Change text' ക്ലിക്ക് ചെയ്യുക. "
        "പുതിയ ഫലങ്ങൾ വന്നാലുടൻ ഇവിടെയും Telegram-ലും അപ്ഡേറ്റ് ചെയ്യും!",
    ),
    (
        re.compile(
            r"(suppl|improvement|one[\s-]*time|otr\b|registration|exam\s*fee|"
            r"last\s*date|with\s*fine|സപ്ലി|ഇംപ്രൂവ്|രജിസ്ട്രേഷൻ|ഫീസ്|ലാസ്റ്റ്\s*ഡേറ്റ്)",
            re.IGNORECASE,
        ),
        "സപ്ലി / ഇംപ്രൂവ്‌മെന്റ് / എക്സാം രജിസ്ട്രേഷൻ & ഫീസ് അടയ്ക്കാൻ:\n"
        f"🌐 {REG_URL}\n"
        f"നോട്ടിഫിക്കേഷനുകൾ: {PB_NOTIF_URL}\n\n"
        "പിഴ കൂടാതെ അടയ്ക്കാനുള്ള അവസാന തീയതി ഔദ്യോഗിക PDF-ൽ ഉറപ്പാക്കുക!",
    ),
    (
        re.compile(
            r"(admission|entrance|cu[\s-]*cet|cucet|pgcap|ugcap|ipcap|allotment|"
            r"അഡ്മിഷൻ|എൻട്രൻസ്|അലോട്ട്മെന്റ്|കട്ട്\s*ഓഫ്|റാങ്ക്)",
            re.IGNORECASE,
        ),
        "അഡ്മിഷൻ & എൻട്രൻസ് (UG / PG / CU-CET) വിവരങ്ങൾക്ക്:\n"
        f"🌐 {ADMISSION_URL}\n"
        f"PG & Entrance updates: {PG_TG}",
    ),
    (
        re.compile(
            r"(cdoe|\bsde\b|distance|private\s*reg|വിദൂര|പ്രൈവറ്റ്|ഡിസ്റ്റൻസ്)",
            re.IGNORECASE,
        ),
        "CDOE (SDE) വിദൂരവിദ്യാഭ്യാസ വിവരങ്ങൾ:\n"
        f"🌐 {CDOE_URL}\n"
        f"റിസൾട്ട്: {RESULTS_URL}",
    ),
    (
        re.compile(
            r"(degree\s*cert|provisional|consolidated|transcript|migration|"
            r"convocation|സർട്ടിഫിക്കറ്റ്|ഡിഗ്രി|പ്രൊവിഷണൽ|കൺസോളിഡേറ്റഡ്|മൈഗ്രേഷൻ)",
            re.IGNORECASE,
        ),
        "ഡിഗ്രി / പ്രൊവിഷണൽ / കൺസോളിഡേറ്റഡ് സർട്ടിഫിക്കറ്റ് വിവരങ്ങൾക്ക്:\n"
        "🌐 https://uoc.ac.in/\n"
        f"പരീക്ഷാഭവൻ പോർട്ടൽ: {PB_NOTIF_URL}",
    ),
    (
        re.compile(
            r"(scholarship|toppers?|grace\s*mark|\bnss\b|ncc|സ്കോളർഷിപ്പ്|ഗ്രേസ്|ടോപ്പേഴ്സ്)",
            re.IGNORECASE,
        ),
        "സ്കോളർഷിപ്പ്, ഗ്രേസ് മാർക്ക്, ടോപ്പേഴ്സ് അവാർഡ് വിവരങ്ങൾ:\n"
        "🌐 https://www.uoc.ac.in/index.php/see-all-news",
    ),
    (
        re.compile(r"^\s*(/start|hi+|hlo|hello+|hey+|ഹായ്|ഹലോ|hai+|bro|machane|eda|namaskaram)\b", re.IGNORECASE),
        "ഹലോ! Troll Calicut University (TCU) ഹെൽപ്പ് ബോട്ട് ആണ്. 😊\n\n"
        "ഏത് സെമസ്റ്റർ/കോഴ്സിന്റെ സംശയമാണ്? (റിസൾട്ട്, ടൈംടേബിൾ, സപ്ലി, റിവാലുവേഷൻ, അഡ്മിഷൻ, സ്റ്റഡി മെറ്റീരിയൽ)\n\n"
        f"UG: {UG_TG}\n"
        f"PG/Entrance: {PG_TG}\n\n"
        f"{STUDY_GROUP_MSG}",
    ),
    (
        re.compile(r"\b(thanks?|thank\s*you|tq+|tnq|pwoli|super|nice|നന്ദി|പൊളി|സൂപ്പർ|ok|okay)\b", re.IGNORECASE),
        "സന്തോഷം! കൂടുതൽ Calicut University അപ്ഡേറ്റുകൾക്കായി ഫോളോ ചെയ്യൂ 🙌\n\n"
        f"Study material groups: {STUDY_GROUP_LINK}",
    ),
]

_QUESTION_HINT_RE = re.compile(
    r"(\?|എപ്പോൾ|എങ്ങനെ|എവിടെ|എന്താ|വന്നോ|വരുമോ|അറിയാമോ|സംശയം|കിട്ടുമോ|"
    r"when|how|where|what|why|link|help|pls|please|doubt|ethra|eppo|engane|evide|vanno|varumo|ariyamo|bro\b|admin\b)",
    re.IGNORECASE,
)

DEFAULT_FALLBACK = (
    "നിങ്ങളുടെ മെസ്സേജിന് നന്ദി! 😊 ഏറ്റവും പുതിയ Calicut University വിവരങ്ങൾക്ക്:\n"
    f"• റിസൾട്ട്: {RESULTS_URL}\n"
    f"• നോട്ടിഫിക്കേഷൻ & ടൈംടേബിൾ: {PB_NOTIF_URL}\n"
    f"• YouTube: {YOUTUBE_CHANNEL_URL}\n"
    f"• UG Telegram: {UG_TG}\n"
    f"• PG/Entrance Telegram: {PG_TG}\n\n"
    f"{STUDY_GROUP_MSG}"
)

_YT_CACHE: Optional[list[dict[str, str]]] = None
_CU_UPDATES_CACHE: Optional[str] = None

_ML_TO_EN_HINTS: list[tuple[str, str]] = [
    ("ഒന്നാം", "1st first"),
    ("രണ്ടാം", "2nd second"),
    ("മൂന്നാം", "3rd third"),
    ("നാലാം", "4th fourth"),
    ("അഞ്ചാം", "5th fifth"),
    ("ആറാം", "6th sixth"),
    ("സെമസ്റ്റർ", "semester sem"),
    ("സെം", "sem"),
    ("റിസൾട്ട്", "result"),
    ("ഫലം", "result"),
    ("റിവാലുവേഷൻ", "revaluation"),
    ("പുനർമൂല്യ", "revaluation"),
    ("ടൈംടേബിൾ", "timetable"),
    ("ടൈം ടേബിൾ", "timetable"),
    ("ഹാൾടിക്കറ്റ്", "hall ticket"),
    ("ഹാൾ ടിക്കറ്റ്", "hall ticket"),
    ("പ്രൈവറ്റ്", "private registration"),
    ("ഡിസ്റ്റൻസ്", "distance cdoe sde"),
    ("വിദൂര", "distance cdoe sde"),
    ("ഡിപ്ലോമ", "diploma"),
    ("സർട്ടിഫിക്കറ്റ്", "certificate"),
    ("ടോപ്പേഴ്സ്", "toppers award"),
    ("സ്കോളർഷിപ്പ്", "scholarship"),
    ("പിഎച്ച്ഡി", "phd"),
    ("എൽഎൽബി", "llb"),
    ("ബിഎഡ്", "bed"),
    ("സിൻഡിക്കേറ്റ്", "syndicate"),
    ("ഫീസ്", "fee"),
    ("സപ്ലി", "supplementary"),
    ("ഇംപ്രൂവ്", "improvement"),
    ("അഡ്മിഷൻ", "admission"),
    ("എൻട്രൻസ്", "entrance"),
    ("കൊളേജ്", "college"),
    ("നിർത്തിയാൽ", "leaving college early"),
    ("പഠനം നിർത്ത", "leaving college early"),
    ("first", "1st"),
    ("second", "2nd"),
    ("third", "3rd"),
    ("fourth", "4th"),
    ("fifth", "5th"),
    ("sixth", "6th"),
    ("b.ed", "bed"),
    ("ph.d", "phd"),
    ("exit", "leaving college early diploma certificate"),
    ("dropout", "leaving college early diploma certificate"),
    ("drop out", "leaving college early diploma certificate"),
    ("sde", "cdoe sde"),
    ("cdoe", "cdoe sde"),
]

_STOP_WORDS = {
    "a", "an", "the", "is", "are", "was", "were", "in", "on", "at", "to", "for",
    "of", "and", "or", "by", "with", "from", "about", "any", "how", "when", "where",
    "what", "why", "who", "can", "will", "do", "does", "did", "i", "my", "me", "you",
    "your", "bro", "eda", "machane", "pls", "please", "sir", "mam", "admin", "help",
    "doubt", "info", "details", "know", "tell", "give", "link", "video", "youtube",
    "calicut", "university", "uoc", "kerala", "troll", "tcu", "news", "daily",
    "update", "updates", "today", "latest", "2024", "2025", "2026", "2027",
    "exam", "exams", "official", "announcement", "announcements", "portal",
    "student", "students", "education", "fyugp", "fugp", "subscribe", "watch",
    "check", "vanno", "varumo", "eppo", "engane", "evide", "ethra", "ariyamo",
    "kittumo", "venam", "undu", "undo", "aano", "aanu", "alla", "parayu",
}


def _load_youtube_videos() -> list[dict[str, str]]:
    """Fetch latest TCU YouTube videos once per run from the free public RSS feed."""
    global _YT_CACHE
    if _YT_CACHE is not None:
        return _YT_CACHE

    videos: list[dict[str, str]] = []
    try:
        resp = requests.get(YOUTUBE_RSS_URL, timeout=12)
        if resp.status_code == 200 and resp.text:
            root = ET.fromstring(resp.text)
            ns = {
                "a": "http://www.w3.org/2005/Atom",
                "m": "http://search.yahoo.com/mrss/",
                "y": "http://www.youtube.com/xml/schemas/2015",
            }
            for entry in root.findall("a:entry", ns):
                vid = (entry.findtext("y:videoId", "", ns) or "").strip()
                title = (entry.findtext("a:title", "", ns) or "").strip()
                desc = (entry.findtext("m:group/m:description", "", ns) or "").strip()
                # Ignore boilerplate hashtag/footer lines when building description search text
                desc_body = desc.split("Subscribe for daily")[0].strip()
                desc_tags = desc.split("Subscribe for daily")[-1].strip() if "Subscribe for daily" in desc else ""
                if vid and title:
                    videos.append(
                        {
                            "id": vid,
                            "title": title,
                            "title_low": title.lower(),
                            "desc_low": f"{desc_body} {desc_tags}".lower(),
                            "url": f"https://www.youtube.com/watch?v={vid}",
                        }
                    )
    except Exception:
        videos = []

    _YT_CACHE = videos
    return videos


def _normalize_query_tokens(text: str) -> set[str]:
    low = (text or "").lower()
    expanded = [low]
    for src, dst in _ML_TO_EN_HINTS:
        if src in low:
            expanded.append(dst)
    combined = " ".join(expanded)
    raw_tokens = re.findall(r"[a-z0-9]+", combined)
    tokens = set()
    for tok in raw_tokens:
        if tok in _STOP_WORDS:
            continue
        if len(tok) < 2:
            continue
        # Normalize semester shorthand
        if tok == "semester":
            tok = "sem"
        if tok == "results":
            tok = "result"
        if tok == "exams":
            tok = "exam"
        tokens.add(tok)
    return tokens


def find_matching_youtube_video(text: str) -> Optional[dict[str, str]]:
    """Return the best matching TCU YouTube video if a concrete topic matches strongly."""
    query_tokens = _normalize_query_tokens(text)
    # Require at least one non-generic topic token (beyond just "result" or "sem")
    specific_tokens = query_tokens - {"result", "sem", "notification", "timetable", "revaluation"}
    if not specific_tokens:
        return None

    # Handle semester+result combo explicitly (e.g. "1st sem result", "3rd sem")
    sem_match = re.search(r"\b(1st|2nd|3rd|4th|5th|6th)\b", " ".join(query_tokens))
    videos = _load_youtube_videos()
    if not videos:
        return None

    best_video: Optional[dict[str, str]] = None
    best_score = 0.0

    for v in videos:
        title_text = v["title_low"].replace("semester", "sem")
        desc_text = v["desc_low"].replace("semester", "sem")
        title_words = set(re.findall(r"[a-z0-9]+", title_text))
        desc_words = set(re.findall(r"[a-z0-9]+", desc_text))

        # Avoid matching a wrong semester video (e.g. user asks 5th sem, don't return 1st sem title)
        if sem_match:
            q_sem = sem_match.group(1)
            title_sems = set(re.findall(r"\b(1st|2nd|3rd|4th|5th|6th)\b", title_text))
            if title_sems and q_sem not in title_sems:
                continue

        score = 0.0
        for tok in query_tokens:
            is_specific = tok in specific_tokens
            if tok in title_words:
                score += 4.0 if is_specific else 1.5
            elif tok in desc_words:
                score += 2.5 if is_specific else 0.5
            elif len(tok) >= 5 and (tok in title_text):
                score += 3.0 if is_specific else 1.0
            elif len(tok) >= 5 and (tok in desc_text):
                score += 1.5 if is_specific else 0.3

        # Require a confident match so we never link an unrelated daily news video
        if score >= 3.0 and score > best_score:
            best_score = score
            best_video = v

    return best_video


def _append_youtube_suggestion(base_reply: str, query_text: str, is_study_or_thanks: bool = False) -> str:
    """Attach a matched TCU YouTube video (when relevant) while staying under IG's 1000-char limit."""
    if is_study_or_thanks:
        return base_reply[:980]

    video = find_matching_youtube_video(query_text)
    if video and video["url"] not in base_reply:
        clean_title = re.sub(r"\s*#\S+", "", video["title"]).strip(" |:-")
        snippet = f"\n\n📺 ഈ വിഷയത്തിലെ TCU YouTube വീഡിയോ:\n{clean_title}\n{video['url']}"
        if len(base_reply) + len(snippet) <= 980:
            return base_reply + snippet
        # Compact fallback if reply is already long
        compact = f"\n\n📺 വീഡിയോ: {video['url']}"
        if len(base_reply) + len(compact) <= 980:
            return base_reply + compact

    # Otherwise include channel link once when not already present
    if YOUTUBE_CHANNEL_URL not in base_reply and "youtube.com" not in base_reply:
        ch_line = f"\n\n📺 കൂടുതൽ വീഡിയോകൾ: {YOUTUBE_CHANNEL_URL}"
        if len(base_reply) + len(ch_line) <= 980:
            return base_reply + ch_line

    return base_reply[:980]


def _load_live_cu_context(max_items: int = 30) -> str:
    """Fetch latest official University of Calicut updates once per run for grounded Gemini replies."""
    global _CU_UPDATES_CACHE
    if _CU_UPDATES_CACHE is not None:
        return _CU_UPDATES_CACHE

    lines: list[str] = []
    try:
        from fetch_cu_updates import fetch_all_updates

        items = fetch_all_updates()
        for it in items[:max_items]:
            dt = (it.published_date or "").strip()
            cat = (it.category or "update").strip()
            title = (it.title or "").strip()[:140]
            url = (it.url or "").strip()
            if title:
                lines.append(f"- [{cat}{(' | ' + dt) if dt else ''}] {title} ({url})")
    except Exception:
        lines = []

    _CU_UPDATES_CACHE = "\n".join(lines)
    return _CU_UPDATES_CACHE


_GEMINI_MODELS_CACHE: Optional[list[str]] = None
_SEARCH_GROUNDING_AVAILABLE: bool = True


def _get_gemini_models(api_key: str) -> list[str]:
    """Return preferred Gemini Flash model IDs, falling back to live /v1beta/models discovery."""
    global _GEMINI_MODELS_CACHE
    if _GEMINI_MODELS_CACHE is not None:
        return _GEMINI_MODELS_CACHE

    preferred = [
        m.strip()
        for m in os.environ.get("GEMINI_MODELS", "gemini-3-flash-preview,gemini-2.5-flash,gemini-2.5-flash-lite").split(",")
        if m.strip()
    ]
    discovered: list[str] = []
    try:
        r = requests.get(
            f"https://generativelanguage.googleapis.com/v1beta/models?key={api_key}",
            timeout=10,
        )
        if r.status_code == 200:
            for item in r.json().get("models", []):
                methods = item.get("supportedGenerationMethods", [])
                name = str(item.get("name", "")).removeprefix("models/")
                if "generateContent" in methods and "flash" in name and "tts" not in name and "image" not in name and "audio" not in name:
                    discovered.append(name)
    except Exception:
        pass

    ordered: list[str] = []
    for name in preferred + sorted(discovered, reverse=True):
        if name and name not in ordered:
            ordered.append(name)
    _GEMINI_MODELS_CACHE = ordered[:5] or ["gemini-3-flash-preview"]
    return _GEMINI_MODELS_CACHE


def _try_gemini_reply(text: str, platform: str = "") -> Optional[str]:
    """Primary free Gemini AI reply with Google Search grounding + live UoC updates."""
    global _SEARCH_GROUNDING_AVAILABLE
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None

    live_updates = _load_live_cu_context()
    live_block = (
        "\n\nLatest live University of Calicut portal updates:\n"
        f"{live_updates}"
        if live_updates
        else ""
    )

    ch_hint = (
        "Do NOT mention Telegram or any Telegram channel handle. "
        if platform == "instagram"
        else f"Telegram: UG ({UG_TG}), PG/Entrance ({PG_TG}). "
    )
    system_prompt = (
        "You are the friendly Malayalam student support assistant for 'Troll Calicut University (TCU)'. "
        "Use Google Search (if available) and the live University of Calicut updates below to verify the latest facts "
        "(prefer official domains: uoc.ac.in, results.uoc.ac.in, pareekshabhavan.uoc.ac.in, "
        "admission.uoc.ac.in, cdoe.uoc.ac.in, and trusted Kerala news). "
        "Reply in clear, natural Malayalam matching the student's question — a crisp line for a simple query, "
        "or a complete short paragraph when more detail helps (never cut off mid-sentence). "
        "If the message is unclear, incomplete, vague, or gibberish (e.g. just '2020 update' or random letters), "
        "DO NOT guess — politely ask in natural Malayalam what exact detail they need (course/semester/year and whether result/timetable/notification/notes). "
        "Include the exact official link if helpful. "
        "NEVER guess or invent exam dates, deadlines, fees, or results you could not verify; "
        "if unsure, share the relevant official portal link: "
        f"Results ({RESULTS_URL}), Notifications ({PB_NOTIF_URL}), Time Tables ({PB_TT_URL}), "
        f"Registration ({REG_URL}), Admission ({ADMISSION_URL}), CDOE ({CDOE_URL}). "
        f"YouTube channel: {YOUTUBE_CHANNEL_URL}. "
        f"{ch_hint}"
        f"If the student asks for study materials, notes, question papers, syllabus, or WhatsApp groups, reply EXACTLY with: "
        f"'{STUDY_GROUP_MSG}'."
        f"{live_block}"
    )

    use_search_default = (
        os.environ.get("GEMINI_SEARCH_GROUNDING", "true").strip().lower() != "false"
        and _SEARCH_GROUNDING_AVAILABLE
    )
    models = _get_gemini_models(api_key)

    # 1) Try preferred/discovered Flash models with Google Search grounding first, then without search tool
    for use_search in ([True, False] if use_search_default else [False]):
        for model in models:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
            for disable_thinking in (True, False):
                gen_cfg: dict = {"temperature": 0.25, "maxOutputTokens": 900}
                if disable_thinking:
                    gen_cfg["thinkingConfig"] = {"thinkingBudget": 0}
                payload: dict = {
                    "system_instruction": {"parts": [{"text": system_prompt}]},
                    "contents": [{"role": "user", "parts": [{"text": text[:600]}]}],
                    "generationConfig": gen_cfg,
                }
                if use_search:
                    payload["tools"] = [{"google_search": {}}]
                try:
                    resp = requests.post(url, json=payload, timeout=20)
                    if resp.status_code == 400 and disable_thinking:
                        continue
                    if resp.status_code == 404:
                        break
                    if resp.status_code != 200:
                        try:
                            emsg = resp.json().get("error", {}).get("message", "")[:140]
                        except Exception:
                            emsg = ""
                        print(f"[INFO] Gemini {model} (search={use_search}) HTTP {resp.status_code}: {emsg}")
                        if use_search and resp.status_code == 429:
                            _SEARCH_GROUNDING_AVAILABLE = False
                            break
                        break
                    data = resp.json()
                    parts = data.get("candidates", [{}])[0].get("content", {}).get("parts", [])
                    reply = "".join(
                        p.get("text", "")
                        for p in parts
                        if isinstance(p, dict) and not p.get("thought") and isinstance(p.get("text"), str)
                    ).strip()
                    if reply:
                        print(f"[INFO] Gemini reply OK (model={model}, search={use_search}).")
                        return reply[:900]
                    break
                except Exception as exc:
                    print(f"[INFO] Gemini {model} (search={use_search}) error ({type(exc).__name__}).")
                    break
            if use_search and not _SEARCH_GROUNDING_AVAILABLE:
                break
    return None


def looks_like_question(text: str) -> bool:
    """For public comment sections & group chats, skip random emoji chatter / friend tags."""
    if not text:
        return False
    stripped = text.strip()
    if len(stripped) < 2:
        return False
    # Ignore pure @mentions or emoji-only comments
    no_mentions = re.sub(r"@\w+", "", stripped).strip()
    if not re.search(r"[A-Za-z0-9\u0d00-\u0d7f]", no_mentions):
        return False
    for pattern, _ in _RULES:
        if pattern.search(stripped):
            return True
    return bool(_QUESTION_HINT_RE.search(stripped))


def _strip_telegram_for_ig(text: str) -> str:
    """Ensure Instagram replies never include Telegram handles or channel promos."""
    s = text or ""
    s = s.replace("ഈ പേജിലും Telegram ചാനലുകളിലും", "ഈ പേജിൽ")
    s = s.replace("ഇവിടെയും Telegram-ലും", "ഇവിടെ")
    cleaned_lines: list[str] = []
    for line in s.splitlines():
        low = line.lower()
        if (
            "telegram" in low
            or ug_tg_low(line)
            or pg_tg_low(line)
        ):
            continue
        cleaned_lines.append(line)
    out = "\n".join(cleaned_lines)
    out = re.sub(r"\n{3,}", "\n\n", out).strip()
    return out


def ug_tg_low(line: str) -> bool:
    return UG_TG.lower() in (line or "").lower()


def pg_tg_low(line: str) -> bool:
    return PG_TG.lower() in (line or "").lower()


def generate_reply(text: str, force: bool = False, platform: str = "") -> Optional[str]:
    """Generate a simple Malayalam reply using Gemini AI (live UoC grounded) first, with FAQ rule fallbacks."""
    def _finish(val: str) -> str:
        return _strip_telegram_for_ig(val) if platform == "instagram" else val

    cleaned = (text or "").strip()
    if not cleaned:
        return None

    # 1) Keep exact mandatory study-material / WhatsApp Linktree reply instant.
    if _RULES[0][0].search(cleaned):
        return _finish(_append_youtube_suggestion(STUDY_GROUP_MSG, cleaned, is_study_or_thanks=True))

    words = cleaned.split()
    has_q = "?" in cleaned or bool(_QUESTION_HINT_RE.search(cleaned))

    # 2) Pure short thanks (no question) -> instant brief reply without wasting API calls.
    if len(words) <= 4 and not has_q and _RULES[-1][0].search(cleaned):
        return _finish(_append_youtube_suggestion(_RULES[-1][1], cleaned, is_study_or_thanks=True))

    # 3) Pure short greeting (e.g. "hi", "/start") -> instant short greeting.
    if len(words) <= 3 and "?" not in cleaned and _RULES[-2][0].search(cleaned):
        return _finish(_append_youtube_suggestion(_RULES[-2][1], cleaned, is_study_or_thanks=True))

    # Match fallback FAQ rule if available.
    rule_match: Optional[tuple[int, str]] = None
    for idx, (pattern, reply) in enumerate(_RULES):
        if pattern.search(cleaned):
            rule_match = (idx, reply)
            break

    # Skip random non-question chatter in public comment sections / groups.
    if not force and rule_match is None and not has_q:
        return None

    # 4) PRIMARY: Gemini AI grounded on live Calicut University updates, 1-2 simple lines.
    ai_reply = _try_gemini_reply(cleaned, platform=platform)
    if ai_reply:
        is_static = STUDY_GROUP_LINK in ai_reply
        return _finish(_append_youtube_suggestion(ai_reply, cleaned, is_study_or_thanks=is_static))

    # 5) FALLBACK: Static FAQ rule or default portal message.
    if rule_match is not None:
        idx, reply = rule_match
        is_short_static = reply == STUDY_GROUP_MSG or idx == len(_RULES) - 1
        return _finish(_append_youtube_suggestion(reply, cleaned, is_study_or_thanks=is_short_static))

    return _finish(_append_youtube_suggestion(DEFAULT_FALLBACK, cleaned, is_study_or_thanks=False))
