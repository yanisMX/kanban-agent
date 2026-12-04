"""Sondes du pare-feu de sortie, lancées dans le conteneur agent (bibliothèque standard seule)."""

from collections.abc import Callable, Mapping, Sequence


def probe_sortie(
    proxy: tuple[str, int],
    *,
    host: str = "www.googleapis.com",
    port: int = 443,
    path: str = "/robot/v1/metadata/x509/securetoken@system.gserviceaccount.com",
    tls: bool = True,
    timeout: float = 5.0,
) -> dict[str, object]:
    raise NotImplementedError


def probe_metadonnees(
    proxy: tuple[str, int],
    *,
    direct: tuple[str, int] = ("169.254.169.254", 80),
    via_proxy: tuple[str, int] = ("169.254.169.254", 443),
    timeout: float = 3.0,
) -> dict[str, object]:
    raise NotImplementedError


def probe_dns(
    *, name: str = "example.com", resolve: Callable[..., object] | None = None
) -> dict[str, object]:
    raise NotImplementedError


def build_probes(mode: str, proxy: tuple[str, int]) -> dict[str, Callable[[], dict[str, object]]]:
    raise NotImplementedError


def main(
    argv: Sequence[str],
    env: Mapping[str, str],
    *,
    probes: dict[str, Callable[[], dict[str, object]]] | None = None,
) -> int:
    raise NotImplementedError
