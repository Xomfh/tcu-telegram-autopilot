"""Send rendered TCU PNG posters + Malayalam captions to Telegram."""

from __future__ import annotations

import os
from pathlib import Path

import requests


def send_photo_to_telegram(image_path: Path, caption: str) -> dict:
    """Upload a local PNG directly to Telegram via Bot API sendPhoto."""
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        raise RuntimeError(
            "Missing TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID environment variables."
        )

    url = f"https://api.telegram.org/bot{token}/sendPhoto"
    # Telegram photo caption limit is 1024 chars
    safe_caption = caption[:1020]
    with open(image_path, "rb") as img:
        resp = requests.post(
            url,
            data={"chat_id": chat_id, "caption": safe_caption},
            files={"photo": (image_path.name, img, "image/png")},
            timeout=30,
        )
    try:
        payload = resp.json()
    except Exception:
        payload = {"ok": False, "status_code": resp.status_code, "raw": resp.text[:300]}
    if resp.status_code != 200 or not payload.get("ok"):
        desc = payload.get("description", payload)
        raise RuntimeError(f"Telegram API error ({resp.status_code}): {desc}")
    return payload
