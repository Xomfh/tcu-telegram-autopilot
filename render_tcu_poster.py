"""Render exact Troll Calicut University (TCU) 1080x1440 single & grouped digest posters."""

from __future__ import annotations

import asyncio
import html
import os
import re
from pathlib import Path
from typing import List, Optional

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"

CATEGORY_STYLE = {
    "result": {
        "h1": "പരീക്ഷാഫലം",
        "h2": "പ്രസിദ്ധീകരിച്ചു!",
        "pill": "results.uoc.ac.in",
        "short": "RESULT",
        "note": "ഫലം പരിശോധിക്കാൻ results.uoc.ac.in സന്ദർശിക്കുക.",
        "tag_ml": "പുതിയ പരീക്ഷാഫലം പ്രസിദ്ധീകരിച്ചു! 📢",
        "hashtags": "#CalicutUniversity #CUResults #CUUpdates #CalicutUniversityResults #PareekshaBhavan",
    },
    "revaluation": {
        "h1": "പുനർമൂല്യനിർണയ",
        "h2": "ഫലം വന്നു!",
        "pill": "results.uoc.ac.in",
        "short": "REVAL",
        "note": "പുതുക്കിയ ഫലം പരിശോധിക്കാൻ results.uoc.ac.in സന്ദർശിക്കുക.",
        "tag_ml": "പുനർമൂല്യനിർണയ / സ്ക്രൂട്ടിനി ഫലം വന്നു! 📢",
        "hashtags": "#CalicutUniversity #CUResults #RevaluationResult #CUUpdates #PareekshaBhavan",
    },
    "postponement": {
        "h1": "പ്രധാന പരീക്ഷാ",
        "h2": "മാറ്റം / അറിയിപ്പ്!",
        "pill": "pareekshabhavan.uoc.ac.in",
        "short": "ALERT",
        "note": "പരീക്ഷ മാറ്റിയതോ റദ്ദാക്കിയതോ സംബന്ധിച്ച ഔദ്യോഗിക വിവരം ഉറപ്പാക്കുക.",
        "tag_ml": "പരീക്ഷാ മാറ്റം / അടിയന്തര അറിയിപ്പ്! 🚨",
        "hashtags": "#CalicutUniversity #CUExamPostponed #CUUpdates #PareekshaBhavan #ExamAlert",
    },
    "timetable": {
        "h1": "പരീക്ഷാ",
        "h2": "ടൈംടേബിൾ!",
        "pill": "pareekshabhavan.uoc.ac.in",
        "short": "TIME TABLE",
        "note": "പൂർണ്ണ ടൈംടേബിൾ PDF pareekshabhavan.uoc.ac.in-ൽ ലഭ്യമാണ്.",
        "tag_ml": "പുതിയ പരീക്ഷാ ടൈംടേബിൾ പ്രസിദ്ധീകരിച്ചു! 📅",
        "hashtags": "#CalicutUniversity #CUTimeTable #CUExams #PareekshaBhavan #CUUpdates",
    },
    "notification": {
        "h1": "പരീക്ഷാഭവൻ",
        "h2": "നോട്ടിഫിക്കേഷൻ!",
        "pill": "pareekshabhavan.uoc.ac.in",
        "short": "NOTICE",
        "note": "കൂടുതൽ വിവരങ്ങൾക്കും PDF-നും pareekshabhavan.uoc.ac.in സന്ദർശിക്കുക.",
        "tag_ml": "കാലിക്കറ്റ് യൂണിവേഴ്സിറ്റി പുതിയ നോട്ടിഫിക്കേഷൻ! 🔔",
        "hashtags": "#CalicutUniversity #CUNotification #PareekshaBhavan #CUUpdates #UOCUpdates",
    },
    "news": {
        "h1": "യൂണിവേഴ്സിറ്റി",
        "h2": "വാർത്ത!",
        "pill": "CALICUT UNIVERSITY",
        "short": "NEWS",
        "note": "കൂടുതൽ വിവരങ്ങൾ uoc.ac.in വെബ്സൈറ്റിൽ ലഭ്യമാണ്.",
        "tag_ml": "കാലിക്കറ്റ് യൂണിവേഴ്സിറ്റി പ്രധാന വാർത്ത! 📰",
        "hashtags": "#CalicutUniversity #CUNews #UOCUpdates #KeralaStudents #CUUpdates",
    },
}

AUDIENCE_STYLE = {
    "ug": {
        "h1": "യുജി പുതിയ",
        "h2": "അപ്ഡേറ്റുകൾ!",
        "tag_ml": "UG പുതിയ അപ്ഡേറ്റുകൾ ഒരുമിച്ച്! 📢",
        "hashtags": "#CalicutUniversity #CUUGUpdates #CUResults #CUUpdates #PareekshaBhavan",
        "pill_suffix": "UG അപ്ഡേറ്റുകൾ",
    },
    "pg": {
        "h1": "പിജി / എൻട്രൻസ്",
        "h2": "അപ്ഡേറ്റുകൾ!",
        "tag_ml": "PG / Entrance പുതിയ അപ്ഡേറ്റുകൾ ഒരുമിച്ച്! 📢",
        "hashtags": "#CalicutUniversity #CUPGUpdates #CUEntrance #CUUpdates #PareekshaBhavan",
        "pill_suffix": "PG അപ്ഡേറ്റുകൾ",
    },
    "general": {
        "h1": "കാലിക്കറ്റ് യൂണിവേഴ്സിറ്റി",
        "h2": "പ്രധാന അറിയിപ്പുകൾ!",
        "tag_ml": "പ്രധാന പൊതു അപ്ഡേറ്റുകൾ ഒരുമിച്ച്! 📢",
        "hashtags": "#CalicutUniversity #CUNews #CUNotification #CUUpdates #UOCUpdates",
        "pill_suffix": "അപ്ഡേറ്റുകൾ",
    },
}


def _format_malayalam_date(raw_date: str) -> str:
    if not raw_date:
        return ""
    months = {
        "01": "ജനുവരി", "02": "ഫെബ്രുവരി", "03": "മാർച്ച്", "04": "ഏപ്രിൽ",
        "05": "മെയ്", "06": "ജൂൺ", "07": "ജൂലൈ", "08": "ഓഗസ്റ്റ്",
        "09": "സെപ്റ്റംബർ", "10": "ഒക്ടോബർ", "11": "നവംബർ", "12": "ഡിസംബർ",
        "jan": "ജനുവരി", "feb": "ഫെബ്രുവരി", "mar": "മാർച്ച്", "apr": "ഏപ്രിൽ",
        "may": "മെയ്", "jun": "ജൂൺ", "jul": "ജൂലൈ", "aug": "ഓഗസ്റ്റ്",
        "sep": "സെപ്റ്റംബർ", "oct": "ഒക്ടോബർ", "nov": "നവംബർ", "dec": "ഡിസംബർ",
    }
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", raw_date.strip())
    if m:
        return f"{m.group(1)} {months.get(m.group(2), m.group(2))} {int(m.group(3))}"
    m2 = re.match(r"(\d{1,2})\s+([A-Za-z]{3})\s+(\d{4})", raw_date.strip())
    if m2:
        return f"{m2.group(3)} {months.get(m2.group(2).lower(), m2.group(2))} {int(m2.group(1))}"
    return raw_date.strip()


def _shorten_title(title: str, max_len: int) -> str:
    t = re.sub(r"\s+", " ", title).strip()
    if len(t) <= max_len:
        return t
    return t[: max_len - 3].rsplit(" ", 1)[0] + "..."


def _base_shell(inner_html: str, extra_css: str) -> str:
    gate_uri = (ASSETS / "cu_gate.png").as_uri()
    logo_uri = (ASSETS / "tcu_logo_clean.png").as_uri()
    qr_code_path = ASSETS / "tcu_qr_code.png"
    qr_cta_path = ASSETS / "tcu_qr_cta.png"
    if qr_code_path.exists() and qr_cta_path.exists():
        qr_html = (
            '<div class="qr-card">'
            f'<div class="qr-box"><img src="{qr_code_path.as_uri()}" alt="TCU QR"></div>'
            '<div class="qr-sep"></div>'
            f'<img class="qr-cta" src="{qr_cta_path.as_uri()}" alt="Scan QR to join TCU">'
            '</div>'
        )
    elif qr_code_path.exists():
        qr_html = (
            '<div class="qr-card">'
            f'<div class="qr-box"><img src="{qr_code_path.as_uri()}" alt="TCU QR"></div>'
            '</div>'
        )
    else:
        qr_html = ""
    return f"""<!DOCTYPE html>
<html lang="ml">
<head>
<meta charset="UTF-8">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Baloo+Chettan+2:wght@700;800&family=Noto+Sans+Malayalam:wght@500;600;700;800;900&family=Poppins:wght@600;700;800;900&display=swap" rel="stylesheet">
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: 1080px;
    height: 1440px;
    overflow: hidden;
    background: #FFFFFF;
    font-family: 'Noto Sans Malayalam', 'Poppins', sans-serif;
    color: #111111;
  }}
  .canvas {{
    position: relative;
    width: 1080px;
    height: 1440px;
    background: #FFFFFF;
    overflow: hidden;
  }}
  .header {{
    position: absolute;
    top: 22px;
    left: 28px;
    right: 28px;
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    z-index: 10;
  }}
  .brand {{
    font-family: 'Poppins', sans-serif;
    font-size: 36px;
    font-weight: 700;
    line-height: 1.1;
    color: #4A4A4A;
    letter-spacing: -0.01em;
    margin-top: 6px;
  }}
  .brand span {{
    display: block;
    color: #444444;
  }}
  .logo {{
    width: 142px;
    height: auto;
    object-fit: contain;
  }}
  .gate-wrap {{
    position: absolute;
    left: 0;
    right: 0;
    bottom: 0;
    height: 520px;
    z-index: 1;
    overflow: hidden;
  }}
  .gate-img {{
    position: absolute;
    left: 0;
    bottom: 0;
    width: 1080px;
    height: auto;
    min-height: 520px;
    object-fit: cover;
    object-position: center bottom;
    filter: contrast(1.03) saturate(1.06);
  }}
  .gate-sky-fade {{
    position: absolute;
    top: 0;
    left: 0;
    right: 0;
    height: 145px;
    background: linear-gradient(180deg, #FFFFFF 0%, rgba(255,255,255,0.88) 38%, rgba(255,255,255,0) 100%);
    z-index: 2;
  }}
  .qr-card {{
    position: absolute;
    right: 18px;
    bottom: 18px;
    display: flex;
    align-items: center;
    gap: 10px;
    background: #FFFFFF;
    border-radius: 18px;
    padding: 8px 12px 8px 10px;
    box-shadow: 0 8px 26px rgba(0, 0, 0, 0.34);
    border: 3px solid #DC1F26;
    z-index: 12;
  }}
  .qr-box {{
    position: relative;
    width: 162px;
    height: 162px;
    flex-shrink: 0;
    background: #FFFFFF;
    padding: 4px;
    border-radius: 10px;
  }}
  .qr-box img {{
    display: block;
    width: 100%;
    height: 100%;
    image-rendering: pixelated;
  }}
  .qr-sep {{
    width: 2px;
    height: 124px;
    background: #CBD5E1;
    border-radius: 2px;
    flex-shrink: 0;
  }}
  .qr-cta {{
    display: block;
    width: 318px;
    height: auto;
    flex-shrink: 0;
  }}
  {extra_css}
</style>
</head>
<body>
  <div class="canvas">
    <div class="header">
      <div class="brand">
        Troll calicut university
        <span>News - TCU</span>
      </div>
      <img class="logo" src="{logo_uri}" alt="TCU Logo">
    </div>
    {inner_html}
    <div class="gate-wrap">
      <img class="gate-img" src="{gate_uri}" alt="University of Calicut Gate">
      <div class="gate-sky-fade"></div>
    </div>
    {qr_html}
  </div>
</body>
</html>
"""


def build_tcu_html(
    headline_line1: str,
    headline_line2: str,
    body_text: str,
    pill_text: str,
    footer_note: str = "",
    compact: bool = False,
) -> str:
    """Exact single-update white-canvas / red-headline / black-body / yellow-pill / CU-gate-bottom TCU poster."""
    text_len = len(body_text)
    if text_len > 210:
        hl_size, body_size, pill_size, note_size = "68px", "25px", "32px", "26px"
    elif compact or text_len > 105:
        hl_size, body_size, pill_size, note_size = "74px", "31px", "35px", "29px"
    else:
        hl_size, body_size, pill_size, note_size = "86px", "38px", "40px", "32px"

    combined_hl = f"{headline_line1} {headline_line2}".strip()
    if len(combined_hl) > 54:
        hl_size = "46px"
    elif len(combined_hl) > 38:
        hl_size = "54px"
    elif len(combined_hl) > 26:
        hl_size = "62px"
    elif text_len > 210:
        hl_size = "66px"
    elif compact or text_len > 105:
        hl_size = "72px"
    else:
        hl_size = "82px"

    footer_html = (
        f'<div class="extra-text">{html.escape(footer_note)}</div>'
        if footer_note
        else ""
    )
    hl_html = (
        f"{html.escape(headline_line1)}<br>{html.escape(headline_line2)}"
        if headline_line2
        else html.escape(headline_line1)
    )
    extra_css = f"""
    .content {{
      position: absolute;
      top: 152px;
      left: 56px;
      right: 56px;
      bottom: 432px;
      z-index: 5;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      text-align: center;
      gap: 22px;
    }}
    .headline {{
      font-family: 'Poppins', 'Baloo Chettan 2', 'Noto Sans Malayalam', sans-serif;
      font-size: {hl_size};
      font-weight: 800;
      line-height: 1.22;
      color: #DC1F26;
      letter-spacing: -0.012em;
      max-width: 960px;
      word-break: break-word;
    }}
    .body-text {{
      font-size: {body_size};
      font-weight: 700;
      line-height: 1.38;
      color: #111111;
      max-width: 940px;
      word-break: break-word;
    }}
    .yellow-pill {{
      display: inline-block;
      background: #FFE600;
      color: #111111;
      font-family: 'Poppins', 'Noto Sans Malayalam', sans-serif;
      font-size: {pill_size};
      font-weight: 800;
      line-height: 1.28;
      padding: 15px 44px;
      border-radius: 999px;
      max-width: 940px;
    }}
    .extra-text {{
      font-size: {note_size};
      font-weight: 700;
      line-height: 1.38;
      color: #111111;
      max-width: 900px;
    }}
    """
    inner = f"""
    <div class="content">
      <div class="headline">{hl_html}</div>
      <div class="body-text">{html.escape(body_text)}</div>
      <div class="yellow-pill">{html.escape(pill_text)}</div>
      {footer_html}
    </div>
    """
    return _base_shell(inner, extra_css)


def build_tcu_digest_html(audience: str, updates: List[object]) -> str:
    """Grouped TCU digest poster matching the exact white/red/yellow/CU-gate template."""
    style = AUDIENCE_STYLE.get(audience, AUDIENCE_STYLE["general"])
    total = len(updates)

    # Fit comfortably in the white zone above the CU gate (y=150..985)
    max_visible = 8
    shown = updates[:max_visible]
    overflow = total - len(shown)

    if len(shown) <= 3:
        hl_size, item_font, pad_y, gap_px, title_cap, pill_size = "72px", "26px", "14px", "12px", 130, "30px"
    elif len(shown) <= 5:
        hl_size, item_font, pad_y, gap_px, title_cap, pill_size = "64px", "22.5px", "11px", "9px", 112, "27px"
    else:
        hl_size, item_font, pad_y, gap_px, title_cap, pill_size = "56px", "19.5px", "9px", "7px", 96, "25px"

    rows_html = []
    for i, u in enumerate(shown, start=1):
        cat_info = CATEGORY_STYLE.get(getattr(u, "category", "notification"), CATEGORY_STYLE["notification"])
        short_tag = cat_info["short"]
        tag_cls = "tag-alert" if getattr(u, "category", "") == "postponement" else "tag"
        clean_title = _shorten_title(getattr(u, "title", ""), title_cap)
        rows_html.append(
            f'<div class="item">'
            f'<div class="num">{i}</div>'
            f'<div class="it-body">'
            f'<span class="{tag_cls}">{html.escape(short_tag)}</span> '
            f'<span class="it-text">{html.escape(clean_title)}</span>'
            f'</div>'
            f'</div>'
        )

    more_html = (
        f'<div class="more">+ {overflow} കൂടുതൽ അപ്ഡേറ്റുകൾ ക്യാപ്ഷനിൽ!</div>'
        if overflow > 0
        else ""
    )

    # Choose concise pill text
    has_results = any(getattr(u, "category", "") in ("result", "revaluation") for u in updates)
    has_pb = any(getattr(u, "category", "") in ("postponement", "timetable", "notification") for u in updates)
    if has_results and not has_pb:
        portal = "results.uoc.ac.in"
    elif has_pb and not has_results:
        portal = "pareekshabhavan.uoc.ac.in"
    else:
        portal = "uoc.ac.in"

    pill_text = f"{total} {style['pill_suffix']}  •  {portal}"

    extra_css = f"""
    .content {{
      position: absolute;
      top: 148px;
      left: 52px;
      right: 52px;
      bottom: 430px;
      z-index: 5;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      text-align: center;
      gap: 16px;
    }}
    .headline {{
      font-size: {hl_size};
      font-weight: 900;
      line-height: 1.15;
      color: #DC1F26;
      letter-spacing: -0.015em;
    }}
    .list {{
      width: 100%;
      display: flex;
      flex-direction: column;
      gap: {gap_px};
      text-align: left;
    }}
    .item {{
      display: flex;
      align-items: flex-start;
      gap: 14px;
      background: #F8FAFC;
      border: 1.5px solid #E2E8F0;
      border-left: 6px solid #111111;
      border-radius: 12px;
      padding: {pad_y} 16px;
    }}
    .num {{
      flex-shrink: 0;
      width: 32px;
      height: 32px;
      border-radius: 8px;
      background: #FFE600;
      border: 2px solid #111111;
      color: #111111;
      font-family: 'Poppins', sans-serif;
      font-size: 17px;
      font-weight: 800;
      display: flex;
      align-items: center;
      justify-content: center;
      margin-top: 2px;
    }}
    .it-body {{
      font-size: {item_font};
      font-weight: 700;
      line-height: 1.28;
      color: #111111;
      word-break: break-word;
    }}
    .tag, .tag-alert {{
      display: inline-block;
      font-family: 'Poppins', sans-serif;
      font-size: 13px;
      font-weight: 800;
      letter-spacing: 0.04em;
      padding: 2px 8px;
      border-radius: 5px;
      vertical-align: middle;
      margin-right: 4px;
    }}
    .tag {{
      background: #111111;
      color: #FFE600;
    }}
    .tag-alert {{
      background: #DC1F26;
      color: #FFFFFF;
    }}
    .more {{
      font-size: 20px;
      font-weight: 800;
      color: #DC1F26;
    }}
    .yellow-pill {{
      display: inline-block;
      background: #FFE600;
      color: #111111;
      font-family: 'Poppins', 'Noto Sans Malayalam', sans-serif;
      font-size: {pill_size};
      font-weight: 800;
      line-height: 1.25;
      padding: 12px 34px;
      border-radius: 999px;
      max-width: 960px;
    }}
    """
    inner = f"""
    <div class="content">
      <div class="headline">{html.escape(style['h1'])}<br>{html.escape(style['h2'])}</div>
      <div class="list">{''.join(rows_html)}</div>
      {more_html}
      <div class="yellow-pill">{html.escape(pill_text)}</div>
    </div>
    """
    return _base_shell(inner, extra_css)


def _find_chrome() -> Optional[str]:
    for candidate in ("/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser"):
        if os.path.exists(candidate):
            return candidate
    return None


async def _render_html_to_png(html_str: str, output_path: Path) -> Path:
    tmp_html = output_path.with_suffix(".html")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_html.write_text(html_str, encoding="utf-8")

    launch_kwargs = {"args": ["--no-sandbox", "--disable-gpu-sandbox", "--allow-file-access-from-files"]}
    chrome = _find_chrome()
    if chrome:
        launch_kwargs["executable_path"] = chrome

    async with async_playwright() as p:
        browser = await p.chromium.launch(**launch_kwargs)
        page = await browser.new_page(viewport={"width": 1080, "height": 1440}, device_scale_factor=1)
        await page.goto(tmp_html.as_uri(), wait_until="networkidle")
        await page.evaluate("() => document.fonts.ready")
        await page.wait_for_timeout(350)
        await page.screenshot(path=str(output_path), type="png")
        await browser.close()

    tmp_html.unlink(missing_ok=True)
    return output_path


_POSTER_SEM_MAP = (
    (r"(?:ഒന്നാം|ഫസ്റ്റ്|\b1st\b|\bfirst\b|\bI\b)\s*(?:സെമസ്റ്റർ|സെം|sem(?:ester)?)", "1st Sem"),
    (r"(?:രണ്ടാം|സെക്കൻഡ്|\b2nd\b|\bsecond\b|\bII\b)\s*(?:സെമസ്റ്റർ|സെം|sem(?:ester)?)", "2nd Sem"),
    (r"(?:മൂന്നാം|തേർഡ്|\b3rd\b|\bthird\b|\bIII\b)\s*(?:സെമസ്റ്റർ|സെം|sem(?:ester)?)", "3rd Sem"),
    (r"(?:നാലാം|ഫോർത്ത്|\b4th\b|\bfourth\b|\bIV\b)\s*(?:സെമസ്റ്റർ|സെം|sem(?:ester)?)", "4th Sem"),
    (r"(?:അഞ്ചാം|ഫിഫ്ത്ത്|\b5th\b|\bfifth\b|\bV\b)\s*(?:സെമസ്റ്റർ|സെം|sem(?:ester)?)", "5th Sem"),
    (r"(?:ആറാം|സിക്സ്ത്ത്|\b6th\b|\bsixth\b|\bVI\b)\s*(?:സെമസ്റ്റർ|സെം|sem(?:ester)?)", "6th Sem"),
    (r"(?:ഏഴാം|\b7th\b|\bseventh\b|\bVII\b)\s*(?:സെമസ്റ്റർ|സെം|sem(?:ester)?)", "7th Sem"),
    (r"(?:എട്ടാം|\b8th\b|\beighth\b|\bVIII\b)\s*(?:സെമസ്റ്റർ|സെം|sem(?:ester)?)", "8th Sem"),
    (r"\bS([1-8])\b", r"\1 Sem"),
)

_LEVEL_PATTERNS = (
    (r"\bB\.?\s*Com\b|ബികോം", "BCom"),
    (r"\bBBA\b|ബിബിഎ", "BBA"),
    (r"\bBCA\b|ബിസിഎ", "BCA"),
    (r"\bB\.?\s*Sc\b|ബിഎസ്സി", "BSc"),
    (r"\bM\.?\s*Com\b|എംകോം", "MCom"),
    (r"\bM\.?\s*Sc\b|എംഎസ്സി", "MSc"),
    (r"\bMBA\b|എംബിഎ", "MBA"),
    (r"\bMCA\b|എംസിഎ", "MCA"),
    (r"\bLL\.?\s*B\b", "LLB"),
    (r"\bB\.?\s*Ed\b", "BEd"),
    (r"\bM\.?\s*A\b", "MA"),
    (r"\bB\.?\s*A\b", "BA"),
    (r"\bFYUGP\b", "FYUGP"),
    (r"\bPG\b|പിജി", "PG"),
    (r"\bUG\b|യുജി", "UG"),
)

_CAT_SHORT_ACTION = {
    "result": "Result Published!",
    "revaluation": "Revaluation Result!",
    "timetable": "Exam Timetable!",
    "postponement": "Exam Alert!",
    "notification": "Update!",
}


def _split_headline_two_lines(text: str, max_chars: int = 78) -> tuple[str, str]:
    clean = re.sub(r"\s+", " ", (text or "").replace("*", "")).strip()
    if len(clean) > max_chars:
        clean = clean[: max_chars - 1].rsplit(" ", 1)[0].strip(" ,:-.") + "…"
    words = clean.split()
    if len(words) <= 2:
        return clean, ""
    if len(clean) <= 24:
        return clean, ""
    # Split close to midpoint for balanced visual centering
    mid = len(clean) // 2
    best_idx = 1
    best_diff = 999
    acc = 0
    for i, w in enumerate(words[:-1], start=1):
        acc += len(w) + (1 if i > 1 else 0)
        diff = abs(acc - mid)
        if diff < best_diff:
            best_diff = diff
            best_idx = i
    return " ".join(words[:best_idx]), " ".join(words[best_idx:])


def _extract_subject_headline(title: str, category: str, headline_override: str = "") -> tuple[str, str]:
    if headline_override and headline_override.strip():
        return _split_headline_two_lines(headline_override.strip(), max_chars=82)

    raw = re.sub(r"\s+", " ", (title or "").replace("*", "")).strip()
    if category == "news":
        first_sent = re.split(r"(?<=[.!?])\s+", raw, maxsplit=1)[0]
        if first_sent:
            return _split_headline_two_lines(first_sent, max_chars=78)

    sem_label = ""
    for pat, repl in _POSTER_SEM_MAP:
        m = re.search(pat, raw, flags=re.IGNORECASE)
        if m:
            val = m.expand(repl)
            if val == "1 Sem":
                val = "1st Sem"
            elif val == "2 Sem":
                val = "2nd Sem"
            elif val == "3 Sem":
                val = "3rd Sem"
            elif re.fullmatch(r"[4-8] Sem", val):
                val = val.replace(" Sem", "th Sem")
            sem_label = val
            break

    lvl_label = ""
    for pat, lbl in _LEVEL_PATTERNS:
        if re.search(pat, raw, flags=re.IGNORECASE):
            lvl_label = lbl
            break

    if sem_label or lvl_label:
        top = " ".join(x for x in (sem_label, lvl_label) if x).strip()
        if category == "notification" and any(k in raw.lower() for k in ("result", "റിസൾട്ട്", "ഫലം")):
            action = "Result Update!"
        elif category == "notification" and any(k in raw.lower() for k in ("timetable", "ടൈംടേബിൾ")):
            action = "Timetable Update!"
        else:
            action = _CAT_SHORT_ACTION.get(category, "Update!")
        return top, action

    style = CATEGORY_STYLE.get(category, CATEGORY_STYLE["notification"])
    return style["h1"], style["h2"]


def render_update_poster(
    title: str,
    published_date: str,
    category: str,
    output_path: Path,
    headline_override: str = "",
) -> Path:
    """Render an authentic single-update TCU poster with specific subject headline."""
    style = CATEGORY_STYLE.get(category, CATEGORY_STYLE["notification"])
    ml_date = _format_malayalam_date(published_date)
    h1, h2 = _extract_subject_headline(title, category, headline_override=headline_override)
    display_title = _shorten_title(title, 270)
    footer = f"തീയതി: {ml_date}. {style['note']}" if ml_date else style["note"]
    html_str = build_tcu_html(
        headline_line1=h1,
        headline_line2=h2,
        body_text=display_title,
        pill_text=style["pill"],
        footer_note=footer,
        compact=len(display_title) > 95,
    )
    asyncio.run(_render_html_to_png(html_str, output_path))
    return output_path


def render_group_poster(audience: str, updates: List[object], output_path: Path) -> Path:
    """Use classic single poster for 1 update, or grouped TCU digest poster for 2+ updates."""
    if len(updates) == 1:
        u = updates[0]
        return render_update_poster(u.title, u.published_date, u.category, output_path)
    html_str = build_tcu_digest_html(audience, updates)
    asyncio.run(_render_html_to_png(html_str, output_path))
    return output_path


def _safe_url(raw_url: str) -> str:
    """Ensure URLs never break mid-link in Telegram/Instagram due to spaces or parentheses."""
    from urllib.parse import quote
    u = (raw_url or "").strip()
    if not u:
        return "https://www.uoc.ac.in/"
    return quote(u, safe=":/?&=+#%._-~@!$,;*'").replace("(", "%28").replace(")", "%29")


def build_caption(
    title: str,
    published_date: str,
    category: str,
    url: str,
    max_chars: int = 2050,
    html_links: bool = False,
) -> str:
    """Generate single-update Malayalam caption + hashtags without ever truncating URLs."""
    style = CATEGORY_STYLE.get(category, CATEGORY_STYLE["notification"])
    ml_date = _format_malayalam_date(published_date)
    date_line = f"📅 തീയതി: {ml_date}\n" if ml_date else ""
    clean_url = _safe_url(url)

    if html_links:
        safe_title = html.escape(title.strip().rstrip(" ,;"))
        link_line = f'🔗 <a href="{html.escape(clean_url, quote=True)}">ലിങ്ക് / PDF തുറക്കുക</a>\n\n'
        header = f"കാലിക്കറ്റ് യൂണിവേഴ്സിറ്റി {style['tag_ml']}\n\n📌 "
    else:
        safe_title = title.strip().rstrip(" ,;")
        link_line = f"🔗 ലിങ്ക് / PDF: {clean_url}\n\n"
        header = f"കാലിക്കറ്റ് യൂണിവേഴ്സിറ്റി {style['tag_ml']}\n\n📌 "

    footer = (
        f"കൂട്ടുകാർക്ക് ഇപ്പോൾ തന്നെ ഷെയർ ചെയ്യൂ! Save & share with your college gang!\n\n"
        f"{style['hashtags']} #KeralaCollegeLife #KeralaStudents "
        f"#TrollCalicutUniversity #TCUNews #MalayalamUpdates #TCU"
    )
    # Trim title ONLY — never cut inside a URL! (Telegram 1024-char limit applies to visible text)
    visible_link = "🔗 ലിങ്ക് / PDF തുറക്കുക\n\n" if html_links else link_line
    overhead = len(header) + 1 + len(date_line) + len(visible_link) + len(footer)
    title_budget = max(60, max_chars - overhead - 5)
    if len(safe_title) > title_budget:
        safe_title = safe_title[: title_budget - 1].rsplit(" ", 1)[0].rstrip(" ,;-") + "…"

    return f"{header}{safe_title}\n{date_line}{link_line}{footer}"


def build_group_caption(
    audience: str,
    updates: List[object],
    max_chars: int = 990,
    html_links: bool = False,
) -> str:
    """Generate grouped Malayalam digest caption with full clickable links inside Telegram/Instagram limits."""
    if len(updates) == 1:
        u = updates[0]
        return build_caption(
            u.title, u.published_date, u.category, u.url,
            max_chars=max_chars, html_links=html_links,
        )

    astyle = AUDIENCE_STYLE.get(audience, AUDIENCE_STYLE["general"])
    header = f"കാലിക്കറ്റ് യൂണിവേഴ്സിറ്റി — {astyle['tag_ml']} ({len(updates)})\n\n"
    if html_links:
        portal_line = (
            '\n🌐 <a href="https://results.uoc.ac.in/">Results</a> | '
            '<a href="https://pareekshabhavan.uoc.ac.in/?page=notifications">Notifications</a> | '
            '<a href="https://cdoe.uoc.ac.in/notification/">CDOE</a>\n'
        )
        visible_portal = "\n🌐 Results | Notifications | CDOE\n"
    else:
        portal_line = (
            "\n🌐 https://results.uoc.ac.in/ | https://pareekshabhavan.uoc.ac.in/\n"
        )
        visible_portal = portal_line
    footer = (
        f"{portal_line}"
        f"കൂട്ടുകാർക്ക് ഇപ്പോൾ തന്നെ ഷെയർ ചെയ്യൂ!\n\n"
        f"{astyle['hashtags']} #KeralaCollegeLife #KeralaStudents "
        f"#TrollCalicutUniversity #TCUNews #TCU"
    )
    visible_footer_len = len(footer) - len(portal_line) + len(visible_portal)

    budget = max(120, max_chars - len(header) - visible_footer_len - 45)
    lines: List[str] = []
    used = 0
    remaining = 0
    for i, u in enumerate(updates, start=1):
        cat_info = CATEGORY_STYLE.get(getattr(u, "category", "notification"), CATEGORY_STYLE["notification"])
        title_cap = 110 if max_chars <= 1100 else 180
        short_t = _shorten_title(u.title.rstrip(" ,;"), title_cap)
        visible_line = f"{i}. [{cat_info['short']}] {short_t}"
        if html_links:
            u_url = _safe_url(getattr(u, "url", ""))
            line = f'{i}. [{cat_info["short"]}] <a href="{html.escape(u_url, quote=True)}">{html.escape(short_t)}</a>'
        else:
            line = visible_line
        if used + len(visible_line) + 1 > budget:
            remaining = len(updates) - i + 1
            break
        lines.append(line)
        used += len(visible_line) + 1

    if remaining > 0:
        lines.append(f"... + {remaining} കൂടുതൽ അപ്ഡേറ്റുകൾ https://www.uoc.ac.in/ പോർട്ടലിൽ!")

    return header + "\n".join(lines) + "\n" + footer
