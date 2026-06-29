"""Knowledge graph: dependency extraction, persistence, and the graph endpoint."""

from pathlib import Path

from ai_company.memory.db import get_session, init_db
from ai_company.memory.repository import Repository
from ai_company.tools.graph import build_graph, graph_stats
from ai_company.tools.ingest import ingest_codebase


def test_python_import_edges_resolve_in_repo():
    files = {
        "pkg/__init__.py": "",
        "pkg/a.py": "from pkg.b import thing\nimport pkg.c\n",
        "pkg/b.py": "import os\n",  # external -> no edge
        "pkg/c.py": "x = 1\n",
    }
    g = build_graph(files)
    pairs = {(e.src, e.dst) for e in g.edges}
    assert ("pkg/a.py", "pkg/b.py") in pairs
    assert ("pkg/a.py", "pkg/c.py") in pairs
    # os is stdlib -> recorded as external, not an edge.
    assert g.external.get("pkg/b.py", 0) >= 1
    assert all(dst.startswith("pkg/") for _, dst in pairs)


def test_js_relative_import_edges():
    files = {
        "src/index.ts": "import { f } from './util';\nimport React from 'react';\n",
        "src/util.ts": "export const f = 1;\n",
    }
    g = build_graph(files)
    pairs = {(e.src, e.dst) for e in g.edges}
    assert ("src/index.ts", "src/util.ts") in pairs   # relative resolved
    # 'react' is a bare package -> external, no edge.
    assert g.external.get("src/index.ts", 0) >= 1


def test_edges_are_deduped_and_no_self_loops():
    files = {"a.py": "import b\nimport b\n", "b.py": "x=1\n"}
    g = build_graph(files)
    assert [(e.src, e.dst) for e in g.edges] == [("a.py", "b.py")]


def test_python_relative_imports_resolve():
    # Mirrors how real packages import (e.g. ai_company itself).
    files = {
        "pkg/__init__.py": "",
        "pkg/tools/__init__.py": "",
        "pkg/tools/ingest.py": "from ..memory.vector import store\nfrom . import graph\n",
        "pkg/tools/graph.py": "x = 1\n",
        "pkg/memory/__init__.py": "",
        "pkg/memory/vector.py": "store = 1\n",
    }
    g = build_graph(files)
    pairs = {(e.src, e.dst) for e in g.edges}
    assert ("pkg/tools/ingest.py", "pkg/memory/vector.py") in pairs  # `..memory.vector`
    assert ("pkg/tools/ingest.py", "pkg/tools/graph.py") in pairs    # `. import graph`


def test_graph_stats_identifies_hubs():
    files = {
        "core.py": "x=1\n",
        "a.py": "import core\n",
        "b.py": "import core\n",
    }
    g = build_graph(files)
    stats = graph_stats(g, list(files))
    assert stats["edges"] == 2
    assert stats["hubs"][0]["path"] == "core.py"
    assert stats["hubs"][0]["dependents"] == 2


async def test_ingest_persists_graph(tmp_path):
    repo_dir = tmp_path / "proj"
    (repo_dir / "pkg").mkdir(parents=True)
    (repo_dir / "pkg" / "__init__.py").write_text("")
    (repo_dir / "pkg" / "core.py").write_text("VALUE = 42\n")
    (repo_dir / "pkg" / "app.py").write_text("from pkg.core import VALUE\n")

    await init_db()
    result = await ingest_codebase(str(repo_dir), name="proj")
    assert any((e.src, e.dst) == ("pkg/app.py", "pkg/core.py") for e in result.edges)

    async with get_session() as session:
        r = Repository(session)
        cb = await r.create_codebase(result.name, result.source, result.files,
                                     result.total_bytes, result.edges)
        edges = await r.codebase_edges(cb.id)
        assert any(e.src == "pkg/app.py" and e.dst == "pkg/core.py" for e in edges)
