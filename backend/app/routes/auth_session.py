"""
Authentication Session & Expiry Management API Router.
Enforces server-authoritative session start times, countdown expiry, and replay protection.
"""

from fastapi import APIRouter, Header, HTTPException, status
from pydantic import BaseModel, Field
from typing import Optional, Dict, Any
from app.services.voice_service import VoiceSessionManager
from app.services.authentication_lifecycle_service import AuthenticationLifecycleService
from app.utils.logging import logger

router = APIRouter(prefix="/api/v1/auth-session", tags=["Authentication Session Management"])


async def _pre_auth_identity(authorization: Optional[str]) -> Optional[str]:
    if not authorization or not authorization.startswith("Bearer "):
        return None
    claims = await AuthenticationLifecycleService.validate_pre_auth_token(
        authorization[7:].strip()
    )
    return claims.get("sub") if claims else None


class StartAuthSessionRequest(BaseModel):
    user_id: Optional[str] = Field(None, description="User ID for which to initiate the authentication session")
    ttl_seconds: Optional[int] = Field(300, description="Server-enforced session lifetime in seconds (default: 300s / 5 minutes)")
    integration_request_id: Optional[str] = Field(None, description="External application integration transaction ID if applicable")


class RestartAuthSessionRequest(BaseModel):
    user_id: Optional[str] = Field(None, description="User ID restarting authentication")
    ttl_seconds: Optional[int] = Field(300, description="Session duration for the restarted attempt")


@router.post("/start", response_model=Dict[str, Any])
async def start_auth_session(
    req: Optional[StartAuthSessionRequest] = None,
    authorization: Optional[str] = Header(None, alias="Authorization"),
):
    """
    Initiates a new server-controlled authentication attempt with an authoritative expiry timestamp.
    Defaults to 300 seconds (5 minutes) expiry window.
    """
    try:
        user_id = await _pre_auth_identity(authorization)
        if not user_id:
            raise HTTPException(status_code=401, detail={"success": False, "message": "Valid pre-authentication is required."})
        if req and req.user_id and req.user_id != user_id:
            raise HTTPException(status_code=403, detail={"success": False, "message": "Session identity does not match the pre-authenticated user."})
        ttl_seconds = req.ttl_seconds if req and req.ttl_seconds is not None else 300
        if ttl_seconds < 1:
            raise HTTPException(status_code=422, detail={"success": False, "message": "Session lifetime must be positive."})
        ttl_seconds = min(ttl_seconds, 300)
        integration_request_id = req.integration_request_id if req else None

        session_doc = VoiceSessionManager.create_session(
            user_id=user_id,
            purpose="VERIFY",
            ttl_seconds=ttl_seconds,
            integration_request_id=integration_request_id
        )

        return {
            "success": True,
            "session_id": session_doc["session_id"],
            "user_id": session_doc.get("user_id"),
            "created_at": session_doc["created_at"],
            "expires_at": session_doc["expires_at"],
            "expires_in": session_doc["expires_in"],
            "duration_seconds": session_doc["duration_seconds"],
            "challenge_phrase": session_doc["challenge_phrase"],
            "status": "ACTIVE",
            "message": f"Authentication attempt initiated. Valid for {ttl_seconds} seconds."
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error starting authentication session: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"success": False, "message": "Authentication session could not be started."}
        )


@router.get("/{session_id}/status", response_model=Dict[str, Any])
async def get_session_status(
    session_id: str,
    authorization: Optional[str] = Header(None, alias="Authorization"),
):
    """
    Queries real-time server-side session expiry and remaining seconds.
    Used by frontend to synchronize the countdown timer across page loads and network reconnects.
    """
    try:
        user_id = await _pre_auth_identity(authorization)
        if not user_id:
            raise HTTPException(status_code=401, detail={"success": False, "message": "Valid pre-authentication is required."})
        status_info = VoiceSessionManager.get_session_status(session_id)
        if not status_info.get("exists"):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"success": False, "status": "NOT_FOUND", "message": "Authentication session not found."}
            )
        if status_info.get("user_id") != user_id:
            raise HTTPException(status_code=403, detail={"success": False, "message": "Session does not belong to this user."})
        status_info.pop("challenge_phrase", None)
        return {
            "success": True,
            **status_info
        }
    except HTTPException:
        raise
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error checking session status for {session_id}: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"success": False, "message": "Authentication session status is unavailable."}
        )


@router.post("/{session_id}/restart", response_model=Dict[str, Any])
async def restart_auth_session(
    session_id: str,
    req: Optional[RestartAuthSessionRequest] = None,
    authorization: Optional[str] = Header(None, alias="Authorization"),
):
    """
    Explicitly invalidates an expired or failed authentication attempt and creates a fresh session.
    """
    try:
        user_id = await _pre_auth_identity(authorization)
        if not user_id:
            raise HTTPException(status_code=401, detail={"success": False, "message": "Valid pre-authentication is required."})
        status_info = VoiceSessionManager.get_session_status(session_id)
        if not status_info.get("exists") or status_info.get("user_id") != user_id:
            raise HTTPException(status_code=404, detail={"success": False, "message": "Authentication session not found."})
        if req and req.user_id and req.user_id != user_id:
            raise HTTPException(status_code=403, detail={"success": False, "message": "Session identity does not match the pre-authenticated user."})
        # Invalidate old session
        VoiceSessionManager.expire_session(session_id)

        ttl_seconds = req.ttl_seconds if req and req.ttl_seconds is not None else 300
        if ttl_seconds < 1:
            raise HTTPException(status_code=422, detail={"success": False, "message": "Session lifetime must be positive."})
        ttl_seconds = min(ttl_seconds, 300)

        new_session = VoiceSessionManager.create_session(
            user_id=user_id,
            purpose="VERIFY",
            ttl_seconds=ttl_seconds
        )

        return {
            "success": True,
            "session_id": new_session["session_id"],
            "previous_session_id": session_id,
            "user_id": new_session.get("user_id"),
            "created_at": new_session["created_at"],
            "expires_at": new_session["expires_at"],
            "expires_in": new_session["expires_in"],
            "duration_seconds": new_session["duration_seconds"],
            "challenge_phrase": new_session["challenge_phrase"],
            "status": "ACTIVE",
            "message": "Previous session invalidated. New authentication attempt active."
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error restarting authentication session {session_id}: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"success": False, "message": "Authentication session could not be restarted."}
        )
