"""Configure chat: role and answer length of a notebook's chat.

Author: Hynek Cihlář (Bc. Hynek Cihlář)
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from api.routers.notebook_chat_config import ChatConfig, chat_style


@pytest.fixture
def client():
    from api.main import app

    return TestClient(app)


def test_chat_style_texts():
    assert chat_style(None) is None
    assert chat_style(ChatConfig()) is None
    guide = chat_style(ChatConfig(role="guide", length="shorter"))
    assert guide is not None and "learning guide" in guide and "short" in guide
    assert chat_style(
        ChatConfig(role="custom", custom_role="  Mluv jako právník. ")
    ) == ("Mluv jako právník.")
    # Vlastní role bez textu = výchozí
    assert chat_style(ChatConfig(role="custom", custom_role=" ")) is None


def test_get_and_put(client):
    stored: dict = {}

    async def query(sql, params=None):
        if sql.startswith("UPSERT"):
            stored.update(params["data"])
            return [params["data"]]
        return [stored] if stored else []

    with (
        patch(
            "api.routers.notebook_chat_config.Notebook.get",
            AsyncMock(return_value=MagicMock()),
        ),
        patch("api.routers.notebook_chat_config.repo_query", side_effect=query),
    ):
        url = "/api/notebooks/notebook:1/chat-config"
        assert client.get(url).json() == {
            "role": "default",
            "custom_role": None,
            "length": "default",
        }
        saved = client.put(
            url,
            json={
                "role": "custom",
                "custom_role": " Buď stručný. ",
                "length": "longer",
            },
        )
        assert saved.status_code == 200
        assert client.get(url).json() == {
            "role": "custom",
            "custom_role": "Buď stručný.",
            "length": "longer",
        }
        assert client.put(url, json={"role": "boss"}).status_code == 422


def test_system_prompt_contains_the_style():
    from ai_prompter import Prompter

    prompt = Prompter(prompt_template="chat/system").render(
        data={
            "chat_style": "Odpovídej jako průvodce.",
            "context": None,
            "notebook": None,
        }
    )
    assert "# HOW TO ANSWER" in prompt and "Odpovídej jako průvodce." in prompt
    plain = Prompter(prompt_template="chat/system").render(
        data={"chat_style": None, "context": None, "notebook": None}
    )
    assert "# HOW TO ANSWER" not in plain
