"""Codebase Q&A agent — cited answers about an ingested repository (Devin Search).

Retrieves the most relevant code chunks for a question and asks the LLM to answer
using only that context, citing the file paths it drew from. Returns the answer
plus the list of cited files so the UI can link to them."""

from __future__ import annotations

from ..tools.ingest import search_code

QA_SYSTEM = (
    "You are a codebase expert. Answer the question using ONLY the provided code "
    "excerpts. Be concise and concrete. If the excerpts are insufficient, say so. "
    "Reference the file paths you used."
)


class CodebaseQA:
    """Lightweight (no RunContext) Q&A helper used by the API."""

    def __init__(self, llm) -> None:
        self.llm = llm

    async def ask(self, question: str, codebase: str | None = None, k: int = 6) -> dict:
        hits = await search_code(question, codebase=codebase, k=k)
        if not hits:
            return {"answer": "No relevant code found. Ingest a codebase first, or "
                              "rephrase the question.", "citations": []}

        context = "\n\n".join(
            f"--- {h['metadata'].get('path')} (chunk {h['metadata'].get('chunk')}) ---\n"
            f"{h['text']}"
            for h in hits
        )
        user = f"QUESTION: {question}\n\nCODE EXCERPTS:\n{context}"
        result = await self.llm.complete(QA_SYSTEM, user)

        # De-duplicated, order-preserving list of cited file paths.
        citations: list[str] = []
        for h in hits:
            path = h["metadata"].get("path")
            if path and path not in citations:
                citations.append(path)
        return {"answer": result.text, "citations": citations}
