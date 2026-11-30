"""Ticket 03 : bout en bout (seam 4), vrai uvicorn et client MCP officiel."""

import asyncio
import json
import socket
import threading
import time
from pathlib import Path

import httpx2
import pytest
import uvicorn
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from app.kanban.sqlite_store import open_board
from app.server import create_app

PUBLIC_HOST = "2-29-182-174.sslip.io"
USER_TOKEN = "u" * 16 + "-user-token-" + "1" * 16
PARAMS = {
    "task_type": "benchmark",
    "subject": "Hébergeurs VPS européens",
    "goal": "Choisir un hébergeur",
    "audience": "Équipe technique",
    "depth": "summary",
    "output_format": "pdf",
}


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


async def comment_through_the_client(port: int, card_id: int) -> str:
    http_client = httpx2.AsyncClient(
        headers={"Authorization": f"Bearer {USER_TOKEN}", "Host": PUBLIC_HOST}
    )
    async with http_client:
        async with streamable_http_client(
            f"http://127.0.0.1:{port}/mcp", http_client=http_client
        ) as streams:
            async with ClientSession(streams[0], streams[1]) as session:
                await session.initialize()
                result = await session.call_tool(
                    "add_comment", {"id": card_id, "body": "Fait de bout en bout"}
                )
    assert not result.is_error
    data = result.structured_content or json.loads(str(result.content[0].text))  # type: ignore[union-attr]
    return str(data["author"])


@pytest.mark.factory_green_ok(
    reason="adapté au jeton user seul : la règle vérifiée existe déjà dans le code actuel"
)
def test_user_comment_is_signed_user_through_a_real_server(tmp_path: Path) -> None:
    db = tmp_path / "kanban.db"
    board = open_board(db)
    card = board.create_card(
        "user",
        {"role": "report", "title": "Carte", "description": "D", "params": PARAMS},
        owner=board.accounts.admin().id,
    )
    board.close()
    env = {
        "KANBAN_TOKEN_USER": USER_TOKEN,
        "KANBAN_TOKEN_TRIAGE": "t" * 16 + "-triage-token-" + "2" * 16,
        "KANBAN_TOKEN_WORKER": "w" * 16 + "-worker-token-" + "3" * 16,
        "KANBAN_TOKEN_REVIEWER": "r" * 16 + "-reviewer-token-" + "4" * 16,
        "KANBAN_DB": str(db),
        "DOMAIN": PUBLIC_HOST,
        "ADMIN_EMAIL": "admin@example.org",
        "FIREBASE_PROJECT_ID": "kanban-test",
        "FIREBASE_API_KEY": "cle-firebase-de-test",
    }
    port = free_port()
    server = uvicorn.Server(
        uvicorn.Config(create_app(env), host="127.0.0.1", port=port, log_level="warning")
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 15
        while not server.started and time.monotonic() < deadline:
            time.sleep(0.05)
        assert server.started, "uvicorn n'a pas démarré"
        author = asyncio.run(comment_through_the_client(port, card.id))
    finally:
        server.should_exit = True
        thread.join(timeout=15)
    assert author == "user"
    board = open_board(db)
    comments = board.get_card("user", card.id, owner=board.accounts.admin().id).comments
    board.close()
    assert [(c.author, c.body) for c in comments] == [("user", "Fait de bout en bout")]
