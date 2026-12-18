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
_DEFAULT_BIOMETRIC_ENCRYPTION_KEY = "nivora_aead_biometric_template_secret_key_v1_2026_change_in_prod"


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
    GOOGLE_CLIENT_ID: Optional[str] = None

    SMTP_HOST: Optional[str] = None
    SMTP_PORT: int = 587
    SMTP_USERNAME: Optional[str] = None
    SMTP_PASSWORD: Optional[str] = None
    SMTP_FROM_EMAIL: Optional[str] = None
    SMTP_USE_STARTTLS: bool = True
    AUTH_PUBLIC_BASE_URL: Optional[str] = None

    MONGODB_URI: str = "mongodb://localhost:27017"
    MONGODB_DB_NAME: str = "deepguard_db"
    USE_IN_MEMORY_DB_FALLBACK: bool = True

    GEMINI_API_KEY: Optional[str] = ""
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"
    MAX_REQUEST_BYTES: int = 10_485_760
    MAX_UPLOAD_BYTES: int = 20_971_520

    # Biometric Template Protection Key (32-byte secret for AES-GCM AEAD)
    BIOMETRIC_ENCRYPTION_KEY: str = _DEFAULT_BIOMETRIC_ENCRYPTION_KEY

    # Thresholds
    FACE_MATCH_THRESHOLD: float = 0.65
    DEEPFAKE_THRESHOLD: float = 0.50
    VOICE_MATCH_THRESHOLD: float = 0.55

    # Risk Boundaries
    RISK_THRESHOLD_LOW: int = 35
    RISK_THRESHOLD_MEDIUM: int = 70
    GATEWAY_STEP_UP_RISK: float = 35.0
    GATEWAY_DENY_RISK: float = 70.0
    GATEWAY_NEW_DEVICE_STEP_UP: bool = True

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
    jwt_secret: Optional[str] = None,
    biometric_encryption_key: Optional[str] = None,
) -> None:
    """Enforce strong production JWT and biometric encryption keys."""
    environment = environment or os.getenv("ENV", settings.ENV)
    jwt_secret = jwt_secret if jwt_secret is not None else os.getenv("JWT_SECRET", settings.JWT_SECRET)
    biometric_encryption_key = (
        biometric_encryption_key
        if biometric_encryption_key is not None
        else os.getenv("BIOMETRIC_ENCRYPTION_KEY", settings.BIOMETRIC_ENCRYPTION_KEY)
    )

    if environment.strip().lower() in {"production", "prod"}:
        if not isinstance(jwt_secret, str) or not isinstance(biometric_encryption_key, str):
            raise RuntimeError("Production requires JWT_SECRET generated with `openssl rand -hex 32`.")

        normalized = jwt_secret.lower()
        weak_values = {
            _DEFAULT_JWT_SECRET.lower(),
            "secret",
            "jwtsecret",
            "changeme",
            "change-me",
            "password",
            "development",
        }

        def is_strong_hex_key(secret: str) -> bool:
            is_hex_256_bit_key = len(secret) == 64 and re.fullmatch(r"[0-9a-fA-F]{64}", secret) is not None
            if not is_hex_256_bit_key:
                return False
            key_normalized = secret.lower()
            entropy = -sum(
                (count / len(key_normalized)) * log2(count / len(key_normalized))
                for count in Counter(key_normalized).values()
            )
            repeated_pattern = any(
                len(secret) % period == 0 and secret == secret[:period] * (len(secret) // period)
                for period in range(1, len(secret) // 2 + 1)
            )
            return entropy >= 3 and not repeated_pattern

        if (
            normalized in weak_values
            or not is_strong_hex_key(jwt_secret)
        ):
            raise RuntimeError(
                "Production requires a 32-byte JWT_SECRET encoded as 64 hexadecimal "
                "characters. Generate one with `openssl rand -hex 32`; defaults, "
                "low-entropy values, and obvious repeated patterns are rejected."
            )
        if (
            biometric_encryption_key.lower() == _DEFAULT_BIOMETRIC_ENCRYPTION_KEY.lower()
            or not is_strong_hex_key(biometric_encryption_key)
        ):
            raise RuntimeError(
                "Production requires BIOMETRIC_ENCRYPTION_KEY generated with "
                "`openssl rand -hex 32`; defaults, low-entropy values, and repeated patterns are rejected."
            )


validate_production_security_settings()
