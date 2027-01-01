"""Daily 3:00 PM IST Malayalam Troll / Meme / Reel Content Ideas for Troll Calicut University (TCU).

Sends a SEPARATE message strictly to the owner's personal Telegram DM (TELEGRAM_CHAT_ID),
never to the public student channels.

Data sources (100% safe & ToS-compliant):
- Today's real University of Calicut portal updates & Kerala news (via fetch_cu_updates.py)
- Optional GEMINI_API_KEY for brand-new AI-written Malayalam troll concepts every single day
- Rotating curated Malayalam CU troll bank when GEMINI_API_KEY is not set
Note: Official Instagram API does not allow scraping other accounts' feeds for troll content;
use trending CU updates + news instead (and you can forward any IG reel to your own saved list).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import requests

from fetch_cu_updates import fetch_all_updates

ROOT = Path(__file__).resolve().parent
STATE_FILE = ROOT / "state" / "troll_state.json"
IST = timezone(timedelta(hours=5, minutes=30))

_BANK: dict[str, list[dict[str, str]]] = {
    "result": [
        {
            "title": "റിസൾട്ട് വന്നു... സൈറ്റ് തുറക്കാൻ പറ്റുന്നില്ല",
            "meme": "Suraj / Salim Kumar waiting meme (or Loading spinner)",
            "setup": "Me checking results.uoc.ac.in vs Captcha 'Not readable?'",
            "punch": "മാർക്ക് അറിയുന്നതിന് മുൻപ് ആ 5 അക്ഷരം വായിക്കാനുള്ള പരീക്ഷ ജയിക്കണം!",
            "format": "Static Meme / 7-sec Reel",
        },
        {
            "title": "ഫ്രണ്ടിനോട് ചോദിക്കുമ്പോൾ ഉള്ള മാർക്ക്",
            "meme": "Two-panel expectation vs reality",
            "setup": "Friend before exam: 'ഒന്നും പഠിച്ചിട്ടില്ല അളിയാ' → Result day:",
            "punch": "അവൻ A+, ഞാൻ 'Withheld / Retry Next Sem'!",
            "format": "Relatable Carousel / Meme",
        },
        {
            "title": "5th Sem Result & Night Sleep",
            "meme": "Sleeping peacefully vs sudden notification pop",
            "setup": "നല്ല സമാധാനത്തോടെ ഉറങ്ങാൻ കിടന്നതാ... അപ്പോൾ വന്നു TCU റിസൾട്ട് അലേർട്ട്!",
            "punch": "ഹൃദയമിടിപ്പ് നേരെ Register Number ടൈപ്പ് ചെയ്യാനുള്ള വേഗതയിലേക്ക്!",
            "format": "10-sec Audio Reel",
        },
    ],
    "timetable": [
        {
            "title": "ടൈംടേബിൾ വന്നാൽ വിദ്യാർത്ഥിയുടെ ആദ്യ റിയാക്ഷൻ",
            "meme": "Calendar panic / math equations meme",
            "setup": "ഇന്നലെ വരെ: 'സിലബസ് ഒന്ന് നോക്കിയാൽ മതി' → ടൈംടേബിൾ കണ്ട ശേഷം:",
            "punch": "ഒരു ദിവസം കൊണ്ട് 5 യൂണിറ്റ് + Previous QP പഠിച്ച് ഡിഗ്രി നേടാനുള്ള Master Plan!",
            "format": "Single Meme / Reel",
        },
        {
            "title": "Practical Exam ടൈംടേബിൾ വരുമ്പോൾ",
            "meme": "Confused Travolta / Innocent Malayalam comedy reaction",
            "setup": "Record എഴുതാൻ ഇരുന്നപ്പോൾ മനസ്സിലായി...",
            "punch": "External-ന് മുന്നിൽ പോയി 'Sir, അത് സിസ്റ്റത്തിൽ വന്നിട്ടില്ല' എന്നു പറയേണ്ട ദിവസം എത്തി!",
            "format": "Reel Hook + Text",
        },
    ],
    "postponement": [
        {
            "title": "പരീക്ഷ മാറ്റിവെച്ചു എന്ന നോട്ടിഫിക്കേഷൻ!",
            "meme": "Celebration dance / Mohanlal happy template",
            "setup": "രാത്രി മുഴുവൻ പഠിക്കാൻ ഇരുന്നതാ... പെട്ടെന്ന് 'Postponed'!",
            "punch": "ആ സന്തോഷത്തിൽ വീണ്ടും പഠിക്കൽ അടുത്ത മാസത്തേക്ക് മാറ്റിവെച്ചു!",
            "format": "Viral 8-sec Reel",
        },
    ],
    "notification": [
        {
            "title": "1992–2010 സപ്ലിമെന്ററി ബാച്ച് കേട്ടാൽ",
            "meme": "Time-travel / veteran comeback meme",
            "setup": "One-Time Regular Supplementary നോട്ടിഫിക്കേഷൻ വന്നപ്പോൾ:",
            "punch": "മോൻ എഴുതുന്ന അതേ ക്ലാസ്സിൽ അച്ഛന്റെ സപ്ലി ബാച്ച് റീ-യൂണിയൻ!",
            "format": "Meme Poster (High Share!)",
        },
        {
            "title": "Last Date without fine vs with super fine",
            "meme": "Drake / Sleeping vs Running meme",
            "setup": "Without fine date: 'പിന്നെ അടക്കാം...' → With ₹1500 fine:",
            "punch": "സൈറ്റ് ക്രാഷ് ആയ രാത്രി 11:58-ന് OTP-ക്ക് വേണ്ടി പ്രാർത്ഥിക്കുന്ന വിദ്യാർത്ഥി!",
            "format": "Static Meme",
        },
        {
            "title": "CDOE / Distance Education Center Selection",
            "meme": "Map search / lost traveler meme",
            "setup": "വീടിനടുത്തുള്ള കോളേജ് തിരഞ്ഞെടുക്കാൻ നോക്കിയതാ...",
            "punch": "ഗൂഗിൾ മാപ്പിൽ പോലും ഇല്ലാത്ത സ്ഥലമാണ് സെന്ററായി കിട്ടിയത്!",
            "format": "Single Meme",
        },
    ],
    "news": [
        {
            "title": "യൂണിവേഴ്സിറ്റി അഡ്മിനിസ്ട്രേഷൻ vs വിദ്യാർത്ഥി",
            "meme": "Classic Malayalam movie dialogue template",
            "setup": "പേപ്പർ നോക്കി മാർക്ക് തരാൻ 6 മാസം... ഫീസ് അടക്കാൻ ലേറ്റ് ആയാൽ 1 ദിവസം!",
            "punch": "വേഗതയെക്കുറിച്ച് നമ്മൾ ഒന്നും പറയുന്നില്ല, എല്ലാം അനുഭവം!",
            "format": "Reel / Meme",
        },
        {
            "title": "Toppers Award vs Average Backbencher",
            "meme": "Proud family vs quiet corner meme",
            "setup": "Toppers Award അപ്ലൈ ചെയ്യാൻ യൂണിവേഴ്സിറ്റി വിളിക്കുമ്പോൾ:",
            "punch": "ഞാൻ Attendance 75% ഒപ്പിച്ചത് തന്നെ അവാർഡ് കിട്ടേണ്ട സംഭവമാ!",
            "format": "Relatable Meme",
        },
    ],
}


def _load_state() -> dict[str, Any]:
    if not STATE_FILE.exists():
        return {"last_troll_date": "", "used_hashes": []}
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        return {
            "last_troll_date": str(data.get("last_troll_date", "")),
            "used_hashes": list(data.get("used_hashes", [])),
        }
    except Exception:
        return {"last_troll_date": "", "used_hashes": []}


def _save_state(state: dict[str, Any]) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    clean = {
        "last_troll_date": state.get("last_troll_date", ""),
        "used_hashes": list(state.get("used_hashes", []))[-200:],
    }
    STATE_FILE.write_text(json.dumps(clean, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _try_gemini_trolls(headlines: list[str], today_str: str) -> str | None:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None
    joined = "\n".join(f"- {h}" for h in headlines[:8])
    prompt = (
        f"You are the comedy writer for 'Troll Calicut University (TCU)', a viral Kerala Instagram meme page.\n"
        f"Today is {today_str}. Real Calicut University updates right now:\n{joined}\n\n"
        "Generate 4 hilarious, clean, relatable Malayalam troll/meme/reel content ideas inspired by these real updates "
        "and Kerala college life (ZERO defamation, ZERO personal attacks, ZERO mentions of other creators).\n"
        "Format strictly as 4 numbered items in natural Malayalam:\n"
        "1. **ഐഡിയ:** ...\n   • **Format:** Reel / Meme / Carousel\n   • **Meme Template:** ...\n   • **Hook / Punchline:** ...\n   • **Caption:** ..."
    )
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
    try:
        resp = requests.post(
            url,
            json={
                "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                "generationConfig": {"temperature": 0.9, "maxOutputTokens": 900},
            },
            timeout=25,
        )
        if resp.status_code != 200:
            return None
        txt = (
            resp.json()
            .get("candidates", [{}])[0]
            .get("content", {})
            .get("parts", [{}])[0]
            .get("text", "")
            .strip()
        )
        return txt if len(txt) > 80 else None
    except Exception:
        return None


def build_troll_message(today_str: str, items: list[object], state: dict[str, Any]) -> tuple[str, list[str]]:
    headlines = [getattr(it, "title", "") for it in items[:8] if getattr(it, "title", "")]
    ai_body = _try_gemini_trolls(headlines, today_str)
    if ai_body:
        header = f"🎭 ഇന്നത്തെ TCU ട്രോൾ / മീം ഐഡിയകൾ ({today_str} • 3:00 PM)\n\n"
        footer = "\n\n#TrollCalicutUniversity #CalicutUniversity #KeralaCollegeLife #MalayalamMemes"
        return (header + ai_body + footer)[:3950], []

    # Fallback: rotate curated ideas matched to today's active categories
    cats = []
    for it in items:
        c = getattr(it, "category", "news").lower()
        if c == "revaluation":
            c = "result"
        if c in _BANK and c not in cats:
            cats.append(c)
    for extra in ("result", "timetable", "postponement", "notification", "news"):
        if extra not in cats:
            cats.append(extra)

    used = set(state.get("used_hashes", []))
    picked: list[dict[str, str]] = []
    new_hashes: list[str] = []
    rng = random.Random(today_str)

    # First pass: unused ideas tied to today's live categories
    for c in cats:
        pool = list(_BANK[c])
        rng.shuffle(pool)
        for idea in pool:
            h = hashlib.sha1(idea["title"].encode("utf-8")).hexdigest()[:10]
            if h not in used and idea not in picked:
                picked.append(idea)
                new_hashes.append(h)
                break
        if len(picked) >= 3:
            break

    # If all ideas were recently cycled, pick fresh random 3
    if len(picked) < 3:
        all_ideas = [x for lst in _BANK.values() for x in lst]
        rng.shuffle(all_ideas)
        for idea in all_ideas:
            if idea not in picked:
                picked.append(idea)
                h = hashlib.sha1(idea["title"].encode("utf-8")).hexdigest()[:10]
                new_hashes.append(h)
            if len(picked) >= 3:
                break

    lines = [
        f"🎭 ഇന്നത്തെ TCU ട്രോൾ / മീം ഐഡിയകൾ ({today_str} • 3:00 PM)",
        "",
    ]
    if headlines:
        lines.append("🔥 ഇന്നത്തെ ട്രെൻഡിംഗ് CU ടോപ്പിക്കുകൾ:")
        for hl in headlines[:3]:
            lines.append(f"• {hl[:90]}")
        lines.append("")

    for idx, idea in enumerate(picked, start=1):
        lines.extend(
            [
                f"{idx}. {idea['title']} ({idea['format']})",
                f"   • Template: {idea['meme']}",
                f"   • Setup: {idea['setup']}",
                f"   • Punchline: {idea['punch']}",
                "",
            ]
        )

    lines.append("💡 (കൂടുതൽ കിടിലൻ AI ട്രോളുകൾക്ക് GitHub Secrets-ൽ സൗജന്യ GEMINI_API_KEY ചേർക്കാം!)")
    lines.append("#TrollCalicutUniversity #CalicutUniversity #KeralaMemes #TCU")
    return "\n".join(lines)[:3950], new_hashes


def send_to_dm(text: str) -> bool:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        print("[INFO] TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID not set — skipping troll DM.")
        return False
    first_dm = chat_id.split(",")[0].strip()
    r = requests.post(
        f"https://api.telegram.org/bot{token}/sendMessage",
        json={"chat_id": first_dm, "text": text, "disable_web_page_preview": True},
        timeout=20,
    )
    if r.status_code == 200 and r.json().get("ok"):
        print("[INFO] Sent daily 3 PM troll ideas to personal Telegram DM.")
        return True
    print(f"[WARN] Troll ideas DM failed ({r.status_code})")
    return False


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--auto", action="store_true", help="Send once daily inside 15:00-15:49 IST window")
    ap.add_argument("--force", action="store_true", help="Send today's troll ideas immediately")
    ap.add_argument("--dry-run", action="store_true", help="Print without sending or updating state")
    args = ap.parse_args()

    now_ist = datetime.now(IST)
    today_str = now_ist.strftime("%Y-%m-%d")
    state = _load_state()

    if not args.force:
        if not (now_ist.hour == 15 and now_ist.minute <= 49):
            print(f"[INFO] Not in 3 PM IST troll window (now IST: {now_ist.strftime('%H:%M')}) — skipping.")
            return 0
        if state.get("last_troll_date") == today_str:
            print(f"[INFO] Daily 3 PM troll ideas already sent for {today_str}.")
            return 0

    try:
        items = fetch_all_updates()
    except Exception:
        items = []

    msg, new_hashes = build_troll_message(today_str, items, state)
    if args.dry_run:
        print(msg)
        return 0

    if send_to_dm(msg):
        state["last_troll_date"] = today_str
        state["used_hashes"] = (state.get("used_hashes", []) + new_hashes)[-200:]
        _save_state(state)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
