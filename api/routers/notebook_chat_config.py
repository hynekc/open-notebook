"""Chat configuration of a notebook: the assistant's role and answer length.

Author: Hynek Cihlář (Bc. Hynek Cihlář)

Like NotebookLM's "Configure chat": per notebook, the chat can act as the default
assistant, as a learning guide or follow a custom role, and answer at the
default length, longer or shorter. Stored in the ``notebook_chat_config`` table
(one record per notebook, no schema migration) and added to the chat's system
prompt on every turn.

- GET /notebooks/{notebook_id}/chat-config
- PUT /notebooks/{notebook_id}/chat-config  {role, custom_role?, length}
"""

from typing import Literal, Optional

from fastapi import APIRouter, HTTPException
from loguru import logger
from pydantic import BaseModel, Field
from surrealdb import RecordID

from open_notebook.database.repository import ensure_record_id, repo_query
from open_notebook.domain.notebook import Notebook
from open_notebook.exceptions import NotFoundError, OpenNotebookError

router = APIRouter()

CONFIG_TABLE = "notebook_chat_config"

ROLE_TEXT = {
    "guide": (
        "Act as a learning guide: explain step by step in plain words, use short "
        "examples, and end with one question that checks the user's understanding "
        "or invites them to think further. Help the user learn rather than just "
        "giving answers."
    ),
}
LENGTH_TEXT = {
    "longer": "Give detailed, thorough answers that cover the topic in depth.",
    "shorter": "Keep answers short: a few sentences with only the essentials.",
}


class ChatConfig(BaseModel):
    role: Literal["default", "guide", "custom"] = "default"
    custom_role: Optional[str] = Field(None, max_length=2000)
    length: Literal["default", "longer", "shorter"] = "default"


def _record_id(notebook_id: str) -> RecordID:
    return RecordID(CONFIG_TABLE, str(notebook_id).split(":", 1)[-1])


def chat_style(config: Optional[ChatConfig]) -> Optional[str]:
    """Text for the chat's system prompt, or None for the defaults."""
    if not config:
        return None
    parts = []
    if config.role == "custom" and (config.custom_role or "").strip():
        parts.append((config.custom_role or "").strip())
    elif config.role in ROLE_TEXT:
        parts.append(ROLE_TEXT[config.role])
    if config.length in LENGTH_TEXT:
        parts.append(LENGTH_TEXT[config.length])
    return "\n".join(parts) or None


async def load_chat_config(notebook_id: str) -> Optional[ChatConfig]:
    rows = await repo_query(
        "SELECT * FROM $record;", {"record": _record_id(notebook_id)}
    )
    if not rows:
        return None
    row = rows[0]
    try:
        return ChatConfig(
            role=row.get("role") or "default",
            custom_role=row.get("custom_role"),
            length=row.get("length") or "default",
        )
    except ValueError:
        return None


@router.get("/notebooks/{notebook_id}/chat-config", response_model=ChatConfig)
async def get_chat_config(notebook_id: str):
    try:
        await Notebook.get(notebook_id)
        return await load_chat_config(notebook_id) or ChatConfig()
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Notebook not found")
    except OpenNotebookError:
        raise
    except Exception as e:
        logger.error(f"Error reading chat config: {type(e).__name__}: {e}")
        raise HTTPException(status_code=500, detail="Error reading chat config")


@router.put("/notebooks/{notebook_id}/chat-config", response_model=ChatConfig)
async def update_chat_config(notebook_id: str, config: ChatConfig):
    try:
        await Notebook.get(notebook_id)
        data = {
            "notebook": ensure_record_id(notebook_id),
            "role": config.role,
            "custom_role": (config.custom_role or "").strip() or None,
            "length": config.length,
        }
        await repo_query(
            "UPSERT $record CONTENT $data;",
            {"record": _record_id(notebook_id), "data": data},
        )
        return ChatConfig(
            role=config.role, custom_role=data["custom_role"], length=config.length
        )
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Notebook not found")
    except OpenNotebookError:
        raise
    except Exception as e:
        logger.error(f"Error saving chat config: {type(e).__name__}: {e}")
        raise HTTPException(status_code=500, detail="Error saving chat config")
