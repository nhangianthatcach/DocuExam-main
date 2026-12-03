"""Phase 2 Unit Tests: Strict Document Validation, Deduplication, and Chunking."""

import tempfile
from uuid import UUID, uuid4

import pytest

from app.application.use_cases.documents import (
    ProcessDocumentChunks,
    ValidateAndUploadDocument,
    structure_aware_chunk_text,
)
from app.domain.entities import Document, DocumentChunk
from app.domain.exceptions import InvalidDocumentError
from app.domain.repositories import DocumentRepository, HybridSearchRepository
from app.domain.services import (
    DocumentParser,
    EmbeddingGateway,
    ParsedPage,
    TaskQueue,
    TelemetryLogger,
)
from app.domain.value_objects import DocumentStatus


class InMemoryDocRepo(DocumentRepository):
    def __init__(self) -> None:
        self.docs: dict[UUID, Document] = {}

    async def get_by_id(self, document_id: UUID) -> Document | None:
        return self.docs.get(document_id)

    async def get_by_hash(self, owner_id: UUID, file_hash: str) -> Document | None:
        return next(
            (d for d in self.docs.values() if d.owner_id == owner_id and d.file_hash == file_hash),
            None,
        )

    async def list_by_owner(self, owner_id: UUID) -> list[Document]:
        return [d for d in self.docs.values() if d.owner_id == owner_id]

    async def list_all(self, limit: int = 100, offset: int = 0) -> list[Document]:
        return list(self.docs.values())[offset : offset + limit]

    async def create(self, document: Document) -> Document:
        self.docs[document.id] = document
        return document

    async def update(self, document: Document) -> Document:
        self.docs[document.id] = document
        return document

    async def delete(self, document_id: UUID) -> None:
        self.docs.pop(document_id, None)


class InMemorySearchRepo(HybridSearchRepository):
    def __init__(self) -> None:
        self.chunks: list[DocumentChunk] = []

    async def save_chunks(self, chunks: list[DocumentChunk]) -> None:
        self.chunks.extend(chunks)

    async def get_chunks_by_document(self, document_id: UUID) -> list[DocumentChunk]:
        return [c for c in self.chunks if c.doc_id == document_id]

    async def delete_chunks_by_document(self, document_id: UUID) -> None:
        self.chunks = [c for c in self.chunks if c.doc_id != document_id]

    async def hybrid_search(self, document_ids, query, query_embedding, top_k=10, rrf_k=60):
        return []


class FakeTaskQueue(TaskQueue):
    def __init__(self) -> None:
        self.enqueued: list[UUID] = []

    def enqueue_document_processing(self, document_id: UUID) -> None:
        self.enqueued.append(document_id)


class FakeEmbeddingGateway(EmbeddingGateway):
    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [[0.25] * 768 for _ in texts]

    async def embed_query(self, query: str) -> list[float]:
        return [0.25] * 768


class FakeTelemetry(TelemetryLogger):
    def __init__(self) -> None:
        self.logs: list[dict] = []

    async def log(self, task_type, model_name, latency_ms, tokens_used=0, is_success=True):
        self.logs.append({"task_type": task_type, "is_success": is_success})


class StubParser(DocumentParser):
    def __init__(self, error: Exception | None = None) -> None:
        self._error = error

    def parse(self, file_path: str, content_type: str) -> list[ParsedPage]:
        if self._error:
            raise self._error
        return [
            ParsedPage(page_number=1, text="Paragraph one.\n\nParagraph two about Hybrid RAG."),
            ParsedPage(page_number=2, text="Page two content on RRF."),
        ]


@pytest.mark.asyncio
async def test_document_upload_rejections() -> None:
    repo = InMemoryDocRepo()
    queue = FakeTaskQueue()
    with tempfile.TemporaryDirectory() as tmp:
        uc = ValidateAndUploadDocument(repo, queue, StubParser(), tmp)

        with pytest.raises(InvalidDocumentError) as e_ext:
            await uc.execute(uuid4(), "notes.txt", "text/plain", b"hello")
        assert e_ext.value.error_code == "UNSUPPORTED_FILE_TYPE"

        with pytest.raises(InvalidDocumentError) as e_empty:
            await uc.execute(uuid4(), "empty.pdf", "application/pdf", b"")
        assert e_empty.value.error_code == "EMPTY_FILE"

        with pytest.raises(InvalidDocumentError) as e_big:
            await uc.execute(uuid4(), "big.pdf", "application/pdf", b"x" * (20 * 1024 * 1024 + 1))
        assert e_big.value.error_code == "FILE_TOO_LARGE"

        uc_locked = ValidateAndUploadDocument(
            repo,
            queue,
            StubParser(InvalidDocumentError("Locked", error_code="PASSWORD_PROTECTED_PDF")),
            tmp,
        )
        with pytest.raises(InvalidDocumentError) as e_lock:
            await uc_locked.execute(uuid4(), "locked.pdf", "application/pdf", b"%PDF-1.4")
        assert e_lock.value.error_code == "PASSWORD_PROTECTED_PDF"

        uc_scan = ValidateAndUploadDocument(
            repo,
            queue,
            StubParser(InvalidDocumentError("Scanned", error_code="SCANNED_PDF_NO_TEXT")),
            tmp,
        )
        with pytest.raises(InvalidDocumentError) as e_scan:
            await uc_scan.execute(uuid4(), "scan.pdf", "application/pdf", b"%PDF-1.4")
        assert e_scan.value.error_code == "SCANNED_PDF_NO_TEXT"


@pytest.mark.asyncio
async def test_upload_deduplication_and_processing() -> None:
    repo = InMemoryDocRepo()
    search_repo = InMemorySearchRepo()
    queue = FakeTaskQueue()
    telemetry = FakeTelemetry()
    owner_id = uuid4()

    with tempfile.TemporaryDirectory() as tmp:
        parser = StubParser()
        upload_uc = ValidateAndUploadDocument(repo, queue, parser, tmp)
        dto = await upload_uc.execute(owner_id, "lecture.pdf", "application/pdf", b"pdf-bytes")
        assert dto.status == DocumentStatus.PROCESSING
        assert len(queue.enqueued) == 1

        proc_uc = ProcessDocumentChunks(
            repo, search_repo, parser, FakeEmbeddingGateway(), telemetry_logger=telemetry
        )
        ready_dto = await proc_uc.execute(dto.id)
        assert ready_dto.status == DocumentStatus.READY
        assert ready_dto.page_count == 2
        assert len(ready_dto.pages_content) == 2
        assert len(search_repo.chunks) == 2
        assert telemetry.logs[0]["task_type"] == "INGEST"

        # Deduplication: uploading identical bytes returns existing READY document without re-enqueuing
        dup_dto = await upload_uc.execute(owner_id, "lecture_copy.pdf", "application/pdf", b"pdf-bytes")
        assert dup_dto.id == ready_dto.id
        assert len(queue.enqueued) == 1


def test_structure_aware_chunking_preserves_paragraphs() -> None:
    text = "First paragraph.\n\nSecond paragraph."
    chunks = structure_aware_chunk_text(text, max_words=50, overlap_words=10)
    assert len(chunks) == 1
    assert "First paragraph." in chunks[0]
    assert "Second paragraph." in chunks[0]
