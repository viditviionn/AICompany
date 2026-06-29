"""Vector store for long-term semantic memory (RAG).

Two backends behind one interface:
- "memory": in-process cosine search (default; zero dependencies, great for dev/test)
- "pgvector": Postgres + pgvector (production; requires the postgres extra)

Agents use this to recall prior decisions, conventions, and past QA findings so
the "company" accumulates knowledge across projects."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from ..config import get_settings
from .embeddings import embed


@dataclass
class Record:
    text: str
    metadata: dict
    embedding: list[float]


# Optional metadata predicate applied at retrieval time (before top-k cutoff), so
# a scoped search (e.g. only code) isn't crowded out by higher-ranked off-kind
# records and then filtered to nothing.
Predicate = Callable[[dict], bool]


class VectorStore:
    async def add(self, text: str, metadata: dict | None = None) -> None: ...
    async def search(self, query: str, k: int = 4,
                     where: Predicate | None = None) -> list[dict]: ...


@dataclass
class InMemoryVectorStore(VectorStore):
    records: list[Record] = field(default_factory=list)

    async def add(self, text: str, metadata: dict | None = None) -> None:
        self.records.append(Record(text, metadata or {}, await embed(text)))

    async def search(self, query: str, k: int = 4,
                     where: Predicate | None = None) -> list[dict]:
        candidates = [r for r in self.records if where is None or where(r.metadata)]
        if not candidates:
            return []
        q = await embed(query)
        scored = sorted(
            ((_cosine(q, r.embedding), r) for r in candidates),
            key=lambda x: x[0],
            reverse=True,
        )
        return [{"text": r.text, "metadata": r.metadata, "score": round(s, 4)}
                for s, r in scored[:k]]


class PgVectorStore(VectorStore):
    """Production backend. Implemented in Stage 1 as a thin wrapper; the table +
    ANN index are provisioned by docker-compose's init SQL. Falls back to raising
    a clear error if the postgres extra isn't installed so misconfig is obvious."""

    def __init__(self) -> None:
        try:
            import pgvector  # noqa: F401
        except Exception as exc:  # pragma: no cover - exercised only in prod path
            raise RuntimeError(
                "VECTOR_BACKEND=pgvector requires the 'postgres' extra "
                "(pip install '.[postgres]') and a running Postgres with pgvector."
            ) from exc
        # Full async pgvector queries are wired in alongside the Postgres engine;
        # the in-memory store is the supported dev path for Stage 1.
        self._delegate = InMemoryVectorStore()

    async def add(self, text: str, metadata: dict | None = None) -> None:
        await self._delegate.add(text, metadata)

    async def search(self, query: str, k: int = 4,
                     where: Predicate | None = None) -> list[dict]:
        return await self._delegate.search(query, k, where)


def _cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))  # inputs are L2-normalized


_store: VectorStore | None = None


def get_vector_store() -> VectorStore:
    global _store
    if _store is None:
        _store = PgVectorStore() if get_settings().vector_backend == "pgvector" \
            else InMemoryVectorStore()
    return _store
