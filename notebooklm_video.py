"""Automated Malayalam Whiteboard Explainer video generation via teng-lin/notebooklm-py.

Requires GitHub Secret: NOTEBOOKLM_AUTH_JSON (inline storage_state.json from `notebooklm login`).
Never logs or prints auth JSON/cookies. Gracefully returns False if secret is missing or expired,
so youtube_news_pack.py can fall back to the local 16:9 make_yt_video.py renderer.

WARNING: teng-lin/notebooklm-py is an UNOFFICIAL client for Google Gemini Notebook (NotebookLM).
Use carefully and consider a dedicated Google account. Never paste NOTEBOOKLM_AUTH_JSON in chat.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from pathlib import Path


def is_notebooklm_configured() -> bool:
    return bool(os.environ.get("NOTEBOOKLM_AUTH_JSON", "").strip())


def _run(cmd: list[str], env: dict[str, str], timeout: int = 120) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def generate_notebooklm_video(
    title: str,
    source_md: Path,
    prompt_text: str,
    output_mp4: Path,
    language: str = "ml",
    style: str = "whiteboard",
    video_format: str = "explainer",
    wait_timeout: int = 900,
) -> bool:
    """Create a NotebookLM notebook, upload source_md, render Whiteboard Explainer MP4, download it."""
    if not is_notebooklm_configured():
        print("[INFO] NOTEBOOKLM_AUTH_JSON not set — skipping NotebookLM auto-video.")
        return False
    if not shutil.which("notebooklm"):
        print("[WARN] `notebooklm` CLI not installed — skipping NotebookLM auto-video.")
        return False
    source_md = Path(source_md)
    output_mp4 = Path(output_mp4)
    if not source_md.exists():
        print(f"[WARN] Source markdown not found: {source_md}")
        return False

    env = os.environ.copy()
    env["NOTEBOOKLM_HL"] = language

    # 1. Create notebook and set as active context
    print(f"[INFO] Creating NotebookLM notebook: {title}")
    cr = _run(["notebooklm", "create", title, "--use", "--json"], env=env, timeout=90)
    if cr.returncode != 0:
        err = (cr.stderr or cr.stdout or "").strip()[:300]
        print(f"[WARN] NotebookLM create failed ({cr.returncode}): {err}")
        return False

    notebook_id = ""
    try:
        payload = json.loads(cr.stdout)
        notebook_id = str(payload.get("active_notebook_id") or payload.get("id") or "")
    except Exception:
        pass

    # 2. Upload source markdown
    add_cmd = ["notebooklm", "source", "add", str(source_md), "--timeout", "120"]
    if notebook_id:
        add_cmd.extend(["-n", notebook_id])
    sr = _run(add_cmd, env=env, timeout=150)
    if sr.returncode != 0:
        err = (sr.stderr or sr.stdout or "").strip()[:300]
        print(f"[WARN] NotebookLM source add failed ({sr.returncode}): {err}")
        return False

    # Small pause so source indexing settles cleanly before studio generation
    time.sleep(8)

    # 3. Generate Malayalam Whiteboard Explainer Video Overview
    prompt_file = output_mp4.parent / "_notebooklm_prompt_body.txt"
    prompt_file.write_text(prompt_text, encoding="utf-8")
    gen_cmd = [
        "notebooklm", "generate", "video",
        "--prompt-file", str(prompt_file),
        "--format", video_format,
        "--style", style,
        "--language", language,
        "--wait",
        "--timeout", str(wait_timeout),
    ]
    if notebook_id:
        gen_cmd.extend(["-n", notebook_id])

    print(f"[INFO] Generating NotebookLM video ({video_format}, style={style}, lang={language})...")
    gr = _run(gen_cmd, env=env, timeout=wait_timeout + 90)
    prompt_file.unlink(missing_ok=True)
    if gr.returncode != 0:
        err = (gr.stderr or gr.stdout or "").strip()[:300]
        print(f"[WARN] NotebookLM video generate failed ({gr.returncode}): {err}")
        return False

    # 4. Download the finished MP4
    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    dl_cmd = ["notebooklm", "download", "video", str(output_mp4), "--latest"]
    if notebook_id:
        dl_cmd.extend(["-n", notebook_id])
    dr = _run(dl_cmd, env=env, timeout=300)
    if dr.returncode != 0 or not output_mp4.exists() or output_mp4.stat().st_size < 10_000:
        err = (dr.stderr or dr.stdout or "").strip()[:300]
        print(f"[WARN] NotebookLM video download failed ({dr.returncode}): {err}")
        return False

    size_mb = output_mp4.stat().st_size / (1024 * 1024)
    print(f"[INFO] Downloaded NotebookLM Whiteboard Explainer MP4 ({size_mb:.2f} MB)!")
    return True
