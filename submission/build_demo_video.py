#!/usr/bin/env python3
"""Build the frame-exact synced 1080p HD STAR Demo Video (submission/TruePnL_Demo_Video.mp4).

Renders deterministic 2x Retina frames at exact 20fps virtual timestamps (f / 20.0s) locked
to the acoustic phrase boundaries of submission/TruePnL_Voiceover_STAR.mp3, eliminating all
browser VFR / navigation drift, and encodes supersampled 1920x1080 30fps H.264 + AAC MP4.
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SUBMISSION_DIR = ROOT / "submission"
VOICEOVER_MP3 = SUBMISSION_DIR / "TruePnL_Voiceover_STAR.mp3"
DEMO_MP4 = SUBMISSION_DIR / "TruePnL_Demo_Video.mp4"


def probe_duration_sec(media_path: Path) -> float:
    out = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(media_path),
        ],
        text=True,
    ).strip()
    return float(out)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build TrueP&L frame-exact 1080p STAR Demo Video")
    parser.add_argument(
        "--elevenlabs-mp3",
        type=Path,
        default=VOICEOVER_MP3,
        help="Path to ElevenLabs voiceover MP3",
    )
    args = parser.parse_args()

    src_mp3 = args.elevenlabs_mp3.expanduser().resolve()
    if not src_mp3.exists():
        raise FileNotFoundError(f"Voiceover MP3 not found: {src_mp3}")
    if src_mp3 != VOICEOVER_MP3.resolve():
        shutil.copy2(src_mp3, VOICEOVER_MP3)

    aud_dur = probe_duration_sec(VOICEOVER_MP3)
    print(f"[Audio] {VOICEOVER_MP3} ({aud_dur:.2f}s)")

    tmp_dir = Path(tempfile.mkdtemp(prefix="truepnl_frames_"))
    frames_dir = tmp_dir / "frames"
    try:
        subprocess.run(
            [
                "node",
                str(SUBMISSION_DIR / "record_walkthrough.mjs"),
                f"{aud_dur:.3f}",
                str(frames_dir),
            ],
            cwd=str(ROOT),
            check=True,
        )

        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-framerate",
                "20",
                "-i",
                str(frames_dir / "frame_%05d.jpg"),
                "-i",
                str(VOICEOVER_MP3),
                "-vf",
                "scale=1920:1080:flags=lanczos,fps=30",
                "-c:v",
                "libx264",
                "-preset",
                "fast",
                "-crf",
                "20",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-t",
                f"{aud_dur + 0.4:.2f}",
                "-movflags",
                "+faststart",
                str(DEMO_MP4),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        final_dur = probe_duration_sec(DEMO_MP4)
        size_mb = DEMO_MP4.stat().st_size / (1024 * 1024)
        print(
            f"DEMO_VIDEO_READY: path={DEMO_MP4} duration={final_dur:.2f}s size={size_mb:.2f}MB"
        )
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
