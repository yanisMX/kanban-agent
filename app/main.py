"""API autour du Claude Agent SDK — v2 : streaming + interface web.

Routes :
  GET  /                              -> l'interface web (fichier statique, sans secret)
  GET  /health                        -> vérification que le service tourne
  POST /run                           -> lance un agent, renvoie le résultat à la fin (JSON)
  POST /run/stream                    -> lance un agent, renvoie les événements AU FIL DE L'EAU
  GET  /jobs/{job_id}/files/{path}    -> lit un fichier produit par l'agent

Toutes les routes sauf / et /health exigent : Authorization: Bearer <AGENT_TOKEN>
"""

import asyncio
import json
import os
import re
import secrets
import uuid
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    ResultMessage,
    SystemMessage,
    TextBlock,
    ToolResultBlock,
    ToolUseBlock,
    UserMessage,
    query,
)
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse, PlainTextResponse, StreamingResponse
from pydantic import BaseModel, Field

AGENT_TOKEN = os.environ["AGENT_TOKEN"]  # obligatoire : le service refuse de démarrer sans
WORK_ROOT = Path(os.environ.get("WORK_ROOT", "/work"))
MAX_TURNS = int(os.environ.get("MAX_TURNS", "20"))
MAX_BUDGET_USD = float(os.environ.get("MAX_BUDGET_USD", "0.50"))  # plafond de dépense par tâche
MODEL = os.environ.get("MODEL") or None  # vide = modèle par défaut du SDK

STATIC_DIR = Path(__file__).parent / "static"
JOB_ID_RE = re.compile(r"^[0-9a-f]{12}$")
MAX_TOOL_OUTPUT = 2000  # on tronque les sorties d'outils envoyées au navigateur
MAX_FILE_BYTES = 200_000  # taille max d'un fichier lisible via l'API
HEARTBEAT_SECONDS = 15  # au-delà de ce silence, on envoie ": ping" pour garder la connexion vivante

app = FastAPI(title="Mon agent Claude")


# ---------------------------------------------------------------- sécurité ---


def require_token(authorization: str = Header(default="")) -> None:
    # compare_digest : comparaison en temps constant, pour ne pas laisser deviner
    # le token caractère par caractère en mesurant le temps de réponse.
    if not secrets.compare_digest(authorization, f"Bearer {AGENT_TOKEN}"):
        raise HTTPException(status_code=401, detail="Token invalide")


class Task(BaseModel):
    prompt: str = Field(min_length=1, max_length=10_000)
    # Budget souhaité par le client (optionnel). Pydantic vérifie seulement la FORME
    # (nombre > 0, sinon 422) ; le PLAFOND est appliqué côté serveur dans effective_budget().
    max_budget_usd: float | None = Field(gt=0, default=None)


# ------------------------------------------------------------ agent commun ---


def new_job() -> tuple[str, Path]:
    """Un dossier par tâche : les tâches ne se marchent pas dessus."""
    job_id = uuid.uuid4().hex[:12]
    workdir = WORK_ROOT / job_id
    workdir.mkdir(parents=True)
    return job_id, workdir


def effective_budget(requested: float | None) -> float:
    """Budget réellement accordé : jamais plus que MAX_BUDGET_USD.

    On ne fait jamais confiance au client : il peut demander moins que la limite,
    pas plus. Sans demande (None), on applique la limite du serveur.
    """
    if requested is None:
        return MAX_BUDGET_USD
    return min(requested, MAX_BUDGET_USD)


# Variables de jetons masquées à l'agent. Duplique app/kanban/guard.py (contrat d'import).
_HIDDEN_TOKEN_VARIABLES = (
    "AGENT_TOKEN",
    "KANBAN_TOKEN_USER",
    "KANBAN_TOKEN_TRIAGE",
    "KANBAN_TOKEN_WORKER",
    "KANBAN_TOKEN_REVIEWER",
)


def agent_options(workdir: Path, requested_budget: float | None = None) -> ClaudeAgentOptions:
    return ClaudeAgentOptions(
        cwd=str(workdir),
        model=MODEL,
        max_turns=MAX_TURNS,
        max_budget_usd=effective_budget(requested_budget),
        # Outils autorisés sans confirmation. Les autres (WebFetch, etc.) sont refusés.
        allowed_tools=["Read", "Write", "Edit", "Glob", "Grep", "Bash"],
        # Ignore tout CLAUDE.md / settings présents sur le serveur : comportement prévisible
        setting_sources=[],
        # Le SDK fusionne os.environ puis options.env : "" masque la variable.
        env={name: "" for name in _HIDDEN_TOKEN_VARIABLES},
        system_prompt=(
            "Tu es un agent qui travaille uniquement dans ton dossier courant. "
            "Ne lis ni n'écris jamais en dehors. Réponds en français."
        ),
    )


def list_files(workdir: Path) -> list[str]:
    return sorted(str(p.relative_to(workdir)) for p in workdir.rglob("*") if p.is_file())


# ------------------------------------------------------------------ routes ---


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health")
def health() -> dict[str, bool]:
    return {"ok": True}


@app.post("/run", dependencies=[Depends(require_token)])
async def run(task: Task) -> dict[str, Any]:
    """Version « tout à la fin » : pratique avec curl ou depuis un script."""
    job_id, workdir = new_job()
    result: ResultMessage | None = None
    try:
        async for msg in query(prompt=task.prompt, options=agent_options(workdir, task.max_budget_usd)):
            if isinstance(msg, ResultMessage):
                result = msg
    except Exception as e:  # limite de tours/budget atteinte, CLI qui plante...
        if result is None:
            raise HTTPException(status_code=500, detail=f"Échec de l'agent : {e}") from e

    return {
        "job_id": job_id,
        "status": result.subtype if result else "unknown",  # success, error_max_turns...
        "result": result.result if result else None,
        "cost_usd": result.total_cost_usd if result else None,
        "turns": result.num_turns if result else None,
        "files": list_files(workdir),
    }


# --------------------------------------------------------------- streaming ---
#
# Le SDK nous donne des objets Python (AssistantMessage, UserMessage...).
# On les traduit en petits dictionnaires simples, puis on les envoie au
# navigateur au format SSE (Server-Sent Events) :
#
#     event: tool_use
#     data: {"name": "Bash", "input": {"command": "python premiers.py"}}
#     <ligne vide = fin de l'événement>
#
# Chaque événement part dès qu'il est prêt : le navigateur voit l'agent travailler.


def sse(event: str, data: dict[str, Any]) -> str:
    """Formate un événement SSE. ensure_ascii=False garde les accents lisibles."""
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def tool_result_text(content: Any) -> str:
    """Le contenu d'un résultat d'outil peut être une chaîne ou une liste de blocs."""
    if content is None:
        return ""
    if isinstance(content, str):
        text = content
    else:
        parts = [c.get("text", "") for c in content if isinstance(c, dict)]
        text = "\n".join(parts)
    if len(text) > MAX_TOOL_OUTPUT:
        text = text[:MAX_TOOL_OUTPUT] + f"\n… ({len(text) - MAX_TOOL_OUTPUT} caractères tronqués)"
    return text


def to_events(msg: Any) -> list[tuple[str, dict[str, Any]]]:
    """Traduit UN message du SDK en zéro, un ou plusieurs événements pour le navigateur."""
    events: list[tuple[str, dict[str, Any]]] = []

    if isinstance(msg, SystemMessage) and msg.subtype == "init":
        events.append(("init", {"model": msg.data.get("model")}))

    elif isinstance(msg, AssistantMessage):
        # Ce que Claude « dit » ou « fait » : du texte et/ou des appels d'outils
        for block in msg.content:
            if isinstance(block, TextBlock) and block.text.strip():
                events.append(("text", {"text": block.text}))
            elif isinstance(block, ToolUseBlock):
                events.append(("tool_use", {"id": block.id, "name": block.name, "input": block.input}))

    elif isinstance(msg, UserMessage) and isinstance(msg.content, list):
        # Côté « user » arrivent les RÉSULTATS des outils exécutés par le CLI
        for block in msg.content:
            if isinstance(block, ToolResultBlock):
                events.append(
                    (
                        "tool_result",
                        {
                            "tool_use_id": block.tool_use_id,
                            "content": tool_result_text(block.content),
                            "is_error": bool(block.is_error),
                        },
                    )
                )

    elif isinstance(msg, ResultMessage):
        events.append(
            (
                "result",
                {
                    "status": msg.subtype,
                    "result": msg.result,
                    "cost_usd": msg.total_cost_usd,
                    "turns": msg.num_turns,
                    "duration_ms": msg.duration_ms,
                },
            )
        )

    return events


@app.post("/run/stream", dependencies=[Depends(require_token)])
async def run_stream(task: Task) -> StreamingResponse:
    job_id, workdir = new_job()

    # Deux tâches qui communiquent par une file (Queue) :
    #   - le PRODUCTEUR (pump_agent) lit les messages de l'agent et les dépose dans la file ;
    #   - le CONSOMMATEUR (event_stream) les reprend et les envoie au navigateur.
    # Pourquoi ? Pour pouvoir attendre « un message OU 15 s » sans jamais interrompre l'agent :
    # si le délai expire, on annule seulement l'attente sur la file (queue.get), ce qui ne perd
    # rien. L'agent, lui, continue tranquillement dans sa propre tâche.
    queue: asyncio.Queue[Any] = asyncio.Queue()
    DONE = object()  # « sentinelle » : un objet unique qui signifie « l'agent a fini »

    async def pump_agent() -> None:
        try:
            async for msg in query(
                prompt=task.prompt, options=agent_options(workdir, task.max_budget_usd)
            ):
                queue.put_nowait(msg)
        except Exception as e:
            queue.put_nowait(e)  # on transmet l'erreur au consommateur au lieu de la perdre
        finally:
            queue.put_nowait(DONE)

    async def event_stream() -> AsyncIterator[str]:
        # Un générateur asynchrone : chaque `yield` envoie un morceau au navigateur
        yield sse("job", {"job_id": job_id})
        got_result = False
        producer = asyncio.create_task(pump_agent())
        try:
            while True:
                try:
                    item = await asyncio.wait_for(queue.get(), timeout=HEARTBEAT_SECONDS)
                except TimeoutError:
                    # Silence de l'agent : un COMMENTAIRE SSE (ligne qui commence par « : »).
                    # Le navigateur l'ignore, mais les proxys voient passer des octets.
                    yield ": ping\n\n"
                    continue
                if item is DONE:
                    break
                if isinstance(item, Exception):
                    if not got_result:
                        yield sse("error", {"message": str(item)})
                    continue  # le DONE suit toujours, c'est lui qui termine la boucle
                for event, data in to_events(item):
                    got_result = got_result or event == "result"
                    yield sse(event, data)
        finally:
            # Si le client se déconnecte, FastAPI annule ce générateur : on arrête aussi l'agent,
            # sinon il continuerait à tourner (et à dépenser) pour personne.
            producer.cancel()
        # Toujours en dernier : la liste des fichiers produits
        yield sse("files", {"job_id": job_id, "files": list_files(workdir)})
        yield sse("done", {})

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ------------------------------------------------------- lecture fichiers ---


@app.get(
    "/jobs/{job_id}/files/{file_path:path}",
    dependencies=[Depends(require_token)],
    response_model=None,
)
def read_job_file(job_id: str, file_path: str) -> FileResponse | PlainTextResponse:
    if not JOB_ID_RE.match(job_id):
        raise HTTPException(status_code=400, detail="job_id invalide")
    workdir = (WORK_ROOT / job_id).resolve()
    target = (workdir / file_path).resolve()
    # Protection « path traversal » : sans ce test, une requête vers
    # /jobs/<id>/files/../../etc/passwd lirait des fichiers hors du dossier du job.
    if not target.is_relative_to(workdir) or not target.is_file():
        raise HTTPException(status_code=404, detail="Fichier introuvable")
    if target.stat().st_size > MAX_FILE_BYTES:
        raise HTTPException(status_code=413, detail="Fichier trop gros pour l'aperçu")
    return PlainTextResponse(target.read_text(errors="replace"))
