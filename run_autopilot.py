"""Main runner for Troll Calicut University (TCU) ALL-UPDATES -> Telegram (+ optional WhatsApp) Autopilot."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import List

from fetch_cu_updates import CuUpdate, fetch_all_updates
from render_tcu_poster import build_caption, render_update_poster
from send_telegram import send_photo_to_telegram
from send_whatsapp import is_whatsapp_configured, send_photo_to_whatsapp

ROOT = Path(__file__).resolve().parent
STATE_FILE = ROOT / "state" / "seen.json"
OUTPUT_DIR = ROOT / "output"


def load_seen() -> set[str]:
    if not STATE_FILE.exists():
        return set()
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        return set(data.get("seen_keys", []))
    except Exception:
        return set()


def save_seen(seen_keys: set[str]) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    trimmed = sorted(seen_keys)[-1000:]
    STATE_FILE.write_text(
        json.dumps({"seen_keys": trimmed}, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def _pick_first_run(items: List[CuUpdate]) -> List[CuUpdate]:
    """On very first run, pick at most 1 newest item per major category (max 4) so chats aren't flooded."""
    chosen: List[CuUpdate] = []
    picked_cats = set()
    for it in items:
        bucket = "result" if it.category == "revaluation" else it.category
        if bucket not in picked_cats:
            chosen.append(it)
            picked_cats.add(bucket)
        if len(chosen) >= 4:
            break
    return chosen


def main() -> int:
    parser = argparse.ArgumentParser(description="TCU All-Updates Telegram & WhatsApp Autopilot")
    parser.add_argument("--dry-run", action="store_true", help="Render locally without sending")
    parser.add_argument("--force-latest", action="store_true", help="Send newest item per major category even if seen")
    parser.add_argument("--max-posts", type=int, default=6, help="Max new posters to send per run")
    args = parser.parse_args()

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    items: List[CuUpdate] = fetch_all_updates()
    if not items:
        print("No updates returned from University of Calicut portals.")
        return 0

    seen = load_seen()
    if args.force_latest:
        to_process = _pick_first_run(items)
    elif not seen:
        # First-run flood protection: send 1 latest per category, mark rest as seen
        to_process = _pick_first_run(items)
        for it in items:
            if it not in to_process:
                seen.add(it.dedup_key)
    else:
        # Prioritize postponements & cancellations first
        new_items = [it for it in items if it.dedup_key not in seen]
        new_items.sort(key=lambda x: 0 if x.category == "postponement" else 1)
        to_process = new_items[: args.max_posts]

    if not to_process:
        print("No new Calicut University updates found.")
        return 0

    tg_enabled = bool(
        os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
        and os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    )
    wa_enabled = is_whatsapp_configured()
    if not args.dry_run and not tg_enabled and not wa_enabled:
        raise RuntimeError("Neither Telegram nor WhatsApp credentials are configured.")

    if not args.dry_run:
        print(f"Channels active — Telegram: {tg_enabled}, WhatsApp: {wa_enabled}")

    for idx, update in enumerate(to_process, start=1):
        img_path = OUTPUT_DIR / f"{update.item_id}.png"
        caption = build_caption(update.title, update.published_date, update.category, update.url)
        render_update_poster(update.title, update.published_date, update.category, img_path)
        (OUTPUT_DIR / f"{update.item_id}_caption.txt").write_text(caption, encoding="utf-8")
        print(f"[{idx}/{len(to_process)}] Rendered [{update.category}] {img_path.name}")

        if args.dry_run:
            print(f"DRY RUN — saved {update.item_id}_caption.txt")
            continue

        delivered = False
        if tg_enabled:
            send_photo_to_telegram(img_path, caption)
            print(f"Sent [{update.category}] {img_path.name} to Telegram!")
            delivered = True

        if wa_enabled:
            try:
                send_photo_to_whatsapp(img_path, caption)
                print(f"Sent [{update.category}] {img_path.name} to WhatsApp!")
                delivered = True
            except Exception as exc:
                # If Telegram is active, don't fail the whole run on a WhatsApp 24h-window/token error
                if tg_enabled:
                    print(f"[WARN] WhatsApp send failed (Telegram succeeded): {exc}")
                else:
                    raise

        if delivered:
            seen.add(update.dedup_key)

    if not args.dry_run:
        save_seen(seen)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
