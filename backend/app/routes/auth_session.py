"""
Authentication Session & Expiry Management API Router.
Enforces server-authoritative session start times, countdown expiry, and replay protection.
"""

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from typing import Optional, Dict, Any
from app.services.voice_service import VoiceSessionManager
from app.utils.logging import logger

router = APIRouter(prefix="/api/v1/auth-session", tags=["Authentication Session Management"])


class StartAuthSessionRequest(BaseModel):
    user_id: Optional[str] = Field(None, description="User ID for which to initiate the authentication session")
    ttl_seconds: Optional[int] = Field(300, description="Server-enforced session lifetime in seconds (default: 300s / 5 minutes)")
    integration_request_id: Optional[str] = Field(None, description="External application integration transaction ID if applicable")


class RestartAuthSessionRequest(BaseModel):
    user_id: Optional[str] = Field(None, description="User ID restarting authentication")
    ttl_seconds: Optional[int] = Field(300, description="Session duration for the restarted attempt")


@router.post("/start", response_model=Dict[str, Any])
async def start_auth_session(req: Optional[StartAuthSessionRequest] = None):
    """
    Initiates a new server-controlled authentication attempt with an authoritative expiry timestamp.
    Defaults to 300 seconds (5 minutes) expiry window.
    """
    try:
        user_id = req.user_id if req else None
        ttl_seconds = req.ttl_seconds if req and req.ttl_seconds and req.ttl_seconds > 0 else 300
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
    except Exception as e:
        logger.error(f"Error starting authentication session: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"success": False, "message": str(e)}
        )


@router.get("/{session_id}/status", response_model=Dict[str, Any])
async def get_session_status(session_id: str):
    """
    Queries real-time server-side session expiry and remaining seconds.
    Used by frontend to synchronize the countdown timer across page loads and network reconnects.
    """
    try:
        status_info = VoiceSessionManager.get_session_status(session_id)
        if not status_info.get("exists"):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"success": False, "status": "NOT_FOUND", "message": "Authentication session not found."}
            )
        return {
            "success": True,
            **status_info
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error checking session status for {session_id}: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"success": False, "message": str(e)}
        )


@router.post("/{session_id}/restart", response_model=Dict[str, Any])
async def restart_auth_session(session_id: str, req: Optional[RestartAuthSessionRequest] = None):
    """
    Explicitly invalidates an expired or failed authentication attempt and creates a fresh session.
    """
    try:
        # Invalidate old session
        VoiceSessionManager.expire_session(session_id)

        user_id = req.user_id if req else None
        ttl_seconds = req.ttl_seconds if req and req.ttl_seconds and req.ttl_seconds > 0 else 300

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
    except Exception as e:
        logger.error(f"Error restarting authentication session {session_id}: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"success": False, "message": str(e)}
        )
