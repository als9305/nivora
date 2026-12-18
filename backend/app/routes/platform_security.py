"""
Nivora Real-World Enterprise Security & Fraud Prevention Router.
Exposes endpoints for:
  1. Transaction-Bound Authentication (single-use, tamper-evident approvals).
  2. Device Trust & Session Intelligence (fingerprint credentials, software attestation).
  3. Secure Account Recovery (lost-device recovery, protected biometric reset).
  4. Fraud Intelligence (velocity bursts, deepfake clusters, tenant alerts).
  5. Privacy-Preserving Claims & Biometric Deletion (BIPA/GDPR consent, minimal claims).
  6. Document & Identity Verification (OCR extraction, 1:1 face cross-matching).
  7. Enterprise Analytics (empirical FAR/FRR/APCER/BPCER benchmarks, CSV audit export).
  8. Industry-Specific Policy Templates (Banking, Enterprise, Healthcare, Proctoring, Retail).
"""

from typing import Dict, Any, List, Optional
from fastapi import APIRouter, HTTPException, Depends, Header, Query, Request, Response, status
from pydantic import BaseModel, Field, ConfigDict

from app.services.transaction_binding_service import TransactionBindingService
from app.services.device_trust_service import DeviceTrustService
from app.services.account_recovery_service import AccountRecoveryService
from app.services.fraud_intelligence_service import FraudIntelligenceService
from app.services.privacy_service import PrivacyService
from app.services.document_verification_service import DocumentVerificationService
from app.services.enterprise_analytics_service import EnterpriseAnalyticsService
from app.services.industry_templates_service import IndustryTemplatesService
from app.database.repositories import VerificationResultRepository
from app.services.authentication_lifecycle_service import AuthenticationLifecycleService
from app.utils.logging import logger

router = APIRouter(prefix="/api/v1", tags=["Nivora Real-World Enterprise Security Platform"])


# ─────────────────────────────────────────────────────────────────────────────
# Pydantic Request Models
# ─────────────────────────────────────────────────────────────────────────────

class TransactionBindingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    session_id: str
    user_id: str
    amount: float = Field(..., ge=0.0)
    currency: str = Field("USD", min_length=3, max_length=3)
    recipient: str = Field(..., min_length=2)
    transaction_reference: str = Field(..., min_length=2)
    purpose: Optional[str] = "PAYMENT"
    metadata: Optional[Dict[str, Any]] = Field(default_factory=dict)


class TransactionVerifyApprovalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    assertion_token: str
    expected_transaction: Dict[str, Any]


class DeviceRegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_id: str
    device_name: str
    telemetry: Dict[str, Any]


class DeviceEvaluateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_id: str
    telemetry: Dict[str, Any]


class AccountRecoveryInitiateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str
    reason: Optional[str] = "LOST_DEVICE"


class AccountRecoveryChallengeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    challenge_code: str


class AccountRecoveryReenrollRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    re_enrollment_ticket: str
    new_face_embedding: Optional[List[float]] = None
    new_voice_embedding: Optional[List[float]] = None


class BiometricConsentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_id: str
    tenant_id: Optional[str] = "default_enterprise"
    purpose: Optional[str] = "MULTIMODAL_AUTHENTICATION_AND_FRAUD_PREVENTION"
    retention_days: Optional[int] = 365
    jurisdiction: Optional[str] = "BIPA_AND_GDPR_COMPLIANT"


class DocumentVerifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_id: str
    document_image_b64: str
    live_face_b64: Optional[str] = None
    document_type: Optional[str] = "NATIONAL_ID"


class ResolveAlertRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    resolver_notes: str


# ─────────────────────────────────────────────────────────────────────────────
# 1. Transaction-Bound Authentication
# ─────────────────────────────────────────────────────────────────────────────

@router.post("/transactions/bindings", response_model=Dict[str, Any])
async def create_transaction_binding(
    req: TransactionBindingRequest,
    x_nivora_client_id: Optional[str] = Header("default_client", alias="X-Nivora-Client-Id")
):
    """Cryptographically binds a verification session to transaction parameters."""
    res = await TransactionBindingService.create_binding(
        session_id=req.session_id,
        user_id=req.user_id,
        client_id=x_nivora_client_id,
        transaction=req.model_dump()
    )
    return {"success": True, **res}


@router.post("/transactions/verify-approval", response_model=Dict[str, Any])
async def verify_transaction_approval(
    req: TransactionVerifyApprovalRequest,
    x_nivora_client_id: Optional[str] = Header("default_client", alias="X-Nivora-Client-Id")
):
    """
    Verifies that a signed biometric assertion matches the exact transaction details.
    Rejects modified amounts, altered recipients, and replayed approvals.
    Atomically consumes the approval.
    """
    return await TransactionBindingService.verify_and_consume_approval(
        assertion_token=req.assertion_token,
        client_id=x_nivora_client_id,
        expected_transaction=req.expected_transaction
    )


# ─────────────────────────────────────────────────────────────────────────────
# 2. Device Trust & Session Intelligence
# ─────────────────────────────────────────────────────────────────────────────

@router.post("/devices/register", response_model=Dict[str, Any])
async def register_trusted_device(
    req: DeviceRegisterRequest,
    client_ip: Optional[str] = Header("127.0.0.1", alias="X-Forwarded-For"),
    authorization: Optional[str] = Header(None, alias="Authorization"),
):
    """Registers a trusted device for an account without claiming unverified hardware TPM attestation."""
    await AuthenticationLifecycleService.require_access_identity(
        authorization,
        req.user_id,
    )
    return await DeviceTrustService.register_device(
        user_id=req.user_id,
        device_name=req.device_name,
        telemetry=req.telemetry,
        client_ip=client_ip
    )


@router.post("/devices/evaluate-trust", response_model=Dict[str, Any])
async def evaluate_device_trust(
    req: DeviceEvaluateRequest,
    client_ip: Optional[str] = Header("127.0.0.1", alias="X-Forwarded-For"),
    authorization: Optional[str] = Header(None, alias="Authorization"),
):
    """Evaluates device fingerprint, recognition status, and bot automation indicators."""
    await AuthenticationLifecycleService.require_pre_auth_identity(
        authorization,
        req.user_id,
    )
    res = await DeviceTrustService.evaluate_device_trust(
        user_id=req.user_id,
        client_ip=client_ip,
        telemetry=req.telemetry
    )
    return {"success": True, **res}


@router.get("/devices", response_model=Dict[str, Any])
async def list_user_devices(
    user_id: str = Query(...),
    authorization: Optional[str] = Header(None, alias="Authorization"),
):
    """Lists registered devices and their trust statuses."""
    await AuthenticationLifecycleService.require_access_identity(
        authorization,
        user_id,
    )
    from app.database.repositories import DeviceRepository
    devices = await DeviceRepository.list_user_devices(user_id)
    return {"success": True, "devices": devices}


@router.post("/devices/{device_id}/revoke", response_model=Dict[str, Any])
async def revoke_device(
    device_id: str,
    user_id: str = Query(...),
    reason: str = Query("USER_REVOKED"),
    authorization: Optional[str] = Header(None, alias="Authorization"),
):
    """Revokes a device credential, blocking all future authentication from it."""
    await AuthenticationLifecycleService.require_access_identity(
        authorization,
        user_id,
    )
    revoked = await DeviceTrustService.revoke_device(device_id, user_id, reason)
    return {"success": revoked, "device_id": device_id, "status": "REVOKED"}


# ─────────────────────────────────────────────────────────────────────────────
# 3. Secure Account Recovery
# ─────────────────────────────────────────────────────────────────────────────

@router.post("/recovery/initiate", response_model=Dict[str, Any])
async def initiate_account_recovery(req: AccountRecoveryInitiateRequest, request: Request):
    """Dispatches emergency recovery challenge for lost-device / compromised accounts."""
    email = AuthenticationLifecycleService.normalize_email(req.email)
    client_ip = request.client.host if request.client else "unknown"
    await AuthenticationLifecycleService.enforce_rate_limit(
        f"recovery:ip:{client_ip}", limit=20, window_seconds=60
    )
    await AuthenticationLifecycleService.enforce_rate_limit(
        f"recovery:email:{email}", limit=3, window_seconds=900
    )
    return await AccountRecoveryService.initiate_recovery(email=req.email, reason=req.reason)


@router.post("/recovery/{recovery_id}/verify-challenge", response_model=Dict[str, Any])
async def verify_recovery_challenge(recovery_id: str, req: AccountRecoveryChallengeRequest, request: Request):
    """Validates emergency code and issues time-bounded re-enrollment ticket."""
    client_ip = request.client.host if request.client else "unknown"
    await AuthenticationLifecycleService.enforce_rate_limit(
        f"recovery_verify:ip:{client_ip}", limit=10, window_seconds=900
    )
    await AuthenticationLifecycleService.enforce_rate_limit(
        f"recovery_verify:id:{recovery_id}", limit=5, window_seconds=900
    )
    return await AccountRecoveryService.verify_challenge(recovery_id=recovery_id, challenge_code=req.challenge_code)


@router.post("/recovery/{recovery_id}/re-enroll", response_model=Dict[str, Any])
async def execute_biometric_reenrollment(recovery_id: str, req: AccountRecoveryReenrollRequest):
    """Safely updates AEAD encrypted biometric templates under authorized recovery ticket."""
    return await AccountRecoveryService.execute_biometric_reset(
        recovery_id=recovery_id,
        re_enrollment_ticket=req.re_enrollment_ticket,
        new_face_embedding=req.new_face_embedding,
        new_voice_embedding=req.new_voice_embedding
    )


# ─────────────────────────────────────────────────────────────────────────────
# 4. Fraud Intelligence & Risk Alerts
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/fraud/alerts", response_model=Dict[str, Any])
async def list_fraud_alerts(
    tenant_id: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=200),
    authorization: Optional[str] = Header(None, alias="Authorization"),
):
    """Retrieves alerts for the tenant bound to the active access token."""
    claims = await AuthenticationLifecycleService.require_access_identity(authorization)
    authorized_tenant_id = claims.get("tenant_id")
    if not isinstance(authorized_tenant_id, str) or not authorized_tenant_id.strip():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "success": False,
                "error_code": "FRAUD_TENANT_SCOPE_UNAVAILABLE",
                "message": "Fraud-alert access is unavailable because no trusted tenant is bound to this session.",
            },
        )
    if tenant_id is not None and tenant_id != authorized_tenant_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"success": False, "error_code": "TENANT_MISMATCH", "message": "Requested tenant does not match the authenticated tenant."},
        )
    alerts = await FraudIntelligenceService.get_tenant_alerts(
        tenant_id=authorized_tenant_id,
        limit=limit,
    )
    return {"success": True, "alerts": alerts, "total": len(alerts)}


@router.post("/fraud/alerts/{alert_id}/resolve", response_model=Dict[str, Any])
async def resolve_fraud_alert(
    alert_id: str,
    req: ResolveAlertRequest,
    authorization: Optional[str] = Header(None, alias="Authorization"),
):
    """Resolves an alert only within the tenant bound to the active access token."""
    claims = await AuthenticationLifecycleService.require_access_identity(authorization)
    tenant_id = claims.get("tenant_id")
    if not isinstance(tenant_id, str) or not tenant_id.strip():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "success": False,
                "error_code": "FRAUD_TENANT_SCOPE_UNAVAILABLE",
                "message": "Fraud-alert access is unavailable because no trusted tenant is bound to this session.",
            },
        )
    success = await FraudIntelligenceService.resolve_alert(
        alert_id=alert_id,
        tenant_id=tenant_id,
        resolver_notes=req.resolver_notes,
    )
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"success": False, "error_code": "ALERT_NOT_FOUND", "message": "Fraud alert not found for this tenant."},
        )
    return {"success": success, "alert_id": alert_id, "status": "RESOLVED"}


# ─────────────────────────────────────────────────────────────────────────────
# 5. Privacy & Consent Controls
# ─────────────────────────────────────────────────────────────────────────────

@router.post("/privacy/consent", response_model=Dict[str, Any])
async def record_biometric_consent(
    req: BiometricConsentRequest,
    authorization: Optional[str] = Header(None, alias="Authorization"),
):
    """Records explicit informed biometric consent under BIPA/GDPR regulations."""
    user = await AuthenticationLifecycleService.require_pre_auth_identity(
        authorization,
        req.user_id,
    )
    return await PrivacyService.record_biometric_consent(
        user_id=user["user_id"],
        tenant_id=req.tenant_id or "default_enterprise",
        purpose=req.purpose,
        retention_days=req.retention_days or 365,
        jurisdiction=req.jurisdiction or "BIPA_AND_GDPR_COMPLIANT"
    )


@router.get("/privacy/consent", response_model=Dict[str, Any])
async def get_biometric_consent_status(
    user_id: str = Query(...),
    authorization: Optional[str] = Header(None, alias="Authorization"),
):
    """Queries user consent status and retention period."""
    user = await AuthenticationLifecycleService.require_pre_auth_identity(
        authorization,
        user_id,
    )
    from app.database.repositories import ConsentRepository
    consent = await ConsentRepository.get_consent(user["user_id"])
    return {"success": True, "has_active_consent": consent is not None, "consent": consent}


@router.delete("/privacy/biometrics", response_model=Dict[str, Any])
async def purge_biometric_data(
    user_id: str = Query(...),
    authorization: Optional[str] = Header(None, alias="Authorization"),
):
    """Right-to-be-Forgotten: Permanently purges AEAD templates and produces cryptographic receipt."""
    user = await AuthenticationLifecycleService.require_pre_auth_identity(
        authorization,
        user_id,
    )
    return await PrivacyService.purge_user_biometrics(
        user_id=user["user_id"],
        requester_id=user["user_id"],
    )


@router.get("/privacy/claims/{session_id}", response_model=Dict[str, Any])
async def get_minimal_claims(
    session_id: str,
    tenant_id: Optional[str] = Query("default_tenant"),
    authorization: Optional[str] = Header(None, alias="Authorization"),
):
    """Returns minimum necessary claims with zero exposure of raw embeddings."""
    claims_identity = await AuthenticationLifecycleService.require_pre_auth_identity(
        authorization,
    )
    res = await VerificationResultRepository.get_by_verification_id(session_id)
    if not res:
        raise HTTPException(status_code=404, detail="Verification session result not found.")
    if res.get("user_id") != claims_identity["user_id"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"success": False, "error_code": "IDENTITY_MISMATCH", "message": "Verification result does not belong to the authenticated user."},
        )
    claims = PrivacyService.project_minimal_claims(verification_result=res, tenant_id=tenant_id)
    return {"success": True, "claims": claims}


# ─────────────────────────────────────────────────────────────────────────────
# 6. Document & Identity Verification
# ─────────────────────────────────────────────────────────────────────────────

@router.post("/documents/verify", response_model=Dict[str, Any])
async def verify_identity_document(
    req: DocumentVerifyRequest,
    authorization: Optional[str] = Header(None, alias="Authorization"),
):
    """Performs document OCR parsing, MRZ validation, and 1:1 face match against live selfie."""
    await AuthenticationLifecycleService.require_pre_auth_identity(authorization, req.user_id)
    return await DocumentVerificationService.verify_identity_document(
        user_id=req.user_id,
        document_image_b64=req.document_image_b64,
        live_face_b64=req.live_face_b64,
        document_type=req.document_type
    )


@router.get("/documents/providers", response_model=Dict[str, Any])
async def list_document_providers():
    """Lists registered document verification providers and validation capabilities."""
    return {
        "success": True,
        "default_provider": "NIVORA_LOCAL_NEURAL_OCR_V2",
        "providers": [
            {
                "id": "NIVORA_LOCAL_NEURAL_OCR_V2",
                "name": "Nivora Local Neural & MRZ Engine",
                "type": "LOCAL_AIR_GAPPED",
                "capabilities": ["ICAO_9303_MRZ", "LAPLACIAN_BLUR_DETECTION", "1_TO_1_FACIAL_CROSS_MATCH"],
                "status": "OPERATIONAL"
            },
            {
                "id": "JUMIO_IDENTITY_INTEGRATION_STUB",
                "name": "Jumio KYX Cloud Provider Adapter",
                "type": "AUTHORITATIVE_CLOUD",
                "capabilities": ["GOVERNMENT_DATABASE_CHECK", "BARCODE_PDF417", "NFC_CHIP_READING"],
                "status": "CONFIGURED_PLUGGABLE"
            }
        ]
    }


# ─────────────────────────────────────────────────────────────────────────────
# 7. Enterprise Analytics & Audit Export
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/analytics/overview", response_model=Dict[str, Any])
async def get_analytics_overview(
    tenant_id: Optional[str] = Query(None),
    authorization: Optional[str] = Header(None, alias="Authorization"),
):
    """Retrieves real verification counts, decision distributions, latencies, and active fraud alerts."""
    claims = await AuthenticationLifecycleService.require_access_identity(authorization)
    authorized_tenant = claims.get("tenant_id")
    if tenant_id is not None and tenant_id != authorized_tenant:
        raise HTTPException(status_code=403, detail={"success": False, "error_code": "TENANT_MISMATCH", "message": "Requested tenant does not match the authenticated tenant."})
    return await EnterpriseAnalyticsService.get_overview_analytics(tenant_id=authorized_tenant or tenant_id)


@router.get("/analytics/model-performance", response_model=Dict[str, Any])
async def get_model_performance_benchmarks():
    """Returns measured empirical benchmark metrics (FAR, FRR, APCER, BPCER) distinguishing from estimates."""
    return EnterpriseAnalyticsService.get_empirical_model_benchmarks()


@router.get("/analytics/audit-export")
async def export_audit_ledger_csv(
    limit: int = Query(500, ge=1, le=5000),
    authorization: Optional[str] = Header(None, alias="Authorization"),
):
    """Exports chronological tamper-evident audit ledger in CSV format."""
    claims = await AuthenticationLifecycleService.require_access_identity(authorization)
    user_id = claims.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"success": False, "error_code": "INVALID_ACCESS_TOKEN", "message": "Valid authentication is required."},
        )
    csv_content = await EnterpriseAnalyticsService.export_audit_ledger_csv(
        limit=limit,
        user_id=user_id,
    )
    return Response(
        content=csv_content,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=nivora_audit_ledger.csv"}
    )


# ─────────────────────────────────────────────────────────────────────────────
# 8. Industry-Specific Policy Templates
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/policies/templates", response_model=Dict[str, Any])
async def list_policy_templates():
    """Lists pre-configured industry templates for Banking, Enterprise, Healthcare, Education, and Retail."""
    templates = IndustryTemplatesService.list_templates()
    return {"success": True, "templates": templates}


@router.post("/policies/templates/{template_id}/apply", response_model=Dict[str, Any])
async def apply_policy_template(
    template_id: str,
    custom_name: Optional[str] = Query(None),
    authorization: Optional[str] = Header(None, alias="Authorization"),
):
    """Instantiates an industry policy template into the tenant's active policy registry."""
    try:
        claims = await AuthenticationLifecycleService.require_access_identity(authorization)
        tenant_id = claims.get("tenant_id")
        if not isinstance(tenant_id, str) or not tenant_id.strip():
            tenant_id = "default_enterprise"
        policy = IndustryTemplatesService.instantiate_template_as_policy(
            template_id,
            custom_name,
            organization_id=tenant_id,
        )
        return {"success": True, "policy": policy, "message": f"Instantiated template '{template_id}' as active policy."}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
