#!/usr/bin/env python3
"""Build the narrated 1080p HD STAR Demo Video (submission/TruePnL_Demo_Video.mp4).

Supports either an ElevenLabs-generated MP3 (--elevenlabs-mp3 <path>, detecting paragraph
pauses via ffmpeg silencedetect) or local neural TTS synthesis as fallback.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SUBMISSION_DIR = ROOT / "submission"
VOICEOVER_MP3 = SUBMISSION_DIR / "TruePnL_Voiceover_STAR.mp3"
DEMO_MP4 = SUBMISSION_DIR / "TruePnL_Demo_Video.mp4"
DEFAULT_VOICE = "en-IN-PrabhatNeural"
DEFAULT_RATE = "+5%"

SEGMENTS = [
    (
        "01_situation",
        (
            "Last year across India, retail citizens reported 22,495 crore rupees lost to cyber fraud, "
            "and 76 percent of those losses came from investment and trading schemes. "
            "Right here in Cyberabad and Hyderabad City alone, trading and task scams wiped out more than "
            "660 crore rupees, while SEBI found that over 90 percent of individual option traders lose money. "
            "Every day, retail investors join Telegram tip channels flashing green profit screenshots and "
            "Hero Zero calls, with no way to check if those tips survive real market prices and taxes."
        ),
    ),
    (
        "02_task",
        (
            "Here is why True P and L is needed, and why existing tools miss the problem. "
            "SEBI's return verification agency, PaRRVA, only audits registered advisors, leaving unregistered "
            "Telegram channels completely unchecked. Even broker Verified P and L links only check the "
            "influencer's own personal account. They never show what happened to a follower entering "
            "60 seconds later, and they never catch losing calls that an admin quietly edited or deleted."
        ),
    ),
    (
        "03_action",
        (
            "So we built True P and L using Google Antigravity, Google Agent Skills, Gemini 2.5 in Mumbai, "
            "Google Cloud Run, and Cloud Firestore. With zero login, paste or forward any single Telegram call "
            "to check its real NSE and BSE outcome in 5 seconds, catching paywalled stop-losses, prohibited "
            "WhatsApp account handling, and coordinated stock pumps. Or connect a Telegram channel via QR code "
            "behind a socket firewall that blocks all personal chats, with one-click key deletion. "
            "During market hours, active option strikes stay hidden until 3:45 PM, and unlock automatically "
            "after market close."
        ),
    ),
    (
        "04_result",
        (
            "Look at the result on a typical VIP channel starting with one lakh rupees. "
            "The channel claims you finished with one lakh thirty-five thousand and sixty-five rupees. "
            "Enter 60 seconds later and pay real slippage, brokerage, and April 2026's 0.15 percent options tax, "
            "and your one lakh drops to fifty-three thousand four hundred and eighty-one rupees. "
            "Miss fast chat exits and hold till 3:15 PM, and you are left with twenty-five thousand four hundred "
            "and seventy rupees, with SHA-256 proof of every deleted losing trade. "
            "Compare that against a verified SEBI Research Analyst baseline, where actual follower capital grows "
            "cleanly to one lakh fifteen thousand five hundred and seven rupees. "
            "True P and L turns Telegram hype into audited rupee truth."
        ),
    ),
]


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


def infer_timings_from_single_mp3(mp3_path: Path) -> dict[str, int]:
    """Infer 4 STAR scene durations (ms) using character-length ratios snapped to detected silences."""
    total_sec = probe_duration_sec(mp3_path)
    char_counts = [len(text) for _, text in SEGMENTS]
    total_chars = sum(char_counts)
    cum_ratios = [
        sum(char_counts[:1]) / total_chars,
        sum(char_counts[:2]) / total_chars,
        sum(char_counts[:3]) / total_chars,
    ]
    expected_splits = [r * total_sec for r in cum_ratios]

    proc = subprocess.run(
        [
            "ffmpeg",
            "-i",
            str(mp3_path),
            "-af",
            "silencedetect=noise=-34dB:d=0.32",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    starts = [float(m.group(1)) for m in re.finditer(r"silence_start:\s*([0-9.]+)", proc.stderr)]
    ends = [float(m.group(1)) for m in re.finditer(r"silence_end:\s*([0-9.]+)", proc.stderr)]
    midpoints = [(s + e) / 2.0 for s, e in zip(starts, ends)]

    chosen: list[float] = []
    prev_t = 4.0
    for exp_t in expected_splits:
        candidates = [m for m in midpoints if prev_t + 5.0 < m < total_sec - 5.0 and abs(m - exp_t) <= 8.0]
        snap_t = min(candidates, key=lambda m: abs(m - exp_t)) if candidates else exp_t
        chosen.append(snap_t)
        prev_t = snap_t

    t1, t2, t3 = chosen
    d1_ms = int(round(t1 * 1000))
    d2_ms = int(round((t2 - t1) * 1000))
    d3_ms = int(round((t3 - t2) * 1000))
    d4_ms = max(1000, int(round(total_sec * 1000)) - (d1_ms + d2_ms + d3_ms))
    return {
        "d1_ms": d1_ms,
        "d2_ms": d2_ms,
        "d3_ms": d3_ms,
        "d4_ms": d4_ms,
        "total_ms": d1_ms + d2_ms + d3_ms + d4_ms,
    }


async def synthesize_fallback_segments(tmp_dir: Path) -> list[tuple[str, Path, float]]:
    import edge_tts

    results: list[tuple[str, Path, float]] = []
    for name, text in SEGMENTS:
        seg_mp3 = tmp_dir / f"{name}.mp3"
        comm = edge_tts.Communicate(text=text, voice=DEFAULT_VOICE, rate=DEFAULT_RATE)
        await comm.save(str(seg_mp3))
        dur = probe_duration_sec(seg_mp3)
        results.append((name, seg_mp3, dur))
        print(f"[TTS] {name}: {dur:.2f}s ({seg_mp3.stat().st_size} bytes)")
    return results


def build_combined_audio(segments: list[tuple[str, Path, float]], tmp_dir: Path, pause_sec: float = 0.45) -> Path:
    silence_mp3 = tmp_dir / "silence.mp3"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=24000:cl=mono",
            "-t",
            str(pause_sec),
            "-q:a",
            "2",
            str(silence_mp3),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    concat_txt = tmp_dir / "concat.txt"
    lines: list[str] = []
    for idx, (_, seg_path, _) in enumerate(segments):
        lines.append(f"file '{seg_path}'")
        if idx < len(segments) - 1:
            lines.append(f"file '{silence_mp3}'")
    concat_txt.write_text("\n".join(lines) + "\n", encoding="utf-8")

    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat_txt),
            "-c:a",
            "libmp3lame",
            "-b:a",
            "192k",
            str(VOICEOVER_MP3),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return VOICEOVER_MP3


def main() -> None:
    parser = argparse.ArgumentParser(description="Build TrueP&L 1080p STAR Demo Video")
    parser.add_argument("--elevenlabs-mp3", type=Path, default=None, help="Path to ElevenLabs voiceover MP3")
    args = parser.parse_args()

    tmp_dir = Path(tempfile.mkdtemp(prefix="truepnl_video_"))
    try:
        if args.elevenlabs_mp3 is not None:
            src_mp3 = args.elevenlabs_mp3.expanduser().resolve()
            if not src_mp3.exists():
                raise FileNotFoundError(f"ElevenLabs MP3 not found: {src_mp3}")
            if src_mp3 != VOICEOVER_MP3.resolve():
                shutil.copy2(src_mp3, VOICEOVER_MP3)
            timings = infer_timings_from_single_mp3(VOICEOVER_MP3)
            print(f"[ElevenLabs Audio] {VOICEOVER_MP3} ({probe_duration_sec(VOICEOVER_MP3):.2f}s)")
        else:
            segments = asyncio.run(synthesize_fallback_segments(tmp_dir))
            pause_ms = 450
            build_combined_audio(segments, tmp_dir, pause_sec=pause_ms / 1000.0)
            d1_ms = int(segments[0][2] * 1000) + pause_ms
            d2_ms = int(segments[1][2] * 1000) + pause_ms
            d3_ms = int(segments[2][2] * 1000) + pause_ms
            d4_ms = int(segments[3][2] * 1000)
            timings = {
                "d1_ms": d1_ms,
                "d2_ms": d2_ms,
                "d3_ms": d3_ms,
                "d4_ms": d4_ms,
                "total_ms": d1_ms + d2_ms + d3_ms + d4_ms,
            }

        timings_json = tmp_dir / "timings.json"
        timings_json.write_text(json.dumps(timings, indent=2), encoding="utf-8")
        print(f"[Timings] {json.dumps(timings)}")

        rec_out = subprocess.check_output(
            [
                "node",
                str(SUBMISSION_DIR / "record_walkthrough.mjs"),
                str(timings_json),
                str(tmp_dir / "raw_video"),
            ],
            cwd=str(ROOT),
            text=True,
        )
        print(rec_out.strip())
        webm_line = [ln for ln in rec_out.splitlines() if ln.startswith("RECORDED_WEBM=")][-1]
        webm_path = Path(webm_line.split("=", 1)[1].strip())
        vid_dur = probe_duration_sec(webm_path)
        aud_dur = probe_duration_sec(VOICEOVER_MP3)
        print(f"[Raw] Video={vid_dur:.2f}s, Audio={aud_dur:.2f}s")

        extra_pad = max(0.5, aud_dur - vid_dur + 1.0)
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(webm_path),
                "-i",
                str(VOICEOVER_MP3),
                "-vf",
                f"scale=1920:1080:flags=lanczos,fps=30,tpad=stop_mode=clone:stop_duration={extra_pad:.2f}",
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
                f"{aud_dur + 0.6:.2f}",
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
