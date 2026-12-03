"""Phase 1 Unit Tests: Auth + RBAC + Structured Domain Exceptions."""

from uuid import UUID

import pytest

from app.application.dtos import LoginRequest, RegisterRequest
from app.application.use_cases.auth import LoginUser, RegisterUser
from app.domain.entities import User
from app.domain.exceptions import DuplicateEmailError, InvalidCredentialsError
from app.domain.repositories import UserRepository
from app.domain.services import PasswordHasher, TokenService
from app.domain.value_objects import Role


class InMemoryUserRepo(UserRepository):
    def __init__(self) -> None:
        self.users: dict[UUID, User] = {}

    async def get_by_id(self, user_id: UUID) -> User | None:
        return self.users.get(user_id)

    async def get_by_email(self, email: str) -> User | None:
        return next((u for u in self.users.values() if u.email == email), None)

    async def create(self, user: User) -> User:
        self.users[user.id] = user
        return user

    async def list_all(self, limit: int = 100, offset: int = 0) -> list[User]:
        return list(self.users.values())[offset : offset + limit]


class FakeHasher(PasswordHasher):
    def hash(self, plain_password: str) -> str:
        return f"hashed:{plain_password}"

    def verify(self, plain_password: str, hashed_password: str) -> bool:
        return hashed_password == f"hashed:{plain_password}"


class FakeTokenService(TokenService):
    def create_access_token(self, user_id: UUID, role: Role) -> str:
        return f"token:{user_id}:{role.value}"

    def decode_access_token(self, token: str) -> tuple[UUID, Role]:
        _, uid, role = token.split(":")
        return UUID(uid), Role(role)


@pytest.mark.asyncio
async def test_register_creator_login_and_duplicate_error() -> None:
    repo = InMemoryUserRepo()
    hasher = FakeHasher()
    tokens = FakeTokenService()

    reg = RegisterUser(repo, hasher, tokens)
    res = await reg.execute(
        RegisterRequest(
            email="creator@docuexam.ai",
            full_name="Creator One",
            password="secret123",
            role=Role.CREATOR,
        )
    )
    assert res.user.email == "creator@docuexam.ai"
    assert res.user.role == Role.CREATOR
    assert res.access_token.startswith("token:")

    with pytest.raises(DuplicateEmailError) as exc_info:
        await reg.execute(
            RegisterRequest(
                email="creator@docuexam.ai",
                full_name="Creator One",
                password="secret123",
                role=Role.CREATOR,
            )
        )
    assert exc_info.value.error_code == "DUPLICATE_EMAIL"

    login = LoginUser(repo, hasher, tokens)
    login_res = await login.execute(
        LoginRequest(email="creator@docuexam.ai", password="secret123")
    )
    assert login_res.user.id == res.user.id

    with pytest.raises(InvalidCredentialsError):
        await login.execute(LoginRequest(email="creator@docuexam.ai", password="wrong"))
