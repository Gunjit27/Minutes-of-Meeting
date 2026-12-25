from dataclasses import dataclass
import os


@dataclass(frozen=True, slots=True)
class Settings:
    database_url: str
    jwt_secret: str
    token_ttl_minutes: int = 30
    issuer: str = "debrief"
    audience: str = "debrief-api"

    def __post_init__(self) -> None:
        if not self.database_url:
            raise ValueError("DATABASE_URL is required")
        if len(self.jwt_secret.encode("utf-8")) < 32 or self.jwt_secret.startswith("replace_"):
            raise ValueError("JWT_SECRET must be a random secret of at least 32 bytes")
        if not 1 <= self.token_ttl_minutes <= 1440:
            raise ValueError("TOKEN_TTL_MINUTES must be between 1 and 1440")

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            database_url=os.environ.get("DATABASE_URL", ""),
            jwt_secret=os.environ.get("JWT_SECRET", ""),
            token_ttl_minutes=int(os.environ.get("TOKEN_TTL_MINUTES", "30")),
        )
