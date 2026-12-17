import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from fastapi import HTTPException, status

from app.database.repositories import AuthLifecycleRepository, UserRepository
from app.utils.security import (
    create_access_token,
    create_pre_auth_token,
    decode_access_token,
    decode_pre_auth_token,
)


class AuthenticationLifecycleService:
    """Coordinates opaque one-time credentials and revocable member sessions."""

    @staticmethod
    async def validate_pre_auth_token(token: str) -> Optional[Dict[str, Any]]:
        claims = decode_pre_auth_token(token)
        if (
            not claims
            or not await AuthLifecycleRepository.is_challenge_active(
                claims["jti"],
                "pre_auth",
                claims["sub"],
            )
        ):
            return None
        user = await UserRepository.get_by_id(claims["sub"])
        if (
            not user
            or user.get("email") != claims.get("email")
            or not user.get("email_verified", False)
            or user.get("password_reset_required", False)
        ):
            return None
        return claims

    @staticmethod
    async def require_pre_auth_identity(
        authorization: Optional[str],
        user_id: Optional[str] = None,
        require_biometric_consent: bool = False,
    ) -> Dict[str, Any]:
        if not authorization or not authorization.startswith("Bearer "):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={"success": False, "error_code": "INVALID_PRE_AUTH_TOKEN", "message": "Valid pre-authentication is required."},
            )
        token = authorization[7:].strip()
        claims = decode_pre_auth_token(token)
        if not claims:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={"success": False, "error_code": "INVALID_PRE_AUTH_TOKEN", "message": "Valid pre-authentication is required."},
            )
        if user_id is not None and claims.get("sub") != user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"success": False, "error_code": "IDENTITY_MISMATCH", "message": "Request identity does not match the pre-authenticated user."},
            )
        claims = await AuthenticationLifecycleService.validate_pre_auth_token(token)
        if not claims:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={"success": False, "error_code": "INVALID_PRE_AUTH_TOKEN", "message": "Pre-authentication identity is no longer valid."},
            )
        user = await UserRepository.get_by_id(claims["sub"])
        if not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={"success": False, "error_code": "INVALID_PRE_AUTH_TOKEN", "message": "Pre-authentication identity is no longer valid."},
            )
        if require_biometric_consent and not user.get("consent_biometrics", False):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"success": False, "error_code": "BIOMETRIC_CONSENT_REQUIRED", "message": "Biometric consent is required for this operation."},
            )
        return user

    @staticmethod
    def normalize_email(email: str) -> str:
        return email.strip().casefold()

    @staticmethod
    def hash_token(token: str) -> str:
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    @classmethod
    async def issue_one_time_token(
        cls,
        purpose: str,
        user_id: Optional[str],
        ttl_seconds: int,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> str:
        if ttl_seconds <= 0:
            raise ValueError("One-time token lifetime must be positive.")
        token = secrets.token_urlsafe(32)
        await AuthLifecycleRepository.create_challenge(
            token_hash=cls.hash_token(token),
            purpose=purpose,
            user_id=user_id,
            expires_at=datetime.now(timezone.utc) + timedelta(seconds=ttl_seconds),
            metadata=metadata,
        )
        return token

    @staticmethod
    async def issue_pre_auth_token(user_id: str, email: str) -> str:
        token = create_pre_auth_token({"user_id": user_id, "email": email})
        claims = decode_pre_auth_token(token)
        if not claims:
            raise RuntimeError("Could not validate newly issued pre-authentication token.")
        await AuthLifecycleRepository.create_challenge(
            token_hash=claims["jti"],
            purpose="pre_auth",
            user_id=user_id,
            expires_at=datetime.fromtimestamp(claims["exp"], timezone.utc),
        )
        return token

    @classmethod
    async def consume_one_time_token(cls, token: str, purpose: str) -> Optional[Dict[str, Any]]:
        return await AuthLifecycleRepository.consume_challenge(
            cls.hash_token(token),
            purpose,
        )

    @staticmethod
    async def enforce_rate_limit(key: str, limit: int, window_seconds: int) -> None:
        attempts = await AuthLifecycleRepository.consume_rate_limit(key, limit, window_seconds)
        if attempts > limit:
            from fastapi import HTTPException, status

            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail={"success": False, "error_code": "RATE_LIMITED", "message": "Too many attempts. Try again later."},
            )

    @staticmethod
    async def issue_access_session(user_id: str) -> str:
        token = create_access_token({"user_id": user_id})
        claims = decode_access_token(token)
        if not claims:
            raise RuntimeError("Could not validate newly issued access token.")
        expires_at = datetime.fromtimestamp(claims["exp"], timezone.utc)
        await AuthLifecycleRepository.create_session(claims["jti"], user_id, expires_at)
        return token

    @staticmethod
    async def validate_access_session(token: str) -> Optional[Dict[str, Any]]:
        claims = decode_access_token(token)
        if not claims or not await AuthLifecycleRepository.is_session_active(claims["jti"]):
            return None
        return claims

    @staticmethod
    async def require_access_identity(
        authorization: Optional[str],
        user_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        if not authorization or not authorization.startswith("Bearer "):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={"success": False, "error_code": "INVALID_ACCESS_TOKEN", "message": "Valid authentication is required."},
            )
        claims = await AuthenticationLifecycleService.validate_access_session(
            authorization[7:].strip()
        )
        if not claims:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={"success": False, "error_code": "INVALID_ACCESS_TOKEN", "message": "Valid authentication is required."},
            )
        if user_id is not None and claims.get("sub") != user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"success": False, "error_code": "IDENTITY_MISMATCH", "message": "Request identity does not match the authenticated user."},
            )
        return claims

    @staticmethod
    def otp_digest(otp: str, challenge_id: str, secret: str) -> str:
        message = f"{challenge_id}:{otp}".encode("utf-8")
        return hmac.new(secret.encode("utf-8"), message, hashlib.sha256).hexdigest()
