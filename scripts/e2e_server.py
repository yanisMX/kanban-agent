"""Serveur de bout en bout léger : vrai serveur, faux vérificateur, HTTPS local.

Usage : `uv run python scripts/e2e_server.py [--dist web/dist] [--work <dossier>]`, puis
`node web/e2e/capture.mjs <dossier>`. Ce script n'entre jamais dans l'image de production : il
accepte un jeton de test fixe, donc il écoute `127.0.0.1` seulement (I21). `/mcp` est ouvert avec
un jeton fixe et connu (`KANBAN_TOKEN_USER`) : acceptable parce que l'écoute reste locale et que le
Dockerfile ne copie pas `scripts/`.
"""

import argparse
import asyncio
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path

import uvicorn
from starlette.applications import Starlette

# Lancé comme `python scripts/e2e_server.py`, le dossier du dépôt n'est pas encore sur le chemin.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.identity.ports import IdentityError  # noqa: E402
from app.kanban.model import VerifiedIdentity  # noqa: E402
from app.kanban.sqlite_store import open_board  # noqa: E402
from app.orchestrator.ports import AgentOutcome, AgentRequest  # noqa: E402
from app.server import create_app  # noqa: E402

HOST = "127.0.0.1"
PORT = 8443
DOMAIN = f"{HOST}:{PORT}"
TEST_TOKEN = "e2e-token"
ADMIN_EMAIL = "admin@example.org"
ACTOR = "user"
PARAMS = {
    "task_type": "benchmark",
    "subject": "Hébergeurs VPS européens",
    "goal": "Choisir un hébergeur",
    "audience": "Équipe technique",
    "depth": "summary",
    "output_format": "md",
}
# (statut final, nombre de cartes) ; « failed » : trois rejets de suite (Échec).
LAYOUT = (
    ("todo", 8),
    ("needs_info", 4),
    ("in_progress", 5),
    ("in_review", 5),
    ("done", 6),
    ("failed", 2),
)


class FakeVerifier:
    """Accepte le seul jeton de test."""

    async def verify(self, id_token: str) -> VerifiedIdentity:
        if id_token != TEST_TOKEN:
            raise IdentityError("Jeton d'identité invalide.")
        return VerifiedIdentity(uid="uid-e2e", email=ADMIN_EMAIL, email_verified=True)


class InertRunner:
    """Runner qui ne rend jamais : aucun agent ne tourne.

    L'orchestrateur prend tout de même les cartes « En cours » ; chaque exécution est coupée à son
    délai (60 s pour le tri) et la carte passe en Échec : l'état semé change après environ une minute.
    """

    async def run(self, request: AgentRequest) -> AgentOutcome:
        await asyncio.Event().wait()
        raise AssertionError("inatteignable")


def _path(final: str) -> list[str]:
    cycle = ["in_progress", "in_review"]
    return {
        "todo": [],
        "needs_info": ["in_progress", "needs_info"],
        "in_progress": ["in_progress"],
        "in_review": cycle,
        "done": [*cycle, "done"],
        "failed": [*cycle * 3, "in_progress"],
    }[final]


def _seed(database: Path) -> None:
    board = open_board(database, admin_email=ADMIN_EMAIL)
    try:
        owner = board.accounts.admin().id
        number = 0
        for final, count in LAYOUT:
            for _ in range(count):
                number += 1
                card = board.create_card(
                    ACTOR,
                    {
                        "role": "report",
                        "title": f"Carte {number} : {final}",
                        "description": "Carte de démonstration du bout en bout.",
                        "params": PARAMS,
                    },
                    owner=owner,
                )
                for status in _path(final):
                    board.move_card(ACTOR, card.id, status, owner=owner)
    finally:
        board.close()


def build_app(work: Path, dist: Path) -> Starlette:
    """Vrai serveur : base dans `work`, 30 cartes semées par le cœur, faux vérificateur."""
    work.mkdir(parents=True, exist_ok=True)
    database = work / "kanban.db"
    if database.exists():
        raise FileExistsError(f"{database} existe déjà : le semis de 30 cartes exige une base neuve.")
    _seed(database)
    env = {
        "KANBAN_TOKEN_USER": "e2e-mcp-token-" + "0" * 20,
        "KANBAN_DB": str(database),
        "WORK_ROOT": str(work / "files"),
        "DOMAIN": DOMAIN,
        "ADMIN_EMAIL": ADMIN_EMAIL,
        "FIREBASE_PROJECT_ID": "kanban-e2e",
        "FIREBASE_API_KEY": "cle-firebase-de-test",
        "WEB_DIST": str(dist),
    }
    return create_app(env, runner=InertRunner(), verifier=FakeVerifier())


def _certificate(folder: Path) -> tuple[Path, Path]:
    cert, key = folder / "cert.pem", folder / "key.pem"
    subprocess.run(
        [
            "openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
            "-subj", f"/CN={HOST}", "-addext", f"subjectAltName=IP:{HOST}",
            "-keyout", str(key), "-out", str(cert),
        ],
        check=True,
        capture_output=True,
    )  # fmt: skip
    return cert, key


def main(argv: Sequence[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default=HOST)
    parser.add_argument("--dist", type=Path, default=Path("web/dist"))
    parser.add_argument("--work", type=Path, default=None)
    args = parser.parse_args(list(argv))
    if args.host != HOST:
        print(f"Refusé : ce serveur écoute {HOST} seulement (jeton de test).", file=sys.stderr)
        return 2
    with tempfile.TemporaryDirectory() as scratch:
        folder = Path(scratch)
        cert, key = _certificate(folder)
        app = build_app(args.work or folder / "work", args.dist)
        uvicorn.run(app, host=HOST, port=PORT, ssl_certfile=str(cert), ssl_keyfile=str(key))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
