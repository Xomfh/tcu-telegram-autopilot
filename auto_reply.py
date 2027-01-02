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
        return {"ig_comments": [], "ig_messages": [], "ig_dm_pending": {}, "yt_comments": [], "tg_offset": 0}
    try:
        data = json.loads(REPLIED_FILE.read_text(encoding="utf-8"))
        pending = data.get("ig_dm_pending", {})
        return {
            "ig_comments": list(data.get("ig_comments", [])),
            "ig_messages": list(data.get("ig_messages", [])),
            "ig_dm_pending": pending if isinstance(pending, dict) else {},
            "yt_comments": list(data.get("yt_comments", [])),
            "tg_offset": int(data.get("tg_offset", 0)),
        }
    except Exception:
        return {"ig_comments": [], "ig_messages": [], "ig_dm_pending": {}, "yt_comments": [], "tg_offset": 0}


def _save_state(state: dict[str, Any]) -> None:
    REPLIED_FILE.parent.mkdir(parents=True, exist_ok=True)
    pending = state.get("ig_dm_pending", {})
    if isinstance(pending, dict) and len(pending) > 100:
        # Keep the 100 most recently attempted pending DMs
        keys = sorted(pending.keys(), key=lambda k: float((pending.get(k) or {}).get("last", 0)), reverse=True)[:100]
        pending = {k: pending[k] for k in keys}
    clean = {
        "ig_comments": state["ig_comments"][-500:],
        "ig_messages": state["ig_messages"][-500:],
        "ig_dm_pending": pending if isinstance(pending, dict) else {},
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


def _is_within_7d(iso_ts: str) -> bool:
    if not iso_ts:
        return True
    try:
        dt = datetime.fromisoformat(iso_ts.replace("Z", "+00:00").replace("+0000", "+00:00"))
        age_s = (datetime.now(timezone.utc) - dt.astimezone(timezone.utc)).total_seconds()
        return 0 <= age_s <= 6.8 * 24 * 3600
    except Exception:
        return True


def _send_ig_private_reply(
    token: str,
    ig_user_id: str,
    page_id: Optional[str],
    page_token: Optional[str],
    comment_id: str,
    dm_text: str,
) -> bool:
    """Send Meta's official Instagram Private Reply DM for a comment (`recipient.comment_id`)."""
    if page_id and page_token:
        url = f"https://graph.facebook.com/{GRAPH_VERSION}/{page_id}/messages"
        auth_token = page_token
    elif token.startswith("IG") and ig_user_id:
        url = f"https://graph.instagram.com/{GRAPH_VERSION}/{ig_user_id}/messages"
        auth_token = token
    else:
        return False

    try:
        sr = requests.post(
            url,
            params={"access_token": auth_token},
            json={
                "recipient": {"comment_id": comment_id},
                "message": {"text": dm_text[:980]},
            },
            timeout=20,
        )
        sp = sr.json() if sr.content else {}
        if sr.status_code in (200, 201) and (sp.get("message_id") or sp.get("recipient_id")):
            return True
        err = sp.get("error", {}).get("message", sp) if isinstance(sp, dict) else sp
        print(f"[INFO] IG private reply unavailable ({sr.status_code}): {str(err)[:160]}")
    except Exception as exc:
        print(f"[WARN] IG private reply error: {type(exc).__name__}")
    return False


def handle_instagram_comments(
    state: dict[str, Any],
    token: str,
    ig_user_id: str,
    max_replies: int = 20,
    page_id: Optional[str] = None,
    page_token: Optional[str] = None,
) -> int:
    from ig_assistant import match_comment_trigger

    base = _api_base(token)
    replied = set(state["ig_comments"])
    count = 0

    try:
        mr = requests.get(
            f"{base}/{ig_user_id}/media",
            params={"fields": "id,caption", "limit": 8, "access_token": token},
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
        post_caption = (media.get("caption") or "").strip()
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
            trigger = match_comment_trigger(text, post_caption=post_caption)
            dm_sent = False
            if trigger:
                if _is_within_7d(c.get("timestamp", "")):
                    dm_sent = _send_ig_private_reply(
                        token, ig_user_id, page_id, page_token, cid, trigger["dm_text"]
                    )
                    if dm_sent:
                        print(f"[INFO] Sent IG Comment-to-DM private reply (kind={trigger['kind']})")
                reply = trigger["public_ok"] if dm_sent else trigger["public_fallback"]
            else:
                if not looks_like_question(text):
                    continue
                reply = generate_reply(text, force=False, platform="instagram")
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
                    print(f"[INFO] Replied to IG comment ({count}/{max_replies}, dm={dm_sent})")
                    time.sleep(1.5)
                else:
                    if dm_sent:
                        replied.add(cid)
                        state["ig_comments"].append(cid)
                        count += 1
                    err = pp.get("error", {}).get("message", pp) if isinstance(pp, dict) else pp
                    print(f"[WARN] IG comment reply failed ({pr.status_code}): {err}")
                    if "permission" in str(err).lower():
                        return count
            except Exception as exc:
                if dm_sent:
                    replied.add(cid)
                    state["ig_comments"].append(cid)
                    count += 1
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
    pending: dict[str, Any] = state.setdefault("ig_dm_pending", {})
    count = 0
    convs: list[dict[str, Any]] = []
    seen_conv_ids: set[str] = set()

    # Check both primary/general inbox AND optional "other" (Message Requests) folder
    for folder in (None, "other"):
        params: dict[str, Any] = {
            "platform": "instagram",
            "fields": "id,updated_time,messages.limit(3){id,message,from,created_time}",
            "limit": 15,
            "access_token": page_token,
        }
        if folder:
            params["folder"] = folder
        try:
            r = requests.get(f"{base}/{page_id}/conversations", params=params, timeout=25)
            p = r.json()
            if r.status_code != 200:
                if folder is None:
                    err = p.get("error", {}).get("message", p) if isinstance(p, dict) else p
                    print(f"[WARN] IG DMs check skipped ({r.status_code}): {err}")
                    return 0
                # folder=other is optional; silently skip if Meta doesn't expose it on this endpoint
                continue
            for c in p.get("data", []):
                cid = str(c.get("id", ""))
                if cid and cid in seen_conv_ids:
                    continue
                if cid:
                    seen_conv_ids.add(cid)
                convs.append(c)
        except Exception as exc:
            if folder is None:
                print(f"[WARN] IG DMs fetch error: {type(exc).__name__}")
                return 0
            continue

    now_epoch = time.time()
    for conv in convs:
        if count >= max_replies:
            break
        msgs = (conv.get("messages") or {}).get("data", [])
        if not msgs:
            continue
        msgs_sorted = sorted(msgs, key=lambda m: str(m.get("created_time", "")), reverse=True)
        newest = msgs_sorted[0]
        msg_id = str(newest.get("id", ""))
        if not msg_id or msg_id in replied:
            continue
        # Respect 10-minute cooldown for fresh Message Requests previously rejected with (#10)
        pinfo = pending.get(msg_id)
        if isinstance(pinfo, dict):
            last_try = float(pinfo.get("last", 0))
            if now_epoch - last_try < 600:
                continue
        sender_id = str((newest.get("from") or {}).get("id", ""))
        if not sender_id or sender_id in (page_id, ig_user_id):
            continue
        msg_ts = str(newest.get("created_time", ""))
        if not _is_within_24h(msg_ts):
            pending.pop(msg_id, None)
            continue
        text = (newest.get("message") or "").strip()
        if not text:
            continue
        from ig_assistant import handle_ig_dm_command

        reply = handle_ig_dm_command(text) or generate_reply(text, force=True, platform="instagram")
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
                pending.pop(msg_id, None)
                state["ig_messages"].append(msg_id)
                count += 1
                print(f"[INFO] Replied to IG DM ({count}/{max_replies})")
                time.sleep(1.5)
            else:
                err = sp.get("error", {}).get("message", sp) if isinstance(sp, dict) else sp
                err_low = str(err).lower()
                if "(#10)" in err_low or "outside of allowed window" in err_low:
                    prev_tries = int((pending.get(msg_id) or {}).get("tries", 0))
                    new_tries = prev_tries + 1
                    # Keep retrying fresh (<24h) DMs every 10 min (up to 12 tries = ~2h) in case user accepts Request!
                    if _is_within_24h(msg_ts) and new_tries < 12:
                        pending[msg_id] = {"last": now_epoch, "tries": new_tries}
                        print(f"[INFO] Pending IG DM request/window (try {new_tries}/12, ts={msg_ts}): {str(err)[:140]}")
                    else:
                        replied.add(msg_id)
                        pending.pop(msg_id, None)
                        state["ig_messages"].append(msg_id)
                        print(f"[INFO] Skipped IG DM rejected by Meta (ts={msg_ts}): {str(err)[:160]}")
                    continue
                print(f"[WARN] IG DM reply failed ({sr.status_code}, ts={msg_ts}): {err}")
                if "permission" in err_low:
                    return count
        except Exception as exc:
            print(f"[WARN] IG DM reply error: {type(exc).__name__}")

    return count


def _send_material_response(
    token: str,
    chat_id: int | str,
    msg_id: int | None,
    query_text: str,
) -> bool:
    """If query asks for a PDF/study material, send stored Telegram PDF(s) or fetch official *.uoc.ac.in PDF + summary."""
    from materials_db import (
        add_material,
        download_official_pdf,
        find_matching_materials,
        find_official_uoc_pdf,
        wants_material,
    )

    if not wants_material(query_text):
        return False

    # 1) Check already-stored Telegram PDF vault first (instant & zero bandwidth!)
    matches = find_matching_materials(query_text, max_results=3)
    if matches:
        sent_any = False
        for m in matches:
            cap_lines = [f"📄 {m.get('caption') or m.get('file_name') or 'Study Material'}"]
            if m.get("summary"):
                cap_lines.append(f"\n📝 സംഗ്രഹം:\n{m['summary']}")
            cap_lines.append("\n📚 കൂടുതൽ മെറ്റീരിയൽസ്: https://linktr.ee/troll_calicut_university")
            cap = "\n".join(cap_lines)[:1000]
            try:
                sr = requests.post(
                    f"https://api.telegram.org/bot{token}/sendDocument",
                    json={
                        "chat_id": chat_id,
                        "document": m["file_id"],
                        "caption": cap,
                        "reply_to_message_id": msg_id,
                    },
                    timeout=25,
                )
                if sr.status_code == 200 and sr.json().get("ok"):
                    sent_any = True
                    print(f"[INFO] Sent stored Telegram PDF: {m.get('file_name', 'doc')}")
                    time.sleep(0.4)
            except Exception as exc:
                print(f"[WARN] sendDocument (cached) error: {type(exc).__name__}")
        return sent_any

    # 2) Not yet stored -> check live official *.uoc.ac.in portal PDFs, download, summarize & cache file_id forever!
    official = find_official_uoc_pdf(query_text)
    if not official:
        return False

    pdf_path, summary = download_official_pdf(official["url"], official["title"])
    if not pdf_path or not pdf_path.exists():
        return False

    cap_lines = [f"📄 {official['title'][:220]}"]
    if summary:
        cap_lines.append(f"\n📝 സംഗ്രഹം:\n{summary}")
    cap_lines.append(f"\n🔗 ഔദ്യോഗിക ഉറവിടം: {official['source']}")
    cap = "\n".join(cap_lines)[:1000]

    try:
        with pdf_path.open("rb") as fh:
            sr = requests.post(
                f"https://api.telegram.org/bot{token}/sendDocument",
                data={
                    "chat_id": str(chat_id),
                    "caption": cap,
                    "reply_to_message_id": str(msg_id or ""),
                },
                files={"document": (pdf_path.name, fh, "application/pdf")},
                timeout=45,
            )
        pdf_path.unlink(missing_ok=True)
        payload = sr.json() if sr.status_code == 200 else {}
        doc = (payload.get("result") or {}).get("document") or {}
        if payload.get("ok") and doc.get("file_id"):
            add_material(
                file_id=doc["file_id"],
                file_unique_id=doc.get("file_unique_id", ""),
                file_name=doc.get("file_name") or pdf_path.name,
                caption=official["title"],
                summary=summary,
                source_url=official["url"],
            )
            print(f"[INFO] Fetched, summarized & saved official UoC PDF to Telegram vault: {official['title'][:80]}")
            return True
    except Exception as exc:
        pdf_path.unlink(missing_ok=True)
        print(f"[WARN] Official PDF send/cache error: {type(exc).__name__}")
    return False


def handle_telegram_messages(state: dict[str, Any], token: str, max_replies: int = 20) -> int:
    offset = int(state.get("tg_offset", 0))
    params: dict[str, Any] = {"timeout": 0, "allowed_updates": json.dumps(["message", "channel_post", "callback_query"])}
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

    owner_chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    materials_channel = os.environ.get("TELEGRAM_MATERIALS_CHANNEL", "").strip()

    count = 0
    max_uid = offset
    for u in updates:
        uid = int(u.get("update_id", 0))
        if uid > max_uid:
            max_uid = uid

        # Handle interactive /notes inline keyboard button taps
        cb = u.get("callback_query") or {}
        if cb and str(cb.get("data", "")).startswith("mat_"):
            if count < max_replies:
                from study_assistant import handle_materials_callback

                sent_cb = handle_materials_callback(token, cb)
                if sent_cb > 0:
                    count += 1
                    print(f"[INFO] Handled /notes callback_query ({cb.get('data', '')}, sent={sent_cb})")
            continue

        # Support auto-indexing PDFs posted in an optional private Telegram Storage Channel
        ch_post = u.get("channel_post") or {}
        if ch_post and ch_post.get("document"):
            ch_chat = ch_post.get("chat") or {}
            ch_id_str = str(ch_chat.get("id", ""))
            ch_uname = f"@{ch_chat.get('username')}" if ch_chat.get("username") else ""
            if materials_channel and ch_id_str != materials_channel and ch_uname.lower() != materials_channel.lower():
                continue
            if not materials_channel:
                continue
            doc = ch_post["document"]
            cap = (ch_post.get("caption") or "").strip()
            from materials_db import add_material

            added, rec = add_material(
                file_id=doc.get("file_id", ""),
                file_unique_id=doc.get("file_unique_id", ""),
                file_name=doc.get("file_name") or "document.pdf",
                caption=cap,
            )
            if added:
                print(f"[INFO] Indexed channel PDF into materials vault: {rec.get('caption', '')[:60]}")
            continue

        msg = u.get("message") or {}
        if not msg or (msg.get("from") or {}).get("is_bot"):
            continue
        chat = msg.get("chat") or {}
        chat_id = chat.get("id")
        chat_type = chat.get("type", "private")
        msg_id = msg.get("message_id")
        if not chat_id:
            continue

        raw_text = (msg.get("text") or "").strip()
        raw_caption = (msg.get("caption") or "").strip()
        photos = msg.get("photo") or []
        doc = msg.get("document") or None
        is_owner_dm = bool(owner_chat_id and chat_type == "private" and str(chat_id) == owner_chat_id)

        if is_owner_dm:
            low_t = raw_text.lower()
            if low_t in ("/posthelp", "/help"):
                help_msg = (
                    "📤 Owner Tools (TCU Bot DM):\n\n"
                    "1) Platform-Selective Custom Auto-Post:\n"
                    "   • /post <news> അല്ലെങ്കിൽ /postall <news> → TG + IG + YT\n"
                    "   • /posttg <news> → Telegram മാത്രം\n"
                    "   • /postig <news> → Instagram (Feed + Trial Reel) മാത്രം\n"
                    "   • /postyt <news> → YouTube 16:9 മാത്രം\n"
                    "   • /posttgig <news> → TG + IG (YT ഒഴിവാക്കും!)\n"
                    "   • /posttgyt <news> → TG + YT | /postigyt <news> → IG + YT\n"
                    "   • സ്പേസ് ഇട്ടും ഉപയോഗിക്കാം: /post tg ig <news> | post tg ig: <news>\n"
                    "   • ഫോട്ടോ അയക്കുമ്പോൾ ക്യാപ്ഷനിൽ /post tg ig അല്ലെങ്കിൽ /post yt എന്ന് കൊടുക്കാം!\n\n"
                    "2) PDF Study Material Vault (Telegram Free Storage):\n"
                    "   • ഏതെങ്കിലും PDF (ക്യാപ്ഷനിൽ ഉദാ: MBA 3rd Sem Exam Capsule) ഇവിടെ അയച്ചാൽ അത് സേവ് ചെയ്യും.\n"
                    "   • /materials — സേവ് ചെയ്ത PDF-കളുടെ പട്ടിക കാണാൻ.\n\n"
                    "3) Student Study Bot Commands (DM & Groups):\n"
                    "   • /notes — Sem 1–6 PDF മെനു\n"
                    "   • /quiz [1-5] <topic> | /mcq [1-5] <topic>\n"
                    "   • /answer <doubt> | /plan <course / days>\n"
                    "   • /studyhelp — വിദ്യാർത്ഥികൾക്കുള്ള കമാൻഡ് മെനു\n\n"
                    "വിദ്യാർത്ഥികൾ ചോദിക്കുമ്പോൾ ഈ PDF-കളും സംഗ്രഹവും ഞാൻ ഓട്ടോമാറ്റിക്കായി അയച്ചുകൊടുക്കും!"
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

            if low_t == "/materials":
                from materials_db import load_materials

                mats = load_materials()
                if not mats:
                    m_msg = "📚 ഇതുവരെ PDF-കൾ ഒന്നും സേവ് ചെയ്തിട്ടില്ല.\nഏതെങ്കിലും PDF (ക്യാപ്ഷൻ സഹിതം) ഇവിടെ അയച്ചാൽ ഉടൻ സേവ് ചെയ്യാം!"
                else:
                    lines = [f"📚 സേവ് ചെയ്ത PDF-കൾ: {len(mats)} എണ്ണം (അവസാനത്തേത്):"]
                    for idx, m in enumerate(mats[-10:], start=1):
                        lines.append(f"{idx}. {m.get('caption') or m.get('file_name')}")
                    m_msg = "\n".join(lines)[:3800]
                try:
                    requests.post(
                        f"https://api.telegram.org/bot{token}/sendMessage",
                        json={"chat_id": chat_id, "text": m_msg, "reply_to_message_id": msg_id},
                        timeout=15,
                    )
                except Exception:
                    pass
                continue

            # Owner drops a PDF/document -> save permanent Telegram file_id + Gemini summary!
            if doc and doc.get("file_id"):
                from materials_db import add_material, summarize_pdf_malayalam

                summary = ""
                try:
                    gf = requests.get(
                        f"https://api.telegram.org/bot{token}/getFile",
                        params={"file_id": doc["file_id"]},
                        timeout=15,
                    ).json()
                    fp = (gf.get("result") or {}).get("file_path")
                    fsize = int(doc.get("file_size") or 0)
                    if gf.get("ok") and fp and fsize <= 4 * 1024 * 1024:
                        pdf_bytes = requests.get(f"https://api.telegram.org/file/bot{token}/{fp}", timeout=25).content
                        summary = summarize_pdf_malayalam(pdf_bytes, raw_caption or doc.get("file_name") or "")
                except Exception:
                    summary = ""

                added, rec = add_material(
                    file_id=doc["file_id"],
                    file_unique_id=doc.get("file_unique_id", ""),
                    file_name=doc.get("file_name") or "document.pdf",
                    caption=raw_caption,
                    summary=summary,
                )
                print(f"[INFO] Owner PDF {'saved' if added else 'updated'} in vault: {rec.get('caption', '')[:60]}")
                confirm = (
                    f"📚 PDF Telegram Vault-ൽ സേവ് ചെയ്തു!\n"
                    f"• പേര്: {rec.get('caption')}\n"
                    + (f"• സംഗ്രഹം: {summary}\n" if summary else "")
                    + "\nഇനി വിദ്യാർത്ഥികൾ ഇത് ചോദിക്കുമ്പോൾ ഈ PDF-ഉം സംഗ്രഹവും ഞാൻ ഓട്ടോമാറ്റിക്കായി അയച്ചുകൊടുക്കും!"
                )
                try:
                    requests.post(
                        f"https://api.telegram.org/bot{token}/sendMessage",
                        json={"chat_id": chat_id, "text": confirm[:3800], "reply_to_message_id": msg_id},
                        timeout=15,
                    )
                except Exception:
                    pass
                continue

            from custom_post import format_platforms_label, parse_owner_post_command

            has_photo = bool(photos)
            parsed_post = parse_owner_post_command(raw_text, raw_caption, has_photo=has_photo)
            if parsed_post is not None:
                sel_platforms = parsed_post["platforms"]
                platform_label = format_platforms_label(sel_platforms)
                if not has_photo and not parsed_post["text"]:
                    try:
                        requests.post(
                            f"https://api.telegram.org/bot{token}/sendMessage",
                            json={
                                "chat_id": chat_id,
                                "text": (
                                    f"ℹ️ പോസ്റ്റ് ചെയ്യാനുള്ള വാർത്ത കൂടി ചേർക്കൂ ({platform_label}).\n"
                                    "ഉദാഹരണം: /post tg ig നാളത്തെ പരീക്ഷ മാറ്റി!\n"
                                    "എല്ലാ കമാൻഡുകളും കാണാൻ: /posthelp"
                                ),
                                "reply_to_message_id": msg_id,
                            },
                            timeout=15,
                        )
                    except Exception:
                        pass
                    continue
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
                    "text": parsed_post["text"],
                    "photo_file_id": (photos[-1].get("file_id", "") if has_photo else ""),
                    "platforms": sel_platforms,
                }
                queue.append(entry)
                q_file.parent.mkdir(parents=True, exist_ok=True)
                q_file.write_text(json.dumps(queue, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
                print(f"[INFO] Queued owner custom post (platforms={sel_platforms}, has_photo={has_photo}).")
                detail_parts = []
                if "tg" in sel_platforms:
                    detail_parts.append("Telegram")
                if "ig" in sel_platforms:
                    detail_parts.append("Instagram (Feed + Trial Reel)")
                if "yt" in sel_platforms:
                    detail_parts.append("YouTube 16:9")
                try:
                    requests.post(
                        f"https://api.telegram.org/bot{token}/sendMessage",
                        json={
                            "chat_id": chat_id,
                            "text": (
                                f"✅ സ്വീകരിച്ചു! നിങ്ങളുടെ കസ്റ്റം പോസ്റ്റ് ക്യൂവിൽ ചേർത്തു. [{platform_label}]\n"
                                f"അടുത്ത റണ്ണിൽ (≤15 മിനിറ്റ്) ഇത് {', '.join(detail_parts)} എന്നിവയിലേക്ക് ഓട്ടോമാറ്റിക്കായി പബ്ലിഷ് ആകും!"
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

        # Route interactive student study-assistant commands (DM & groups; strips optional @botusername)
        cmd_match = re.match(r"^/([a-zA-Z]+)(?:@[A-Za-z0-9_]+)?(?:\s+(.*))?$", text, flags=re.DOTALL)
        if cmd_match and count < max_replies:
            cmd = cmd_match.group(1).lower()
            cmd_arg = (cmd_match.group(2) or "").strip()
            if cmd in ("studyhelp", "help"):
                from study_assistant import student_help_text

                try:
                    sr = requests.post(
                        f"https://api.telegram.org/bot{token}/sendMessage",
                        json={
                            "chat_id": chat_id,
                            "text": student_help_text(),
                            "parse_mode": "HTML",
                            "reply_to_message_id": msg_id,
                            "disable_web_page_preview": True,
                        },
                        timeout=15,
                    )
                    if sr.status_code == 200 and sr.json().get("ok"):
                        count += 1
                        print(f"[INFO] Sent /studyhelp menu to Telegram {chat_type}")
                except Exception as exc:
                    print(f"[WARN] Telegram /studyhelp error: {type(exc).__name__}")
                continue

            if cmd == "notes":
                from study_assistant import send_notes_menu

                if send_notes_menu(token, chat_id, reply_to_msg_id=msg_id):
                    count += 1
                    print(f"[INFO] Sent /notes inline menu to Telegram {chat_type}")
                continue

            if cmd in ("quiz", "mcq"):
                from study_assistant import send_quiz_polls

                default_n = 3 if chat_type == "private" else 1
                n_polls = default_n
                topic = cmd_arg
                num_match = re.match(r"^([1-5])\s+(.+)$", cmd_arg, flags=re.DOTALL)
                if num_match:
                    n_polls = int(num_match.group(1))
                    topic = num_match.group(2).strip()
                if not topic:
                    try:
                        requests.post(
                            f"https://api.telegram.org/bot{token}/sendMessage",
                            json={
                                "chat_id": chat_id,
                                "text": "ഉദാഹരണം: <code>/quiz Operating System</code> അല്ലെങ്കിൽ <code>/quiz 3 DBMS</code> എന്ന് അയക്കൂ!",
                                "parse_mode": "HTML",
                                "reply_to_message_id": msg_id,
                            },
                            timeout=15,
                        )
                        count += 1
                    except Exception:
                        pass
                    continue
                sent_q = send_quiz_polls(token, chat_id, topic, count=n_polls, reply_to_msg_id=msg_id)
                if sent_q > 0:
                    count += 1
                    print(f"[INFO] Sent {sent_q} /{cmd} poll(s) to Telegram {chat_type}")
                continue

            if cmd == "answer":
                from study_assistant import generate_syllabus_answer

                ans_html = generate_syllabus_answer(cmd_arg)
                try:
                    sr = requests.post(
                        f"https://api.telegram.org/bot{token}/sendMessage",
                        json={
                            "chat_id": chat_id,
                            "text": ans_html[:4000],
                            "parse_mode": "HTML",
                            "reply_to_message_id": msg_id,
                        },
                        timeout=20,
                    )
                    if sr.status_code == 200 and sr.json().get("ok"):
                        count += 1
                        print(f"[INFO] Replied to /answer in Telegram {chat_type}")
                except Exception as exc:
                    print(f"[WARN] Telegram /answer error: {type(exc).__name__}")
                continue

            if cmd == "plan":
                from study_assistant import generate_study_plan

                plan_html = generate_study_plan(cmd_arg)
                try:
                    sr = requests.post(
                        f"https://api.telegram.org/bot{token}/sendMessage",
                        json={
                            "chat_id": chat_id,
                            "text": plan_html[:4000],
                            "parse_mode": "HTML",
                            "reply_to_message_id": msg_id,
                        },
                        timeout=20,
                    )
                    if sr.status_code == 200 and sr.json().get("ok"):
                        count += 1
                        print(f"[INFO] Replied to /plan in Telegram {chat_type}")
                except Exception as exc:
                    print(f"[WARN] Telegram /plan error: {type(exc).__name__}")
                continue

        # Try Telegram PDF Vault / official *.uoc.ac.in PDF auto-fetch & summary first!
        if count < max_replies and (chat_type == "private" or looks_like_question(text)):
            if _send_material_response(token, chat_id, msg_id, text):
                count += 1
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
            c_cnt = handle_instagram_comments(state, ig_token, ig_id, page_id=page_id, page_token=page_token)
            d_cnt = handle_instagram_dms(state, ig_id, page_id, page_token)
            print(f"[SUMMARY] Instagram replies — comments: {c_cnt}, DMs: {d_cnt}")
            total += c_cnt + d_cnt
    else:
        print("[INFO] INSTAGRAM_ACCESS_TOKEN not set — skipping IG auto-reply.")

    if tg_token:
        if os.environ.get("TG_WEBHOOK_MODE", "").strip().lower() in ("1", "true", "yes"):
            print("[INFO] Telegram polling skipped (TG_WEBHOOK_MODE enabled — handled by Cloudflare Worker webhook).")
        else:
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
