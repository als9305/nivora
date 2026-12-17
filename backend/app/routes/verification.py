import uuid
import math
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional
from fastapi import APIRouter, Header, HTTPException, Request, status
from app.schemas.verification import (
    FaceVerifyRequest, FaceVerifyResponse,
    LivenessChallengeRequest, LivenessChallengeResponse,
    DeepfakeVerifyRequest, DeepfakeVerifyResponse,
    VoiceVerifyRequest, VoiceVerifyResponse,
    AuthenticateRequest, StepUpOTPRequest, StepUpChallengeRequest, StepUpOTPResponse
)
from app.schemas.risk import RiskCalculateRequest, RiskCalculateResponse
from app.services.face_service import FaceService
from app.services.liveness_service import LivenessService
from app.services.deepfake_service import DeepfakeService
from app.services.voice_service import VoiceService
from app.services.risk_engine import RiskEngine
from app.services.explanation_service import ExplanationService
from app.database.repositories import AuthLifecycleRepository, AuthLogRepository, UserRepository
from app.config import settings
from app.utils.security import decode_pre_auth_token
from app.utils.logging import logger
from app.services.authentication_lifecycle_service import AuthenticationLifecycleService
from app.services.email_delivery_service import EmailDeliveryService
from app.services.voice_service import VoiceSessionManager

router = APIRouter(prefix="/api/auth", tags=["Biometric Verification"])


def _session_signals(session: Dict[str, Any]) -> Optional[Dict[str, float]]:
    face = session.get("face_evidence")
    liveness = session.get("liveness_evidence")
    deepfake = session.get("deepfake_evidence")
    voice = session.get("voice_evidence")
    if not all(isinstance(item, dict) for item in (face, liveness, deepfake, voice)):
        return None

    face_score = face.get("face_score", face.get("similarity_score"))
    liveness_score = liveness.get("score")
    deepfake_score = deepfake.get("deepfake_probability")
    if deepfake_score is None:
        result = deepfake.get("payload", {}).get("result", {}) if isinstance(deepfake.get("payload"), dict) else {}
        deepfake_score = result.get("video_fake_probability")
    voice_score = voice.get("voice_similarity")
    voice_spoof = voice.get("voice_spoof_probability")

    values = (face_score, liveness_score, deepfake_score, voice_score, voice_spoof)
    if any(not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 <= value <= 1 for value in values):
        return None
    if face.get("matched") is not True:
        return None
    if liveness.get("success") is not True or liveness.get("liveness") != "LIVE":
        return None
    if deepfake.get("success") is False or deepfake.get("model_mode") == "deepqshield_simulation":
        return None
    if voice.get("final_verdict") != "AUTHENTICATED" or voice.get("phrase_match") != "MATCHED":
        return None

    return {
        "face_score": float(face_score),
        "liveness_score": float(liveness_score),
        "deepfake_probability": float(deepfake_score),
        "voice_similarity": float(voice_score),
        "voice_spoof_probability": float(voice_spoof),
    }


def _pre_auth_claims(authorization: Optional[str]) -> Optional[Dict[str, Any]]:
    if not authorization or not authorization.startswith("Bearer "):
        return None
    return decode_pre_auth_token(authorization[7:].strip())


def _session_risk_decision(session: Dict[str, Any]) -> Optional[str]:
    signals = _session_signals(session)
    if not signals:
        return None
    result = RiskEngine.calculate_risk(
        **signals,
        device_risk=0.0,
        session_risk=10.0,
    )
    return result.get("decision")


@router.post("/face-verify", response_model=FaceVerifyResponse)
async def face_verify(
    req: FaceVerifyRequest,
    authorization: Optional[str] = Header(None, alias="Authorization"),
):
    try:
        await AuthenticationLifecycleService.require_pre_auth_identity(
            authorization,
            req.user_id,
            require_biometric_consent=True,
        )
        img = req.image_base64 or req.live_face_frame_base64 or ""
        result = await FaceService.verify_face(req.user_id, img, req.frames_base64)
        result["similarity_score"] = result.get("face_score", 0.0)
        result["face_match"] = result.get("matched", False)
        return FaceVerifyResponse(**result)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in face_verify: {e}", exc_info=True)
        return FaceVerifyResponse(
            success=False,
            face_score=0.0,
            similarity_score=0.0,
            face_match=False,
            face_count=0,
            error_code="VERIFICATION_ERROR",
            message=f"Face verification failed: {str(e)}"
        )

@router.post("/liveness", response_model=LivenessChallengeResponse)
async def liveness_challenge(req: LivenessChallengeRequest):
    try:
        result = LivenessService.evaluate_challenge(req.challenge, req.frames_base64)
        return LivenessChallengeResponse(**result)
    except Exception as e:
        logger.error(f"Error in liveness_challenge: {e}", exc_info=True)
        return LivenessChallengeResponse(
            success=False,
            challenge=req.challenge,
            performed=False,
            liveness_score=0.0,
            status="FAIL",
            message=f"Liveness challenge failed: {str(e)}"
        )

@router.post("/deepfake", response_model=DeepfakeVerifyResponse)
async def deepfake_verify(
    req: DeepfakeVerifyRequest,
    authorization: Optional[str] = Header(None, alias="Authorization"),
):
    try:
        await AuthenticationLifecycleService.require_pre_auth_identity(
            authorization,
            req.user_id,
            require_biometric_consent=True,
        )
        result = await DeepfakeService.analyze_deepfake(
            req.user_id,
            req.frames_base64,
            req.use_simulation,
            req.simulation_attack_type
        )
        return DeepfakeVerifyResponse(**result)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in deepfake_verify endpoint: {e}", exc_info=True)
        return DeepfakeVerifyResponse(
            success=False,
            deepfake_probability=1.0,
            label="ERROR",
            confidence=0.0,
            model_mode="error",
            message=f"Deepfake verification failed: {str(e)}"
        )

@router.post("/voice", response_model=VoiceVerifyResponse)
async def voice_verify(
    req: VoiceVerifyRequest,
    authorization: Optional[str] = Header(None, alias="Authorization"),
):
    try:
        await AuthenticationLifecycleService.require_pre_auth_identity(
            authorization,
            req.user_id,
            require_biometric_consent=True,
        )
        result = await VoiceService.verify_voice(req.user_id, req.audio_base64, session_id=req.session_id)
        spoof_prob = 1.0 - result.get("liveness_score", 1.0) if result.get("liveness_score") is not None else 0.0
        if "voice_spoof_probability" not in result:
            result["voice_spoof_probability"] = spoof_prob
        pm = result.get("phrase_match")
        result["phrase_match"] = bool(pm is True or pm == "MATCHED")
        if "voice_similarity" not in result:
            result["voice_similarity"] = result.get("similarity_score", 0.0)
        return VoiceVerifyResponse(
            success=result.get("success", False),
            voice_similarity=float(result.get("voice_similarity", 0.0)),
            voice_spoof_probability=float(result.get("voice_spoof_probability", 0.0)),
            phrase_match=result["phrase_match"],
            message=result.get("message", "Voice verification completed.")
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in voice_verify: {e}", exc_info=True)
        return VoiceVerifyResponse(
            success=False,
            voice_similarity=0.0,
            voice_spoof_probability=1.0,
            phrase_match=False,
            message=f"Voice verification failed: {str(e)}"
        )

@router.post("/calculate-risk", response_model=RiskCalculateResponse)
async def calculate_risk(req: RiskCalculateRequest):
    try:
        result = RiskEngine.calculate_risk(
            face_score=req.face_score,
            liveness_score=req.liveness_score,
            deepfake_probability=req.deepfake_probability,
            voice_similarity=req.voice_similarity,
            voice_spoof_probability=req.voice_spoof_probability,
            device_risk=req.device_risk,
            session_risk=req.session_risk
        )
        return RiskCalculateResponse(**result)
    except Exception as e:
        logger.error(f"Error in calculate_risk: {e}", exc_info=True)
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail={
            "error_code": "RISK_ENGINE_FAILED",
            "message": "Risk assessment could not be computed."
        }) from e

@router.post("/authenticate")
async def final_authenticate(
    req: AuthenticateRequest,
    authorization: Optional[str] = Header(None, alias="Authorization"),
):
    """
    Final composite multi-modal authentication handler.
    Combines all biometric & risk signals, logs attempt, issues token if ALLOWed.
    """
    try:
        pre_auth = _pre_auth_claims(authorization)
        if not pre_auth:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={"success": False, "error_code": "INVALID_PRE_AUTH_TOKEN", "message": "Valid pre-authentication is required."},
            )
        user_id = pre_auth.get("sub")
        user = await UserRepository.get_by_id(user_id)
        if not user or user.get("email") != pre_auth.get("email"):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={"success": False, "error_code": "INVALID_PRE_AUTH_TOKEN", "message": "Pre-authentication identity is no longer valid."},
            )
        if req.user_id != user_id or req.email.strip().casefold() != user["email"].strip().casefold():
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"success": False, "error_code": "IDENTITY_MISMATCH", "message": "Authentication request does not match the verified identity."},
            )
        await AuthenticationLifecycleService.require_pre_auth_identity(
            authorization,
            user_id,
        )

        session = VoiceSessionManager.get_session_evidence(req.session_id, user_id)
        signals = _session_signals(session) if session else None
        if not signals:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={"success": False, "error_code": "BIOMETRIC_EVIDENCE_REQUIRED", "message": "Server-verified biometric session evidence is required."},
            )

        risk_result = RiskEngine.calculate_risk(
            face_score=signals["face_score"],
            liveness_score=signals["liveness_score"],
            deepfake_probability=signals["deepfake_probability"],
            voice_similarity=signals["voice_similarity"],
            voice_spoof_probability=signals["voice_spoof_probability"],
            device_risk=0.0,
            session_risk=10.0
        )

        verif_data = {
            **signals,
        }

        explanation = await ExplanationService.generate_explanation(risk_result, verif_data)

        session_id = f"sess_{uuid.uuid4().hex[:12]}"
        token = None

        if risk_result["decision"] == "ALLOW":
            _, evidence_error = VoiceSessionManager.consume_voice_evidence_for_fusion(req.session_id, user_id)
            if evidence_error:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail={"success": False, "error_code": evidence_error, "message": "Biometric session is expired, incomplete, or already used."},
                )
            pre_auth_record = await AuthLifecycleRepository.consume_challenge(pre_auth["jti"], "pre_auth")
            if not pre_auth_record or pre_auth_record.get("user_id") != user_id:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail={"success": False, "error_code": "PRE_AUTH_TOKEN_REPLAYED", "message": "Pre-authentication token is invalid or already used."},
                )
            token = await AuthenticationLifecycleService.issue_access_session(user_id)

        log_entry = {
            "session_id": session_id,
            "user_id": user_id,
            "email": user["email"],
            "timestamp": datetime.now(timezone.utc).isoformat(),
            **signals,
            "risk_score": risk_result["risk_score"],
            "risk_level": risk_result["risk_level"],
            "decision": risk_result["decision"],
            "reasons": risk_result["reasons"],
            "explanation": explanation,
            "attack_type": "DEEPFAKE_ATTACK" if signals["deepfake_probability"] > 0.6 else "GENUINE",
        }

        log_id = await AuthLogRepository.log_attempt(log_entry)

        return {
            "success": True,
            "session_id": session_id,
            "log_id": log_id,
            "token": token,
            "decision": risk_result["decision"],
            "risk_score": risk_result["risk_score"],
            "risk_level": risk_result["risk_level"],
            "reasons": risk_result["reasons"],
            "score_breakdown": risk_result["score_breakdown"],
            "explanation": explanation,
            "message": f"Authentication finished with decision: {risk_result['decision']}"
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in final_authenticate: {e}", exc_info=True)
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail={
            "error_code": "FUSION_FAILED",
            "message": "Authentication decision could not be computed."
        }) from e

@router.post("/step-up", response_model=StepUpOTPResponse)
async def step_up_otp(
    req: StepUpOTPRequest,
    request: Request,
    authorization: Optional[str] = Header(None, alias="Authorization"),
):
    """
    Validates a single-use, email-delivered OTP bound to the pre-auth identity and biometric session.
    """
    pre_auth = _pre_auth_claims(authorization)
    if not pre_auth or pre_auth.get("sub") != req.user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"success": False, "error_code": "INVALID_PRE_AUTH_TOKEN", "message": "Valid pre-authentication is required."},
        )
    await AuthenticationLifecycleService.require_pre_auth_identity(
        authorization,
        req.user_id,
    )
    await AuthenticationLifecycleService.enforce_rate_limit(
        f"step_up:ip:{request.client.host if request.client else 'unknown'}",
        limit=10,
        window_seconds=900,
    )
    await AuthenticationLifecycleService.enforce_rate_limit(
        f"step_up:session:{req.session_id}",
        limit=5,
        window_seconds=900,
    )
    if len(req.otp_code) != 6 or not req.otp_code.isdigit():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"success": False, "error_code": "INVALID_STEP_UP_CODE", "message": "Step-up verification failed."},
        )
    session = VoiceSessionManager.get_session_evidence(req.session_id, req.user_id)
    if not session or _session_risk_decision(session) != "STEP-UP OTP":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"success": False, "error_code": "STEP_UP_NOT_REQUIRED", "message": "Verified biometric evidence does not require step-up authorization."},
        )
    challenge = await AuthLifecycleRepository.consume_challenge(
        AuthenticationLifecycleService.otp_digest(req.otp_code, req.session_id, settings.JWT_SECRET),
        "step_up_otp",
    )
    if (
        not challenge
        or challenge.get("user_id") != req.user_id
        or challenge.get("metadata", {}).get("session_id") != req.session_id
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"success": False, "error_code": "INVALID_STEP_UP_CODE", "message": "Step-up verification failed."},
        )
    _, evidence_error = VoiceSessionManager.consume_voice_evidence_for_fusion(req.session_id, req.user_id)
    if evidence_error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"success": False, "error_code": evidence_error, "message": "Biometric session is expired or already used."},
        )
    pre_auth_record = await AuthLifecycleRepository.consume_challenge(pre_auth["jti"], "pre_auth")
    if not pre_auth_record or pre_auth_record.get("user_id") != req.user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"success": False, "error_code": "PRE_AUTH_TOKEN_REPLAYED", "message": "Pre-authentication token is invalid or already used."},
        )
    token = await AuthenticationLifecycleService.issue_access_session(req.user_id)
    return StepUpOTPResponse(
        success=True,
        verified=True,
        decision="ALLOW",
        token=token,
        message="Step-up verification successful. Access granted.",
    )


@router.post("/step-up/request")
async def request_step_up_otp(
    req: StepUpChallengeRequest,
    request: Request,
    authorization: Optional[str] = Header(None, alias="Authorization"),
):
    pre_auth = _pre_auth_claims(authorization)
    if not pre_auth:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"success": False, "error_code": "INVALID_PRE_AUTH_TOKEN", "message": "Valid pre-authentication is required."},
        )
    await AuthenticationLifecycleService.require_pre_auth_identity(
        authorization,
        pre_auth["sub"],
    )
    session = VoiceSessionManager.get_session_evidence(req.session_id, pre_auth["sub"])
    if not session:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"success": False, "error_code": "BIOMETRIC_EVIDENCE_REQUIRED", "message": "Server-verified biometric session evidence is required."},
        )
    if _session_risk_decision(session) != "STEP-UP OTP":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"success": False, "error_code": "STEP_UP_NOT_REQUIRED", "message": "Verified biometric evidence does not require step-up authorization."},
        )
    user = await UserRepository.get_by_id(pre_auth["sub"])
    if not user or not user.get("email_verified", False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"success": False, "error_code": "EMAIL_NOT_VERIFIED", "message": "A verified email address is required."},
        )
    if not EmailDeliveryService.is_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"success": False, "error_code": "EMAIL_DELIVERY_UNAVAILABLE", "message": "Email delivery is not configured."},
        )
    await AuthenticationLifecycleService.enforce_rate_limit(
        f"step_up_request:ip:{request.client.host if request.client else 'unknown'}",
        limit=10,
        window_seconds=900,
    )
    await AuthenticationLifecycleService.enforce_rate_limit(
        f"step_up_request:user:{pre_auth['sub']}",
        limit=3,
        window_seconds=900,
    )
    code = f"{secrets.randbelow(900000) + 100000}"
    digest = AuthenticationLifecycleService.otp_digest(code, req.session_id, settings.JWT_SECRET)
    await AuthLifecycleRepository.create_challenge(
        token_hash=digest,
        purpose="step_up_otp",
        user_id=pre_auth["sub"],
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=5),
        metadata={"session_id": req.session_id},
    )
    try:
        await EmailDeliveryService.send_security_email(
            user["email"],
            "NIVORA step-up verification",
            f"Your one-time verification code is {code}. It expires in 5 minutes.",
        )
    except RuntimeError as exc:
        logger.warning("Step-up verification email could not be delivered.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"success": False, "error_code": "EMAIL_DELIVERY_FAILED", "message": "Email delivery is temporarily unavailable."},
        ) from exc
    return {"success": True, "message": "If eligible, a step-up code has been sent to the verified address."}

@router.post("/simulate")
async def attack_simulation(simulation_type: str = "DEEPFAKE_ATTACK", email: str = "demo@deepguard.sec"):
    raise HTTPException(
        status_code=status.HTTP_410_GONE,
        detail={
            "success": False,
            "error_code": "AUTHENTICATION_SIMULATION_DISABLED",
            "message": "Simulated authentication cannot grant or represent account access.",
        },
    )
