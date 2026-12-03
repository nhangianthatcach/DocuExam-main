"""Pure Domain Entities (zero ORM or framework dependencies) aligned with Section 3."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from app.domain.value_objects import (
    DocumentStatus,
    ExamStatus,
    MatrixConfig,
    QuestionType,
    Role,
    SubmissionStatus,
    TelemetryTaskType,
)


def _utcnow() -> datetime:
    return datetime.now(UTC)


@dataclass
class User:
    email: str
    full_name: str
    password_hash: str
    role: Role = Role.STUDENT
    is_active: bool = True
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=_utcnow)


@dataclass
class SystemConfig:
    key: str
    value: dict[str, Any]
    updated_by: UUID | None = None
    updated_at: datetime = field(default_factory=_utcnow)


@dataclass
class Document:
    owner_id: UUID
    filename: str
    file_hash: str
    file_path: str = ""
    status: DocumentStatus = DocumentStatus.PROCESSING
    error_message: str | None = None
    page_count: int = 0
    pages_content: list[dict[str, Any]] = field(default_factory=list)
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=_utcnow)


@dataclass
class DocumentChunk:
    doc_id: UUID
    page_num: int
    chunk_index: int
    content: str
    embedding: list[float] | None = None
    id: UUID = field(default_factory=uuid4)


@dataclass
class Question:
    exam_id: UUID
    type: QuestionType
    payload: dict[str, Any]
    citation_text: str = ""
    page_num: int | None = None
    match_score: float = 0.0
    chunk_id: UUID | None = None
    order_index: int = 0
    id: UUID = field(default_factory=uuid4)


@dataclass
class Exam:
    creator_id: UUID
    title: str
    matrix_config: MatrixConfig
    description: str = ""
    document_ids: list[UUID] = field(default_factory=list)
    status: ExamStatus = ExamStatus.DRAFT
    questions: list[Question] = field(default_factory=list)
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=_utcnow)


@dataclass
class ExamRoom:
    exam_id: UUID
    room_code: str
    title: str
    duration_mins: int
    expires_at: datetime
    shuffle_questions: bool = False
    show_answers_after: bool = True
    is_open: bool = True
    id: UUID = field(default_factory=uuid4)

    def is_accessible_at(self, now: datetime) -> bool:
        return self.is_open and now <= self.expires_at


@dataclass
class SubmissionAnswer:
    submission_id: UUID
    question_id: UUID
    student_response: str = ""
    score: float = 0.0
    max_score: float = 1.0
    ai_feedback: str = ""
    is_manually_adjusted: bool = False
    id: UUID = field(default_factory=uuid4)


AnswerItem = SubmissionAnswer


@dataclass
class Submission:
    room_id: UUID
    student_id: UUID
    status: SubmissionStatus = SubmissionStatus.IN_PROGRESS
    total_score: float = 0.0
    started_at: datetime = field(default_factory=_utcnow)
    submitted_at: datetime | None = None
    answers: list[SubmissionAnswer] = field(default_factory=list)
    id: UUID = field(default_factory=uuid4)


@dataclass
class AITelemetryLog:
    task_type: TelemetryTaskType
    model_name: str
    latency_ms: int
    tokens_used: int = 0
    is_success: bool = True
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=_utcnow)


@dataclass
class EvaluationRun:
    doc_id: UUID
    mode_name: str
    metrics_summary: dict[str, Any]
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=_utcnow)
