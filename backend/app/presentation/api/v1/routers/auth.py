"""Auth Router."""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.application.dtos import AuthResponse, LoginRequest, RegisterRequest, UserDTO
from app.application.use_cases.auth import LoginUser, RegisterUser
from app.domain.entities import User
from app.infrastructure.persistence.repositories import SQLAlchemyUserRepository
from app.infrastructure.security.auth import BcryptPasswordHasher, JWTTokenService
from app.presentation.dependencies import (
    get_current_user,
    get_password_hasher,
    get_token_service,
    get_user_repo,
)

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post("/register", response_model=AuthResponse, status_code=201)
async def register(
    body: RegisterRequest,
    user_repo: Annotated[SQLAlchemyUserRepository, Depends(get_user_repo)],
    hasher: Annotated[BcryptPasswordHasher, Depends(get_password_hasher)],
    token_service: Annotated[JWTTokenService, Depends(get_token_service)],
) -> AuthResponse:
    return await RegisterUser(user_repo, hasher, token_service).execute(body)


@router.post("/login", response_model=AuthResponse)
async def login(
    body: LoginRequest,
    user_repo: Annotated[SQLAlchemyUserRepository, Depends(get_user_repo)],
    hasher: Annotated[BcryptPasswordHasher, Depends(get_password_hasher)],
    token_service: Annotated[JWTTokenService, Depends(get_token_service)],
) -> AuthResponse:
    return await LoginUser(user_repo, hasher, token_service).execute(body)


@router.get("/me", response_model=UserDTO)
async def get_me(current_user: Annotated[User, Depends(get_current_user)]) -> UserDTO:
    return UserDTO.model_validate(current_user)
