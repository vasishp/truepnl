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


def draw_verified_left_text(
    draw: ImageDraw.ImageDraw,
    xy: tuple[int, int],
    text: str,
    *,
    fill: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    left_col_max_x: int,
    frame_x: int,
) -> tuple[int, int, int, int]:
    bbox = draw.textbbox(xy, text, font=font)
    assert bbox[2] <= frame_x - 24, (
        f"Left-column text clipped right boundary ({bbox[2]} > {frame_x - 24}): {text!r}"
    )
    assert bbox[2] <= left_col_max_x, (
        f"Left-column text exceeded left_col_max_x ({bbox[2]} > {left_col_max_x}): {text!r}"
    )
    draw.text(xy, text, fill=fill, font=font)
    return bbox


def main() -> None:
    width, height = 1600, 900
    canvas = Image.new("RGB", (width, height), "#0F172A")
    draw = ImageDraw.Draw(canvas)

    # Subtle accent bar at top
    draw.rectangle([0, 0, width, 10], fill="#10B981")

    left_x = 64
    left_col_max_x = 760
    frame_x, frame_y = 800, 82
    target_w = 736

    font_tag = load_font(16, bold=True)
    font_brand = load_font(64, bold=True)
    font_h1 = load_font(44, bold=True)
    font_sub = load_font(22, bold=False)
    font_card_label = load_font(17, bold=True)
    font_card_val = load_font(33, bold=True)
    font_card_note = load_font(16, bold=False)
    font_pill = load_font(16, bold=True)

    draw_verified_left_text(
        draw,
        (left_x, 66),
        "GEMINI 4 SPRINTS HYDERABAD  |  GOOGLE CLOUD RUN + FIRESTORE + GEMINI",
        fill="#34D399",
        font=font_tag,
        left_col_max_x=left_col_max_x,
        frame_x=frame_x,
    )
    draw_verified_left_text(
        draw,
        (left_x, 108),
        "TrueP&L",
        fill="#F8FAFC",
        font=font_brand,
        left_col_max_x=left_col_max_x,
        frame_x=frame_x,
    )
    draw_verified_left_text(
        draw,
        (left_x, 194),
        "Paper-Trade Reality Engine for",
        fill="#E2E8F0",
        font=font_h1,
        left_col_max_x=left_col_max_x,
        frame_x=frame_x,
    )
    draw_verified_left_text(
        draw,
        (left_x, 250),
        "Telegram Tip Channels",
        fill="#E2E8F0",
        font=font_h1,
        left_col_max_x=left_col_max_x,
        frame_x=frame_x,
    )
    draw_verified_left_text(
        draw,
        (left_x, 322),
        "Audits noisy Hinglish option calls against 1-minute NSE/BSE",
        fill="#94A3B8",
        font=font_sub,
        left_col_max_x=left_col_max_x,
        frame_x=frame_x,
    )
    draw_verified_left_text(
        draw,
        (left_x, 354),
        "prices, 60s follower lag, 0.15% STT, and SHA-256 edit proofs.",
        fill="#94A3B8",
        font=font_sub,
        left_col_max_x=left_col_max_x,
        frame_x=frame_x,
    )

    # Three comparison metric cards on left column (90d starting INR 1,00,000)
    card_w = 668
    assert left_x + card_w <= left_col_max_x
    cards = [
        (
            "CHANNEL CLAIMED (0S)",
            "INR 1,35,065",
            "+35.1%  |  0s delay, INR 0 fees",
            "#CBD5E1",
            "#1E293B",
            "#475569",
        ),
        (
            "ACTUAL FOLLOWER (60S)",
            "INR 53,481",
            "-46.5%  |  Real 1m candles + brokerage & 0.15% STT",
            "#FCD34D",
            "#1E293B",
            "#D97706",
        ),
        (
            "HELD TILL 3:15 PM",
            "INR 25,470",
            "-74.5%  |  Missed chat exits, auto-squared at 3:15 PM",
            "#FCA5A5",
            "#1E293B",
            "#EF4444",
        ),
    ]
    cy = 418
    for label, val, note, val_color, bg, border in cards:
        draw.rounded_rectangle(
            [left_x, cy, left_x + card_w, cy + 108],
            radius=14,
            fill=bg,
            outline=border,
            width=2,
        )
        draw_verified_left_text(
            draw,
            (left_x + 22, cy + 14),
            label,
            fill="#94A3B8",
            font=font_card_label,
            left_col_max_x=left_col_max_x,
            frame_x=frame_x,
        )
        val_bbox = draw_verified_left_text(
            draw,
            (left_x + 22, cy + 40),
            val,
            fill=val_color,
            font=font_card_val,
            left_col_max_x=left_col_max_x,
            frame_x=frame_x,
        )
        draw_verified_left_text(
            draw,
            (val_bbox[2] + 18, cy + 53),
            note,
            fill="#94A3B8",
            font=font_card_note,
            left_col_max_x=left_col_max_x,
            frame_x=frame_x,
        )
        cy += 122

    # Tech stack pills at bottom left
    pills = ["Antigravity", "Gemini 2.5 API", "Cloud Run Mumbai", "Firestore SHA-256"]
    px = left_x
    for p in pills:
        p_bbox = draw.textbbox((0, 0), p, font=font_pill)
        pw = (p_bbox[2] - p_bbox[0]) + 26
        assert px + pw <= left_col_max_x, f"Pill exceeded left_col_max_x ({px + pw} > {left_col_max_x})"
        assert px + pw <= frame_x - 24, f"Pill clipped right boundary ({px + pw} > {frame_x - 24})"
        draw.rounded_rectangle(
            [px, 804, px + pw, 844],
            radius=20,
            fill="#1E293B",
            outline="#334155",
        )
        draw_verified_left_text(
            draw,
            (px + 13, 815),
            p,
            fill="#E2E8F0",
            font=font_pill,
            left_col_max_x=left_col_max_x,
            frame_x=frame_x,
        )
        px += pw + 10

    # Right side: framed top crop of live dashboard screenshot
    assert SCREENSHOT.exists(), f"Missing screenshot: {SCREENSHOT}"
    shot = Image.open(SCREENSHOT).convert("RGB")
    crop_h = min(shot.height, 1438)
    shot_crop = shot.crop((0, 0, shot.width, crop_h))
    actual_h = int(round(target_w * (shot_crop.height / shot_crop.width)))
    shot_resized = shot_crop.resize((target_w, actual_h), Image.Resampling.LANCZOS)

    draw.rounded_rectangle(
        [frame_x - 8, frame_y - 8, frame_x + target_w + 8, frame_y + actual_h + 8],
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
