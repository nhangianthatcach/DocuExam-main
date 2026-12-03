"""Google GenAI (Gemini) Gateways with Structured Output & RapidFuzz Citation Verification."""

import json
from typing import Any

from google import genai
from google.genai import types
from pydantic import BaseModel, Field
from rapidfuzz import fuzz

from app.domain.entities import DocumentChunk, Question
from app.domain.exceptions import ExamGenerationError
from app.domain.services import (
    CitationVerifier,
    EmbeddingGateway,
    EssayGradingResult,
    GeneratedQuestionDraft,
    LLMGateway,
)
from app.domain.value_objects import (
    CitationResult,
    DifficultyLevel,
    MatrixConfig,
    QuestionType,
)


class _LLMQuestionSchema(BaseModel):
    question_type: QuestionType
    difficulty: DifficultyLevel
    prompt: str
    options: list[str] = Field(default_factory=list)
    correct_answer: str
    rubric: str = ""
    max_score: float = 1.0
    source_quote: str


class _LLMExamResponseSchema(BaseModel):
    questions: list[_LLMQuestionSchema]


class _LLMGradingSchema(BaseModel):
    score: float
    feedback: str


class GeminiEmbeddingGateway(EmbeddingGateway):
    def __init__(self, api_key: str, model: str = "gemini-embedding-001", dimensions: int = 768) -> None:
        self._client = genai.Client(api_key=api_key) if api_key else None
        self._model = model
        self._dimensions = dimensions

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not self._client:
            raise ExamGenerationError("GEMINI_API_KEY is not configured.")
        result = self._client.models.embed_content(
            model=self._model,
            contents=texts,
            config=types.EmbedContentConfig(output_dimensionality=self._dimensions),
        )
        return [list(emb.values) for emb in result.embeddings]

    async def embed_query(self, query: str) -> list[float]:
        embeddings = await self.embed_texts([query])
        return embeddings[0]


class GeminiLLMGateway(LLMGateway):
    def __init__(self, api_key: str, model: str = "gemini-2.5-flash") -> None:
        self._client = genai.Client(api_key=api_key) if api_key else None
        self._model = model

    @staticmethod
    def _format_context(chunks: list[DocumentChunk]) -> str:
        parts = []
        for idx, c in enumerate(chunks, start=1):
            parts.append(f"[Chunk {idx} | Page {c.page_num} | ID {c.id}]\n{c.content}")
        return "\n\n".join(parts)

    async def generate_exam_questions(
        self,
        chunks: list[DocumentChunk],
        matrix: MatrixConfig,
    ) -> list[GeneratedQuestionDraft]:
        if not self._client:
            raise ExamGenerationError("GEMINI_API_KEY is not configured.")

        context = self._format_context(chunks)
        prompt = (
            "You are an expert academic exam author. Generate an exam strictly grounded in the "
            "provided source chunks. Every question MUST include an exact verbatim `source_quote` "
            "copied from one of the chunks.\n\n"
            f"Requirements:\n"
            f"- Total questions: {matrix.total_questions}\n"
            f"- Multiple choice questions: {matrix.mcq_count} (4 options each)\n"
            f"- Short essay questions: {matrix.essay_count} (include grading rubric)\n"
            f"- Topics focus: {', '.join(matrix.topics) if matrix.topics else 'General coverage'}\n\n"
            f"Source Chunks:\n{context}"
        )

        response = self._client.models.generate_content(
            model=self._model,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=_LLMExamResponseSchema,
                temperature=0.2,
            ),
        )
        payload: dict[str, Any] = json.loads(response.text)
        parsed = _LLMExamResponseSchema.model_validate(payload)
        return [
            GeneratedQuestionDraft(
                question_type=q.question_type,
                difficulty=q.difficulty,
                prompt=q.prompt,
                options=q.options,
                correct_answer=q.correct_answer,
                rubric=q.rubric,
                max_score=q.max_score,
                source_quote=q.source_quote,
            )
            for q in parsed.questions
        ]

    async def regenerate_question(
        self,
        chunks: list[DocumentChunk],
        existing_question: Question,
        instruction: str = "",
    ) -> GeneratedQuestionDraft:
        if not self._client:
            raise ExamGenerationError("GEMINI_API_KEY is not configured.")

        context = self._format_context(chunks)
        prev_prompt = str(existing_question.payload.get("prompt", ""))
        prev_difficulty = str(existing_question.payload.get("difficulty", DifficultyLevel.MEDIUM.value))
        prompt = (
            "Regenerate the following exam question using ONLY the provided source chunks. "
            "Include an exact verbatim `source_quote` from the chunks.\n\n"
            f"Previous Question: {prev_prompt}\n"
            f"Type: {existing_question.type.value}\n"
            f"Difficulty: {prev_difficulty}\n"
            f"Extra Instruction: {instruction or 'Improve clarity and rigor.'}\n\n"
            f"Source Chunks:\n{context}"
        )
        response = self._client.models.generate_content(
            model=self._model,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=_LLMQuestionSchema,
                temperature=0.3,
            ),
        )
        q = _LLMQuestionSchema.model_validate(json.loads(response.text))
        return GeneratedQuestionDraft(
            question_type=q.question_type,
            difficulty=q.difficulty,
            prompt=q.prompt,
            options=q.options,
            correct_answer=q.correct_answer,
            rubric=q.rubric,
            max_score=q.max_score,
            source_quote=q.source_quote,
        )

    async def grade_short_essay(
        self,
        question_prompt: str,
        rubric: str,
        correct_answer: str,
        student_answer: str,
        max_score: float,
    ) -> EssayGradingResult:
        if not self._client:
            raise ExamGenerationError("GEMINI_API_KEY is not configured.")

        prompt = (
            "Grade the student's short essay answer fairly against the rubric and reference answer. "
            f"Score must be between 0 and {max_score}.\n\n"
            f"Question: {question_prompt}\n"
            f"Reference Answer: {correct_answer}\n"
            f"Rubric: {rubric}\n"
            f"Student Answer: {student_answer}"
        )
        response = self._client.models.generate_content(
            model=self._model,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=_LLMGradingSchema,
                temperature=0.1,
            ),
        )
        parsed = _LLMGradingSchema.model_validate(json.loads(response.text))
        return EssayGradingResult(score=parsed.score, feedback=parsed.feedback)


class RapidFuzzCitationVerifier(CitationVerifier):
    """Verifies LLM source quotes against retrieved DocumentChunks using partial_ratio."""

    def verify(
        self,
        quote: str,
        chunks: list[DocumentChunk],
        threshold: float = 70.0,
    ) -> CitationResult:
        cleaned_quote = quote.strip()
        if not cleaned_quote or not chunks:
            return CitationResult(
                chunk_id=None,
                citation_text=cleaned_quote,
                match_score=0.0,
                is_verified=False,
                page_num=None,
            )

        best_score = 0.0
        best_chunk: DocumentChunk | None = None
        for chunk in chunks:
            score = float(fuzz.partial_ratio(cleaned_quote.lower(), chunk.content.lower()))
            if score > best_score:
                best_score = score
                best_chunk = chunk

        return CitationResult(
            chunk_id=str(best_chunk.id) if best_chunk else None,
            citation_text=cleaned_quote,
            match_score=round(best_score, 2),
            is_verified=best_score >= threshold,
            page_num=best_chunk.page_num if best_chunk else None,
        )
