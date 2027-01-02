"""Auto-reply to student doubts on:
1. Instagram Comments (requires instagram_manage_comments permission)
2. Instagram DMs (requires instagram_manage_messages + pages_messaging permissions)
3. Telegram Bot DMs & group questions (uses existing TELEGRAM_BOT_TOKEN)

Fails gracefully per channel if a Meta permission is missing, without ever
breaking the main autoposter or leaking secrets/personal IDs in public logs.
"""

from __future__ import annotations

import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import requests

from reply_engine import generate_reply, looks_like_question

ROOT = Path(__file__).resolve().parent
REPLIED_FILE = ROOT / "state" / "replied.json"
GRAPH_VERSION = os.environ.get("INSTAGRAM_GRAPH_VERSION", "v21.0").strip() or "v21.0"


def _load_state() -> dict[str, Any]:
    if not REPLIED_FILE.exists():
        return {"ig_comments": [], "ig_messages": [], "yt_comments": [], "tg_offset": 0}
    try:
        data = json.loads(REPLIED_FILE.read_text(encoding="utf-8"))
        return {
            "ig_comments": list(data.get("ig_comments", [])),
            "ig_messages": list(data.get("ig_messages", [])),
            "yt_comments": list(data.get("yt_comments", [])),
            "tg_offset": int(data.get("tg_offset", 0)),
        }
    except Exception:
        return {"ig_comments": [], "ig_messages": [], "yt_comments": [], "tg_offset": 0}


def _save_state(state: dict[str, Any]) -> None:
    REPLIED_FILE.parent.mkdir(parents=True, exist_ok=True)
    clean = {
        "ig_comments": state["ig_comments"][-500:],
        "ig_messages": state["ig_messages"][-500:],
        "yt_comments": state.get("yt_comments", [])[-500:],
        "tg_offset": int(state.get("tg_offset", 0)),
    }
    REPLIED_FILE.write_text(
        json.dumps(clean, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def _api_base(token: str) -> str:
    if token.startswith("IG"):
        return f"https://graph.instagram.com/{GRAPH_VERSION}"
    return f"https://graph.facebook.com/{GRAPH_VERSION}"


def _resolve_page_and_ig(token: str, fallback_ig_id: str) -> tuple[Optional[str], Optional[str], Optional[str]]:
    """Return (ig_user_id, page_id, page_access_token)."""
    base = _api_base(token)
    if token.startswith("IG"):
        try:
            r = requests.get(f"{base}/me", params={"fields": "id", "access_token": token}, timeout=20)
            p = r.json()
            if r.status_code == 200 and p.get("id"):
                return str(p["id"]), None, None
        except Exception:
            pass
        return fallback_ig_id or None, None, None

    try:
        r = requests.get(
            f"{base}/me/accounts",
            params={"fields": "id,name,access_token,instagram_business_account", "access_token": token},
            timeout=20,
        )
        p = r.json()
        if r.status_code == 200 and isinstance(p, dict):
            for pg in p.get("data", []):
                ig_id = pg.get("instagram_business_account", {}).get("id")
                if ig_id:
                    return str(ig_id), str(pg["id"]), pg.get("access_token") or token
    except Exception:
        pass
    return fallback_ig_id or None, None, None


def _is_within_24h(iso_ts: str) -> bool:
    if not iso_ts:
        return True
    try:
        dt = datetime.fromisoformat(iso_ts.replace("Z", "+00:00").replace("+0000", "+00:00"))
        age_s = (datetime.now(timezone.utc) - dt.astimezone(timezone.utc)).total_seconds()
        return 0 <= age_s <= 23.5 * 3600
    except Exception:
        return True


def handle_instagram_comments(state: dict[str, Any], token: str, ig_user_id: str, max_replies: int = 20) -> int:
    base = _api_base(token)
    replied = set(state["ig_comments"])
    count = 0

    try:
        mr = requests.get(
            f"{base}/{ig_user_id}/media",
            params={"fields": "id", "limit": 8, "access_token": token},
            timeout=20,
        )
        mp = mr.json()
        if mr.status_code != 200:
            err = mp.get("error", {}).get("message", mp) if isinstance(mp, dict) else mp
            print(f"[WARN] IG comments check skipped ({mr.status_code}): {err}")
            return 0
    except Exception as exc:
        print(f"[WARN] IG comments media fetch error: {type(exc).__name__}")
        return 0

    for media in mp.get("data", []):
        if count >= max_replies:
            break
        mid = media.get("id")
        if not mid:
            continue
        try:
            cr = requests.get(
                f"{base}/{mid}/comments",
                params={"fields": "id,text,from,timestamp,replies{from}", "limit": 25, "access_token": token},
                timeout=20,
            )
            cp = cr.json()
            if cr.status_code != 200:
                err = cp.get("error", {}).get("message", cp) if isinstance(cp, dict) else cp
                if "permission" in str(err).lower() or cr.status_code in (400, 403):
                    print(f"[WARN] IG comments read unavailable ({cr.status_code}): {err}")
                    return count
                continue
        except Exception:
            continue

        for c in cp.get("data", []):
            if count >= max_replies:
                break
            cid = str(c.get("id", ""))
            if not cid or cid in replied:
                continue
            from_id = str((c.get("from") or {}).get("id", ""))
            if from_id == ig_user_id:
                replied.add(cid)
                continue
            # Skip if our account already replied to this comment
            existing_replies = (c.get("replies") or {}).get("data", [])
            if any(str((rp.get("from") or {}).get("id", "")) == ig_user_id for rp in existing_replies):
                replied.add(cid)
                continue

            text = (c.get("text") or "").strip()
            if not looks_like_question(text):
                continue
            reply = generate_reply(text, force=False)
            if not reply:
                continue

            try:
                pr = requests.post(
                    f"{base}/{cid}/replies",
                    data={"message": reply[:1000], "access_token": token},
                    timeout=20,
                )
                pp = pr.json()
                if pr.status_code in (200, 201) and pp.get("id"):
                    replied.add(cid)
                    state["ig_comments"].append(cid)
                    count += 1
                    print(f"[INFO] Replied to IG comment ({count}/{max_replies})")
                    time.sleep(1.5)
                else:
                    err = pp.get("error", {}).get("message", pp) if isinstance(pp, dict) else pp
                    print(f"[WARN] IG comment reply failed ({pr.status_code}): {err}")
                    if "permission" in str(err).lower():
                        return count
            except Exception as exc:
                print(f"[WARN] IG comment reply error: {type(exc).__name__}")

    return count


def handle_instagram_dms(
    state: dict[str, Any],
    ig_user_id: str,
    page_id: Optional[str],
    page_token: Optional[str],
    max_replies: int = 15,
) -> int:
    if not page_id or not page_token:
        print("[INFO] IG DMs skipped (no linked Facebook Page token resolved).")
        return 0

    base = f"https://graph.facebook.com/{GRAPH_VERSION}"
    replied = set(state["ig_messages"])
    count = 0

    try:
        r = requests.get(
            f"{base}/{page_id}/conversations",
            params={
                "platform": "instagram",
                "fields": "id,updated_time,messages.limit(3){id,message,from,created_time}",
                "limit": 15,
                "access_token": page_token,
            },
            timeout=25,
        )
        p = r.json()
        if r.status_code != 200:
            err = p.get("error", {}).get("message", p) if isinstance(p, dict) else p
            print(f"[WARN] IG DMs check skipped ({r.status_code}): {err}")
            return 0
    except Exception as exc:
        print(f"[WARN] IG DMs fetch error: {type(exc).__name__}")
        return 0

    for conv in p.get("data", []):
        if count >= max_replies:
            break
        msgs = (conv.get("messages") or {}).get("data", [])
        if not msgs:
            continue
        newest = msgs[0]
        msg_id = str(newest.get("id", ""))
        if not msg_id or msg_id in replied:
            continue
        sender_id = str((newest.get("from") or {}).get("id", ""))
        if not sender_id or sender_id in (page_id, ig_user_id):
            continue
        if not _is_within_24h(newest.get("created_time", "")):
            continue
        text = (newest.get("message") or "").strip()
        if not text:
            continue
        reply = generate_reply(text, force=True)
        if not reply:
            continue

        try:
            sr = requests.post(
                f"{base}/{page_id}/messages",
                params={"access_token": page_token},
                json={
                    "recipient": {"id": sender_id},
                    "message": {"text": reply[:1000]},
                },
                timeout=20,
            )
            sp = sr.json()
            if sr.status_code in (200, 201) and sp.get("message_id"):
                replied.add(msg_id)
                state["ig_messages"].append(msg_id)
                count += 1
                print(f"[INFO] Replied to IG DM ({count}/{max_replies})")
                time.sleep(1.5)
            else:
                err = sp.get("error", {}).get("message", sp) if isinstance(sp, dict) else sp
                err_low = str(err).lower()
                if "(#10)" in err_low or "outside of allowed window" in err_low:
                    replied.add(msg_id)
                    state["ig_messages"].append(msg_id)
                    print("[INFO] Skipped old IG DM outside Meta's 24h reply window.")
                    continue
                print(f"[WARN] IG DM reply failed ({sr.status_code}): {err}")
                if "permission" in err_low:
                    return count
        except Exception as exc:
            print(f"[WARN] IG DM reply error: {type(exc).__name__}")

    return count


def handle_telegram_messages(state: dict[str, Any], token: str, max_replies: int = 20) -> int:
    offset = int(state.get("tg_offset", 0))
    params: dict[str, Any] = {"timeout": 0, "allowed_updates": json.dumps(["message"])}
    if offset > 0:
        params["offset"] = offset + 1

    try:
        r = requests.get(f"https://api.telegram.org/bot{token}/getUpdates", params=params, timeout=20)
        p = r.json()
        if r.status_code != 200 or not p.get("ok"):
            print(f"[WARN] Telegram getUpdates skipped ({r.status_code})")
            return 0
    except Exception as exc:
        print(f"[WARN] Telegram getUpdates error: {type(exc).__name__}")
        return 0

    updates = p.get("result", [])
    if not updates:
        return 0

    # On very first activation, advance offset cleanly so we don't spam replies to very old backlog messages
    if offset == 0 and len(updates) > 5:
        newest_id = max(int(u["update_id"]) for u in updates)
        state["tg_offset"] = newest_id
        print(f"[INFO] Initialized Telegram reply offset at {newest_id} (skipped old backlog).")
        return 0

    count = 0
    max_uid = offset
    for u in updates:
        uid = int(u.get("update_id", 0))
        if uid > max_uid:
            max_uid = uid
        msg = u.get("message") or {}
        if not msg or (msg.get("from") or {}).get("is_bot"):
            continue
        chat = msg.get("chat") or {}
        chat_id = chat.get("id")
        chat_type = chat.get("type", "private")
        msg_id = msg.get("message_id")
        if not chat_id:
            continue

        owner_chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
        raw_text = (msg.get("text") or "").strip()
        raw_caption = (msg.get("caption") or "").strip()
        photos = msg.get("photo") or []
        is_owner_dm = bool(owner_chat_id and chat_type == "private" and str(chat_id) == owner_chat_id)

        if is_owner_dm:
            low_t = raw_text.lower()
            if low_t in ("/posthelp", "/help"):
                help_msg = (
                    "📤 Custom Auto-Post (Telegram + Instagram Post & Trial Reel + YouTube 16:9):\n\n"
                    "1) പോസ്റ്റർ ആയി പബ്ലിഷ് ചെയ്യാൻ: ഏതെങ്കിലും ഫോട്ടോ (ആവശ്യമെങ്കിൽ ക്യാപ്ഷൻ സഹിതം) ഇവിടെ അയക്കുക.\n"
                    "2) വാർത്താ ടെക്സ്റ്റ് ആയി പബ്ലിഷ് ചെയ്യാൻ: ഇങ്ങനെ അയക്കുക:\n"
                    "/post നിങ്ങളുടെ വാർത്തയും ലിങ്കും ഇവിടെ\n\n"
                    "അടുത്ത ഓട്ടോമാറ്റിക് റണ്ണിൽ (≤15 മിനിറ്റ്) എല്ലാ പ്ലാറ്റ്ഫോമിലും പോസ്റ്റ് ആകും!"
                )
                try:
                    requests.post(
                        f"https://api.telegram.org/bot{token}/sendMessage",
                        json={"chat_id": chat_id, "text": help_msg, "reply_to_message_id": msg_id},
                        timeout=15,
                    )
                except Exception:
                    pass
                continue

            post_match = re.match(r"^(?:/post|post\s*:)\s*(.+)", raw_text, flags=re.IGNORECASE | re.DOTALL)
            if photos or post_match:
                q_file = ROOT / "state" / "custom_queue.json"
                queue: list[dict[str, Any]] = []
                if q_file.exists():
                    try:
                        loaded = json.loads(q_file.read_text(encoding="utf-8"))
                        if isinstance(loaded, list):
                            queue = loaded
                    except Exception:
                        queue = []
                entry: dict[str, Any] = {
                    "msg_id": msg_id,
                    "text": (post_match.group(1).strip() if post_match else raw_caption),
                    "photo_file_id": (photos[-1].get("file_id", "") if photos else ""),
                }
                queue.append(entry)
                q_file.parent.mkdir(parents=True, exist_ok=True)
                q_file.write_text(json.dumps(queue, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
                print(f"[INFO] Queued owner custom post (has_photo={bool(entry['photo_file_id'])}).")
                try:
                    requests.post(
                        f"https://api.telegram.org/bot{token}/sendMessage",
                        json={
                            "chat_id": chat_id,
                            "text": (
                                "✅ സ്വീകരിച്ചു! നിങ്ങളുടെ കസ്റ്റം പോസ്റ്റ് ക്യൂവിൽ ചേർത്തു.\n"
                                "അടുത്ത റണ്ണിൽ (≤15 മിനിറ്റ്) ഇത് Telegram, Instagram (Feed + Trial Reel), YouTube 16:9 വീഡിയോ എന്നിവയിലേക്ക് ഓട്ടോമാറ്റിക്കായി പബ്ലിഷ് ആകും!"
                            ),
                            "reply_to_message_id": msg_id,
                        },
                        timeout=15,
                    )
                except Exception:
                    pass
                continue

        text = raw_text
        if not text:
            continue

        if chat_type == "private":
            reply = generate_reply(text, force=True)
        else:
            if not looks_like_question(text):
                continue
            reply = generate_reply(text, force=False)

        if not reply or count >= max_replies:
            continue

        try:
            sr = requests.post(
                f"https://api.telegram.org/bot{token}/sendMessage",
                json={
                    "chat_id": chat_id,
                    "text": reply[:4000],
                    "reply_to_message_id": msg_id,
                    "disable_web_page_preview": False,
                },
                timeout=20,
            )
            sp = sr.json()
            if sr.status_code == 200 and sp.get("ok"):
                count += 1
                print(f"[INFO] Replied to Telegram {chat_type} message ({count}/{max_replies})")
                time.sleep(0.5)
        except Exception as exc:
            print(f"[WARN] Telegram reply error: {type(exc).__name__}")

    state["tg_offset"] = max_uid
    return count


YOUTUBE_CHANNEL_ID = "UCYChuvMXnfud0eDWH3Fdi7w"


def handle_youtube_comments(state: dict[str, Any], max_replies: int = 15) -> int:
    """Auto-reply to new YouTube channel comments using Gemini Search grounding.

    Requires OAuth scope `https://www.googleapis.com/auth/youtube.force-ssl` on YT_REFRESH_TOKEN.
    If the token only has `youtube.upload`, logs a clear INFO line and skips gracefully.
    """
    try:
        from upload_youtube import _get_access_token, is_youtube_configured
    except Exception:
        return 0
    if not is_youtube_configured():
        return 0

    try:
        access_token = _get_access_token()
    except Exception as exc:
        print(f"[INFO] YouTube comment auto-reply skipped (OAuth error: {type(exc).__name__}).")
        return 0

    headers = {"Authorization": f"Bearer {access_token}"}
    try:
        resp = requests.get(
            "https://www.googleapis.com/youtube/v3/commentThreads",
            params={
                "part": "snippet,replies",
                "allThreadsRelatedToChannelId": YOUTUBE_CHANNEL_ID,
                "maxResults": 30,
                "order": "time",
                "textFormat": "plainText",
            },
            headers=headers,
            timeout=20,
        )
    except Exception as exc:
        print(f"[WARN] YouTube commentThreads fetch error: {type(exc).__name__}")
        return 0

    if resp.status_code == 403:
        print(
            "[INFO] YouTube comment auto-reply skipped — add scope "
            "'https://www.googleapis.com/auth/youtube.force-ssl' to YT_REFRESH_TOKEN to enable it."
        )
        return 0
    if resp.status_code != 200:
        print(f"[WARN] YouTube commentThreads returned HTTP {resp.status_code}: {resp.text[:200]}")
        return 0

    replied_set = set(state.setdefault("yt_comments", []))
    count = 0
    for thread in resp.json().get("items", []):
        if count >= max_replies:
            break
        top = thread.get("snippet", {}).get("topLevelComment", {})
        cid = str(top.get("id", "")).strip()
        tsnip = top.get("snippet", {})
        author_cid = tsnip.get("authorChannelId", {}).get("value", "")
        text = (tsnip.get("textDisplay") or tsnip.get("textOriginal") or "").strip()

        if not cid or cid in replied_set or author_cid == YOUTUBE_CHANNEL_ID:
            continue
        # Skip if our own channel already replied inside this thread
        existing_replies = thread.get("replies", {}).get("comments", [])
        if any(
            rep.get("snippet", {}).get("authorChannelId", {}).get("value") == YOUTUBE_CHANNEL_ID
            for rep in existing_replies
        ):
            replied_set.add(cid)
            state["yt_comments"].append(cid)
            continue
        if not looks_like_question(text):
            continue

        reply = generate_reply(text, force=False)
        if not reply:
            continue

        try:
            pr = requests.post(
                "https://www.googleapis.com/youtube/v3/comments",
                params={"part": "snippet"},
                headers={**headers, "Content-Type": "application/json"},
                json={
                    "snippet": {
                        "parentId": cid,
                        "textOriginal": reply[:900],
                    }
                },
                timeout=20,
            )
            if pr.status_code in (200, 201):
                replied_set.add(cid)
                state["yt_comments"].append(cid)
                count += 1
                print(f"[INFO] Replied to YouTube comment ({count}/{max_replies})")
                time.sleep(0.8)
            elif pr.status_code == 403:
                print(
                    "[INFO] YouTube comment reply needs scope "
                    "'https://www.googleapis.com/auth/youtube.force-ssl' — stopping YT replies."
                )
                break
            else:
                print(f"[WARN] YouTube comment reply HTTP {pr.status_code}: {pr.text[:160]}")
        except Exception as exc:
            print(f"[WARN] YouTube comment reply error: {type(exc).__name__}")

    return count


def main() -> int:
    state = _load_state()
    ig_token = os.environ.get("INSTAGRAM_ACCESS_TOKEN", "").strip()
    ig_id_hint = os.environ.get("INSTAGRAM_USER_ID", "").strip()
    tg_token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()

    total = 0
    if ig_token:
        ig_id, page_id, page_token = _resolve_page_and_ig(ig_token, ig_id_hint)
        if ig_id:
            c_cnt = handle_instagram_comments(state, ig_token, ig_id)
            d_cnt = handle_instagram_dms(state, ig_id, page_id, page_token)
            print(f"[SUMMARY] Instagram replies — comments: {c_cnt}, DMs: {d_cnt}")
            total += c_cnt + d_cnt
    else:
        print("[INFO] INSTAGRAM_ACCESS_TOKEN not set — skipping IG auto-reply.")

    if tg_token:
        t_cnt = handle_telegram_messages(state, tg_token)
        print(f"[SUMMARY] Telegram replies: {t_cnt}")
        total += t_cnt
    else:
        print("[INFO] TELEGRAM_BOT_TOKEN not set — skipping Telegram auto-reply.")

    y_cnt = handle_youtube_comments(state)
    print(f"[SUMMARY] YouTube comment replies: {y_cnt}")
    total += y_cnt

    _save_state(state)
    print(f"[SUMMARY] Total auto-replies sent: {total}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
