"""Upload 1280x720 (16:9) landscape videos + custom thumbnails to YouTube Data API v3.

Uses pure requests (zero heavy Google SDK dependency):
- Secrets required: YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN
- Optional secret: YT_PRIVACY_STATUS ('private' default so owner can enable Monetization
  in YouTube Studio before publishing, OR 'public' for instant auto-publish!)
- Marks AI-generated/synthetic content disclosure (`containsSyntheticMedia: True`)
  plus adds a clear disclosure line in the video description.

Honest API boundary:
Standard YouTube Partner Program channels cannot toggle Monetization or mid-roll ads
via the public YouTube Data API. After uploading, this returns the exact one-tap
YouTube Studio monetization URL so the owner can turn Monetization ON and publish.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

import requests

TOKEN_URL = "https://oauth2.googleapis.com/token"
UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/videos"
THUMB_URL = "https://www.googleapis.com/upload/youtube/v3/thumbnails/set"


def is_youtube_configured() -> bool:
    return bool(
        os.environ.get("YT_CLIENT_ID", "").strip()
        and os.environ.get("YT_CLIENT_SECRET", "").strip()
        and os.environ.get("YT_REFRESH_TOKEN", "").strip()
    )


from urllib.parse import unquote

def _clean_secret(name: str, unquote_val: bool = False) -> str:
    val = os.environ[name].strip().strip('"').strip("'")
    if unquote_val and "%" in val:
        val = unquote(val)
    return val.strip()


def _get_access_token() -> str:
    resp = requests.post(
        TOKEN_URL,
        data={
            "client_id": _clean_secret("YT_CLIENT_ID"),
            "client_secret": _clean_secret("YT_CLIENT_SECRET"),
            "refresh_token": _clean_secret("YT_REFRESH_TOKEN", unquote_val=True),
            "grant_type": "refresh_token",
        },
        timeout=20,
    )
    data = resp.json()
    if resp.status_code != 200 or not data.get("access_token"):
        code = data.get("error") or resp.status_code
        desc = data.get("error_description") or ""
        raise RuntimeError(f"YouTube OAuth token refresh failed ({code}): {desc}".strip())
    return str(data["access_token"])


def _start_resumable_upload(
    access_token: str,
    title: str,
    description: str,
    tags: list[str],
    privacy_status: str,
    file_size: int,
    include_synthetic_flag: bool = True,
    include_location: bool = True,
) -> requests.Response:
    status_obj: dict[str, object] = {
        "privacyStatus": privacy_status,
        "selfDeclaredMadeForKids": False,
    }
    if include_synthetic_flag:
        status_obj["containsSyntheticMedia"] = True

    metadata: dict[str, object] = {
        "snippet": {
            "title": title[:99],
            "description": description[:4900],
            "tags": [t.strip() for t in tags if t.strip()][:25],
            "categoryId": "27",  # Education
            "defaultLanguage": "ml",
            "defaultAudioLanguage": "ml",
        },
        "status": status_obj,
    }
    parts = "snippet,status"
    if include_location:
        metadata["recordingDetails"] = {
            "locationDescription": "University of Calicut, Thenhipalam, Kerala",
        }
        parts = "snippet,status,recordingDetails"

    return requests.post(
        UPLOAD_URL,
        params={"uploadType": "resumable", "part": parts},
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json; charset=UTF-8",
            "X-Upload-Content-Length": str(file_size),
            "X-Upload-Content-Type": "video/mp4",
        },
        json=metadata,
        timeout=30,
    )


def _ensure_video_location(
    access_token: str,
    video_id: str,
    location_desc: str = "University of Calicut, Thenhipalam, Kerala",
) -> bool:
    """Explicitly apply & verify recordingDetails.locationDescription via videos.update."""
    try:
        resp = requests.put(
            "https://www.googleapis.com/youtube/v3/videos",
            params={"part": "recordingDetails"},
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json; charset=UTF-8",
            },
            json={
                "id": video_id,
                "recordingDetails": {"locationDescription": location_desc},
            },
            timeout=20,
        )
        if resp.status_code in (200, 201):
            saved = (resp.json().get("recordingDetails") or {}).get("locationDescription", "")
            print(f"[INFO] YouTube location saved via API: {saved!r}")
            return bool(saved)
        print(f"[WARN] YouTube location update returned HTTP {resp.status_code}: {resp.text[:200]}")
    except Exception as exc:
        print(f"[WARN] YouTube location update error: {type(exc).__name__}")
    return False


def upload_video_to_youtube(
    video_path: Path,
    title: str,
    description: str,
    tags: list[str],
    thumbnail_path: Optional[Path] = None,
    privacy_status: Optional[str] = None,
) -> dict[str, str]:
    video_path = Path(video_path)
    if not video_path.exists():
        raise FileNotFoundError(f"Video not found: {video_path}")

    privacy = (privacy_status or os.environ.get("YT_PRIVACY_STATUS", "public")).strip().lower()
    if privacy not in ("private", "unlisted", "public"):
        privacy = "public"

    # Append clear AI disclosure to description
    ai_note = (
        "\n\nℹ️ AI Disclosure: ഈ വീഡിയോയിലെ മലയാളം ശബ്ദവിവരണവും (voiceover) "
        "ന്യൂസ് ഗ്രാഫിക്സും AI സഹായത്തോടെ തയ്യാറാക്കിയതാണ്; വാർത്താ വിവരങ്ങൾ ഔദ്യോഗിക "
        "University of Calicut പോർട്ടലുകളിലും വിശ്വസ്ത വാർത്താ മാധ്യമങ്ങളിലും നിന്നുള്ളവയാണ്."
    )
    if "AI Disclosure:" not in description:
        description = (description.strip() + ai_note)[:4900]

    access_token = _get_access_token()
    file_size = video_path.stat().st_size

    init_resp = _start_resumable_upload(
        access_token, title, description, tags, privacy, file_size,
        include_synthetic_flag=True, include_location=True,
    )
    # Fallback cleanly if API rejects optional newer fields — always log loudly!
    if init_resp.status_code == 400 and ("synthetic" in init_resp.text.lower() or "recording" in init_resp.text.lower() or "location" in init_resp.text.lower()):
        use_syn = "synthetic" not in init_resp.text.lower()
        use_loc = "recording" not in init_resp.text.lower() and "location" not in init_resp.text.lower()
        print(f"[WARN] YouTube upload init rejected optional fields (syn={use_syn}, loc={use_loc}): {init_resp.text[:220]}")
        init_resp = _start_resumable_upload(
            access_token, title, description, tags, privacy, file_size,
            include_synthetic_flag=use_syn, include_location=use_loc,
        )

    if init_resp.status_code not in (200, 201):
        raise RuntimeError(f"YouTube upload init failed ({init_resp.status_code}): {init_resp.text[:300]}")

    upload_url = init_resp.headers.get("Location")
    if not upload_url:
        raise RuntimeError("YouTube API did not return a resumable upload Location header.")

    with video_path.open("rb") as vf:
        put_resp = requests.put(
            upload_url,
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "video/mp4",
                "Content-Length": str(file_size),
            },
            data=vf,
            timeout=300,
        )
    if put_resp.status_code not in (200, 201):
        raise RuntimeError(f"YouTube video upload failed ({put_resp.status_code}): {put_resp.text[:300]}")

    vid_data = put_resp.json()
    video_id = str(vid_data.get("id", ""))
    if not video_id:
        raise RuntimeError("YouTube upload succeeded without returning a video ID.")

    # Ensure & verify recordingDetails.locationDescription is actually persisted on the video
    loc_ok = _ensure_video_location(access_token, video_id)

    thumb_ok = False
    if thumbnail_path and Path(thumbnail_path).exists():
        try:
            t_bytes = Path(thumbnail_path).read_bytes()
            t_resp = requests.post(
                THUMB_URL,
                params={"videoId": video_id},
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Content-Type": "image/png",
                },
                data=t_bytes,
                timeout=60,
            )
            thumb_ok = t_resp.status_code in (200, 201)
            if not thumb_ok:
                print(f"[WARN] YouTube thumbnail upload returned {t_resp.status_code}: {t_resp.text[:200]}")
        except Exception as exc:
            print(f"[WARN] YouTube thumbnail upload error: {type(exc).__name__}")

    return {
        "video_id": video_id,
        "watch_url": f"https://www.youtube.com/watch?v={video_id}",
        "studio_url": f"https://studio.youtube.com/video/{video_id}/edit",
        "monetization_url": f"https://studio.youtube.com/video/{video_id}/monetization",
        "privacy": privacy,
        "thumbnail_uploaded": "true" if thumb_ok else "false",
        "location_set": "true" if loc_ok else "false",
    }
