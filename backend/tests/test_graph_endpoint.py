"""Regression: the /codebases/{id}/graph endpoint must persist & return edges.

This guards the exact bug where the API handler called create_codebase WITHOUT
passing result.edges, so ingestion logged edges but the endpoint returned 0."""

import os

from starlette.testclient import TestClient

from ai_company.api.main import app


def _repo(tmp_path):
    root = tmp_path / "proj"
    (root / "pkg").mkdir(parents=True)
    (root / "pkg" / "__init__.py").write_text("")
    (root / "pkg" / "core.py").write_text("VALUE = 1\n")
    (root / "pkg" / "app.py").write_text("from pkg.core import VALUE\n")
    (root / "pkg" / "util.py").write_text("from .core import VALUE\n")  # relative
    return str(root)


def test_graph_endpoint_returns_persisted_edges(tmp_path):
    with TestClient(app) as c:
        post = c.post("/codebases", json={"source": _repo(tmp_path), "name": "p"})
        assert post.status_code == 200
        cid = post.json()["id"]

        g = c.get(f"/codebases/{cid}/graph")
        assert g.status_code == 200
        data = g.json()
        # Both app.py (absolute) and util.py (relative) import core.py.
        pairs = {(e["src"], e["dst"]) for e in data["edges"]}
        assert ("pkg/app.py", "pkg/core.py") in pairs
        assert ("pkg/util.py", "pkg/core.py") in pairs
        assert data["stats"]["edges"] >= 2
        # core.py is the hub (2 dependents).
        assert data["stats"]["hubs"][0]["path"] == "pkg/core.py"
        assert data["stats"]["hubs"][0]["dependents"] == 2
