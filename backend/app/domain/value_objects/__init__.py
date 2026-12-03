"""Domain Value Objects and Enumerations matching Section 3 Schema."""

from dataclasses import dataclass, field
from enum import StrEnum


class Role(StrEnum):
    CREATOR = "CREATOR"
    STUDENT = "STUDENT"
    ADMIN = "ADMIN"


class DocumentStatus(StrEnum):
    PROCESSING = "PROCESSING"
    READY = "READY"
    FAILED = "FAILED"


class ExamStatus(StrEnum):
    DRAFT = "DRAFT"
    PUBLISHED = "PUBLISHED"


class QuestionType(StrEnum):
    MCQ = "MCQ"
    SHORT_ESSAY = "SHORT_ESSAY"


class DifficultyLevel(StrEnum):
    EASY = "EASY"
    MEDIUM = "MEDIUM"
    HARD = "HARD"


class SubmissionStatus(StrEnum):
    IN_PROGRESS = "IN_PROGRESS"
    SUBMITTED = "SUBMITTED"


class TelemetryTaskType(StrEnum):
    INGEST = "INGEST"
    GENERATE_EXAM = "GENERATE_EXAM"
    GRADE_ESSAY = "GRADE_ESSAY"
    BENCHMARK = "BENCHMARK"


@dataclass(frozen=True)
class MatrixConfig:
    """Configuration matrix for automated exam generation."""

    total_questions: int
    mcq_count: int
    essay_count: int
    difficulty_distribution: dict[DifficultyLevel, int] = field(default_factory=dict)
    topics: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.total_questions <= 0:
            raise ValueError("total_questions must be positive.")
        if self.mcq_count + self.essay_count != self.total_questions:
            raise ValueError("mcq_count + essay_count must equal total_questions.")


@dataclass(frozen=True)
class CitationResult:
    """Verification result linking a generated question to its source chunk."""

    chunk_id: str | None
    citation_text: str
    match_score: float
    is_verified: bool
    page_num: int | None = None
