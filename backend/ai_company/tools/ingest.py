"""Codebase ingestion — the basis for brownfield work.

Walks a local directory (or clones a git URL into a temp dir), filters by
extension and an optional `.aicompanyignore`, chunks each text file, embeds the
chunks into the vector store tagged with the codebase id + path, and persists a
file index. This is what lets engineers and the Q&A agent retrieve relevant
*existing* code — the capability that turns the system from greenfield-only into
a brownfield-capable platform.

Dependency-free: uses the existing embeddings/vector layer; git cloning uses the
`git` CLI when a URL is given, otherwise a local path is read directly."""

from __future__ import annotations

import asyncio
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from ..memory.vector import get_vector_store
from ..observability.logging import get_logger
from .graph import GraphEdge, build_graph

log = get_logger(__name__)

# Text/code extensions we index. Binary and lockfiles are skipped.
CODE_EXTS = {
    ".py", ".js", ".ts", ".tsx", ".jsx", ".go", ".rs", ".java", ".rb", ".php",
    ".c", ".h", ".cpp", ".hpp", ".cs", ".kt", ".swift", ".scala", ".sh",
    ".sql", ".html", ".css", ".scss", ".vue", ".svelte",
    ".md", ".rst", ".txt", ".toml", ".yaml", ".yml", ".json", ".ini", ".cfg",
}
# Directories never worth indexing.
SKIP_DIRS = {
    ".git", "node_modules", ".venv", "venv", "__pycache__", ".next", "dist",
    "build", ".pytest_cache", ".ruff_cache", "target", ".idea", ".vscode",
    "vendor", ".mypy_cache", "coverage", ".tox", "egg-info",
}
MAX_FILE_BYTES = 200_000      # skip very large files (generated/minified)
CHUNK_CHARS = 1_500           # ~ a few hundred tokens per embedded chunk
MAX_FILES = 2_000             # safety cap for a single ingest


@dataclass
class IngestedFile:
    path: str
    language: str
    size_bytes: int
    summary: str
    chunks: int


@dataclass
class IngestResult:
    name: str
    source: str
    files: list[IngestedFile] = field(default_factory=list)
    edges: list[GraphEdge] = field(default_factory=list)
    total_bytes: int = 0
    skipped: int = 0

    @property
    def file_count(self) -> int:
        return len(self.files)


def _language(path: Path) -> str:
    return path.suffix.lstrip(".") or "text"


def _load_ignore(root: Path) -> list[str]:
    """Read `.aicompanyignore` (gitignore-ish: plain path-substring patterns)."""
    f = root / ".aicompanyignore"
    if not f.exists():
        return []
    return [ln.strip() for ln in f.read_text().splitlines()
            if ln.strip() and not ln.startswith("#")]


def _ignored(rel: str, patterns: list[str]) -> bool:
    return any(pat in rel for pat in patterns)


def _iter_files(root: Path, patterns: list[str]):
    for p in sorted(root.rglob("*")):
        if p.is_dir():
            continue
        if any(part in SKIP_DIRS for part in p.parts):
            continue
        if p.suffix.lower() not in CODE_EXTS:
            continue
        rel = str(p.relative_to(root))
        if _ignored(rel, patterns):
            continue
        yield p, rel


def _chunk(text: str, size: int = CHUNK_CHARS):
    for i in range(0, len(text), size):
        yield text[i:i + size]


async def _resolve_source(source: str) -> tuple[Path, tempfile.TemporaryDirectory | None]:
    """Return a local root for `source`. Clones git URLs into a temp dir."""
    if source.startswith(("http://", "https://", "git@")) or source.endswith(".git"):
        tmp = tempfile.TemporaryDirectory(prefix="aico-ingest-")
        proc = await asyncio.create_subprocess_exec(
            "git", "clone", "--depth", "1", source, tmp.name,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
        )
        out, _ = await proc.communicate()
        if proc.returncode != 0:
            tmp.cleanup()
            raise RuntimeError(f"git clone failed: {out.decode()[-300:]}")
        return Path(tmp.name), tmp
    root = Path(source).expanduser().resolve()
    if not root.exists() or not root.is_dir():
        raise FileNotFoundError(f"not a directory: {source}")
    return root, None


async def ingest_codebase(source: str, name: str = "") -> IngestResult:
    """Walk/clone `source`, embed its files, and return an index.

    The caller persists the IngestResult (see Repository.create_codebase) and the
    vector store now holds per-chunk embeddings tagged {kind:'code', codebase, path}."""
    root, tmp = await _resolve_source(source)
    try:
        patterns = _load_ignore(root)
        store = get_vector_store()
        result = IngestResult(name=name or root.name, source=source)
        contents: dict[str, str] = {}  # repo_path -> text, for graph extraction

        for path, rel in _iter_files(root, patterns):
            try:
                size = path.stat().st_size
                if size > MAX_FILE_BYTES:
                    result.skipped += 1
                    continue
                text = path.read_text(errors="ignore")
            except Exception:
                result.skipped += 1
                continue
            if not text.strip():
                continue

            n_chunks = 0
            for idx, chunk in enumerate(_chunk(text)):
                await store.add(chunk, {"kind": "code", "codebase": result.name,
                                        "path": rel, "chunk": idx})
                n_chunks += 1

            summary = " ".join(text.split())[:200]
            result.files.append(IngestedFile(
                path=rel, language=_language(path), size_bytes=size,
                summary=summary, chunks=n_chunks))
            contents[rel] = text
            result.total_bytes += size
            if result.file_count >= MAX_FILES:
                log.warning("ingest_cap_reached", limit=MAX_FILES, source=source)
                break

        # Build the file-level dependency graph from the collected sources.
        result.edges = build_graph(contents).edges

        log.info("ingest_complete", source=source, files=result.file_count,
                 edges=len(result.edges), skipped=result.skipped,
                 bytes=result.total_bytes)
        return result
    finally:
        if tmp is not None:
            tmp.cleanup()


async def search_code(query: str, codebase: str | None = None, k: int = 6) -> list[dict]:
    """Retrieve relevant code chunks (optionally scoped to one codebase).

    Filtering happens at retrieval (via the store's `where` predicate) so code
    chunks aren't crowded out of the top-k by higher-ranked non-code memory
    (research briefs, plans) and then filtered to nothing."""
    def is_code(meta: dict) -> bool:
        if meta.get("kind") != "code":
            return False
        return codebase is None or meta.get("codebase") == codebase

    return await get_vector_store().search(query, k=k, where=is_code)
