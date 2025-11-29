from __future__ import annotations

import re
from collections import Counter
from functools import lru_cache
from typing import Iterable

TOKEN_PATTERN = re.compile(r"[a-z0-9']+")


class EmbeddingClient:
    """Lightweight bag-of-words embedding to avoid heavy ML dependencies."""

    def embed_documents(self, documents: Iterable[str]) -> list[dict[str, float]]:
        return [self._tokenize(text) for text in documents]

    def embed_query(self, query: str) -> dict[str, float]:
        return self._tokenize(query)

    def _tokenize(self, text: str) -> dict[str, float]:
        tokens = TOKEN_PATTERN.findall(text.lower())
        if not tokens:
            return {}
        counts = Counter(tokens)
        total = sum(counts.values())
        return {token: count / total for token, count in counts.items()}


@lru_cache
def get_embedding_client() -> EmbeddingClient:
    return EmbeddingClient()
