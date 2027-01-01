"""Generate crisp 1280x720 (16:9) landscape Malayalam YouTube news videos for TCU.

Strictly 16:9 (1280x720) — ALWAYS published as regular YouTube Videos (NEVER Shorts!).
Uses:
- Playwright/Chromium for razor-sharp Malayalam HTML/CSS broadcast slides
- edge-tts (free Microsoft Neural Malayalam voice: ml-IN-SobhanaNeural / ml-IN-MidhunNeural)
- imageio-ffmpeg (bundled ffmpeg binary) to stitch slides + narration into H.264/AAC MP4
"""

from __future__ import annotations

import asyncio
import base64
import html
import os
import re
import subprocess
from pathlib import Path
from typing import Iterable

import edge_tts
import imageio_ffmpeg
import requests
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent
BG_PATH = ROOT / "assets" / "yt_daily_bg.jpg"
DEFAULT_VOICE = "ml-IN-SobhanaNeural"  # Warm female Malayalam neural voice (edge-tts)
STUDY_GROUP_LINK = "https://linktr.ee/troll_calicut_university"

_ML_MONTHS = {
    "01": "ജനുവരി", "02": "ഫെബ്രുവരി", "03": "മാർച്ച്", "04": "ഏപ്രിൽ",
    "05": "മേയ്", "06": "ജൂൺ", "07": "ജൂലൈ", "08": "ഓഗസ്റ്റ്",
    "09": "സെപ്റ്റംബർ", "10": "ഒക്ടോബർ", "11": "നവംബർ", "12": "ഡിസംബർ",
}

_TTS_REPLACEMENTS: list[tuple[str, str]] = [
    (r"\bresults\.uoc\.ac\.in\b", "റിസൾട്ട്സ് ഡോട്ട് യു ഓ സി ഡോട്ട് എ സി ഡോട്ട് ഇൻ"),
    (r"\bpareekshabhavan\.uoc\.ac\.in\b", "പരീക്ഷാഭവൻ പോർട്ടൽ"),
    (r"\buoc\.ac\.in\b", "യു ഓ സി ഡോട്ട് എ സി ഡോട്ട് ഇൻ"),
    (r"\bCU Results Portal\b", "കാലിക്കറ്റ് യൂണിവേഴ്സിറ്റി റിസൾട്ട്സ് പോർട്ടൽ"),
    (r"\bUniversity of Calicut\b", "കാലിക്കറ്റ് യൂണിവേഴ്സിറ്റി"),
    (r"\bUoC\b", "കാലിക്കറ്റ് യൂണിവേഴ്സിറ്റി"),
    (r"\bTCU\b", "ട്രോൾ കാലിക്കറ്റ് യൂണിവേഴ്സിറ്റി"),
    (r"\bCBCSS[\s-]*UG\b", "സി ബി സി എസ് എസ്, യു ജി"),
    (r"\bCBCSS[\s-]*PG\b", "സി ബി സി എസ് എസ്, പി ജി"),
    (r"\bCBCSS\b", "സി ബി സി എസ് എസ്"),
    (r"\bFYUGP\b", "എഫ് വൈ യു ജി പി"),
    (r"\bCDOE\s*\(\s*SDE\s*\)", "വിദൂരവിദ്യാഭ്യാസ വിഭാഗം"),
    (r"\bCDOE\b", "വിദൂരവിദ്യാഭ്യാസ വിഭാഗം"),
    (r"\bSDE\b", "വിദൂരവിദ്യാഭ്യാസ വിഭാഗം"),
    (r"\bPGCAP\b", "പി ജി ക്യാപ്"),
    (r"\bUGCAP\b", "യു ജി ക്യാപ്"),
    (r"\bPh\.?D\.?\b", "പി എച്ച് ഡി"),
    (r"\bB\.?Ed\.?\b", "ബി എഡ്"),
    (r"\bLL\.?B\.?\b", "എൽ എൽ ബി"),
    (r"\bM\.?Sc\.?\b", "എം എസ് സി"),
    (r"\bB\.?Sc\.?\b", "ബി എസ് സി"),
    (r"\bM\.?Com\.?\b", "എം കോം"),
    (r"\bB\.?Com\.?\b", "ബി കോം"),
    (r"\bB\.?Des\.?\b", "ബി ഡെസ്"),
    (r"\bBTFP\b", "ബി ടി എഫ് പി"),
    (r"\bBSW\b", "ബി എസ് ഡബ്ല്യു"),
    (r"\bBVC\b", "ബി വി സി"),
    (r"\bAFU\b", "എ എഫ് യു"),
    (r"\bBA\b", "ബി എ"),
    (r"\bMA\b", "എം എ"),
    (r"\bUG\b", "യു ജി"),
    (r"\bPG\b", "പി ജി"),
    (r"\bPDF\b", "പി ഡി എഫ്"),
    (r"\bAI\b", "എ ഐ"),
    (r"\bFifth semester\b", "അഞ്ചാം സെമസ്റ്റർ"),
    (r"\bFourth semester\b", "നാലാം സെമസ്റ്റർ"),
    (r"\bThird semester\b", "മൂന്നാം സെമസ്റ്റർ"),
    (r"\bSecond semester\b", "രണ്ടാം സെമസ്റ്റർ"),
    (r"\bFirst semester\b", "ഒന്നാം സെമസ്റ്റർ"),
    (r"\bSixth semester\b", "ആറാം സെമസ്റ്റർ"),
    (r"\bNovember 2026\b", "നവംബർ 2026"),
    (r"\bDecember 2026\b", "ഡിസംബർ 2026"),
    (r"\bJanuary 2027\b", "ജനുവരി 2027"),
]


def _prepare_tts_text(raw: str) -> str:
    """Normalize dates, acronyms, URLs & punctuation for natural Malayalam TTS speech."""
    txt = (raw or "").strip()
    # Convert ISO dates like 2026-12-31 -> 2026 ഡിസംബർ 31
    txt = re.sub(
        r"\b(20\d{2})-(0[1-9]|1[0-2])-(\d{2})\b",
        lambda m: f"{m.group(1)} {_ML_MONTHS.get(m.group(2), m.group(2))} {int(m.group(3))}",
        txt,
    )
    for pat, rep in _TTS_REPLACEMENTS:
        txt = re.sub(pat, rep, txt, flags=re.IGNORECASE)
    txt = txt.replace("/", ", ").replace("•", ". ").replace("|", ", ")
    txt = re.sub(r"\s*[-–—]\s*", ", ", txt)
    txt = re.sub(r"\s+", " ", txt).strip()
    return txt


def _bg_uri() -> str:
    return "data:image/jpeg;base64," + base64.b64encode(BG_PATH.read_bytes()).decode("ascii")


def _build_slide_html(
    badge: str,
    title_ml: str,
    body_ml: str,
    source_line: str = "",
    slide_idx: int = 0,
    total_slides: int = 1,
    is_outro: bool = False,
) -> str:
    bg = _bg_uri()
    progress_pct = int(((slide_idx + 1) / max(1, total_slides)) * 100)
    source_html = (
        f'<div class="src">{html.escape(source_line)}</div>' if source_line else ""
    )
    outro_extra = (
        f"""
        <div class="links">
          <div class="pill">Study Material &amp; WhatsApp: linktr.ee/troll_calicut_university</div>
          <div class="pill y">Telegram: @Troll_Calicut_University | @UG_PG_Entrance_Assistance_TCU</div>
        </div>
        """
        if is_outro
        else ""
    )
    return f"""<!doctype html>
<html lang="ml">
<head>
<meta charset="utf-8" />
<link rel="preconnect" href="https://fonts.googleapis.com" />
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
<link href="https://fonts.googleapis.com/css2?family=Noto+Sans+Malayalam:wght@600;700;800;900&family=Poppins:ital,wght@0,700;0,800;0,900;1,800;1,900&display=swap" rel="stylesheet" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{ width: 1280px; height: 720px; overflow: hidden; background: #04132e; }}
  .canvas {{
    position: relative; width: 1280px; height: 720px;
    background: url("{bg}") center center / cover no-repeat;
  }}
  .overlay {{
    position: absolute; inset: 0;
    background: linear-gradient(125deg, rgba(4,20,52,0.92) 0%, rgba(7,31,74,0.88) 58%, rgba(3,12,30,0.94) 100%);
  }}
  .topbar {{
    position: absolute; top: 34px; left: 48px; right: 48px; z-index: 3;
    display: flex; align-items: center; justify-content: space-between;
  }}
  .brand {{
    display: flex; align-items: center; gap: 14px;
    transform: skewX(-8deg);
  }}
  .b1 {{
    background: #C6141A; border: 3px solid #FFE600; color: #fff;
    padding: 8px 22px; font-family: 'Poppins', sans-serif; font-weight: 900;
    font-style: italic; font-size: 26px; letter-spacing: 0.6px;
  }}
  .b2 {{
    background: #FFE600; color: #061A3E; padding: 8px 20px;
    font-family: 'Poppins', sans-serif; font-weight: 900; font-style: italic;
    font-size: 24px; border: 3px solid #fff;
  }}
  .badge {{
    background: rgba(255,230,0,0.16); border: 2.5px solid #FFE600; color: #FFE600;
    padding: 8px 22px; border-radius: 999px;
    font-family: 'Noto Sans Malayalam', 'Poppins', sans-serif; font-weight: 800; font-size: 21px;
  }}
  .card {{
    position: absolute; left: 48px; right: 48px; top: 132px; bottom: 84px; z-index: 3;
    background: rgba(6, 22, 50, 0.72); border: 3px solid rgba(255,230,0,0.85);
    border-radius: 26px; padding: 48px 56px;
    display: flex; flex-direction: column; justify-content: center; gap: 22px;
    box-shadow: 0 24px 60px rgba(0,0,0,0.5);
  }}
  .title {{
    color: #FFE600; font-family: 'Noto Sans Malayalam', 'Poppins', sans-serif;
    font-weight: 900; font-size: 46px; line-height: 1.24;
    text-shadow: 0 3px 12px rgba(0,0,0,0.55);
  }}
  .body {{
    color: #FFFFFF; font-family: 'Noto Sans Malayalam', 'Poppins', sans-serif;
    font-weight: 700; font-size: 30px; line-height: 1.48;
  }}
  .src {{
    margin-top: 8px; display: inline-block; align-self: flex-start;
    background: rgba(198,20,26,0.92); color: #fff; border: 2px solid #FFE600;
    border-radius: 10px; padding: 8px 20px;
    font-family: 'Poppins', 'Noto Sans Malayalam', sans-serif; font-weight: 700; font-size: 20px;
  }}
  .links {{ display: flex; flex-direction: column; gap: 14px; margin-top: 12px; }}
  .pill {{
    background: #FFFFFF; color: #061A3E; padding: 14px 26px; border-radius: 14px;
    font-family: 'Poppins', sans-serif; font-weight: 800; font-size: 24px;
    align-self: flex-start;
  }}
  .pill.y {{ background: #FFE600; }}
  .footer {{
    position: absolute; left: 48px; right: 48px; bottom: 30px; z-index: 3;
    display: flex; align-items: center; justify-content: space-between;
    color: rgba(255,255,255,0.85); font-family: 'Poppins', sans-serif; font-weight: 700; font-size: 18px;
  }}
  .bar {{
    position: absolute; left: 0; right: 0; bottom: 0; height: 10px; background: rgba(255,255,255,0.18); z-index: 4;
  }}
  .bar-fill {{ width: {progress_pct}%; height: 100%; background: linear-gradient(90deg, #C6141A, #FFE600); }}
</style>
</head>
<body>
<div class="canvas">
  <div class="overlay"></div>
  <div class="topbar">
    <div class="brand">
      <div class="b1">CALICUT UNIVERSITY</div>
      <div class="b2">TCU NEWS</div>
    </div>
    <div class="badge">{html.escape(badge)}</div>
  </div>
  <div class="card">
    <div class="title">{html.escape(title_ml)}</div>
    <div class="body">{html.escape(body_ml)}</div>
    {source_html}
    {outro_extra}
  </div>
  <div class="footer">
    <span>Troll Calicut University • AI Voice News Update</span>
    <span>{slide_idx + 1} / {total_slides}</span>
  </div>
  <div class="bar"><div class="bar-fill"></div></div>
</div>
</body>
</html>"""


def _try_gemini_tts_to_mp3(text: str, out_mp3: Path, ffmpeg: str) -> bool:
    """Optional expressive bilingual Malayalam+English female voice via Gemini 2.5 Flash TTS."""
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return False
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-preview-tts:generateContent?key={api_key}"
    payload = {
        "contents": [
            {
                "parts": [
                    {
                        "text": (
                            "Read the following Malayalam and English news bulletin naturally, warmly, "
                            "and clearly like a friendly Kerala TV news anchor:\n\n" + text
                        )
                    }
                ]
            }
        ],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {
                "voiceConfig": {
                    "prebuiltVoiceConfig": {"voiceName": "Aoede"}
                }
            },
        },
    }
    try:
        resp = requests.post(url, json=payload, timeout=60)
        if resp.status_code != 200:
            return False
        data = resp.json()
        part = (
            data.get("candidates", [{}])[0]
            .get("content", {})
            .get("parts", [{}])[0]
            .get("inlineData", {})
        )
        b64_audio = part.get("data", "")
        if not b64_audio:
            return False
        pcm_path = out_mp3.with_suffix(".pcm")
        pcm_path.write_bytes(base64.b64decode(b64_audio))
        subprocess.run(
            [
                ffmpeg, "-y",
                "-f", "s16le", "-ar", "24000", "-ac", "1", "-i", str(pcm_path),
                "-c:a", "libmp3lame", "-b:a", "128k",
                str(out_mp3),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        pcm_path.unlink(missing_ok=True)
        return out_mp3.exists() and out_mp3.stat().st_size > 1000
    except Exception:
        return False


async def _tts_to_mp3(text: str, out_mp3: Path, voice: str = DEFAULT_VOICE) -> None:
    clean_text = _prepare_tts_text(text)
    communicate = edge_tts.Communicate(text=clean_text, voice=voice, rate="-4%")
    await communicate.save(str(out_mp3))


def _media_duration(ffmpeg: str, path: Path) -> float:
    res = subprocess.run(
        [ffmpeg, "-i", str(path)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    for line in res.stderr.splitlines():
        if "Duration:" in line:
            part = line.split("Duration:", 1)[1].split(",", 1)[0].strip()
            h, m, s = part.split(":")
            return int(h) * 3600 + int(m) * 60 + float(s)
    return 5.0


def build_yt_video(
    items: Iterable[dict[str, str]],
    label_date: str,
    mode: str,
    output_mp4: Path,
    thumbnail_path: Path | None = None,
    voice: str = DEFAULT_VOICE,
) -> Path:
    """Render 1280x720 H.264/AAC MP4 news bulletin with Malayalam AI narration."""
    items_list = list(items)[:10]
    if not items_list:
        raise ValueError("Cannot build YouTube video with 0 items.")

    is_daily = mode == "daily"
    output_mp4 = Path(output_mp4)
    work_dir = output_mp4.parent / "_video_work"
    work_dir.mkdir(parents=True, exist_ok=True)
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()

    # Build slide script list: (badge, title, body, source, narration_text, is_outro)
    slides: list[tuple[str, str, str, str, str, bool]] = []
    if is_daily:
        intro_nar = (
            f"നമസ്കാരം! ട്രോൾ കാലിക്കറ്റ് യൂണിവേഴ്സിറ്റി ഡെയിലി ന്യൂസിലേക്ക് സ്വാഗതം. "
            f"{label_date}-ലെ ആകെ {len(items_list)} പ്രധാന കാലിക്കറ്റ് യൂണിവേഴ്സിറ്റി വാർത്തകളും "
            "ഔദ്യോഗിക അപ്ഡേറ്റുകളുമാണ് ഇന്ന് നമ്മൾ നോക്കുന്നത്."
        )
        slides.append((
            f"DAILY NEWS • {label_date}",
            "കാലിക്കറ്റ് യൂണിവേഴ്സിറ്റി ഡെയിലി ന്യൂസ്",
            f"{label_date}-ൽ പ്രധാന വാർത്താ ചാനലുകളിലും ഔദ്യോഗിക UoC പോർട്ടലുകളിലും വന്ന {len(items_list)} പ്രധാന അപ്ഡേറ്റുകൾ ഒരുമിച്ച്!",
            "Troll Calicut University (TCU)",
            intro_nar,
            False,
        ))
    else:
        intro_nar = (
            f"നമസ്കാരം! കാലിക്കറ്റ് യൂണിവേഴ്സിറ്റിയിൽ നിന്നും പുതിയ {len(items_list)} അപ്ഡേറ്റ് ഇപ്പോൾ പുറത്തുവന്നിട്ടുണ്ട്. "
            "വിശദവിവരങ്ങൾ നോക്കാം."
        )
        slides.append((
            f"LATEST UPDATE • {label_date}",
            "കാലിക്കറ്റ് യൂണിവേഴ്സിറ്റി പുതിയ അപ്ഡേറ്റ്",
            f"ഇപ്പോൾ പുറത്തുവന്ന {len(items_list)} പ്രധാന ഔദ്യോഗിക അറിയിപ്പുകളുടെ വിശദാംശങ്ങൾ.",
            "Troll Calicut University (TCU)",
            intro_nar,
            False,
        ))

    for i, it in enumerate(items_list, start=1):
        t = (it.get("title") or "").strip()
        src = (it.get("source") or "University of Calicut").strip()
        cat = (it.get("category") or "news").lower()
        cat_ml = {
            "important_news": "പ്രധാന വാർത്ത",
            "news": "വാർത്ത",
            "result": "പുതിയ റിസൾട്ട്",
            "results": "പുതിയ റിസൾട്ട്",
            "revaluation": "റിവാലുവേഷൻ",
            "timetable": "ടൈംടേബിൾ",
            "notification": "നോട്ടിഫിക്കേഷൻ",
            "notifications": "നോട്ടിഫിക്കേഷൻ",
            "postponement": "പരീക്ഷാ മാറ്റം",
        }.get(cat, "അപ്ഡേറ്റ്")

        nar = f"അപ്ഡേറ്റ് {i}, {cat_ml}. {t}. ഉറവിടം {src}."
        if cat in ("result", "results", "revaluation"):
            body = "ഔദ്യോഗിക ഫലം പരിശോധിക്കാൻ results.uoc.ac.in സന്ദർശിക്കുക."
            nar += " ഫലം പരിശോധിക്കാൻ റിസൾട്ട് പോർട്ടൽ സന്ദർശിക്കുക."
        elif cat == "timetable":
            body = "ടൈംടേബിൾ PDF pareekshabhavan.uoc.ac.in പോർട്ടലിൽ ലഭ്യമാണ്."
            nar += " പരീക്ഷാഭവൻ പോർട്ടലിൽ ടൈംടേബിൾ PDF ലഭ്യമാണ്."
        else:
            body = "കൂടുതൽ ഔദ്യോഗിക വിവരങ്ങൾക്കും ലിങ്കുകൾക്കും വീഡിയോ ഡിസ്ക്രിപ്ഷൻ നോക്കുക."
        slides.append((f"{cat_ml} {i}/{len(items_list)}", t, body, f"ഉറവിടം: {src}", nar, False))

    slides.append((
        "THANK YOU • TCU",
        "സബ്സ്ക്രൈബ് ചെയ്യൂ — ട്രോൾ കാലിക്കറ്റ് യൂണിവേഴ്സിറ്റി!",
        "എല്ലാ ഔദ്യോഗിക ലിങ്കുകളും ഡിസ്ക്രിപ്ഷനിലുണ്ട്. ഒന്നിലധികം group-ൽ join ചെയ്യരുത്!",
        "",
        "എല്ലാ ഔദ്യോഗിക ലിങ്കുകളും സ്റ്റഡി മെറ്റീരിയൽ ഗ്രൂപ്പുകളുടെ ലിങ്ക്ട്രീയും താഴെ ഡിസ്ക്രിപ്ഷനിലുണ്ട്. "
        "കൂടുതൽ കാലിക്കറ്റ് യൂണിവേഴ്സിറ്റി അപ്ഡേറ്റുകൾക്കായി ട്രോൾ കാലിക്കറ്റ് യൂണിവേഴ്സിറ്റി ചാനൽ സബ്സ്ക്രൈബ് ചെയ്യൂ. നന്ദി!",
        True,
    ))

    # 1. Render slides with Playwright
    slide_pngs: list[Path] = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
        for idx, (badge, title, body, src, _nar, is_outro) in enumerate(slides):
            png = work_dir / f"slide_{idx:02d}.png"
            if idx == 0 and thumbnail_path and Path(thumbnail_path).exists() and is_daily:
                # Reuse custom Daily News thumbnail briefly? Better to show crisp intro slide for consistency
                pass
            html_str = _build_slide_html(badge, title, body, src, idx, len(slides), is_outro)
            page.set_content(html_str, wait_until="networkidle")
            page.evaluate("() => document.fonts.ready")
            page.wait_for_timeout(300)
            page.screenshot(path=str(png), full_page=False)
            slide_pngs.append(png)
        browser.close()

    # 2. Generate TTS audio + per-slide MP4 clips
    clip_paths: list[Path] = []
    for idx, (_badge, _title, _body, _src, nar, _is_outro) in enumerate(slides):
        mp3 = work_dir / f"nar_{idx:02d}.mp3"
        clean_nar = _prepare_tts_text(nar)
        if not _try_gemini_tts_to_mp3(clean_nar, mp3, ffmpeg):
            asyncio.run(_tts_to_mp3(nar, mp3, voice=voice))
        dur = max(3.5, _media_duration(ffmpeg, mp3) + 0.6)
        clip = work_dir / f"clip_{idx:02d}.mp4"
        cmd = [
            ffmpeg, "-y",
            "-loop", "1", "-framerate", "24", "-i", str(slide_pngs[idx]),
            "-i", str(mp3),
            "-t", f"{dur:.2f}",
            "-c:v", "libx264", "-preset", "veryfast", "-tune", "stillimage",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-ac", "2",
            "-shortest",
            str(clip),
        ]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        clip_paths.append(clip)

    # 3. Concatenate into final 1280x720 MP4
    list_file = work_dir / "concat.txt"
    list_file.write_text("\n".join(f"file '{c.resolve()}'" for c in clip_paths) + "\n", encoding="utf-8")
    subprocess.run(
        [
            ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(list_file),
            "-c", "copy", "-movflags", "+faststart",
            str(output_mp4),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return output_mp4
