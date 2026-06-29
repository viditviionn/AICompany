"""Codebase knowledge graph — file-level import/dependency edges.

Extracts a dependency graph from an ingested repository so agents and humans can
reason about *structure*, not just retrieve text chunks. This is the lighter,
dependency-free cousin of Blitzy's knowledge graph: nodes are files, edges are
"file A imports file B" resolved within the repo.

Language support (stdlib only):
- Python  : `ast` — absolute and relative imports, resolved to in-repo modules
- JS/TS   : regex — import/require of relative paths, resolved to in-repo files

Unresolved/external imports (stdlib, third-party, bare packages) are recorded as
external dependencies (counted, not edged) so the graph stays in-repo and useful.
"""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field
from pathlib import Path

# Relative JS/TS import or require, capturing the path.
_JS_IMPORT = re.compile(
    r"""(?:import[^'"]*from\s*|import\s*|require\s*\(\s*)['"]([^'"]+)['"]""")
_JS_EXTS = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".vue", ".svelte")


@dataclass
class GraphEdge:
    src: str   # repo-relative path
    dst: str   # repo-relative path (in-repo target)
    kind: str = "import"


@dataclass
class CodeGraph:
    edges: list[GraphEdge] = field(default_factory=list)
    # path -> count of imports that resolved outside the repo (stdlib/3rd-party)
    external: dict[str, int] = field(default_factory=dict)

    def node_set(self) -> set[str]:
        nodes: set[str] = set()
        for e in self.edges:
            nodes.add(e.src)
            nodes.add(e.dst)
        return nodes


# ----------------------------------------------------------------- Python ----
def _py_module_index(paths: list[str]) -> dict[str, str]:
    """Map a Python dotted module name -> repo path, for resolution.

    e.g. 'pkg/sub/mod.py' is reachable as 'pkg.sub.mod' and (if __init__) 'pkg.sub'."""
    index: dict[str, str] = {}
    for p in paths:
        if not p.endswith(".py"):
            continue
        parts = p[:-3].split("/")
        if parts[-1] == "__init__":
            parts = parts[:-1]
        if parts:
            index[".".join(parts)] = p
    return index


def _resolve_py(name: str, index: dict[str, str]) -> str | None:
    """Resolve a dotted import to an in-repo path, trying progressively shorter
    prefixes (so `from pkg.mod import thing` resolves to pkg/mod.py)."""
    parts = name.split(".")
    for cut in range(len(parts), 0, -1):
        cand = ".".join(parts[:cut])
        if cand in index:
            return index[cand]
    return None


def _resolve_py_relative(importer: str, level: int, module: str,
                         index: dict[str, str]) -> str | None:
    """Resolve a relative import (e.g. `from ..memory.vector import x`) to an
    in-repo path, using the importing file's package location.

    level 1 = the importer's own package, level 2 = its parent, etc."""
    dir_parts = importer.split("/")[:-1]  # the importer's package dir, repo-relative
    drop = level - 1
    if drop > len(dir_parts):
        return None
    base = dir_parts[: len(dir_parts) - drop]
    full = base + (module.split(".") if module else [])
    if not full:
        return None
    return _resolve_py(".".join(full), index)


def _py_imports(text: str) -> list[tuple[int, str]]:
    """Return (level, dotted-name) candidates per import.

    level 0 = absolute, >=1 = relative. For `from X import a, b` we emit both the
    module X and each `X.a` candidate, so submodule imports like
    `from . import graph` resolve (the resolver's prefix-fallback collapses a
    symbol import like `from .m import thing` back to module `.m`)."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return []
    out: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out.extend((0, a.name) for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            if mod:
                out.append((node.level, mod))
            for a in node.names:
                out.append((node.level, f"{mod}.{a.name}" if mod else a.name))
    return out


# ------------------------------------------------------------------- JS/TS ----
def _resolve_js(spec: str, importer: str, paths: set[str]) -> str | None:
    """Resolve a relative JS/TS import spec to an in-repo file."""
    if not spec.startswith("."):
        return None  # bare package -> external
    base = _normalize((Path(importer).parent / spec).as_posix())
    candidates = [base] + [base + e for e in _JS_EXTS] + \
        [f"{base}/index{e}" for e in _JS_EXTS]
    for c in candidates:
        if c in paths:
            return c
    return None


def _normalize(p: str) -> str:
    """Collapse ./ and ../ segments in a posix path."""
    out: list[str] = []
    for seg in p.split("/"):
        if seg in ("", "."):
            continue
        if seg == "..":
            if out:
                out.pop()
        else:
            out.append(seg)
    return "/".join(out)


def _js_imports(text: str) -> list[str]:
    return _JS_IMPORT.findall(text)


# ------------------------------------------------------------------- build ----
def build_graph(files: dict[str, str]) -> CodeGraph:
    """Build a file-level import graph from {repo_path: file_text}."""
    graph = CodeGraph()
    paths = set(files)
    py_index = _py_module_index(list(paths))

    for path, text in files.items():
        ext = Path(path).suffix.lower()
        if ext == ".py":
            for level, module in _py_imports(text):
                if level == 0:
                    target = _resolve_py(module, py_index)
                else:
                    target = _resolve_py_relative(path, level, module, py_index)
                if target and target != path:
                    graph.edges.append(GraphEdge(path, target))
                else:
                    graph.external[path] = graph.external.get(path, 0) + 1
        elif ext in _JS_EXTS:
            for spec in _js_imports(text):
                target = _resolve_js(spec, path, paths)
                if target and target != path:
                    graph.edges.append(GraphEdge(path, target))
                else:
                    graph.external[path] = graph.external.get(path, 0) + 1

    # De-duplicate edges.
    seen: set[tuple[str, str]] = set()
    unique: list[GraphEdge] = []
    for e in graph.edges:
        key = (e.src, e.dst)
        if key not in seen:
            seen.add(key)
            unique.append(e)
    graph.edges = unique
    return graph


def graph_stats(graph: CodeGraph, files: list[str]) -> dict:
    """Summary metrics for the Architecture view."""
    indeg: dict[str, int] = {}
    for e in graph.edges:
        indeg[e.dst] = indeg.get(e.dst, 0) + 1
    # Most-depended-on files (hubs) are the architectural core.
    hubs = sorted(indeg.items(), key=lambda kv: kv[1], reverse=True)[:10]
    return {
        "files": len(files),
        "edges": len(graph.edges),
        "hubs": [{"path": p, "dependents": n} for p, n in hubs],
        "orphans": sorted(set(files) - graph.node_set())[:50],
    }
