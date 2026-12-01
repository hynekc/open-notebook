"""Studio: outputs generated from the notebook sources (like NotebookLM Studio).

Author: Hynek Cihlář (Bc. Hynek Cihlář)

Every output is saved as an AI note of the notebook, so sharing, access rules
and backups work without schema changes. Structured outputs (flashcards, mind
map) keep a readable Markdown version for chat context and the data for the
viewer in a fenced block:

    <!-- open-notebook-studio:flashcards sources=3 -->
    ...readable Markdown...
    ```json open-notebook-studio
    {...}
    ```

- POST /notebooks/{notebook_id}/studio  {kind, source_ids?, focus?, count?, progress_id?}
"""

import json
import os
import re
from typing import Any, List, Literal, Optional

from fastapi import APIRouter, HTTPException
from langchain_core.messages import HumanMessage, SystemMessage
from loguru import logger
from pydantic import BaseModel, Field

from api.models import NoteResponse
from api.routers.notes import _generate_title, _set_progress, _sources_text
from open_notebook.ai.provision import provision_langchain_model
from open_notebook.domain.notebook import Note, Notebook
from open_notebook.exceptions import InvalidInputError, NotFoundError, OpenNotebookError
from open_notebook.utils.text_utils import clean_thinking_content, extract_text_content

router = APIRouter()

StudioKind = Literal["summary_brief", "summary_detailed", "flashcards", "mindmap"]

STUDIO_MARK = "open-notebook-studio"
# Studio outputs give an overview, so they read less source text than a
# generated note: a long input is what makes the model slow (it reads it all)
STUDIO_MAX_CHARS_ENV = "OPEN_NOTEBOOK_STUDIO_MAX_CHARS"
DEFAULT_STUDIO_MAX_CHARS = 150_000
# The sources go first and unchanged, the task after them: the model server can
# then reuse the already read sources (prefix cache) for the next output
SOURCES_INTRO = (
    "Below are the sources of a notebook. Each source starts with a '# title' "
    "heading; sources are separated by '---' and '[…]' marks left-out text. "
    "The task follows after the sources.\n\n"
)
MAX_MINDMAP_DEPTH = 5
MAX_MINDMAP_CHILDREN = 10
LANGUAGE_RULE = (
    "Write in the language most of the sources are written in. Use only facts "
    "from the sources."
)

PROMPTS: dict[str, str] = {
    "summary_brief": (
        "Write a brief summary of the sources: one short paragraph of 4 to 6 "
        "sentences, then 3 to 5 bullet points with the key takeaways. Use "
        "Markdown, no heading. " + LANGUAGE_RULE
    ),
    "summary_detailed": (
        "Write a detailed summary of the sources in Markdown: an overview "
        "paragraph, then a section (## heading) for each main topic with its "
        "key points, figures and conclusions, and a final section with open "
        "questions or contradictions between the sources. " + LANGUAGE_RULE
    ),
    "flashcards": (
        "Create {count} study flashcards from the sources. Reply with a JSON "
        'object only: {{"title": "...", "cards": [{{"front": "...", "back": '
        '"..."}}]}}. front: a short question or term; back: a precise answer '
        "of at most 3 sentences. Cover the most important facts, terms and "
        "relations, do not repeat cards. " + LANGUAGE_RULE
    ),
    "mindmap": (
        "Create a mind map of the sources. Reply with a JSON object only: "
        '{{"title": "...", "root": {{"label": "...", "children": [{{"label": '
        '"...", "children": [...]}}]}}}}. The root is the main topic, 3 to 7 '
        "main branches, each with 2 to 6 sub-topics, at most 4 levels deep. "
        "Labels are short (at most 8 words). " + LANGUAGE_RULE
    ),
}

FALLBACK_TITLES = {
    "summary_brief": "Summary",
    "summary_detailed": "Detailed summary",
    "flashcards": "Flashcards",
    "mindmap": "Mind map",
}


class StudioRequest(BaseModel):
    kind: StudioKind
    source_ids: Optional[List[str]] = Field(
        None, description="Sources to use; empty or missing = all sources"
    )
    focus: Optional[str] = Field(
        None, max_length=1000, description="Optional focus or instruction"
    )
    count: int = Field(15, ge=5, le=40, description="Number of flashcards")
    progress_id: Optional[str] = Field(
        None,
        pattern=r"^[A-Za-z0-9-]{8,64}$",
        description="Follow the progress at GET /notes/generate/progress/{progress_id}",
    )


def _json_object(text: str) -> dict:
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


def flashcards_markdown(data: dict) -> str:
    return "\n".join(f"- **{c['front']}** — {c['back']}" for c in data["cards"])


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
        str(messages), None, "transformation", max_tokens=5000
    )
    response = await model.ainvoke(messages)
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


@router.post("/notebooks/{notebook_id}/studio", response_model=NoteResponse)
async def generate_studio_output(notebook_id: str, request: StudioRequest):
    """Generate a Studio output from the notebook sources and save it as a note."""
    progress_id = request.progress_id
    _set_progress(progress_id, "sources")
    try:
        notebook = await Notebook.get(notebook_id)
        focus = (request.focus or "").strip()
        input_text = await _sources_text(
            notebook,
            request.source_ids,
            focus or None,
            progress_id,
            limit=_studio_max_chars(),
        )
        source_count = (
            len(dict.fromkeys(request.source_ids))
            if request.source_ids
            else len(await notebook.get_sources())
        )
        prompt = PROMPTS[request.kind].format(count=request.count)
        if focus:
            prompt += f"\n\nFocus on: {focus}"
        _set_progress(progress_id, "writing", input_chars=len(input_text))

        output = await _ask_model(input_text, prompt)

        _set_progress(progress_id, "title")
        try:
            if request.kind == "flashcards":
                data = parse_flashcards(output)
                content = studio_content(
                    request.kind, flashcards_markdown(data), data, source_count
                )
                title = data["title"]
            elif request.kind == "mindmap":
                data = parse_mindmap(output)
                content = studio_content(
                    request.kind, mindmap_markdown(data["root"]), data, source_count
                )
                title = data["title"]
            else:
                if not output:
                    raise ValueError("empty summary")
                content = f"{studio_marker(request.kind, source_count)}\n\n{output}\n"
                title = await _generate_title(output, FALLBACK_TITLES[request.kind])
        except (ValueError, json.JSONDecodeError) as e:
            logger.warning(f"Studio {request.kind}: unusable model reply ({e})")
            raise HTTPException(
                status_code=502, detail="The model did not return a usable result"
            )

        _set_progress(progress_id, "saving")
        note = Note(
            title=title or FALLBACK_TITLES[request.kind],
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
