"""
Module 5 System Integration & External Application Authorization API Router.
Provides OAuth 2.0 Client Credentials authentication, authorization session initiation,
status polling, and third-party application management.
"""

from fastapi import APIRouter, HTTPException, Header, Depends, status
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import timedelta
from app.services.integration_service import IntegrationService
from app.database.repositories import IntegrationAppRepository
from app.utils.security import create_jwt_token, decode_jwt_token
from app.utils.logging import logger

router = APIRouter(prefix="/api/v1/integration", tags=["Module 5 System Integration Layer"])


class OAuthTokenRequest(BaseModel):
    grant_type: str = Field("client_credentials", description="Must be 'client_credentials'")
    client_id: str = Field(..., description="Registered application client identifier")
    client_secret: str = Field(..., description="Registered application secret key")


class InitiateAuthRequest(BaseModel):
    user_id: str = Field(..., description="User identifier to be verified")
    callback_url: str = Field(..., description="Registered application return/callback URL")
    state: Optional[str] = Field(None, description="Client CSRF state token to be returned in callback")
    policy: Optional[str] = Field("STANDARD", description="Security policy: STANDARD or STRICT")


class RegisterAppRequest(BaseModel):
    app_name: str = Field(..., description="Human-readable application name (e.g., 'Fintech Portal')")
    allowed_callbacks: List[str] = Field(..., description="List of allowlisted callback URL prefixes")
    webhook_url: Optional[str] = Field(None, description="Optional HTTPS endpoint for signed asynchronous event delivery")
    user_id: Optional[str] = Field(None, description="Nivora user who owns the integration")


# Dependency for API key or Bearer token authentication
async def verify_client_credentials(
    x_nivora_client_id: Optional[str] = Header(None, alias="X-Nivora-Client-Id"),
    x_nivora_client_secret: Optional[str] = Header(None, alias="X-Nivora-Client-Secret"),
    authorization: Optional[str] = Header(None)
) -> Dict[str, Any]:
    """Validates external application credentials via Headers or OAuth Bearer token."""
    client_id = x_nivora_client_id
    client_secret = x_nivora_client_secret

    if authorization and authorization.startswith("Bearer "):
        token = authorization.split(" ")[1]
        payload = decode_jwt_token(token)
        if payload and payload.get("client_id"):
            app = await IntegrationAppRepository.get_by_client_id(payload["client_id"])
            if app:
                return app

    if client_id and client_secret:
        app = await IntegrationService.authenticate_client(client_id, client_secret)
        if app:
            return app

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail={
            "success": False,
            "error_code": "INVALID_INTEGRATION_CREDENTIALS",
            "message": "Valid X-Nivora-Client-Id and X-Nivora-Client-Secret headers or Bearer token required."
        }
    )


@router.post("/token", response_model=Dict[str, Any])
async def get_oauth_token(req: OAuthTokenRequest):
    """
    OAuth 2.0 Client Credentials Grant.
    Exchanges client_id and client_secret for an API integration token.
    """
    if req.grant_type != "client_credentials":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": "unsupported_grant_type", "message": "grant_type must be 'client_credentials'."}
        )

    app = await IntegrationService.authenticate_client(req.client_id, req.client_secret)
    if not app:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"error": "invalid_client", "message": "Invalid client_id or client_secret."}
        )

    token = create_jwt_token({
        "client_id": req.client_id,
        "app_name": app.get("app_name"),
        "scope": "nivora:auth"
    }, expires_delta=timedelta(hours=2))

    return {
        "access_token": token,
        "token_type": "Bearer",
        "expires_in": 7200,
        "scope": "nivora:auth"
    }


@router.post("/auth/initiate", response_model=Dict[str, Any])
async def initiate_authentication(
    req: InitiateAuthRequest,
    client_app: Dict[str, Any] = Depends(verify_client_credentials)
):
    """
    Initiates a new external biometric authentication session.
    Returns request_id, session_id, and redirect auth_url for the user to complete verification.
    """
    try:
        res = await IntegrationService.initiate_authentication(
            client_id=client_app["client_id"],
            user_id=req.user_id,
            callback_url=req.callback_url,
            state=req.state,
            policy=req.policy or "STANDARD"
        )
        if not res.get("success"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=res
            )
        return res
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error initiating integration auth: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"success": False, "message": str(e)}
        )


@router.get("/auth/status/{request_id}", response_model=Dict[str, Any])
async def get_authentication_status(
    request_id: str,
    client_app: Dict[str, Any] = Depends(verify_client_credentials)
):
    """
    Queries real-time authorization status for an external transaction.
    Returns ALLOW or DENY, assurance level, confidence score, and signed JWT token.
    Biometric templates and raw embeddings are NEVER exposed.
    """
    status_doc = await IntegrationService.get_request_status(request_id)
    if not status_doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"success": False, "message": "Authentication request not found."}
        )
    return status_doc


# ─────────────────────────────────────────────────────────────────────────────
# Application Management Endpoints (Called by Nivora Dashboard)
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/apps", response_model=Dict[str, Any])
async def list_registered_apps(user_id: Optional[str] = None):
    """Lists registered third-party integration applications."""
    try:
        apps = await IntegrationAppRepository.list_apps(user_id=user_id)
        return {
            "success": True,
            "apps": apps,
            "total": len(apps)
        }
    except Exception as e:
        logger.error(f"Error listing integration apps: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"success": False, "message": str(e)}
        )


@router.post("/apps", response_model=Dict[str, Any])
async def register_new_app(req: RegisterAppRequest):
    """Registers a new external application and generates API credentials."""
    try:
        res = await IntegrationService.register_app(
            app_name=req.app_name,
            allowed_callbacks=req.allowed_callbacks,
            webhook_url=req.webhook_url,
            user_id=req.user_id
        )
        return res
    except Exception as e:
        logger.error(f"Error registering app: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"success": False, "message": str(e)}
        )


@router.delete("/apps/{app_id}", response_model=Dict[str, Any])
async def delete_app(app_id: str):
    """Revokes and deletes an external application integration."""
    try:
        deleted = await IntegrationAppRepository.delete_app(app_id)
        return {
            "success": deleted,
            "app_id": app_id,
            "message": f"Application {app_id} revoked." if deleted else "Application not found."
        }
    except Exception as e:
        logger.error(f"Error deleting app {app_id}: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"success": False, "message": str(e)}
        )
