#!/usr/bin/env python3
"""Generate a 1600x900 PNG System Architecture Diagram for TrueP&L."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "screenshots" / "00_architecture_diagram.png"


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


def wrap_lines(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    max_width: int,
) -> list[str]:
    words = text.split()
    lines: list[str] = []
    cur = ""
    for word in words:
        candidate = word if not cur else f"{cur} {word}"
        bbox = draw.textbbox((0, 0), candidate, font=font)
        if (bbox[2] - bbox[0]) <= max_width:
            cur = candidate
        else:
            if cur:
                lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def draw_arrow(draw: ImageDraw.ImageDraw, x1: int, y: int, x2: int, color: str) -> None:
    draw.line([(x1, y), (x2 - 8, y)], fill=color, width=3)
    draw.polygon([(x2, y), (x2 - 11, y - 6), (x2 - 11, y + 6)], fill=color)


def main() -> None:
    width, height = 1600, 900
    canvas = Image.new("RGB", (width, height), "#0F172A")
    draw = ImageDraw.Draw(canvas)

    draw.rectangle([0, 0, width, 8], fill="#10B981")

    f_tag = load_font(15, bold=True)
    f_title = load_font(32, bold=True)
    f_col = load_font(15, bold=True)
    f_box_title = load_font(18, bold=True)
    f_box_badge = load_font(12, bold=True)
    f_box_body = load_font(14, bold=False)
    f_footer = load_font(14, bold=True)

    draw.text(
        (48, 30),
        "TRUEP&L SYSTEM ARCHITECTURE  |  GOOGLE CLOUD MUMBAI (ASIA-SOUTH1) + GEMINI 2.5 API",
        fill="#34D399",
        font=f_tag,
    )
    draw.text(
        (48, 56),
        "Cryptographic Telegram Audit & NSE/BSE Paper-Trade Reality Pipeline",
        fill="#F8FAFC",
        font=f_title,
    )

    columns = [
        {
            "header": "1. INGESTION & FIREWALL",
            "accent": "#38BDF8",
            "boxes": [
                (
                    "@TruePnLBot Webhook",
                    "CLOUD RUN",
                    "Zero-login 5s single-tip check (/tip-check) against real post-time 1m NSE/BSE candles.",
                ),
                (
                    "MTProto Worker Pool",
                    "WORKER POOL",
                    "16 Firestore shard_leases with 10s drain fence. Socket Zero-DM Firewall drops peerUser frames.",
                ),
                (
                    "KMS Session + DPDP Wipe",
                    "CLOUD KMS",
                    "AES-256-GCM envelope encryption. 1-click auth.logOut and cryptographic DEK destruction.",
                ),
            ],
        },
        {
            "header": "2. HYBRID AI EXTRACTION",
            "accent": "#A78BFA",
            "boxes": [
                (
                    "Stage 0 Scam & XML Shield",
                    "PYTHON SHIELD",
                    "INR 0 LLM cost: blocks forwards, .apk links, QIB pools, non-.ra@valid UPI, and prompt injection.",
                ),
                (
                    "Gemini 2.5 Structured Parse",
                    "VERTEX AI",
                    "google-genai in asia-south1: 97% Flash (temp=0) + 3% Pro for Hinglish orphan reply resolution.",
                ),
                (
                    "Stage 2 Python Signal FSM",
                    "DETERMINISTIC",
                    "15s pre-fill typo lock, retains deleted losers, quarantines missing or fake option expiries.",
                ),
            ],
        },
        {
            "header": "3. QUANT & WORM ARCHIVE",
            "accent": "#FBBF24",
            "boxes": [
                (
                    "3-Line Reality Quant Engine",
                    "PURE PYTHON",
                    "Prices Claimed (0s) vs Follower (60s lag + INR 20 + 0.15% STT) vs 3:15 PM passive square-off.",
                ),
                (
                    "IST Market Reconciler Job",
                    "CLOUD RUN JOB",
                    "6 Cloud Scheduler checkpoints: 09:14 sync, 15:15 RMS square-off, 15:29 expiry, 00:05 WORM.",
                ),
                (
                    "Append-Only SHA-256 Log",
                    "FIRESTORE + GCS",
                    "Firestore Native (update/delete=false) hash chain anchored nightly to GCS Bucket Lock Merkle root.",
                ),
            ],
        },
        {
            "header": "4. SERVING & COMPLIANCE",
            "accent": "#34D399",
            "boxes": [
                (
                    "FastAPI Read/Write BFF",
                    "CLOUD RUN",
                    "Serves 4,077 B precomputed channel rollups in p95 = 10.6 ms with INR 0.00 waterfall check.",
                ),
                (
                    "SEBI 15:45 IST Embargo",
                    "COMPLIANCE",
                    "Redacts active intraday option strikes before 3:45 PM IST so audits never act as live trade tips.",
                ),
                (
                    "Next.js 15 + React 19 UI",
                    "CLOUD RUN",
                    "Rs 1,00,000 simulator, 30s/60s/3m lag toggle, 5 red-flag badges, and SHA-256 proof drawer.",
                ),
            ],
        },
    ]

    col_w = 346
    gap = 38
    start_x = 48
    col_top = 122
    col_bottom = 788

    for idx, col in enumerate(columns):
        cx = start_x + idx * (col_w + gap)
        accent = col["accent"]

        # Outer column container
        draw.rounded_rectangle(
            [cx, col_top, cx + col_w, col_bottom],
            radius=16,
            fill="#131E33",
            outline="#334155",
            width=2,
        )
        draw.rounded_rectangle(
            [cx, col_top, cx + col_w, col_top + 44],
            radius=16,
            fill="#1E293B",
            outline=accent,
            width=2,
        )
        hdr_bbox = draw.textbbox((cx + 16, col_top + 14), col["header"], font=f_col)
        assert hdr_bbox[2] <= cx + col_w - 14, f"Header clipped: {col['header']}"
        draw.text((cx + 16, col_top + 14), col["header"], fill=accent, font=f_col)

        by = col_top + 64
        box_h = 186
        box_gap = 20
        for b_title, b_badge, b_body in col["boxes"]:
            bx1, bx2 = cx + 16, cx + col_w - 16
            draw.rounded_rectangle(
                [bx1, by, bx2, by + box_h],
                radius=12,
                fill="#1E293B",
                outline="#475569",
                width=2,
            )

            # Badge pill top-right inside card
            badge_bbox = draw.textbbox((0, 0), b_badge, font=f_box_badge)
            bw = (badge_bbox[2] - badge_bbox[0]) + 18
            bx_pill = bx2 - bw - 12
            draw.rounded_rectangle(
                [bx_pill, by + 12, bx2 - 12, by + 34],
                radius=10,
                fill="#0F172A",
                outline=accent,
                width=1,
            )
            draw.text((bx_pill + 9, by + 16), b_badge, fill=accent, font=f_box_badge)

            # Title
            t_bbox = draw.textbbox((bx1 + 14, by + 44), b_title, font=f_box_title)
            assert t_bbox[2] <= bx2 - 12, f"Box title clipped: {b_title}"
            draw.text((bx1 + 14, by + 44), b_title, fill="#F8FAFC", font=f_box_title)

            # Wrapped body
            lines = wrap_lines(draw, b_body, f_box_body, max_width=(bx2 - bx1 - 28))
            ly = by + 76
            for line in lines:
                l_bbox = draw.textbbox((bx1 + 14, ly), line, font=f_box_body)
                assert l_bbox[2] <= bx2 - 10, f"Body line clipped: {line}"
                draw.text((bx1 + 14, ly), line, fill="#CBD5E1", font=f_box_body)
                ly += 21
            assert ly <= by + box_h - 8, f"Body overflowed card vertically: {b_title}"

            by += box_h + box_gap

        # Arrows to next column across all 3 horizontal tiers
        if idx < len(columns) - 1:
            ax1 = cx + col_w + 4
            ax2 = cx + col_w + gap - 4
            for row in range(3):
                ay = col_top + 64 + row * (box_h + box_gap) + (box_h // 2)
                draw_arrow(draw, ax1, ay, ax2, "#64748B")

    # Bottom governance & verification strip
    draw.rounded_rectangle(
        [48, 814, width - 48, 868],
        radius=12,
        fill="#1E293B",
        outline="#10B981",
        width=2,
    )
    footer_text = (
        "VERIFIED PIPELINE: 151 Python & 0-Survivor Mutation Tests  |  29 Vitest + 6/6 Playwright E2E  |  "
        "Zero-Training Vertex AI (Telegram ToS 1.5)  |  Apache-2.0 Open Source"
    )
    f_bbox = draw.textbbox((72, 833), footer_text, font=f_footer)
    assert f_bbox[2] <= width - 64, f"Footer clipped: {f_bbox[2]}"
    draw.text((72, 833), footer_text, fill="#E2E8F0", font=f_footer)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(OUT, format="PNG", optimize=True)
    print(f"Saved architecture diagram: {OUT} ({OUT.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
