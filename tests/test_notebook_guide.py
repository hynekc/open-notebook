"""Tests for the notebook guide (summary, suggested title, questions)."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from api.routers.notebook_guide import parse_guide


@pytest.fixture
def client():
    from api.main import app

    return TestClient(app)


def test_parse_guide_tolerates_fences_and_limits_questions():
    reply = (
        "Tady je výsledek:\n```json\n"
        '{"title": " \\"Rybníky\\" ", "summary": "Text.", '
        '"questions": ["a", "", "b", "c", "d", "e", "f", 3]}\n```'
    )
    guide = parse_guide(reply)
    assert guide["title"] == "Rybníky"
    assert guide["summary"] == "Text."
    assert guide["questions"] == ["a", "b", "c", "d", "e"]


@pytest.mark.parametrize("reply", ["bez JSON", '{"title": "x", "summary": ""}'])
def test_parse_guide_rejects_unusable(reply):
    with pytest.raises(ValueError):
        parse_guide(reply)


@pytest.fixture
def mocks():
    notebook = MagicMock()
    notebook.name = "Sešit bez názvu"
    notebook.save = AsyncMock()
    sources = [SimpleNamespace(id="source:a", title="Rybníky", full_text="Rožmberk.")]
    notebook.get_sources = AsyncMock(return_value=sources)
    graph = MagicMock()
    graph.ainvoke = AsyncMock(
        return_value={
            "output": '{"title": "Rybníky jihu", "summary": "Shrnutí.", '
            '"questions": ["Jak velký je Rožmberk?"]}'
        }
    )
    repo = AsyncMock(return_value=[])
    with (
        patch(
            "api.routers.notebook_guide.Notebook.get",
            AsyncMock(return_value=notebook),
        ),
        patch("api.routers.notebook_guide.repo_query", repo),
        patch("open_notebook.graphs.prompt.graph", graph),
    ):
        yield SimpleNamespace(notebook=notebook, graph=graph, repo=repo)


def test_generate_renames_only_when_asked(client, mocks):
    response = client.post("/api/notebooks/notebook:1/guide", json={})
    assert response.status_code == 200
    data = response.json()
    assert data["suggested_title"] == "Rybníky jihu"
    assert data["notebook_name"] == "Sešit bez názvu"
    assert data["questions"] == ["Jak velký je Rožmberk?"]
    mocks.notebook.save.assert_not_called()

    response = client.post(
        "/api/notebooks/notebook:1/guide",
        json={"apply_title": True, "progress_id": "pruvodce-1234"},
    )
    assert response.json()["notebook_name"] == "Rybníky jihu"
    mocks.notebook.save.assert_awaited()
    progress = client.get("/api/notes/generate/progress/pruvodce-1234").json()
    assert progress["stage"] == "done"


def test_unusable_model_reply_is_502(client, mocks):
    mocks.graph.ainvoke = AsyncMock(return_value={"output": "Nevím."})
    response = client.post("/api/notebooks/notebook:1/guide", json={})
    assert response.status_code == 502


def test_get_without_guide_is_404(client, mocks):
    assert client.get("/api/notebooks/notebook:1/guide").status_code == 404
    mocks.repo.return_value = [
        {"summary": "S", "suggested_title": "T", "questions": ["q"], "source_count": 1}
    ]
    data = client.get("/api/notebooks/notebook:1/guide").json()
    assert data["summary"] == "S" and data["questions"] == ["q"]
