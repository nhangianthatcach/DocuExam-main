"""Exam Generation, Regeneration, and Export Use Cases."""

import time
from uuid import UUID

from app.application.dtos import (
    ExamDTO,
    GenerateExamRequest,
    QuestionDTO,
    RegenerateQuestionRequest,
)
from app.domain.entities import Exam, Question
from app.domain.exceptions import (
    EntityNotFoundError,
    ForbiddenError,
    InsufficientContextError,
)
from app.domain.repositories import ExamRepository, HybridSearchRepository
from app.domain.services import (
    CitationVerifier,
    EmbeddingGateway,
    ExamExporter,
    LLMGateway,
    TelemetryLogger,
)
from app.domain.value_objects import (
    DifficultyLevel,
    MatrixConfig,
    Role,
    TelemetryTaskType,
)


def _to_question_dto(q: Question) -> QuestionDTO:
    payload = q.payload or {}
    return QuestionDTO(
        id=q.id,
        exam_id=q.exam_id,
        type=q.type,
        difficulty=DifficultyLevel(str(payload.get("difficulty", DifficultyLevel.MEDIUM.value))),
        prompt=str(payload.get("prompt", "")),
        options=list(payload.get("options", [])),
        correct_answer=str(payload.get("correct_answer", "")),
        rubric=str(payload.get("rubric", "")),
        max_score=float(payload.get("max_score", 1.0)),
        citation_text=q.citation_text,
        page_num=q.page_num,
        match_score=q.match_score,
        chunk_id=q.chunk_id,
        is_verified=q.match_score >= 70.0 and bool(q.citation_text),
        order_index=q.order_index,
    )


def _to_exam_dto(exam: Exam) -> ExamDTO:
    return ExamDTO(
        id=exam.id,
        creator_id=exam.creator_id,
        title=exam.title,
        description=exam.description,
        document_ids=exam.document_ids,
        created_at=exam.created_at,
        questions=[
            _to_question_dto(q)
            for q in sorted(exam.questions, key=lambda item: item.order_index)
        ],
    )


class GenerateExamWithRAG:
    def __init__(
        self,
        search_repo: HybridSearchRepository,
        exam_repo: ExamRepository,
        embedding_gateway: EmbeddingGateway,
        llm_gateway: LLMGateway,
        citation_verifier: CitationVerifier,
        telemetry_logger: TelemetryLogger | None = None,
        model_name: str = "gemini-2.5-flash",
    ) -> None:
        self._search_repo = search_repo
        self._exam_repo = exam_repo
        self._embedding_gateway = embedding_gateway
        self._llm_gateway = llm_gateway
        self._citation_verifier = citation_verifier
        self._telemetry_logger = telemetry_logger
        self._model_name = model_name

    async def execute(self, creator_id: UUID, request: GenerateExamRequest) -> ExamDTO:
        matrix = MatrixConfig(
            total_questions=request.matrix.total_questions,
            mcq_count=request.matrix.mcq_count,
            essay_count=request.matrix.essay_count,
            difficulty_distribution=request.matrix.difficulty_distribution,
            topics=request.matrix.topics,
        )
        query_text = " ".join(matrix.topics) if matrix.topics else request.title
        start = time.perf_counter()
        try:
            query_embedding = await self._embedding_gateway.embed_query(query_text)
            hits = await self._search_repo.hybrid_search(
                document_ids=request.document_ids,
                query=query_text,
                query_embedding=query_embedding,
                top_k=15,
            )
            chunks = [hit.chunk for hit in hits]
            if not chunks:
                raise InsufficientContextError()

            drafts = await self._llm_gateway.generate_exam_questions(chunks=chunks, matrix=matrix)
            exam = Exam(
                creator_id=creator_id,
                title=request.title,
                description=request.description,
                document_ids=request.document_ids,
                matrix_config=matrix,
            )
            questions: list[Question] = []
            for idx, draft in enumerate(drafts):
                citation = self._citation_verifier.verify(draft.source_quote, chunks)
                questions.append(
                    Question(
                        exam_id=exam.id,
                        type=draft.question_type,
                        payload={
                            "difficulty": draft.difficulty.value,
                            "prompt": draft.prompt,
                            "options": draft.options,
                            "correct_answer": draft.correct_answer,
                            "rubric": draft.rubric,
                            "max_score": draft.max_score,
                        },
                        citation_text=citation.citation_text,
                        page_num=citation.page_num,
                        match_score=citation.match_score,
                        chunk_id=UUID(citation.chunk_id) if citation.chunk_id else None,
                        order_index=idx,
                    )
                )
            exam.questions = questions
            saved = await self._exam_repo.create(exam)

            if self._telemetry_logger is not None:
                latency_ms = int((time.perf_counter() - start) * 1000)
                await self._telemetry_logger.log(
                    task_type=TelemetryTaskType.GENERATE_EXAM.value,
                    model_name=self._model_name,
                    latency_ms=latency_ms,
                    is_success=True,
                )
            return _to_exam_dto(saved)
        except Exception:
            if self._telemetry_logger is not None:
                latency_ms = int((time.perf_counter() - start) * 1000)
                await self._telemetry_logger.log(
                    task_type=TelemetryTaskType.GENERATE_EXAM.value,
                    model_name=self._model_name,
                    latency_ms=latency_ms,
                    is_success=False,
                )
            raise


class RegenerateQuestion:
    def __init__(
        self,
        exam_repo: ExamRepository,
        search_repo: HybridSearchRepository,
        embedding_gateway: EmbeddingGateway,
        llm_gateway: LLMGateway,
        citation_verifier: CitationVerifier,
    ) -> None:
        self._exam_repo = exam_repo
        self._search_repo = search_repo
        self._embedding_gateway = embedding_gateway
        self._llm_gateway = llm_gateway
        self._citation_verifier = citation_verifier

    async def execute(
        self,
        exam_id: UUID,
        question_id: UUID,
        actor_id: UUID,
        actor_role: Role,
        request: RegenerateQuestionRequest,
    ) -> QuestionDTO:
        exam = await self._exam_repo.get_by_id(exam_id)
        if exam is None:
            raise EntityNotFoundError("Exam", str(exam_id))
        if actor_role != Role.ADMIN and exam.creator_id != actor_id:
            raise ForbiddenError("You can only modify your own exams.")

        target = next((q for q in exam.questions if q.id == question_id), None)
        if target is None:
            raise EntityNotFoundError("Question", str(question_id))

        prompt_text = str(target.payload.get("prompt", exam.title))
        query_embedding = await self._embedding_gateway.embed_query(prompt_text)
        hits = await self._search_repo.hybrid_search(
            document_ids=exam.document_ids,
            query=prompt_text,
            query_embedding=query_embedding,
            top_k=8,
        )
        chunks = [hit.chunk for hit in hits]
        if not chunks:
            raise InsufficientContextError()

        draft = await self._llm_gateway.regenerate_question(
            chunks=chunks,
            existing_question=target,
            instruction=request.instruction,
        )
        citation = self._citation_verifier.verify(draft.source_quote, chunks)

        target.type = draft.question_type
        target.payload = {
            "difficulty": draft.difficulty.value,
            "prompt": draft.prompt,
            "options": draft.options,
            "correct_answer": draft.correct_answer,
            "rubric": draft.rubric,
            "max_score": draft.max_score,
        }
        target.citation_text = citation.citation_text
        target.page_num = citation.page_num
        target.match_score = citation.match_score
        target.chunk_id = UUID(citation.chunk_id) if citation.chunk_id else None

        updated = await self._exam_repo.update_question(target)
        return _to_question_dto(updated)


class ExportExamFile:
    def __init__(self, exam_repo: ExamRepository, exporter: ExamExporter) -> None:
        self._exam_repo = exam_repo
        self._exporter = exporter

    async def execute(
        self,
        exam_id: UUID,
        file_format: str,
        include_answers: bool = False,
    ) -> tuple[bytes, str, str]:
        exam = await self._exam_repo.get_by_id(exam_id)
        if exam is None:
            raise EntityNotFoundError("Exam", str(exam_id))

        fmt = file_format.lower()
        if fmt == "pdf":
            data = self._exporter.export_pdf(exam, include_answers=include_answers)
            return data, "application/pdf", f"{exam.title}.pdf"
        if fmt == "docx":
            data = self._exporter.export_docx(exam, include_answers=include_answers)
            return (
                data,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                f"{exam.title}.docx",
            )
        raise ValueError("Unsupported export format. Use 'pdf' or 'docx'.")
