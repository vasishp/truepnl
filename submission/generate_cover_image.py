#!/usr/bin/env python3
"""Generate a clean 1600x900 (16:9) Kaggle Writeup Cover Image for TrueP&L."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
SCREENSHOT = ROOT / "docs" / "screenshots" / "02_jackpot_audit_3line.png"
OUT = ROOT / "submission" / "kaggle_cover_image.png"


def load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [
            "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
            "/System/Library/Fonts/HelveticaNeue.ttc",
            "/Library/Fonts/SF-Pro-Display-Bold.otf",
        ]
        if bold
        else [
            "/System/Library/Fonts/Supplemental/Arial.ttf",
            "/System/Library/Fonts/HelveticaNeue.ttc",
        ]
    )
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def main() -> None:
    width, height = 1600, 900
    canvas = Image.new("RGB", (width, height), "#0F172A")
    draw = ImageDraw.Draw(canvas)

    # Subtle accent bar at top
    draw.rectangle([0, 0, width, 10], fill="#10B981")

    font_tag = load_font(20, bold=True)
    font_h1 = load_font(54, bold=True)
    font_sub = load_font(25, bold=False)
    font_card_label = load_font(18, bold=True)
    font_card_val = load_font(34, bold=True)
    font_pill = load_font(18, bold=True)

    left_x = 72
    draw.text(
        (left_x, 68),
        "GEMINI 4 SPRINTS HYDERABAD  |  GOOGLE CLOUD RUN + FIRESTORE + GEMINI",
        fill="#34D399",
        font=font_tag,
    )
    draw.text((left_x, 118), "TrueP&L", fill="#F8FAFC", font=load_font(68, bold=True))
    draw.text(
        (left_x, 206),
        "Paper-Trade Reality Engine for",
        fill="#E2E8F0",
        font=font_h1,
    )
    draw.text(
        (left_x, 270),
        "Telegram Tip Channels",
        fill="#E2E8F0",
        font=font_h1,
    )
    draw.text(
        (left_x, 352),
        "Audits noisy Hinglish option calls against 1-minute NSE/BSE",
        fill="#94A3B8",
        font=font_sub,
    )
    draw.text(
        (left_x, 386),
        "prices, 60s follower lag, 0.15% STT, and SHA-256 edit proofs.",
        fill="#94A3B8",
        font=font_sub,
    )

    # Three comparison metric cards on left column
    cards = [
        ("TIPSTER CLAIMED (T+0S)", "INR 1,35,065", "#CBD5E1", "#1E293B", "#475569"),
        ("REALISTIC FOLLOWER (T+60S)", "INR 50,067", "#FCD34D", "#1E293B", "#D97706"),
        ("TOOK TIP & FORGOT (15:15 IST)", "INR 22,056", "#FCA5A5", "#1E293B", "#EF4444"),
    ]
    cy = 456
    for label, val, val_color, bg, border in cards:
        draw.rounded_rectangle(
            [left_x, cy, left_x + 640, cy + 92],
            radius=14,
            fill=bg,
            outline=border,
            width=2,
        )
        draw.text((left_x + 24, cy + 16), label, fill="#94A3B8", font=font_card_label)
        draw.text((left_x + 24, cy + 42), val, fill=val_color, font=font_card_val)
        cy += 108

    # Tech stack pills at bottom left
    pills = ["Antigravity", "Gemini 2.5 API", "Cloud Run Mumbai", "Firestore SHA-256"]
    px = left_x
    for p in pills:
        bbox = draw.textbbox((0, 0), p, font=font_pill)
        pw = (bbox[2] - bbox[0]) + 32
        draw.rounded_rectangle([px, 804, px + pw, 846], radius=21, fill="#1E293B", outline="#334155")
        draw.text((px + 16, 814), p, fill="#E2E8F0", font=font_pill)
        px += pw + 12

    # Right side: framed top crop of live dashboard screenshot
    if SCREENSHOT.exists():
        shot = Image.open(SCREENSHOT).convert("RGB")
        crop_h = min(shot.height, int(shot.width * 1.05))
        shot_crop = shot.crop((0, 0, shot.width, crop_h))
        target_w = 740
        target_h = int(target_w * (shot_crop.height / shot_crop.width))
        target_h = min(target_h, 760)
        shot_resized = shot_crop.resize((target_w, target_h), Image.Resampling.LANCZOS)

        frame_x, frame_y = 790, 70
        draw.rounded_rectangle(
            [frame_x - 8, frame_y - 8, frame_x + target_w + 8, frame_y + target_h + 8],
            radius=18,
            fill="#F8FAFC",
            outline="#334155",
            width=3,
        )
        canvas.paste(shot_resized, (frame_x, frame_y))

    OUT.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(OUT, format="PNG", optimize=True)
    print(f"Saved Kaggle cover image: {OUT} ({OUT.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
