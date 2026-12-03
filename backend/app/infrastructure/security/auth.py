"""Security implementations: bcrypt PasswordHasher & JWT TokenService."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

import bcrypt
from jose import JWTError, jwt

from app.domain.exceptions import UnauthorizedError
from app.domain.services import PasswordHasher, TokenService
from app.domain.value_objects import Role


class BcryptPasswordHasher(PasswordHasher):
    def hash(self, plain_password: str) -> str:
        salt = bcrypt.gensalt()
        return bcrypt.hashpw(plain_password.encode("utf-8"), salt).decode("utf-8")

    def verify(self, plain_password: str, hashed_password: str) -> bool:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"),
            hashed_password.encode("utf-8"),
        )


class JWTTokenService(TokenService):
    def __init__(self, secret_key: str, algorithm: str = "HS256", expire_minutes: int = 1440) -> None:
        self._secret_key = secret_key
        self._algorithm = algorithm
        self._expire_minutes = expire_minutes

    def create_access_token(self, user_id: UUID, role: Role) -> str:
        now = datetime.now(UTC)
        payload = {
            "sub": str(user_id),
            "role": role.value,
            "iat": now,
            "exp": now + timedelta(minutes=self._expire_minutes),
        }
        return jwt.encode(payload, self._secret_key, algorithm=self._algorithm)

    def decode_access_token(self, token: str) -> tuple[UUID, Role]:
        try:
            payload = jwt.decode(token, self._secret_key, algorithms=[self._algorithm])
            sub = payload.get("sub")
            role_str = payload.get("role")
            if not sub or not role_str:
                raise UnauthorizedError("Invalid token payload.")
            return UUID(sub), Role(role_str)
        except (JWTError, ValueError) as exc:
            raise UnauthorizedError("Could not validate credentials.") from exc
