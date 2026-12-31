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


def main(manifest_path: str) -> int:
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
        raise RuntimeError("GITHUB_REPOSITORY env var is required to build public image URL.")

    success_count = 0
    errors: List[str] = []
    for idx, entry in enumerate(entries, start=1):
        rel_path = entry["image_rel_path"].lstrip("/")
        image_url = f"https://raw.githubusercontent.com/{repo}/{branch}/{rel_path}"
        caption = entry["caption"]
        print(f"[{idx}/{len(entries)}] Publishing to Instagram: {rel_path}")
        try:
            media_id = publish_image_to_instagram(image_url, caption)
            print(f"Published to Instagram! Media ID: {media_id}")
            success_count += 1
        except Exception as exc:
            print(f"[WARN] Failed publishing {rel_path}: {exc}")
            errors.append(f"{rel_path}: {exc}")
        # Polite gap between posts
        if idx < len(entries):
            time.sleep(5)

    if errors and success_count == 0:
        raise RuntimeError(f"All Instagram posts failed: {'; '.join(errors)}")
    if errors:
        print(f"[WARN] Completed with {success_count}/{len(entries)} published; {len(errors)} failed.")
    return 0


if __name__ == "__main__":
    arg = sys.argv[1] if len(sys.argv) > 1 else "output/pending_ig.json"
    raise SystemExit(main(arg))
