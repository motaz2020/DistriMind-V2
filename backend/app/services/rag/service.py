"""Retrieval-augmented knowledge base over policies, FAQs and product notes.

Qdrant is the production vector store. When it is unavailable (no server, vector
extras missing, or RAG disabled) the service degrades to a deterministic local
lexical index so the Retailer Agent still answers from the same curated content
instead of hallucinating. No external LLM call is required for retrieval.
"""

from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.core.config import Settings, get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)

_WORD = re.compile(r"[\w\u0600-\u06FF]+", re.UNICODE)
_STOPWORDS = {
    "the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "is", "are", "be",
    "with", "as", "at", "by", "from", "this", "that", "it", "your", "our", "we", "you",
}


@dataclass(slots=True)
class DocumentChunk:
    chunk_id: str
    text: str
    source: str
    title: str
    category: str
    tokens: list[str] = field(default_factory=list)

    def metadata(self) -> dict[str, Any]:
        return {"source": self.source, "title": self.title, "category": self.category}


def _tokenise(text: str) -> list[str]:
    return [word for word in (match.group(0).lower() for match in _WORD.finditer(text)) if word not in _STOPWORDS]


def _chunk(text: str, source: str, title: str, category: str, size: int, overlap: int) -> list[DocumentChunk]:
    paragraphs = [part.strip() for part in re.split(r"\n\s*\n", text) if part.strip()]
    chunks: list[DocumentChunk] = []
    buffer = ""
    for paragraph in paragraphs:
        if len(buffer) + len(paragraph) + 2 <= size:
            buffer = f"{buffer}\n\n{paragraph}".strip()
            continue
        if buffer:
            chunks.append(_make_chunk(buffer, source, title, category))
        if len(paragraph) <= size:
            buffer = paragraph
            continue
        start = 0
        while start < len(paragraph):
            end = min(start + size, len(paragraph))
            chunks.append(_make_chunk(paragraph[start:end], source, title, category))
            if end >= len(paragraph):
                break
            start = max(end - overlap, start + 1)
        buffer = ""
    if buffer:
        chunks.append(_make_chunk(buffer, source, title, category))
    return chunks


def _make_chunk(text: str, source: str, title: str, category: str) -> DocumentChunk:
    digest = hashlib.sha1(f"{source}:{title}:{text}".encode("utf-8")).hexdigest()[:24]
    return DocumentChunk(
        chunk_id=digest,
        text=text.strip(),
        source=source,
        title=title,
        category=category,
        tokens=_tokenise(text),
    )


def _parse_front_matter(raw: str) -> tuple[dict[str, str], str]:
    if not raw.startswith("---"):
        return {}, raw
    parts = raw.split("---", 2)
    if len(parts) < 3:
        return {}, raw
    meta: dict[str, str] = {}
    for line in parts[1].splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            meta[key.strip().lower()] = value.strip()
    return meta, parts[2].lstrip("\n")


class RAGService:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self._chunks: list[DocumentChunk] | None = None
        self._doc_freq: dict[str, int] = {}
        self._client: Any | None = None
        self._embedder: Any | None = None
        self._qdrant_ready = False

    # ------------------------------------------------------------------ loading
    def _documents_dir(self) -> Path:
        return Path(self.settings.documents_path)

    def load_chunks(self) -> list[DocumentChunk]:
        if self._chunks is not None:
            return self._chunks
        chunks: list[DocumentChunk] = []
        base = self._documents_dir()
        if base.exists():
            for path in sorted(base.rglob("*.md")):
                raw = path.read_text(encoding="utf-8")
                meta, body = _parse_front_matter(raw)
                title = meta.get("title") or path.stem.replace("_", " ").title()
                category = meta.get("category", "business")
                relative = path.relative_to(base).as_posix()
                text = body
                if title and title not in text.splitlines()[0]:
                    text = f"{title}\n\n{body}"
                chunks.extend(
                    _chunk(
                        text,
                        relative,
                        title,
                        category,
                        self.settings.rag_chunk_size,
                        self.settings.rag_chunk_overlap,
                    )
                )
        enriched: list[DocumentChunk] = []
        for chunk in chunks:
            # Embedding text benefits from the document title as context.
            chunk.tokens = _tokenise(f"{chunk.title} {chunk.text}")
            enriched.append(chunk)
        self._chunks = enriched
        self._doc_freq = {}
        for chunk in enriched:
            for token in set(chunk.tokens):
                self._doc_freq[token] = self._doc_freq.get(token, 0) + 1
        logger.info("rag_documents_loaded", chunks=len(enriched), documents=len({c.source for c in enriched}))
        return enriched

    # ------------------------------------------------------------------- search
    def _lexical_search(self, query: str, top_k: int, category: str | None) -> list[dict[str, Any]]:
        chunks = self.load_chunks()
        if not chunks:
            return []
        query_tokens = _tokenise(query)
        if not query_tokens:
            return []
        total_docs = len(chunks)
        scores: list[tuple[float, DocumentChunk]] = []
        for chunk in chunks:
            if category and chunk.category != category:
                continue
            counts: dict[str, int] = {}
            for token in chunk.tokens:
                counts[token] = counts.get(token, 0) + 1
            length = max(len(chunk.tokens), 1)
            score = 0.0
            for token in query_tokens:
                frequency = counts.get(token, 0)
                if not frequency:
                    continue
                idf = math.log((total_docs + 1) / (self._doc_freq.get(token, 0) + 1)) + 1
                score += (frequency / length) * idf
            if score > 0:
                scores.append((score, chunk))
        scores.sort(key=lambda item: item[0], reverse=True)
        return [
            {
                "chunk_id": chunk.chunk_id,
                "text": chunk.text,
                "source": chunk.source,
                "title": chunk.title,
                "category": chunk.category,
                "score": round(score, 4),
                "retrieval": "lexical",
            }
            for score, chunk in scores[:top_k]
        ]

    # ------------------------------------------------------------------- qdrant
    def _ensure_url(self) -> str:
        url = self.settings.qdrant_url.strip()
        if not url:
            raise RuntimeError("QDRANT_URL is empty")
        return url

    def _get_qdrant(self) -> Any:
        if self._client is not None:
            return self._client
        from qdrant_client import QdrantClient

        self._client = QdrantClient(url=self._ensure_url(), api_key=self.settings.qdrant_api_key, timeout=5.0)
        return self._client

    def _get_embedder(self) -> Any:
        if self._embedder is not None:
            return self._embedder
        from fastembed import TextEmbedding

        self._embedder = TextEmbedding(model_name=self.settings.embedding_model)
        return self._embedder

    def _embed(self, texts: list[str]) -> list[list[float]]:
        embedder = self._get_embedder()
        return [list(vector) for vector in embedder.embed(texts)]

    def _ensure_index_sync(self, *, force: bool = False) -> bool:
        """Blocking Qdrant index build. Must only run off the event loop."""
        if not self.settings.rag_enabled:
            return False
        chunks = self.load_chunks()
        if not chunks:
            return False
        client = self._get_qdrant()
        from qdrant_client.models import Distance, PointStruct, VectorParams

        exists = client.collection_exists(self.settings.qdrant_collection)
        if force and exists:
            client.delete_collection(self.settings.qdrant_collection)
            exists = False
        if not exists:
            client.create_collection(
                collection_name=self.settings.qdrant_collection,
                vectors_config=VectorParams(size=self.settings.embedding_dim, distance=Distance.COSINE),
            )
        vectors = self._embed([chunk.text for chunk in chunks])
        points = [
            PointStruct(
                id=index + 1,
                vector=vectors[index],
                payload={
                    "chunk_id": chunk.chunk_id,
                    "text": chunk.text,
                    **chunk.metadata(),
                },
            )
            for index, chunk in enumerate(chunks)
        ]
        client.upsert(collection_name=self.settings.qdrant_collection, points=points, wait=True)
        self._qdrant_ready = True
        return True

    async def ensure_index(self, *, force: bool = False) -> bool:
        """Create/refresh the Qdrant collection. Returns True when vectors are ready."""
        if not self.settings.rag_enabled:
            return False
        import anyio

        try:
            return await anyio.to_thread.run_sync(lambda: self._ensure_index_sync(force=force))
        except Exception as exc:
            logger.warning("rag_qdrant_index_unavailable", error=str(exc))
            self._qdrant_ready = False
            return False

    async def available(self) -> bool:
        if not self.settings.rag_enabled:
            return False
        return self._qdrant_ready or bool(self.load_chunks())

    async def search(
        self,
        query: str,
        *,
        top_k: int | None = None,
        category: str | None = None,
    ) -> list[dict[str, Any]]:
        limit = top_k or self.settings.rag_top_k
        if not self.settings.rag_enabled:
            return self._lexical_search(query, limit, category)
        import anyio

        def _sync() -> list[dict[str, Any]] | None:
            if not self._qdrant_ready:
                try:
                    self._ensure_index_sync()
                except Exception as exc:
                    logger.warning("rag_qdrant_index_unavailable", error=str(exc))
                    self._qdrant_ready = False
            if not self._qdrant_ready:
                return None
            client = self._get_qdrant()
            vector = self._embed([query])[0]
            query_filter = None
            if category:
                from qdrant_client.models import FieldCondition, Filter, MatchValue

                query_filter = Filter(must=[FieldCondition(key="category", match=MatchValue(value=category))])
            hits = client.search(
                collection_name=self.settings.qdrant_collection,
                query_vector=vector,
                query_filter=query_filter,
                limit=limit,
                with_payload=True,
            )
            return [
                {
                    "chunk_id": hit.payload.get("chunk_id"),
                    "text": hit.payload.get("text", ""),
                    "source": hit.payload.get("source"),
                    "title": hit.payload.get("title"),
                    "category": hit.payload.get("category"),
                    "score": round(float(hit.score), 4),
                    "retrieval": "qdrant",
                }
                for hit in hits
            ]

        try:
            results = await anyio.to_thread.run_sync(_sync)
            if results is not None:
                return results
        except Exception as exc:
            logger.warning("rag_qdrant_search_failed", error=str(exc))
            self._qdrant_ready = False
        return self._lexical_search(query, limit, category)

    async def rebuild(self) -> dict[str, Any]:
        ready = await self.ensure_index(force=True)
        chunks = self.load_chunks()
        return {
            "ready": ready,
            "chunks": len(chunks),
            "documents": len({chunk.source for chunk in chunks}),
            "collection": self.settings.qdrant_collection,
        }

    def stats(self) -> dict[str, Any]:
        chunks = self.load_chunks()
        categories: dict[str, int] = {}
        for chunk in chunks:
            categories[chunk.category] = categories.get(chunk.category, 0) + 1
        return {
            "enabled": self.settings.rag_enabled,
            "documents": len({chunk.source for chunk in chunks}),
            "chunks": len(chunks),
            "categories": categories,
            "collection": self.settings.qdrant_collection,
            "embedding_model": self.settings.embedding_model,
        }
