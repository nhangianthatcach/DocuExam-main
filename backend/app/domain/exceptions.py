"""Domain-specific exceptions with structured error_code, message, and details."""

from typing import Any


class DomainException(Exception):
    """Base exception for all domain errors."""

    def __init__(
        self,
        message: str,
        error_code: str = "DOMAIN_ERROR",
        details: dict[str, Any] | list[Any] | str | None = None,
    ) -> None:
        self.message = message
        self.error_code = error_code
        self.details = details
        super().__init__(message)


class EntityNotFoundError(DomainException):
    def __init__(self, entity: str, identifier: str) -> None:
        super().__init__(
            message=f"{entity} with identifier '{identifier}' was not found.",
            error_code="ENTITY_NOT_FOUND",
            details={"entity": entity, "identifier": identifier},
        )


class DuplicateEmailError(DomainException):
    def __init__(self, email: str) -> None:
        super().__init__(
            message=f"A user with email '{email}' already exists.",
            error_code="DUPLICATE_EMAIL",
            details={"email": email},
        )


class InvalidCredentialsError(DomainException):
    def __init__(self) -> None:
        super().__init__(
            message="Invalid email or password.",
            error_code="INVALID_CREDENTIALS",
        )


class UnauthorizedError(DomainException):
    def __init__(self, message: str = "Authentication required.") -> None:
        super().__init__(message=message, error_code="UNAUTHORIZED")


class ForbiddenError(DomainException):
    def __init__(self, message: str = "You do not have permission to perform this action.") -> None:
        super().__init__(message=message, error_code="FORBIDDEN")


class InvalidDocumentError(DomainException):
    def __init__(
        self,
        message: str,
        error_code: str = "INVALID_DOCUMENT",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message=message, error_code=error_code, details=details)


class DocumentProcessingError(DomainException):
    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            message=message,
            error_code="DOCUMENT_PROCESSING_ERROR",
            details=details,
        )


class ExamGenerationError(DomainException):
    def __init__(self, message: str) -> None:
        super().__init__(message=message, error_code="EXAM_GENERATION_ERROR")


class InsufficientContextError(DomainException):
    def __init__(self, message: str = "Not enough document context to generate questions.") -> None:
        super().__init__(message=message, error_code="INSUFFICIENT_CONTEXT")


class InvalidRoomCodeError(DomainException):
    def __init__(self, room_code: str) -> None:
        super().__init__(
            message=f"Exam room '{room_code}' does not exist or is closed.",
            error_code="INVALID_ROOM_CODE",
        )


class RoomExpiredError(DomainException):
    def __init__(self, room_code: str) -> None:
        super().__init__(
            message=f"Exam room '{room_code}' has expired.",
            error_code="ROOM_EXPIRED",
        )


class RoomClosedError(DomainException):
    def __init__(self, room_code: str) -> None:
        super().__init__(
            message=f"Exam room '{room_code}' is currently closed.",
            error_code="ROOM_CLOSED",
        )


class SubmissionAlreadyCompletedError(DomainException):
    def __init__(self) -> None:
        super().__init__(
            message="This exam submission has already been finalized.",
            error_code="SUBMISSION_COMPLETED",
        )
