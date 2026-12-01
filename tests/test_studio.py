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
        patch("api.routers.studio._ask_model", AsyncMock()) as ask,
    ):
        yield SimpleNamespace(
            notebook=notebook,
            note=note,
            graph=graph,
            title_graph=title_graph,
            ask=ask,
        )


def test_flashcards_note_has_readable_text_and_data(client, mocks):
    mocks.ask.return_value = '{"title": "Kartičky o rybnících", "cards": [{"front": "Rožmberk?", "back": "Největší rybník."}]}'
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
    sources_text, task = mocks.ask.call_args.args
    assert sources_text.startswith("# Rybníky")
    assert "Create 10 study flashcards" in task
    mocks.note.add_to_notebook.assert_awaited_with("notebook:1")
    progress = client.get("/api/notes/generate/progress/studio-test-1").json()
    assert progress["stage"] == "done"


def test_summary_with_focus_gets_title(client, mocks):
    mocks.ask.return_value = "Shrnutí **Rožmberku**."
    mocks.graph.ainvoke = AsyncMock(return_value={"output": "Rybníky v kostce"})
    response = client.post(
        "/api/notebooks/notebook:1/studio",
        json={"kind": "summary_brief", "focus": "historie"},
    )
    assert response.status_code == 200
    assert response.json()["title"] == "Rybníky v kostce"
    assert response.json()["content"].startswith(
        "<!-- open-notebook-studio:summary_brief sources=1 -->"
    )
    assert mocks.ask.call_args.args[1].endswith("Focus on: historie")


def test_unusable_reply_is_502_and_unknown_kind_422(client, mocks):
    mocks.ask.return_value = "Nevím."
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


def test_studio_reads_less_and_same_sources_give_same_text(client, mocks, monkeypatch):
    monkeypatch.setenv("OPEN_NOTEBOOK_STUDIO_MAX_CHARS", "200")
    mocks.notebook.get_sources = AsyncMock(
        return_value=[
            SimpleNamespace(
                id="source:a", title="Rybníky", full_text="Rožmberk. " * 100
            ),
            SimpleNamespace(id="source:b", title="Lesy", full_text="Šumava. " * 100),
        ]
    )
    mocks.ask.return_value = '{"title": "Mapa", "root": {"label": "Krajina", "children": [{"label": "Rybníky"}]}}'
    for kind in ("mindmap", "mindmap"):
        assert (
            client.post(
                "/api/notebooks/notebook:1/studio", json={"kind": kind}
            ).status_code
            == 200
        )
    first, second = (call.args[0] for call in mocks.ask.call_args_list)
    assert len(first) <= 200
    assert first == second  # stejný text = model ho může vzít z mezipaměti


def test_ask_model_puts_sources_first():
    from api.routers import studio

    model = MagicMock()
    model.ainvoke = AsyncMock(return_value=SimpleNamespace(content="Hotovo"))
    with patch(
        "api.routers.studio.provision_langchain_model", AsyncMock(return_value=model)
    ):
        import asyncio

        assert asyncio.run(studio._ask_model("# Rybníky\n\nText", "Úkol")) == "Hotovo"
    system, human = model.ainvoke.call_args.args[0]
    assert system.content.startswith(studio.SOURCES_INTRO)
    assert system.content.endswith("# Rybníky\n\nText")
    assert human.content == "Úkol"


def test_note_list_marks_studio_outputs(client, mocks):
    # Seznam poznámek sešitu vynechává obsah: druh výstupu přidá API samo
    listed = [
        SimpleNamespace(
            id=note_id,
            title=note_id,
            content=None,
            note_type="ai",
            created="2026-12-01",
            updated="2026-12-01",
        )
        for note_id in ("note:a", "note:b")
    ]
    mocks.notebook.get_notes = AsyncMock(return_value=listed)
    heads = [
        {"id": "note:a", "head": "<!-- open-notebook-studio:mindmap sources=15 -->\n"},
        {"id": "note:b", "head": "Obyčejná poznámka"},
    ]
    with patch(
        "open_notebook.database.repository.repo_query", AsyncMock(return_value=heads)
    ):
        body = client.get("/api/notes", params={"notebook_id": "notebook:1"}).json()
    assert [(n["studio_kind"], n["studio_sources"]) for n in body] == [
        ("mindmap", 15),
        (None, None),
    ]
