"""Render exact Troll Calicut University (TCU) 1080x1440 news & update posters."""

from __future__ import annotations

import asyncio
import html
import os
import re
from pathlib import Path
from typing import Optional

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"

CATEGORY_STYLE = {
    "result": {
        "h1": "പരീക്ഷാഫലം",
        "h2": "പ്രസിദ്ധീകരിച്ചു!",
        "pill": "results.uoc.ac.in",
        "note": "ഫലം പരിശോധിക്കാൻ results.uoc.ac.in സന്ദർശിക്കുക.",
        "tag_ml": "പുതിയ പരീക്ഷാഫലം പ്രസിദ്ധീകരിച്ചു! 📢",
        "hashtags": "#CalicutUniversity #CUResults #CUUpdates #CalicutUniversityResults #PareekshaBhavan",
    },
    "revaluation": {
        "h1": "പുനർമൂല്യനിർണയ",
        "h2": "ഫലം വന്നു!",
        "pill": "results.uoc.ac.in",
        "note": "പുതുക്കിയ ഫലം പരിശോധിക്കാൻ results.uoc.ac.in സന്ദർശിക്കുക.",
        "tag_ml": "പുനർമൂല്യനിർണയ / സ്ക്രൂട്ടിനി ഫലം വന്നു! 📢",
        "hashtags": "#CalicutUniversity #CUResults #RevaluationResult #CUUpdates #PareekshaBhavan",
    },
    "postponement": {
        "h1": "പ്രധാന പരീക്ഷാ",
        "h2": "മാറ്റം / അറിയിപ്പ്!",
        "pill": "pareekshabhavan.uoc.ac.in",
        "note": "പരീക്ഷ മാറ്റിയതോ റദ്ദാക്കിയതോ സംബന്ധിച്ച ഔദ്യോഗിക വിവരം ഉറപ്പാക്കുക.",
        "tag_ml": "പരീക്ഷാ മാറ്റം / അടിയന്തര അറിയിപ്പ്! 🚨",
        "hashtags": "#CalicutUniversity #CUExamPostponed #CUUpdates #PareekshaBhavan #ExamAlert",
    },
    "timetable": {
        "h1": "പരീക്ഷാ",
        "h2": "ടൈംടേബിൾ!",
        "pill": "pareekshabhavan.uoc.ac.in",
        "note": "പൂർണ്ണ ടൈംടേബിൾ PDF pareekshabhavan.uoc.ac.in-ൽ ലഭ്യമാണ്.",
        "tag_ml": "പുതിയ പരീക്ഷാ ടൈംടേബിൾ പ്രസിദ്ധീകരിച്ചു! 📅",
        "hashtags": "#CalicutUniversity #CUTimeTable #CUExams #PareekshaBhavan #CUUpdates",
    },
    "notification": {
        "h1": "പരീക്ഷാഭവൻ",
        "h2": "നോട്ടിഫിക്കേഷൻ!",
        "pill": "pareekshabhavan.uoc.ac.in",
        "note": "കൂടുതൽ വിവരങ്ങൾക്കും PDF-നും pareekshabhavan.uoc.ac.in സന്ദർശിക്കുക.",
        "tag_ml": "കാലിക്കറ്റ് യൂണിവേഴ്സിറ്റി പുതിയ നോട്ടിഫിക്കേഷൻ! 🔔",
        "hashtags": "#CalicutUniversity #CUNotification #PareekshaBhavan #CUUpdates #UOCUpdates",
    },
    "news": {
        "h1": "യൂണിവേഴ്സിറ്റി",
        "h2": "വാർത്ത!",
        "pill": "CALICUT UNIVERSITY",
        "note": "കൂടുതൽ വിവരങ്ങൾ uoc.ac.in വെബ്സൈറ്റിൽ ലഭ്യമാണ്.",
        "tag_ml": "കാലിക്കറ്റ് യൂണിവേഴ്സിറ്റി പ്രധാന വാർത്ത! 📰",
        "hashtags": "#CalicutUniversity #CUNews #UOCUpdates #KeralaStudents #CUUpdates",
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


def build_tcu_html(
    headline_line1: str,
    headline_line2: str,
    body_text: str,
    pill_text: str,
    footer_note: str = "",
    compact: bool = False,
) -> str:
    """Exact white-canvas / red-headline / black-body / yellow-pill / CU-gate-bottom TCU poster."""
    gate_uri = (ASSETS / "cu_gate.png").as_uri()
    logo_uri = (ASSETS / "tcu_logo_clean.png").as_uri()

    text_len = len(body_text)
    if text_len > 210:
        hl_size, body_size, pill_size, note_size = "68px", "25px", "32px", "26px"
    elif compact or text_len > 105:
        hl_size, body_size, pill_size, note_size = "74px", "31px", "35px", "29px"
    else:
        hl_size, body_size, pill_size, note_size = "86px", "38px", "40px", "32px"

    footer_html = (
        f'<div class="extra-text">{html.escape(footer_note)}</div>'
        if footer_note
        else ""
    )

    return f"""<!DOCTYPE html>
<html lang="ml">
<head>
<meta charset="UTF-8">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Noto+Sans+Malayalam:wght@500;600;700;800;900&family=Poppins:wght@600;700;800&display=swap" rel="stylesheet">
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
    height: 540px;
    z-index: 1;
    overflow: hidden;
  }}
  .gate-img {{
    position: absolute;
    left: 0;
    bottom: 0;
    width: 1080px;
    height: auto;
    min-height: 540px;
    object-fit: cover;
    object-position: center bottom;
    filter: contrast(1.03) saturate(1.06);
  }}
  .gate-sky-fade {{
    position: absolute;
    top: 0;
    left: 0;
    right: 0;
    height: 155px;
    background: linear-gradient(180deg, #FFFFFF 0%, rgba(255,255,255,0.85) 35%, rgba(255,255,255,0) 100%);
    z-index: 2;
  }}
  .content {{
    position: absolute;
    top: 155px;
    left: 60px;
    right: 60px;
    bottom: 432px;
    z-index: 5;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    text-align: center;
    gap: 24px;
  }}
  .headline {{
    font-family: 'Noto Sans Malayalam', 'Poppins', sans-serif;
    font-size: {hl_size};
    font-weight: 900;
    line-height: 1.18;
    color: #DC1F26;
    letter-spacing: -0.015em;
  }}
  .body-text {{
    font-family: 'Noto Sans Malayalam', 'Poppins', sans-serif;
    font-size: {body_size};
    font-weight: 700;
    line-height: 1.38;
    color: #111111;
    max-width: 950px;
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
    letter-spacing: 0.01em;
    max-width: 940px;
  }}
  .extra-text {{
    font-family: 'Noto Sans Malayalam', 'Poppins', sans-serif;
    font-size: {note_size};
    font-weight: 700;
    line-height: 1.38;
    color: #111111;
    max-width: 900px;
  }}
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

    <div class="content">
      <div class="headline">{html.escape(headline_line1)}<br>{html.escape(headline_line2)}</div>
      <div class="body-text">{html.escape(body_text)}</div>
      <div class="yellow-pill">{html.escape(pill_text)}</div>
      {footer_html}
    </div>

    <div class="gate-wrap">
      <img class="gate-img" src="{gate_uri}" alt="University of Calicut Gate">
      <div class="gate-sky-fade"></div>
    </div>
  </div>
</body>
</html>
"""


def _find_chrome() -> Optional[str]:
    for candidate in ("/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser"):
        if os.path.exists(candidate):
            return candidate
    return None


async def render_poster_async(
    output_path: Path,
    headline_line1: str,
    headline_line2: str,
    body_text: str,
    pill_text: str,
    footer_note: str = "",
    compact: bool = False,
) -> Path:
    html_str = build_tcu_html(
        headline_line1=headline_line1,
        headline_line2=headline_line2,
        body_text=body_text,
        pill_text=pill_text,
        footer_note=footer_note,
        compact=compact,
    )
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


def render_update_poster(
    title: str,
    published_date: str,
    category: str,
    output_path: Path,
) -> Path:
    """Render an authentic TCU poster styled for any Calicut University update category."""
    style = CATEGORY_STYLE.get(category, CATEGORY_STYLE["notification"])
    ml_date = _format_malayalam_date(published_date)
    # Keep very long titles readable without overflowing the white center zone
    display_title = title if len(title) <= 270 else title[:267].rsplit(" ", 1)[0] + "..."
    footer = f"തീയതി: {ml_date}. {style['note']}" if ml_date else style["note"]
    asyncio.run(
        render_poster_async(
            output_path=output_path,
            headline_line1=style["h1"],
            headline_line2=style["h2"],
            body_text=display_title,
            pill_text=style["pill"],
            footer_note=footer,
            compact=len(display_title) > 95,
        )
    )
    return output_path


def build_caption(title: str, published_date: str, category: str, url: str) -> str:
    """Generate ready-to-copy Malayalam Instagram caption + hashtags + direct PDF/page link."""
    style = CATEGORY_STYLE.get(category, CATEGORY_STYLE["notification"])
    ml_date = _format_malayalam_date(published_date)
    date_line = f"📅 തീയതി: {ml_date}\n" if ml_date else ""
    return (
        f"കാലിക്കറ്റ് യൂണിവേഴ്സിറ്റി {style['tag_ml']}\n\n"
        f"📌 {title}\n"
        f"{date_line}"
        f"🔗 ലിങ്ക് / PDF: {url}\n\n"
        f"കൂട്ടുകാർക്ക് ഇപ്പോൾ തന്നെ ഷെയർ ചെയ്യൂ! Save & share with your college gang!\n\n"
        f"{style['hashtags']} #KeralaCollegeLife #KeralaStudents "
        f"#TrollCalicutUniversity #TCUNews #MalayalamUpdates #TCU"
    )
