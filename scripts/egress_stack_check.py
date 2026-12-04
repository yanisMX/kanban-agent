"""Pilote CI du pare-feu de sortie : sondes dans le conteneur agent, logs du proxy, arrêt du proxy."""

from collections.abc import Callable, Sequence
from typing import Protocol


class Stack(Protocol):
    def probe(self, mode: str) -> dict[str, dict[str, object]]: ...

    def logs(self) -> str: ...

    def stop(self) -> None: ...

    def start(self) -> None: ...


class ComposeStack:
    def __init__(
        self, run: Callable[[Sequence[str], str | None], tuple[int, str]] | None = None
    ) -> None:
        raise NotImplementedError

    def probe(self, mode: str) -> dict[str, dict[str, object]]:
        raise NotImplementedError

    def logs(self) -> str:
        raise NotImplementedError

    def stop(self) -> None:
        raise NotImplementedError

    def start(self) -> None:
        raise NotImplementedError


def check_stack(stack: Stack) -> list[str]:
    raise NotImplementedError


def main(argv: Sequence[str], *, stack: Stack | None = None) -> int:
    raise NotImplementedError
