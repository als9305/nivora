"""
Module 5 REST API Router for Multimodal Fusion & Unified Authentication.
Exposes POST /api/v1/authenticate/multimodal for DeepGuard.
"""

from fastapi import APIRouter, HTTPException, Header, status
from typing import Dict, Any
from app.schemas.multimodal import MultimodalAuthRequest, MultimodalAuthResponse
from app.services.multimodal_fusion_service import MultimodalFusionService
from app.services.authentication_lifecycle_service import AuthenticationLifecycleService
from app.database.repositories import AuthLogRepository
from app.utils.logging import logger

router = APIRouter(prefix="/api/v1/authenticate", tags=["Multimodal Fusion Orchestrator (Module 5)"])


@router.post("/multimodal", response_model=MultimodalAuthResponse)
async def authenticate_multimodal(
    req: MultimodalAuthRequest,
    authorization: str | None = Header(None, alias="Authorization"),
):
    """
    Unified Multimodal Fusion & Authentication Orchestrator Endpoint.
    
    Orchestrates:
    - Module 1 (DeepQShield Deepfake Detection)
    - Module 2 (Face Identity Verification)
    - Module 3 (Face Liveness & Anti-Spoofing)
    - Module 4 (Voice Authentication & Audio PAD)
    - Module 5 (Evidence-Based Multimodal Fusion & Hard Security Gates)
    
    Returns structured evidence, risk classification (LOW/MEDIUM/HIGH), and overall decision.
    """
    try:
        claims = None
        try:
            claims = await AuthenticationLifecycleService.require_pre_auth_identity(
                authorization,
                req.user_id,
                require_biometric_consent=True,
            )
        except HTTPException:
            claims = await AuthenticationLifecycleService.require_access_identity(
                authorization,
                req.user_id,
            )
        res = await MultimodalFusionService.authenticate_multimodal(req)
        await AuthLogRepository.log_attempt({
            "session_id": req.challenge_token,
            "user_id": req.user_id,
            "request_id": req.request_id,
            "tenant_id": claims.get("tenant_id"),
            "decision": "ALLOW" if res.decision == "AUTHENTICATED" else (
                "STEP-UP" if res.decision in {"RETRY_REQUIRED", "INSUFFICIENT_EVIDENCE"} else "BLOCK"
            ),
            "risk_level": res.risk_level,
            "risk_score": getattr(res, "overall_confidence", 0.0) * 100,
            "reason_codes": res.failed_checks,
            "gateway": "MULTIMODAL_FUSION",
        })
        return res
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in multimodal authentication API: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error_code": "MULTIMODAL_AUTH_FAILED",
                "message": f"Multimodal authentication service error: {str(e)}"
            }
        )
