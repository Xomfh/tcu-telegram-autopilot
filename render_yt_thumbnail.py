"""Render razor-sharp 1280x720 (16:9) Troll Calicut University YouTube thumbnails.

Matches the channel's exact broadcast thumbnail aesthetic:
- Left: Sunny University of Calicut campus gate + Kerala students reading newspaper
- Slanted bold banner: 'CALICUT UNIVERSITY' / 'DAILY NEWS' (or 'LATEST UPDATE')
  in Deep Navy (#06214D), Crimson Red (#C6141A), and Bright Yellow (#FFE600)
- Right: Dark navy diagonal panel with yellow square bullets (■) and bold
  white + yellow-highlighted Malayalam headlines separated by thin white rules
- Rendered via HTML/CSS + Playwright/Chromium with Google Fonts (Noto Sans Malayalam + Poppins)
  so Malayalam glyphs are 100% crisp with zero AI text distortion.
"""

from __future__ import annotations

import base64
import html
import re
from pathlib import Path
from typing import Iterable

ROOT = Path(__file__).resolve().parent
BG_PATH = ROOT / "assets" / "yt_daily_bg.jpg"


def _bg_data_uri() -> str:
    raw = BG_PATH.read_bytes()
    return "data:image/jpeg;base64," + base64.b64encode(raw).decode("ascii")


def _short_bullet(text: str, max_len: int = 62) -> str:
    cleaned = re.sub(r"\s+", " ", (text or "")).strip()
    if len(cleaned) <= max_len:
        return cleaned
    return cleaned[: max_len - 1].rsplit(" ", 1)[0].strip(" ,:-") + "…"


def _format_headline_html(raw: str, idx: int) -> str:
    escaped = html.escape(_short_bullet(raw, 62))
    # Highlight short key phrases in bright yellow like the channel's reference model
    if idx % 2 == 1:
        parts = escaped.split()
        if len(parts) >= 4:
            split_at = max(2, len(parts) // 2)
            return (
                " ".join(parts[:split_at])
                + ' <span class="hl">'
                + " ".join(parts[split_at:])
                + "</span>"
            )
    return escaped


def build_thumbnail_html(
    headlines: Iterable[str],
    top_label: str = "CALICUT UNIVERSITY",
    sub_label: str = "DAILY NEWS",
    date_badge: str = "",
    style: str = "navy",
) -> str:
    items = [h.strip() for h in headlines if h and h.strip()][:5]
    if not items:
        items = ["ഇന്നത്തെ പ്രധാന കാലിക്കറ്റ് യൂണിവേഴ്സിറ്റി വാർത്തകൾ & അപ്ഡേറ്റുകൾ"]

    n = len(items)
    if n <= 2:
        font_px = 39
        pad_v = 26
    elif n == 3:
        font_px = 33
        pad_v = 22
    elif n == 4:
        font_px = 28
        pad_v = 18
    else:
        font_px = 24
        pad_v = 14

    rows_html = "\n".join(
        f'''
        <div class="bullet-row" style="padding:{pad_v}px 0;">
          <div class="sq"></div>
          <div class="bt" style="font-size:{font_px}px;">{_format_headline_html(h, i)}</div>
        </div>
        '''
        for i, h in enumerate(items)
    )

    badge_html = (
        f'<div class="date-badge">{html.escape(date_badge)}</div>' if date_badge else ""
    )

    bg_uri = _bg_data_uri()

    if style == "card":
        return f"""<!doctype html>
<html lang="ml">
<head>
<meta charset="utf-8" />
<link rel="preconnect" href="https://fonts.googleapis.com" />
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
<link href="https://fonts.googleapis.com/css2?family=Noto+Sans+Malayalam:wght@600;700;800;900&family=Poppins:ital,wght@0,800;0,900;1,800;1,900&display=swap" rel="stylesheet" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{ width: 1280px; height: 720px; overflow: hidden; background: #04132e; }}
  .canvas {{
    position: relative; width: 1280px; height: 720px;
    background: url("{bg_uri}") center center / cover no-repeat;
  }}
  .shade {{
    position: absolute; inset: 0;
    background: linear-gradient(90deg, rgba(0,0,0,0.02) 0%, rgba(0,0,0,0.06) 44%, rgba(3,15,38,0.65) 100%);
  }}
  .banner {{
    position: absolute; top: 34px; right: 28px; width: 730px; z-index: 4;
    display: flex; flex-direction: column; align-items: flex-end;
    transform: skewX(-10deg) rotate(-1.5deg);
    filter: drop-shadow(0 12px 24px rgba(0,0,0,0.55));
  }}
  .b-top {{
    background: linear-gradient(90deg, #06214D 0%, #0A3981 100%);
    border: 4px solid #FFE600; border-bottom: none;
    color: #FFFFFF; padding: 10px 30px; border-radius: 14px 14px 4px 4px;
    font-family: 'Poppins', sans-serif; font-weight: 900; font-style: italic;
    font-size: 46px; line-height: 1.04; letter-spacing: 0.5px;
    text-shadow: 0 3px 10px rgba(0,0,0,0.45);
  }}
  .b-sub {{
    margin-top: -4px; margin-right: 12px;
    background: linear-gradient(90deg, #FFD400 0%, #FFE600 100%);
    color: #071936; padding: 8px 34px; border-radius: 8px;
    border: 4px solid #FFFFFF;
    font-family: 'Poppins', sans-serif; font-weight: 900; font-style: italic;
    font-size: 52px; line-height: 1.0; letter-spacing: 1px;
  }}
  .card {{
    position: absolute; right: 24px; bottom: 28px; width: 530px; top: 205px; z-index: 3;
    background: rgba(8, 16, 30, 0.90);
    border: 3.5px solid #FFE600; border-radius: 22px;
    padding: 18px 26px; display: flex; flex-direction: column; justify-content: center;
    box-shadow: 0 18px 40px rgba(0,0,0,0.55);
  }}
  .bullet-row {{
    display: flex; align-items: flex-start; gap: 16px;
    border-bottom: 1.5px solid rgba(255,255,255,0.28);
  }}
  .bullet-row:last-child {{ border-bottom: none; }}
  .sq {{
    width: 18px; height: 18px; min-width: 18px; margin-top: 11px;
    background: #FFE600; border-radius: 3px;
    box-shadow: 0 0 10px rgba(255,230,0,0.55);
  }}
  .bt {{
    color: #FFFFFF; font-family: 'Noto Sans Malayalam', 'Poppins', sans-serif;
    font-weight: 800; line-height: 1.28;
    text-shadow: 0 2px 6px rgba(0,0,0,0.55);
  }}
  .hl {{ color: #FFE600; }}
  .date-badge {{
    position: absolute; left: 26px; top: 24px; z-index: 4;
    background: #C6141A; color: #FFFFFF; border: 3px solid #FFE600;
    border-radius: 999px; padding: 8px 22px;
    font-family: 'Poppins', sans-serif; font-weight: 800; font-size: 22px;
    letter-spacing: 0.5px; box-shadow: 0 8px 18px rgba(0,0,0,0.45);
  }}
</style>
</head>
<body>
<div class="canvas">
  <div class="shade"></div>
  {badge_html}
  <div class="banner">
    <div class="b-top">{html.escape(top_label)}</div>
    <div class="b-sub">{html.escape(sub_label)}</div>
  </div>
  <div class="card">{rows_html}</div>
</div>
</body>
</html>"""

    # Default "navy" style — matches reference photo_2027-01-01_00-01-04.jpg
    return f"""<!doctype html>
<html lang="ml">
<head>
<meta charset="utf-8" />
<link rel="preconnect" href="https://fonts.googleapis.com" />
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
<link href="https://fonts.googleapis.com/css2?family=Noto+Sans+Malayalam:wght@600;700;800;900&family=Poppins:ital,wght@0,800;0,900;1,800;1,900&display=swap" rel="stylesheet" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{ width: 1280px; height: 720px; overflow: hidden; background: #04132e; }}
  .canvas {{
    position: relative; width: 1280px; height: 720px;
    background: url("{bg_uri}") -55px center / cover no-repeat;
  }}
  .right-panel {{
    position: absolute; top: 0; right: 0; bottom: 0; width: 515px; z-index: 2;
    background: linear-gradient(155deg, rgba(4,24,62,0.96) 0%, rgba(7,35,84,0.97) 55%, rgba(2,14,38,0.98) 100%);
    clip-path: polygon(10% 0, 100% 0, 100% 100%, 0% 100%);
    box-shadow: -14px 0 36px rgba(0,0,0,0.45);
  }}
  .right-accent {{
    position: absolute; top: 0; right: 0; bottom: 0; width: 523px; z-index: 1;
    background: linear-gradient(180deg, #FFE600 0%, #FFB800 100%);
    clip-path: polygon(10% 0, 100% 0, 100% 100%, 0% 100%);
  }}
  .bullets {{
    position: absolute; top: 24px; bottom: 24px; right: 26px; width: 440px; z-index: 3;
    display: flex; flex-direction: column; justify-content: center;
  }}
  .bullet-row {{
    display: flex; align-items: flex-start; gap: 15px;
    border-bottom: 1.5px solid rgba(255,255,255,0.28);
  }}
  .bullet-row:last-child {{ border-bottom: none; }}
  .sq {{
    width: 17px; height: 17px; min-width: 17px; margin-top: 10px;
    background: #FFE600; border-radius: 2px;
    box-shadow: 0 0 10px rgba(255,230,0,0.6);
  }}
  .bt {{
    color: #FFFFFF; font-family: 'Noto Sans Malayalam', 'Poppins', sans-serif;
    font-weight: 800; line-height: 1.28;
    text-shadow: 0 2px 6px rgba(0,0,0,0.5);
  }}
  .hl {{ color: #FFE600; }}
  .banner {{
    position: absolute; left: 26px; bottom: 26px; z-index: 4;
    transform: skewX(-10deg);
    filter: drop-shadow(0 12px 24px rgba(0,0,0,0.6));
  }}
  .b-top {{
    display: inline-block;
    background: linear-gradient(90deg, #B90F17 0%, #E01E26 100%);
    border-left: 8px solid #FFE600;
    border-top: 3px solid #FFE600;
    border-right: 3px solid #FFE600;
    color: #FFFFFF; padding: 10px 28px 8px 24px;
    font-family: 'Poppins', sans-serif; font-weight: 900; font-style: italic;
    font-size: 48px; line-height: 1.02; letter-spacing: 0.4px;
    text-shadow: 0 4px 10px rgba(0,0,0,0.45);
  }}
  .b-sub {{
    display: table; margin-top: -2px; margin-left: 52px;
    background: linear-gradient(90deg, #06214D 0%, #0C3B87 100%);
    border: 4px solid #FFE600;
    color: #FFFFFF; padding: 6px 34px 8px 34px;
    font-family: 'Poppins', sans-serif; font-weight: 900; font-style: italic;
    font-size: 52px; line-height: 1.0; letter-spacing: 1px;
    text-shadow: 0 3px 8px rgba(0,0,0,0.4);
  }}
  .date-badge {{
    position: absolute; left: 24px; top: 24px; z-index: 4;
    background: #C6141A; color: #FFFFFF; border: 3px solid #FFE600;
    border-radius: 999px; padding: 7px 20px;
    font-family: 'Poppins', sans-serif; font-weight: 800; font-size: 21px;
    letter-spacing: 0.5px; box-shadow: 0 8px 18px rgba(0,0,0,0.45);
  }}
</style>
</head>
<body>
<div class="canvas">
  {badge_html}
  <div class="right-accent"></div>
  <div class="right-panel"></div>
  <div class="bullets">{rows_html}</div>
  <div class="banner">
    <div class="b-top">{html.escape(top_label)}</div>
    <div class="b-sub">{html.escape(sub_label)}</div>
  </div>
</div>
</body>
</html>"""


def render_yt_thumbnail(
    headlines: Iterable[str],
    output_path: Path,
    top_label: str = "CALICUT UNIVERSITY",
    sub_label: str = "DAILY NEWS",
    date_badge: str = "",
    style: str = "navy",
) -> Path:
    from playwright.sync_api import sync_playwright

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    html_str = build_thumbnail_html(
        headlines=headlines,
        top_label=top_label,
        sub_label=sub_label,
        date_badge=date_badge,
        style=style,
    )
    html_file = output_path.with_suffix(".html")
    html_file.write_text(html_str, encoding="utf-8")

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
        page.set_content(html_str, wait_until="networkidle")
        page.evaluate("() => document.fonts.ready")
        page.wait_for_timeout(450)
        page.screenshot(path=str(output_path), full_page=False)
        browser.close()

    return output_path


if __name__ == "__main__":
    out = ROOT / "output" / "preview_yt_thumb.png"
    render_yt_thumbnail(
        headlines=[
            "ഗവേഷകവിദ്യാർത്ഥി യൂണിയൻ തിരഞ്ഞെടുപ്പ് 12-ന്",
            "അഞ്ചാം സെമസ്റ്റർ CBCSS-UG പരീക്ഷാഫലം പ്രസിദ്ധീകരിച്ചു",
            "ടൈംടേബിൾ & റിവാലുവേഷൻ അപ്ഡേറ്റ്സ്",
            "കാലിക്കറ്റ് സർവകലാശാല പ്രധാന വാർത്തകൾ",
        ],
        output_path=out,
        date_badge="31 DEC 2026",
        style="navy",
    )
    print("Rendered:", out)
