"""Qdrant Vector Memory for Cannibalization Guard and Automatic Internal Linking (Per-Site Isolated)."""

import hashlib
import re
from openai import AsyncOpenAI
from qdrant_client import AsyncQdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams

from config import settings
from models import InternalLinkSuggestion
import storage

VECTOR_SIZE = 1536  # text-embedding-3-small dimension


class VectorMemory:
    """Manages isolated Qdrant collections per site to prevent duplicates and cross-site link leaks."""

    def __init__(self) -> None:
        self.qdrant = AsyncQdrantClient(url=settings.qdrant_url)
        self._openai: AsyncOpenAI | None = None

    @property
    def openai(self) -> AsyncOpenAI:
        """Lazily initialize AsyncOpenAI so the server boots even before LLM_API_KEY is set."""
        if self._openai is None:
            self._openai = AsyncOpenAI(
                api_key=settings.llm_api_key or "missing-key",
                base_url=settings.llm_base_url,
            )
        return self._openai

    async def ensure_collection(self, collection_name: str) -> None:
        """Create the site's Qdrant collection if it does not already exist."""
        collections = await self.qdrant.get_collections()
        existing = {c.name for c in collections.collections}
        if collection_name not in existing:
            await self.qdrant.create_collection(
                collection_name=collection_name,
                vectors_config=VectorParams(size=VECTOR_SIZE, distance=Distance.COSINE),
            )

    async def embed_text(self, text: str) -> list[float]:
        """Generate a normalized vector embedding for a topic or article summary."""
        resp = await self.openai.embeddings.create(
            model=settings.embedding_model,
            input=text[:8000],
        )
        return resp.data[0].embedding

    @staticmethod
    def _infer_site_id(collection_name: str | None, site_id: str | None) -> str:
        if site_id:
            return site_id
        if collection_name:
            m = re.search(r"site_(\d+)$", collection_name)
            if m:
                return f"site-{m.group(1)}"
        return "site-01"

    def _local_fallback(
        self, query_text: str, collection_name: str | None, site_id: str | None, link_limit: int
    ) -> tuple[bool, float, list[InternalLinkSuggestion]]:
        resolved_site = self._infer_site_id(collection_name, site_id)
        is_dup, top_score, raw_links = storage.find_local_similar_articles(
            resolved_site, query_text, threshold=0.72, limit=link_limit
        )
        links = [InternalLinkSuggestion(**lnk) for lnk in raw_links]
        return is_dup, top_score, links

    async def check_duplicate_and_get_links(
        self,
        query_text: str,
        collection_name: str | None = None,
        link_limit: int = 4,
        site_id: str | None = None,
    ) -> tuple[bool, float, list[InternalLinkSuggestion]]:
        """Check if a topic is too similar to an existing post in this site's collection."""
        if not settings.llm_api_key:
            return self._local_fallback(query_text, collection_name, site_id, link_limit)
        target_col = collection_name or settings.qdrant_collection
        try:
            await self.ensure_collection(target_col)
            vector = await self.embed_text(query_text)

            hits = await self.qdrant.query_points(
                collection_name=target_col,
                query=vector,
                limit=link_limit,
            )
            points = hits.points
            if not points:
                return False, 0.0, []
        except Exception:
            # Graceful SQLite fallback when Qdrant or embedding API is offline
            return self._local_fallback(query_text, collection_name, site_id, link_limit)

        top_score = float(points[0].score)
        is_duplicate = top_score >= settings.similarity_threshold

        suggestions: list[InternalLinkSuggestion] = []
        for pt in points:
            payload = pt.payload or {}
            if payload.get("url") and payload.get("title"):
                suggestions.append(
                    InternalLinkSuggestion(
                        title=str(payload["title"]),
                        url=str(payload["url"]),
                        anchor_hint=str(payload.get("keyword", payload["title"])),
                        score=round(float(pt.score), 3),
                    )
                )

        return is_duplicate, top_score, suggestions

    async def store_article(
        self,
        keyword: str,
        title: str,
        url: str,
        summary: str,
        collection_name: str | None = None,
    ) -> None:
        """Index a newly published article in the site's isolated Qdrant collection."""
        target_col = collection_name or settings.qdrant_collection
        await self.ensure_collection(target_col)
        vector = await self.embed_text(f"{title}. {keyword}. {summary}")
        point_id = int(hashlib.sha256(url.encode("utf-8")).hexdigest()[:15], 16)
        await self.qdrant.upsert(
            collection_name=target_col,
            points=[
                PointStruct(
                    id=point_id,
                    vector=vector,
                    payload={"keyword": keyword, "title": title, "url": url, "summary": summary},
                )
            ],
        )
