"""Main runner for Troll Calicut University (TCU) Grouped Digest -> Telegram (UG/PG routing), WhatsApp & Instagram."""

from __future__ import annotations

import argparse
import json
import os
import re
from collections import OrderedDict
from datetime import datetime, timezone
from pathlib import Path
from typing import List

from PIL import Image

from fetch_cu_updates import CuUpdate, fetch_all_updates
from render_tcu_poster import build_group_caption, render_group_poster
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
    """Return 'ug', 'pg', or 'general' for routing & batching."""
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


def _save_instagram_jpeg(png_path: Path, slug: str) -> str:
    PUBLIC_IMG_DIR.mkdir(parents=True, exist_ok=True)
    jpg_path = PUBLIC_IMG_DIR / f"{slug}.jpg"
    with Image.open(png_path) as im:
        im.convert("RGB").save(jpg_path, format="JPEG", quality=94, optimize=True)
    return f"published_images/{slug}.jpg"


def _group_by_audience(items: List[CuUpdate]) -> "OrderedDict[str, List[CuUpdate]]":
    """Bundle updates into at most 3 posts: ug, pg, general (postponements sorted first inside each)."""
    buckets: "OrderedDict[str, List[CuUpdate]]" = OrderedDict()
    for aud in ("ug", "pg", "general"):
        matched = [it for it in items if classify_audience(it.title) == aud]
        if matched:
            matched.sort(key=lambda x: 0 if x.category == "postponement" else 1)
            buckets[aud] = matched
    return buckets


def main() -> int:
    parser = argparse.ArgumentParser(description="TCU Grouped-Digest Telegram, WhatsApp & Instagram Autopilot")
    parser.add_argument("--dry-run", action="store_true", help="Render locally without sending")
    parser.add_argument("--check-only", action="store_true", help="Only check for new updates without rendering")
    parser.add_argument("--force-latest", action="store_true", help="Bundle latest items per audience even if seen")
    parser.add_argument("--max-items", type=int, default=24, help="Max new updates included in this run's grouped digests")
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
        # Take a representative sample across categories (up to 12 items) grouped into UG/PG/General digests
        to_process = items[:12]
    elif not seen:
        to_process = items[:12]
        for it in items[12:]:
            seen.add(it.dedup_key)
    else:
        new_items = [it for it in items if it.dedup_key not in seen]
        new_items.sort(key=lambda x: 0 if x.category == "postponement" else 1)
        to_process = new_items[: args.max_items]

    if args.check_only:
        has_new = bool(to_process)
        groups_preview = _group_by_audience(to_process)
        print(
            f"Check-only result: {len(to_process)} new update(s) in {len(groups_preview)} grouped post(s) "
            f"({', '.join(f'{k}:{len(v)}' for k, v in groups_preview.items())})."
        )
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

    groups = _group_by_audience(to_process)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    pending_ig = []

    for idx, (audience, group_items) in enumerate(groups.items(), start=1):
        slug = group_items[0].item_id if len(group_items) == 1 else f"digest_{audience}_{stamp}"
        img_path = OUTPUT_DIR / f"{slug}.png"
        tg_caption = build_group_caption(audience, group_items, max_chars=990, html_links=True)
        ig_caption = build_group_caption(audience, group_items, max_chars=2050, html_links=False)

        render_group_poster(audience, group_items, img_path)
        (OUTPUT_DIR / f"{slug}_caption.txt").write_text(ig_caption, encoding="utf-8")
        print(f"[{idx}/{len(groups)}] Rendered [{audience.upper()} | {len(group_items)} item(s)] {img_path.name}")

        if args.dry_run:
            rel_jpg = _save_instagram_jpeg(img_path, slug)
            print(f"DRY RUN — audience={audience}, items={len(group_items)}, targets={get_telegram_targets(audience)}, saved {rel_jpg}")
            continue

        delivered = False
        if tg_enabled:
            targets = get_telegram_targets(audience)
            readable = [t if t.startswith("@") else "personal_chat" for t in targets]
            print(f"[ROUTE] audience={audience} ({len(group_items)} item(s)) -> Telegram targets: {readable}")
            send_photo_to_telegram(img_path, tg_caption, chat_ids=targets)
            delivered = True

        if wa_enabled:
            try:
                send_photo_to_whatsapp(img_path, tg_caption)
                print(f"Sent [{audience.upper()}] {img_path.name} to WhatsApp!")
                delivered = True
            except Exception as exc:
                if tg_enabled or ig_enabled:
                    print(f"[WARN] WhatsApp send failed (continuing): {exc}")
                else:
                    raise

        if ig_enabled:
            rel_jpg = _save_instagram_jpeg(img_path, slug)
            entry = {
                "item_id": slug,
                "image_rel_path": rel_jpg,
                "caption": ig_caption,
            }
            try:
                from make_trial_reel import build_trial_reel_mp4

                trial_mp4 = PUBLIC_IMG_DIR / f"{slug}_trial.mp4"
                trial_headline = group_items[0].title if group_items else "കാലിക്കറ്റ് യൂണിവേഴ്സിറ്റി പുതിയ അപ്ഡേറ്റ്"
                trial_date = (group_items[0].published_date if group_items else "") or datetime.now(timezone.utc).strftime("%Y-%m-%d")
                build_trial_reel_mp4(img_path, trial_mp4, headline=trial_headline, date_badge=trial_date)
                entry["video_rel_path"] = f"published_images/{slug}_trial.mp4"
                print(f"Queued static Trial Reel MP4: {entry['video_rel_path']} ({trial_mp4.stat().st_size // 1024} KB)")
            except Exception as exc:
                print(f"[WARN] Trial Reel MP4 skipped for {slug} ({type(exc).__name__}: {exc})")
            pending_ig.append(entry)
            delivered = True

        if delivered:
            for it in group_items:
                seen.add(it.dedup_key)

    if pending_ig:
        IG_MANIFEST.write_text(
            json.dumps(pending_ig, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        print(f"Queued {len(pending_ig)} grouped JPEG poster(s) for Instagram publishing.")

    if not args.dry_run:
        save_seen(seen)
        latest_batch_path = OUTPUT_DIR / "latest_batch.json"
        latest_batch_path.write_text(
            json.dumps(
                [
                    {
                        "category": it.category,
                        "title": it.title,
                        "source": it.source,
                        "date": it.published_date,
                        "url": it.url,
                    }
                    for it in to_process
                ],
                indent=2,
                ensure_ascii=False,
            )
            + "\n",
            encoding="utf-8",
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
