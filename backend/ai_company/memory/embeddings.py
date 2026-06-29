"""Embeddings for RAG.

Real path: OpenAI embeddings. Dev/test fallback: a deterministic hashing
embedder (no network, stable vectors) so semantic memory works offline. Both
return vectors of EMBEDDING_DIM length."""

from __future__ import annotations

import hashlib
import math
import re

from ..config import get_settings


async def embed(text: str) -> list[float]:
    s = get_settings()
    if s.resolved_provider() == "openai" and s.openai_api_key:
        try:
            from openai import AsyncOpenAI

            client = AsyncOpenAI(api_key=s.openai_api_key)
            resp = await client.embeddings.create(
                model="text-embedding-3-small", input=text[:8000]
            )
            return resp.data[0].embedding
        except Exception:
            pass
    return _hash_embed(text, s.embedding_dim)


def _hash_embed(text: str, dim: int) -> list[float]:
    """Bag-of-words hashing into a fixed-dim L2-normalized vector."""
    vec = [0.0] * dim
    for tok in re.findall(r"\w+", text.lower()):
        h = int(hashlib.md5(tok.encode()).hexdigest(), 16)
        vec[h % dim] += 1.0
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]
