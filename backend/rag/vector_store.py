from __future__ import annotations

from math import sqrt
from typing import Any, Iterable


class VectorStore:
    """Simple in-memory vector store for FAQ documents."""

    def __init__(self, *_args, **_kwargs):
        self._documents: list[dict[str, Any]] = []

    def reset(self) -> None:
        self._documents.clear()

    def upsert(self, documents: Iterable[dict[str, Any]], embeddings: list[dict[str, float]]) -> None:
        for doc, embedding in zip(documents, embeddings):
            payload = {
                'id': doc['id'],
                'content': doc['content'],
                'metadata': {k: v for k, v in doc.items() if k not in {'id', 'content'}},
                'embedding': embedding,
            }
            for index, current in enumerate(self._documents):
                if current['id'] == doc['id']:
                    self._documents[index] = payload
                    break
            else:
                self._documents.append(payload)

    def query(self, query_embedding: dict[str, float], n_results: int = 3) -> list[dict[str, Any]]:
        matches: list[dict[str, Any]] = []
        for doc in self._documents:
            score = self._cosine_similarity(query_embedding, doc['embedding'])
            matches.append(
                {
                    'content': doc['content'],
                    'metadata': doc['metadata'],
                    'score': score,
                    'distance': 1 - score,
                }
            )
        matches.sort(key=lambda item: item['score'], reverse=True)
        return matches[:n_results]

    def count(self) -> int:
        return len(self._documents)

    @staticmethod
    def _cosine_similarity(a: dict[str, float], b: dict[str, float]) -> float:
        if not a or not b:
            return 0.0
        dot = sum(value * b.get(key, 0.0) for key, value in a.items())
        norm_a = sqrt(sum(value * value for value in a.values()))
        norm_b = sqrt(sum(value * value for value in b.values()))
        if norm_a == 0 or norm_b == 0:
            return 0.0
        return dot / (norm_a * norm_b)
