"""Authentication Use Cases."""

from app.application.dtos import AuthResponse, LoginRequest, RegisterRequest, UserDTO
from app.domain.entities import User
from app.domain.exceptions import DuplicateEmailError, InvalidCredentialsError
from app.domain.repositories import UserRepository
from app.domain.services import PasswordHasher, TokenService


class RegisterUser:
    def __init__(
        self,
        user_repo: UserRepository,
        password_hasher: PasswordHasher,
        token_service: TokenService,
    ) -> None:
        self._user_repo = user_repo
        self._hasher = password_hasher
        self._token_service = token_service

    async def execute(self, request: RegisterRequest) -> AuthResponse:
        existing = await self._user_repo.get_by_email(request.email)
        if existing is not None:
            raise DuplicateEmailError(request.email)

        user = User(
            email=request.email,
            full_name=request.full_name,
            password_hash=self._hasher.hash(request.password),
            role=request.role,
        )
        created = await self._user_repo.create(user)
        token = self._token_service.create_access_token(created.id, created.role)
        return AuthResponse(access_token=token, user=UserDTO.model_validate(created))


class LoginUser:
    def __init__(
        self,
        user_repo: UserRepository,
        password_hasher: PasswordHasher,
        token_service: TokenService,
    ) -> None:
        self._user_repo = user_repo
        self._hasher = password_hasher
        self._token_service = token_service

    async def execute(self, request: LoginRequest) -> AuthResponse:
        user = await self._user_repo.get_by_email(request.email)
        if user is None or not self._hasher.verify(request.password, user.password_hash):
            raise InvalidCredentialsError()

        token = self._token_service.create_access_token(user.id, user.role)
        return AuthResponse(access_token=token, user=UserDTO.model_validate(user))
