"""Ticket 07 des comptes : suppression d'une carte par `DELETE /api/cards/{id}` (seam 1, F-014).

Comptes, cartes, exécutions et dossiers sont préparés sur le fichier de la base avant le démarrage ; les
tests passent ensuite par les routes HTTP et par `/mcp`. Les lectures SQL ne prouvent que des propriétés
de stockage : `deleted_at` posé, exécutions gardées, rien d'écrit après un refus.

Le proche agit sur la carte de l'administrateur et inversement : une route sans `owner=` rendrait
ces tests rouges (F-016).
"""

from __future__ import annotations

import json
import logging
import sqlite3
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from api_fakes import ADMIN_EMAIL, ADMIN_TOKEN, ADMIN_UID, MCP_TOKEN, UNSET, Api, FakeVerifier, running
from orchestrator_fakes import PARAMS, T0, FakeClock

from app.kanban.model import VerifiedIdentity
from app.kanban.sqlite_store import open_board
from app.orchestrator.card_files import LocalCardFiles

PROCHE_EMAIL = "proche@example.org"
AUTRE_EMAIL = "autre@example.org"
SECRETS = {"proche": "secret-du-proche", "autre": "secret-de-l-autre"}
UNKNOWN_ID = 99999
MCP_HEADERS = {
    "Authorization": f"Bearer {MCP_TOKEN}",
    "Content-Type": "application/json",
    "Accept": "application/json, text/event-stream",
}


@dataclass
class World:
    db: Path
    work: Path
    ids: dict[str, int]  # comptes : admin, proche, autre
    cards: dict[str, int]  # cartes : admin, proche, autre, other (seconde carte du proche)


def sql(db: Path, query: str, params: tuple[Any, ...] = ()) -> list[tuple[Any, ...]]:
    connection = sqlite3.connect(db)
    try:
        rows = connection.execute(query, params).fetchall()
        connection.commit()
        return rows
    finally:
        connection.close()


def new_card(board: Any, owner: int, title: str) -> int:
    data = {"role": "report", "title": title, "description": "D", "params": PARAMS}
    return int(board.create_card("user", data, owner=owner).id)


def folder_of(world: World, name: str) -> Path:
    return world.work / "cards" / str(world.cards[name])


def prepare(tmp_path: Path, clock: FakeClock) -> World:
    """Administrateur, deux proches ; une carte chacun, une carte de plus au premier proche."""
    db = tmp_path / "kanban.db"
    board = open_board(db, clock=clock, admin_email=ADMIN_EMAIL)
    admin = board.accounts.admin()
    ids = {"admin": admin.id}
    for name, email in (("proche", PROCHE_EMAIL), ("autre", AUTRE_EMAIL)):
        board.accounts.invite(admin.id, email)
        identity = VerifiedIdentity(uid=f"uid-{name}", email=email, email_verified=True)
        ids[name] = board.accounts.sign_in(identity, SECRETS[name]).id
    cards = {
        "admin": new_card(board, ids["admin"], "Carte de l'administrateur"),
        "proche": new_card(board, ids["proche"], "Carte du proche"),
        "autre": new_card(board, ids["autre"], "Carte de l'autre proche"),
        "other": new_card(board, ids["proche"], "Seconde carte du proche"),
    }
    board.close()
    world = World(db, tmp_path / "work", ids, cards)
    for name in cards:
        folder = folder_of(world, name)
        (folder / "sous-dossier").mkdir(parents=True)
        (folder / "rapport.md").write_text(f"# Rapport de {name}\n", encoding="utf-8")
        (folder / "livrable.md").write_text(f"# Livrable de {name}\n", encoding="utf-8")
        (folder / "sous-dossier" / "note.txt").write_text("note", encoding="utf-8")
    return world


def add_run(db: Path, card_id: int, status: str, cost: float, *, budget: float | None = None) -> None:
    sql(
        db,
        "INSERT INTO runs (card_id, kind, status, cost_usd, duration_ms, started_at, ended_at, "
        "budget_usd) VALUES (?, 'work', ?, ?, 1000, ?, ?, ?)",
        (
            card_id,
            status,
            None if status == "running" else cost,
            T0.isoformat(),
            None if status == "running" else T0.isoformat(),
            budget,
        ),
    )


@pytest.fixture
def verifier() -> FakeVerifier:
    fake = FakeVerifier()
    fake.accept(ADMIN_TOKEN, uid=ADMIN_UID, email=ADMIN_EMAIL)
    return fake


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def world(tmp_path: Path, clock: FakeClock) -> World:
    return prepare(tmp_path, clock)


@pytest.fixture
def api(tmp_path: Path, world: World, verifier: FakeVerifier, clock: FakeClock) -> Iterator[Api]:
    with running(tmp_path, verifier, clock=clock) as api:
        yield api


@pytest.fixture
def sessions(api: Api) -> dict[str, str]:
    return {"admin": api.login(), **SECRETS}


def send(api: Api, secret: str, method: str, path: str, body: Any = UNSET, **kwargs: Any) -> Any:
    return api.call(method, path, secret=secret, json=body, **kwargs)


def delete(api: Api, secret: str, card_id: int) -> Any:
    return send(api, secret, "DELETE", f"/api/cards/{card_id}")


def assert_error(response: Any, status: int, error: str) -> None:
    assert response.status_code == status, f"{response.status_code} {response.text}"
    assert response.json()["error"] == error, response.text
    assert isinstance(response.json()["detail"], str)


def card_ids(response: Any) -> list[int]:
    assert response.status_code == 200, f"{response.status_code} {response.text}"
    return [int(card["id"]) for card in response.json()["cards"]]


def mcp(api: Api, name: str, arguments: dict[str, Any]) -> tuple[bool, str]:
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": name, "arguments": arguments},
    }
    response = api.client.post("/mcp", content=json.dumps(body), headers=MCP_HEADERS)
    assert response.status_code == 200, f"/mcp a répondu {response.status_code} : {response.text}"
    result = response.json()["result"]
    return bool(result.get("isError")), str(result["content"][0]["text"])


def deleted_at(api: Api, card_id: int) -> Any:
    rows = api.rows("SELECT deleted_at FROM cards WHERE id = ?", (card_id,))
    assert len(rows) == 1, f"la ligne de la carte {card_id} doit rester en base : {rows}"
    return rows[0][0]


# --- le propriétaire supprime sa carte (critère 31) ---


@pytest.mark.parametrize("who", ["admin", "proche"])
def test_the_owner_deletes_his_card_and_the_row_is_marked_not_removed(
    api: Api, world: World, sessions: dict[str, str], who: str
) -> None:
    response = delete(api, sessions[who], world.cards[who])
    assert response.status_code == 204, f"{response.status_code} {response.text}"
    assert response.content == b""
    stamp = deleted_at(api, world.cards[who])
    assert stamp is not None
    assert stamp == T0.isoformat()


@pytest.mark.parametrize("who", ["admin", "proche"])
def test_a_deleted_card_is_absent_from_the_list_of_its_owner(
    api: Api, world: World, sessions: dict[str, str], who: str
) -> None:
    assert world.cards[who] in card_ids(send(api, sessions[who], "GET", "/api/cards"))
    assert delete(api, sessions[who], world.cards[who]).status_code == 204
    assert world.cards[who] not in card_ids(send(api, sessions[who], "GET", "/api/cards"))


def test_deleting_one_card_keeps_the_other_cards_of_the_owner(
    api: Api, world: World, sessions: dict[str, str]
) -> None:
    assert delete(api, sessions["proche"], world.cards["proche"]).status_code == 204
    assert card_ids(send(api, sessions["proche"], "GET", "/api/cards")) == [world.cards["other"]]
    assert deleted_at(api, world.cards["other"]) is None
    assert (folder_of(world, "other") / "livrable.md").is_file()


ACTIONS: dict[str, tuple[str, str, Any]] = {
    "read": ("GET", "", UNSET),
    "update": ("PATCH", "", {"title": "Ressuscitée"}),
    "move": ("POST", "/move", {"status": "in_progress"}),
    "comment": ("POST", "/comments", {"body": "Retour"}),
    "deliverable": ("GET", "/deliverable", UNSET),
    "delete": ("DELETE", "", UNSET),
}


@pytest.mark.parametrize("action", list(ACTIONS))
def test_every_action_on_a_deleted_card_is_refused_as_an_unknown_card(
    api: Api, world: World, sessions: dict[str, str], action: str
) -> None:
    card = world.cards["proche"]
    assert delete(api, sessions["proche"], card).status_code == 204
    method, suffix, body = ACTIONS[action]
    refused = send(api, sessions["proche"], method, f"/api/cards/{card}{suffix}", body)
    unknown = send(api, sessions["proche"], method, f"/api/cards/{UNKNOWN_ID}{suffix}", body)
    assert_error(refused, 404, "not_found")
    assert_error(unknown, 404, "not_found")
    assert refused.json()["detail"].replace(str(card), "N") == unknown.json()["detail"].replace(
        str(UNKNOWN_ID), "N"
    )


def test_the_mcp_no_longer_lists_nor_reads_a_deleted_card(
    api: Api, world: World, sessions: dict[str, str]
) -> None:
    card = world.cards["admin"]
    is_error, text = mcp(api, "list_cards", {})
    assert not is_error
    assert card in [c["id"] for c in json.loads(text)["cards"]]
    assert delete(api, sessions["admin"], card).status_code == 204
    is_error, text = mcp(api, "list_cards", {})
    assert not is_error
    assert card not in [c["id"] for c in json.loads(text)["cards"]]
    is_error, text = mcp(api, "get_card", {"id": card})
    assert is_error, f"get_card a rendu une carte supprimée : {text[:200]}"
    assert text.endswith(f"Carte inconnue : {card}."), text


# --- le dossier est effacé du disque (story 59) ---


def test_the_folder_of_the_card_is_removed_with_all_its_files(
    api: Api, world: World, sessions: dict[str, str]
) -> None:
    folder = folder_of(world, "proche")
    assert (folder / "sous-dossier" / "note.txt").is_file()
    assert delete(api, sessions["proche"], world.cards["proche"]).status_code == 204
    assert not folder.exists()


def test_the_folders_of_the_other_cards_are_kept(
    api: Api, world: World, sessions: dict[str, str]
) -> None:
    assert delete(api, sessions["proche"], world.cards["proche"]).status_code == 204
    for name in ("admin", "autre", "other"):
        assert (folder_of(world, name) / "livrable.md").is_file(), name


def test_deleting_a_card_whose_folder_never_existed_still_succeeds(
    api: Api, world: World, sessions: dict[str, str]
) -> None:
    folder = folder_of(world, "proche")
    for path in sorted(folder.rglob("*"), reverse=True):
        path.rmdir() if path.is_dir() else path.unlink()
    folder.rmdir()
    assert delete(api, sessions["proche"], world.cards["proche"]).status_code == 204
    assert deleted_at(api, world.cards["proche"]) is not None


def test_a_link_in_place_of_the_folder_is_unlinked_and_its_target_is_kept(
    api: Api, world: World, sessions: dict[str, str], tmp_path: Path
) -> None:
    target = tmp_path / "cible"
    target.mkdir()
    (target / "precieux.txt").write_text("à garder", encoding="utf-8")
    folder = folder_of(world, "proche")
    for path in sorted(folder.rglob("*"), reverse=True):
        path.rmdir() if path.is_dir() else path.unlink()
    folder.rmdir()
    folder.symlink_to(target, target_is_directory=True)
    assert delete(api, sessions["proche"], world.cards["proche"]).status_code == 204
    assert not folder.is_symlink()
    assert (target / "precieux.txt").read_text(encoding="utf-8") == "à garder"


# --- les exécutions restent et comptent (stories 47, 22) ---


def spent_today(api: Api, secret: str, account_id: int) -> float:
    response = send(api, secret, "GET", "/api/admin/users")
    assert response.status_code == 200, response.text
    users = {int(u["id"]): u for u in response.json()["users"]}
    return float(users[account_id]["spent_today_usd"])


def test_the_runs_of_a_deleted_card_stay_in_the_database(
    api: Api, world: World, sessions: dict[str, str]
) -> None:
    card = world.cards["admin"]
    add_run(world.db, card, "success", 0.10)
    add_run(world.db, card, "failed", 0.25)
    before = api.rows("SELECT id, status, cost_usd FROM runs WHERE card_id = ?", (card,))
    assert len(before) == 2
    assert delete(api, sessions["admin"], card).status_code == 204
    assert api.rows("SELECT id, status, cost_usd FROM runs WHERE card_id = ?", (card,)) == before


def test_the_spending_of_the_day_does_not_drop_when_a_card_is_deleted(
    api: Api, world: World, sessions: dict[str, str]
) -> None:
    card = world.cards["admin"]
    add_run(world.db, card, "success", 0.10)
    add_run(world.db, card, "failed", 0.25)
    assert spent_today(api, sessions["admin"], world.ids["admin"]) == pytest.approx(0.35)
    assert delete(api, sessions["admin"], card).status_code == 204
    assert spent_today(api, sessions["admin"], world.ids["admin"]) == pytest.approx(0.35)


# --- pendant une exécution : 409, rien ne change (critère 32) ---


def test_deleting_during_a_run_is_refused_and_card_and_folder_are_untouched(
    api: Api, world: World, sessions: dict[str, str]
) -> None:
    card = world.cards["proche"]
    add_run(world.db, card, "running", 0.0, budget=0.5)
    before = api.rows("SELECT * FROM cards WHERE id = ?", (card,))
    response = delete(api, sessions["proche"], card)
    assert_error(response, 409, "card_locked")
    assert api.rows("SELECT * FROM cards WHERE id = ?", (card,)) == before
    assert deleted_at(api, card) is None
    folder = folder_of(world, "proche")
    assert (folder / "livrable.md").read_text(encoding="utf-8") == "# Livrable de proche\n"
    assert (folder / "sous-dossier" / "note.txt").is_file()


def test_the_card_is_deleted_once_the_run_is_over(
    api: Api, world: World, sessions: dict[str, str]
) -> None:
    card = world.cards["proche"]
    add_run(world.db, card, "running", 0.0, budget=0.5)
    assert_error(delete(api, sessions["proche"], card), 409, "card_locked")
    sql(world.db, "UPDATE runs SET status = 'success', cost_usd = 0.1 WHERE card_id = ?", (card,))
    assert delete(api, sessions["proche"], card).status_code == 204
    assert not folder_of(world, "proche").exists()


# --- la carte d'un autre compte (critère 14, suppression) ---


@pytest.mark.parametrize(
    ("viewer", "owner"),
    [("proche", "admin"), ("admin", "proche"), ("proche", "autre")],
)
def test_deleting_the_card_of_another_account_is_refused_as_an_unknown_card(
    api: Api, world: World, sessions: dict[str, str], viewer: str, owner: str
) -> None:
    card = world.cards[owner]
    before = api.rows("SELECT * FROM cards ORDER BY id")
    refused = delete(api, sessions[viewer], card)
    unknown = delete(api, sessions[viewer], UNKNOWN_ID)
    assert_error(refused, 404, "not_found")
    assert_error(unknown, 404, "not_found")
    assert refused.json()["detail"] == f"Carte inconnue : {card}."
    assert refused.json()["detail"].replace(str(card), "N") == unknown.json()["detail"].replace(
        str(UNKNOWN_ID), "N"
    )
    assert api.rows("SELECT * FROM cards ORDER BY id") == before
    assert (folder_of(world, owner) / "livrable.md").is_file()


def test_the_owner_still_reads_the_card_after_a_refused_deletion_by_another_account(
    api: Api, world: World, sessions: dict[str, str]
) -> None:
    assert_error(delete(api, sessions["proche"], world.cards["admin"]), 404, "not_found")
    assert world.cards["admin"] in card_ids(send(api, sessions["admin"], "GET", "/api/cards"))


# --- un dossier qui ne s'efface pas : 204 et trace ERROR (question ouverte 9) ---


def test_a_folder_that_cannot_be_removed_still_gives_204_and_an_error_trace(
    api: Api,
    world: World,
    sessions: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    def refuse(self: LocalCardFiles, card_id: int) -> None:
        raise PermissionError("detail-interne-secret")

    monkeypatch.setattr(LocalCardFiles, "remove", refuse)
    card = world.cards["proche"]
    with caplog.at_level(logging.ERROR):
        response = delete(api, sessions["proche"], card)
    assert response.status_code == 204, f"{response.status_code} {response.text}"
    assert response.content == b""
    assert deleted_at(api, card) is not None
    assert card not in card_ids(send(api, sessions["proche"], "GET", "/api/cards"))
    errors = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert errors, "aucune trace ERROR pour le dossier resté sur le disque"
    assert any(r.exc_info for r in errors), "la trace ERROR doit porter la pile"


def test_an_unexpected_error_that_is_not_the_disk_still_gives_a_generic_500(
    api: Api,
    world: World,
    sessions: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    def boom(*_args: Any, **_kwargs: Any) -> Any:
        raise RuntimeError("detail-interne-secret")

    monkeypatch.setattr("app.kanban.board.Board.delete_card", boom)
    with caplog.at_level(logging.ERROR):
        response = delete(api, sessions["proche"], world.cards["proche"])
    assert response.status_code == 500, f"{response.status_code} {response.text}"
    assert response.json()["error"] == "internal_error"
    assert "detail-interne-secret" not in response.text
    assert (folder_of(world, "proche") / "livrable.md").is_file()


# --- le MCP ne supprime rien (critère 33, story 61) ---


@pytest.mark.factory_green_ok(reason="existant : le MCP n'a aucun outil de suppression")
def test_the_mcp_offers_no_tool_that_deletes_a_card(api: Api) -> None:
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
    response = api.client.post("/mcp", content=json.dumps(body), headers=MCP_HEADERS)
    names = {tool["name"] for tool in response.json()["result"]["tools"]}
    assert not {n for n in names if "delete" in n or "remove" in n}
    assert len(names) == 6
