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
    # Starší klient posílá shrnutí jako druh – uloží se jako zpráva se šablonou
    mocks.ask.return_value = "Shrnutí **Rožmberku**."
    mocks.graph.ainvoke = AsyncMock(return_value={"output": "Rybníky v kostce"})
    response = client.post(
        "/api/notebooks/notebook:1/studio",
        json={"kind": "summary_brief", "focus": "historie"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["title"] == "Rybníky v kostce"
    assert body["content"].startswith("<!-- open-notebook-studio:report sources=1 -->")
    assert body["studio_kind"] == "report"
    data = _data(body["content"])
    assert data["meta"]["template"] == "summary_brief"
    assert data["meta"]["focus"] == "historie"
    assert mocks.ask.call_args.args[1].endswith("Focus on: historie")


def _data(content: str) -> dict:
    match = re.search(r"```json open-notebook-studio\n(.*)\n```", content, re.S)
    assert match
    return json.loads(match.group(1))


def test_report_title_from_heading_language_and_sources(client, mocks):
    mocks.ask.return_value = "# Rybníky jižních Čech\n\n## Úvod\nText."
    response = client.post(
        "/api/notebooks/notebook:1/studio",
        json={
            "kind": "report",
            "template": "study_guide",
            "language": "en-US",
            "source_ids": ["source:a"],
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["title"] == "Rybníky jižních Čech"
    assert "## Úvod" in body["content"] and "# Rybníky" not in body["content"]
    task = mocks.ask.call_args.args[1]
    assert "study guide" in task and "Write in English" in task
    meta = _data(body["content"])["meta"]
    assert meta["sources"] == [{"id": "source:a", "title": "Rybníky"}]
    assert meta["language"] == "en-US"


def test_custom_report_needs_instructions(client, mocks):
    mocks.ask.return_value = "# X\n\nText"
    assert (
        client.post(
            "/api/notebooks/notebook:1/studio",
            json={"kind": "report", "template": "custom"},
        ).status_code
        == 400
    )
    response = client.post(
        "/api/notebooks/notebook:1/studio",
        json={
            "kind": "report",
            "template": "suggested",
            "template_title": "Bezpečnostní analýza",
            "instructions": "Popiš rizika.",
        },
    )
    assert response.status_code == 200
    assert "Popiš rizika." in mocks.ask.call_args.args[1]
    assert _data(response.json()["content"])["meta"]["template_title"] == (
        "Bezpečnostní analýza"
    )


def test_quiz_with_difficulty(client, mocks):
    mocks.ask.return_value = json.dumps(
        {
            "title": "Kvíz o rybnících",
            "questions": [
                {
                    "question": "Největší rybník?",
                    "options": ["Svět", "Rožmberk", "Bezdrev", "Máchovo jezero"],
                    "answer": "B",
                    "hint": "Jižní Čechy",
                    "explanation": "Rožmberk má 489 ha.",
                },
                {"question": "Bez možností", "options": [], "answer": 0},
            ],
        },
        ensure_ascii=False,
    )
    response = client.post(
        "/api/notebooks/notebook:1/studio",
        json={"kind": "quiz", "count": 5, "difficulty": "hard"},
    )
    assert response.status_code == 200
    data = _data(response.json()["content"])
    assert len(data["questions"]) == 1
    assert data["questions"][0]["answer"] == 1
    assert data["meta"]["difficulty"] == "hard" and data["meta"]["count"] == 5
    assert "- B) Rožmberk ✓" in response.json()["content"]
    assert "5 questions of hard" in mocks.ask.call_args.args[1]


def test_parse_quiz_answer_forms():
    from api.routers.studio import parse_quiz

    def quiz(answer):
        return json.dumps(
            {
                "questions": [
                    {"question": "Q", "options": ["a", "b", "c"], "answer": answer}
                ]
            }
        )

    assert parse_quiz(quiz(2))["questions"][0]["answer"] == 2
    assert parse_quiz(quiz("c"))["questions"][0]["answer"] == 2
    with pytest.raises(ValueError):
        parse_quiz(quiz(7))


def test_report_suggestions_are_cached(client, mocks):
    from api.routers import studio

    studio._suggestions.clear()
    mocks.ask.return_value = json.dumps(
        {
            "suggestions": [
                {
                    "title": "Rizika",
                    "description": "Co hrozí.",
                    "instructions": "Popiš.",
                },
                {"title": "", "instructions": "x"},
            ]
        }
    )
    for _ in range(2):
        response = client.post(
            "/api/notebooks/notebook:1/studio/report-suggestions",
            json={"language": "cs-CZ"},
        )
        assert response.status_code == 200
    assert response.json()["suggestions"] == [
        {"title": "Rizika", "description": "Co hrozí.", "instructions": "Popiš."}
    ]
    assert mocks.ask.await_count == 1
    assert "in Czech" in mocks.ask.call_args.args[1]


def test_estimate(client, monkeypatch):
    from api.routers import studio

    monkeypatch.setenv("OPEN_NOTEBOOK_STUDIO_MAX_CHARS", "10000")
    monkeypatch.setattr(
        studio,
        "_source_lengths",
        AsyncMock(return_value={"source:a": 4000, "source:b": 50000}),
    )
    body = client.post(
        "/api/notebooks/notebook:1/studio/estimate", json={"source_ids": ["source:a"]}
    ).json()
    assert body == {
        "source_count": 1,
        "source_chars": 4000,
        "input_chars": 4000,
        "seconds": round(4000 / 2500) + 25,
    }
    body = client.post("/api/notebooks/notebook:1/studio/estimate", json={}).json()
    assert body["input_chars"] == 10000 and body["source_count"] == 2


def test_export_note(client):
    note = SimpleNamespace(
        title="Kartičky: rybníky",
        content=(
            "<!-- open-notebook-studio:flashcards sources=1 -->\n\n- **Q** — A\n\n"
            '```json open-notebook-studio\n{"cards": []}\n```\n'
        ),
    )
    with patch("api.routers.studio.Note.get", AsyncMock(return_value=note)):
        md = client.get("/api/notes/note:1/export", params={"format": "md"})
        docx = client.get("/api/notes/note:1/export")
    assert md.text == "# Kartičky: rybníky\n\n- **Q** — A\n"
    assert "Karti%C4%8Dky%20rybn%C3%ADky.md" in md.headers["content-disposition"]
    assert docx.content[:2] == b"PK"
    assert docx.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument"
    )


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


DECK = {
    "title": "Integrace AI",
    "subtitle": "Od pilotu k produkci",
    "slides": [
        {"type": "section", "title": "Proč piloty neuspějí"},
        {
            "type": "bullets",
            "title": "Překážky",
            "bullets": ["Chybí data."],
            "notes": "Řekni příklad.",
        },
        {
            "type": "stats",
            "title": "Čísla",
            "stats": [{"value": "70 %", "label": "pilotů"}],
        },
        {
            "type": "two_columns",
            "title": "Srovnání",
            "left_title": "A",
            "left": [],
            "right": ["x"],
            "bullets": ["záloha"],
        },
        {"type": "quote", "title": "Citát", "quote": ""},
        {"type": "neznamy", "title": "Další", "bullets": ["bod"]},
    ],
}


def test_presentation_with_reviewed_outline(client, mocks):
    mocks.ask.return_value = json.dumps(DECK, ensure_ascii=False)
    response = client.post(
        "/api/notebooks/notebook:1/studio",
        json={
            "kind": "presentation",
            "deck_format": "presenter",
            "length": "short",
            "outline": [
                {"title": "Úvod", "points": ["proč"]},
                {"title": "Závěr", "points": []},
            ],
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["title"] == "Integrace AI" and body["studio_kind"] == "presentation"
    data = _data(body["content"])
    # half-empty slides fall back to bullets or are dropped
    assert [s["type"] for s in data["slides"]] == [
        "section",
        "bullets",
        "stats",
        "bullets",
        "bullets",
    ]
    assert data["meta"]["deck_format"] == "presenter"
    assert data["meta"]["outline_reviewed"] is True
    task = mocks.ask.call_args.args[1]
    assert "6 to 8 slides" in task and "1. Úvod (proč)" in task and "2. Závěr" in task
    assert "## 2. Překážky" in body["content"]


def test_outline(client, mocks):
    mocks.ask.return_value = json.dumps(
        {
            "title": "Plán",
            "slides": [{"title": "A", "points": ["x"]}, {"title": "B"}, {}],
        }
    )
    response = client.post(
        "/api/notebooks/notebook:1/studio/outline",
        json={
            "deck_format": "detailed",
            "language": "cs-CZ",
            "description": "pro vedení",
        },
    )
    assert response.status_code == 200
    assert response.json() == {
        "title": "Plán",
        "slides": [{"title": "A", "points": ["x"]}, {"title": "B", "points": []}],
    }
    task = mocks.ask.call_args.args[1]
    assert "Write in Czech" in task and "pro vedení" in task


def test_infographic(client, mocks):
    mocks.ask.return_value = json.dumps(
        {
            "title": "AI ve firmě",
            "stats": [{"value": "70 %", "label": "pilotů"}, {"value": ""}],
            "sections": [
                {
                    "heading": "Data",
                    "icon": "database",
                    "text": "Napojení.",
                    "points": ["ERP"],
                },
                {"heading": "Lidé", "icon": "neexistuje", "text": "Školení."},
                {"text": "bez nadpisu"},
            ],
            "takeaway": "AI je proces.",
        },
        ensure_ascii=False,
    )
    response = client.post(
        "/api/notebooks/notebook:1/studio",
        json={
            "kind": "infographic",
            "orientation": "portrait",
            "visual_style": "dark",
            "detail": "brief",
        },
    )
    assert response.status_code == 200
    data = _data(response.json()["content"])
    assert [s["icon"] for s in data["sections"]] == ["database", "lightbulb"]
    assert data["stats"] == [{"value": "70 %", "label": "pilotů"}]
    assert (
        data["meta"]["orientation"] == "portrait"
        and data["meta"]["visual_style"] == "dark"
    )
    assert "3 sections" in mocks.ask.call_args.args[1]


def test_export_pptx(client):
    from api.routers.studio import studio_content

    note = SimpleNamespace(
        title="Integrace AI", content=studio_content("presentation", "x", DECK, 1)
    )
    with patch("api.routers.studio.Note.get", AsyncMock(return_value=note)):
        pptx = client.get("/api/notes/note:1/export", params={"format": "pptx"})
    assert pptx.status_code == 200 and pptx.content[:2] == b"PK"
    import io

    from pptx import Presentation

    deck = Presentation(io.BytesIO(pptx.content))
    assert len(deck.slides) == 7  # title slide + 6
    plain = SimpleNamespace(title="Poznámka", content="Text")
    with patch("api.routers.studio.Note.get", AsyncMock(return_value=plain)):
        assert (
            client.get(
                "/api/notes/note:1/export", params={"format": "pptx"}
            ).status_code
            == 400
        )


def test_pptx_template(tmp_path, monkeypatch):
    from pptx import Presentation

    from api.studio_pptx import presentation_pptx

    template = tmp_path / "sablona.pptx"
    Presentation().save(template)
    monkeypatch.setenv("OPEN_NOTEBOOK_PPTX_TEMPLATE", str(template))
    import io

    deck = Presentation(io.BytesIO(presentation_pptx(DECK)))
    assert deck.slides[0].shapes.title.text == "Integrace AI"
    assert deck.slides[2].shapes.title.text == "Překážky"
    assert deck.slides[2].notes_slide.notes_text_frame.text == "Řekni příklad."
