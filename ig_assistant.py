"""Instagram Comment-to-DM & DM Study Assistant helpers for TCU (inspired by ayuuxh2/insta-p8).

Works natively with our existing official Meta Instagram Graph API setup + free GEMINI_API_KEY
inside `auto_reply.py` (no Vercel, Supabase, or extra API keys needed):
- Comment-to-DM triggers:
  - `notes`, `note`, `pdf`, `capsule`, `exam capsule`, `pyq`, `qp`, `question paper`,
    `syllabus`, `module`, `study material`, `നോട്ട്`, `നോട്സ്`, `ക്യാപ്സൂൾ`, `പിഡിഎഫ്`, `സിലബസ്`, `ചോദ്യപേപ്പർ`
  - `link`, `group`, `whatsapp`, `join`, `telegram`, `dm`, `ലിങ്ക്`, `ഗ്രൂപ്പ്`, `വാട്സാപ്പ്`, `ജോയിൻ`, `ടെലഗ്രാം`
- DM interactive commands (plain text, Instagram-safe <= 950 chars):
  - `help` / `menu` / `hi` / `hello` / `start`
  - `notes` / `links` / `group` / `whatsapp` / `pdf` / `capsule` / `study material`
  - `quiz <topic>` / `mcq <topic>` (also `/quiz`, `/mcq`) -> plain-text MCQ + answer/explanation
  - `answer <doubt>` (also `/answer`) -> concise Malayalam + English syllabus answer
  - `plan <course / days>` (also `/plan`) -> practical exam study plan
"""

from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET
from typing import Optional

import requests

LINKTREE_URL = "https://linktr.ee/troll_calicut_university"
YT_CHANNEL_ID = "UCYChuvMXnfud0eDWH3Fdi7w"
YT_CHANNEL_URL = "https://www.youtube.com/@trollcalicutuniversity"
YT_RSS_URL = f"https://www.youtube.com/feeds/videos.xml?channel_id={YT_CHANNEL_ID}"
TG_UG = "@Troll_Calicut_University"
TG_PG = "@UG_PG_Entrance_Assistance_TCU"
IG_MAX_LEN = 950

_YT_CACHE: Optional[list[dict[str, str]]] = None
_YT_STOP_WORDS = {
    "the", "and", "for", "with", "calicut", "university", "uoc", "tcu", "troll",
    "daily", "news", "updates", "update", "fyugp", "link", "links", "notes", "note",
    "pdf", "group", "whatsapp", "telegram", "join", "pls", "please", "send", "bro",
    "പ്രധാന", "വാർത്തകൾ", "അപ്ഡേറ്റ്സ്", "ലിങ്ക്", "ഗ്രൂപ്പ്", "നോട്ട്", "നോട്സ്", "പിഡിഎഫ്",
}

_NOTES_TRIGGER_RE = re.compile(
    r"(?:\b(?:notes?|pdf|capsules?|exam\s*capsules?|pyq|qp|question\s*papers?|syllabus|modules?|study\s*materials?)\b|"
    r"നോട്ട്(?:സ്)?|നോട്സ്|ക്യാപ്സൂൾ|പിഡിഎഫ്|സിലബസ്|ചോദ്യപേപ്പർ|മെറ്റീരിയൽ)",
    re.IGNORECASE,
)

_LINK_TRIGGER_RE = re.compile(
    r"(?:\b(?:links?|groups?|whatsapp|wa|join|telegram|tg|dm\s*me|send\s*link|link\s*pls)\b|"
    r"ലിങ്ക്|ഗ്രൂപ്പ്|വാട്സാപ്പ്|ജോയിൻ|ടെലഗ്രാം)",
    re.IGNORECASE,
)

_EXACT_MENU_RE = re.compile(
    r"^(?:/?\s*(?:help|menu|start|commands?)|hi+|hello+|hey+|hai+|hlo+|ഹായ്|ഹലോ)\s*[!.?]*$",
    re.IGNORECASE,
)

_EXACT_LINKS_RE = re.compile(
    r"^(?:/?\s*(?:links?|notes?|groups?|whatsapp|telegram|pdf|capsule|study\s*materials?)|"
    r"ലിങ്ക്|ഗ്രൂപ്പ്|നോട്ട്സ്?|നോട്സ്|ക്യാപ്സൂൾ|പിഡിഎഫ്)\s*[!.?]*$",
    re.IGNORECASE,
)


def _fetch_recent_yt_videos() -> list[dict[str, str]]:
    """Fetch recent uploads from the public YouTube Atom RSS feed (cached per run)."""
    global _YT_CACHE
    if _YT_CACHE is not None:
        return _YT_CACHE
    videos: list[dict[str, str]] = []
    try:
        r = requests.get(YT_RSS_URL, timeout=12)
        if r.status_code == 200 and r.text:
            root = ET.fromstring(r.text)
            ns = {"atom": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}
            for entry in root.findall("atom:entry", ns)[:15]:
                vid = (entry.findtext("yt:videoId", "", ns) or "").strip()
                title = (entry.findtext("atom:title", "", ns) or "").strip()
                if vid:
                    videos.append(
                        {
                            "id": vid,
                            "title": title,
                            "url": f"https://youtu.be/{vid}",
                        }
                    )
    except Exception:
        pass
    _YT_CACHE = videos
    return videos


def _tokenize(text: str) -> set[str]:
    words = re.findall(r"[a-zA-Z0-9\u0D00-\u0D7F]{2,}", (text or "").lower())
    return {w for w in words if w not in _YT_STOP_WORDS}


def get_youtube_video_link(query_text: str = "") -> tuple[str, str]:
    """Return `(url, label)` for the best matching recent TCU YouTube video (or latest/channel fallback)."""
    videos = _fetch_recent_yt_videos()
    if not videos:
        return YT_CHANNEL_URL, "YouTube ചാനൽ"

    q_tokens = _tokenize(query_text)
    if q_tokens:
        best_score = 0
        best_vid: Optional[dict[str, str]] = None
        for v in videos:
            overlap = len(q_tokens & _tokenize(v["title"]))
            if overlap > best_score:
                best_score = overlap
                best_vid = v
        if best_vid and best_score >= 1:
            return best_vid["url"], "ബന്ധപ്പെട്ട YouTube വീഡിയോ"

    return videos[0]["url"], "പുതിയ YouTube വീഡിയോ"


def _strip_html(text: str) -> str:
    """Convert HTML-formatted Telegram replies from study_assistant into clean IG plain text."""
    s = re.sub(r"<br\s*/?>", "\n", text or "", flags=re.IGNORECASE)
    s = re.sub(r"</?(?:b|i|code|pre|u|s|a)(?:\s[^>]*)?>", "", s, flags=re.IGNORECASE)
    s = html.unescape(s)
    s = re.sub(r"\n{3,}", "\n\n", s).strip()
    return s[:IG_MAX_LEN]


def match_comment_trigger(comment_text: str, post_caption: str = "") -> Optional[dict[str, str]]:
    """Return Comment-to-DM payload dict with BOTH YouTube video link & Linktree link if matched."""
    txt = (comment_text or "").strip()
    if not txt:
        return None

    context_query = f"{txt} {post_caption or ''}".strip()

    if _NOTES_TRIGGER_RE.search(txt):
        yt_url, yt_label = get_youtube_video_link(context_query)
        return {
            "kind": "notes",
            "dm_text": (
                f"▶️ {yt_label}:\n{yt_url}\n\n"
                "📚 Study Material & WhatsApp Groups:\n"
                f"{LINKTREE_URL}\n"
                "(ഒന്നിലധികം group-ൽ join ചെയ്യരുത്!)\n\n"
                f"🤖 Telegram PDF Vault & Quiz Bot:\n"
                f"• UG: {TG_UG}\n"
                f"• PG/Entrance: {TG_PG}\n"
                "Telegram-ൽ /notes, /quiz <topic>, /answer <doubt>, /plan <course days> എന്ന് അയക്കാം!\n"
                "ഇവിടെ DM-ൽ 'quiz DBMS' എന്നും ചോദിക്കാം 😊"
            )[:IG_MAX_LEN],
            "public_ok": "DM നോക്കൂ 📩 YouTube വീഡിയോ & സ്റ്റഡി മെറ്റീരിയൽ ലിങ്കുകൾ അയച്ചിട്ടുണ്ട്! (ഒന്നിലധികം group-ൽ join ചെയ്യരുത്)",
            "public_fallback": (
                f"▶️ {yt_label}: {yt_url}\n"
                f"📚 Study Material & Groups: {LINKTREE_URL} "
                f"(ഒന്നിലധികം group-ൽ join ചെയ്യരുത്!) Telegram: {TG_UG}"
            )[:IG_MAX_LEN],
        }

    if _LINK_TRIGGER_RE.search(txt):
        yt_url, yt_label = get_youtube_video_link(context_query)
        return {
            "kind": "link",
            "dm_text": (
                f"▶️ {yt_label}:\n{yt_url}\n\n"
                "🔗 Study Material & WhatsApp Groups:\n"
                f"{LINKTREE_URL}\n"
                "(ഒന്നിലധികം group-ൽ join ചെയ്യരുത്!)\n\n"
                f"📲 Telegram Updates & Study Bot:\n"
                f"• UG: {TG_UG}\n"
                f"• PG/Entrance: {TG_PG}\n"
                "സംശയങ്ങൾക്കും ക്വിസിനും ഇവിടെ 'menu' എന്ന് അയക്കൂ 😊"
            )[:IG_MAX_LEN],
            "public_ok": "DM നോക്കൂ 📩 YouTube വീഡിയോ & ലിങ്ക് ട്രീ ലിങ്കുകൾ അയച്ചിട്ടുണ്ട്!",
            "public_fallback": (
                f"▶️ {yt_label}: {yt_url}\n"
                f"🔗 Links & Groups: {LINKTREE_URL} "
                f"(ഒന്നിലധികം group-ൽ join ചെയ്യരുത്!) Telegram: {TG_UG}"
            )[:IG_MAX_LEN],
        }

    return None


def menu_text() -> str:
    yt_url, yt_label = get_youtube_video_link()
    return (
        "🎓 TCU Instagram Study Bot\n\n"
        "ഈ കമാൻഡുകൾ DM-ൽ അയക്കൂ:\n"
        "• notes — YouTube വീഡിയോ + സ്റ്റഡി മെറ്റീരിയൽ & ഗ്രൂപ്പുകൾ\n"
        "• quiz <topic> — MCQ ക്വിസ് (ഉദാ: quiz DBMS)\n"
        "• answer <doubt> — സംശയത്തിന് ലളിതമായ മറുപടി\n"
        "• plan <course days> — സ്റ്റഡി പ്ലാൻ (ഉദാ: plan BCom S5 7 days)\n\n"
        f"▶️ {yt_label}: {yt_url}\n"
        f"🔗 {LINKTREE_URL}"
    )[:IG_MAX_LEN]


def links_text(query_text: str = "") -> str:
    yt_url, yt_label = get_youtube_video_link(query_text)
    return (
        f"▶️ {yt_label}:\n{yt_url}\n\n"
        "📚 Study Material & WhatsApp Groups:\n"
        f"{LINKTREE_URL}\n"
        "(ഒന്നിലധികം group-ൽ join ചെയ്യരുത്!)\n\n"
        f"🤖 PDF-കൾക്കും Interactive Quiz Polls-നും Telegram-ൽ ജോയിൻ ചെയ്യൂ:\n"
        f"• UG: {TG_UG}\n"
        f"• PG/Entrance: {TG_PG}"
    )[:IG_MAX_LEN]


def format_quiz_text(topic: str) -> Optional[str]:
    from study_assistant import generate_mcqs

    mcqs = generate_mcqs(topic, count=1)
    if not mcqs:
        return None
    q = mcqs[0]
    letters = ("A", "B", "C", "D")
    opts_lines = [f"{letters[i]}) {opt}" for i, opt in enumerate(q["options"])]
    ans_letter = letters[q["correct_index"]]
    parts = [
        f"🧠 Quiz: {topic[:60]}",
        "",
        q["question"],
        *opts_lines,
        "",
        f"✅ ഉത്തരം: {ans_letter}) {q['options'][q['correct_index']]}",
    ]
    if q.get("explanation"):
        parts.append(f"💡 {q['explanation']}")
    parts.append("\nവേറെ ക്വിസിന്: quiz <topic>")
    return "\n".join(parts)[:IG_MAX_LEN]


def handle_ig_dm_command(text: str) -> Optional[str]:
    """Return plain-text reply if an Instagram DM matches a menu/link/study command, else None."""
    clean = (text or "").strip()
    if not clean:
        return None

    if _EXACT_MENU_RE.match(clean):
        return menu_text()

    if _EXACT_LINKS_RE.match(clean):
        return links_text()

    cmd_match = re.match(r"^/?(quiz|mcq|answer|plan)\s+(.+)$", clean, flags=re.IGNORECASE | re.DOTALL)
    if cmd_match:
        cmd = cmd_match.group(1).lower()
        arg = cmd_match.group(2).strip()
        if cmd in ("quiz", "mcq"):
            # Strip optional leading count like "quiz 1 DBMS"
            arg = re.sub(r"^[1-5]\s+", "", arg).strip()
            quiz_txt = format_quiz_text(arg)
            return quiz_txt or "ക്ഷമിക്കണം, ഇപ്പോൾ ക്വിസ് തയ്യാറാക്കാൻ കഴിഞ്ഞില്ല — ഉദാഹരണത്തിന് 'quiz Operating System' എന്ന് വീണ്ടും ശ്രമിക്കൂ!"
        if cmd == "answer":
            from study_assistant import generate_syllabus_answer

            return _strip_html(generate_syllabus_answer(arg))
        if cmd == "plan":
            from study_assistant import generate_study_plan

            return _strip_html(generate_study_plan(arg))

    # Bare command without argument
    bare = re.match(r"^/?(quiz|mcq|answer|plan)\s*$", clean, flags=re.IGNORECASE)
    if bare:
        cmd = bare.group(1).lower()
        examples = {
            "quiz": "quiz DBMS",
            "mcq": "mcq Operating System",
            "answer": "answer What is normalization in DBMS?",
            "plan": "plan BCom S5 7 days",
        }
        return f"ഉദാഹരണം: '{examples[cmd]}' എന്ന് DM-ൽ അയക്കൂ!"

    return None
