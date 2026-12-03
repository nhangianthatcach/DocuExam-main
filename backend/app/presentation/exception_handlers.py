"""Maps DomainExceptions to standardized HTTP JSON responses {error_code, message, details}."""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.domain.exceptions import (
    DocumentProcessingError,
    DomainException,
    DuplicateEmailError,
    EntityNotFoundError,
    ExamGenerationError,
    ForbiddenError,
    InsufficientContextError,
    InvalidCredentialsError,
    InvalidDocumentError,
    InvalidRoomCodeError,
    RoomClosedError,
    RoomExpiredError,
    SubmissionAlreadyCompletedError,
    UnauthorizedError,
)

_STATUS_MAP: dict[type[DomainException], int] = {
    EntityNotFoundError: 404,
    DuplicateEmailError: 409,
    InvalidCredentialsError: 401,
    UnauthorizedError: 401,
    ForbiddenError: 403,
    InvalidDocumentError: 400,
    DocumentProcessingError: 422,
    ExamGenerationError: 502,
    InsufficientContextError: 422,
    InvalidRoomCodeError: 404,
    RoomExpiredError: 410,
    RoomClosedError: 403,
    SubmissionAlreadyCompletedError: 409,
}


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainException)
    async def domain_exception_handler(_: Request, exc: DomainException) -> JSONResponse:
        status_code = _STATUS_MAP.get(type(exc), 400)
        return JSONResponse(
            status_code=status_code,
            content={
                "error_code": exc.error_code,
                "message": exc.message,
                "details": exc.details,
            },
        )
