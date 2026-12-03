"""Abstract Service Interfaces for AI, Document Parsing, Security, and Export."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from uuid import UUID

from app.domain.entities import DocumentChunk, Exam, Question
from app.domain.value_objects import (
    CitationResult,
    DifficultyLevel,
    MatrixConfig,
    QuestionType,
    Role,
)


@dataclass(frozen=True)
class ParsedPage:
    page_number: int
    text: str


@dataclass(frozen=True)
class GeneratedQuestionDraft:
    question_type: QuestionType
    difficulty: DifficultyLevel
    prompt: str
    options: list[str]
    correct_answer: str
    rubric: str
    max_score: float
    source_quote: str


@dataclass(frozen=True)
class EssayGradingResult:
    score: float
    feedback: str


class DocumentParser(ABC):
    @abstractmethod
    def parse(self, file_path: str, content_type: str) -> list[ParsedPage]: ...


class EmbeddingGateway(ABC):
    @abstractmethod
    async def embed_texts(self, texts: list[str]) -> list[list[float]]: ...

    @abstractmethod
    async def embed_query(self, query: str) -> list[float]: ...


class LLMGateway(ABC):
    @abstractmethod
    async def generate_exam_questions(
        self,
        chunks: list[DocumentChunk],
        matrix: MatrixConfig,
    ) -> list[GeneratedQuestionDraft]: ...

    @abstractmethod
    async def regenerate_question(
        self,
        chunks: list[DocumentChunk],
        existing_question: Question,
        instruction: str = "",
    ) -> GeneratedQuestionDraft: ...

    @abstractmethod
    async def grade_short_essay(
        self,
        question_prompt: str,
        rubric: str,
        correct_answer: str,
        student_answer: str,
        max_score: float,
    ) -> EssayGradingResult: ...


class CitationVerifier(ABC):
    @abstractmethod
    def verify(self, quote: str, chunks: list[DocumentChunk], threshold: float = 70.0) -> CitationResult: ...


class ExamExporter(ABC):
    @abstractmethod
    def export_pdf(self, exam: Exam, include_answers: bool = False) -> bytes: ...

    @abstractmethod
    def export_docx(self, exam: Exam, include_answers: bool = False) -> bytes: ...


class PasswordHasher(ABC):
    @abstractmethod
    def hash(self, plain_password: str) -> str: ...

    @abstractmethod
    def verify(self, plain_password: str, hashed_password: str) -> bool: ...


class TokenService(ABC):
    @abstractmethod
    def create_access_token(self, user_id: UUID, role: Role) -> str: ...

    @abstractmethod
    def decode_access_token(self, token: str) -> tuple[UUID, Role]: ...


class TaskQueue(ABC):
    @abstractmethod
    def enqueue_document_processing(self, document_id: UUID) -> None: ...


class TelemetryLogger(ABC):
    @abstractmethod
    async def log(
        self,
        task_type: str,
        model_name: str,
        latency_ms: int,
        tokens_used: int = 0,
        is_success: bool = True,
    ) -> None: ...
