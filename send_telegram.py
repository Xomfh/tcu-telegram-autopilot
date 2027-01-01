"""Send rendered TCU PNG posters + Malayalam captions to one or more Telegram chats/channels."""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Iterable, List

import requests


def _send_single(token: str, target_chat_id: str, image_path: Path, safe_caption: str, max_retries: int = 3) -> dict:
    url = f"https://api.telegram.org/bot{token}/sendPhoto"
    last_exc: Exception | None = None
    use_html = "<a href=" in safe_caption

    for attempt in range(1, max_retries + 1):
        form_data = {"chat_id": target_chat_id, "caption": safe_caption}
        if use_html:
            form_data["parse_mode"] = "HTML"
        try:
            with open(image_path, "rb") as img:
                resp = requests.post(
                    url,
                    data=form_data,
                    files={"photo": (image_path.name, img, "image/png")},
                    timeout=45,
                )
        except requests.RequestException as exc:
            last_exc = exc
            if attempt < max_retries:
                wait_s = attempt * 3
                print(f"[WARN] Telegram network error on attempt {attempt}/{max_retries}, retrying in {wait_s}s...")
                time.sleep(wait_s)
                continue
            raise RuntimeError(f"Telegram connection failed after {max_retries} attempts: {type(exc).__name__}") from exc

        try:
            payload = resp.json()
        except Exception:
            payload = {"ok": False, "status_code": resp.status_code, "raw": resp.text[:300]}

        # If HTML parsing fails (e.g., caption length/entity quirk), fall back cleanly to plain text
        if use_html and resp.status_code == 400 and "entit" in str(payload).lower():
            import re as _re
            use_html = False
            safe_caption = _re.sub(r"<[^>]+>", "", safe_caption)[:1020]
            continue

        if resp.status_code >= 500 and attempt < max_retries:
            wait_s = attempt * 3
            print(f"[WARN] Telegram server error {resp.status_code}, retrying in {wait_s}s...")
            time.sleep(wait_s)
            continue

        if resp.status_code != 200 or not payload.get("ok"):
            desc = payload.get("description", payload)
            raise RuntimeError(f"Telegram API error ({resp.status_code}): {desc}")
        return payload

    raise RuntimeError(f"Telegram send failed: {last_exc}")


def send_photo_to_telegram(
    image_path: Path,
    caption: str,
    chat_ids: Iterable[str] | None = None,
    max_retries: int = 3,
) -> List[dict]:
    """Upload a local PNG directly to one or more Telegram chats/channels.

    If chat_ids is omitted, uses TELEGRAM_CHAT_ID (supports comma-separated IDs/usernames).
    Continues sending to remaining targets if one target fails (e.g. bot not yet Admin).
    """
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        raise RuntimeError("Missing TELEGRAM_BOT_TOKEN environment variable.")

    if chat_ids is None:
        raw = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
        targets = [c.strip() for c in raw.split(",") if c.strip()]
    else:
        targets = []
        seen = set()
        for c in chat_ids:
            cs = c.strip()
            if cs and cs not in seen:
                targets.append(cs)
                seen.add(cs)

    if not targets:
        raise RuntimeError("No Telegram target chat_id/channel configured.")

    # Never slice in the middle of an HTML <a> tag or URL
    if "<a href=" in caption:
        safe_caption = caption
    elif len(caption) > 1020:
        safe_caption = caption[:1020].rsplit("\n", 1)[0]
    else:
        safe_caption = caption
    results: List[dict] = []
    errors: List[str] = []

    for target in targets:
        # Mask purely numeric personal chat IDs in public logs, keep public @channel names readable
        label = target if target.startswith("@") else "personal_chat"
        try:
            res = _send_single(token, target, image_path, safe_caption, max_retries=max_retries)
            print(f"[INFO] Sent {image_path.name} to Telegram target: {label}")
            results.append(res)
        except Exception as exc:
            print(f"[WARN] Failed sending to Telegram target {label}: {exc}")
            errors.append(f"{label}: {exc}")

    if not results:
        raise RuntimeError(f"All Telegram targets failed — {'; '.join(errors)}")
    return results
