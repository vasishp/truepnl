#!/usr/bin/env python3
"""Generate and mechanically verify the 10-slide 16:9 TrueP&L Buildathon Pitch Deck."""

from __future__ import annotations

import json
from pathlib import Path

from pptx import Presentation
from pptx.util import Inches

from slide_helpers import (
    REPO_ROOT,
    SLIDE_H_IN,
    SLIDE_W_IN,
    crop_and_frame_screenshot,
    verify_pptx_deck,
)
from slides_part1 import add_slides_1_to_5
from slides_part2 import add_slides_6_to_10

SCREENSHOTS_DIR = REPO_ROOT / "docs" / "screenshots"
CROPPED_DIR = REPO_ROOT / "submission" / "cropped_assets"
OUT_PPTX = REPO_ROOT / "submission" / "TruePnL_Buildathon_Pitch.pptx"

__all__ = ["OUT_PPTX", "build_deck", "verify_pptx_deck"]


def prepare_screenshots() -> dict[str, Path]:
    specs: dict[str, tuple[str, tuple[int, int, int, int] | None]] = {
        "landing": ("01_landing_channels.png", (70, 0, 1370, 1130)),
        "jackpot_3line": ("02_jackpot_audit_3line.png", (70, 645, 1370, 1940)),
        "alpha_ra": ("03_alpha_ra_benchmark.png", (70, 180, 1370, 1500)),
        "tamper_drawer": ("04_tamper_proof_drawer.png", None),
        "embargo_1130": ("05a_qib_embargo_1130.png", (70, 175, 1370, 1260)),
        "qr_modal": ("06_qr_link_modal.png", (260, 130, 1180, 770)),
        "bot_check": ("07_bot_check_verdicts.png", (80, 620, 1360, 1650)),
        "mobile_390": ("08_mobile_390px_audit.png", (0, 0, 390, 910)),
    }
    out: dict[str, Path] = {}
    for key, (fname, box) in specs.items():
        dst = CROPPED_DIR / f"{key}.png"
        crop_and_frame_screenshot(SCREENSHOTS_DIR / fname, dst, box)
        out[key] = dst
    return out


def build_deck() -> Path:
    imgs = prepare_screenshots()
    prs = Presentation()
    prs.slide_width = Inches(SLIDE_W_IN)
    prs.slide_height = Inches(SLIDE_H_IN)

    add_slides_1_to_5(prs, imgs)
    add_slides_6_to_10(prs, imgs)

    OUT_PPTX.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(OUT_PPTX))
    return OUT_PPTX


def main() -> int:
    pptx_path = build_deck()
    report = verify_pptx_deck(pptx_path)
    report["pptx_path"] = str(pptx_path)
    report["pptx_bytes"] = pptx_path.stat().st_size
    print("DECK_VERIFICATION_PASSED:")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
