"""Reusable slide layout, Pillow viewport cropping, and deterministic validator helpers."""

from __future__ import annotations

from pathlib import Path
import re
import sys

from PIL import Image, ImageOps
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE, MSO_SHAPE_TYPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.slide import Slide
from pptx.util import Inches, Pt

REPO_ROOT = Path(__file__).resolve().parents[1]
CONTRACTS_PY = REPO_ROOT / "packages" / "contracts" / "py"
UNSLOP_DIR = REPO_ROOT / ".agents" / "skills" / "unslop" / "scripts"
for extra_path in (CONTRACTS_PY, UNSLOP_DIR):
    if str(extra_path) not in sys.path:
        sys.path.insert(0, str(extra_path))

import check_unslop  # type: ignore[import-not-found]
import truepnl_contracts as c

SLIDE_W_IN = 13.333
SLIDE_H_IN = 7.5

BG_CANVAS = RGBColor(248, 250, 252)
SLATE_900 = RGBColor(15, 23, 42)
SLATE_700 = RGBColor(51, 65, 85)
SLATE_500 = RGBColor(100, 116, 139)
BORDER_MUTED = RGBColor(203, 213, 225)
WHITE = RGBColor(255, 255, 255)

BLUE_700 = RGBColor(29, 78, 216)
BLUE_50 = RGBColor(239, 246, 255)
BLUE_200 = RGBColor(191, 219, 254)

EMERALD_700 = RGBColor(4, 120, 87)
EMERALD_50 = RGBColor(236, 253, 245)
EMERALD_200 = RGBColor(167, 243, 208)

AMBER_700 = RGBColor(180, 83, 9)
AMBER_50 = RGBColor(255, 251, 235)
AMBER_200 = RGBColor(253, 230, 138)

CRIMSON_700 = RGBColor(190, 18, 60)
CRIMSON_50 = RGBColor(255, 241, 242)
CRIMSON_200 = RGBColor(254, 205, 211)


def add_header(
    slide: Slide,
    *,
    slide_num: int,
    kicker: str,
    title: str,
    subtitle: str = "",
) -> None:
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = BG_CANVAS

    banner = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(0.0), Inches(0.0), Inches(11.65), Inches(1.18)
    )
    banner.fill.solid()
    banner.fill.fore_color.rgb = SLATE_900
    banner.line.fill.background()
    banner.shadow.inherit = False

    tf = banner.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = Inches(0.50)
    tf.margin_right = Inches(0.20)
    tf.margin_top = Inches(0.10)
    tf.margin_bottom = Inches(0.10)

    p0 = tf.paragraphs[0]
    p0.alignment = PP_ALIGN.LEFT
    p0.text = kicker.upper()
    p0.font.name = "Calibri"
    p0.font.size = Pt(10)
    p0.font.bold = True
    p0.font.color.rgb = RGBColor(147, 197, 253)
    p0.space_after = Pt(2)

    p1 = tf.add_paragraph()
    p1.alignment = PP_ALIGN.LEFT
    p1.text = title
    p1.font.name = "Calibri"
    p1.font.size = Pt(21)
    p1.font.bold = True
    p1.font.color.rgb = WHITE
    if subtitle:
        p1.space_after = Pt(2)
        p2 = tf.add_paragraph()
        p2.alignment = PP_ALIGN.LEFT
        p2.text = subtitle
        p2.font.name = "Calibri"
        p2.font.size = Pt(11)
        p2.font.color.rgb = RGBColor(203, 213, 225)

    badge = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(11.65), Inches(0.0), Inches(SLIDE_W_IN - 11.65), Inches(1.18)
    )
    badge.fill.solid()
    badge.fill.fore_color.rgb = RGBColor(30, 41, 59)
    badge.line.fill.background()
    badge.shadow.inherit = False
    btf = badge.text_frame
    btf.vertical_anchor = MSO_ANCHOR.MIDDLE
    bp = btf.paragraphs[0]
    bp.alignment = PP_ALIGN.CENTER
    bp.text = f"TrueP&L  |  {slide_num:02d} / 10"
    bp.font.name = "Calibri"
    bp.font.size = Pt(11)
    bp.font.bold = True
    bp.font.color.rgb = RGBColor(226, 232, 240)


def add_footer(slide: Slide, note: str) -> None:
    box = slide.shapes.add_textbox(Inches(0.50), Inches(7.12), Inches(12.33), Inches(0.28))
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Inches(0.0)
    p = tf.paragraphs[0]
    p.text = note
    p.font.name = "Calibri"
    p.font.size = Pt(9.5)
    p.font.color.rgb = SLATE_500


def add_card(
    slide: Slide,
    *,
    left: float,
    top: float,
    width: float,
    height: float,
    title: str,
    bullets: list[str],
    fill_rgb: RGBColor = WHITE,
    border_rgb: RGBColor = BORDER_MUTED,
    title_rgb: RGBColor = SLATE_900,
    body_rgb: RGBColor = SLATE_700,
    title_pt: float = 13.5,
    body_pt: float = 10.5,
) -> None:
    shape = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE, Inches(left), Inches(top), Inches(width), Inches(height)
    )
    shape.adjustments[0] = 0.04
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill_rgb
    shape.line.color.rgb = border_rgb
    shape.line.width = Pt(1.25)
    shape.shadow.inherit = False

    tf = shape.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.TOP
    tf.margin_left = Inches(0.18)
    tf.margin_right = Inches(0.18)
    tf.margin_top = Inches(0.14)
    tf.margin_bottom = Inches(0.12)

    p0 = tf.paragraphs[0]
    p0.alignment = PP_ALIGN.LEFT
    p0.text = title
    p0.font.name = "Calibri"
    p0.font.size = Pt(title_pt)
    p0.font.bold = True
    p0.font.color.rgb = title_rgb
    p0.space_after = Pt(5)

    for idx, line in enumerate(bullets):
        p = tf.add_paragraph()
        p.alignment = PP_ALIGN.LEFT
        p.text = line
        p.font.name = "Calibri"
        p.font.size = Pt(body_pt)
        p.font.color.rgb = body_rgb
        p.space_after = Pt(3.5 if idx < len(bullets) - 1 else 0)


def crop_and_frame_screenshot(
    src_path: Path, dst_path: Path, crop_box: tuple[int, int, int, int] | None = None
) -> tuple[int, int]:
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src_path) as im:
        rgb_im = im.convert("RGB")
        cropped = rgb_im.crop(crop_box) if crop_box is not None else rgb_im
        framed = ImageOps.expand(cropped, border=3, fill=(148, 163, 184))
        framed.save(dst_path, format="PNG", optimize=True)
        return framed.size


def add_fitted_picture(
    slide: Slide,
    img_path: Path,
    *,
    box_left: float,
    box_top: float,
    box_width: float,
    box_height: float,
) -> None:
    with Image.open(img_path) as im:
        px_w, px_h = im.size
    aspect = px_w / float(px_h)
    if aspect >= box_width / float(box_height):
        final_w, final_h = box_width, box_width / aspect
    else:
        final_h, final_w = box_height, box_height * aspect
    slide.shapes.add_picture(
        str(img_path),
        Inches(box_left + (box_width - final_w) / 2.0),
        Inches(box_top + (box_height - final_h) / 2.0),
        width=Inches(final_w),
        height=Inches(final_h),
    )


def verify_pptx_deck(pptx_path: Path) -> dict[str, object]:
    """Reload generated PPTX and mechanically verify slide geometry, images, and copy."""
    prs = Presentation(str(pptx_path))
    w_in = prs.slide_width / 914400.0
    h_in = prs.slide_height / 914400.0
    if abs(w_in - SLIDE_W_IN) > 0.02 or abs(h_in - SLIDE_H_IN) > 0.02:
        raise AssertionError(f"Expected 16:9 13.333x7.5 deck, got {w_in:.3f}x{h_in:.3f}")
    if len(prs.slides) != 10:
        raise AssertionError(f"Expected exactly 10 slides, found {len(prs.slides)}")

    picture_count = 0
    slide_titles: list[str] = []
    eps = 0.015

    for s_idx, slide in enumerate(prs.slides, start=1):
        boxes: list[tuple[str, float, float, float, float]] = []
        for sh_idx, shape in enumerate(slide.shapes):
            l_in = shape.left / 914400.0
            t_in = shape.top / 914400.0
            r_in = (shape.left + shape.width) / 914400.0
            b_in = (shape.top + shape.height) / 914400.0
            if l_in < -0.01 or t_in < -0.01 or r_in > w_in + 0.05 or b_in > h_in + 0.05:
                raise AssertionError(
                    f"Slide {s_idx} shape {sh_idx} out of bounds: ({l_in:.2f}, {t_in:.2f}, {r_in:.2f}, {b_in:.2f})"
                )
            label = f"shape_{sh_idx}"
            if shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
                if len(shape.image.blob) <= 0 or shape.width <= 0 or shape.height <= 0:
                    raise AssertionError(f"Slide {s_idx} picture {sh_idx} has empty image/size")
                picture_count += 1
                label = f"picture_{sh_idx}"
            elif shape.has_text_frame:
                raw_text = shape.text_frame.text.strip()
                if raw_text:
                    label = raw_text[:36]
                    if sh_idx == 0:
                        lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]
                        slide_titles.append(lines[1] if len(lines) > 1 else lines[0])
                    if "\u2014" in raw_text or "\u2013" in raw_text:
                        raise AssertionError(f"Slide {s_idx} contains em/en dash in: {raw_text[:80]}")
                    bns_hits = c.find_bns356_violations(raw_text)
                    if bns_hits:
                        raise AssertionError(f"Slide {s_idx} BNS 356 violation {bns_hits}")
                    for pat in check_unslop.BANNED_WORDS + check_unslop.BANNED_PHRASES:
                        m = re.search(pat, raw_text, flags=re.IGNORECASE)
                        if m:
                            raise AssertionError(f"Slide {s_idx} unslop violation '{m.group(0)}'")
            boxes.append((label, l_in, t_in, r_in, b_in))

        for i in range(len(boxes)):
            n1, l1, t1, r1, b1 = boxes[i]
            for j in range(i + 1, len(boxes)):
                n2, l2, t2, r2, b2 = boxes[j]
                if min(r1, r2) - max(l1, l2) > eps and min(b1, b2) - max(t1, t2) > eps:
                    raise AssertionError(f"Slide {s_idx} overlap between '{n1}' and '{n2}'")

    if picture_count < 5:
        raise AssertionError(f"Expected >= 5 embedded screenshots, found {picture_count}")

    return {
        "slides": len(prs.slides),
        "dimensions_in": f"{w_in:.3f}x{h_in:.3f}",
        "embedded_pictures": picture_count,
        "slide_titles": slide_titles,
        "bns356_violations": 0,
        "em_en_dashes": 0,
        "shape_overlaps": 0,
    }
