"""Hybrid Search Repository: pgvector Cosine Similarity + PostgreSQL FTS + Reciprocal Rank Fusion."""

from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.entities import DocumentChunk
from app.domain.repositories import HybridSearchHit, HybridSearchRepository
from app.infrastructure.persistence.models import DocumentChunkModel


class PostgresHybridSearchRepository(HybridSearchRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @staticmethod
    def _to_entity(m: DocumentChunkModel) -> DocumentChunk:
        return DocumentChunk(
            id=m.id,
            doc_id=m.doc_id,
            page_num=m.page_num,
            chunk_index=m.chunk_index,
            content=m.content,
            embedding=list(m.embedding) if m.embedding is not None else None,
        )

    async def save_chunks(self, chunks: list[DocumentChunk]) -> None:
        models = [
            DocumentChunkModel(
                id=c.id,
                doc_id=c.doc_id,
                page_num=c.page_num,
                chunk_index=c.chunk_index,
                content=c.content,
                embedding=c.embedding,
            )
            for c in chunks
        ]
        self._session.add_all(models)
        await self._session.commit()

    async def get_chunks_by_document(self, document_id: UUID) -> list[DocumentChunk]:
        res = await self._session.execute(
            select(DocumentChunkModel)
            .where(DocumentChunkModel.doc_id == document_id)
            .order_by(DocumentChunkModel.chunk_index.asc())
        )
        return [self._to_entity(m) for m in res.scalars().all()]

    async def delete_chunks_by_document(self, document_id: UUID) -> None:
        await self._session.execute(
            delete(DocumentChunkModel).where(DocumentChunkModel.doc_id == document_id)
        )
        await self._session.commit()

    async def hybrid_search(
        self,
        document_ids: list[UUID],
        query: str,
        query_embedding: list[float],
        top_k: int = 10,
        rrf_k: int = 60,
    ) -> list[HybridSearchHit]:
        if not document_ids:
            return []

        candidate_limit = max(top_k * 3, 20)

        vec_stmt = (
            select(DocumentChunkModel)
            .where(
                DocumentChunkModel.doc_id.in_(document_ids),
                DocumentChunkModel.embedding.is_not(None),
            )
            .order_by(DocumentChunkModel.embedding.cosine_distance(query_embedding))
            .limit(candidate_limit)
        )
        vec_res = await self._session.execute(vec_stmt)
        vec_chunks = vec_res.scalars().all()

        ts_query = func.plainto_tsquery("english", query)
        fts_stmt = (
            select(DocumentChunkModel)
            .where(
                DocumentChunkModel.doc_id.in_(document_ids),
                DocumentChunkModel.tsv.op("@@")(ts_query),
            )
            .order_by(func.ts_rank_cd(DocumentChunkModel.tsv, ts_query).desc())
            .limit(candidate_limit)
        )
        fts_res = await self._session.execute(fts_stmt)
        fts_chunks = fts_res.scalars().all()

        chunk_map: dict[UUID, DocumentChunkModel] = {}
        vec_ranks: dict[UUID, int] = {}
        fts_ranks: dict[UUID, int] = {}
        rrf_scores: dict[UUID, float] = {}

        for rank, model in enumerate(vec_chunks, start=1):
            chunk_map[model.id] = model
            vec_ranks[model.id] = rank
            rrf_scores[model.id] = rrf_scores.get(model.id, 0.0) + 1.0 / (rrf_k + rank)

        for rank, model in enumerate(fts_chunks, start=1):
            chunk_map[model.id] = model
            fts_ranks[model.id] = rank
            rrf_scores[model.id] = rrf_scores.get(model.id, 0.0) + 1.0 / (rrf_k + rank)

        sorted_ids = sorted(rrf_scores, key=lambda cid: rrf_scores[cid], reverse=True)[:top_k]
        return [
            HybridSearchHit(
                chunk=self._to_entity(chunk_map[cid]),
                vector_rank=vec_ranks.get(cid),
                fts_rank=fts_ranks.get(cid),
                rrf_score=rrf_scores[cid],
            )
            for cid in sorted_ids
        ]
