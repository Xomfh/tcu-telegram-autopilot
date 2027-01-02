"""Process owner-submitted news text or posters from personal Telegram DM.

How the owner uses it (ONLY TELEGRAM_CHAT_ID is allowed):
- Send any PHOTO (with optional caption) to the TCU Telegram Bot DM
- OR send text starting with `/post ` or `post:` (e.g. `/post നാളത്തെ പരീക്ഷ മാറ്റി!`)

`auto_reply.py` queues those drops into `state/custom_queue.json`.
`tcu_telegram_autopilot.yml` runs `python custom_post.py --process`, which:
1. Uses the uploaded photo OR renders a 1080x1440 TCU poster (with scannable QR code).
2. Sends the poster + Malayalam caption to matching Telegram channels (UG / PG / General).
3. Saves JPEG + 1080x1920 static Trial Reel MP4 to `published_images/` and appends to
   `output/pending_ig.json` so `send_instagram.py` posts Feed Poster + Trial Reel.
4. Builds & uploads a 16:9 YouTube Explainer video (NotebookLM primary -> make_yt_video fallback)
   with custom 1280x720 thumbnail and DMs the live Watch & Studio Monetization links back.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

import requests
from PIL import Image

from make_trial_reel import build_trial_reel_mp4
from render_tcu_poster import build_caption, render_update_poster
from run_autopilot import (
    IG_MANIFEST,
    OUTPUT_DIR,
    PUBLIC_IMG_DIR,
    classify_audience,
    get_telegram_targets,
)
from send_telegram import send_photo_to_telegram
from youtube_news_pack import (
    _maybe_render_and_upload_youtube,
    _notify_yt_uploaded,
    build_pack_files,
)

ROOT = Path(__file__).resolve().parent
QUEUE_FILE = ROOT / "state" / "custom_queue.json"
PROCESSED_FILE = ROOT / "state" / "custom_processed.json"
IST = timezone(timedelta(hours=5, minutes=30))


def load_queue() -> list[dict[str, Any]]:
    if not QUEUE_FILE.exists():
        return []
    try:
        data = json.loads(QUEUE_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def save_queue(items: list[dict[str, Any]]) -> None:
    QUEUE_FILE.parent.mkdir(parents=True, exist_ok=True)
    QUEUE_FILE.write_text(
        json.dumps(items, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def load_processed_ids() -> list[str]:
    if not PROCESSED_FILE.exists():
        return []
    try:
        data = json.loads(PROCESSED_FILE.read_text(encoding="utf-8"))
        return [str(x) for x in data] if isinstance(data, list) else []
    except Exception:
        return []


def save_processed_ids(ids: list[str], keep_last: int = 200) -> None:
    PROCESSED_FILE.parent.mkdir(parents=True, exist_ok=True)
    deduped = list(dict.fromkeys(str(x) for x in ids if x is not None and str(x).strip()))
    PROCESSED_FILE.write_text(
        json.dumps(deduped[-keep_last:], indent=2) + "\n",
        encoding="utf-8",
    )


def _guess_category(text: str) -> str:
    low = (text or "").lower()
    if any(k in low for k in (
        "തിരഞ്ഞെടുപ്പ്", "യൂണിയൻ", "വോട്ടെണ്ണൽ", "വോട്ടെടുപ്പ്", "സ്ഥാനാർഥി", "സ്ഥാനാർത്ഥി",
        "സീറ്റുകളിൽ", "എസ്.എഫ്.ഐ", "കെ.എസ്.യു", "എം.എസ്.എഫ്", "എ.ബി.വി.പി",
        "സെനറ്റ്", "സിൻഡിക്കേറ്റ്", "സമരം", "election", "union", "vote", "sfi", "ksu", "msf", "abvp",
    )):
        return "news"
    if any(k in low for k in ("postpone", "cancel", "മാറ്റി", "റദ്ദ")):
        return "postponement"
    if any(k in low for k in ("revaluat", "scrutiny", "പുനർമൂല്യ")):
        return "revaluation"
    if any(k in low for k in ("timetable", "time table", "ടൈംടേബിൾ")):
        return "timetable"
    if any(k in low for k in ("എന്ന് വരും", "പ്രതീക്ഷ", "സാധ്യത", "expected", "when will")):
        return "notification"
    if any(k in low for k in ("പരീക്ഷാഫലം", "റിസൾട്ട്", "results.uoc.ac.in", "exam result")):
        return "result"
    if any(k in low for k in ("result", "ഫലം")) and "പ്രഖ്യാപിക്കും" not in low:
        return "result"
    if any(k in low for k in ("notification", "നോട്ടിഫിക്കേഷൻ", "അറിയിപ്പ്")):
        return "notification"
    return "news"


def _download_telegram_photo(file_id: str, token: str, out_path: Path) -> bool:
    try:
        r = requests.get(
            f"https://api.telegram.org/bot{token}/getFile",
            params={"file_id": file_id},
            timeout=20,
        )
        p = r.json()
        fpath = (p.get("result") or {}).get("file_path")
        if r.status_code != 200 or not p.get("ok") or not fpath:
            print(f"[WARN] Telegram getFile failed for custom photo ({r.status_code})")
            return False
        fr = requests.get(f"https://api.telegram.org/file/bot{token}/{fpath}", timeout=45)
        if fr.status_code != 200 or not fr.content:
            print(f"[WARN] Telegram photo download failed ({fr.status_code})")
            return False
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(fr.content)
        return True
    except Exception as exc:
        print(f"[WARN] Telegram photo download error: {type(exc).__name__}")
        return False


def _extract_first_url(text: str) -> str:
    m = re.search(r"https?://\S+", text or "")
    return m.group(0).rstrip(".,;)") if m else "https://www.uoc.ac.in/"


def _notify_owner(token: str, chat_id: str, msg: str) -> None:
    if not token or not chat_id:
        return
    try:
        requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat_id, "text": msg, "disable_web_page_preview": True},
            timeout=15,
        )
    except Exception:
        pass


def _append_ig_manifest(entry: dict[str, Any]) -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    existing: list[dict[str, Any]] = []
    if IG_MANIFEST.exists():
        try:
            loaded = json.loads(IG_MANIFEST.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                existing = loaded
        except Exception:
            existing = []
    existing.append(entry)
    IG_MANIFEST.write_text(
        json.dumps(existing, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


PLATFORM_ORDER = ("tg", "ig", "yt")
_PLATFORM_TOKEN_MAP: dict[str, tuple[str, ...]] = {
    "all": PLATFORM_ORDER,
    "tg": ("tg",),
    "telegram": ("tg",),
    "ig": ("ig",),
    "insta": ("ig",),
    "instagram": ("ig",),
    "yt": ("yt",),
    "youtube": ("yt",),
}
_LEADING_PLATFORM_TOKEN_RE = re.compile(
    r"^((?:all|tg|telegram|ig|insta|instagram|yt|youtube)"
    r"(?:[,+/](?:all|tg|telegram|ig|insta|instagram|yt|youtube))*)([:,+]?)(?=\s|$)",
    flags=re.IGNORECASE,
)


def normalize_platforms(raw: Any) -> list[str]:
    chosen: set[str] = set()
    if isinstance(raw, str):
        items = re.split(r"[,+/\s]+", raw)
    elif isinstance(raw, (list, tuple, set)):
        items = [str(x) for x in raw]
    else:
        items = []
    for item in items:
        for p in _PLATFORM_TOKEN_MAP.get(item.strip().lower(), ()):
            chosen.add(p)
    ordered = [p for p in PLATFORM_ORDER if p in chosen]
    return ordered if ordered else list(PLATFORM_ORDER)


def format_platforms_label(platforms: list[str]) -> str:
    return " + ".join(p.upper() for p in normalize_platforms(platforms))


def _parse_platform_suffix(suffix: str) -> Optional[list[str]]:
    s = (suffix or "").lower()
    if not s:
        return None
    if s == "all":
        return list(PLATFORM_ORDER)
    if not re.fullmatch(r"(?:tg|ig|yt)+", s):
        return None
    return normalize_platforms(re.findall(r"(?:tg|ig|yt)", s))


def _consume_leading_platform_tokens(text: str) -> tuple[list[str], str, bool]:
    remaining = (text or "").lstrip()
    matched: list[str] = []
    while remaining:
        m = _LEADING_PLATFORM_TOKEN_RE.match(remaining)
        if not m:
            break
        raw_group, trail = m.group(1), m.group(2) or ""
        for tok in re.split(r"[,+/]", raw_group):
            if tok:
                matched.append(tok)
        remaining = remaining[m.end() :].lstrip(", \t\r\n")
        if trail == ":":
            break
    platforms = normalize_platforms(matched) if matched else list(PLATFORM_ORDER)
    return platforms, remaining.strip(), bool(matched)


def parse_owner_post_command(raw_text: str, raw_caption: str = "", has_photo: bool = False) -> Optional[dict[str, Any]]:
    text = (raw_text or "").strip()
    caption = (raw_caption or "").strip()

    # 1) Slash command: /post, /postall, /posttg, /postig, /postyt, /posttgig, /posttgyt, /postigyt, etc.
    slash_m = re.match(r"^/post([a-z]*)(?:@[A-Za-z0-9_]+)?(?:[:\s]\s*([\s\S]*))?$", text, flags=re.IGNORECASE)
    if slash_m:
        suffix = (slash_m.group(1) or "").lower()
        rest = (slash_m.group(2) or "").strip()
        suffix_platforms = _parse_platform_suffix(suffix) if suffix else None
        if suffix and not suffix_platforms:
            return None
        if suffix_platforms:
            return {
                "platforms": suffix_platforms,
                "text": re.sub(r"^:\s*", "", rest).strip(),
            }
        platforms, body, _ = _consume_leading_platform_tokens(rest)
        return {"platforms": platforms, "text": body}

    # 2) Text prefix: "post: <text>" or "post tg ig: <text>"
    colon_m = re.match(r"^post(?:\s+([a-z,+/\s]+?))?\s*:\s*([\s\S]*)$", text, flags=re.IGNORECASE)
    if colon_m:
        tag_part = (colon_m.group(1) or "").strip()
        body_part = (colon_m.group(2) or "").strip()
        if not tag_part:
            platforms, body, _ = _consume_leading_platform_tokens(body_part)
            return {"platforms": platforms, "text": body}
        tag_platforms, leftover, has_tags = _consume_leading_platform_tokens(tag_part)
        if has_tags and not leftover:
            return {"platforms": tag_platforms, "text": body_part}

    # 3) Photo upload (with optional /post ... or /posttgig caption)
    if has_photo:
        if caption:
            cap_cmd = parse_owner_post_command(caption, "", False)
            if cap_cmd is not None:
                return cap_cmd
        return {"platforms": list(PLATFORM_ORDER), "text": caption}

    return None


def process_item(entry: dict[str, Any], token: str, owner_chat_id: str) -> bool:
    now_ist = datetime.now(IST)
    today_str = now_ist.strftime("%Y-%m-%d")
    raw_text = (entry.get("text") or "").strip()
    photo_file_id = (entry.get("photo_file_id") or "").strip()
    raw_platforms = entry.get("platforms")
    defensive_cmd = parse_owner_post_command(raw_text, "", bool(photo_file_id)) if raw_text else None
    if defensive_cmd is not None and re.match(r"^(?:/post|post(?:\s+[a-z,+/\s]+)?\s*:)", raw_text, flags=re.IGNORECASE):
        raw_text = defensive_cmd["text"]
        if not raw_platforms:
            raw_platforms = defensive_cmd["platforms"]
    platforms = normalize_platforms(raw_platforms)
    want_tg = "tg" in platforms
    want_ig = "ig" in platforms
    want_yt = "yt" in platforms
    if not raw_text and not photo_file_id:
        return False

    digest_hash = hashlib.sha1(f"{entry.get('msg_id', '')}:{raw_text}:{photo_file_id}".encode("utf-8")).hexdigest()[:10]
    slug = f"custom_{now_ist.strftime('%Y%m%d_%H%M')}_{digest_hash}"
    title = raw_text.splitlines()[0][:240].strip() if raw_text else f"Calicut University Update ({today_str})"
    category = _guess_category(raw_text)
    url = _extract_first_url(raw_text)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    PUBLIC_IMG_DIR.mkdir(parents=True, exist_ok=True)
    png_path = OUTPUT_DIR / f"{slug}.png"
    jpg_path = PUBLIC_IMG_DIR / f"{slug}.jpg"
    trial_mp4 = PUBLIC_IMG_DIR / f"{slug}_trial.mp4"

    # 1) Render/save poster only when Telegram or Instagram is selected
    if want_tg or want_ig:
        if photo_file_id:
            tmp_dl = OUTPUT_DIR / f"{slug}_dl.jpg"
            ok = _download_telegram_photo(photo_file_id, token, tmp_dl)
            if not ok:
                _notify_owner(token, owner_chat_id, "⚠️ നിങ്ങൾ അയച്ച ഫോട്ടോ ഡൗൺലോഡ് ചെയ്യാനായില്ല — വീണ്ടും അയക്കൂ.")
                return False
            with Image.open(tmp_dl) as im:
                rgb = im.convert("RGB")
                rgb.save(png_path, format="PNG")
                rgb.save(jpg_path, format="JPEG", quality=94, optimize=True)
            tmp_dl.unlink(missing_ok=True)
        else:
            raw_no_stars = raw_text.replace("*", "").strip()
            lines = [ln.strip() for ln in raw_no_stars.splitlines() if ln.strip()]
            headline_override = ""
            if len(lines) >= 2 and 12 <= len(lines[0]) <= 110:
                headline_override = lines[0]
                body_src = re.sub(r"\s+", " ", " ".join(lines[1:])).strip()
            else:
                body_src = re.sub(r"\s+", " ", raw_no_stars).strip()
            if len(body_src) > 260:
                window = body_src[:260]
                sent_ends = [m.end() for m in re.finditer(r"[.!?]+(?=\s)", window) if m.end() >= 100]
                if sent_ends:
                    body_src = window[: sent_ends[-1]].strip()
                else:
                    body_src = window.rsplit(" ", 1)[0].strip(" ,:-.") + "..."
            render_update_poster(
                title=body_src,
                published_date=today_str,
                category=category,
                output_path=png_path,
                headline_override=headline_override,
            )
            with Image.open(png_path) as im:
                im.convert("RGB").save(jpg_path, format="JPEG", quality=94, optimize=True)

    # 2) Build captions
    clean_cap_text = raw_text.replace("*", "").strip()
    cap_source = clean_cap_text if (clean_cap_text and len(clean_cap_text) > 10) else "കാലിക്കറ്റ് യൂണിവേഴ്സിറ്റി പുതിയ അപ്ഡേറ്റ്!"

    # 3) Publish to Telegram channel(s) based on audience classification
    audience = classify_audience(raw_text or title)
    tg_status = "Skipped (തിരഞ്ഞെടുത്തില്ല)"
    if want_tg:
        tg_caption = build_caption(cap_source, today_str, category, url, max_chars=990, html_links=True)
        targets = get_telegram_targets(audience)
        tg_sent = 0
        for target in targets:
            try:
                send_photo_to_telegram(png_path, tg_caption, chat_ids=[target])
                tg_sent += 1
            except Exception as exc:
                print(f"[WARN] Custom post Telegram send failed for target: {exc}")
        tg_status = f"{tg_sent}/{len(targets)}"

    # 4) Queue Instagram Feed Poster + Static Trial Reel MP4
    ig_status = "Skipped (തിരഞ്ഞെടുത്തില്ല)"
    if want_ig:
        ig_caption = build_caption(cap_source, today_str, category, url, max_chars=2050, html_links=False)
        ig_entry: dict[str, Any] = {
            "item_id": slug,
            "image_rel_path": f"published_images/{slug}.jpg",
            "caption": ig_caption,
        }
        try:
            build_trial_reel_mp4(png_path, trial_mp4, headline=clean_cap_text or title, date_badge=today_str)
            ig_entry["video_rel_path"] = f"published_images/{slug}_trial.mp4"
        except Exception as exc:
            print(f"[WARN] Custom Trial Reel MP4 skipped ({type(exc).__name__}: {exc})")
        _append_ig_manifest(ig_entry)
        ig_status = "ക്യൂ ചെയ്തു (ഉടൻ പബ്ലിഷ് ആകും)"

    # 5) Build & upload 16:9 YouTube Explainer video (NotebookLM -> make_yt_video fallback)
    yt_status = "Skipped (തിരഞ്ഞെടുത്തില്ല)"
    if want_yt:
        yt_items = [
            {
                "category": category,
                "title": raw_text or title,
                "source": "TCU Update",
                "date": today_str,
                "url": url,
                "priority": "1",
            }
        ]
        yt_res: Optional[dict[str, str]] = None
        try:
            pack_dir = build_pack_files("instant", today_str, yt_items, slot_label="Custom Update")
            yt_res = _maybe_render_and_upload_youtube(
                pack_dir, "instant", today_str, yt_items, dry_run=False, slot_label="Custom Update"
            )
            if yt_res:
                _notify_yt_uploaded(yt_res, today_str, "instant", slot_label="Custom Update")
        except Exception as exc:
            print(f"[WARN] Custom post YouTube pipeline error ({type(exc).__name__}: {exc})")
        yt_status = "Uploaded ✅" if (yt_res and yt_res.get("video_id")) else "MP4/Pack DM-ൽ പരിശോധിക്കൂ"

    platform_label = format_platforms_label(platforms)
    status_lines = [
        f"✅ Custom Post പ്രോസസ് ചെയ്തു! [{platform_label}] ({audience.upper()})",
        f"• Telegram ചാനലുകൾ: {tg_status}",
        f"• Instagram (Feed Poster + Trial Reel): {ig_status}",
        f"• YouTube 16:9: {yt_status}",
    ]
    _notify_owner(token, owner_chat_id, "\n".join(status_lines))
    return True


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--has-pending", action="store_true", help="Write has_custom=true/false to GITHUB_OUTPUT")
    ap.add_argument("--process", action="store_true", help="Process queued owner posts across Telegram, IG & YouTube")
    args = ap.parse_args()

    queue = load_queue()
    processed_ids = load_processed_ids()
    processed_set = set(processed_ids)

    if args.has_pending:
        pending = [item for item in queue if str(item.get("msg_id") or "").strip() not in processed_set or not str(item.get("msg_id") or "").strip()]
        has = bool(pending)
        print(f"Custom queue pending items: {len(pending)} (total in file: {len(queue)})")
        gh_out = os.environ.get("GITHUB_OUTPUT")
        if gh_out:
            with open(gh_out, "a", encoding="utf-8") as gf:
                gf.write(f"has_custom={'true' if has else 'false'}\n")
        return 0

    if not args.process or not queue:
        return 0

    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    owner_chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token:
        print("[WARN] TELEGRAM_BOT_TOKEN missing — cannot process custom queue.")
        return 0

    remaining: list[dict[str, Any]] = []
    for item in queue:
        mid = str(item.get("msg_id") or "").strip()
        if mid and mid in processed_set:
            print(f"[INFO] Skipping already-processed custom post msg_id={mid}")
            continue
        try:
            ok = process_item(item, token, owner_chat_id)
            if ok:
                if mid:
                    processed_ids.append(mid)
                    processed_set.add(mid)
            else:
                remaining.append(item)
        except Exception as exc:
            print(f"[WARN] Custom post processing error ({type(exc).__name__}: {exc})")
            remaining.append(item)

    save_processed_ids(processed_ids)
    save_queue(remaining)
    print(f"[INFO] Custom queue processed. Remaining: {len(remaining)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
