"""
Server-authoritative adaptive security gateway.

This is the central decision boundary for protected authentication operations.
Only server-produced evidence and server-maintained session/device state are
accepted.  Client risk scores and authorization decisions are never consumed.
"""

import math
from typing import Any, Dict, Optional

from app.config import settings
from app.database.repositories import AuthLogRepository
from app.services.device_trust_service import DeviceTrustService
from app.services.risk_policy_engine import CentralizedRiskPolicyEngine
from app.utils.logging import logger


class AdaptiveSecurityGateway:
    """Central fail-closed gateway for protected authentication decisions."""

    @staticmethod
    def _finite_score(value: Any) -> Optional[float]:
        try:
            score = float(value)
        except (TypeError, ValueError):
            return None
        return score if math.isfinite(score) else None

    @classmethod
    async def evaluate_device(
        cls,
        user_id: str,
        client_ip: str,
        telemetry: Optional[Dict[str, Any]],
    ) -> Dict[str, Any]:
        if not isinstance(telemetry, dict) or not telemetry:
            return {
                "device_fingerprint": None,
                "device_id": None,
                "trust_status": "CONTEXT_UNAVAILABLE",
                "risk_penalty": 50.0,
                "is_new_device": True,
                "reasons": ["Device context is missing; access must not be inferred from absent evidence."],
            }
        try:
            return await DeviceTrustService.evaluate_device_trust(
                user_id=user_id,
                client_ip=client_ip,
                telemetry=telemetry,
            )
        except Exception as exc:
            logger.error("Device-trust dependency failed: %s", exc, exc_info=True)
            return {
                "device_fingerprint": None,
                "device_id": None,
                "trust_status": "DEPENDENCY_FAILURE",
                "risk_penalty": 100.0,
                "is_new_device": True,
                "reasons": ["Device-trust dependency failed safely."],
            }

    @classmethod
    async def evaluate(
        cls,
        *,
        policy: Dict[str, Any],
        evidence: Dict[str, Any],
        context: Dict[str, Any],
        session_valid: bool,
        replayed: bool = False,
        device_assessment: Optional[Dict[str, Any]] = None,
        recent_failures_count: int = 0,
        session_elapsed_ratio: float = 0.0,
        audit: bool = True,
    ) -> Dict[str, Any]:
        """Produce exactly ALLOW, DENY, or STEP_UP through the central engine."""
        evidence = evidence if isinstance(evidence, dict) else {}
        if device_assessment is None:
            device_assessment = {
                "trust_status": "CONTEXT_UNAVAILABLE",
                "risk_penalty": 50.0,
                "reasons": ["Device context was unavailable."],
            }
        result = await CentralizedRiskPolicyEngine.evaluate(
            policy=policy,
            evidence=evidence,
            context=context,
            session_valid=session_valid,
            replayed=replayed,
            device_assessment=device_assessment,
            recent_failures_count=recent_failures_count,
            session_elapsed_ratio=session_elapsed_ratio,
        )
        if audit:
            await cls._audit(context, evidence, result, device_assessment)
        return result

    @staticmethod
    def _risk_level(score: float) -> str:
        if score <= 25:
            return "LOW"
        if score <= 50:
            return "MEDIUM"
        if score <= 75:
            return "HIGH"
        return "CRITICAL"

    @staticmethod
    def _missing_evidence(required_modules: list, evidence: Dict[str, Any]) -> list:
        missing = []
        for module in required_modules:
            if module == "face_identity" and evidence.get("face_similarity") is None:
                missing.append(module)
            elif module == "face_liveness" and evidence.get("liveness_score") is None:
                missing.append(module)
            elif module == "voice_identity" and evidence.get("voice_evaluated") is not True:
                missing.append(module)
            elif module == "audio_anti_spoofing" and evidence.get("audio_pad_evaluated") is not True:
                missing.append(module)
            elif module == "deepfake_detection" and evidence.get("deepfake_probability") is None:
                missing.append(module)
        return missing

    @staticmethod
    async def _audit(
        context: Dict[str, Any],
        evidence: Dict[str, Any],
        result: Dict[str, Any],
        device_assessment: Optional[Dict[str, Any]],
    ) -> None:
        user_id = context.get("user_id")
        log_entry = {
            "session_id": context.get("session_id"),
            "request_id": context.get("request_id"),
            "client_id": context.get("client_id"),
            "tenant_id": context.get("tenant_id"),
            "user_id": user_id,
            "purpose": context.get("purpose"),
            "device_id": (device_assessment or {}).get("device_id"),
            "device_trust_status": (device_assessment or {}).get("trust_status"),
            "risk_score": result.get("risk_score"),
            "risk_level": result.get("risk_level"),
            "decision": result.get("decision"),
            "reason_codes": result.get("reason_codes", []),
            "policy_id": result.get("policy_id"),
            "policy_version": result.get("policy_version"),
        }
        try:
            await AuthLogRepository.log_attempt(log_entry)
        except Exception as exc:
            logger.error("Gateway audit write failed: %s", exc, exc_info=True)
