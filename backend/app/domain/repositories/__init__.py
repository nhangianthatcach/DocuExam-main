"""Abstract Repository Interfaces (Dependency Inversion)."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from uuid import UUID

from app.domain.entities import (
    AITelemetryLog,
    Document,
    DocumentChunk,
    Exam,
    ExamRoom,
    Question,
    Submission,
    User,
)


@dataclass(frozen=True)
class HybridSearchHit:
    chunk: DocumentChunk
    vector_rank: int | None
    fts_rank: int | None
    rrf_score: float


class UserRepository(ABC):
    @abstractmethod
    async def get_by_id(self, user_id: UUID) -> User | None: ...

    @abstractmethod
    async def get_by_email(self, email: str) -> User | None: ...

    @abstractmethod
    async def create(self, user: User) -> User: ...

    @abstractmethod
    async def list_all(self, limit: int = 100, offset: int = 0) -> list[User]: ...


class DocumentRepository(ABC):
    @abstractmethod
    async def get_by_id(self, document_id: UUID) -> Document | None: ...

    @abstractmethod
    async def get_by_hash(self, owner_id: UUID, file_hash: str) -> Document | None: ...

    @abstractmethod
    async def list_by_owner(self, owner_id: UUID) -> list[Document]: ...

    @abstractmethod
    async def list_all(self, limit: int = 100, offset: int = 0) -> list[Document]: ...

    @abstractmethod
    async def create(self, document: Document) -> Document: ...

    @abstractmethod
    async def update(self, document: Document) -> Document: ...

    @abstractmethod
    async def delete(self, document_id: UUID) -> None: ...


class HybridSearchRepository(ABC):
    @abstractmethod
    async def save_chunks(self, chunks: list[DocumentChunk]) -> None: ...

    @abstractmethod
    async def get_chunks_by_document(self, document_id: UUID) -> list[DocumentChunk]: ...

    @abstractmethod
    async def delete_chunks_by_document(self, document_id: UUID) -> None: ...

    @abstractmethod
    async def hybrid_search(
        self,
        document_ids: list[UUID],
        query: str,
        query_embedding: list[float],
        top_k: int = 10,
        rrf_k: int = 60,
    ) -> list[HybridSearchHit]: ...


class ExamRepository(ABC):
    @abstractmethod
    async def create(self, exam: Exam) -> Exam: ...

    @abstractmethod
    async def get_by_id(self, exam_id: UUID) -> Exam | None: ...

    @abstractmethod
    async def list_by_creator(self, creator_id: UUID) -> list[Exam]: ...

    @abstractmethod
    async def update_question(self, question: Question) -> Question: ...


class ExamRoomRepository(ABC):
    @abstractmethod
    async def create(self, room: ExamRoom) -> ExamRoom: ...

    @abstractmethod
    async def get_by_id(self, room_id: UUID) -> ExamRoom | None: ...

    @abstractmethod
    async def get_by_code(self, room_code: str) -> ExamRoom | None: ...

    @abstractmethod
    async def list_by_creator(self, creator_id: UUID) -> list[ExamRoom]: ...


class SubmissionRepository(ABC):
    @abstractmethod
    async def create(self, submission: Submission) -> Submission: ...

    @abstractmethod
    async def get_by_id(self, submission_id: UUID) -> Submission | None: ...

    @abstractmethod
    async def get_by_room_and_student(self, room_id: UUID, student_id: UUID) -> Submission | None: ...

    @abstractmethod
    async def update(self, submission: Submission) -> Submission: ...

    @abstractmethod
    async def list_by_room(self, room_id: UUID) -> list[Submission]: ...


class TelemetryRepository(ABC):
    @abstractmethod
    async def create(self, entry: AITelemetryLog) -> AITelemetryLog: ...

    @abstractmethod
    async def count_all(self) -> int: ...
