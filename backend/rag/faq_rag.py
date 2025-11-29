from __future__ import annotations

from typing import Any

from backend.models.settings import AppSettings, get_settings
from backend.rag.embeddings import get_embedding_client
from backend.rag.vector_store import VectorStore
from backend.tools.data_loader import load_clinic_info


class FAQRAGPipeline:
    def __init__(self, settings: AppSettings | None = None):
        self.settings = settings or get_settings()
        self.embedder = get_embedding_client()
        self.store = VectorStore(self.settings.vector_db_path)
        self._ensure_index()

    def _ensure_index(self) -> None:
        docs = load_clinic_info()
        if not docs:
            return
        self.store.reset()
        documents = [
            {
                'id': f'faq-{index}',
                'title': doc['title'],
                'category': doc['category'],
                'content': doc['content'],
            }
            for index, doc in enumerate(docs)
        ]
        embeddings = self.embedder.embed_documents([doc['content'] for doc in documents])
        self.store.upsert(documents, embeddings)

    def retrieve(self, question: str, top_k: int = 3) -> list[dict[str, Any]]:
        embedding = self.embedder.embed_query(question)
        return self.store.query(embedding, n_results=top_k)

    def build_context(self, question: str, top_k: int = 3) -> tuple[str, list[dict[str, Any]]]:
        matches = self.retrieve(question, top_k=top_k)
        if not matches:
            return ("No clinic knowledge base entries matched this question.", [])

        context_sections = []
        for idx, match in enumerate(matches, start=1):
            metadata = match.get('metadata', {})
            title = metadata.get('title', f'Source {idx}')
            context_sections.append(f'[{idx}] {title}: {match["content"]}')
        context = '\n'.join(context_sections)
        return context, matches

    def answer(self, question: str, top_k: int = 3) -> dict[str, Any]:
        context, matches = self.build_context(question, top_k=top_k)
        if not matches:
            return {
                'answer': "I'm sorry, I don't have that information on file. Let me connect you with a human assistant.",
                'sources': [],
            }
        # For now, respond with the most relevant snippet; the agent will later use this
        # context to produce natural answers via the LLM.
        top_match = matches[0]
        metadata = top_match.get('metadata', {})
        title = metadata.get('title', 'Clinic Info')
        return {
            'answer': f"{title}: {top_match['content']}",
            'sources': matches,
            'context': context,
        }


def get_faq_pipeline(settings: AppSettings | None = None) -> FAQRAGPipeline:
    return FAQRAGPipeline(settings=settings)
