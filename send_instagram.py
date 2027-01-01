"""Publish TCU 1080x1440 JPEG posters to Instagram via official Meta Graph API.

Supports optional collaborator invite (via INSTAGRAM_COLLABORATOR secret).
If Meta rejects the collaborator field (e.g. private account or unsupported
username), it automatically retries publishing without collaborators so the
post still goes live cleanly.
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from typing import List

import requests

GRAPH_VERSION = os.environ.get("INSTAGRAM_GRAPH_VERSION", "v21.0").strip() or "v21.0"


def is_instagram_configured() -> bool:
    return all(
        os.environ.get(k, "").strip()
        for k in ("INSTAGRAM_ACCESS_TOKEN", "INSTAGRAM_USER_ID")
    )


def _parse_collaborators() -> List[str]:
    raw = os.environ.get("INSTAGRAM_COLLABORATOR", "").strip()
    if not raw:
        return []
    users = [u.strip().lstrip("@") for u in raw.split(",") if u.strip().lstrip("@")]
    # Meta limits collab invites (keep max 3 to be safe)
    return users[:3]


def _parse_tag_users() -> List[str]:
    raw = os.environ.get("INSTAGRAM_TAG_USERS", "").strip()
    if not raw:
        return []
    users = [u.strip().lstrip("@") for u in raw.split(",") if u.strip().lstrip("@")]
    return users[:10]


def _wait_for_url(url: str, max_wait_s: int = 30) -> None:
    deadline = time.time() + max_wait_s
    while time.time() < deadline:
        try:
            r = requests.head(url, timeout=10, allow_redirects=True)
            if r.status_code == 200:
                return
        except requests.RequestException:
            pass
        time.sleep(2)
    raise RuntimeError(f"Public image URL was not reachable in time: {url}")


def _api_base(token: str) -> str:
    """Use graph.instagram.com for Instagram Login tokens (IG...), else graph.facebook.com."""
    if token.startswith("IG"):
        return f"https://graph.instagram.com/{GRAPH_VERSION}"
    return f"https://graph.facebook.com/{GRAPH_VERSION}"


def _create_container(
    ig_user_id: str,
    token: str,
    image_url: str,
    caption: str,
    collaborators: List[str],
    tag_users: List[str] | None = None,
) -> str:
    endpoint = f"{_api_base(token)}/{ig_user_id}/media"
    data = {
        "image_url": image_url,
        "caption": caption[:2200],
        "access_token": token,
    }
    if collaborators:
        data["collaborators"] = json.dumps(collaborators)
    if tag_users:
        tags_payload = [{"username": u, "x": 0.5, "y": 0.5} for u in tag_users]
        data["user_tags"] = json.dumps(tags_payload)

    resp = requests.post(endpoint, data=data, timeout=45)
    try:
        payload = resp.json()
    except Exception:
        payload = {"raw": resp.text[:300]}

    if resp.status_code not in (200, 201) or "id" not in payload:
        err = payload.get("error", {}).get("message", payload) if isinstance(payload, dict) else payload
        raise RuntimeError(f"Instagram container error ({resp.status_code}): {err}")
    return str(payload["id"])


def _wait_for_container(creation_id: str, token: str, max_wait_s: int = 60) -> None:
    endpoint = f"{_api_base(token)}/{creation_id}"
    deadline = time.time() + max_wait_s
    while time.time() < deadline:
        resp = requests.get(
            endpoint,
            params={"fields": "status_code,status", "access_token": token},
            timeout=20,
        )
        try:
            payload = resp.json()
        except Exception:
            payload = {}
        code = payload.get("status_code", "")
        if code in ("FINISHED", ""):
            return
        if code in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram container failed: {payload}")
        time.sleep(3)
    raise RuntimeError(f"Timed out waiting for Instagram container {creation_id}")


def _publish_container(ig_user_id: str, token: str, creation_id: str, max_retries: int = 4) -> str:
    endpoint = f"{_api_base(token)}/{ig_user_id}/media_publish"
    last_err: str | None = None
    for attempt in range(1, max_retries + 1):
        try:
            resp = requests.post(
                endpoint,
                data={"creation_id": creation_id, "access_token": token},
                timeout=45,
            )
            try:
                payload = resp.json()
            except Exception:
                payload = {"raw": resp.text[:300]}
            if resp.status_code in (200, 201) and "id" in payload:
                return str(payload["id"])
            err = payload.get("error", {}).get("message", payload) if isinstance(payload, dict) else payload
            last_err = f"Instagram publish error ({resp.status_code}): {err}"
            msg_low = str(err).lower()
            transient = (
                resp.status_code >= 500
                or "does not exist" in msg_low
                or "not ready" in msg_low
                or "try again" in msg_low
            )
            if transient and attempt < max_retries:
                wait_s = 3 + attempt * 2
                print(f"[WARN] Publish attempt {attempt}/{max_retries} hit transient error ({err}); retrying in {wait_s}s...")
                time.sleep(wait_s)
                continue
            raise RuntimeError(last_err)
        except requests.RequestException as exc:
            last_err = f"Instagram publish network error: {type(exc).__name__}"
            if attempt < max_retries:
                wait_s = 3 + attempt * 2
                print(f"[WARN] Publish network error on attempt {attempt}/{max_retries}; retrying in {wait_s}s...")
                time.sleep(wait_s)
                continue
            raise RuntimeError(last_err) from exc
    raise RuntimeError(last_err or "Instagram publish failed.")


def _resolve_ig_user_id(ig_user_id: str, token: str) -> str:
    """Resolve the real IG Business Account ID if the user pasted a FB Page ID or User ID."""
    base = _api_base(token)
    if token.startswith("IG"):
        try:
            r = requests.get(f"{base}/me", params={"fields": "id,username", "access_token": token}, timeout=20)
            p = r.json()
            if r.status_code == 200 and p.get("id"):
                if str(p["id"]) != ig_user_id:
                    print("[INFO] Resolved IG User ID via /me (Instagram Login token).")
                return str(p["id"])
        except Exception:
            pass
        return ig_user_id

    # 1) Check if supplied ID is actually a Facebook Page ID with a linked IG Business Account
    try:
        r = requests.get(
            f"{base}/{ig_user_id}",
            params={"fields": "id,instagram_business_account", "access_token": token},
            timeout=20,
        )
        p = r.json()
        linked = p.get("instagram_business_account", {}).get("id") if isinstance(p, dict) else None
        if linked:
            print("[INFO] Supplied INSTAGRAM_USER_ID was a Facebook Page ID — resolved linked IG Business Account.")
            return str(linked)
    except Exception:
        pass

    # 2) Try /me/accounts to find the first linked IG Business Account
    try:
        r = requests.get(
            f"{base}/me/accounts",
            params={"fields": "name,instagram_business_account", "access_token": token},
            timeout=20,
        )
        p = r.json()
        if r.status_code == 200 and isinstance(p, dict):
            pages = p.get("data", [])
            with_ig = [pg for pg in pages if pg.get("instagram_business_account", {}).get("id")]
            if with_ig:
                chosen = with_ig[0]
                resolved = str(chosen["instagram_business_account"]["id"])
                print(f"[INFO] Found {len(with_ig)} linked IG Business Account(s) via /me/accounts; using '{chosen.get('name', 'page')}'.")
                return resolved
            print(f"[WARN] /me/accounts returned {len(pages)} Facebook Page(s), but NONE have a linked instagram_business_account.")
        else:
            err = p.get("error", {}).get("message", p) if isinstance(p, dict) else p
            print(f"[WARN] /me/accounts check returned ({r.status_code}): {err}")
    except Exception as exc:
        print(f"[WARN] Could not auto-resolve IG account ID: {type(exc).__name__}")

    return ig_user_id


def _append_mentions(caption: str, tag_users: List[str]) -> str:
    if not tag_users:
        return caption
    missing = [f"@{u}" for u in tag_users if f"@{u.lower()}" not in caption.lower()]
    if not missing:
        return caption
    return f"{caption.rstrip()}\n\n{' '.join(missing)}"


def publish_image_to_instagram(image_url: str, caption: str) -> str:
    token = os.environ.get("INSTAGRAM_ACCESS_TOKEN", "").strip()
    ig_user_id = os.environ.get("INSTAGRAM_USER_ID", "").strip()
    if not token or not ig_user_id:
        raise RuntimeError("Missing INSTAGRAM_ACCESS_TOKEN or INSTAGRAM_USER_ID.")

    _wait_for_url(image_url)
    collaborators = _parse_collaborators()
    tag_users = _parse_tag_users()
    ig_caption = _append_mentions(caption, tag_users)

    # Resolve real IG Business Account ID up front when needed
    resolved_id = ig_user_id
    attempts = [(collaborators, tag_users)]
    if collaborators and tag_users:
        attempts.append((collaborators, []))
        attempts.append(([], tag_users))
    if collaborators or tag_users:
        attempts.append(([], []))

    creation_id = None
    last_exc: Exception | None = None
    for idx, (collab_try, tags_try) in enumerate(attempts):
        try:
            creation_id = _create_container(resolved_id, token, image_url, ig_caption, collab_try, tags_try)
            if collab_try or tags_try:
                print(f"[INFO] Created IG container with collab={collab_try}, tags={tags_try}")
            break
        except RuntimeError as exc:
            last_exc = exc
            msg = str(exc).lower()
            if idx == 0 and ("does not exist" in msg or "unsupported post request" in msg or "missing permissions" in msg):
                candidate = _resolve_ig_user_id(ig_user_id, token)
                if candidate != resolved_id:
                    resolved_id = candidate
                    # Retry immediately with resolved ID and full options
                    try:
                        creation_id = _create_container(resolved_id, token, image_url, ig_caption, collab_try, tags_try)
                        if collab_try or tags_try:
                            print(f"[INFO] Created IG container with collab={collab_try}, tags={tags_try}")
                        break
                    except RuntimeError as inner_exc:
                        last_exc = inner_exc
                        print(f"[WARN] Full options failed after ID resolve ({inner_exc}); trying fallback...")
                        continue
            print(f"[WARN] Attempt with collab={collab_try}, tags={tags_try} failed ({exc}); trying fallback...")

    if creation_id is None:
        raise last_exc or RuntimeError("Failed to create Instagram media container.")

    _wait_for_container(creation_id, token)
    media_id = _publish_container(resolved_id, token, creation_id)
    return media_id


def _trial_api_base(token: str) -> str:
    """Use v23.0 by default for Trial Reels (trial_params), configurable via env."""
    ver = os.environ.get("INSTAGRAM_TRIAL_GRAPH_VERSION", "v23.0").strip() or "v23.0"
    if token.startswith("IG"):
        return f"https://graph.instagram.com/{ver}"
    return f"https://graph.facebook.com/{ver}"


def publish_trial_reel_to_instagram(video_url: str, caption: str) -> str:
    """Publish a static vertical MP4 strictly as an Instagram Trial Reel.

    - NO collaborators, NO user_tags, NO @mentions appended.
    - NO share_to_feed flag.
    - NEVER falls back to publishing a normal Reel if Meta rejects trial_params.
    """
    token = os.environ.get("INSTAGRAM_ACCESS_TOKEN", "").strip()
    ig_user_id = os.environ.get("INSTAGRAM_USER_ID", "").strip()
    if not token or not ig_user_id:
        raise RuntimeError("Missing INSTAGRAM_ACCESS_TOKEN or INSTAGRAM_USER_ID.")

    _wait_for_url(video_url, max_wait_s=45)
    strategy = os.environ.get("INSTAGRAM_TRIAL_GRADUATION", "MANUAL").strip().upper() or "MANUAL"
    if strategy not in ("MANUAL", "SS_PERFORMANCE"):
        strategy = "MANUAL"

    base = _trial_api_base(token)
    resolved_id = ig_user_id
    data = {
        "media_type": "REELS",
        "video_url": video_url,
        "caption": caption[:2200],
        "trial_params": json.dumps({"graduation_strategy": strategy}),
        "access_token": token,
    }

    resp = requests.post(f"{base}/{resolved_id}/media", data=data, timeout=60)
    try:
        payload = resp.json()
    except Exception:
        payload = {"raw": resp.text[:400]}

    # Auto-resolve IG Business ID once if needed, keeping trial_params STRICTLY enabled!
    if (resp.status_code not in (200, 201) or "id" not in payload):
        err_msg = payload.get("error", {}).get("message", payload) if isinstance(payload, dict) else payload
        low = str(err_msg).lower()
        if "does not exist" in low or "unsupported post request" in low:
            candidate = _resolve_ig_user_id(ig_user_id, token)
            if candidate != resolved_id:
                resolved_id = candidate
                resp = requests.post(f"{base}/{resolved_id}/media", data=data, timeout=60)
                try:
                    payload = resp.json()
                except Exception:
                    payload = {"raw": resp.text[:400]}

    if resp.status_code not in (200, 201) or "id" not in payload:
        err = payload.get("error", {}).get("message", payload) if isinstance(payload, dict) else payload
        code = payload.get("error", {}).get("code", "") if isinstance(payload, dict) else ""
        raise RuntimeError(f"Trial Reel container rejected (HTTP {resp.status_code}, code={code}): {err}")

    creation_id = str(payload["id"])
    print(f"[INFO] Created Trial Reel container {creation_id} (strategy={strategy}, no collab, no tags).")
    # Video processing takes longer than images; wait up to 150s cleanly
    endpoint = f"{base}/{creation_id}"
    deadline = time.time() + 150
    while time.time() < deadline:
        r = requests.get(
            endpoint,
            params={"fields": "status_code,status", "access_token": token},
            timeout=20,
        )
        try:
            st = r.json()
        except Exception:
            st = {}
        sc = st.get("status_code", "")
        if sc in ("FINISHED", ""):
            break
        if sc in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Trial Reel container failed: {st}")
        time.sleep(5)
    else:
        raise RuntimeError(f"Timed out waiting for Trial Reel container {creation_id}")

    # Publish strictly using the same Trial Reel Graph version
    pub_endpoint = f"{base}/{resolved_id}/media_publish"
    pub_resp = requests.post(
        pub_endpoint,
        data={"creation_id": creation_id, "access_token": token},
        timeout=60,
    )
    try:
        pub_payload = pub_resp.json()
    except Exception:
        pub_payload = {"raw": pub_resp.text[:400]}
    if pub_resp.status_code not in (200, 201) or "id" not in pub_payload:
        err = pub_payload.get("error", {}).get("message", pub_payload) if isinstance(pub_payload, dict) else pub_payload
        raise RuntimeError(f"Trial Reel publish error ({pub_resp.status_code}): {err}")
    return str(pub_payload["id"])


def main(manifest_path: str, trial_only: bool = False) -> int:
    if not is_instagram_configured():
        print("Instagram secrets not set — skipping Instagram publish.")
        return 0

    mp = Path(manifest_path)
    if not mp.exists():
        print("No pending Instagram manifest found.")
        return 0

    entries = json.loads(mp.read_text(encoding="utf-8"))
    if not entries:
        print("No Instagram posts queued.")
        return 0

    repo = os.environ.get("GITHUB_REPOSITORY", "").strip()
    branch = os.environ.get("GITHUB_REF_NAME", "main").strip() or "main"
    if not repo:
        raise RuntimeError("GITHUB_REPOSITORY env var is required to build public media URL.")

    trial_enabled = os.environ.get("INSTAGRAM_TRIAL_REELS", "true").strip().lower() != "false"
    success_count = 0
    trial_success = 0
    errors: List[str] = []

    for idx, entry in enumerate(entries, start=1):
        caption = entry["caption"]

        # 1) Normal Feed Poster (WITH collaborator & tags — skipped in --trial-only mode)
        if not trial_only:
            rel_path = entry["image_rel_path"].lstrip("/")
            image_url = f"https://raw.githubusercontent.com/{repo}/{branch}/{rel_path}"
            print(f"[{idx}/{len(entries)}] Publishing Feed poster to Instagram: {rel_path}")
            try:
                media_id = publish_image_to_instagram(image_url, caption)
                print(f"Published Feed poster to Instagram! Media ID: {media_id}")
                success_count += 1
            except Exception as exc:
                print(f"[WARN] Failed publishing Feed poster {rel_path}: {exc}")
                errors.append(f"{rel_path}: {exc}")

        # 2) Separate Static Trial Reel (NO collab, NO tags, NO @mentions, strictly Trial Reel only!)
        video_rel = (entry.get("video_rel_path") or "").lstrip("/")
        if trial_enabled and video_rel:
            if not trial_only:
                time.sleep(6)
            video_url = f"https://raw.githubusercontent.com/{repo}/{branch}/{video_rel}"
            print(f"[{idx}/{len(entries)}] Publishing static Trial Reel (NO collab/tags): {video_rel}")
            try:
                reel_id = publish_trial_reel_to_instagram(video_url, caption)
                print(f"Published Instagram Trial Reel! Media ID: {reel_id}")
                trial_success += 1
            except Exception as exc:
                print(f"[WARN] Trial Reel skipped (did NOT post regular Reel) for {video_rel}: {exc}")
                if trial_only:
                    errors.append(f"{video_rel}: {exc}")

        if idx < len(entries):
            time.sleep(5)

    if trial_only:
        print(f"[INFO] Trial-only summary: {trial_success}/{len(entries)} Trial Reel(s) published.")
        if errors and trial_success == 0:
            raise RuntimeError(f"All Trial Reels failed: {'; '.join(errors)}")
        return 0

    if errors and success_count == 0:
        raise RuntimeError(f"All Instagram posts failed: {'; '.join(errors)}")
    if errors:
        print(f"[WARN] Completed with {success_count}/{len(entries)} Feed posts published; {len(errors)} failed.")
    return 0


if __name__ == "__main__":
    args = sys.argv[1:]
    trial_only_flag = "--trial-only" in args
    pos = [a for a in args if a != "--trial-only"]
    arg = pos[0] if pos else "output/pending_ig.json"
    raise SystemExit(main(arg, trial_only=trial_only_flag))
