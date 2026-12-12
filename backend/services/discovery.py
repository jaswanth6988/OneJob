"""Read-only discovery extension point for future agents and MCP clients."""
from dataclasses import dataclass
from typing import Protocol
from backend.connectors.base import BaseJobConnector


@dataclass(frozen=True)
class SearchTarget:
    roles: tuple[str, ...]
    location: str | None


class DiscoveryProvider(Protocol):
    def connectors(self, target: SearchTarget) -> list[BaseJobConnector]:
        """Return source adapters for this search. Fetching happens inside the worker."""
        ...


# Register trusted adapters in code. No MCP process or remote agent runs by default.
PROVIDERS: tuple[DiscoveryProvider, ...] = ()


def extra_sources(target: SearchTarget):
    for provider in PROVIDERS:
        yield from provider.connectors(target)
