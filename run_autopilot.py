"""Main runner for Troll Calicut University (TCU) ALL-UPDATES -> Telegram (UG/PG routing), WhatsApp & Instagram."""

from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path
from typing import List

from PIL import Image

from fetch_cu_updates import CuUpdate, fetch_all_updates
from render_tcu_poster import build_caption, render_update_poster
from send_instagram import is_instagram_configured
from send_telegram import send_photo_to_telegram
from send_whatsapp import is_whatsapp_configured, send_photo_to_whatsapp

ROOT = Path(__file__).resolve().parent
STATE_FILE = ROOT / "state" / "seen.json"
OUTPUT_DIR = ROOT / "output"
PUBLIC_IMG_DIR = ROOT / "published_images"
IG_MANIFEST = OUTPUT_DIR / "pending_ig.json"

_UG_RE = re.compile(
    r"\b("
    r"b\.?\s?a\b|b\.?\s?sc\b|b\.?\s?com\b|b\.?\s?b\.?\s?a\b|b\.?\s?c\.?\s?a\b|"
    r"b\.?\s?voc\b|b\.?\s?ed\b|b\.?\s?tech\b|b\.?\s?arch\b|b\.?\s?des\b|"
    r"b\.?\s?p\.?\s?ed\b|b\.?\s?pes\b|b\.?\s?h\.?\s?a\b|b\.?\s?t\.?\s?h\.?\s?m\b|"
    r"b\.?\s?h\.?\s?m\b|bsw\b|btfp\b|bvc\b|afu\b|afsal[\s-]*ul[\s-]*ulama\b|"
    r"fyug\b|fyugp\b|cufyugp\b|cufyvp\b|cbcss[\s-]*ug\b|cucbcss\b|ccssug\b|"
    r"ug\b|undergraduate|ll\.?\s?b\b|b\.?\s?a\.\s?ll\.?\s?b|b\.?\s?com\.?,?\s?ll\.?\s?b|"
    r"b\.?\s?b\.?\s?a\.?,?\s?ll\.?\s?b"
    r")",
    re.IGNORECASE,
)

_PG_RE = re.compile(
    r"\b("
    r"m\.?\s?a\b|m\.?\s?sc\b|m\.?\s?com\b|m\.?\s?b\.?\s?a\b|m\.?\s?c\.?\s?a\b|"
    r"m\.?\s?ed\b|m\.?\s?tech\b|m\.?\s?phil\b|m\.?\s?p\.?\s?ed\b|m\.?\s?s\.?\s?w\b|"
    r"m\.?\s?t\.?\s?t\.?\s?m\b|m\.?\s?des\b|mbe\b|ll\.?\s?m\b|pg\b|post\s?graduate|"
    r"postgraduate|ph\.?\s?d\b|phd\b|entrance|cu[\s-]*cet\b|cucet\b|pgcap\b|ugcap\b|ipcap\b|"
    r"pg\s+diploma|integrated\s+m"
    r")",
    re.IGNORECASE,
)


def classify_audience(title: str) -> str:
    """Return 'ug', 'pg', or 'general' for routing between Telegram channels."""
    has_ug = bool(_UG_RE.search(title))
    has_pg = bool(_PG_RE.search(title))
    if has_ug and not has_pg:
        return "ug"
    if has_pg and not has_ug:
        return "pg"
    return "general"


def get_telegram_targets(audience: str) -> List[str]:
    """Route UG -> UG channel, PG -> PG channel, General -> both channels (plus personal DM if set)."""
    ug_ch = os.environ.get("TELEGRAM_UG_CHANNEL", "").strip()
    pg_ch = os.environ.get("TELEGRAM_PG_CHANNEL", "").strip()
    dm_raw = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    dms = [c.strip() for c in dm_raw.split(",") if c.strip()]

    targets: List[str] = []
    if audience == "ug" and ug_ch:
        targets.append(ug_ch)
    elif audience == "pg" and pg_ch:
        targets.append(pg_ch)
    else:
        if ug_ch:
            targets.append(ug_ch)
        if pg_ch:
            targets.append(pg_ch)

    targets.extend(dms)
    # Deduplicate preserving order
    unique: List[str] = []
    for t in targets:
        if t and t not in unique:
            unique.append(t)
    return unique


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


def _save_instagram_jpeg(png_path: Path, item_id: str) -> str:
    PUBLIC_IMG_DIR.mkdir(parents=True, exist_ok=True)
    jpg_path = PUBLIC_IMG_DIR / f"{item_id}.jpg"
    with Image.open(png_path) as im:
        im.convert("RGB").save(jpg_path, format="JPEG", quality=94, optimize=True)
    return f"published_images/{item_id}.jpg"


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
    parser = argparse.ArgumentParser(description="TCU All-Updates Telegram, WhatsApp & Instagram Autopilot")
    parser.add_argument("--dry-run", action="store_true", help="Render locally without sending")
    parser.add_argument("--check-only", action="store_true", help="Only check for new updates without rendering")
    parser.add_argument("--force-latest", action="store_true", help="Send newest item per major category even if seen")
    parser.add_argument("--max-posts", type=int, default=6, help="Max new posters to send per run")
    args = parser.parse_args()

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    if not args.check_only and IG_MANIFEST.exists():
        IG_MANIFEST.unlink()

    items: List[CuUpdate] = fetch_all_updates()
    if not items:
        print("No updates returned from University of Calicut portals.")
        if os.environ.get("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as gf:
                gf.write("has_updates=false\n")
        return 0

    seen = load_seen()
    if args.force_latest:
        to_process = _pick_first_run(items)
    elif not seen:
        to_process = _pick_first_run(items)
        for it in items:
            if it not in to_process:
                seen.add(it.dedup_key)
    else:
        new_items = [it for it in items if it.dedup_key not in seen]
        new_items.sort(key=lambda x: 0 if x.category == "postponement" else 1)
        to_process = new_items[: args.max_posts]

    if args.check_only:
        has_new = bool(to_process)
        print(f"Check-only result: {len(to_process)} new update(s) found.")
        if os.environ.get("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as gf:
                gf.write(f"has_updates={'true' if has_new else 'false'}\n")
        return 0

    if not to_process:
        print("No new Calicut University updates found.")
        return 0

    has_tg_target = bool(
        os.environ.get("TELEGRAM_CHAT_ID", "").strip()
        or os.environ.get("TELEGRAM_UG_CHANNEL", "").strip()
        or os.environ.get("TELEGRAM_PG_CHANNEL", "").strip()
    )
    tg_enabled = bool(os.environ.get("TELEGRAM_BOT_TOKEN", "").strip() and has_tg_target)
    wa_enabled = is_whatsapp_configured()
    ig_enabled = is_instagram_configured()
    if not args.dry_run and not tg_enabled and not wa_enabled and not ig_enabled:
        raise RuntimeError("No delivery channel secrets are configured (Telegram/WhatsApp/Instagram).")

    if not args.dry_run:
        print(f"Channels active — Telegram: {tg_enabled}, WhatsApp: {wa_enabled}, Instagram: {ig_enabled}")

    pending_ig = []
    for idx, update in enumerate(to_process, start=1):
        img_path = OUTPUT_DIR / f"{update.item_id}.png"
        caption = build_caption(update.title, update.published_date, update.category, update.url)
        audience = classify_audience(update.title)
        render_update_poster(update.title, update.published_date, update.category, img_path)
        (OUTPUT_DIR / f"{update.item_id}_caption.txt").write_text(caption, encoding="utf-8")
        print(f"[{idx}/{len(to_process)}] Rendered [{update.category} | {audience.upper()}] {img_path.name}")

        if args.dry_run:
            rel_jpg = _save_instagram_jpeg(img_path, update.item_id)
            print(f"DRY RUN — audience={audience}, targets={get_telegram_targets(audience)}, saved {rel_jpg}")
            continue

        delivered = False
        if tg_enabled:
            targets = get_telegram_targets(audience)
            readable = [t if t.startswith("@") else "personal_chat" for t in targets]
            print(f"[ROUTE] audience={audience} -> Telegram targets: {readable}")
            send_photo_to_telegram(img_path, caption, chat_ids=targets)
            delivered = True

        if wa_enabled:
            try:
                send_photo_to_whatsapp(img_path, caption)
                print(f"Sent [{update.category}] {img_path.name} to WhatsApp!")
                delivered = True
            except Exception as exc:
                if tg_enabled or ig_enabled:
                    print(f"[WARN] WhatsApp send failed (continuing): {exc}")
                else:
                    raise

        if ig_enabled:
            rel_jpg = _save_instagram_jpeg(img_path, update.item_id)
            pending_ig.append(
                {
                    "item_id": update.item_id,
                    "image_rel_path": rel_jpg,
                    "caption": caption,
                }
            )
            delivered = True

        if delivered:
            seen.add(update.dedup_key)

    if pending_ig:
        IG_MANIFEST.write_text(
            json.dumps(pending_ig, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        print(f"Queued {len(pending_ig)} JPEG poster(s) for Instagram publishing.")

    if not args.dry_run:
        save_seen(seen)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
