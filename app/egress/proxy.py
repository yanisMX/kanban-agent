import asyncio
from collections.abc import Awaitable, Callable
from datetime import datetime


async def start_proxy(
    host: str,
    port: int,
    *,
    resolve: Callable[[str, int], Awaitable[list[str]]] | None = None,
    connect: Callable[[str, int], Awaitable[tuple[asyncio.StreamReader, asyncio.StreamWriter]]]
    | None = None,
    log: Callable[[str], None] | None = None,
    clock: Callable[[], datetime] | None = None,
) -> asyncio.Server:
    raise NotImplementedError


def main() -> None:
    raise NotImplementedError
