"""Tests for the Studio outputs (summaries, flashcards, mind map)."""

import json
import re
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from api.routers.studio import parse_flashcards, parse_mindmap


@pytest.fixture
def client():
    from api.main import app

    return TestClient(app)


def test_parse_flashcards_cleans_and_skips_broken():
    reply = 'Hotovo:\n{"title": "Rybníky", "cards": [{"front": " Co je  Rožmberk? ", "back": "Největší rybník."}, {"front": "", "back": "x"}, "x"]}'
    data = parse_flashcards(reply)
    assert data == {
        "title": "Rybníky",
        "cards": [{"front": "Co je Rožmberk?", "back": "Největší rybník."}],
    }
    with pytest.raises(ValueError):
        parse_flashcards('{"cards": []}')


def test_parse_mindmap_limits_depth():
    node: dict = {"label": "L6", "children": []}
    for level in range(5, 0, -1):
        node = {"label": f"L{level}", "children": [node, {"label": ""}]}
    data = parse_mindmap(json.dumps({"title": "", "root": node}))
    assert data["title"] == "L1"
    depth, current = 1, data["root"]
    while current["children"]:
        assert len(current["children"]) == 1  # prázdný štítek vypadl
        current = current["children"][0]
        depth += 1
    assert depth == 5
    with pytest.raises(ValueError):
        parse_mindmap('{"root": {"label": "Jen kořen"}}')


@pytest.fixture
def mocks():
    notebook = MagicMock()
    notebook.get_sources = AsyncMock(
        return_value=[
            SimpleNamespace(id="source:a", title="Rybníky", full_text="Rožmberk.")
        ]
    )
    note = MagicMock()
    note.id = "note:new"
    note.created = note.updated = "2026-12-01T00:00:00Z"
    note.save = AsyncMock(return_value="command:embed")
    note.add_to_notebook = AsyncMock()

    def make_note(**kwargs):
        note.title, note.content, note.note_type = (
            kwargs["title"],
            kwargs["content"],
            kwargs["note_type"],
        )
        return note

    graph = MagicMock()
    title_graph = MagicMock()
    title_graph.ainvoke = AsyncMock(return_value={"output": "Rybníky v kostce"})
    with (
        patch("api.routers.studio.Notebook.get", AsyncMock(return_value=notebook)),
        patch("api.routers.notes.Notebook.get", AsyncMock(return_value=notebook)),
        patch("api.routers.studio.Note", side_effect=make_note),
        patch("open_notebook.graphs.prompt.graph", graph),
    ):
        yield SimpleNamespace(
            notebook=notebook, note=note, graph=graph, title_graph=title_graph
        )


def test_flashcards_note_has_readable_text_and_data(client, mocks):
    mocks.graph.ainvoke = AsyncMock(
        return_value={
            "output": '{"title": "Kartičky o rybnících", "cards": [{"front": "Rožmberk?", "back": "Největší rybník."}]}'
        }
    )
    response = client.post(
        "/api/notebooks/notebook:1/studio",
        json={"kind": "flashcards", "count": 10, "progress_id": "studio-test-1"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["title"] == "Kartičky o rybnících"
    content = body["content"]
    assert content.startswith("<!-- open-notebook-studio:flashcards sources=1 -->")
    assert "- **Rožmberk?** — Největší rybník." in content
    match = re.search(r"```json open-notebook-studio\n(.*)\n```", content, re.S)
    assert match
    data = json.loads(match.group(1))
    assert data["cards"][0]["back"] == "Největší rybník."
    prompt = mocks.graph.ainvoke.call_args.args[0]["prompt"]
    assert "Create 10 study flashcards" in prompt
    mocks.note.add_to_notebook.assert_awaited_with("notebook:1")
    progress = client.get("/api/notes/generate/progress/studio-test-1").json()
    assert progress["stage"] == "done"


def test_summary_with_focus_gets_title(client, mocks):
    calls = []

    async def invoke(state, *args, **kwargs):
        calls.append(state)
        if "Write a short title" in state["prompt"]:
            return {"output": "Rybníky v kostce"}
        return {"output": "Shrnutí **Rožmberku**."}

    mocks.graph.ainvoke = AsyncMock(side_effect=invoke)
    response = client.post(
        "/api/notebooks/notebook:1/studio",
        json={"kind": "summary_brief", "focus": "historie"},
    )
    assert response.status_code == 200
    assert response.json()["title"] == "Rybníky v kostce"
    assert response.json()["content"].startswith(
        "<!-- open-notebook-studio:summary_brief sources=1 -->"
    )
    assert calls[0]["prompt"].endswith("Focus on: historie")


def test_unusable_reply_is_502_and_unknown_kind_422(client, mocks):
    mocks.graph.ainvoke = AsyncMock(return_value={"output": "Nevím."})
    assert (
        client.post(
            "/api/notebooks/notebook:1/studio", json={"kind": "mindmap"}
        ).status_code
        == 502
    )
    assert (
        client.post(
            "/api/notebooks/notebook:1/studio", json={"kind": "podcast"}
        ).status_code
        == 422
    )
