"""PowerPoint (.pptx) from a Studio presentation.

Author: Hynek Cihlář (Bc. Hynek Cihlář)

Without a template the deck is drawn in the Open Notebook look (16:9, fern and
teal on white, dark title and section slides). With ``OPEN_NOTEBOOK_PPTX_TEMPLATE``
pointing to a .pptx without slides, its layouts are used instead: "Title Slide",
"Section Header", "Title and Content" and "Two Content" (matched by name, else
the usual positions 0, 2, 1 and 3). Speaker notes go to the slide notes.
"""

import io
import os
from typing import Any, Optional

from loguru import logger
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches, Pt

TEMPLATE_ENV = "OPEN_NOTEBOOK_PPTX_TEMPLATE"

INK = RGBColor(0x23, 0x25, 0x2A)
INK_SOFT = RGBColor(0x56, 0x5A, 0x61)
FERN = RGBColor(0x2E, 0x6B, 0x4F)
FERN_DEEP = RGBColor(0x1F, 0x4A, 0x37)
TEAL = RGBColor(0x0E, 0x72, 0x68)
TEAL_TINT = RGBColor(0xDD, 0xEC, 0xE8)
GOLD = RGBColor(0xA9, 0x7B, 0x12)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
PAPER = RGBColor(0xF6, 0xF5, 0xF1)

WIDTH = Inches(13.333)
HEIGHT = Inches(7.5)
MARGIN = Inches(0.7)


def _text(
    slide: Any,
    left: int,
    top: int,
    width: int,
    height: int,
    text: str,
    size: int,
    color: RGBColor = INK,
    bold: bool = False,
    align: Any = PP_ALIGN.LEFT,
    anchor: Any = MSO_ANCHOR.TOP,
) -> Any:
    box = slide.shapes.add_textbox(left, top, width, height)
    frame = box.text_frame
    frame.word_wrap = True
    frame.vertical_anchor = anchor
    paragraph = frame.paragraphs[0]
    paragraph.alignment = align
    run = paragraph.add_run()
    run.text = text
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = color
    return box


def _bullets(
    slide: Any,
    left: int,
    top: int,
    width: int,
    height: int,
    items: list[str],
    size: int,
    color: RGBColor = INK,
) -> None:
    frame = slide.shapes.add_textbox(left, top, width, height).text_frame
    frame.word_wrap = True
    for index, item in enumerate(items):
        paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        paragraph.space_after = Pt(10)
        marker = paragraph.add_run()
        marker.text = "■  "
        marker.font.size = Pt(size - 6)
        marker.font.color.rgb = TEAL
        run = paragraph.add_run()
        run.text = item
        run.font.size = Pt(size)
        run.font.color.rgb = color


def _rect(
    slide: Any, left: int, top: int, width: int, height: int, color: RGBColor
) -> Any:
    shape = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, left, top, width, height)
    shape.fill.solid()
    shape.fill.fore_color.rgb = color
    shape.line.fill.background()
    shape.shadow.inherit = False
    return shape


def _bullet_size(items: list[str]) -> int:
    length = sum(len(item) for item in items)
    if length > 700:
        return 14
    if length > 450:
        return 16
    if length > 250:
        return 18
    return 22


def _content_frame(slide: Any, title: str, number: int, deck_title: str) -> None:
    """White content slide: title, accent line and a footer."""
    _rect(slide, 0, 0, WIDTH, HEIGHT, WHITE)
    _rect(slide, MARGIN, Inches(1.35), Inches(1.2), Emu(38100), TEAL)
    _text(
        slide,
        MARGIN,
        Inches(0.45),
        WIDTH - 2 * MARGIN,
        Inches(0.9),
        title,
        30,
        INK,
        True,
    )
    _text(
        slide,
        MARGIN,
        HEIGHT - Inches(0.55),
        WIDTH - 2 * MARGIN - Inches(1),
        Inches(0.35),
        deck_title,
        10,
        INK_SOFT,
    )
    _text(
        slide,
        WIDTH - MARGIN - Inches(1),
        HEIGHT - Inches(0.55),
        Inches(1),
        Inches(0.35),
        str(number),
        10,
        INK_SOFT,
        align=PP_ALIGN.RIGHT,
    )


def _draw_slide(deck: Any, slide_data: dict, number: int, deck_title: str) -> Any:
    slide = deck.slides.add_slide(deck.slide_layouts[6])  # blank
    kind = slide_data.get("type")
    title = slide_data.get("title", "")
    if kind == "section":
        _rect(slide, 0, 0, WIDTH, HEIGHT, FERN_DEEP)
        _rect(slide, MARGIN, Inches(3.0), Inches(1.2), Emu(50800), GOLD)
        _text(
            slide,
            MARGIN,
            Inches(3.2),
            WIDTH - 2 * MARGIN,
            Inches(1.6),
            title,
            40,
            WHITE,
            True,
        )
        return slide
    _content_frame(slide, title, number, deck_title)
    body_top = Inches(1.7)
    body_height = HEIGHT - body_top - Inches(0.9)
    body_width = WIDTH - 2 * MARGIN
    if kind == "two_columns":
        column = (body_width - Inches(0.5)) // 2
        for index, side in enumerate(("left", "right")):
            left = MARGIN + index * (column + Inches(0.5))
            _rect(slide, left, body_top, column, Inches(0.6), TEAL_TINT)
            _text(
                slide,
                left + Inches(0.2),
                body_top,
                column - Inches(0.4),
                Inches(0.6),
                slide_data.get(f"{side}_title", ""),
                18,
                TEAL,
                True,
                anchor=MSO_ANCHOR.MIDDLE,
            )
            items = slide_data.get(side) or []
            _bullets(
                slide,
                left,
                body_top + Inches(0.8),
                column,
                body_height - Inches(0.8),
                items,
                _bullet_size(items) - 2,
            )
    elif kind == "stats":
        stats = slide_data.get("stats") or []
        count = max(1, len(stats))
        gap = Inches(0.3)
        box_width = (body_width - gap * (count - 1)) // count
        for index, stat in enumerate(stats):
            left = MARGIN + index * (box_width + gap)
            _rect(slide, left, body_top + Inches(0.4), box_width, Inches(3.4), PAPER)
            _text(
                slide,
                left,
                body_top + Inches(0.8),
                box_width,
                Inches(1.4),
                stat.get("value", ""),
                44 if count <= 3 else 34,
                FERN,
                True,
                align=PP_ALIGN.CENTER,
            )
            _text(
                slide,
                left + Inches(0.2),
                body_top + Inches(2.3),
                box_width - Inches(0.4),
                Inches(1.4),
                stat.get("label", ""),
                16,
                INK_SOFT,
                align=PP_ALIGN.CENTER,
            )
    elif kind == "quote":
        _rect(slide, MARGIN, body_top + Inches(0.3), Emu(76200), Inches(3.2), GOLD)
        _text(
            slide,
            MARGIN + Inches(0.5),
            body_top + Inches(0.3),
            body_width - Inches(0.5),
            Inches(3.2),
            f"„{slide_data.get('quote', '')}“",
            28,
            INK,
            anchor=MSO_ANCHOR.MIDDLE,
        )
        if slide_data.get("source"):
            _text(
                slide,
                MARGIN + Inches(0.5),
                body_top + Inches(3.7),
                body_width - Inches(0.5),
                Inches(0.6),
                f"— {slide_data['source']}",
                16,
                INK_SOFT,
            )
    else:
        items = slide_data.get("bullets") or []
        _bullets(
            slide, MARGIN, body_top, body_width, body_height, items, _bullet_size(items)
        )
    return slide


def _title_slide(deck: Any, title: str, subtitle: str) -> Any:
    slide = deck.slides.add_slide(deck.slide_layouts[6])
    _rect(slide, 0, 0, WIDTH, HEIGHT, FERN_DEEP)
    _rect(slide, MARGIN, Inches(2.4), Inches(1.4), Emu(50800), GOLD)
    _text(
        slide,
        MARGIN,
        Inches(2.6),
        WIDTH - 2 * MARGIN,
        Inches(2.0),
        title,
        44,
        WHITE,
        True,
    )
    if subtitle:
        _text(
            slide,
            MARGIN,
            Inches(4.6),
            WIDTH - 2 * MARGIN,
            Inches(1.2),
            subtitle,
            20,
            TEAL_TINT,
        )
    return slide


def _layout(deck: Any, names: tuple[str, ...], index: int) -> Any:
    for layout in deck.slide_layouts:
        if layout.name in names:
            return layout
    layouts = list(deck.slide_layouts)
    return layouts[index] if index < len(layouts) else layouts[-1]


def _fill_placeholder(slide: Any, idx: int, lines: list[str]) -> bool:
    for shape in slide.placeholders:
        if shape.placeholder_format.idx == idx:
            frame = shape.text_frame
            frame.text = lines[0] if lines else ""
            for line in lines[1:]:
                frame.add_paragraph().text = line
            return True
    return False


def _template_slides(deck: Any, data: dict) -> None:
    """Slides on the layouts of the organisation's template."""
    title_layout = _layout(deck, ("Title Slide", "Titulní snímek"), 0)
    content_layout = _layout(deck, ("Title and Content", "Nadpis a obsah"), 1)
    section_layout = _layout(deck, ("Section Header", "Záhlaví oddílu"), 2)
    two_layout = _layout(deck, ("Two Content", "Dva obsahy"), 3)
    slide = deck.slides.add_slide(title_layout)
    if slide.shapes.title is not None:
        slide.shapes.title.text = data.get("title", "")
    _fill_placeholder(slide, 1, [data.get("subtitle", "")])
    for item in data["slides"]:
        kind = item.get("type")
        if kind == "section":
            slide = deck.slides.add_slide(section_layout)
        elif kind == "two_columns":
            slide = deck.slides.add_slide(two_layout)
            _fill_placeholder(
                slide, 1, [item.get("left_title", ""), *(item.get("left") or [])]
            )
            _fill_placeholder(
                slide, 2, [item.get("right_title", ""), *(item.get("right") or [])]
            )
        else:
            slide = deck.slides.add_slide(content_layout)
            if kind == "stats":
                lines = [
                    f"{s.get('value', '')} – {s.get('label', '')}"
                    for s in item.get("stats") or []
                ]
            elif kind == "quote":
                lines = [f"„{item.get('quote', '')}“", f"— {item.get('source', '')}"]
            else:
                lines = item.get("bullets") or []
            _fill_placeholder(slide, 1, lines)
        if slide.shapes.title is not None:
            slide.shapes.title.text = item.get("title", "")
        if item.get("notes"):
            slide.notes_slide.notes_text_frame.text = item["notes"]


def _template_path() -> Optional[str]:
    path = os.environ.get(TEMPLATE_ENV, "").strip()
    if path and os.path.isfile(path):
        return path
    if path:
        logger.warning(f"{TEMPLATE_ENV}={path} is not a file; using the built-in look")
    return None


def presentation_pptx(data: dict) -> bytes:
    """The .pptx file of a Studio presentation (data as stored in the note)."""
    template = _template_path()
    if template:
        deck = Presentation(template)
        _template_slides(deck, data)
    else:
        deck = Presentation()
        deck.slide_width = WIDTH
        deck.slide_height = HEIGHT
        _title_slide(deck, data.get("title", ""), data.get("subtitle", ""))
        for number, item in enumerate(data["slides"], start=2):
            slide = _draw_slide(deck, item, number, data.get("title", ""))
            if item.get("notes"):
                slide.notes_slide.notes_text_frame.text = item["notes"]
    buffer = io.BytesIO()
    deck.save(buffer)
    return buffer.getvalue()
