import time
import secrets
import hmac
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional
import httpx
from fastapi import APIRouter, Header, HTTPException, Request, status
from app.schemas.auth import (
    UserRegisterRequest, UserRegisterResponse,
    UserLoginRequest, UserLoginResponse, DemoRequest,
    EmailAddressRequest, OneTimeTokenRequest, PasswordResetConfirmRequest,
    GoogleSessionResponse, GoogleVerifyTokenRequest, GoogleVerifyTokenResponse
)
from app.database.repositories import (
    AuthLifecycleRepository,
    FaceTemplateRepository,
    UserRepository,
    VoiceTemplateRepository,
)
from app.config import settings
from app.utils.security import decode_pre_auth_token, hash_password, verify_password
from app.utils.logging import logger
from app.services.privacy_service import PrivacyService
from app.services.authentication_lifecycle_service import AuthenticationLifecycleService
from app.services.email_delivery_service import EmailDeliveryService

router = APIRouter(prefix="/api/auth", tags=["Authentication"])
_DUMMY_PASSWORD_HASH = hash_password("not-a-real-user-password")

# Available active liveness challenge pool
LIVENESS_POOL = ["BLINK", "TURN_LEFT", "TURN_RIGHT", "SMILE", "NOD"]


def _email_token_message(token: str, action: str) -> str:
    endpoint = {
        "verification": "email/verification/confirm",
        "password reset": "password-reset/confirm",
        "account recovery": "recovery/verify",
    }[action]
    base_url = (settings.AUTH_PUBLIC_BASE_URL or "").rstrip("/")
    url = f"{base_url}/api/auth/{endpoint}" if base_url else f"/api/auth/{endpoint}"
    return (
        f"Use this one-time {action} token by submitting it to {url}.\n"
        f"Token: {token}\n"
        "If you did not request this, you can ignore this message."
    )


def _request_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


async def _limit_auth_request(
    request: Request,
    operation: str,
    identity: Optional[str] = None,
    identity_limit: int = 8,
) -> None:
    await AuthenticationLifecycleService.enforce_rate_limit(
        f"{operation}:ip:{_request_ip(request)}",
        limit=40,
        window_seconds=60,
    )
    if identity:
        await AuthenticationLifecycleService.enforce_rate_limit(
            f"{operation}:identity:{identity}",
            limit=identity_limit,
            window_seconds=900,
        )


def _require_email_delivery() -> None:
    if not EmailDeliveryService.is_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "success": False,
                "error_code": "EMAIL_DELIVERY_UNAVAILABLE",
                "message": "Email delivery is not configured.",
            },
        )


async def _purge_biometric_templates(user_id: str) -> None:
    try:
        await FaceTemplateRepository.delete_template(user_id)
        await VoiceTemplateRepository.delete_template(user_id)
    except RuntimeError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "success": False,
                "error_code": "BIOMETRIC_CLEANUP_UNAVAILABLE",
                "message": "Account recovery is temporarily unavailable.",
            },
        ) from None


async def _verify_google_id_token(id_token: str) -> Dict[str, Any]:
    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            response = await client.get(
                "https://oauth2.googleapis.com/tokeninfo",
                params={"id_token": id_token},
            )
    except httpx.HTTPError as exc:
        logger.warning("Google ID token verification request failed.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"success": False, "error_code": "GOOGLE_VERIFICATION_UNAVAILABLE", "message": "Google token verification is temporarily unavailable."},
        ) from exc
    if response.status_code != 200:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"success": False, "error_code": "INVALID_ID_TOKEN", "message": "Google ID token validation failed."},
        )
    try:
        claims = response.json()
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"success": False, "error_code": "INVALID_ID_TOKEN", "message": "Google ID token validation failed."},
        ) from exc
    if not isinstance(claims, dict):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"success": False, "error_code": "INVALID_ID_TOKEN", "message": "Google ID token claims are invalid."},
        )
    return claims


@router.post("/register", response_model=UserRegisterResponse)
async def register_user(req: UserRegisterRequest, request: Request):
    _require_email_delivery()
    user_name = (req.name or req.full_name or req.username).strip()
    user_email = AuthenticationLifecycleService.normalize_email(req.email)
    org_name = (req.organization or "Default Enterprise").strip()
    await _limit_auth_request(request, "register", user_email, identity_limit=4)

    existing_user = await UserRepository.get_by_email(user_email)
    if existing_user:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail={"success": False, "message": "An account with this email already exists. Please log in."})

    user_data = {
        "name": user_name,
        "email": user_email,
        "organization": org_name,
        "consent_biometrics": bool(req.consent_biometrics),
        "password_hash": hash_password(req.password),
        "email_verified": False,
        "auth_provider": "password",
        "password_reset_required": True,
    }

    user_id = await UserRepository.create_user(user_data)

    verification_token = await AuthenticationLifecycleService.issue_one_time_token(
        purpose="email_verification",
        user_id=user_id,
        ttl_seconds=3600,
    )
    try:
        await EmailDeliveryService.send_security_email(
            user_email,
            "Verify your NIVORA account",
            _email_token_message(verification_token, "verification"),
        )
    except RuntimeError as exc:
        logger.warning("Account verification email could not be delivered.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"success": False, "error_code": "EMAIL_DELIVERY_FAILED", "message": "Email delivery is temporarily unavailable."},
        ) from exc
    logger.info("New unverified member account created.")

    if req.consent_biometrics:
        try:
            await PrivacyService.record_biometric_consent(
                user_id=user_id,
                tenant_id=org_name,
                purpose="MULTIMODAL_AUTHENTICATION_AND_FRAUD_PREVENTION",
                retention_days=365,
                jurisdiction="BIPA_AND_GDPR_COMPLIANT"
            )
        except Exception as e:
            logger.warning(f"Could not record formal consent during registration: {e}")

    return UserRegisterResponse(
        success=True,
        user_id=user_id,
        email=user_email,
        name=user_name,
        organization=org_name,
        message=(
            "Registration created. Verify your email, then reset your password before logging in. "
            "Complete biometric enrollment after verification."
        )
    )


@router.post("/email/verification/resend")
async def resend_email_verification(req: EmailAddressRequest, request: Request):
    _require_email_delivery()
    email = AuthenticationLifecycleService.normalize_email(req.email)
    await _limit_auth_request(request, "email_verification", email, identity_limit=3)
    user = await UserRepository.get_by_email(email)
    if user and not user.get("email_verified", False):
        token = await AuthenticationLifecycleService.issue_one_time_token(
            purpose="email_verification",
            user_id=user["user_id"],
            ttl_seconds=3600,
        )
        try:
            await EmailDeliveryService.send_security_email(
                email,
                "Verify your NIVORA account",
                _email_token_message(token, "verification"),
            )
        except RuntimeError as exc:
            logger.warning("Account verification email could not be delivered.")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail={"success": False, "error_code": "EMAIL_DELIVERY_FAILED", "message": "Email delivery is temporarily unavailable."},
            ) from exc
    return {"success": True, "message": "If the account requires verification, instructions have been sent."}


@router.post("/email/verification/confirm")
async def confirm_email_verification(req: OneTimeTokenRequest):
    challenge = await AuthenticationLifecycleService.consume_one_time_token(
        req.token,
        "email_verification",
    )
    if not challenge or not challenge.get("user_id"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"success": False, "error_code": "INVALID_OR_EXPIRED_TOKEN", "message": "Verification token is invalid or expired."},
        )
    user = await UserRepository.get_by_id(challenge["user_id"])
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found.")

    await AuthLifecycleRepository.revoke_user_sessions(challenge["user_id"])
    await AuthLifecycleRepository.revoke_user_pre_auth_challenges(challenge["user_id"])
    await _purge_biometric_templates(challenge["user_id"])
    updated = await UserRepository.update_user(
        challenge["user_id"],
        {
            "email_verified": True,
            "email_verified_at": datetime.now(timezone.utc).isoformat(),
            "password_reset_required": True,
        },
    )
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found.")
    return {
        "success": True,
        "message": "Email address verified. Reset your password before logging in.",
        "password_reset_required": True,
    }


@router.post("/password-reset/request")
async def request_password_reset(req: EmailAddressRequest, request: Request):
    _require_email_delivery()
    email = AuthenticationLifecycleService.normalize_email(req.email)
    await _limit_auth_request(request, "password_reset", email, identity_limit=3)
    user = await UserRepository.get_by_email(email)
    if user and user.get("email_verified", False):
        token = await AuthenticationLifecycleService.issue_one_time_token(
            purpose="password_reset",
            user_id=user["user_id"],
            ttl_seconds=900,
        )
        try:
            await EmailDeliveryService.send_security_email(
                email,
                "Reset your NIVORA password",
                _email_token_message(token, "password reset"),
            )
        except RuntimeError as exc:
            logger.warning("Password reset email could not be delivered.")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail={"success": False, "error_code": "EMAIL_DELIVERY_FAILED", "message": "Email delivery is temporarily unavailable."},
            ) from exc
    return {"success": True, "message": "If the account exists, password reset instructions have been sent."}


@router.post("/password-reset/confirm")
async def confirm_password_reset(req: PasswordResetConfirmRequest):
    challenge = await AuthenticationLifecycleService.consume_one_time_token(
        req.token,
        "password_reset",
    )
    if not challenge or not challenge.get("user_id"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"success": False, "error_code": "INVALID_OR_EXPIRED_TOKEN", "message": "Reset token is invalid or expired."},
        )
    reset_fields = {
        "password_hash": hash_password(req.password),
        "password_changed_at": datetime.now(timezone.utc).isoformat(),
        "password_reset_required": False,
    }
    user = await UserRepository.get_by_id(challenge["user_id"])
    if user and user.get("google_link_pending"):
        await _purge_biometric_templates(challenge["user_id"])
        reset_fields["google_link_pending"] = False

    await AuthLifecycleRepository.revoke_user_sessions(challenge["user_id"])
    await AuthLifecycleRepository.revoke_user_pre_auth_challenges(challenge["user_id"])

    updated = await UserRepository.update_user(
        challenge["user_id"],
        reset_fields,
    )
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found.")
    return {"success": True, "message": "Password updated. Log in again to continue."}


@router.post("/logout")
async def logout(authorization: Optional[str] = Header(None, alias="Authorization")):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"success": False, "error_code": "INVALID_ACCESS_TOKEN", "message": "A valid access token is required."},
        )
    token = authorization[7:].strip()
    claims = await AuthenticationLifecycleService.validate_access_session(token)
    if not claims:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"success": False, "error_code": "INVALID_ACCESS_TOKEN", "message": "Access token is invalid, expired, or revoked."},
        )
    await AuthLifecycleRepository.revoke_session(claims["jti"], claims["sub"])
    return {"success": True, "message": "Session ended."}


@router.get("/google/session", response_model=GoogleSessionResponse)
async def get_google_oauth_session(request: Request):
    """
    Generates a secure state and nonce for Google OAuth 2.0 / OpenID Connect.
    Prevents CSRF and token replay attacks.
    """
    if not settings.GOOGLE_CLIENT_ID:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"success": False, "error_code": "GOOGLE_OAUTH_NOT_CONFIGURED", "message": "Google Sign-In is not configured."},
        )
    await _limit_auth_request(request, "google_session")

    state = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(32)
    await AuthLifecycleRepository.create_challenge(
        token_hash=AuthenticationLifecycleService.hash_token(state),
        purpose="google_oauth",
        user_id=None,
        expires_at=datetime.now(timezone.utc) + timedelta(seconds=600),
        metadata={"nonce_hash": AuthenticationLifecycleService.hash_token(nonce)},
    )
    return GoogleSessionResponse(
        success=True,
        state=state,
        nonce=nonce,
        client_id=settings.GOOGLE_CLIENT_ID
    )

@router.post("/google/verify-token", response_model=GoogleVerifyTokenResponse)
async def verify_google_token(req: GoogleVerifyTokenRequest, request: Request):
    """
    Validates a Google OAuth 2.0 / OIDC ID token on the backend.
    Enforces state/nonce validation, prevents duplicate accounts, and safely links accounts.
    """
    await _limit_auth_request(request, "google_verify")
    state_record = await AuthLifecycleRepository.consume_challenge(
        AuthenticationLifecycleService.hash_token(req.state),
        "google_oauth",
    )
    if not state_record:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"success": False, "error_code": "INVALID_STATE", "message": "Invalid or expired OAuth state parameter. Please retry Google Sign-In."},
        )
    expected_nonce_hash = state_record.get("metadata", {}).get("nonce_hash", "")
    supplied_nonce_hash = AuthenticationLifecycleService.hash_token(req.nonce)
    if not hmac.compare_digest(expected_nonce_hash, supplied_nonce_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"success": False, "error_code": "NONCE_MISMATCH", "message": "Google OAuth nonce does not match the initialized session."},
        )

    id_token = req.id_token.strip()
    if not id_token or not settings.GOOGLE_CLIENT_ID:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST if not id_token else status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "success": False,
                "error_code": "MISSING_TOKEN" if not id_token else "GOOGLE_OAUTH_NOT_CONFIGURED",
                "message": "Google ID token is required." if not id_token else "Google Sign-In is not configured.",
            },
        )

    claims = await _verify_google_id_token(id_token)

    issuer = claims.get("iss", "")
    if (
        issuer not in ("accounts.google.com", "https://accounts.google.com")
        or claims.get("aud") != settings.GOOGLE_CLIENT_ID
        or (claims.get("azp") and claims.get("azp") != settings.GOOGLE_CLIENT_ID)
        or not claims.get("sub")
        or not isinstance(claims.get("email"), str)
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"success": False, "error_code": "INVALID_ID_TOKEN", "message": "Google ID token claims are invalid."},
        )

    try:
        expires_at = int(claims.get("exp", 0))
    except (TypeError, ValueError):
        expires_at = 0
    if expires_at <= int(time.time()):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"success": False, "error_code": "EXPIRED_ID_TOKEN", "message": "Google ID token has expired."},
        )

    if str(claims.get("email_verified", "")).lower() != "true":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"success": False, "error_code": "EMAIL_NOT_VERIFIED", "message": "Google account email is not verified by Google."}
        )

    token_nonce = claims.get("nonce")
    if not isinstance(token_nonce, str) or not hmac.compare_digest(
        AuthenticationLifecycleService.hash_token(token_nonce),
        expected_nonce_hash,
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"success": False, "error_code": "NONCE_MISMATCH", "message": "Google ID token nonce does not match session nonce."}
        )

    email = AuthenticationLifecycleService.normalize_email(claims["email"])
    name = claims.get("name") or email.split("@")[0]
    google_sub = claims["sub"]
    org = "Enterprise Workspace"

    # 3. Account Linking & Duplicate Prevention
    existing_user = await UserRepository.get_by_email(email)
    is_new_user = False

    if existing_user:
        user_id = existing_user["user_id"]
        if existing_user.get("google_link_pending") or (
            existing_user.get("password_reset_required")
            and existing_user.get("email_verified", False)
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "success": False,
                    "error_code": "PASSWORD_RESET_REQUIRED",
                    "message": "Reset the account password through its verified email before linking Google Sign-In.",
                },
            )
        if (
            existing_user.get("auth_provider") == "password"
            and not existing_user.get("email_verified", False)
        ):
            await AuthLifecycleRepository.revoke_user_sessions(user_id)
            await AuthLifecycleRepository.revoke_user_pre_auth_challenges(user_id)
            updated = await UserRepository.update_user(
                user_id,
                {
                    "password_hash": hash_password(secrets.token_urlsafe(48)),
                    "email_verified": True,
                    "email_verified_at": datetime.now(timezone.utc).isoformat(),
                    "consent_biometrics": False,
                    "google_link_pending": True,
                    "password_reset_required": True,
                },
            )
            if not updated:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail={"success": False, "error_code": "ACCOUNT_RECOVERY_REQUIRED", "message": "Could not secure the pending account."},
                )
            await _purge_biometric_templates(user_id)
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "success": False,
                    "error_code": "PASSWORD_RESET_REQUIRED",
                    "message": "This pending account was secured. Reset its password through the verified email before linking Google Sign-In.",
                },
            )
        updated = await UserRepository.update_user(user_id, {
            "google_sub": google_sub,
            "google_linked": True,
            "auth_provider": "google",
            "email_verified": True,
        })
        if not updated:
            raise HTTPException(status_code=503, detail={"success": False, "message": "Could not update account."})
        org = existing_user.get("organization") or org
        name = existing_user.get("name") or name
    else:
        is_new_user = True
        user_data = {
            "name": name,
            "email": email,
            "organization": org,
            "auth_provider": "google",
            "google_sub": google_sub,
            "google_linked": True,
            "consent_biometrics": False,
            "email_verified": True,
        }
        user_id = await UserRepository.create_user(user_data)
        logger.info("New verified Google member account created.")

    # 4. Check biometric enrollment state for returning or incomplete user
    face_doc = await FaceTemplateRepository.get_template_by_user_id(user_id)
    voice_doc = await VoiceTemplateRepository.get_template_by_user_id(user_id)
    face_enrolled = face_doc is not None
    voice_enrolled = voice_doc is not None

    if not face_enrolled:
        onboarding_step = "FACE"
    elif not voice_enrolled:
        onboarding_step = "VOICE"
    else:
        onboarding_step = None

    pre_auth_token = await AuthenticationLifecycleService.issue_pre_auth_token(user_id, email)

    return GoogleVerifyTokenResponse(
        success=True,
        token=pre_auth_token,
        user_id=user_id,
        email=email,
        name=name,
        organization=org,
        requires_biometrics=True,
        is_new_user=is_new_user,
        onboarding_step=onboarding_step,
        face_enrolled=face_enrolled,
        voice_enrolled=voice_enrolled,
        message="Google account identity verified successfully. Proceeding to biometric verification."
    )

@router.post("/demo-request")
async def request_demo(req: DemoRequest):
    """
    Enterprise sales lead capture endpoint for demo / trial inquiries.
    """
    logger.info(f"[NIVORA DEMO REQUEST] From {req.name} ({req.email}) at {req.organization} [Volume: {req.estimated_volume}]")
    return {
        "success": True,
        "message": "Thank you for requesting an enterprise trial. A Nivora identity architect will reach out within 24 business hours.",
        "data": {
            "name": req.name,
            "organization": req.organization,
            "email": req.email
        }
    }

@router.post("/enroll-face")
async def enroll_face(
    req: dict,
    authorization: Optional[str] = Header(None, alias="Authorization"),
):
    """
    Legacy face-enrollment endpoint secured by the same pre-auth identity and
    persisted-enrollment requirements as the versioned face API.
    """
    token = authorization[7:].strip() if authorization and authorization.startswith("Bearer ") else ""
    claims = decode_pre_auth_token(token) if token else None
    if not claims:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "success": False,
                "error_code": "INVALID_PRE_AUTH_TOKEN",
                "message": "Valid pre-authentication is required.",
            },
        )

    user = await AuthenticationLifecycleService.require_pre_auth_identity(
        authorization,
        claims["sub"],
        require_biometric_consent=True,
    )
    requested_user_id = req.get("user_id")
    requested_email = req.get("email")
    if (
        (requested_user_id is not None and requested_user_id != user["user_id"])
        or (
            requested_email is not None
            and (
                not isinstance(requested_email, str)
                or AuthenticationLifecycleService.normalize_email(requested_email) != user["email"]
            )
        )
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "success": False,
                "error_code": "IDENTITY_MISMATCH",
                "message": "Enrollment identity does not match the authenticated user.",
            },
        )

    if req.get("face_embedding") is not None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "success": False,
                "error_code": "CLIENT_EMBEDDING_NOT_ACCEPTED",
                "message": "Face enrollment requires image samples processed by the server.",
            },
        )

    images = req.get("images_base64")
    if images is None:
        image = req.get("image_base64") or req.get("face_image") or req.get("image")
        images = [image] if image else []
    if not isinstance(images, list) or any(not isinstance(image, str) or not image for image in images):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "success": False,
                "error_code": "INVALID_ENROLLMENT_IMAGES",
                "message": "Face enrollment requires a list of base64 image samples.",
            },
        )

    try:
        from app.services.face_service import FaceService

        result = await FaceService.enroll_face(
            user["user_id"],
            images,
            challenge=req.get("challenge"),
            challenge_evidence=req.get("challenge_evidence"),
        )
    except Exception:
        logger.error("Legacy face enrollment failed.", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error_code": "FACE_ENROLLMENT_FAILED",
                "message": "Face enrollment could not be completed.",
            },
        ) from None

    if not isinstance(result, dict) or result.get("success") is not True:
        if not isinstance(result, dict):
            result = {}
        error_code = result.get("error_code") or "FACE_ENROLLMENT_FAILED"
        raise HTTPException(
            status_code=(
                status.HTTP_503_SERVICE_UNAVAILABLE
                if error_code == "TEMPLATE_PERSISTENCE_FAILED"
                else status.HTTP_400_BAD_REQUEST
            ),
            detail={
                "success": False,
                "error_code": error_code,
                "message": result.get("message") or "Face enrollment could not be completed.",
            },
        )

    template = await FaceTemplateRepository.get_template_by_user_id(user["user_id"])
    template_id = result.get("template_id")
    if (
        result.get("persisted") is not True
        or not template_id
        or not template
        or template.get("user_id") != user["user_id"]
        or template.get("template_id") != template_id
        or "encrypted_template" not in template
        or "embedding" in template
    ):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "success": False,
                "error_code": "TEMPLATE_PERSISTENCE_FAILED",
                "message": "Face enrollment could not be confirmed in secure storage.",
            },
        )

    return {
        "success": True,
        "user_id": user["user_id"],
        "email": user["email"],
        "face_enrolled": True,
        "enrolled": True,
        "persisted": True,
        "template_id": template_id,
        "message": result.get("message") or "Face profile baseline enrolled successfully.",
    }

@router.post("/login", response_model=UserLoginResponse)
async def login_user(req: UserLoginRequest, request: Request):
    email = AuthenticationLifecycleService.normalize_email(req.email)
    await _limit_auth_request(request, "login", email, identity_limit=8)
    user = await UserRepository.get_by_email(email)
    password_valid = verify_password(
        req.password,
        user.get("password_hash", _DUMMY_PASSWORD_HASH) if user else _DUMMY_PASSWORD_HASH,
    )
    if not user or not password_valid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"success": False, "error_code": "INVALID_CREDENTIALS", "message": "Invalid email or password."}
        )

    if not user.get("email_verified", False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "success": False,
                "error_code": "EMAIL_NOT_VERIFIED",
                "message": "Verify your email address before logging in.",
            },
        )
    if user.get("password_reset_required", False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "success": False,
                "error_code": "PASSWORD_RESET_REQUIRED",
                "message": "Reset your password through your verified email before logging in.",
            },
        )

    # Check enrollment status to recover incomplete enrollment
    face_doc = await FaceTemplateRepository.get_template_by_user_id(user["user_id"])
    voice_doc = await VoiceTemplateRepository.get_template_by_user_id(user["user_id"])
    face_enrolled = face_doc is not None
    voice_enrolled = voice_doc is not None

    if not face_enrolled:
        onboarding_step = "FACE"
    elif not voice_enrolled:
        onboarding_step = "VOICE"
    else:
        onboarding_step = None

    # Pick 2 random liveness challenges
    selected_challenges = secrets.SystemRandom().sample(LIVENESS_POOL, 2)
    challenge_phrase = f"Secure verification {secrets.randbelow(9000) + 1000}"
    pre_auth_token = await AuthenticationLifecycleService.issue_pre_auth_token(user["user_id"], email)

    return UserLoginResponse(
        success=True,
        token=pre_auth_token,
        user_id=user["user_id"],
        email=user["email"],
        name=user["name"],
        organization=user.get("organization", "Default Enterprise"),
        requires_biometrics=True,
        challenge_phrase=challenge_phrase,
        liveness_challenges=selected_challenges,
        onboarding_step=onboarding_step,
        face_enrolled=face_enrolled,
        voice_enrolled=voice_enrolled,
        message="Password verified. Complete biometric authentication to receive an access token."
    )
