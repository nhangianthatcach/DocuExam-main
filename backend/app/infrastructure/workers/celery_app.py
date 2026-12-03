"""Celery Application & Background Document Processing Worker."""

import asyncio
from uuid import UUID

from celery import Celery

from app.application.use_cases.documents import ProcessDocumentChunks
from app.domain.services import TaskQueue
from app.infrastructure.ai.gemini_gateway import GeminiEmbeddingGateway
from app.infrastructure.config import get_settings
from app.infrastructure.parsers.document_parser import CompositeDocumentParser
from app.infrastructure.persistence.database import AsyncSessionLocal
from app.infrastructure.persistence.repositories import (
    DatabaseTelemetryLogger,
    SQLAlchemyDocumentRepository,
    SQLAlchemyTelemetryRepository,
)
from app.infrastructure.search.hybrid_search import PostgresHybridSearchRepository

settings = get_settings()

celery_app = Celery(
    "docuexam",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
)
celery_app.conf.task_track_started = True


async def _run_document_processing(document_id: UUID) -> None:
    async with AsyncSessionLocal() as session:
        use_case = ProcessDocumentChunks(
            doc_repo=SQLAlchemyDocumentRepository(session),
            search_repo=PostgresHybridSearchRepository(session),
            parser=CompositeDocumentParser(),
            embedding_gateway=GeminiEmbeddingGateway(
                api_key=settings.gemini_api_key,
                model=settings.gemini_embedding_model,
                dimensions=settings.embedding_dimensions,
            ),
            telemetry_logger=DatabaseTelemetryLogger(SQLAlchemyTelemetryRepository(session)),
            embedding_model_name=settings.gemini_embedding_model,
        )
        await use_case.execute(document_id)


@celery_app.task(name="process_document_task")
def process_document_task(document_id_str: str) -> str:
    asyncio.run(_run_document_processing(UUID(document_id_str)))
    return document_id_str


class CeleryTaskQueue(TaskQueue):
    def enqueue_document_processing(self, document_id: UUID) -> None:
        process_document_task.delay(str(document_id))
