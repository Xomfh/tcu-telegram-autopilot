"""Build distinct 1080x1920 (9:16) Instagram Trial Reel MP4s (Styles 2 & 3).

Alternates between the two user-approved, non-duplicate vertical designs:
- `blurred_card`: Blurred campus backdrop + angled crisp TCU news card + "DM" CTA
- `campus_split`: Happy Kerala students top half + bold navy/yellow hook + "DM" CTA

Adds a gentle zoom-in motion and animated bottom progress bar via FFmpeg so
every Trial Reel is a real moving 9:16 video (never a bare static copy of the
Feed poster) with zero Telegram mentions.
"""

from __future__ import annotations

import base64
import hashlib
import html
import subprocess
from pathlib import Path
from typing import Optional

from PIL import Image, ImageFilter

from render_yt_thumbnail import _extract_hero_parts, _format_thumb_terms

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"
TRIAL_STYLES: tuple[str, ...] = ("blurred_card", "campus_split")

_FONTS = (
    '<link rel="preconnect" href="https://fonts.googleapis.com"/>'
    '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin/>'
    '<link href="https://fonts.googleapis.com/css2?family=Baloo+Chettan+2:wght@700;800'
    '&family=Poppins:ital,wght@0,700;0,800;0,900;1,900&display=swap" rel="stylesheet"/>'
)


def _data_uri(path: Path, mime: str) -> str:
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode("ascii")


def pick_trial_style(seed_text: str) -> str:
    digest = hashlib.sha1((seed_text or "tcu").encode("utf-8")).digest()
    return TRIAL_STYLES[digest[0] % len(TRIAL_STYLES)]


def _build_trial_html(style: str, headline: str, date_badge: str = "") -> str:
    seal = _data_uri(ASSETS / "tcu_seal.png", "image/png")
    gate = _data_uri(ASSETS / "cu_gate.png", "image/png")
    group = _data_uri(ASSETS / "yt_hero_group_laptop.jpg", "image/jpeg")
    cheer = _data_uri(ASSETS / "yt_hero_student_cheer.jpg", "image/jpeg")

    parts = _extract_hero_parts([headline], sub_label="LATEST UPDATE", date_badge=date_badge)
    line1 = html.escape(_format_thumb_terms(parts["line1"]))
    hero = html.escape(_format_thumb_terms(parts["hero"]))
    highlight = html.escape(parts["highlight"])
    footer = html.escape(parts["footer"])
    cal_badge = html.escape(f"{parts['cal_month']} {parts['cal_day']}".strip() or (date_badge or "NEW"))
    kicker = html.escape(parts["kicker"])

    hero_len = len(parts["hero"])
    hero_px = 148 if hero_len <= 9 else 118 if hero_len <= 14 else 92
    l1_px = 58 if len(parts["line1"]) <= 16 else 48 if len(parts["line1"]) <= 24 else 40

    if style == "campus_split":
        return f"""<!doctype html><html lang="ml"><head><meta charset="utf-8"/>{_FONTS}
<style>
  *{{box-sizing:border-box;margin:0;padding:0;}}
  html,body{{width:1080px;height:1920px;overflow:hidden;background:#06214D;}}
  .c{{position:relative;width:1080px;height:1920px;}}
  .top-photo{{position:absolute;left:0;right:0;top:0;height:860px;background:url("{group}") 22% bottom/cover no-repeat;}}
  .fade{{position:absolute;left:0;right:0;top:590px;height:290px;background:linear-gradient(180deg,transparent 0%,#06214D 92%);}}
  .badge-top{{position:absolute;left:54px;top:86px;display:flex;align-items:center;gap:16px;background:rgba(6,33,77,0.92);color:#fff;padding:12px 30px 12px 14px;border-radius:999px;border:3px solid #FFE600;box-shadow:0 12px 28px rgba(0,0,0,0.4);}}
  .badge-top img{{width:66px;height:66px;border-radius:50%;background:#fff;padding:2px;}}
  .badge-top span{{font-family:'Poppins',sans-serif;font-weight:900;font-size:28px;letter-spacing:0.6px;}}
  .bottom{{position:absolute;left:0;right:0;top:845px;bottom:0;background:linear-gradient(175deg,#06214D 0%,#04122b 100%);padding:48px 66px 140px;display:flex;flex-direction:column;align-items:center;text-align:center;}}
  .tag{{background:#EA580C;color:#fff;font-family:'Poppins',sans-serif;font-weight:900;font-style:italic;font-size:36px;padding:10px 42px;border-radius:14px;transform:skewX(-10deg);border:3px solid #fff;box-shadow:0 10px 24px rgba(234,88,12,0.45);}}
  .sem{{margin-top:44px;font-family:'Poppins','Baloo Chettan 2',sans-serif;font-weight:900;font-size:{l1_px + 10}px;color:#FFE600;line-height:1.1;max-width:940px;}}
  .hero{{margin-top:10px;font-family:'Poppins','Baloo Chettan 2',sans-serif;font-weight:800;font-size:{hero_px + 8}px;color:#FFFFFF;line-height:1.08;text-shadow:0 10px 0 #C8102E;max-width:940px;}}
  .yellow-box{{margin-top:44px;width:100%;background:#FFE600;color:#0F172A;border-radius:28px;padding:28px 36px;font-family:'Poppins','Baloo Chettan 2',sans-serif;font-weight:800;font-size:48px;line-height:1.24;box-shadow:0 18px 40px rgba(0,0,0,0.4);}}
  .sub{{margin-top:34px;font-family:'Poppins','Baloo Chettan 2',sans-serif;font-weight:700;font-size:38px;color:#E2E8F0;max-width:920px;}}
  .cta{{margin-top:64px;background:#16A34A;border:5px solid #FFFFFF;border-radius:999px;padding:20px 64px;font-family:'Poppins','Baloo Chettan 2',sans-serif;font-weight:900;font-size:42px;color:#FFFFFF;box-shadow:0 16px 38px rgba(22,163,74,0.45);}}
</style></head><body><div class="c">
  <div class="top-photo"></div>
  <div class="fade"></div>
  <div class="badge-top"><img src="{seal}"/><span>TROLL CALICUT UNIVERSITY</span></div>
  <div class="bottom">
    <div class="tag">{kicker}</div>
    <div class="sem">{line1}</div>
    <div class="hero">{hero}</div>
    <div class="yellow-box">{highlight}</div>
    <div class="sub">{footer}</div>
    <div class="cta">Comment "DM" for Link 🔗</div>
  </div>
</div></body></html>"""

    # Default: blurred_card (Style 2)
    return f"""<!doctype html><html lang="ml"><head><meta charset="utf-8"/>{_FONTS}
<style>
  *{{box-sizing:border-box;margin:0;padding:0;}}
  html,body{{width:1080px;height:1920px;overflow:hidden;background:#0a1628;}}
  .c{{position:relative;width:1080px;height:1920px;display:flex;flex-direction:column;align-items:center;padding:130px 60px 140px;}}
  .bg{{position:absolute;inset:-40px;background:url("{cheer}") center/cover no-repeat;filter:blur(22px) brightness(0.45) saturate(1.25);}}
  .vign{{position:absolute;inset:0;background:linear-gradient(180deg,rgba(6,33,77,0.74) 0%,rgba(6,33,77,0.28) 50%,rgba(6,15,30,0.90) 100%);}}
  .pill-top{{position:relative;z-index:2;background:#FFE600;color:#06214D;font-family:'Poppins',sans-serif;font-weight:900;font-size:36px;padding:14px 42px;border-radius:999px;box-shadow:0 12px 30px rgba(0,0,0,0.4);letter-spacing:1px;}}
  .card{{position:relative;z-index:2;margin-top:90px;width:900px;background:#FFFFFF;border-radius:48px;overflow:hidden;box-shadow:0 40px 90px rgba(0,0,0,0.65);border:10px solid #FFFFFF;transform:rotate(-1.8deg);}}
  .card-top{{background:linear-gradient(135deg,#06214D,#0E3A85);padding:34px 40px;display:flex;align-items:center;justify-content:space-between;color:#fff;}}
  .card-top-l{{display:flex;align-items:center;gap:16px;font-family:'Poppins',sans-serif;font-weight:800;font-size:30px;}}
  .card-top-l img{{width:72px;height:72px;border-radius:50%;background:#fff;padding:2px;}}
  .badge{{background:#DC1E24;padding:10px 24px;border-radius:14px;font-family:'Poppins',sans-serif;font-weight:900;font-size:26px;}}
  .card-body{{padding:68px 46px 58px;text-align:center;}}
  .c-sem{{font-family:'Poppins','Baloo Chettan 2',sans-serif;font-weight:900;font-size:{l1_px}px;color:#06214D;line-height:1.15;}}
  .c-hero{{font-family:'Poppins','Baloo Chettan 2',sans-serif;font-weight:800;font-size:{hero_px}px;line-height:1.08;color:#C8102E;margin-top:8px;}}
  .c-bar{{margin:36px auto 0;display:inline-block;background:#FFE600;border-radius:20px;padding:18px 36px;font-family:'Poppins','Baloo Chettan 2',sans-serif;font-weight:800;font-size:44px;line-height:1.22;color:#0F172A;max-width:790px;}}
  .c-foot{{margin-top:34px;font-family:'Poppins','Baloo Chettan 2',sans-serif;font-weight:700;font-size:36px;color:#475569;}}
  .card-img{{width:100%;height:310px;background:url("{gate}") center/cover no-repeat;}}
  .bot{{position:relative;z-index:2;margin-top:104px;text-align:center;}}
  .bot-main{{background:linear-gradient(90deg,#DC1E24,#E11D48);color:#fff;font-family:'Poppins','Baloo Chettan 2',sans-serif;font-weight:900;font-size:46px;padding:22px 62px;border-radius:999px;border:5px solid #FFE600;box-shadow:0 18px 46px rgba(220,30,36,0.5);}}
</style></head><body><div class="c">
  <div class="bg"></div><div class="vign"></div>
  <div class="pill-top">🔔 CALICUT UNIVERSITY UPDATE</div>
  <div class="card">
    <div class="card-top">
      <div class="card-top-l"><img src="{seal}"/>TCU NEWS</div>
      <div class="badge">{cal_badge}</div>
    </div>
    <div class="card-body">
      <div class="c-sem">{line1}</div>
      <div class="c-hero">{hero}</div>
      <div class="c-bar">{highlight}</div>
      <div class="c-foot">{footer}</div>
    </div>
    <div class="card-img"></div>
  </div>
  <div class="bot">
    <div class="bot-main">💬 കമന്റ് ചെയ്യൂ: "DM"</div>
  </div>
</div></body></html>"""


def _render_styled_frame(style: str, headline: str, date_badge: str, out_png: Path) -> bool:
    try:
        from playwright.sync_api import sync_playwright

        html_str = _build_trial_html(style=style, headline=headline, date_badge=date_badge)
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(viewport={"width": 1080, "height": 1920}, device_scale_factor=1)
            page.set_content(html_str, wait_until="networkidle")
            page.evaluate("() => document.fonts.ready")
            page.wait_for_timeout(450)
            page.screenshot(path=str(out_png), full_page=False)
            browser.close()
        return out_png.exists()
    except Exception as exc:
        print(f"[WARN] Styled Trial Reel HTML render failed ({type(exc).__name__}: {exc}); using blurred fallback.")
        return False


def _render_blurred_poster_fallback(poster_path: Path, out_png: Path) -> None:
    """Distinct blurred-backdrop card layout even when no headline text is available."""
    with Image.open(poster_path) as im:
        src = im.convert("RGB")
        bg = src.resize((1080, 1920), Image.Resampling.LANCZOS).filter(ImageFilter.GaussianBlur(radius=34))
        dark = Image.new("RGBA", (1080, 1920), (6, 22, 52, 130))
        canvas = Image.alpha_composite(bg.convert("RGBA"), dark).convert("RGB")
        fg = src.copy()
        fg.thumbnail((940, 1460), Image.Resampling.LANCZOS)
        x = (1080 - fg.width) // 2
        y = (1920 - fg.height) // 2
        canvas.paste(fg, (x, y))
        canvas.save(out_png, format="PNG")


def build_trial_reel_mp4(
    poster_path: Path,
    output_mp4: Path,
    duration_s: int = 6,
    headline: str = "",
    date_badge: str = "",
    style: Optional[str] = None,
) -> Path:
    """Create a dynamic 1080x1920 (9:16) H.264 Trial Reel MP4 distinct from the Feed poster."""
    import imageio_ffmpeg

    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    output_mp4 = Path(output_mp4)
    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    tmp_frame = output_mp4.with_suffix(".frame.png")

    chosen_style = style if style in TRIAL_STYLES else pick_trial_style(f"{poster_path.name}:{headline}")
    rendered = False
    if headline and headline.strip():
        rendered = _render_styled_frame(chosen_style, headline.strip(), date_badge, tmp_frame)
    if not rendered:
        _render_blurred_poster_fallback(Path(poster_path), tmp_frame)

    fps = 30
    total_frames = duration_s * fps
    # Gentle smooth zoom-in (1.00 -> 1.055) + animated golden bottom progress bar
    vf = (
        f"scale=1160:-1,zoompan=z='min(zoom+0.00032,1.06)':x='iw/2-(iw/zoom/2)':"
        f"y='ih/2-(ih/zoom/2)':d={total_frames}:s=1080x1920:fps={fps},"
        f"drawbox=x=70:y=ih-96:w=iw-140:h=12:color=white@0.28:t=fill,"
        f"drawbox=x=70:y=ih-96:w='max(8,(iw-140)*t/{duration_s})':h=12:color=#FFE600@0.98:t=fill,"
        f"format=yuv420p"
    )
    cmd = [
        ffmpeg_exe,
        "-y",
        "-i", str(tmp_frame),
        "-f", "lavfi",
        "-t", str(duration_s),
        "-i", "anullsrc=channel_layout=stereo:sample_rate=44100",
        "-vf", vf,
        "-t", str(duration_s),
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "22",
        "-pix_fmt", "yuv420p",
        "-r", str(fps),
        "-c:a", "aac",
        "-b:a", "64k",
        "-shortest",
        "-movflags", "+faststart",
        str(output_mp4),
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        if proc.returncode != 0 or not output_mp4.exists():
            raise RuntimeError(f"ffmpeg failed ({proc.returncode}): {(proc.stderr or '')[-400:]}")
    finally:
        tmp_frame.unlink(missing_ok=True)

    return output_mp4
