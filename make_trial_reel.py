"""Convert a 1080x1440 TCU poster image into a crisp 1080x1920 (9:16) static Trial Reel MP4."""

from __future__ import annotations

import subprocess
from pathlib import Path

from PIL import Image


def build_trial_reel_mp4(
    poster_path: Path,
    output_mp4: Path,
    duration_s: int = 6,
) -> Path:
    """Create a lightweight vertical H.264 + silent AAC MP4 safe for Instagram Trial Reels."""
    import imageio_ffmpeg

    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    output_mp4.parent.mkdir(parents=True, exist_ok=True)

    # Frame the 1080x1440 poster cleanly centered on a pure white 1080x1920 canvas (no cropping)
    tmp_frame = output_mp4.with_suffix(".frame.png")
    with Image.open(poster_path) as im:
        src = im.convert("RGB")
        src.thumbnail((1080, 1920), Image.Resampling.LANCZOS)
        canvas = Image.new("RGB", (1080, 1920), (255, 255, 255))
        x = (1080 - src.width) // 2
        y = (1920 - src.height) // 2
        canvas.paste(src, (x, y))
        canvas.save(tmp_frame, format="PNG")

    cmd = [
        ffmpeg_exe,
        "-y",
        "-loop", "1",
        "-framerate", "30",
        "-t", str(duration_s),
        "-i", str(tmp_frame),
        "-f", "lavfi",
        "-t", str(duration_s),
        "-i", "anullsrc=channel_layout=stereo:sample_rate=44100",
        "-c:v", "libx264",
        "-tune", "stillimage",
        "-preset", "medium",
        "-crf", "22",
        "-pix_fmt", "yuv420p",
        "-r", "30",
        "-c:a", "aac",
        "-b:a", "64k",
        "-shortest",
        "-movflags", "+faststart",
        str(output_mp4),
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
        if proc.returncode != 0 or not output_mp4.exists():
            raise RuntimeError(f"ffmpeg failed ({proc.returncode}): {(proc.stderr or '')[-400:]}")
    finally:
        tmp_frame.unlink(missing_ok=True)

    return output_mp4
