import time
from collections import defaultdict, deque
from typing import Callable

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.config import settings
from app.services.authentication_lifecycle_service import AuthenticationLifecycleService


class ApiSecurityMiddleware(BaseHTTPMiddleware):
    """Shared transport, size, abuse-prevention, and authentication guard."""

    def __init__(self, app):
        super().__init__(app)
        self._buckets = defaultdict(lambda: deque())

    @staticmethod
    def _secure_json(status_code: int, content: dict) -> JSONResponse:
        response = JSONResponse(status_code=status_code, content=content)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        if settings.ENV.strip().lower() in {"production", "prod"}:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response

    @staticmethod
    def _client_ip(request: Request) -> str:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",", 1)[0].strip()
        return request.client.host if request.client else "unknown"

    def _rate_limited(self, key: str, limit: int, window_seconds: int) -> bool:
        now = time.monotonic()
        bucket = self._buckets[key]
        cutoff = now - window_seconds
        while bucket and bucket[0] < cutoff:
            bucket.popleft()
        if len(bucket) >= limit:
            return True
        bucket.append(now)
        return False

    async def dispatch(self, request: Request, call_next: Callable):
        path = request.url.path

        content_length = request.headers.get("content-length")
        if content_length:
            try:
                if int(content_length) > settings.MAX_REQUEST_BYTES:
                    return self._secure_json(
                        status_code=413,
                        content={"success": False, "error_code": "REQUEST_TOO_LARGE", "message": "Request body is too large."},
                    )
            except ValueError:
                pass

        ip = self._client_ip(request)
        auth_paths = (
            "/api/auth/login",
            "/api/auth/register",
            "/api/auth/password-reset",
            "/api/auth/email",
            "/api/auth/google",
        )
        if path.startswith(auth_paths):
            if self._rate_limited(f"auth:{ip}:{path}", 20, 60):
                return self._secure_json(
                    status_code=429,
                    content={"success": False, "error_code": "RATE_LIMITED", "message": "Too many requests. Try again later."},
                )
        elif request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            if self._rate_limited(f"mutation:{ip}:{path}", 120, 60):
                return self._secure_json(
                    status_code=429,
                    content={"success": False, "error_code": "RATE_LIMITED", "message": "Too many requests. Try again later."},
                )

        public_paths = {
            "/health",
            "/docs",
            "/redoc",
            "/openapi.json",
            "/api/auth/register",
            "/api/auth/login",
            "/api/auth/google/session",
            "/api/auth/google/verify-token",
            "/api/auth/email/verification/resend",
            "/api/auth/email/verification/confirm",
            "/api/auth/password-reset/request",
            "/api/auth/password-reset/confirm",
            "/api/auth/simulate",
        }
        public = (
            path in public_paths
            or path.startswith("/docs")
            or path.startswith("/redoc")
            or path.startswith("/api/v1/recovery/")
            or path == "/api/v1/recovery/initiate"
            or path.startswith("/api/v1/transactions/")
        )
        external = path.startswith("/api/v1/integration") or path.startswith("/api/v1/integrations")

        if external:
            authorization = request.headers.get("authorization")
            client_id = request.headers.get("x-nivora-client-id")
            client_secret = request.headers.get("x-nivora-client-secret")
            authorized = False
            is_public_registration = (
                request.method == "POST"
                and (
                    path.endswith("/applications")
                    or path.endswith("/integrations/apps")
                    or path.endswith("/integration/apps")
                    or path.endswith("/integration/token")
                )
            )
            if is_public_registration:
                authorized = True
            if authorization and authorization.startswith("Bearer "):
                token = authorization[7:].strip()
                from app.utils.security import decode_jwt_token
                legacy_claims = decode_jwt_token(token)
                authorized = (
                    await AuthenticationLifecycleService.validate_access_session(token) is not None
                    or await AuthenticationLifecycleService.validate_pre_auth_token(token) is not None
                    or bool(legacy_claims and legacy_claims.get("client_id"))
                )
            if not authorized and client_id and client_secret:
                from app.database.repositories import IntegrationAppRepository
                from app.services.integration_service import _verify_secret
                app = await IntegrationAppRepository.get_by_client_id(client_id)
                authorized = bool(app and app.get("is_active", True) and _verify_secret(client_secret, app.get("client_secret_hash", "")))
            if not authorized:
                return self._secure_json(
                    status_code=401,
                    content={"success": False, "error_code": "AUTHENTICATION_REQUIRED", "message": "Valid member or integration credentials are required."},
                )
        elif path.startswith("/api/") and not public:
            authorization = request.headers.get("authorization")
            if not authorization or not authorization.startswith("Bearer "):
                return self._secure_json(
                    status_code=401,
                    content={"success": False, "error_code": "AUTHENTICATION_REQUIRED", "message": "Valid authentication is required."},
                )
            token = authorization[7:].strip()
            access_claims = await AuthenticationLifecycleService.validate_access_session(token)
            pre_auth_claims = None
            if access_claims is None:
                pre_auth_claims = await AuthenticationLifecycleService.validate_pre_auth_token(token)
            if access_claims is None and pre_auth_claims is None:
                return self._secure_json(
                    status_code=401,
                    content={"success": False, "error_code": "INVALID_ACCESS_TOKEN", "message": "Authentication is invalid, expired, or revoked."},
                )

        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "camera=(self), microphone=(self), geolocation=()"
        response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
        response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
        response.headers["Cache-Control"] = "no-store"
        if settings.ENV.strip().lower() in {"production", "prod"}:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response
