"""Send rendered TCU PNG posters + Malayalam captions via official Meta WhatsApp Cloud API."""

from __future__ import annotations

import os
import time
from pathlib import Path

import requests

GRAPH_VERSION = os.environ.get("WHATSAPP_GRAPH_VERSION", "v21.0").strip() or "v21.0"


def is_whatsapp_configured() -> bool:
    return all(
        os.environ.get(k, "").strip()
        for k in ("WHATSAPP_ACCESS_TOKEN", "WHATSAPP_PHONE_NUMBER_ID", "WHATSAPP_TO")
    )


def _clean_phone(raw: str) -> str:
    return "".join(ch for ch in raw if ch.isdigit())


def _upload_media(image_path: Path, token: str, phone_number_id: str, max_retries: int = 3) -> str:
    url = f"https://graph.facebook.com/{GRAPH_VERSION}/{phone_number_id}/media"
    headers = {"Authorization": f"Bearer {token}"}
    last_exc: Exception | None = None

    for attempt in range(1, max_retries + 1):
        try:
            with open(image_path, "rb") as img:
                resp = requests.post(
                    url,
                    headers=headers,
                    data={"messaging_product": "whatsapp"},
                    files={"file": (image_path.name, img, "image/png")},
                    timeout=45,
                )
        except requests.RequestException as exc:
            last_exc = exc
            if attempt < max_retries:
                time.sleep(attempt * 3)
                continue
            raise RuntimeError(f"WhatsApp media upload failed after {max_retries} attempts: {type(exc).__name__}") from exc

        try:
            payload = resp.json()
        except Exception:
            payload = {"raw": resp.text[:300]}

        if resp.status_code >= 500 and attempt < max_retries:
            time.sleep(attempt * 3)
            continue

        if resp.status_code not in (200, 201) or "id" not in payload:
            err = payload.get("error", {}).get("message", payload) if isinstance(payload, dict) else payload
            raise RuntimeError(f"WhatsApp media upload error ({resp.status_code}): {err}")
        return str(payload["id"])

    raise RuntimeError(f"WhatsApp media upload failed: {last_exc}")


def send_photo_to_whatsapp(image_path: Path, caption: str, max_retries: int = 3) -> dict:
    """Upload PNG to WhatsApp Cloud API and send it as an image message with caption."""
    token = os.environ.get("WHATSAPP_ACCESS_TOKEN", "").strip()
    phone_number_id = os.environ.get("WHATSAPP_PHONE_NUMBER_ID", "").strip()
    to_number = _clean_phone(os.environ.get("WHATSAPP_TO", "").strip())

    if not token or not phone_number_id or not to_number:
        raise RuntimeError(
            "Missing WHATSAPP_ACCESS_TOKEN, WHATSAPP_PHONE_NUMBER_ID, or WHATSAPP_TO."
        )

    media_id = _upload_media(image_path, token, phone_number_id, max_retries=max_retries)
    url = f"https://graph.facebook.com/{GRAPH_VERSION}/{phone_number_id}/messages"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }
    body = {
        "messaging_product": "whatsapp",
        "to": to_number,
        "type": "image",
        "image": {
            "id": media_id,
            "caption": caption[:1020],
        },
    }

    last_exc: Exception | None = None
    for attempt in range(1, max_retries + 1):
        try:
            resp = requests.post(url, headers=headers, json=body, timeout=45)
        except requests.RequestException as exc:
            last_exc = exc
            if attempt < max_retries:
                time.sleep(attempt * 3)
                continue
            raise RuntimeError(f"WhatsApp send failed after {max_retries} attempts: {type(exc).__name__}") from exc

        try:
            payload = resp.json()
        except Exception:
            payload = {"raw": resp.text[:300]}

        if resp.status_code >= 500 and attempt < max_retries:
            time.sleep(attempt * 3)
            continue

        if resp.status_code not in (200, 201) or "messages" not in payload:
            err = payload.get("error", {}).get("message", payload) if isinstance(payload, dict) else payload
            raise RuntimeError(f"WhatsApp API error ({resp.status_code}): {err}")
        return payload

    raise RuntimeError(f"WhatsApp send failed: {last_exc}")
