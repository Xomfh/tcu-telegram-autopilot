"""Send rendered TCU PNG posters + Malayalam captions to Telegram with retry."""

from __future__ import annotations

import os
import time
from pathlib import Path

import requests


def send_photo_to_telegram(image_path: Path, caption: str, max_retries: int = 3) -> dict:
    """Upload a local PNG directly to Telegram via Bot API sendPhoto with retries."""
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        raise RuntimeError(
            "Missing TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID environment variables."
        )

    url = f"https://api.telegram.org/bot{token}/sendPhoto"
    # Telegram photo caption limit is 1024 chars
    safe_caption = caption[:1020]
    last_exc: Exception | None = None

    for attempt in range(1, max_retries + 1):
        try:
            with open(image_path, "rb") as img:
                resp = requests.post(
                    url,
                    data={"chat_id": chat_id, "caption": safe_caption},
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
