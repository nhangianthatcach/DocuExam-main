"""Analytics & RAG Benchmark Use Cases."""

import time
from uuid import UUID

from app.application.dtos import (
    BenchmarkHitDTO,
    BenchmarkRequest,
    BenchmarkResultDTO,
    RoomStatisticsDTO,
)
from app.domain.exceptions import EntityNotFoundError
from app.domain.repositories import (
    ExamRoomRepository,
    HybridSearchRepository,
    SubmissionRepository,
)
from app.domain.services import EmbeddingGateway, TelemetryLogger
from app.domain.value_objects import SubmissionStatus, TelemetryTaskType


class GetRoomStatistics:
    def __init__(
        self,
        room_repo: ExamRoomRepository,
        submission_repo: SubmissionRepository,
    ) -> None:
        self._room_repo = room_repo
        self._submission_repo = submission_repo

    async def execute(self, room_id: UUID) -> RoomStatisticsDTO:
        room = await self._room_repo.get_by_id(room_id)
        if room is None:
            raise EntityNotFoundError("ExamRoom", str(room_id))

        submissions = [
            s
            for s in await self._submission_repo.list_by_room(room_id)
            if s.status == SubmissionStatus.SUBMITTED
        ]
        if not submissions:
            return RoomStatisticsDTO(
                room_id=room_id,
                total_submissions=0,
                average_score=0.0,
                max_score_achieved=0.0,
                min_score_achieved=0.0,
                score_distribution=[],
                question_accuracy=[],
            )

        scores = [s.total_score for s in submissions]
        buckets = {"0-25%": 0, "26-50%": 0, "51-75%": 0, "76-100%": 0}
        question_totals: dict[str, list[float]] = {}

        for sub in submissions:
            max_total = sum(a.max_score for a in sub.answers)
            pct = (sub.total_score / max_total * 100.0) if max_total else 0.0
            if pct <= 25:
                buckets["0-25%"] += 1
            elif pct <= 50:
                buckets["26-50%"] += 1
            elif pct <= 75:
                buckets["51-75%"] += 1
            else:
                buckets["76-100%"] += 1

            for ans in sub.answers:
                key = str(ans.question_id)
                ratio = (ans.score / ans.max_score) if ans.max_score else 0.0
                question_totals.setdefault(key, []).append(ratio)

        return RoomStatisticsDTO(
            room_id=room_id,
            total_submissions=len(submissions),
            average_score=round(sum(scores) / len(scores), 2),
            max_score_achieved=max(scores),
            min_score_achieved=min(scores),
            score_distribution=[{"range": k, "count": v} for k, v in buckets.items()],
            question_accuracy=[
                {
                    "question_id": qid,
                    "accuracy_pct": round(sum(vals) / len(vals) * 100.0, 1),
                    "attempts": len(vals),
                }
                for qid, vals in question_totals.items()
            ],
        )


class RunBenchmarkComparison:
    def __init__(
        self,
        search_repo: HybridSearchRepository,
        embedding_gateway: EmbeddingGateway,
        telemetry_logger: TelemetryLogger | None = None,
        embedding_model_name: str = "gemini-embedding-001",
    ) -> None:
        self._search_repo = search_repo
        self._embedding_gateway = embedding_gateway
        self._telemetry_logger = telemetry_logger
        self._embedding_model_name = embedding_model_name

    async def execute(self, request: BenchmarkRequest) -> BenchmarkResultDTO:
        start = time.perf_counter()
        query_embedding = await self._embedding_gateway.embed_query(request.query)
        hits = await self._search_repo.hybrid_search(
            document_ids=request.document_ids,
            query=request.query,
            query_embedding=query_embedding,
            top_k=request.top_k,
        )
        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)

        if self._telemetry_logger is not None:
            await self._telemetry_logger.log(
                task_type=TelemetryTaskType.BENCHMARK.value,
                model_name=self._embedding_model_name,
                latency_ms=int(elapsed_ms),
                is_success=True,
            )

        return BenchmarkResultDTO(
            query=request.query,
            latency_ms=elapsed_ms,
            hits=[
                BenchmarkHitDTO(
                    chunk_id=h.chunk.id,
                    page_num=h.chunk.page_num,
                    content_preview=h.chunk.content[:220],
                    vector_rank=h.vector_rank,
                    fts_rank=h.fts_rank,
                    rrf_score=round(h.rrf_score, 6),
                )
                for h in hits
            ],
        )
