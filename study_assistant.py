"""Interactive Telegram Study Assistant features for TCU (inspired by StudyMate-Bot, study-bot, Corro_Gl_Telegram_Bot).

All powered by our existing free `GEMINI_API_KEY` + Telegram-native PDF vault (`state/materials.json`):
- `/quiz <topic>` / `/mcq <topic>` -> Native Telegram Quiz Poll(s) with explanation
- `/answer <doubt>`               -> Concise syllabus-aligned Malayalam + English point-wise answer
- `/plan <subject / days>`        -> Practical day-by-day exam study plan
- `/notes`                        -> Interactive Semester Inline Keyboard menu browsing state/materials.json
- `/studyhelp`                    -> Student command menu
"""

from __future__ import annotations

import html
import json
import os
import re
from typing import Any, Optional

import requests

from materials_db import load_materials

STUDY_GROUP_LINK = "https://linktr.ee/troll_calicut_university"


def _call_gemini(prompt: str, max_tokens: int = 500, temperature: float = 0.3, json_mode: bool = False) -> Optional[str]:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None
    try:
        from reply_engine import _get_gemini_models

        models = _get_gemini_models(api_key)
    except Exception:
        models = ["gemini-3-flash-preview", "gemini-2.5-flash"]

    gen_cfg: dict[str, Any] = {
        "temperature": temperature,
        "maxOutputTokens": max_tokens,
    }
    if json_mode:
        gen_cfg["responseMimeType"] = "application/json"

    for model in models[:3]:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        try:
            r = requests.post(
                url,
                json={
                    "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                    "generationConfig": gen_cfg,
                },
                timeout=25,
            )
            if r.status_code != 200:
                continue
            txt = (
                r.json()
                .get("candidates", [{}])[0]
                .get("content", {})
                .get("parts", [{}])[0]
                .get("text", "")
                .strip()
            )
            if txt:
                return txt
        except Exception:
            continue
    return None


def generate_mcqs(topic: str, count: int = 1) -> list[dict[str, Any]]:
    """Generate structured MCQ dicts valid for Telegram sendPoll(type='quiz')."""
    count = max(1, min(5, int(count)))
    clean_topic = (topic or "Calicut University General Knowledge").strip()[:200]
    prompt = (
        f"Generate exactly {count} high-quality exam-level multiple-choice question(s) on the topic: '{clean_topic}'. "
        "Keep language clear for Kerala college students (simple English or bilingual Malayalam+English key terms). "
        "Return ONLY a JSON array where each object has exact keys: "
        '"question" (string, max 250 chars), '
        '"options" (array of exactly 4 short strings, each max 90 chars), '
        '"correct_index" (integer 0 to 3), '
        '"explanation" (string, max 170 chars, clear concise reason). '
        "No markdown fences, no extra text."
    )
    raw = _call_gemini(prompt, max_tokens=700, temperature=0.4, json_mode=True)
    if not raw:
        return []
    # Strip optional code fences if model returned them anyway
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip(), flags=re.IGNORECASE)
    try:
        data = json.loads(cleaned)
    except Exception:
        return []
    if isinstance(data, dict):
        data = data.get("questions") or data.get("mcqs") or [data]
    if not isinstance(data, list):
        return []

    valid: list[dict[str, Any]] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        q = str(item.get("question", "")).strip()
        opts = item.get("options") or []
        idx = item.get("correct_index")
        exp = str(item.get("explanation", "")).strip()
        if not q or not isinstance(opts, list) or len(opts) != 4:
            continue
        try:
            idx_int = int(idx)
        except Exception:
            continue
        if not (0 <= idx_int <= 3):
            continue
        clean_opts = [str(o).strip()[:95] for o in opts]
        if any(not o for o in clean_opts):
            continue
        valid.append(
            {
                "question": q[:290],
                "options": clean_opts,
                "correct_index": idx_int,
                "explanation": exp[:195],
            }
        )
        if len(valid) >= count:
            break
    return valid


def send_quiz_polls(
    token: str,
    chat_id: int | str,
    topic: str,
    count: int = 1,
    reply_to_msg_id: int | None = None,
) -> int:
    mcqs = generate_mcqs(topic, count=count)
    if not mcqs:
        try:
            requests.post(
                f"https://api.telegram.org/bot{token}/sendMessage",
                json={
                    "chat_id": chat_id,
                    "text": "ക്ഷമിക്കണം, ഇപ്പോൾ ക്വിസ് തയ്യാറാക്കാൻ കഴിഞ്ഞില്ല — ഉദാഹരണത്തിന് <code>/quiz Operating System</code> എന്ന് വീണ്ടും ശ്രമിക്കൂ!",
                    "parse_mode": "HTML",
                    "reply_to_message_id": reply_to_msg_id,
                },
                timeout=15,
            )
        except Exception:
            pass
        return 0

    sent = 0
    for q in mcqs:
        payload: dict[str, Any] = {
            "chat_id": chat_id,
            "question": q["question"],
            "options": json.dumps(q["options"], ensure_ascii=False),
            "type": "quiz",
            "correct_option_id": q["correct_index"],
            "is_anonymous": True,
        }
        if q.get("explanation"):
            payload["explanation"] = q["explanation"]
        if sent == 0 and reply_to_msg_id:
            payload["reply_to_message_id"] = reply_to_msg_id
        try:
            r = requests.post(f"https://api.telegram.org/bot{token}/sendPoll", data=payload, timeout=20)
            if r.status_code == 200 and r.json().get("ok"):
                sent += 1
        except Exception as exc:
            print(f"[WARN] Telegram sendPoll error: {type(exc).__name__}")
    return sent


def generate_syllabus_answer(doubt: str) -> str:
    clean = (doubt or "").strip()[:500]
    if not clean:
        return "ഉദാഹരണം: <code>/answer What is normalization in DBMS?</code> എന്ന് അയക്കൂ!"
    prompt = (
        "You are an expert, friendly Calicut University tutor on Telegram. "
        "Explain the following topic/doubt clearly for college exam preparation in simple Malayalam "
        "(keep standard English technical terms in brackets). "
        "Format concisely using plain text + short bullet points (max 10 lines, ~130 words). "
        "Do NOT invent official exam dates or university notifications.\n\n"
        f"Student question: {clean}"
    )
    txt = _call_gemini(prompt, max_tokens=450, temperature=0.25)
    if not txt:
        return "ക്ഷമിക്കണം, ഇപ്പോൾ ഉത്തരം തയ്യാറാക്കാൻ കഴിഞ്ഞില്ല — കുറച്ചുകഴിഞ്ഞ് വീണ്ടും ശ്രമിക്കൂ."
    return f"📘 <b>{html.escape(clean[:90])}</b>\n\n{html.escape(txt[:3200])}"


def generate_study_plan(goal: str) -> str:
    clean = (goal or "").strip()[:400]
    if not clean:
        return "ഉദാഹരണം: <code>/plan BCom 5th sem 7 days</code> എന്ന് അയക്കൂ!"
    prompt = (
        "Create a realistic, concise exam study plan for a Calicut University college student. "
        "Use simple Malayalam with English subject terms where helpful. "
        "Keep it super practical (daily blocks, revision, PYQ practice, max 12 short lines, ~150 words). "
        "Do NOT invent exact exam dates.\n\n"
        f"Goal: {clean}"
    )
    txt = _call_gemini(prompt, max_tokens=500, temperature=0.3)
    if not txt:
        return "ക്ഷമിക്കണം, ഇപ്പോൾ സ്റ്റഡി പ്ലാൻ തയ്യാറാക്കാൻ കഴിഞ്ഞില്ല — കുറച്ചുകഴിഞ്ഞ് വീണ്ടും ശ്രമിക്കൂ."
    return f"🗓 <b>സ്റ്റഡി പ്ലാൻ: {html.escape(clean[:80])}</b>\n\n{html.escape(txt[:3200])}"


def send_notes_menu(token: str, chat_id: int | str, reply_to_msg_id: int | None = None) -> bool:
    """Corro_Gl-inspired inline semester keyboard browsing our free Telegram PDF vault."""
    mats = load_materials()
    total = len(mats)
    keyboard = [
        [
            {"text": "📘 Sem 1", "callback_data": "mat_sem_1st"},
            {"text": "📘 Sem 2", "callback_data": "mat_sem_2nd"},
            {"text": "📘 Sem 3", "callback_data": "mat_sem_3rd"},
        ],
        [
            {"text": "📗 Sem 4", "callback_data": "mat_sem_4th"},
            {"text": "📗 Sem 5", "callback_data": "mat_sem_5th"},
            {"text": "📗 Sem 6", "callback_data": "mat_sem_6th"},
        ],
        [
            {"text": f"📚 All Saved PDFs ({total})", "callback_data": "mat_all"},
        ],
        [
            {"text": "🔗 Study Material & WhatsApp Groups", "url": STUDY_GROUP_LINK},
        ],
    ]
    text = (
        "📚 <b>TCU Study Material Menu</b>\n"
        f"Telegram Vault-ൽ ഇപ്പോൾ <b>{total}</b> PDF-കൾ ഉണ്ട്.\n"
        "നിങ്ങളുടെ സെമസ്റ്റർ തിരഞ്ഞെടുക്കൂ (താഴെയുള്ള ബട്ടൺ അമർത്തുക):"
    )
    payload: dict[str, Any] = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "reply_markup": {"inline_keyboard": keyboard},
    }
    if reply_to_msg_id:
        payload["reply_to_message_id"] = reply_to_msg_id
    try:
        r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage", json=payload, timeout=15)
        return r.status_code == 200 and r.json().get("ok", False)
    except Exception:
        return False


def handle_materials_callback(token: str, cb: dict[str, Any]) -> int:
    """Handle inline button taps from /notes menu."""
    cb_id = cb.get("id")
    data = str(cb.get("data", ""))
    msg = cb.get("message") or {}
    chat_id = (msg.get("chat") or {}).get("id")
    if not cb_id or not chat_id or not data.startswith("mat_"):
        return 0

    try:
        requests.post(
            f"https://api.telegram.org/bot{token}/answerCallbackQuery",
            json={"callback_query_id": cb_id},
            timeout=10,
        )
    except Exception:
        pass

    mats = load_materials()
    if data == "mat_all":
        matched = mats[-5:]
        label = "എല്ലാ സേവ് ചെയ്ത PDF-കളും (ഏറ്റവും പുതിയ 5)"
    else:
        sem_tag = data.removeprefix("mat_sem_")  # e.g. 3rd
        matched = [m for m in mats if sem_tag in set(m.get("tokens") or [])][-5:]
        label = f"{sem_tag.upper()} Semester PDF-കൾ"

    if not matched:
        try:
            requests.post(
                f"https://api.telegram.org/bot{token}/sendMessage",
                json={
                    "chat_id": chat_id,
                    "text": (
                        f"ℹ️ {label} ഇതുവരെ Telegram Vault-ൽ അപ്‌ലോഡ് ചെയ്തിട്ടില്ല.\n"
                        f"ഒന്നിലധികം group-ൽ join ചെയ്യരുത്! 😊\nStudy material & WhatsApp groups:\n{STUDY_GROUP_LINK}"
                    ),
                },
                timeout=15,
            )
        except Exception:
            pass
        return 1

    sent = 0
    for m in matched:
        cap_lines = [f"📄 {m.get('caption') or m.get('file_name') or 'Study Material'}"]
        if m.get("summary"):
            cap_lines.append(f"\n📝 സംഗ്രഹം:\n{m['summary']}")
        try:
            sr = requests.post(
                f"https://api.telegram.org/bot{token}/sendDocument",
                json={
                    "chat_id": chat_id,
                    "document": m["file_id"],
                    "caption": "\n".join(cap_lines)[:1000],
                },
                timeout=25,
            )
            if sr.status_code == 200 and sr.json().get("ok"):
                sent += 1
        except Exception:
            pass
    return sent


def student_help_text() -> str:
    return (
        "🎓 <b>TCU Study Bot കമാൻഡുകൾ:</b>\n\n"
        "• <code>/notes</code> — സെമസ്റ്റർ തിരിച്ച് PDF മെനു തുറക്കാൻ\n"
        "• <code>/quiz &lt;topic&gt;</code> — Interactive Quiz Poll (ഉദാ: <code>/quiz DBMS</code>)\n"
        "• <code>/mcq &lt;topic&gt;</code> — Multiple-choice ചോദ്യം\n"
        "• <code>/answer &lt;doubt&gt;</code> — വിഷയ സംശയത്തിന് ലളിതമായ മറുപടി\n"
        "• <code>/plan &lt;course / days&gt;</code> — സ്റ്റഡി പ്ലാൻ (ഉദാ: <code>/plan BCom S5 7 days</code>)\n\n"
        f"📚 Study material & WhatsApp groups:\n{STUDY_GROUP_LINK}"
    )
