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


def _guess_category(text: str) -> str:
    low = (text or "").lower()
    if any(k in low for k in ("postpone", "cancel", "മാറ്റി", "റദ്ദ")):
        return "postponement"
    if any(k in low for k in ("revaluat", "scrutiny", "പുനർമൂല്യ")):
        return "revaluation"
    if any(k in low for k in ("timetable", "time table", "ടൈംടേബിൾ")):
        return "timetable"
    if any(k in low for k in ("എന്ന് വരും", "പ്രതീക്ഷ", "സാധ്യത", "expected", "when will")):
        return "notification"
    if any(k in low for k in ("result", "ഫലം", "റിസൾട്ട്")):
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


def process_item(entry: dict[str, Any], token: str, owner_chat_id: str) -> bool:
    now_ist = datetime.now(IST)
    today_str = now_ist.strftime("%Y-%m-%d")
    raw_text = (entry.get("text") or "").strip()
    photo_file_id = (entry.get("photo_file_id") or "").strip()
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

    # 1) Use uploaded Telegram photo OR render official TCU QR poster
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
        clean_poster_text = re.sub(r"\s+", " ", raw_text.replace("*", "")).strip()
        if len(clean_poster_text) > 260:
            clean_poster_text = clean_poster_text[:260].rsplit(" ", 1)[0].strip(" ,:-.") + "..."
        render_update_poster(
            title=clean_poster_text,
            published_date=today_str,
            category=category,
            output_path=png_path,
        )
        with Image.open(png_path) as im:
            im.convert("RGB").save(jpg_path, format="JPEG", quality=94, optimize=True)

    # 2) Build captions
    clean_cap_text = raw_text.replace("*", "").strip()
    if clean_cap_text and len(clean_cap_text) > 10:
        tg_caption = build_caption(clean_cap_text, today_str, category, url, max_chars=990, html_links=True)
        ig_caption = build_caption(clean_cap_text, today_str, category, url, max_chars=2050, html_links=False)
    else:
        tg_caption = build_caption("കാലിക്കറ്റ് യൂണിവേഴ്സിറ്റി പുതിയ അപ്ഡേറ്റ്!", today_str, category, url, max_chars=990, html_links=True)
        ig_caption = build_caption("കാലിക്കറ്റ് യൂണിവേഴ്സിറ്റി പുതിയ അപ്ഡേറ്റ്!", today_str, category, url, max_chars=2050, html_links=False)

    # 3) Publish to Telegram channel(s) based on audience classification
    audience = classify_audience(raw_text or title)
    targets = get_telegram_targets(audience)
    tg_sent = 0
    for target in targets:
        try:
            send_photo_to_telegram(png_path, tg_caption, chat_ids=[target])
            tg_sent += 1
        except Exception as exc:
            print(f"[WARN] Custom post Telegram send failed for target: {exc}")

    # 4) Queue Instagram Feed Poster + Static Trial Reel MP4
    ig_entry: dict[str, Any] = {
        "item_id": slug,
        "image_rel_path": f"published_images/{slug}.jpg",
        "caption": ig_caption,
    }
    try:
        build_trial_reel_mp4(png_path, trial_mp4)
        ig_entry["video_rel_path"] = f"published_images/{slug}_trial.mp4"
    except Exception as exc:
        print(f"[WARN] Custom Trial Reel MP4 skipped ({type(exc).__name__}: {exc})")
    _append_ig_manifest(ig_entry)

    # 5) Build & upload 16:9 YouTube Explainer video (NotebookLM -> make_yt_video fallback)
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

    status_lines = [
        f"✅ Custom Post പ്രോസസ് ചെയ്തു! ({audience.upper()})",
        f"• Telegram ചാനലുകൾ: {tg_sent}/{len(targets)}",
        "• Instagram (Feed Poster + Trial Reel): ക്യൂ ചെയ്തു (ഉടൻ പബ്ലിഷ് ആകും)",
        f"• YouTube 16:9: {'Uploaded ✅' if (yt_res and yt_res.get('video_id')) else 'MP4/Pack DM-ൽ പരിശോധിക്കൂ'}",
    ]
    _notify_owner(token, owner_chat_id, "\n".join(status_lines))
    return True


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--has-pending", action="store_true", help="Write has_custom=true/false to GITHUB_OUTPUT")
    ap.add_argument("--process", action="store_true", help="Process queued owner posts across Telegram, IG & YouTube")
    args = ap.parse_args()

    queue = load_queue()
    if args.has_pending:
        has = bool(queue)
        print(f"Custom queue pending items: {len(queue)}")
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
        try:
            ok = process_item(item, token, owner_chat_id)
            if not ok:
                remaining.append(item)
        except Exception as exc:
            print(f"[WARN] Custom post processing error ({type(exc).__name__}: {exc})")
            remaining.append(item)

    save_queue(remaining)
    print(f"[INFO] Custom queue processed. Remaining: {len(remaining)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
