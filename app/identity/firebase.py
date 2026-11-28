"""Adaptateur Firebase : seul module qui importe `jwt`, `cryptography` et `httpx` (ticket 02)."""

from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Any


class KeysResponse:
    def __init__(self, body: bytes, cache_control: str | None = None) -> None: ...


class FirebaseVerifier:
    def __init__(
        self,
        project_id: str,
        *,
        fetch_keys: Callable[[], Awaitable[KeysResponse]] | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None: ...

    async def verify(self, id_token: str) -> Any:
        raise NotImplementedError
