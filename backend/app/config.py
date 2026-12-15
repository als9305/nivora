import os
import re
from collections import Counter
from math import log2

try:
    from pydantic_settings import BaseSettings, SettingsConfigDict
except ImportError:
    from pydantic import BaseModel as BaseSettings
    SettingsConfigDict = None
from typing import Optional

_DEFAULT_JWT_SECRET = "deepguard_super_secret_hackathon_key_2026_change_in_prod"


class Settings(BaseSettings):
    APP_NAME: str = "Nivora"
    ENV: str = "development"
    DEBUG: bool = True
    PORT: int = 8000

    JWT_SECRET: str = _DEFAULT_JWT_SECRET
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 120
    PRE_AUTH_TOKEN_EXPIRE_MINUTES: int = 5
    JWT_ISSUER: str = "https://api.nivora.sec"
    JWT_PRE_AUTH_AUDIENCE: str = "nivora-member-pre-auth"
    JWT_MEMBER_AUDIENCE: str = "nivora-member"
    JWT_INTEGRATION_AUDIENCE: str = "nivora-integration"

    MONGODB_URI: str = "mongodb://localhost:27017"
    MONGODB_DB_NAME: str = "deepguard_db"
    USE_IN_MEMORY_DB_FALLBACK: bool = True

    GEMINI_API_KEY: Optional[str] = ""

    # Biometric Template Protection Key (32-byte secret for AES-GCM AEAD)
    BIOMETRIC_ENCRYPTION_KEY: str = "nivora_aead_biometric_template_secret_key_v1_2026_change_in_prod"

    # Thresholds
    FACE_MATCH_THRESHOLD: float = 0.65
    DEEPFAKE_THRESHOLD: float = 0.50
    VOICE_MATCH_THRESHOLD: float = 0.55

    # Risk Boundaries
    RISK_THRESHOLD_LOW: int = 35
    RISK_THRESHOLD_MEDIUM: int = 70

    # Risk Engine Weights
    WEIGHT_FACE: float = 0.20
    WEIGHT_LIVENESS: float = 0.25
    WEIGHT_DEEPFAKE: float = 0.30
    WEIGHT_VOICE: float = 0.15
    WEIGHT_DEVICE: float = 0.10

    if SettingsConfigDict is not None:
        model_config = SettingsConfigDict(
            env_file=".env",
            env_file_encoding="utf-8",
            extra="ignore"
        )
    else:
        model_config = {"extra": "ignore"}

settings = Settings()


def validate_production_security_settings(
    environment: Optional[str] = None,
    jwt_secret: Optional[str] = None
) -> None:
    """Enforce the production JWT key format and reject obvious weak values."""
    environment = environment or os.getenv("ENV", settings.ENV)
    jwt_secret = jwt_secret if jwt_secret is not None else os.getenv("JWT_SECRET", settings.JWT_SECRET)

    if environment.strip().lower() in {"production", "prod"}:
        if not isinstance(jwt_secret, str):
            raise RuntimeError("Production requires JWT_SECRET generated with `openssl rand -hex 32`.")

        secret = jwt_secret
        normalized = secret.lower()
        weak_values = {
            _DEFAULT_JWT_SECRET.lower(),
            "secret",
            "jwtsecret",
            "changeme",
            "change-me",
            "password",
            "development",
        }

        is_hex_256_bit_key = len(secret) == 64 and re.fullmatch(r"[0-9a-fA-F]{64}", secret) is not None
        character_entropy = (
            -sum(
                (count / len(normalized)) * log2(count / len(normalized))
                for count in Counter(normalized).values()
            )
            if is_hex_256_bit_key
            else 0
        )
        is_repeated_pattern = is_hex_256_bit_key and any(
            len(secret) % period == 0 and secret == secret[:period] * (len(secret) // period)
            for period in range(1, len(secret) // 2 + 1)
        )
        is_weak = (
            normalized in weak_values
            or not is_hex_256_bit_key
            or is_repeated_pattern
            or character_entropy < 3
        )
        if is_weak:
            raise RuntimeError(
                "Production requires a 32-byte JWT_SECRET encoded as 64 hexadecimal "
                "characters. Generate one with `openssl rand -hex 32`; defaults, "
                "low-entropy values, and obvious repeated patterns are rejected."
            )


validate_production_security_settings()
