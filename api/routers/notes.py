import os
import re
import time
from typing import List, Literal, Optional

from fastapi import APIRouter, HTTPException, Query
from loguru import logger

from api.models import (
    NoteCreate,
    NoteGenerateProgress,
    NoteGenerateRequest,
    NoteResponse,
    NoteUpdate,
)
from open_notebook.domain.notebook import Note, Notebook, Source
from open_notebook.domain.transformation import Transformation
from open_notebook.exceptions import (
    InvalidInputError,
    NotFoundError,
    OpenNotebookError,
)

router = APIRouter()


# Studio outputs start with a marker (see api/routers/studio.py). Note lists
# leave the content out, so the marker is read from the start of the content.
STUDIO_MARKER = re.compile(
    r"^<!--\s*open-notebook-studio:([a-z_]+)(?:\s+sources=(\d+))?\s*-->"
)


async def _studio_marks(note_ids: List[str]) -> dict[str, tuple[str, Optional[int]]]:
    """Kind and source count of the Studio outputs among the notes."""
    if not note_ids:
        return {}
    from open_notebook.database.repository import ensure_record_id, repo_query

    rows = await repo_query(
        "SELECT id, string::slice(content ?? '', 0, 120) AS head FROM $ids",
        {"ids": [ensure_record_id(note_id) for note_id in note_ids]},
    )
    marks: dict[str, tuple[str, Optional[int]]] = {}
    for row in rows or []:
        match = STUDIO_MARKER.match(str(row.get("head") or ""))
        if match:
            count = int(match.group(2)) if match.group(2) else None
            marks[str(row["id"])] = (match.group(1), count)
    return marks


@router.get("/notes", response_model=List[NoteResponse])
async def get_notes(
    notebook_id: Optional[str] = Query(None, description="Filter by notebook ID"),
):
    """Get all notes with optional notebook filtering."""
    try:
        if notebook_id:
            # Get notes for a specific notebook
            from open_notebook.domain.notebook import Notebook

            notebook = await Notebook.get(notebook_id)
            notes = await notebook.get_notes()
        else:
            # Get all notes
            notes = await Note.get_all(order_by="updated desc")

        marks = await _studio_marks([str(note.id) for note in notes if note.id])
        return [
            NoteResponse(
                id=note.id or "",
                title=note.title,
                content=note.content,
                note_type=note.note_type,
                created=str(note.created),
                updated=str(note.updated),
                studio_kind=marks.get(str(note.id), (None, None))[0],
                studio_sources=marks.get(str(note.id), (None, None))[1],
            )
            for note in notes
        ]
    except HTTPException:
        raise
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Notebook not found")
    except OpenNotebookError:
        raise
    except Exception as e:
        logger.error(f"Error fetching notes: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error fetching notes: {str(e)}")


@router.post("/notes", response_model=NoteResponse)
async def create_note(note_data: NoteCreate):
    """Create a new note."""
    try:
        # Auto-generate title if not provided and it's an AI note
        title = note_data.title
        if not title and note_data.note_type == "ai" and note_data.content:
            from open_notebook.graphs.prompt import graph as prompt_graph

            prompt = "Based on the Note below, please provide a Title for this content, with max 15 words"
            # LangGraph accepts a partial state dict at runtime, but its typed
            # overloads require the full state type (langgraph typing limitation).
            result = await prompt_graph.ainvoke(  # type: ignore[call-overload]
                {
                    "input_text": note_data.content,
                    "prompt": prompt,
                }
            )
            title = result.get("output", "Untitled Note")

        # Validate note_type
        note_type: Optional[Literal["human", "ai"]] = None
        if note_data.note_type in ("human", "ai"):
            note_type = note_data.note_type  # type: ignore[assignment]
        elif note_data.note_type is not None:
            raise HTTPException(
                status_code=400, detail="note_type must be 'human' or 'ai'"
            )

        new_note = Note(
            title=title,
            content=note_data.content,
            note_type=note_type,
        )
        command_id = await new_note.save()

        # Add to notebook if specified
        if note_data.notebook_id:
            from open_notebook.domain.notebook import Notebook

            # Verify the notebook exists (raises NotFoundError -> 404)
            await Notebook.get(note_data.notebook_id)
            await new_note.add_to_notebook(note_data.notebook_id)

        return NoteResponse(
            id=new_note.id or "",
            title=new_note.title,
            content=new_note.content,
            note_type=new_note.note_type,
            created=str(new_note.created),
            updated=str(new_note.updated),
            command_id=str(command_id) if command_id else None,
        )
    except HTTPException:
        raise
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Notebook not found")
    except InvalidInputError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except OpenNotebookError:
        raise
    except Exception as e:
        logger.error(f"Error creating note: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error creating note: {str(e)}")


NOTE_GENERATION_MAX_CHARS_ENV = "OPEN_NOTEBOOK_NOTE_GENERATION_MAX_CHARS"
DEFAULT_NOTE_GENERATION_MAX_CHARS = 600_000
NOTE_TITLE_PROMPT = (
    "Write a short title (at most 12 words) for the note below, in the same "
    "language as the note. Reply with the title only, without quotes."
)


def _note_generation_max_chars() -> int:
    raw = os.environ.get(NOTE_GENERATION_MAX_CHARS_ENV, "").strip()
    try:
        value = int(raw) if raw else DEFAULT_NOTE_GENERATION_MAX_CHARS
    except ValueError:
        return DEFAULT_NOTE_GENERATION_MAX_CHARS
    return value if value > 0 else DEFAULT_NOTE_GENERATION_MAX_CHARS


# Progress of running note generations, kept in this API process for an hour.
PROGRESS_TTL_SECONDS = 3600
_progress: dict[str, dict] = {}


def _set_progress(progress_id: Optional[str], stage: str, **detail) -> None:
    if not progress_id:
        return
    now = time.monotonic()
    for key in [
        k for k, v in _progress.items() if now - v["started"] > PROGRESS_TTL_SECONDS
    ]:
        _progress.pop(key, None)
    entry = _progress.setdefault(progress_id, {"started": now})
    entry.update(detail, stage=stage, stage_started=now)


SECTION_SEPARATOR = "\n\n---\n\n"
CUT_MARK = "\n\n[…]"
CHUNK_SEPARATOR = "\n\n[…]\n\n"
# Upper bound of chunks ranked per request; enough to fill the default limit
MAX_RANKED_CHUNKS = 3000


def _section(src: Source, body: str) -> str:
    return f"# {src.title or 'Untitled source'}\n\n{body}"


def _fair_share(sources: List[Source], limit: int) -> str:
    """Shorten every source to its fair share of the limit.

    Short sources keep their full text and leave their unused share to the
    longer ones, so the result uses the limit as fully as possible.
    """
    texts = {str(s.id): (s.full_text or "").strip() for s in sources}
    overhead = sum(len(_section(s, "")) + len(CUT_MARK) for s in sources)
    overhead += len(SECTION_SEPARATOR) * (len(sources) - 1)
    remaining = max(limit - overhead, 0)
    shares: dict[str, int] = {}
    pending = sorted(sources, key=lambda s: len(texts[str(s.id)]))
    for index, src in enumerate(pending):
        share = remaining // (len(pending) - index)
        shares[str(src.id)] = min(len(texts[str(src.id)]), share)
        remaining -= shares[str(src.id)]
    parts = []
    for src in sources:
        text = texts[str(src.id)]
        keep = shares[str(src.id)]
        body = text if keep >= len(text) else text[:keep].rstrip() + CUT_MARK
        parts.append(_section(src, body))
    return SECTION_SEPARATOR.join(parts)


async def _relevant_chunks(
    prompt: str, sources: List[Source], limit: int
) -> Optional[str]:
    """The chunks of the sources most similar to the prompt, up to the limit.

    Chunks keep their order inside each source. Returns None when the sources
    have no embeddings or the embedding model is unavailable.
    """
    from open_notebook.database.repository import ensure_record_id, repo_query
    from open_notebook.utils.embedding import generate_embedding

    try:
        embed = await generate_embedding(prompt)
        rows = await repo_query(
            """
            SELECT source, order, content,
                vector::similarity::cosine(embedding, $embed) AS similarity
            FROM source_embedding
            WHERE source IN $sources
            ORDER BY similarity DESC
            LIMIT $limit;
            """,
            {
                "embed": embed,
                "sources": [ensure_record_id(str(s.id)) for s in sources],
                "limit": MAX_RANKED_CHUNKS,
            },
        )
    except Exception as e:
        logger.warning(f"Relevant chunks for note generation failed: {e}")
        return None
    by_source: dict[str, list[tuple[int, str]]] = {}
    overhead = sum(len(_section(s, "")) for s in sources)
    overhead += len(SECTION_SEPARATOR) * (len(sources) - 1)
    used = overhead
    for row in rows or []:
        content = str(row.get("content") or "").strip()
        if not content:
            continue
        cost = len(content) + len(CHUNK_SEPARATOR)
        if used + cost > limit:
            continue
        used += cost
        order = int(row.get("order") or 0)
        by_source.setdefault(str(row.get("source")), []).append((order, content))
    if not by_source:
        return None
    parts = []
    for src in sources:
        chunks = by_source.get(str(src.id))
        if chunks:
            body = CHUNK_SEPARATOR.join(c for _, c in sorted(chunks))
            parts.append(_section(src, body))
    return SECTION_SEPARATOR.join(parts)


async def _sources_text(
    notebook: Notebook,
    source_ids: Optional[List[str]],
    prompt: Optional[str] = None,
    progress_id: Optional[str] = None,
    limit: Optional[int] = None,
) -> str:
    """Text of the chosen notebook sources, one section per source.

    When the full texts do not fit the limit, a prompt gets the source chunks
    most relevant to it; otherwise every source is shortened to a fair share.
    """
    sources: List[Source] = await notebook.get_sources(include_full_text=True)
    if source_ids:
        by_id = {str(src.id): src for src in sources}
        if any(sid not in by_id for sid in source_ids):
            raise InvalidInputError(
                "Some of the selected sources are not in this notebook"
            )
        sources = [by_id[sid] for sid in dict.fromkeys(source_ids)]
    usable = [src for src in sources if src.full_text and src.full_text.strip()]
    if not usable:
        raise InvalidInputError("The selected sources have no text yet")
    text = SECTION_SEPARATOR.join(
        _section(src, (src.full_text or "").strip()) for src in usable
    )
    limit = limit or _note_generation_max_chars()
    _set_progress(progress_id, "sources", source_count=len(usable))
    if len(text) <= limit:
        return text
    if prompt:
        _set_progress(progress_id, "selecting", shortened="relevant")
        relevant = await _relevant_chunks(prompt, usable, limit)
        if relevant:
            logger.info(
                f"Note generation: {len(text)} characters of sources over the "
                f"limit {limit}, using the most relevant chunks ({len(relevant)})"
            )
            return relevant
    logger.info(
        f"Note generation: {len(text)} characters of sources over the limit "
        f"{limit}, shortening every source to a fair share"
    )
    _set_progress(progress_id, "selecting", shortened="fair_share")
    return _fair_share(usable, limit)


async def _generate_title(content: str, fallback: str) -> str:
    from open_notebook.graphs.prompt import graph as prompt_graph

    try:
        # LangGraph accepts a partial state dict at runtime (typing limitation).
        result = await prompt_graph.ainvoke(  # type: ignore[call-overload]
            {"input_text": content[:20_000], "prompt": NOTE_TITLE_PROMPT}
        )
        title = str(result.get("output") or "").strip().strip("\"'#*").strip()
    except Exception as e:
        logger.warning(f"Note title generation failed: {type(e).__name__}")
        title = ""
    title = " ".join(title.split())
    return (title[:200] if title else fallback)[:200]


@router.post("/notes/generate", response_model=NoteResponse)
async def generate_note(request: NoteGenerateRequest):
    """Generate an AI note from notebook sources (transformation or free prompt).

    Runs synchronously like POST /transformations/execute: the note exists
    when the call returns.
    """
    progress_id = request.progress_id
    _set_progress(progress_id, "sources")
    try:
        notebook = await Notebook.get(request.notebook_id)
        input_text = await _sources_text(
            notebook,
            request.source_ids,
            (request.prompt or "").strip() or None,
            progress_id,
        )

        if request.transformation_id:
            transformation = await Transformation.get(request.transformation_id)
            fallback_title = transformation.title or transformation.name
        else:
            prompt = (request.prompt or "").strip()
            # Not saved: only carries the user's instruction through the same
            # graph (default instructions, length checks, thinking cleanup).
            transformation = Transformation(
                name="note-from-prompt",
                title=prompt[:80],
                description="",
                prompt=prompt,
                apply_default=False,
            )
            fallback_title = prompt[:120]

        from open_notebook.graphs.transformation import graph as transformation_graph

        model_id = request.model_id or transformation.model_id
        _set_progress(progress_id, "writing", input_chars=len(input_text))
        # LangGraph accepts a partial state dict at runtime (typing limitation).
        result = await transformation_graph.ainvoke(  # type: ignore[call-overload]
            dict(input_text=input_text, transformation=transformation),
            config=dict(configurable={"model_id": model_id}),
        )
        content = str(result["output"])

        _set_progress(progress_id, "title")
        title = (request.title or "").strip() or await _generate_title(
            content, fallback_title
        )
        _set_progress(progress_id, "saving")
        note = Note(title=title, content=content, note_type="ai")
        command_id = await note.save()
        await note.add_to_notebook(request.notebook_id)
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
    except OpenNotebookError:
        _set_progress(progress_id, "error")
        raise  # typed errors -> 400 / 404 / 422 / 502 via global handlers
    except Exception as e:
        _set_progress(progress_id, "error")
        logger.error(f"Error generating note: {type(e).__name__}: {str(e)}")
        raise HTTPException(status_code=500, detail="Error generating note")


@router.get(
    "/notes/generate/progress/{progress_id}", response_model=NoteGenerateProgress
)
async def get_note_generation_progress(progress_id: str):
    """Stage of a note generation started with this progress_id."""
    entry = _progress.get(progress_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="Unknown progress id")
    now = time.monotonic()
    return NoteGenerateProgress(
        stage=entry["stage"],
        elapsed_seconds=round(now - entry["started"], 1),
        stage_elapsed_seconds=round(now - entry["stage_started"], 1),
        source_count=entry.get("source_count"),
        input_chars=entry.get("input_chars"),
        shortened=entry.get("shortened"),
    )


@router.get("/notes/{note_id}", response_model=NoteResponse)
async def get_note(note_id: str):
    """Get a specific note by ID."""
    try:
        note = await Note.get(note_id)

        return NoteResponse(
            id=note.id or "",
            title=note.title,
            content=note.content,
            note_type=note.note_type,
            created=str(note.created),
            updated=str(note.updated),
        )
    except HTTPException:
        raise
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Note not found")
    except OpenNotebookError:
        raise
    except Exception as e:
        logger.error(f"Error fetching note {note_id}: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error fetching note: {str(e)}")


@router.put("/notes/{note_id}", response_model=NoteResponse)
async def update_note(note_id: str, note_update: NoteUpdate):
    """Update a note."""
    try:
        note = await Note.get(note_id)

        # Update only provided fields
        if note_update.title is not None:
            note.title = note_update.title
        if note_update.content is not None:
            note.content = note_update.content
        if note_update.note_type is not None:
            if note_update.note_type in ("human", "ai"):
                note.note_type = note_update.note_type  # type: ignore[assignment]
            else:
                raise HTTPException(
                    status_code=400, detail="note_type must be 'human' or 'ai'"
                )

        command_id = await note.save()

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
        raise
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Note not found")
    except InvalidInputError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except OpenNotebookError:
        raise
    except Exception as e:
        logger.error(f"Error updating note {note_id}: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error updating note: {str(e)}")


@router.delete("/notes/{note_id}")
async def delete_note(note_id: str):
    """Delete a note."""
    try:
        note = await Note.get(note_id)

        await note.delete()

        return {"message": "Note deleted successfully"}
    except HTTPException:
        raise
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Note not found")
    except OpenNotebookError:
        raise
    except Exception as e:
        logger.error(f"Error deleting note {note_id}: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error deleting note: {str(e)}")
