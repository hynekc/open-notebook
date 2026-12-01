"""Tests for POST /api/notes/generate (AI notes from notebook sources)."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from open_notebook.exceptions import NotFoundError


@pytest.fixture
def client():
    from api.main import app

    return TestClient(app)


def _source(sid, title, text):
    return SimpleNamespace(id=sid, title=title, full_text=text)


SOURCES = [
    _source("source:a", "Rybníky", "Rybník je umělá vodní nádrž."),
    _source("source:b", "Třeboňsko", "Třeboňsko má stovky rybníků."),
    _source("source:c", "Prázdný", ""),
]


@pytest.fixture
def mocks():
    notebook = MagicMock()
    notebook.get_sources = AsyncMock(return_value=SOURCES)
    note = MagicMock()
    note.id = "note:new"
    note.created = "2026-11-24T00:00:00Z"
    note.updated = "2026-11-24T00:00:00Z"
    note.save = AsyncMock(return_value="command:embed1")
    note.add_to_notebook = AsyncMock()
    graph = MagicMock()
    graph.ainvoke = AsyncMock(return_value={"output": "Shrnutí o rybnících."})
    title_graph = MagicMock()
    title_graph.ainvoke = AsyncMock(return_value={"output": '"Rybníky v Čechách"'})

    def make_note(**kwargs):
        note.title = kwargs["title"]
        note.content = kwargs["content"]
        note.note_type = kwargs["note_type"]
        return note

    with (
        patch(
            "api.routers.notes.Notebook.get", AsyncMock(return_value=notebook)
        ) as nb_get,
        patch("api.routers.notes.Note", side_effect=make_note),
        patch("open_notebook.graphs.transformation.graph", graph),
        patch("open_notebook.graphs.prompt.graph", title_graph),
    ):
        yield SimpleNamespace(
            notebook=notebook,
            note=note,
            graph=graph,
            title_graph=title_graph,
            nb_get=nb_get,
        )


def test_prompt_mode_uses_all_sources_with_text_and_generates_title(client, mocks):
    response = client.post(
        "/api/notes/generate",
        json={"notebook_id": "notebook:1", "prompt": "Shrň rybníky"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["content"] == "Shrnutí o rybnících."
    assert body["title"] == "Rybníky v Čechách"
    assert body["note_type"] == "ai"
    assert body["command_id"] == "command:embed1"

    state = mocks.graph.ainvoke.call_args.args[0]
    assert state["transformation"].prompt == "Shrň rybníky"
    assert "# Rybníky" in state["input_text"] and "# Třeboňsko" in state["input_text"]
    assert "Prázdný" not in state["input_text"]
    mocks.note.add_to_notebook.assert_awaited_once_with("notebook:1")


def test_transformation_mode_with_selected_sources_and_title(client, mocks):
    transformation = SimpleNamespace(
        title="Husté shrnutí", name="dense", model_id="model:x"
    )
    with patch(
        "api.routers.notes.Transformation.get", AsyncMock(return_value=transformation)
    ):
        response = client.post(
            "/api/notes/generate",
            json={
                "notebook_id": "notebook:1",
                "transformation_id": "transformation:1",
                "source_ids": ["source:b"],
                "title": "Moje poznámka",
            },
        )
    assert response.status_code == 200, response.text
    assert response.json()["title"] == "Moje poznámka"
    mocks.title_graph.ainvoke.assert_not_called()
    state = mocks.graph.ainvoke.call_args.args[0]
    assert "Třeboňsko" in state["input_text"] and "Rybník je" not in state["input_text"]
    config = mocks.graph.ainvoke.call_args.kwargs["config"]
    assert config["configurable"]["model_id"] == "model:x"


def test_title_falls_back_when_title_generation_fails(client, mocks):
    mocks.title_graph.ainvoke.side_effect = RuntimeError("model down")
    response = client.post(
        "/api/notes/generate",
        json={"notebook_id": "notebook:1", "prompt": "Co je rybník?"},
    )
    assert response.status_code == 200
    assert response.json()["title"] == "Co je rybník?"


@pytest.mark.parametrize(
    "payload",
    [
        {"notebook_id": "notebook:1"},
        {"notebook_id": "notebook:1", "prompt": "   "},
        {
            "notebook_id": "notebook:1",
            "prompt": "x",
            "transformation_id": "transformation:1",
        },
    ],
)
def test_exactly_one_instruction_required(client, mocks, payload):
    assert client.post("/api/notes/generate", json=payload).status_code == 422


def test_source_from_other_notebook_rejected(client, mocks):
    response = client.post(
        "/api/notes/generate",
        json={"notebook_id": "notebook:1", "prompt": "x", "source_ids": ["source:zzz"]},
    )
    assert response.status_code == 400
    mocks.graph.ainvoke.assert_not_called()


def test_sources_without_text_rejected(client, mocks):
    response = client.post(
        "/api/notes/generate",
        json={"notebook_id": "notebook:1", "prompt": "x", "source_ids": ["source:c"]},
    )
    assert response.status_code == 400


LONG_SOURCES = [
    _source("source:a", "Rybníky", "A" * 300),
    _source("source:b", "Třeboňsko", "B" * 40),
]


def test_too_long_sources_use_relevant_chunks_for_prompt(client, mocks, monkeypatch):
    monkeypatch.setenv("OPEN_NOTEBOOK_NOTE_GENERATION_MAX_CHARS", "200")
    mocks.notebook.get_sources = AsyncMock(return_value=LONG_SOURCES)
    rows = [
        {"source": "source:a", "order": 2, "content": "druhý úsek", "similarity": 0.9},
        {"source": "source:b", "order": 0, "content": "o Třeboni", "similarity": 0.8},
        {"source": "source:a", "order": 0, "content": "první úsek", "similarity": 0.7},
        {"source": "source:a", "order": 1, "content": "X" * 500, "similarity": 0.6},
    ]
    with (
        patch(
            "open_notebook.utils.embedding.generate_embedding",
            AsyncMock(return_value=[0.1, 0.2]),
        ),
        patch(
            "open_notebook.database.repository.repo_query",
            AsyncMock(return_value=rows),
        ),
    ):
        response = client.post(
            "/api/notes/generate",
            json={"notebook_id": "notebook:1", "prompt": "Rybníky na jihu"},
        )
    assert response.status_code == 200
    text = mocks.graph.ainvoke.call_args.args[0]["input_text"]
    assert len(text) <= 200
    assert text.index("první úsek") < text.index("druhý úsek")
    assert "o Třeboni" in text
    assert "XXXX" not in text


def test_too_long_sources_shortened_fairly(client, mocks, monkeypatch):
    monkeypatch.setenv("OPEN_NOTEBOOK_NOTE_GENERATION_MAX_CHARS", "200")
    mocks.notebook.get_sources = AsyncMock(return_value=LONG_SOURCES)
    with patch(
        "api.routers.notes.Transformation.get",
        AsyncMock(
            return_value=SimpleNamespace(title="Shrnutí", name="summary", model_id=None)
        ),
    ):
        response = client.post(
            "/api/notes/generate",
            json={"notebook_id": "notebook:1", "transformation_id": "transformation:1"},
        )
    assert response.status_code == 200
    text = mocks.graph.ainvoke.call_args.args[0]["input_text"]
    assert len(text) <= 200
    assert "B" * 40 in text  # the short source stays whole
    assert "[…]" in text


def test_missing_notebook_is_404(client, mocks):
    mocks.nb_get.side_effect = NotFoundError("Notebook not found")
    response = client.post(
        "/api/notes/generate", json={"notebook_id": "notebook:none", "prompt": "x"}
    )
    assert response.status_code == 404


def test_progress_follows_stages(client, mocks):
    from api.routers import notes as notes_router

    seen: list[str] = []

    async def write(*args, **kwargs):
        seen.append(notes_router._progress["progress-test-1"]["stage"])
        return {"output": "Shrnutí o rybnících."}

    mocks.graph.ainvoke = AsyncMock(side_effect=write)
    response = client.post(
        "/api/notes/generate",
        json={
            "notebook_id": "notebook:1",
            "prompt": "Shrň",
            "progress_id": "progress-test-1",
        },
    )
    assert response.status_code == 200
    assert seen == ["writing"]
    progress = client.get("/api/notes/generate/progress/progress-test-1").json()
    assert progress["stage"] == "done"
    assert progress["source_count"] == 2
    assert progress["input_chars"] > 0
    assert progress["shortened"] is None


def test_progress_marks_error(client, mocks):
    mocks.graph.ainvoke = AsyncMock(side_effect=RuntimeError("model down"))
    response = client.post(
        "/api/notes/generate",
        json={
            "notebook_id": "notebook:1",
            "prompt": "Shrň",
            "progress_id": "progress-test-2",
        },
    )
    assert response.status_code == 500
    progress = client.get("/api/notes/generate/progress/progress-test-2").json()
    assert progress["stage"] == "error"


def test_progress_unknown_and_invalid(client, mocks):
    assert client.get("/api/notes/generate/progress/neznamy-1234").status_code == 404
    response = client.post(
        "/api/notes/generate",
        json={"notebook_id": "notebook:1", "prompt": "x", "progress_id": "a b"},
    )
    assert response.status_code == 422
