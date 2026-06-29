"""Wiki agent — auto-generated, maintained documentation for an ingested repo.

Devin-Wiki parity: synthesizes a small set of wiki pages from what we already
know about a codebase — the file index, the dependency knowledge graph (hub
files = the architectural core), and retrieved code excerpts. Pages are
regenerable, so re-running keeps the wiki in sync after a re-ingest.

Lightweight (no RunContext) like CodebaseQA — the API constructs it with an LLM
and the codebase facts."""

from __future__ import annotations

from collections import defaultdict

from ..tools.ingest import search_code

WIKI_SYSTEM = (
    "You are a technical writer documenting a software codebase. Using ONLY the "
    "provided facts and code excerpts, write a clear, concise wiki page in "
    "Markdown. Do not invent files or behavior that is not supported by the "
    "given context."
)

# The pages we generate, with the question each one answers for retrieval.
PAGES = [
    ("overview", "Overview", "what this project does and its purpose"),
    ("architecture", "Architecture", "how the codebase is structured and its core modules"),
    ("modules", "Modules", "the main components and what each is responsible for"),
]


class WikiAgent:
    def __init__(self, llm) -> None:
        self.llm = llm

    async def generate(self, codebase: str, files: list, hubs: list[dict]) -> list[dict]:
        """Generate wiki pages. `files` are CodeFile rows; `hubs` from graph_stats.

        Returns [{slug, title, content}] — the caller persists them."""
        facts = self._facts(files, hubs)
        pages: list[dict] = []
        for slug, title, topic in PAGES:
            excerpts = await self._excerpts(codebase, topic)
            user = (
                f"PROJECT: {codebase}\nPAGE: {title}\n\n"
                f"FACTS:\n{facts}\n\n"
                f"RELEVANT CODE:\n{excerpts}\n\n"
                f"Write the '{title}' page documenting {topic}."
            )
            result = await self.llm.complete(WIKI_SYSTEM, user)
            pages.append({"slug": slug, "title": title, "content": result.text})
        return pages

    def _facts(self, files: list, hubs: list[dict]) -> str:
        """Structured, model-friendly summary of the codebase from our index."""
        by_dir: dict[str, list] = defaultdict(list)
        langs: dict[str, int] = defaultdict(int)
        for f in files:
            top = f.path.split("/")[0] if "/" in f.path else "(root)"
            by_dir[top].append(f.path)
            langs[f.language] += 1

        lines = [
            f"- {len(files)} files; languages: "
            + ", ".join(f"{k}×{v}" for k, v in sorted(langs.items(), key=lambda x: -x[1])[:6]),
            "- Top-level layout: "
            + ", ".join(f"{d}/ ({len(ps)})" for d, ps in
                        sorted(by_dir.items(), key=lambda x: -len(x[1]))[:10]),
        ]
        if hubs:
            lines.append("- Core modules (most depended-on): "
                         + ", ".join(f"{h['path']} ({h['dependents']})" for h in hubs[:8]))
        # A few representative files with their one-line summaries.
        sample = [f for f in files if f.summary][:8]
        if sample:
            lines.append("- Sample files:")
            lines += [f"    {f.path}: {f.summary[:100]}" for f in sample]
        return "\n".join(lines)

    async def _excerpts(self, codebase: str, topic: str, k: int = 4) -> str:
        hits = await search_code(topic, codebase=codebase, k=k)
        if not hits:
            return "(no excerpts)"
        return "\n\n".join(
            f"--- {h['metadata'].get('path')} ---\n{h['text'][:500]}" for h in hits
        )
