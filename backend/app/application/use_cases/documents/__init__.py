"""Document Ingestion, Validation, Structure-Aware Chunking, and Lifecycle Use Cases."""

import hashlib
import time
from pathlib import Path
from uuid import UUID

from app.application.dtos import DocumentDTO
from app.domain.entities import Document, DocumentChunk
from app.domain.exceptions import (
    DocumentProcessingError,
    EntityNotFoundError,
    ForbiddenError,
    InvalidDocumentError,
)
from app.domain.repositories import DocumentRepository, HybridSearchRepository
from app.domain.services import (
    DocumentParser,
    EmbeddingGateway,
    TaskQueue,
    TelemetryLogger,
)
from app.domain.value_objects import DocumentStatus, Role, TelemetryTaskType

ALLOWED_EXTENSIONS = {".pdf", ".docx"}
MAX_UPLOAD_BYTES = 20 * 1024 * 1024  # 20 MB per Section 4


def structure_aware_chunk_text(
    text: str,
    max_words: int = 350,
    overlap_words: int = 50,
) -> list[str]:
    """Split text by paragraph boundaries first, then pack into bounded windows."""
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    if not paragraphs:
        paragraphs = [line.strip() for line in text.splitlines() if line.strip()]
    if not paragraphs:
        return []

    chunks: list[str] = []
    current_words: list[str] = []

    for para in paragraphs:
        para_words = para.split()
        if len(current_words) + len(para_words) <= max_words:
            current_words.extend(para_words)
            continue

        if current_words:
            chunks.append(" ".join(current_words))
            current_words = current_words[-overlap_words:] if overlap_words > 0 else []

        while len(para_words) > max_words:
            chunks.append(" ".join(para_words[:max_words]))
            step = max(1, max_words - overlap_words)
            para_words = para_words[step:]

        current_words.extend(para_words)

    if current_words:
        chunks.append(" ".join(current_words))
    return chunks


class ValidateAndUploadDocument:
    def __init__(
        self,
        doc_repo: DocumentRepository,
        task_queue: TaskQueue,
        parser: DocumentParser,
        upload_dir: str,
        max_size_bytes: int = MAX_UPLOAD_BYTES,
    ) -> None:
        self._doc_repo = doc_repo
        self._task_queue = task_queue
        self._parser = parser
        self._upload_dir = Path(upload_dir)
        self._max_size_bytes = max_size_bytes

    async def execute(
        self,
        owner_id: UUID,
        filename: str,
        content_type: str,
        content: bytes,
    ) -> DocumentDTO:
        ext = Path(filename).suffix.lower()
        if ext not in ALLOWED_EXTENSIONS:
            raise InvalidDocumentError(
                "Only .pdf and .docx files are supported.",
                error_code="UNSUPPORTED_FILE_TYPE",
                details={"extension": ext},
            )
        if not content:
            raise InvalidDocumentError(
                "Uploaded file is empty (0 KB).",
                error_code="EMPTY_FILE",
            )
        if len(content) > self._max_size_bytes:
            raise InvalidDocumentError(
                f"File exceeds maximum allowed size of {self._max_size_bytes // (1024 * 1024)} MB.",
                error_code="FILE_TOO_LARGE",
                details={"size_bytes": len(content), "max_bytes": self._max_size_bytes},
            )

        file_hash = hashlib.sha256(content).hexdigest()
        existing = await self._doc_repo.get_by_hash(owner_id, file_hash)
        if existing is not None and existing.status == DocumentStatus.READY:
            return DocumentDTO.model_validate(existing)

        self._upload_dir.mkdir(parents=True, exist_ok=True)
        doc = Document(
            owner_id=owner_id,
            filename=filename,
            file_hash=file_hash,
            status=DocumentStatus.PROCESSING,
        )
        target_path = self._upload_dir / f"{doc.id}{ext}"
        target_path.write_bytes(content)
        doc.file_path = str(target_path)

        try:
            # Validate readability, password protection, and extractable text synchronously
            self._parser.parse(doc.file_path, content_type)
        except Exception:
            target_path.unlink(missing_ok=True)
            raise

        created = await self._doc_repo.create(doc)
        self._task_queue.enqueue_document_processing(created.id)
        return DocumentDTO.model_validate(created)


class ProcessDocumentChunks:
    def __init__(
        self,
        doc_repo: DocumentRepository,
        search_repo: HybridSearchRepository,
        parser: DocumentParser,
        embedding_gateway: EmbeddingGateway,
        telemetry_logger: TelemetryLogger | None = None,
        embedding_model_name: str = "gemini-embedding-001",
    ) -> None:
        self._doc_repo = doc_repo
        self._search_repo = search_repo
        self._parser = parser
        self._embedding_gateway = embedding_gateway
        self._telemetry_logger = telemetry_logger
        self._embedding_model_name = embedding_model_name

    async def execute(self, document_id: UUID) -> DocumentDTO:
        doc = await self._doc_repo.get_by_id(document_id)
        if doc is None:
            raise EntityNotFoundError("Document", str(document_id))

        doc.status = DocumentStatus.PROCESSING
        await self._doc_repo.update(doc)

        start = time.perf_counter()
        try:
            pages = self._parser.parse(doc.file_path, "")
            raw_chunks: list[tuple[int, str]] = []
            for page in pages:
                for piece in structure_aware_chunk_text(page.text):
                    raw_chunks.append((page.page_number, piece))

            if not raw_chunks:
                raise DocumentProcessingError("Document contains no extractable text.")

            embeddings = await self._embedding_gateway.embed_texts([c[1] for c in raw_chunks])
            chunk_entities = [
                DocumentChunk(
                    doc_id=doc.id,
                    page_num=page_num,
                    chunk_index=idx,
                    content=text,
                    embedding=emb,
                )
                for idx, ((page_num, text), emb) in enumerate(zip(raw_chunks, embeddings))
            ]

            await self._search_repo.delete_chunks_by_document(doc.id)
            await self._search_repo.save_chunks(chunk_entities)

            doc.page_count = len(pages)
            doc.pages_content = [
                {"page_num": p.page_number, "text": p.text} for p in pages
            ]
            doc.status = DocumentStatus.READY
            doc.error_message = None
            updated = await self._doc_repo.update(doc)

            if self._telemetry_logger is not None:
                latency_ms = int((time.perf_counter() - start) * 1000)
                await self._telemetry_logger.log(
                    task_type=TelemetryTaskType.INGEST.value,
                    model_name=self._embedding_model_name,
                    latency_ms=latency_ms,
                    is_success=True,
                )
            return DocumentDTO.model_validate(updated)
        except Exception as exc:
            doc.status = DocumentStatus.FAILED
            doc.error_message = str(exc)
            await self._doc_repo.update(doc)
            if self._telemetry_logger is not None:
                latency_ms = int((time.perf_counter() - start) * 1000)
                await self._telemetry_logger.log(
                    task_type=TelemetryTaskType.INGEST.value,
                    model_name=self._embedding_model_name,
                    latency_ms=latency_ms,
                    is_success=False,
                )
            if isinstance(exc, DocumentProcessingError):
                raise
            raise DocumentProcessingError(str(exc)) from exc


class DeleteDocument:
    def __init__(
        self,
        doc_repo: DocumentRepository,
        search_repo: HybridSearchRepository,
    ) -> None:
        self._doc_repo = doc_repo
        self._search_repo = search_repo

    async def execute(self, document_id: UUID, actor_id: UUID, actor_role: Role) -> None:
        doc = await self._doc_repo.get_by_id(document_id)
        if doc is None:
            raise EntityNotFoundError("Document", str(document_id))
        if actor_role != Role.ADMIN and doc.owner_id != actor_id:
            raise ForbiddenError("You can only delete your own documents.")

        await self._search_repo.delete_chunks_by_document(document_id)
        await self._doc_repo.delete(document_id)

        if doc.file_path:
            Path(doc.file_path).unlink(missing_ok=True)
