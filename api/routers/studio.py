"""Studio: outputs generated from the notebook sources (like NotebookLM Studio).

Author: Hynek Cihlář (Bc. Hynek Cihlář)

Every output is saved as an AI note of the notebook, so sharing, access rules
and backups work without schema changes. The note keeps a readable Markdown
version (for reading, export and chat context) and, in a fenced block, the data
for the viewer together with how the output was made (``meta``: template,
focus, language, sources…):

    <!-- open-notebook-studio:flashcards sources=3 -->
    ...readable Markdown...
    ```json open-notebook-studio
    {...}
    ```

- POST /notebooks/{notebook_id}/studio                      generate an output
- POST /notebooks/{notebook_id}/studio/report-suggestions   report templates suited to the sources
- POST /notebooks/{notebook_id}/studio/estimate             how long a generation will take
- GET  /notes/{note_id}/export?format=docx|md               download a note
"""

import io
import json
import os
import re
import time
from typing import Any, List, Literal, Optional
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response
from langchain_core.messages import HumanMessage, SystemMessage
from loguru import logger
from pydantic import BaseModel, Field

from api.models import NoteResponse
from api.routers.notes import _generate_title, _set_progress, _sources_text
from api.studio_pptx import presentation_pptx
from open_notebook.ai.provision import provision_langchain_model
from open_notebook.domain.notebook import Note, Notebook
from open_notebook.exceptions import InvalidInputError, NotFoundError, OpenNotebookError
from open_notebook.utils.error_classifier import classify_error
from open_notebook.utils.text_utils import clean_thinking_content, extract_text_content

router = APIRouter()

StudioKind = Literal[
    "summary_brief",
    "summary_detailed",
    "report",
    "flashcards",
    "quiz",
    "mindmap",
    "presentation",
    "infographic",
]

STUDIO_MARK = "open-notebook-studio"
# Studio outputs give an overview, so they read less source text than a
# generated note: a long input is what makes the model slow (it reads it all)
STUDIO_MAX_CHARS_ENV = "OPEN_NOTEBOOK_STUDIO_MAX_CHARS"
DEFAULT_STUDIO_MAX_CHARS = 150_000
# Measured on one DGX Spark with Qwen3.8-27B: about 2,500 characters of source
# text per second including the answer, plus the answer itself
ESTIMATE_CHARS_PER_SECOND = 2500
ESTIMATE_ANSWER_SECONDS = 25
# The sources go first and unchanged, the task after them: the model server can
# then reuse the already read sources (prefix cache) for the next output
SOURCES_INTRO = (
    "Below are the sources of a notebook. Each source starts with a '# title' "
    "heading; sources are separated by '---' and '[…]' marks left-out text. "
    "The task follows after the sources.\n\n"
)
MAX_MINDMAP_DEPTH = 5
MAX_MINDMAP_CHILDREN = 10
MAX_QUIZ_OPTIONS = 6
SUGGESTIONS_TTL_SECONDS = 3600
MAX_SUGGESTIONS = 4

# Languages of the app (frontend/src/lib/locales); the output can be in any of them
LANGUAGES = {
    "bn-IN": "Bengali",
    "ca-ES": "Catalan",
    "cs-CZ": "Czech",
    "de-DE": "German",
    "en-US": "English",
    "es-ES": "Spanish",
    "fr-FR": "French",
    "it-IT": "Italian",
    "ja-JP": "Japanese",
    "pl-PL": "Polish",
    "pt-BR": "Brazilian Portuguese",
    "ru-RU": "Russian",
    "tr-TR": "Turkish",
    "zh-CN": "Simplified Chinese",
    "zh-TW": "Traditional Chinese",
}

DIFFICULTY = {
    "easy": "easy (basic facts and definitions)",
    "medium": "medium difficulty (facts, relations and their meaning)",
    "hard": "hard (details, comparisons, causes and consequences)",
}

TITLE_LINE = "Start with the title of the document as a '# ' heading on the first line."

# Report templates: name of the template -> task. "custom" and "suggested" take
# the instructions from the request.
REPORT_TEMPLATES: dict[str, str] = {
    "summary_brief": (
        "Write a brief summary of the sources: one short paragraph of 4 to 6 "
        "sentences, then 3 to 5 bullet points with the key takeaways. " + TITLE_LINE
    ),
    "summary_detailed": (
        "Write a detailed summary of the sources in Markdown: an overview "
        "paragraph, then a section (## heading) for each main topic with its "
        "key points, figures and conclusions, and a final section with open "
        "questions or contradictions between the sources. " + TITLE_LINE
    ),
    "briefing": (
        "Write a briefing document for a busy reader: an executive summary "
        "(one paragraph), then sections (## headings) with the main themes, the "
        "most important facts and figures, short quotes where they matter, and "
        "the conclusions and recommended next steps. " + TITLE_LINE
    ),
    "study_guide": (
        "Write a study guide: a section with 10 short-answer questions, a "
        "section with the answer key (2-3 sentences each), a section with 5 "
        "essay questions without answers, and a glossary of the key terms with "
        "short definitions. Use ## headings for the sections. " + TITLE_LINE
    ),
    "blog": (
        "Write an engaging blog post based on the sources for a general "
        "audience: a catchy title, a short introduction, 3 to 5 sections with "
        "## headings and a conclusion. Keep the facts accurate. " + TITLE_LINE
    ),
}
REPORT_TITLES = {
    "summary_brief": "Brief summary",
    "summary_detailed": "Detailed summary",
    "briefing": "Briefing document",
    "study_guide": "Study guide",
    "blog": "Blog post",
    "custom": "Report",
    "suggested": "Report",
}

PROMPTS: dict[str, str] = {
    "flashcards": (
        "Create {count} study flashcards of {difficulty} from the sources. Reply "
        'with a JSON object only: {{"title": "...", "cards": [{{"front": "...", '
        '"back": "..."}}]}}. front: a short question or term; back: a precise '
        "answer of at most 3 sentences. Cover the most important facts, terms and "
        "relations, do not repeat cards."
    ),
    "quiz": (
        "Create a multiple-choice quiz of {count} questions of {difficulty} from "
        'the sources. Reply with a JSON object only: {{"title": "...", '
        '"questions": [{{"question": "...", "options": ["...", "...", "...", '
        '"..."], "answer": 0, "hint": "...", "explanation": "..."}}]}}. Every '
        "question has exactly 4 options and one correct answer; answer is the "
        "0-based index of the correct option; vary its position. The wrong "
        "options must be plausible. hint helps without giving the answer away; "
        "explanation says in 1-2 sentences why the answer is right."
    ),
    "mindmap": (
        "Create a mind map of the sources. Reply with a JSON object only: "
        '{{"title": "...", "root": {{"label": "...", "children": [{{"label": '
        '"...", "children": [...]}}]}}}}. The root is the main topic, 3 to 7 '
        "main branches, each with 2 to 6 sub-topics, at most 4 levels deep. "
        "Labels are short (at most 8 words)."
    ),
}

FALLBACK_TITLES = {
    "flashcards": "Flashcards",
    "quiz": "Quiz",
    "mindmap": "Mind map",
    "presentation": "Presentation",
    "infographic": "Infographic",
}

SLIDE_TYPES = ("section", "bullets", "two_columns", "stats", "quote")
SLIDE_SCHEMA = (
    '{{"title": "...", "subtitle": "...", "slides": [{{"type": "bullets", '
    '"title": "...", "bullets": ["..."], "notes": "..."}}]}}. Slide types: '
    '"section" (only a title, opens a part), "bullets" (title, bullets), '
    '"two_columns" (title, left_title, left: [...], right_title, right: [...]; '
    'for comparisons), "stats" (title, stats: [{{"value": "...", "label": '
    '"..."}}], 2 to 4 key figures from the sources), "quote" (title, quote, '
    "source; a short exact quote from the sources). Every slide may have "
    "notes. Do not add a title slide; it is made from title and subtitle."
)
DECK_FORMATS = {
    "detailed": (
        "a detailed presentation that can be read on its own: 3 to 6 bullets "
        "per slide written as complete sentences; notes are optional"
    ),
    "presenter": (
        "slides for a presenter: 3 to 5 short bullets per slide (at most 8 "
        "words each); notes are required and say in 3 to 6 sentences what "
        "the presenter tells the audience"
    ),
}
DECK_LENGTHS = {"short": "6 to 8", "default": "10 to 14"}

INFOGRAPHIC_ICONS = (
    "alert",
    "brain",
    "chart",
    "check",
    "clock",
    "cloud",
    "database",
    "document",
    "factory",
    "gear",
    "lightbulb",
    "lock",
    "money",
    "network",
    "rocket",
    "scale",
    "server",
    "shield",
    "target",
    "users",
)
INFOGRAPHIC_DETAIL = {
    "brief": ("3", "one sentence", "no points"),
    "standard": ("4 to 6", "1 to 2 sentences", "up to 3 short points"),
    "detailed": ("6 to 8", "2 to 3 sentences", "up to 4 short points"),
}

SUGGESTIONS_PROMPT = (
    "Suggest {count} report formats that would suit these particular sources "
    "(for example a technical study, a risk analysis, a comparison, a timeline), "
    "not generic summaries. Reply with a JSON object only: "
    '{{"suggestions": [{{"title": "...", "description": "...", '
    '"instructions": "..."}}]}}. title: 2 to 4 words; description: one sentence '
    "saying what the reader gets; instructions: 3 to 5 sentences telling a writer "
    "how to write the report from the sources (structure, focus, tone). {language}"
)

# Report suggestions per notebook and source selection, kept for an hour
_suggestions: dict[tuple, tuple[float, list[dict]]] = {}


def language_rule(language: Optional[str]) -> str:
    """Output language: the chosen one, otherwise the language of the sources."""
    if language and language in LANGUAGES:
        return (
            f"Write in {LANGUAGES[language]}, even if the sources are in another "
            "language. Use only facts from the sources."
        )
    return (
        "Write in the language most of the sources are written in. Use only "
        "facts from the sources."
    )


class OutlineSlide(BaseModel):
    title: str = Field(..., max_length=200)
    points: List[str] = Field(default_factory=list, max_length=12)


class StudioRequest(BaseModel):
    kind: StudioKind
    source_ids: Optional[List[str]] = Field(
        None, description="Sources to use; empty or missing = all sources"
    )
    focus: Optional[str] = Field(
        None, max_length=1000, description="Optional focus or instruction"
    )
    count: int = Field(15, ge=3, le=40, description="Number of cards or questions")
    difficulty: Literal["easy", "medium", "hard"] = "medium"
    template: Optional[str] = Field(
        None,
        pattern=r"^[a-z_]{1,32}$",
        description="Report template: summary_brief, summary_detailed, briefing, "
        "study_guide, blog, custom or suggested",
    )
    template_title: Optional[str] = Field(None, max_length=120)
    instructions: Optional[str] = Field(
        None, max_length=2000, description="Report instructions (custom, suggested)"
    )
    language: Optional[str] = Field(
        None, max_length=10, description="Output language (app language code)"
    )
    deck_format: Literal["detailed", "presenter"] = "detailed"
    length: Literal["short", "default"] = "default"
    outline: Optional[List[OutlineSlide]] = Field(
        None, max_length=30, description="Reviewed outline the deck follows"
    )
    orientation: Literal["landscape", "portrait", "square"] = "landscape"
    visual_style: Literal["auto", "clean", "bold", "dark", "pastel"] = "auto"
    detail: Literal["brief", "standard", "detailed"] = "standard"
    progress_id: Optional[str] = Field(
        None,
        pattern=r"^[A-Za-z0-9-]{8,64}$",
        description="Follow the progress at GET /notes/generate/progress/{progress_id}",
    )


class SourcesRequest(BaseModel):
    source_ids: Optional[List[str]] = None
    language: Optional[str] = Field(None, max_length=10)


class OutlineRequest(SourcesRequest):
    deck_format: Literal["detailed", "presenter"] = "detailed"
    length: Literal["short", "default"] = "default"
    focus: Optional[str] = Field(None, max_length=1000)
    description: Optional[str] = Field(None, max_length=2000)


class OutlineResponse(BaseModel):
    title: str
    slides: List[OutlineSlide]


class ReportSuggestion(BaseModel):
    title: str
    description: str
    instructions: str


class ReportSuggestionsResponse(BaseModel):
    suggestions: List[ReportSuggestion]


class StudioEstimate(BaseModel):
    source_count: int
    source_chars: int
    input_chars: int
    seconds: int


def _json_object(text: str) -> dict:
    """The JSON object from the model's reply (tolerates code fences and prose)."""
    match = re.search(r"\{.*\}", text or "", re.DOTALL)
    if not match:
        raise ValueError("no JSON object in the reply")
    data = json.loads(match.group(0))
    if not isinstance(data, dict):
        raise ValueError("reply is not a JSON object")
    return data


def _clean(value: Any, limit: int) -> str:
    return " ".join(str(value or "").split())[:limit]


def parse_flashcards(text: str) -> dict:
    data = _json_object(text)
    cards = []
    for card in data.get("cards") or []:
        if not isinstance(card, dict):
            continue
        front = _clean(card.get("front"), 300)
        back = " ".join(str(card.get("back") or "").split())[:1200]
        if front and back:
            cards.append({"front": front, "back": back})
    if not cards:
        raise ValueError("no flashcards")
    return {"title": _clean(data.get("title"), 120), "cards": cards}


def _answer_index(value: Any, options: int) -> Optional[int]:
    """0-based index of the right option; tolerates 1-based numbers and letters."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if 0 <= value < options else None
    text = str(value or "").strip()
    if len(text) == 1 and text.isalpha():
        index = ord(text.upper()) - ord("A")
        return index if 0 <= index < options else None
    if text.isdigit():
        index = int(text)
        return index if 0 <= index < options else None
    return None


def parse_quiz(text: str) -> dict:
    data = _json_object(text)
    questions = []
    for item in data.get("questions") or []:
        if not isinstance(item, dict):
            continue
        question = _clean(item.get("question"), 500)
        options = [
            _clean(option, 300)
            for option in (item.get("options") or [])[:MAX_QUIZ_OPTIONS]
            if _clean(option, 300)
        ]
        answer = _answer_index(item.get("answer"), len(options))
        if not question or len(options) < 2 or answer is None:
            continue
        questions.append(
            {
                "question": question,
                "options": options,
                "answer": answer,
                "hint": _clean(item.get("hint"), 500),
                "explanation": _clean(item.get("explanation"), 1000),
            }
        )
    if not questions:
        raise ValueError("no quiz questions")
    return {"title": _clean(data.get("title"), 120), "questions": questions}


def _mindmap_node(node: Any, depth: int) -> Optional[dict]:
    if not isinstance(node, dict):
        return None
    label = _clean(node.get("label"), 120)
    if not label:
        return None
    children: list[dict] = []
    if depth < MAX_MINDMAP_DEPTH:
        for child in (node.get("children") or [])[:MAX_MINDMAP_CHILDREN]:
            cleaned = _mindmap_node(child, depth + 1)
            if cleaned:
                children.append(cleaned)
    return {"label": label, "children": children}


def parse_mindmap(text: str) -> dict:
    data = _json_object(text)
    root = _mindmap_node(data.get("root"), 1)
    if not root or not root["children"]:
        raise ValueError("empty mind map")
    return {"title": _clean(data.get("title"), 120) or root["label"], "root": root}


def parse_report(text: str) -> tuple[str, str]:
    """Title (the first '# ' heading, if any) and the report body."""
    body = (text or "").strip()
    if not body:
        raise ValueError("empty report")
    match = re.match(r"#\s+(.+?)\s*(?:\n|$)", body)
    if not match:
        return "", body
    rest = body[match.end() :].strip()
    if not rest:
        raise ValueError("report has only a title")
    return _clean(match.group(1).strip("*_ "), 120), rest


def parse_suggestions(text: str) -> list[dict]:
    data = _json_object(text)
    suggestions = []
    for item in data.get("suggestions") or []:
        if not isinstance(item, dict):
            continue
        title = _clean(item.get("title"), 60)
        instructions = " ".join(str(item.get("instructions") or "").split())[:2000]
        if title and instructions:
            suggestions.append(
                {
                    "title": title,
                    "description": _clean(item.get("description"), 300),
                    "instructions": instructions,
                }
            )
    if not suggestions:
        raise ValueError("no suggestions")
    return suggestions[:MAX_SUGGESTIONS]


def _strings(values: Any, limit: int, count: int) -> list[str]:
    if not isinstance(values, list):
        return []
    cleaned = [" ".join(str(v or "").split())[:limit] for v in values[:count]]
    return [v for v in cleaned if v]


def _slide(item: Any) -> Optional[dict]:
    if not isinstance(item, dict):
        return None
    kind = item.get("type") if item.get("type") in SLIDE_TYPES else "bullets"
    slide: dict = {"type": kind, "title": _clean(item.get("title"), 160)}
    notes = " ".join(str(item.get("notes") or "").split())[:2000]
    if notes:
        slide["notes"] = notes
    if kind == "section":
        return slide if slide["title"] else None
    if kind == "two_columns":
        slide["left_title"] = _clean(item.get("left_title"), 80)
        slide["right_title"] = _clean(item.get("right_title"), 80)
        slide["left"] = _strings(item.get("left"), 300, 6)
        slide["right"] = _strings(item.get("right"), 300, 6)
        ok = slide["left"] and slide["right"]
    elif kind == "stats":
        stats = []
        for stat in (item.get("stats") or [])[:4]:
            if isinstance(stat, dict) and _clean(stat.get("value"), 30):
                stats.append(
                    {
                        "value": _clean(stat.get("value"), 30),
                        "label": _clean(stat.get("label"), 120),
                    }
                )
        slide["stats"] = stats
        ok = bool(stats)
    elif kind == "quote":
        slide["quote"] = _clean(item.get("quote"), 400)
        slide["source"] = _clean(item.get("source"), 160)
        ok = bool(slide["quote"])
    else:
        slide["bullets"] = _strings(item.get("bullets"), 400, 8)
        ok = bool(slide["bullets"])
    if not ok:
        # A slide the model left half-empty: keep its bullets if it has any
        bullets = _strings(item.get("bullets"), 400, 8)
        if not bullets:
            return None
        slide = {"type": "bullets", "title": slide["title"], "bullets": bullets}
        if notes:
            slide["notes"] = notes
    return slide


def parse_presentation(text: str) -> dict:
    data = _json_object(text)
    slides = [s for s in (_slide(i) for i in (data.get("slides") or [])[:30]) if s]
    if sum(1 for s in slides if s["type"] != "section") < 2:
        raise ValueError("too few slides")
    return {
        "title": _clean(data.get("title"), 160),
        "subtitle": _clean(data.get("subtitle"), 240),
        "slides": slides,
    }


def parse_outline(text: str) -> dict:
    data = _json_object(text)
    slides = []
    for item in (data.get("slides") or [])[:30]:
        if isinstance(item, dict) and _clean(item.get("title"), 200):
            slides.append(
                {
                    "title": _clean(item.get("title"), 200),
                    "points": _strings(item.get("points"), 300, 12),
                }
            )
    if len(slides) < 2:
        raise ValueError("too few slides in the outline")
    return {"title": _clean(data.get("title"), 160), "slides": slides}


def parse_infographic(text: str) -> dict:
    data = _json_object(text)
    sections = []
    for item in (data.get("sections") or [])[:8]:
        if not isinstance(item, dict) or not _clean(item.get("heading"), 80):
            continue
        icon = str(item.get("icon") or "")
        sections.append(
            {
                "heading": _clean(item.get("heading"), 80),
                "icon": icon if icon in INFOGRAPHIC_ICONS else "lightbulb",
                "text": _clean(item.get("text"), 400),
                "points": _strings(item.get("points"), 120, 4),
            }
        )
    if not sections:
        raise ValueError("no infographic sections")
    stats = []
    for stat in (data.get("stats") or [])[:4]:
        if isinstance(stat, dict) and _clean(stat.get("value"), 20):
            stats.append(
                {
                    "value": _clean(stat.get("value"), 20),
                    "label": _clean(stat.get("label"), 80),
                }
            )
    return {
        "title": _clean(data.get("title"), 120),
        "subtitle": _clean(data.get("subtitle"), 200),
        "stats": stats,
        "sections": sections,
        "takeaway": _clean(data.get("takeaway"), 240),
    }


def presentation_markdown(data: dict) -> str:
    parts = []
    if data.get("subtitle"):
        parts.append(f"*{data['subtitle']}*")
    for number, slide in enumerate(data["slides"], start=1):
        lines = [f"## {number}. {slide['title']}"]
        if slide["type"] == "two_columns":
            for side in ("left", "right"):
                lines.append(f"**{slide.get(f'{side}_title', '')}**")
                lines += [f"- {item}" for item in slide.get(side, [])]
        elif slide["type"] == "stats":
            lines += [f"- **{s['value']}** {s['label']}" for s in slide["stats"]]
        elif slide["type"] == "quote":
            lines.append(f"> {slide['quote']}")
            if slide.get("source"):
                lines.append(f"> — {slide['source']}")
        elif slide["type"] == "bullets":
            lines += [f"- {item}" for item in slide["bullets"]]
        if slide.get("notes"):
            lines += ["", f"*{slide['notes']}*"]
        parts.append("\n".join(lines))
    return "\n\n".join(parts)


def infographic_markdown(data: dict) -> str:
    lines = [f"*{data['subtitle']}*"] if data.get("subtitle") else []
    if data.get("stats"):
        lines.append("")
        lines += [f"- **{s['value']}** {s['label']}" for s in data["stats"]]
    for section in data["sections"]:
        lines += ["", f"## {section['heading']}", section["text"]]
        lines += [f"- {point}" for point in section["points"]]
    if data.get("takeaway"):
        lines += ["", f"**{data['takeaway']}**"]
    return "\n".join(lines).strip()


def _deck_task(request: StudioRequest) -> str:
    task = (
        (
            f"Create {DECK_FORMATS[request.deck_format]}, with "
            f"{DECK_LENGTHS[request.length]} slides, from the sources. Vary the slide "
            "types where the content fits (comparisons, key figures, a quote, "
            "sections for longer decks). Reply with a JSON object only: " + SLIDE_SCHEMA
        )
        .replace("{{", "{")
        .replace("}}", "}")
    )
    if request.instructions and request.instructions.strip():
        task += f" The presentation should be: {request.instructions.strip()}"
    if request.outline:
        lines = []
        for number, slide in enumerate(request.outline, start=1):
            points = "; ".join(p.strip() for p in slide.points if p.strip())
            lines.append(
                f"{number}. {slide.title.strip()}" + (f" ({points})" if points else "")
            )
        task += (
            " Follow this reviewed outline exactly: one slide per item, in this "
            "order, with these titles:\n" + "\n".join(lines)
        )
    return task


def _infographic_task(request: StudioRequest) -> str:
    sections, text, points = INFOGRAPHIC_DETAIL[request.detail]
    task = (
        "Write the content of an infographic about the sources. Reply with a "
        'JSON object only: {"title": "...", "subtitle": "...", "stats": '
        '[{"value": "...", "label": "..."}], "sections": [{"heading": "...", '
        '"icon": "...", "text": "...", "points": ["..."]}], "takeaway": "..."}. '
        f"{sections} sections, each with a short heading (at most 5 words), "
        f"text of {text} and {points}; 0 to 4 stats with key figures that are "
        "in the sources (value at most 8 characters, never invent numbers); "
        "takeaway is the one sentence to remember. icon is one of: "
        + ", ".join(INFOGRAPHIC_ICONS)
        + "."
    )
    if request.instructions and request.instructions.strip():
        task += f" The infographic should be: {request.instructions.strip()}"
    return task


def flashcards_markdown(data: dict) -> str:
    return "\n".join(f"- **{c['front']}** — {c['back']}" for c in data["cards"])


def quiz_markdown(data: dict) -> str:
    parts = []
    for number, q in enumerate(data["questions"], start=1):
        lines = [f"**{number}. {q['question']}**", ""]
        for index, option in enumerate(q["options"]):
            mark = " ✓" if index == q["answer"] else ""
            lines.append(f"- {chr(ord('A') + index)}) {option}{mark}")
        if q.get("explanation"):
            lines += ["", f"*{q['explanation']}*"]
        parts.append("\n".join(lines))
    return "\n\n".join(parts)


def mindmap_markdown(node: dict, depth: int = 0) -> str:
    lines = [f"{'  ' * depth}- {node['label']}"]
    for child in node["children"]:
        lines.append(mindmap_markdown(child, depth + 1))
    return "\n".join(lines)


def _studio_max_chars() -> int:
    raw = os.environ.get(STUDIO_MAX_CHARS_ENV, "").strip()
    try:
        value = int(raw) if raw else DEFAULT_STUDIO_MAX_CHARS
    except ValueError:
        return DEFAULT_STUDIO_MAX_CHARS
    return value if value > 0 else DEFAULT_STUDIO_MAX_CHARS


async def _ask_model(sources_text: str, task: str) -> str:
    """Sources first (same text for every output = reusable prefix), task last."""
    messages = [
        SystemMessage(content=SOURCES_INTRO + sources_text),
        HumanMessage(content=task),
    ]
    model = await provision_langchain_model(
        str(messages), None, "transformation", max_tokens=8000
    )
    try:
        response = await model.ainvoke(messages)
    except Exception as e:
        exc_class, message = classify_error(e)
        raise exc_class(message) from e
    return clean_thinking_content(extract_text_content(response.content)).strip()


def studio_marker(kind: str, source_count: Optional[int] = None) -> str:
    """First line of a Studio note: its kind and how many sources it used."""
    count = f" sources={source_count}" if source_count else ""
    return f"<!-- {STUDIO_MARK}:{kind}{count} -->"


def studio_content(
    kind: str, readable: str, data: dict, source_count: Optional[int] = None
) -> str:
    """Note content: marker, readable Markdown and the data for the viewer."""
    payload = json.dumps(data, ensure_ascii=False)
    return (
        f"{studio_marker(kind, source_count)}\n\n{readable}\n\n"
        f"```json {STUDIO_MARK}\n{payload}\n```\n"
    )


async def _selected_sources(
    notebook: Notebook, source_ids: Optional[List[str]]
) -> list[dict]:
    """Id and title of the sources an output is made from (all when none given)."""
    sources = await notebook.get_sources()
    listed = [{"id": str(s.id), "title": s.title or ""} for s in sources]
    if not source_ids:
        return listed
    wanted = list(dict.fromkeys(source_ids))
    by_id = {s["id"]: s for s in listed}
    return [by_id.get(sid, {"id": sid, "title": ""}) for sid in wanted]


def _report_task(request: StudioRequest, template: str) -> str:
    if template in REPORT_TEMPLATES:
        return REPORT_TEMPLATES[template]
    instructions = (request.instructions or "").strip()
    if not instructions:
        raise InvalidInputError("Describe the report you want")
    return f"Write a report following these instructions: {instructions} {TITLE_LINE}"


@router.post("/notebooks/{notebook_id}/studio", response_model=NoteResponse)
async def generate_studio_output(notebook_id: str, request: StudioRequest):
    """Generate a Studio output from the notebook sources and save it as a note."""
    progress_id = request.progress_id
    _set_progress(progress_id, "sources")
    # The two summaries are report templates (older clients send them as kinds)
    kind = request.kind
    template = request.template or ""
    if kind in ("summary_brief", "summary_detailed"):
        kind, template = "report", kind
    if (
        kind == "report"
        and template not in REPORT_TEMPLATES
        and template
        not in (
            "custom",
            "suggested",
        )
    ):
        template = "summary_brief"
    try:
        notebook = await Notebook.get(notebook_id)
        focus = (request.focus or "").strip()
        if kind == "report":
            task = _report_task(request, template)
        elif kind == "presentation":
            task = _deck_task(request)
        elif kind == "infographic":
            task = _infographic_task(request)
        else:
            task = PROMPTS[kind].format(
                count=request.count, difficulty=DIFFICULTY[request.difficulty]
            )
        input_text = await _sources_text(
            notebook,
            request.source_ids,
            focus or None,
            progress_id,
            limit=_studio_max_chars(),
        )
        sources = await _selected_sources(notebook, request.source_ids)
        task += " " + language_rule(request.language)
        if focus:
            task += f"\n\nFocus on: {focus}"
        meta = {
            "template": template or None,
            "template_title": (request.template_title or "").strip() or None,
            "instructions": (request.instructions or "").strip() or None,
            "focus": focus or None,
            "language": request.language or None,
            "difficulty": request.difficulty
            if kind in ("flashcards", "quiz")
            else None,
            "count": request.count if kind in ("flashcards", "quiz") else None,
            "deck_format": request.deck_format if kind == "presentation" else None,
            "length": request.length if kind == "presentation" else None,
            "outline_reviewed": bool(request.outline)
            if kind == "presentation"
            else None,
            "orientation": request.orientation if kind == "infographic" else None,
            "visual_style": request.visual_style if kind == "infographic" else None,
            "detail": request.detail if kind == "infographic" else None,
            "sources": sources,
        }
        _set_progress(progress_id, "writing", input_chars=len(input_text))

        output = await _ask_model(input_text, task)

        _set_progress(progress_id, "title")
        try:
            if kind == "flashcards":
                data = parse_flashcards(output)
                readable = flashcards_markdown(data)
                title = data["title"]
            elif kind == "quiz":
                data = parse_quiz(output)
                readable = quiz_markdown(data)
                title = data["title"]
            elif kind == "mindmap":
                data = parse_mindmap(output)
                readable = mindmap_markdown(data["root"])
                title = data["title"]
            elif kind == "presentation":
                data = parse_presentation(output)
                readable = presentation_markdown(data)
                title = data["title"]
            elif kind == "infographic":
                data = parse_infographic(output)
                readable = infographic_markdown(data)
                title = data["title"]
            else:
                title, readable = parse_report(output)
                if not title:
                    title = await _generate_title(readable, REPORT_TITLES[template])
                data = {"title": title}
        except (ValueError, json.JSONDecodeError) as e:
            logger.warning(f"Studio {kind}: unusable model reply ({e})")
            raise HTTPException(
                status_code=502, detail="The model did not return a usable result"
            )
        data["meta"] = meta
        content = studio_content(kind, readable, data, len(sources))

        _set_progress(progress_id, "saving")
        note = Note(
            title=title or REPORT_TITLES.get(template) or FALLBACK_TITLES[kind],
            content=content,
            note_type="ai",
        )
        command_id = await note.save()
        await note.add_to_notebook(notebook_id)
        _set_progress(progress_id, "done")
        return NoteResponse(
            id=note.id or "",
            title=note.title,
            content=note.content,
            note_type=note.note_type,
            created=str(note.created),
            updated=str(note.updated),
            command_id=str(command_id) if command_id else None,
            studio_kind=kind,
            studio_sources=len(sources),
        )
    except HTTPException:
        _set_progress(progress_id, "error")
        raise
    except NotFoundError:
        _set_progress(progress_id, "error")
        raise HTTPException(status_code=404, detail="Notebook not found")
    except InvalidInputError as e:
        _set_progress(progress_id, "error")
        raise HTTPException(status_code=400, detail=str(e))
    except OpenNotebookError:
        _set_progress(progress_id, "error")
        raise
    except Exception as e:
        _set_progress(progress_id, "error")
        logger.error(f"Error generating studio output: {type(e).__name__}: {e}")
        raise HTTPException(status_code=500, detail="Error generating studio output")


@router.post("/notebooks/{notebook_id}/studio/outline", response_model=OutlineResponse)
async def presentation_outline(notebook_id: str, request: OutlineRequest):
    """Outline of a presentation to review and edit before the slides are made."""
    try:
        notebook = await Notebook.get(notebook_id)
        focus = (request.focus or "").strip()
        input_text = await _sources_text(
            notebook, request.source_ids, focus or None, None, limit=_studio_max_chars()
        )
        task = (
            f"Plan {DECK_FORMATS[request.deck_format]}, with "
            f"{DECK_LENGTHS[request.length]} slides, from the sources. Reply with "
            'a JSON object only: {"title": "...", "slides": [{"title": "...", '
            '"points": ["..."]}]}. points: 2 to 4 short notes on what the slide '
            "covers. " + language_rule(request.language)
        )
        if request.description and request.description.strip():
            task += f" The presentation should be: {request.description.strip()}"
        if focus:
            task += f"\n\nFocus on: {focus}"
        outline = parse_outline(await _ask_model(input_text, task))
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Notebook not found")
    except InvalidInputError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except (ValueError, json.JSONDecodeError) as e:
        logger.warning(f"Presentation outline: unusable model reply ({e})")
        raise HTTPException(
            status_code=502, detail="The model did not return a usable result"
        )
    except OpenNotebookError:
        raise
    except Exception as e:
        logger.error(f"Error planning a presentation: {type(e).__name__}: {e}")
        raise HTTPException(status_code=500, detail="Error planning a presentation")
    return OutlineResponse(
        title=outline["title"],
        slides=[OutlineSlide(**slide) for slide in outline["slides"]],
    )


@router.post(
    "/notebooks/{notebook_id}/studio/report-suggestions",
    response_model=ReportSuggestionsResponse,
)
async def suggest_report_templates(notebook_id: str, request: SourcesRequest):
    """Report formats suited to the sources (kept for an hour per selection)."""
    key = (
        notebook_id,
        tuple(sorted(request.source_ids or [])),
        request.language or "",
    )
    cached = _suggestions.get(key)
    if cached and time.monotonic() - cached[0] < SUGGESTIONS_TTL_SECONDS:
        return ReportSuggestionsResponse(
            suggestions=[ReportSuggestion(**s) for s in cached[1]]
        )
    try:
        notebook = await Notebook.get(notebook_id)
        # Same source text as the outputs: the model server reuses it
        input_text = await _sources_text(
            notebook, request.source_ids, None, None, limit=_studio_max_chars()
        )
        language = (
            f"Write the titles and descriptions in {LANGUAGES[request.language]}."
            if request.language in LANGUAGES
            else "Write in the language most of the sources are written in."
        )
        output = await _ask_model(
            input_text,
            SUGGESTIONS_PROMPT.format(count=MAX_SUGGESTIONS, language=language),
        )
        suggestions = parse_suggestions(output)
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Notebook not found")
    except InvalidInputError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except (ValueError, json.JSONDecodeError) as e:
        logger.warning(f"Report suggestions: unusable model reply ({e})")
        raise HTTPException(
            status_code=502, detail="The model did not return a usable result"
        )
    except OpenNotebookError:
        raise
    except Exception as e:
        logger.error(f"Error suggesting report templates: {type(e).__name__}: {e}")
        raise HTTPException(status_code=500, detail="Error suggesting report templates")
    _suggestions[key] = (time.monotonic(), suggestions)
    return ReportSuggestionsResponse(
        suggestions=[ReportSuggestion(**s) for s in suggestions]
    )


async def _source_lengths(notebook_id: str) -> dict[str, int]:
    from open_notebook.database.repository import ensure_record_id, repo_query

    rows = await repo_query(
        "SELECT in AS id, string::len(in.full_text ?? '') AS chars "
        "FROM reference WHERE out = $notebook",
        {"notebook": ensure_record_id(notebook_id)},
    )
    return {str(row["id"]): int(row.get("chars") or 0) for row in rows or []}


@router.post("/notebooks/{notebook_id}/studio/estimate", response_model=StudioEstimate)
async def estimate_studio_output(notebook_id: str, request: SourcesRequest):
    """How much text an output reads and roughly how long it takes."""
    try:
        lengths = await _source_lengths(notebook_id)
    except Exception as e:
        logger.error(f"Error estimating studio output: {type(e).__name__}: {e}")
        raise HTTPException(status_code=500, detail="Error estimating studio output")
    if request.source_ids:
        chosen = [lengths.get(sid, 0) for sid in dict.fromkeys(request.source_ids)]
    else:
        chosen = list(lengths.values())
    source_chars = sum(chosen)
    input_chars = min(source_chars, _studio_max_chars())
    seconds = round(input_chars / ESTIMATE_CHARS_PER_SECOND) + ESTIMATE_ANSWER_SECONDS
    return StudioEstimate(
        source_count=len(chosen),
        source_chars=source_chars,
        input_chars=input_chars,
        seconds=seconds,
    )


STUDIO_BLOCK = re.compile(r"```json " + STUDIO_MARK + r"\n.*?\n```\s*$", re.DOTALL)
STUDIO_HEAD = re.compile(r"^<!--\s*" + STUDIO_MARK + r":[^>]*-->\s*")


def _studio_data(content: str) -> Optional[dict]:
    """The data block of a Studio note."""
    match = re.search(
        r"```json " + STUDIO_MARK + r"\n(.*?)\n```\s*$", content, re.DOTALL
    )
    if not match:
        return None
    try:
        data = json.loads(match.group(1))
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def readable_markdown(content: str) -> str:
    """Note content without the Studio marker and data block."""
    return STUDIO_BLOCK.sub("", STUDIO_HEAD.sub("", content or "")).strip()


_INLINE = re.compile(r"(\*\*[^*]+\*\*|\*[^*\s][^*]*\*|`[^`]+`)")


def _add_runs(paragraph: Any, text: str) -> None:
    for part in _INLINE.split(text):
        if not part:
            continue
        if part.startswith("**") and part.endswith("**") and len(part) > 4:
            paragraph.add_run(part[2:-2]).bold = True
        elif part.startswith("`") and part.endswith("`") and len(part) > 2:
            paragraph.add_run(part[1:-1]).font.name = "Courier New"
        elif part.startswith("*") and part.endswith("*") and len(part) > 2:
            paragraph.add_run(part[1:-1]).italic = True
        else:
            paragraph.add_run(part)


def markdown_to_docx(title: str, markdown: str) -> bytes:
    """A Word document from simple Markdown (headings, lists, emphasis)."""
    from docx import Document

    document = Document()
    if title:
        document.add_heading(title, level=0)
    for raw in markdown.splitlines():
        line = raw.rstrip()
        if not line.strip():
            continue
        heading = re.match(r"^(#{1,6})\s+(.*)$", line)
        bullet = re.match(r"^(\s*)[-*+]\s+(.*)$", line)
        numbered = re.match(r"^(\s*)\d+[.)]\s+(.*)$", line)
        if heading:
            document.add_heading(
                heading.group(2).strip("* "), level=min(len(heading.group(1)), 4)
            )
        elif bullet or numbered:
            match = bullet or numbered
            assert match is not None
            level = min(len(match.group(1).replace("\t", "  ")) // 2, 2)
            style = "List Bullet" if bullet else "List Number"
            if level:
                style += f" {level + 1}"
            _add_runs(document.add_paragraph(style=style), match.group(2))
        else:
            _add_runs(document.add_paragraph(), line.strip())
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def _file_name(title: str, extension: str) -> str:
    name = re.sub(r"[\\/:*?\"<>|\r\n]+", " ", title or "")
    name = " ".join(name.split())[:80] or "note"
    return f"{name}.{extension}"


@router.get("/notes/{note_id}/export")
async def export_note(
    note_id: str,
    format: Literal["docx", "md", "pptx"] = Query(
        "docx", description="docx, md, or pptx (presentations)"
    ),
):
    """Download a note (Studio outputs without their data block)."""
    try:
        note = await Note.get(note_id)
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Note not found")
    title = note.title or ""
    markdown = readable_markdown(note.content or "")
    if format == "pptx":
        deck = _studio_data(note.content or "")
        if not deck or not isinstance(deck.get("slides"), list):
            raise HTTPException(
                status_code=400, detail="The note is not a presentation"
            )
        payload = presentation_pptx(deck)
        media_type = (
            "application/vnd.openxmlformats-officedocument.presentationml.presentation"
        )
    elif format == "md":
        body = (f"# {title}\n\n" if title else "") + markdown + "\n"
        payload = body.encode("utf-8")
        media_type = "text/markdown; charset=utf-8"
    else:
        payload = markdown_to_docx(title, markdown)
        media_type = (
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )
    name = _file_name(title, format)
    return Response(
        content=payload,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="note.{format}"; '
            f"filename*=UTF-8''{quote(name)}"
        },
    )
