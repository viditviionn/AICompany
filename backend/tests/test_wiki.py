"""Auto-Wiki: generation from codebase facts, persistence, and the endpoints."""

from starlette.testclient import TestClient

from ai_company.api.main import app
from ai_company.llm.factory import get_llm
from ai_company.agents.wiki import WikiAgent, PAGES


class _F:
    """Minimal CodeFile stand-in for the agent unit test."""
    def __init__(self, path, language="py", summary=""):
        self.path = path
        self.language = language
        self.summary = summary


async def test_wiki_agent_generates_all_pages():
    files = [
        _F("pkg/core.py", "py", "core logic"),
        _F("pkg/api.py", "py", "http api"),
        _F("README.md", "md", "the project readme"),
    ]
    hubs = [{"path": "pkg/core.py", "dependents": 2}]
    pages = await WikiAgent(get_llm()).generate("demo", files, hubs)
    assert [p["slug"] for p in pages] == [slug for slug, _, _ in PAGES]
    assert all(p["content"].strip() for p in pages)


def _repo(tmp_path):
    root = tmp_path / "proj"
    (root / "pkg").mkdir(parents=True)
    (root / "pkg" / "__init__.py").write_text("")
    (root / "pkg" / "core.py").write_text("VALUE = 1\n")
    (root / "pkg" / "app.py").write_text("from pkg.core import VALUE\n")
    return str(root)


def test_wiki_endpoints_generate_persist_and_read(tmp_path):
    with TestClient(app) as c:
        cid = c.post("/codebases", json={"source": _repo(tmp_path), "name": "p"}).json()["id"]

        # Before generation: empty.
        assert c.get(f"/codebases/{cid}/wiki").json() == []

        gen = c.post(f"/codebases/{cid}/wiki")
        assert gen.status_code == 200
        slugs = {p["slug"] for p in gen.json()}
        assert {"overview", "architecture", "modules"} <= slugs

        # Persisted and readable; regeneration replaces, not duplicates.
        read = c.get(f"/codebases/{cid}/wiki").json()
        assert len(read) == 3
        again = c.post(f"/codebases/{cid}/wiki").json()
        assert len(again) == 3


def test_wiki_404_for_unknown_codebase():
    with TestClient(app) as c:
        assert c.get("/codebases/9999/wiki").status_code == 404
        assert c.post("/codebases/9999/wiki").status_code == 404
