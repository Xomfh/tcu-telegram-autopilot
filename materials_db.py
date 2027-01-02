"""Free Telegram-native Study Material / PDF vault & fuzzy matcher (state/materials.json).

Stores ONLY permanent Telegram `file_id` references (unlimited free storage on Telegram servers,
zero cloud storage cost, zero GitHub repo bloat).

Owner adds PDFs by:
1) Sending/forwarding any PDF (or document) directly to the TCU Telegram Bot DM (TELEGRAM_CHAT_ID)
2) OR uploading/forwarding PDFs into a private Telegram storage channel set in TELEGRAM_MATERIALS_CHANNEL.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
MATERIALS_FILE = ROOT / "state" / "materials.json"

# Normalize common Malayalam & Manglish terms into searchable English equivalents
_SYNONYMS: list[tuple[str, str]] = [
    ("ക്യാപ്സൂൾ", "capsule"),
    ("എക്സാം", "exam"),
    ("നോട്ട്സ്", "notes note"),
    ("നോട്സ്", "notes note"),
    ("നോട്ട്", "notes note"),
    ("പിഡിഎഫ്", "pdf"),
    ("സിലബസ്", "syllabus"),
    ("ചോദ്യപേപ്പർ", "question paper pyq qp"),
    ("മോഡ്യൂൾ", "module"),
    ("ഒന്നാം", "1st sem1"),
    ("രണ്ടാം", "2nd sem2"),
    ("മൂന്നാം", "3rd sem3"),
    ("നാലാം", "4th sem4"),
    ("അഞ്ചാം", "5th sem5"),
    ("ആറാം", "6th sem6"),
    ("സെമസ്റ്റർ", "sem"),
    ("സെം", "sem"),
    ("എംബിഎ", "mba"),
    ("എംസിഎ", "mca"),
    ("എംകോം", "mcom"),
    ("എംഎസ്സി", "msc"),
    ("എംഎ", "ma"),
    ("ബികോം", "bcom"),
    ("ബിബിഎ", "bba"),
    ("ബിസിഎ", "bca"),
    ("ബിഎസ്സി", "bsc"),
    ("ബിഎ", "ba"),
    ("എൽഎൽബി", "llb"),
    ("ബിഎഡ്", "bed"),
    ("first", "1st"),
    ("second", "2nd"),
    ("third", "3rd"),
    ("fourth", "4th"),
    ("fifth", "5th"),
    ("sixth", "6th"),
    ("three", "3rd"),
    ("question paper", "pyq qp"),
    ("previous year", "pyq qp"),
]

_STOP_TOKENS = {
    "a", "an", "the", "is", "are", "in", "on", "at", "to", "for", "of", "and", "or",
    "any", "do", "you", "have", "please", "pls", "bro", "eda", "machane", "admin",
    "undo", "unda", "undoo", "venam", "kittumo", "tharu", "tharamo", "send", "share",
    "give", "me", "pdf", "file", "note", "notes", "sem", "semester", "exam", "study",
    "material", "materials", "calicut", "university", "uoc", "tcu",
    "ഉണ്ടോ", "കിട്ടുമോ", "തരുമോ", "വേണം", "അയക്കൂ", "പഠന",
}

_MATERIAL_INTENT_RE = re.compile(
    r"(capsule|ക്യാപ്സൂൾ|notes?|നോട്ട്|നോട്സ്|pyq|\bqp\b|question\s*paper|ചോദ്യപേപ്പർ|"
    r"syllabus|സിലബസ്|pdf|പിഡിഎഫ്|study\s*material|മെറ്റീരിയൽ|module|മോഡ്യൂൾ|handwritten|text\s*book|guide)",
    re.IGNORECASE,
)


def load_materials() -> list[dict[str, Any]]:
    if not MATERIALS_FILE.exists():
        return []
    try:
        data = json.loads(MATERIALS_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def save_materials(items: list[dict[str, Any]]) -> None:
    MATERIALS_FILE.parent.mkdir(parents=True, exist_ok=True)
    MATERIALS_FILE.write_text(
        json.dumps(items[-2000:], indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def _normalize_text(text: str) -> str:
    low = (text or "").lower()
    # Normalize dotted degree names (B.Com -> bcom, M.Sc -> msc, B.Ed -> bed, LL.B -> llb)
    low = re.sub(r"\bb\.?\s*com\b", "bcom", low)
    low = re.sub(r"\bm\.?\s*com\b", "mcom", low)
    low = re.sub(r"\bb\.?\s*sc\b", "bsc", low)
    low = re.sub(r"\bm\.?\s*sc\b", "msc", low)
    low = re.sub(r"\bb\.?\s*b\.?\s*a\b", "bba", low)
    low = re.sub(r"\bm\.?\s*b\.?\s*a\b", "mba", low)
    low = re.sub(r"\bb\.?\s*c\.?\s*a\b", "bca", low)
    low = re.sub(r"\bm\.?\s*c\.?\s*a\b", "mca", low)
    low = re.sub(r"\bb\.?\s*ed\b", "bed", low)
    low = re.sub(r"\bll\.?\s*b\b", "llb", low)
    # Normalize semester patterns like "sem 3" / "s3" / "3 sem" -> "3rd"
    low = re.sub(r"\b(?:sem|s)\s*1\b|\b1\s*sem\b", "1st", low)
    low = re.sub(r"\b(?:sem|s)\s*2\b|\b2\s*sem\b", "2nd", low)
    low = re.sub(r"\b(?:sem|s)\s*3\b|\b3\s*sem\b", "3rd", low)
    low = re.sub(r"\b(?:sem|s)\s*4\b|\b4\s*sem\b", "4th", low)
    low = re.sub(r"\b(?:sem|s)\s*5\b|\b5\s*sem\b", "5th", low)
    low = re.sub(r"\b(?:sem|s)\s*6\b|\b6\s*sem\b", "6th", low)
    # Strip separators in filenames like "_" and "-"
    low = re.sub(r"[_\-./\\|()]+", " ", low)
    for src, dst in _SYNONYMS:
        if src in low:
            low = low.replace(src, f" {dst} ")
    return re.sub(r"\s+", " ", low).strip()


def extract_tokens(text: str) -> set[str]:
    norm = _normalize_text(text)
    raw = re.findall(r"[a-z0-9\u0d00-\u0d7f]+", norm)
    return {t for t in raw if len(t) >= 2 and t not in _STOP_TOKENS}


def add_material(
    file_id: str,
    file_name: str,
    caption: str,
    file_unique_id: str = "",
    summary: str = "",
    source_url: str = "",
) -> tuple[bool, dict[str, Any]]:
    """Save a Telegram document reference in state/materials.json (deduped by file_unique_id/file_id)."""
    items = load_materials()
    uid = file_unique_id or file_id
    for existing in items:
        if (uid and existing.get("file_unique_id") == uid) or existing.get("file_id") == file_id:
            changed = False
            if caption and not existing.get("caption"):
                existing["caption"] = caption.strip()
                existing["tokens"] = sorted(extract_tokens(f"{file_name} {caption}"))
                changed = True
            if summary and not existing.get("summary"):
                existing["summary"] = summary.strip()[:500]
                changed = True
            if changed:
                save_materials(items)
            return False, existing

    label = caption.strip() or re.sub(r"\.[A-Za-z0-9]{2,5}$", "", file_name or "Study Material").replace("_", " ").strip()
    tokens = sorted(extract_tokens(f"{file_name} {caption} {summary}"))
    record: dict[str, Any] = {
        "file_id": file_id,
        "file_unique_id": uid,
        "file_name": file_name or "document.pdf",
        "caption": label[:300],
        "summary": (summary or "").strip()[:500],
        "source_url": (source_url or "").strip(),
        "tokens": tokens,
    }
    items.append(record)
    save_materials(items)
    return True, record


def wants_material(text: str) -> bool:
    return bool(_MATERIAL_INTENT_RE.search(text or ""))


def find_matching_materials(query: str, max_results: int = 3) -> list[dict[str, Any]]:
    """Return top matching stored Telegram PDFs for a student query."""
    if not query or not wants_material(query):
        return []
    items = load_materials()
    if not items:
        return []

    q_tokens = extract_tokens(query)
    if not q_tokens:
        return []

    sem_tokens = {"1st", "2nd", "3rd", "4th", "5th", "6th"}
    degree_tokens = {"mba", "mca", "mcom", "msc", "ma", "bcom", "bba", "bca", "bsc", "ba", "llb", "bed"}
    q_sems = q_tokens & sem_tokens
    q_degrees = q_tokens & degree_tokens

    scored: list[tuple[float, dict[str, Any]]] = []
    for it in items:
        it_tokens = set(it.get("tokens") or extract_tokens(f"{it.get('file_name', '')} {it.get('caption', '')}"))
        overlap = q_tokens & it_tokens
        if not overlap:
            continue
        it_sems = it_tokens & sem_tokens
        it_degrees = it_tokens & degree_tokens
        if q_sems and it_sems and not (q_sems & it_sems):
            continue
        if q_degrees and it_degrees and not (q_degrees & it_degrees):
            continue

        score = float(len(overlap))
        score += 1.5 * len(overlap & degree_tokens)
        score += 1.2 * len(overlap & sem_tokens)
        if "capsule" in overlap:
            score += 1.2
        min_needed = 2 if len(q_tokens) >= 2 else 1
        if len(overlap) >= min_needed:
            scored.append((score, it))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [it for _, it in scored[:max_results]]


def _is_official_uoc_url(url: str) -> bool:
    from urllib.parse import urlparse

    try:
        host = (urlparse(url).hostname or "").lower()
        return host == "uoc.ac.in" or host.endswith(".uoc.ac.in")
    except Exception:
        return False


def find_official_uoc_pdf(query: str) -> dict[str, str] | None:
    """Search live official *.uoc.ac.in portal updates for a matching downloadable PDF."""
    if not query or not wants_material(query):
        return None
    q_tokens = extract_tokens(query)
    if not q_tokens:
        return None

    try:
        from fetch_cu_updates import fetch_all_updates

        updates = fetch_all_updates()
    except Exception:
        return None

    sem_tokens = {"1st", "2nd", "3rd", "4th", "5th", "6th"}
    degree_tokens = {"mba", "mca", "mcom", "msc", "ma", "bcom", "bba", "bca", "bsc", "ba", "llb", "bed"}
    q_sems = q_tokens & sem_tokens
    q_degrees = q_tokens & degree_tokens

    best: tuple[float, dict[str, str]] | None = None
    for u in updates:
        u_url = (u.url or "").strip()
        if not u_url or ".pdf" not in u_url.lower() or not _is_official_uoc_url(u_url):
            continue
        it_tokens = extract_tokens(u.title)
        overlap = q_tokens & it_tokens
        if not overlap:
            continue
        it_sems = it_tokens & sem_tokens
        it_degrees = it_tokens & degree_tokens
        if q_sems and it_sems and not (q_sems & it_sems):
            continue
        if q_degrees and it_degrees and not (q_degrees & it_degrees):
            continue
        if len(overlap) < 2:
            continue
        score = float(len(overlap)) + 1.5 * len(overlap & degree_tokens) + 1.2 * len(overlap & sem_tokens)
        cand = {
            "title": u.title,
            "url": u_url,
            "source": u.source,
            "date": u.published_date or "",
        }
        if best is None or score > best[0]:
            best = (score, cand)
    return best[1] if best else None


def summarize_pdf_malayalam(pdf_bytes: bytes | None, title: str) -> str:
    """Summarize PDF contents in 2-3 short, simple Malayalam lines using Gemini Flash."""
    import base64
    import os
    import requests

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return ""

    try:
        from reply_engine import _get_gemini_models

        models = _get_gemini_models(api_key)
    except Exception:
        models = ["gemini-3-flash-preview"]

    prompt = (
        f"ഈ Calicut University PDF ('{title[:180]}') വിദ്യാർത്ഥികൾക്കായി 2-3 ചെറിയ, ലളിതമായ മലയാളം വരികളിൽ "
        "സംഗ്രഹിക്കുക (എന്തിനെക്കുറിച്ചാണ്, പ്രധാന തീയതികൾ/വിഷയങ്ങൾ/ശ്രദ്ധിക്കേണ്ട കാര്യം). "
        "PDF-ൽ ഇല്ലാത്ത ഒന്നും സ്വന്തമായി ചേർക്കരുത്."
    )
    parts: list[dict[str, Any]] = []
    if pdf_bytes and len(pdf_bytes) <= 4 * 1024 * 1024:
        parts.append(
            {
                "inline_data": {
                    "mime_type": "application/pdf",
                    "data": base64.b64encode(pdf_bytes).decode("ascii"),
                }
            }
        )
    parts.append({"text": prompt})

    for model in models[:3]:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        try:
            r = requests.post(
                url,
                json={
                    "contents": [{"role": "user", "parts": parts}],
                    "generationConfig": {"temperature": 0.2, "maxOutputTokens": 200},
                },
                timeout=30,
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
                return txt[:480]
        except Exception:
            continue
    return ""


def download_official_pdf(pdf_url: str, fallback_title: str, max_mb: int = 20) -> tuple[Path | None, str]:
    """Safely download a *.uoc.ac.in PDF and return (local_path, malayalam_summary)."""
    import hashlib
    import requests
    from urllib.parse import quote

    if not _is_official_uoc_url(pdf_url):
        return None, ""
    safe_url = quote(pdf_url.strip(), safe=":/?&=+#%._-~@!$,;*'").replace("(", "%28").replace(")", "%29")
    verify_ssl = "cdoe.uoc.ac.in" not in safe_url and "sde.uoc.ac.in" not in safe_url
    try:
        r = requests.get(safe_url, headers={"User-Agent": "Mozilla/5.0"}, timeout=30, verify=verify_ssl)
        if r.status_code != 200 or not r.content:
            return None, ""
        if len(r.content) > max_mb * 1024 * 1024:
            return None, ""
        if not (r.content[:5] == b"%PDF-" or "pdf" in (r.headers.get("Content-Type") or "").lower()):
            return None, ""
        tmp_dir = ROOT / "output" / "pdf_cache"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        fname = f"uoc_{hashlib.sha1(safe_url.encode('utf-8')).hexdigest()[:10]}.pdf"
        out_path = tmp_dir / fname
        out_path.write_bytes(r.content)
        summary = summarize_pdf_malayalam(r.content, fallback_title)
        return out_path, summary
    except Exception:
        return None, ""
