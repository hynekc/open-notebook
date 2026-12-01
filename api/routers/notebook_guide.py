"""Notebook guide: summary, suggested title and questions from the sources.

Author: Hynek Cihlář (Bc. Hynek Cihlář)

Like the notebook guide of NotebookLM: once a notebook has sources, the model
reads them and writes a short summary, a title and a few questions worth
asking. The guide is stored in the ``notebook_guide`` table (one record per
notebook, created on first write) so no schema migration is needed.

- GET  /notebooks/{notebook_id}/guide  - the stored guide (404 when none yet)
- POST /notebooks/{notebook_id}/guide  - (re)generate it, optionally renaming
  the notebook to the suggested title
"""

import json
import os
import re
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, HTTPException
from loguru import logger
from pydantic import BaseModel, Field
from surrealdb import RecordID

from api.routers.notes import _set_progress, _sources_text
from open_notebook.database.repository import ensure_record_id, repo_query
from open_notebook.domain.notebook import Notebook
from open_notebook.exceptions import InvalidInputError, NotFoundError, OpenNotebookError

router = APIRouter()

GUIDE_TABLE = "notebook_guide"
GUIDE_MAX_CHARS_ENV = "OPEN_NOTEBOOK_GUIDE_MAX_CHARS"
DEFAULT_GUIDE_MAX_CHARS = 120_000
MAX_QUESTIONS = 5

GUIDE_PROMPT = """You get the sources of a research notebook. Reply with a JSON
object only, no other text, in this exact shape:
{"title": "...", "summary": "...", "questions": ["...", "..."]}

- title: a short name of the notebook (at most 8 words) that says what the
  sources are about
- summary: 3 to 5 sentences on the main topics of the sources and how they
  relate; mark the 2 to 4 most important terms with **bold**
- questions: 3 to 5 specific questions a reader of these sources would want
  answered, each answerable from the sources

Write everything in the language most of the sources are written in."""


class NotebookGuide(BaseModel):
    notebook_id: str
    summary: str
    suggested_title: str
    questions: List[str]
    source_count: int
    generated_at: str


class NotebookGuideRequest(BaseModel):
    apply_title: bool = Field(
        False, description="Rename the notebook to the suggested title"
    )
    progress_id: Optional[str] = Field(
        None,
        pattern=r"^[A-Za-z0-9-]{8,64}$",
        description="Follow the progress at GET /notes/generate/progress/{progress_id}",
    )


class NotebookGuideResponse(NotebookGuide):
    notebook_name: str


def _guide_max_chars() -> int:
    try:
        value = int(os.environ.get(GUIDE_MAX_CHARS_ENV, "").strip() or 0)
    except ValueError:
        value = 0
    return value if value > 0 else DEFAULT_GUIDE_MAX_CHARS


def _guide_record_id(notebook_id: str) -> RecordID:
    return RecordID(GUIDE_TABLE, str(notebook_id).split(":", 1)[-1])


def parse_guide(text: str) -> dict:
    """The JSON object from the model's reply (tolerates code fences and prose)."""
    match = re.search(r"\{.*\}", text or "", re.DOTALL)
    if not match:
        raise ValueError("no JSON object in the reply")
    data = json.loads(match.group(0))
    title = " ".join(str(data.get("title") or "").split()).strip("\"'#* ")[:120]
    summary = str(data.get("summary") or "").strip()
    questions = [
        " ".join(str(q).split())
        for q in (data.get("questions") or [])
        if isinstance(q, str) and q.strip()
    ][:MAX_QUESTIONS]
    if not summary:
        raise ValueError("empty summary")
    return {"title": title, "summary": summary, "questions": questions}


async def _load_guide(notebook_id: str) -> Optional[dict]:
    rows = await repo_query(
        "SELECT * FROM $record;", {"record": _guide_record_id(notebook_id)}
    )
    return rows[0] if rows else None


def _to_guide(notebook_id: str, row: dict) -> NotebookGuide:
    return NotebookGuide(
        notebook_id=notebook_id,
        summary=str(row.get("summary") or ""),
        suggested_title=str(row.get("suggested_title") or ""),
        questions=[str(q) for q in row.get("questions") or []],
        source_count=int(row.get("source_count") or 0),
        generated_at=str(row.get("generated_at") or ""),
    )


@router.get("/notebooks/{notebook_id}/guide", response_model=NotebookGuide)
async def get_notebook_guide(notebook_id: str):
    """The stored guide of the notebook."""
    try:
        await Notebook.get(notebook_id)
        row = await _load_guide(notebook_id)
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Notebook not found")
    if not row:
        raise HTTPException(status_code=404, detail="Notebook guide not generated yet")
    return _to_guide(notebook_id, row)


@router.post("/notebooks/{notebook_id}/guide", response_model=NotebookGuideResponse)
async def generate_notebook_guide(notebook_id: str, request: NotebookGuideRequest):
    """Read the sources and write the summary, a title and questions."""
    progress_id = request.progress_id
    _set_progress(progress_id, "sources")
    try:
        notebook = await Notebook.get(notebook_id)
        sources = await notebook.get_sources()
        input_text = await _sources_text(
            notebook, None, None, progress_id, limit=_guide_max_chars()
        )
        _set_progress(progress_id, "writing", input_chars=len(input_text))

        from open_notebook.graphs.prompt import graph as prompt_graph

        # LangGraph accepts a partial state dict at runtime (typing limitation).
        result = await prompt_graph.ainvoke(  # type: ignore[call-overload]
            {"input_text": input_text, "prompt": GUIDE_PROMPT}
        )
        try:
            guide = parse_guide(str(result.get("output") or ""))
        except (ValueError, json.JSONDecodeError) as e:
            logger.warning(f"Notebook guide: unusable model reply ({e})")
            raise HTTPException(
                status_code=502,
                detail="The model did not return a usable notebook summary",
            )

        _set_progress(progress_id, "saving")
        record = {
            "notebook": ensure_record_id(notebook_id),
            "summary": guide["summary"],
            "suggested_title": guide["title"],
            "questions": guide["questions"],
            "source_count": len(sources),
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }
        await repo_query(
            "UPSERT $record CONTENT $data;",
            {"record": _guide_record_id(notebook_id), "data": record},
        )
        if request.apply_title and guide["title"]:
            notebook.name = guide["title"]
            await notebook.save()
        _set_progress(progress_id, "done")
        return NotebookGuideResponse(
            **_to_guide(notebook_id, record).model_dump(),
            notebook_name=notebook.name,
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
        logger.error(f"Error generating notebook guide: {type(e).__name__}: {e}")
        raise HTTPException(status_code=500, detail="Error generating notebook guide")
