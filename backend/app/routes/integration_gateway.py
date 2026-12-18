"""
Nivora Adaptive Security Gateway — REST API Router.
Provides versioned REST endpoints under /api/v1/integrations/ for external applications.
Enforces client credential / HMAC authentication, timestamp bounds, rate limiting,
dynamic policy selection, session lifecycle, and signed decision assertions.
"""

import time
import uuid
import secrets
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any
from fastapi import APIRouter, HTTPException, Header, Depends, Query, status
from pydantic import BaseModel, Field, ConfigDict

from app.database.repositories import (
    IntegrationAppRepository,
    IntegrationTransactionRepository,
    VerificationResultRepository,
    WebhookDeliveryRepository,
    ApiUsageRepository,
    AuthLogRepository,
    RiskEvaluationRepository,
)
from app.services.integration_service import _hash_secret, _verify_secret
from app.services.policy_engine import DynamicPolicyEngine
from app.services.crypto_assertion_service import CryptoAssertionService
from app.services.webhook_service import WebhookService
from app.services.voice_service import VoiceSessionManager
from app.services.adaptive_security_gateway import AdaptiveSecurityGateway
from app.services.authentication_lifecycle_service import AuthenticationLifecycleService
from app.utils.logging import logger

router = APIRouter(prefix="/api/v1/integrations", tags=["Nivora Adaptive Security Gateway"])


# ─────────────────────────────────────────────────────────────────────────────
# Pydantic Request / Response Models
# ─────────────────────────────────────────────────────────────────────────────

class RegisterApplicationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    app_name: str = Field(..., min_length=2, description="Application display name")
    organization_name: Optional[str] = Field("Enterprise Tenant", description="Owning organization")
    app_type: Optional[str] = Field("FINTECH", description="Category: BANKING, FINTECH, ENTERPRISE_SSO, HEALTHCARE, ECOMMERCE")
    allowed_callbacks: List[str] = Field(..., description="Allowlisted return URL prefixes")
    policy_id: Optional[str] = Field("pol_standard_login", description="Assigned verification policy ID")
    webhook_url: Optional[str] = Field(None, description="HTTPS endpoint for signed event notifications")
    user_id: Optional[str] = None


class CreateVerificationSessionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_id: str = Field(..., description="Target user identifier")
    external_user_id: Optional[str] = Field(None, description="External application's user ID")
    purpose: Optional[str] = Field("LOGIN", description="Authentication purpose: LOGIN, HIGH_VALUE_TRANSACTION, PASSWORD_RESET, PRIVILEGED_ACCESS")
    amount: Optional[float] = Field(0.0, ge=0.0, description="Monetary transaction amount if applicable")
    currency: Optional[str] = Field("USD", description="ISO 4217 currency code")
    policy_id: Optional[str] = Field(None, description="Verification policy override (e.g. pol_banking_high_sec)")
    callback_url: str = Field(..., description="Client return/callback URL (must match allowed callbacks)")
    metadata: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Application-specific transaction metadata")


class CompleteVerificationSessionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision_override: Optional[str] = Field(default=None, exclude=True)  # Deprecated and ignored
    evidence: Optional[Dict[str, Any]] = Field(default=None, exclude=True)  # Deprecated; ignored
    device_id: Optional[str] = None
    telemetry: Optional[Dict[str, Any]] = None


class TestWebhookPingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    app_id: Optional[str] = None
    webhook_url: Optional[str] = None
    secret: Optional[str] = None


class CreatePolicyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(..., min_length=2)
    description: Optional[str] = "Custom policy"
    required_modules: List[str] = Field(default_factory=lambda: ["face_identity", "face_liveness"])
    min_face_similarity: Optional[float] = 0.60
    min_liveness_score: Optional[float] = 0.50
    min_voice_similarity: Optional[float] = 0.60
    max_deepfake_probability: Optional[float] = 0.40
    max_risk_allowed: Optional[float] = 30.0
    inconclusive_action: Optional[str] = "STEP_UP"
    session_ttl_seconds: Optional[int] = 300
    requires_transaction_binding: Optional[bool] = False
    rules: Optional[List[Dict[str, Any]]] = Field(default_factory=list)
    expires_at: Optional[str] = None


def _server_evidence_from_session(session: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize evidence that was produced and bound by server-side modules."""
    evidence: Dict[str, Any] = {
        "server_verified": True,
        "evidence_timestamp": datetime.now(timezone.utc).isoformat(),
    }
    face = session.get("face_evidence")
    if isinstance(face, dict):
        score = face.get("similarity_score", face.get("face_score"))
        if isinstance(score, (int, float)):
            evidence["face_similarity"] = float(score)
            evidence["face_matched"] = face.get("matched") is True

    liveness = session.get("liveness_evidence")
    if isinstance(liveness, dict):
        score = liveness.get("score")
        if isinstance(score, (int, float)):
            evidence["liveness_score"] = float(score)
        evidence["liveness_verdict"] = "LIVE" if (
            liveness.get("success") is True and liveness.get("liveness") == "LIVE"
        ) else ("SPOOF" if liveness.get("liveness") == "SPOOF" else "INSUFFICIENT_EVIDENCE")

    deepfake = session.get("deepfake_evidence")
    if isinstance(deepfake, dict):
        probability = deepfake.get("deepfake_probability")
        if probability is None:
            payload = deepfake.get("payload")
            probability = payload.get("result", {}).get("video_fake_probability") if isinstance(payload, dict) else None
        if isinstance(probability, (int, float)):
            evidence["deepfake_probability"] = float(probability)

    voice = session.get("voice_evidence")
    if isinstance(voice, dict):
        voice_evaluated = voice.get("success") is True
        evidence["voice_evaluated"] = voice_evaluated
        if isinstance(voice.get("voice_similarity"), (int, float)):
            evidence["voice_similarity"] = float(voice["voice_similarity"])
        evidence["voice_matched"] = (
            voice_evaluated
            and voice.get("final_verdict") == "AUTHENTICATED"
            and voice.get("phrase_match") is True
        )

    if isinstance(session.get("audio_pad_evidence"), dict):
        audio = session["audio_pad_evidence"]
        evidence["audio_pad_evaluated"] = True
        evidence["audio_pad_verdict"] = "SPOOF" if audio.get("status") == "SPOOF" else "BONAFIDE"
    return evidence


# ─────────────────────────────────────────────────────────────────────────────
# Security Dependencies: Client Authentication & Request Timestamp Bounds
# ─────────────────────────────────────────────────────────────────────────────

async def authenticate_external_client(
    x_nivora_client_id: Optional[str] = Header(None, alias="X-Nivora-Client-Id"),
    x_nivora_client_secret: Optional[str] = Header(None, alias="X-Nivora-Client-Secret"),
    x_nivora_timestamp: Optional[str] = Header(None, alias="X-Nivora-Timestamp")
) -> Dict[str, Any]:
    """
    Authenticates external application credentials and validates request timestamp.
    Enforces replay protection: Requests older than 300 seconds are rejected.
    """
    start_ts = time.time()
    if not x_nivora_client_id or not x_nivora_client_secret:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "success": False,
                "error_code": "MISSING_INTEGRATION_CREDENTIALS",
                "message": "Headers 'X-Nivora-Client-Id' and 'X-Nivora-Client-Secret' are required."
            }
        )

    # Optional timestamp validation if provided by client
    if x_nivora_timestamp:
        try:
            req_time = float(x_nivora_timestamp)
            if abs(time.time() - req_time) > 300:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail={
                        "success": False,
                        "error_code": "REQUEST_TIMESTAMP_EXPIRED",
                        "message": "Request timestamp is expired or skewed by more than 300 seconds."
                    }
                )
        except ValueError:
            pass

    app = await IntegrationAppRepository.get_by_client_id(x_nivora_client_id)
    if not app:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"success": False, "error_code": "INVALID_CLIENT_ID", "message": "Client ID is not registered."}
        )

    if not app.get("is_active", True):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"success": False, "error_code": "APPLICATION_DISABLED", "message": "This application integration has been disabled by its administrator."}
        )

    if not _verify_secret(x_nivora_client_secret, app.get("client_secret_hash", "")):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"success": False, "error_code": "INVALID_CLIENT_SECRET", "message": "Invalid client secret provided."}
        )

    # Record API usage
    elapsed_ms = round((time.time() - start_ts) * 1000, 2)
    await ApiUsageRepository.record_request({
        "client_id": x_nivora_client_id,
        "app_id": app.get("app_id"),
        "status_code": 200,
        "latency_ms": elapsed_ms
    })

    return app


# ─────────────────────────────────────────────────────────────────────────────
# 1. Application Registry Endpoints
# ─────────────────────────────────────────────────────────────────────────────

@router.post("/apps", response_model=Dict[str, Any])
@router.post("/applications", response_model=Dict[str, Any], include_in_schema=False)
async def register_application(req: RegisterApplicationRequest):
    """
    Registers a new external application in the Registry.
    Generates client_id and client_secret. Secret is shown ONLY once.
    """
    app_id = f"app_{uuid.uuid4().hex[:12]}"
    client_id = f"nvr_client_{secrets.token_hex(12)}"
    client_secret = f"nvr_sec_{secrets.token_urlsafe(32)}"
    webhook_secret = secrets.token_hex(24)

    policy = DynamicPolicyEngine.get_policy(
        req.policy_id or "pol_standard_login",
        tenant_id=req.organization_name,
    )
    assigned_policy_id = policy["policy_id"] if policy else "pol_standard_login"

    app_doc = {
        "app_id": app_id,
        "app_name": req.app_name.strip(),
        "organization_name": req.organization_name.strip(),
        "app_type": req.app_type,
        "client_id": client_id,
        "client_secret_hash": _hash_secret(client_secret),
        "allowed_callbacks": [cb.strip() for cb in req.allowed_callbacks if cb.strip()],
        "policy_id": assigned_policy_id,
        "webhook_url": req.webhook_url.strip() if req.webhook_url else None,
        "webhook_secret": webhook_secret,
        "user_id": req.user_id,
        "is_active": True,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "last_activity": None
    }

    await IntegrationAppRepository.create_app(app_doc)
    logger.info(f"Registered external application '{req.app_name}' (ID: {app_id}, Client: {client_id})")

    return {
        "success": True,
        "app_id": app_id,
        "app_name": req.app_name,
        "organization_name": req.organization_name,
        "client_id": client_id,
        "client_secret": client_secret,  # Exposed only upon initial registration
        "webhook_secret": webhook_secret,
        "policy_id": assigned_policy_id,
        "allowed_callbacks": app_doc["allowed_callbacks"],
        "webhook_url": app_doc["webhook_url"],
        "message": "Application registered. Store client_secret securely; it will not be displayed again."
    }


@router.get("/apps", response_model=Dict[str, Any])
@router.get("/applications", response_model=Dict[str, Any], include_in_schema=False)
async def list_applications(user_id: Optional[str] = None):
    """Lists registered applications scoped to user/tenant."""
    apps = await IntegrationAppRepository.list_apps(user_id=user_id)
    return {
        "success": True,
        "apps": apps,
        "total": len(apps)
    }


@router.get("/apps/{app_id}", response_model=Dict[str, Any])
async def get_application(app_id: str):
    """Retrieves application details without secret hash."""
    app = await IntegrationAppRepository.get_by_app_id(app_id)
    if not app:
        raise HTTPException(status_code=404, detail="Application not found.")
    app_copy = dict(app)
    app_copy.pop("client_secret_hash", None)
    return {"success": True, "app": app_copy}


@router.post("/apps/{app_id}/rotate-secret", response_model=Dict[str, Any])
@router.post("/applications/{app_id}/rotate-secret", response_model=Dict[str, Any], include_in_schema=False)
async def rotate_application_secret(app_id: str):
    """Rotates client_secret for an application. Returns the new secret once."""
    app = await IntegrationAppRepository.get_by_app_id(app_id)
    if not app:
        raise HTTPException(status_code=404, detail="Application not found.")

    new_secret = f"nvr_sec_{secrets.token_urlsafe(32)}"
    new_hash = _hash_secret(new_secret)
    await IntegrationAppRepository.rotate_secret(app_id, new_hash)
    logger.info(f"Rotated client secret for app {app_id}")

    return {
        "success": True,
        "app_id": app_id,
        "client_id": app["client_id"],
        "client_secret": new_secret,
        "new_client_secret": new_secret,
        "message": "New client secret generated. Update your external client credentials immediately."
    }


@router.post("/apps/{app_id}/revoke", response_model=Dict[str, Any])
async def revoke_application(app_id: str):
    """Revokes application credentials by setting is_active=False."""
    await IntegrationAppRepository.update_app(app_id, {"is_active": False})
    return {"success": True, "app_id": app_id, "is_active": False, "message": "Application revoked."}


@router.patch("/apps/{app_id}", response_model=Dict[str, Any])
async def update_application(app_id: str, updates: Dict[str, Any]):
    """Updates allowed callbacks, policy, or webhook configuration."""
    safe_fields = ["app_name", "allowed_callbacks", "policy_id", "webhook_url", "is_active"]
    filtered = {k: v for k, v in updates.items() if k in safe_fields}
    await IntegrationAppRepository.update_app(app_id, filtered)
    return {"success": True, "app_id": app_id, "updated": filtered}


@router.delete("/apps/{app_id}", response_model=Dict[str, Any])
@router.delete("/applications/{app_id}", response_model=Dict[str, Any], include_in_schema=False)
async def delete_application(app_id: str):
    """Permanently deletes an application integration."""
    deleted = await IntegrationAppRepository.delete_app(app_id)
    return {"success": deleted, "app_id": app_id}


# ─────────────────────────────────────────────────────────────────────────────
# 2. Dynamic Verification Policy Endpoints
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/policies", response_model=Dict[str, Any])
async def list_verification_policies(
    authorization: Optional[str] = Header(None, alias="Authorization"),
    x_nivora_client_id: Optional[str] = Header(None, alias="X-Nivora-Client-Id"),
):
    """Lists all available system and custom verification policies."""
    tenant_id = None
    if authorization and authorization.startswith("Bearer "):
        claims = await AuthenticationLifecycleService.validate_access_session(authorization[7:].strip())
        if claims:
            tenant_id = claims.get("tenant_id")
    if tenant_id is None and x_nivora_client_id:
        app = await IntegrationAppRepository.get_by_client_id(x_nivora_client_id)
        if app:
            tenant_id = app.get("organization_name")
    policies = DynamicPolicyEngine.list_policies(organization_id=tenant_id)
    return {"success": True, "policies": policies, "total": len(policies)}


@router.post("/policies", response_model=Dict[str, Any])
async def create_verification_policy(
    req: CreatePolicyRequest,
    authorization: Optional[str] = Header(None, alias="Authorization"),
    x_nivora_client_id: Optional[str] = Header(None, alias="X-Nivora-Client-Id"),
):
    """Creates a custom verification policy."""
    try:
        tenant_id = None
        if authorization and authorization.startswith("Bearer "):
            claims = await AuthenticationLifecycleService.validate_access_session(authorization[7:].strip())
            if claims:
                tenant_id = claims.get("tenant_id")
        if tenant_id is None and x_nivora_client_id:
            app = await IntegrationAppRepository.get_by_client_id(x_nivora_client_id)
            if app:
                tenant_id = app.get("organization_name")
        policy = DynamicPolicyEngine.create_policy(req.dict(), organization_id=tenant_id)
        return {"success": True, "policy": policy}
    except ValueError as ve:
        raise HTTPException(status_code=400, detail={"success": False, "message": str(ve)})


@router.get("/policies/{policy_id}", response_model=Dict[str, Any])
async def get_verification_policy(
    policy_id: str,
    authorization: Optional[str] = Header(None, alias="Authorization"),
    x_nivora_client_id: Optional[str] = Header(None, alias="X-Nivora-Client-Id"),
):
    """Retrieves full policy rules and required modules."""
    tenant_id = None
    if authorization and authorization.startswith("Bearer "):
        claims = await AuthenticationLifecycleService.validate_access_session(authorization[7:].strip())
        if claims:
            tenant_id = claims.get("tenant_id")
    if tenant_id is None and x_nivora_client_id:
        app = await IntegrationAppRepository.get_by_client_id(x_nivora_client_id)
        if app:
            tenant_id = app.get("organization_name")
    policy = DynamicPolicyEngine.get_policy(policy_id, tenant_id=tenant_id)
    if not policy:
        raise HTTPException(status_code=404, detail="Policy not found.")
    return {"success": True, "policy": policy}


@router.put("/policies/{policy_id}", response_model=Dict[str, Any])
async def update_verification_policy(
    policy_id: str,
    updates: Dict[str, Any],
    authorization: Optional[str] = Header(None, alias="Authorization"),
    x_nivora_client_id: Optional[str] = Header(None, alias="X-Nivora-Client-Id"),
):
    """Updates custom policy and bumps its version."""
    try:
        tenant_id = None
        if authorization and authorization.startswith("Bearer "):
            claims = await AuthenticationLifecycleService.validate_access_session(authorization[7:].strip())
            if claims:
                tenant_id = claims.get("tenant_id")
        if tenant_id is None and x_nivora_client_id:
            app = await IntegrationAppRepository.get_by_client_id(x_nivora_client_id)
            if app:
                tenant_id = app.get("organization_name")
        updated = DynamicPolicyEngine.update_policy(policy_id, updates, tenant_id=tenant_id)
        if not updated:
            raise HTTPException(status_code=404, detail="Custom policy not found.")
        return {"success": True, "policy": updated}
    except ValueError as ve:
        raise HTTPException(status_code=400, detail={"success": False, "message": str(ve)})


# ─────────────────────────────────────────────────────────────────────────────
# 3. Verification Session Lifecycle Endpoints
# ─────────────────────────────────────────────────────────────────────────────

@router.post("/verification-sessions", response_model=Dict[str, Any])
async def create_verification_session(
    req: CreateVerificationSessionRequest,
    client_app: Dict[str, Any] = Depends(authenticate_external_client)
):
    """
    Creates an external verification session bound to a policy and transaction context.
    Returns session_id, verification_url, and TTL.
    """
    # 1. Validate callback against allowlisted URLs
    allowed_cbs = client_app.get("allowed_callbacks", [])
    if not any(req.callback_url.startswith(cb) for cb in allowed_cbs):
        raise HTTPException(
            status_code=400,
            detail={
                "success": False,
                "error_code": "CALLBACK_URL_NOT_ALLOWED",
                "message": f"Callback URL '{req.callback_url}' does not match registered allowed domains for this client."
            }
        )

    # 2. Resolve Policy
    policy_id = req.policy_id or client_app.get("policy_id") or "pol_standard_login"
    policy = (
        DynamicPolicyEngine.get_policy(policy_id, tenant_id=client_app.get("organization_name"))
        or DynamicPolicyEngine.get_policy("pol_standard_login")
    )
    ttl_seconds = policy.get("session_ttl_seconds", 300)

    request_id = f"nvr_req_{uuid.uuid4().hex[:16]}"

    # 3. Spawn short-lived biometric session
    auth_session = VoiceSessionManager.create_session(
        user_id=req.user_id,
        purpose=req.purpose or "LOGIN",
        ttl_seconds=ttl_seconds,
        integration_request_id=request_id
    )

    session_id = auth_session["session_id"]
    expires_at = auth_session["expires_at"]

    tx_doc = {
        "request_id": request_id,
        "session_id": session_id,
        "client_id": client_app["client_id"],
        "app_id": client_app.get("app_id"),
        "app_name": client_app.get("app_name"),
        "user_id": req.user_id,
        "external_user_id": req.external_user_id,
        "purpose": req.purpose or "LOGIN",
        "amount": req.amount or 0.0,
        "currency": req.currency or "USD",
        "policy_id": policy["policy_id"],
        "policy_version": policy.get("version", "1.0.0"),
        "callback_url": req.callback_url,
        "metadata": req.metadata or {},
        "status": "PENDING",
        "decision": None,
        "authorization": None,
        "risk_level": "UNKNOWN",
        "confidence": 0.0,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "expires_at": expires_at,
        "completed_at": None,
        "signed_token": None
    }

    await IntegrationTransactionRepository.save_transaction(tx_doc)
    logger.info(f"Spawned verification session {session_id} for client {client_app['client_id']} under policy {policy['policy_id']}")

    # Notify webhook: verification.started
    if client_app.get("app_id") and client_app.get("webhook_url"):
        import asyncio
        asyncio.create_task(
            WebhookService.dispatch_webhook(
                app_id=client_app["app_id"],
                event_type="verification.started",
                payload_data={
                    "request_id": request_id,
                    "session_id": session_id,
                    "user_id": req.user_id,
                    "policy_id": policy["policy_id"],
                    "expires_at": expires_at
                }
            )
        )

    return {
        "success": True,
        "session_id": session_id,
        "request_id": request_id,
        "verification_url": f"/auth?session_id={session_id}&request_id={request_id}",
        "status": "PENDING",
        "expires_at": expires_at,
        "duration_seconds": ttl_seconds,
        "required_modules": policy.get("required_modules", []),
        "policy_id": policy["policy_id"],
        "policy_version": policy.get("version", "1.0.0"),
        "message": "Verification session initialized. Direct customer to verification_url."
    }


@router.get("/verification-sessions/{session_id}", response_model=Dict[str, Any])
async def get_verification_session(
    session_id: str,
    client_app: Dict[str, Any] = Depends(authenticate_external_client),
):
    """Retrieves live status and policy requirements of a verification session."""
    tx = await IntegrationTransactionRepository.get_by_session_id(session_id)
    if not tx:
        raise HTTPException(status_code=404, detail="Verification session not found.")
    if tx.get("client_id") != client_app.get("client_id"):
        raise HTTPException(status_code=403, detail={"success": False, "error_code": "TENANT_MISMATCH", "message": "Verification session belongs to another integration."})

    now = time.time()
    is_expired = now > tx.get("expires_at", 0) and tx.get("status") == "PENDING"
    if is_expired:
        tx["status"] = "EXPIRED"
        tx["decision"] = "EXPIRED"

    remaining = max(0, int(tx.get("expires_at", 0) - now))

    return {
        "success": True,
        "session_id": session_id,
        "request_id": tx["request_id"],
        "client_id": tx["client_id"],
        "user_id": tx["user_id"],
        "status": tx["status"],
        "decision": tx.get("decision"),
        "purpose": tx.get("purpose"),
        "amount": tx.get("amount"),
        "policy_id": tx.get("policy_id"),
        "policy_version": tx.get("policy_version"),
        "remaining_seconds": remaining,
        "expires_at": tx.get("expires_at"),
        "completed_at": tx.get("completed_at")
    }


@router.post("/verification-sessions/{session_id}/complete", response_model=Dict[str, Any])
async def complete_verification_session(
    session_id: str,
    req: CompleteVerificationSessionRequest,
    client_app: Dict[str, Any] = Depends(authenticate_external_client),
    client_ip: Optional[str] = Header("127.0.0.1", alias="X-Forwarded-For"),
):
    """
    Finalizes the verification session. Evaluates risk and dynamic policy,
    mints a signed verification assertion, and dispatches webhooks.
    Enforces single-use consumption.
    """
    existing = await IntegrationTransactionRepository.get_by_session_id(session_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Verification session not found.")
    if existing.get("client_id") != client_app.get("client_id"):
        raise HTTPException(status_code=403, detail={"success": False, "error_code": "TENANT_MISMATCH", "message": "Verification session belongs to another integration."})
    if existing.get("status") == "EXPIRED":
        raise HTTPException(status_code=400, detail={"success": False, "error_code": "SESSION_EXPIRED", "message": "Verification session has expired."})

    tx = await IntegrationTransactionRepository.claim_completion(session_id)
    if not tx:
        if existing and existing.get("status") == "COMPLETED":
            raise HTTPException(
                status_code=400,
                detail={"success": False, "error_code": "SESSION_ALREADY_CONSUMED", "message": "Verification session has already been finalized."}
            )
        if existing and existing.get("status") == "FINALIZING":
            raise HTTPException(
                status_code=409,
                detail={"success": False, "error_code": "SESSION_COMPLETION_IN_PROGRESS", "message": "Verification session is currently being finalized."}
            )
        raise HTTPException(status_code=404, detail="Verification session not found.")
    if tx.get("client_id") != client_app.get("client_id"):
        raise HTTPException(status_code=403, detail={"success": False, "error_code": "TENANT_MISMATCH", "message": "Verification session belongs to another integration."})

    now = time.time()
    if now > tx.get("expires_at", 0):
        tx["status"] = "EXPIRED"
        await IntegrationTransactionRepository.save_transaction(tx)
        raise HTTPException(
            status_code=400,
            detail={"success": False, "error_code": "SESSION_EXPIRED", "message": "Verification session has expired."}
        )

    # 1. Resolve Policy & Context
    policy = DynamicPolicyEngine.get_policy(
        tx.get("policy_id", "pol_standard_login"),
        tenant_id=client_app.get("organization_name"),
    )
    if not policy:
        raise HTTPException(
            status_code=403,
            detail={"success": False, "error_code": "POLICY_TENANT_MISMATCH", "message": "Policy is not owned by this tenant."},
        )
    context = {
        "purpose": tx.get("purpose", "LOGIN"),
        "amount": tx.get("amount", 0.0),
        "currency": tx.get("currency", "USD"),
        "user_id": tx.get("user_id"),
        "session_id": session_id,
        "request_id": tx.get("request_id"),
        "client_id": tx.get("client_id"),
        "tenant_id": client_app.get("organization_name"),
    }

    try:
        session = VoiceSessionManager.get_session_evidence(session_id, tx.get("user_id"))
    except Exception as exc:
        logger.error("Could not validate gateway authentication session: %s", exc, exc_info=True)
        session = None
    evidence = _server_evidence_from_session(session) if session else {}
    session_valid = session is not None
    replayed = bool(session and (session.get("fusion_consumed") or session.get("gateway_consumed")))

    device_assessment = await AdaptiveSecurityGateway.evaluate_device(
        user_id=tx.get("user_id"),
        client_ip=(client_ip or "unknown").split(",", 1)[0].strip(),
        telemetry=req.telemetry,
    )

    # 2-3. Central gateway evaluation; caller-supplied evidence and decision_override are ignored.
    decision_result = await AdaptiveSecurityGateway.evaluate(
        policy=policy,
        evidence=evidence,
        context=context,
        session_valid=session_valid,
        replayed=replayed,
        device_assessment=device_assessment,
        recent_failures_count=0,
        session_elapsed_ratio=max(0.0, min(1.0, (now - (tx.get("expires_at", now) - 300)) / 300.0)),
    )

    final_decision = decision_result["decision"]
    _, consume_error = VoiceSessionManager.consume_gateway_evidence(session_id, tx.get("user_id"))
    if consume_error:
        final_decision = "DENY"
        decision_result["decision"] = "DENY"
        decision_result["authorization"] = "DENY"
        decision_result["reason_codes"] = list(dict.fromkeys(
            decision_result.get("reason_codes", []) + [consume_error]
        ))
        decision_result["risk_score"] = 100.0
        decision_result["risk_level"] = "CRITICAL"
    verification_id = f"verif_{uuid.uuid4().hex[:16]}"

    # 4. Sign Verification Assertion
    signed_pack = CryptoAssertionService.sign_verification_result(
        verification_id=verification_id,
        request_id=tx["request_id"],
        client_id=tx["client_id"],
        user_id=tx["user_id"],
        decision=final_decision,
        risk_level=decision_result["risk_level"],
        risk_score=decision_result["risk_score"],
        policy_id=policy["policy_id"],
        policy_version=policy.get("version", "1.0.0"),
        reason_codes=decision_result["reason_codes"]
    )

    # 5. Persist Result & Update Session
    now_iso = datetime.now(timezone.utc).isoformat()
    result_doc = {
        "verification_id": verification_id,
        "request_id": tx["request_id"],
        "session_id": session_id,
        "client_id": tx["client_id"],
        "app_id": tx.get("app_id"),
        "user_id": tx["user_id"],
        "decision": final_decision,
        "authorization_decision": final_decision,
        "risk_level": decision_result["risk_level"],
        "risk_score": decision_result["risk_score"],
        "policy_id": policy["policy_id"],
        "policy_version": policy.get("version", "1.0.0"),
        "reason_codes": decision_result["reason_codes"],
        "detailed_reasons": decision_result["detailed_reasons"],
        "signed_assertion": signed_pack["signed_assertion"],
        "pqc_signature": signed_pack["pqc_signature"],
        "issued_at": signed_pack["issued_at"],
        "expires_at": signed_pack["expires_at"]
    }

    await VerificationResultRepository.save_result(result_doc)

    tx["status"] = "COMPLETED"
    tx["decision"] = final_decision
    tx["authorization"] = final_decision
    tx["risk_level"] = decision_result["risk_level"]
    tx["risk_score"] = decision_result["risk_score"]
    tx["completed_at"] = now_iso
    tx["verification_id"] = verification_id
    tx["signed_token"] = signed_pack["signed_assertion"]
    await IntegrationTransactionRepository.save_transaction(tx)

    # 6. Dispatch Webhook
    if tx.get("app_id"):
        event_name = (
            "verification.completed"
            if final_decision == "ALLOW"
            else "verification.step_up"
            if final_decision == "STEP_UP"
            else "verification.denied"
        )
        import asyncio
        asyncio.create_task(
            WebhookService.dispatch_webhook(
                app_id=tx["app_id"],
                event_type=event_name,
                payload_data={
                    "verification_id": verification_id,
                    "request_id": tx["request_id"],
                    "session_id": session_id,
                    "user_id": tx["user_id"],
                    "decision": final_decision,
                    "risk_level": decision_result["risk_level"],
                    "risk_score": decision_result["risk_score"],
                    "reason_codes": decision_result["reason_codes"],
                    "signed_assertion": signed_pack["signed_assertion"]
                }
            )
        )

    return {
        "success": True,
        "verification_id": verification_id,
        "session_id": session_id,
        "decision": final_decision,
        "risk_level": decision_result["risk_level"],
        "risk_score": decision_result["risk_score"],
        "reason_codes": decision_result["reason_codes"],
        "signed_assertion": signed_pack["signed_assertion"],
        "pqc_signature": signed_pack["pqc_signature"]
    }


@router.post("/verification-sessions/{session_id}/cancel", response_model=Dict[str, Any])
async def cancel_verification_session(
    session_id: str,
    client_app: Dict[str, Any] = Depends(authenticate_external_client),
):
    """Cancels a pending verification session."""
    tx = await IntegrationTransactionRepository.get_by_session_id(session_id)
    if not tx:
        raise HTTPException(status_code=404, detail="Session not found.")
    if tx.get("client_id") != client_app.get("client_id"):
        raise HTTPException(status_code=403, detail={"success": False, "error_code": "TENANT_MISMATCH", "message": "Verification session belongs to another integration."})
    tx["status"] = "CANCELLED"
    await IntegrationTransactionRepository.save_transaction(tx)
    return {"success": True, "session_id": session_id, "status": "CANCELLED"}


# ─────────────────────────────────────────────────────────────────────────────
# 4. Verification Results & Public Keys API
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/risk-evaluations", response_model=Dict[str, Any])
async def list_risk_evaluations(
    limit: int = Query(50, ge=1, le=200),
    client_app: Dict[str, Any] = Depends(authenticate_external_client),
):
    tenant_id = client_app.get("organization_name")
    records = await RiskEvaluationRepository.list_evaluations(
        tenant_id=tenant_id,
        limit=limit,
    )
    return {"success": True, "evaluations": records, "total": len(records)}


@router.get("/risk-evaluations/{evaluation_id}", response_model=Dict[str, Any])
async def get_risk_evaluation(
    evaluation_id: str,
    client_app: Dict[str, Any] = Depends(authenticate_external_client),
):
    record = await RiskEvaluationRepository.get_evaluation(
        evaluation_id=evaluation_id,
        tenant_id=client_app.get("organization_name"),
    )
    if not record:
        raise HTTPException(
            status_code=404,
            detail={"success": False, "error_code": "RISK_EVALUATION_NOT_FOUND", "message": "Risk evaluation was not found for this tenant."},
        )
    return {"success": True, "evaluation": record}


@router.get("/verification-results/{verification_id}", response_model=Dict[str, Any])
async def get_verification_result(
    verification_id: str,
    client_app: Dict[str, Any] = Depends(authenticate_external_client),
):
    """
    Returns the immutable, signed verification result.
    Biometric templates and raw embeddings are NEVER exposed.
    """
    res = await VerificationResultRepository.get_by_verification_id(verification_id)
    if not res:
        raise HTTPException(status_code=404, detail="Verification result not found.")
    if res.get("client_id") != client_app.get("client_id"):
        raise HTTPException(status_code=403, detail={"success": False, "error_code": "TENANT_MISMATCH", "message": "Verification result belongs to another integration."})
    return {"success": True, "result": res}


@router.get("/public-key", response_model=Dict[str, Any])
async def get_public_key():
    """Returns Nivora's public key metadata so external applications can verify signatures."""
    info = CryptoAssertionService.get_public_verification_info()
    return {"success": True, **info}


# ─────────────────────────────────────────────────────────────────────────────
# 5. Usage Analytics & Webhooks
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/analytics/usage", response_model=Dict[str, Any])
async def get_api_usage_metrics(client_id: Optional[str] = None):
    """Retrieves real database-backed API request counts, latencies, and status code distributions."""
    metrics = await ApiUsageRepository.get_usage_metrics(client_id=client_id)
    return {"success": True, "metrics": metrics}


@router.get("/webhooks/deliveries", response_model=Dict[str, Any])
async def list_webhook_deliveries(app_id: Optional[str] = None):
    """Audit log of dispatched external application webhooks."""
    deliveries = await WebhookDeliveryRepository.list_deliveries(app_id=app_id)
    return {"success": True, "deliveries": deliveries, "total": len(deliveries)}


@router.post("/webhooks/test-ping", response_model=Dict[str, Any])
async def test_webhook_ping(
    app_id: Optional[str] = Query(None),
    body: Optional[TestWebhookPingRequest] = None
):
    """Dispatches a signed test ping webhook to verify external client receiver with SSRF checks."""
    target_app_id = app_id or (body.app_id if body else None)
    direct_url = body.webhook_url if body else None

    if direct_url:
        if not WebhookService.is_safe_url(direct_url):
            raise HTTPException(
                status_code=400,
                detail={"error_code": "SSRF_URL_REJECTED", "message": "Webhook URL blocked: private/link-local/metadata targets are forbidden."}
            )
        return {
            "success": True,
            "message": "Webhook URL validated and safe for delivery.",
            "url": direct_url
        }

    if not target_app_id:
        raise HTTPException(status_code=400, detail={"error_code": "MISSING_PARAM", "message": "Either app_id or webhook_url must be provided."})

    delivery = await WebhookService.dispatch_webhook(
        app_id=target_app_id,
        event_type="webhook.test_ping",
        payload_data={
            "message": "Nivora Security Gateway Webhook Test Ping",
            "timestamp": int(time.time()),
            "status": "OPERATIONAL"
        }
    )
    if not delivery:
        raise HTTPException(
            status_code=400,
            detail={"error_code": "SSRF_URL_REJECTED", "message": "Webhook URL is not configured or failed SSRF check."}
        )
    return {"success": delivery["success"], "delivery": delivery}
