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
from app.services.decision_engine import AdaptiveDecisionEngine
from app.services.device_trust_service import DeviceTrustService
from app.services.risk_engine import AdaptiveRiskEngine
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
        """Produce exactly ALLOW, DENY, or STEP_UP."""
        evidence = evidence if isinstance(evidence, dict) else {}

        if replayed:
            session_valid = False
            replay_reason = "SESSION_REPLAY_DETECTED"
        else:
            replay_reason = None

        if not session_valid:
            result = {
                "decision": "DENY",
                "authorization": "DENY",
                "policy_id": policy.get("policy_id", "pol_standard_login"),
                "policy_version": policy.get("version", "1.0.0"),
                "reason_codes": [replay_reason or "SESSION_EXPIRED_OR_INVALID"],
                "detailed_reasons": ["The authentication session is expired, invalid, or already consumed."],
                "failed_gates": ["session_validity"],
                "risk_score": 100.0,
                "risk_level": "CRITICAL",
            }
            if audit:
                await cls._audit(context, evidence, result, device_assessment)
            return result

        if device_assessment is None:
            device_assessment = {
                "trust_status": "CONTEXT_UNAVAILABLE",
                "risk_penalty": 50.0,
                "reasons": ["Device context was unavailable."],
            }

        required_modules = policy.get("required_modules") or []
        missing = cls._missing_evidence(required_modules, evidence)
        if missing:
            result = {
                "decision": "DENY",
                "authorization": "DENY",
                "policy_id": policy.get("policy_id", "pol_standard_login"),
                "policy_version": policy.get("version", "1.0.0"),
                "reason_codes": ["MISSING_REQUIRED_EVIDENCE"],
                "detailed_reasons": [f"Required server evidence is unavailable: {', '.join(missing)}."],
                "failed_gates": ["evidence_integrity"],
                "risk_score": 100.0,
                "risk_level": "CRITICAL",
            }
            if audit:
                await cls._audit(context, evidence, result, device_assessment)
            return result

        try:
            risk_assessment = AdaptiveRiskEngine.evaluate_risk(
                context=context,
                evidence=evidence,
                recent_failures_count=max(0, int(recent_failures_count)),
                session_elapsed_ratio=max(0.0, min(1.0, float(session_elapsed_ratio))),
            )
        except Exception as exc:
            logger.error("Risk dependency failed: %s", exc, exc_info=True)
            risk_assessment = {
                "risk_score": 100.0,
                "risk_level": "CRITICAL",
                "contributions": [],
                "signal_status": {"risk_engine": "DEPENDENCY_FAILURE"},
            }

        risk_score = cls._finite_score(risk_assessment.get("risk_score"))
        if risk_score is None:
            risk_score = 100.0
        device_penalty = cls._finite_score(device_assessment.get("risk_penalty"))
        if device_penalty is None:
            device_penalty = 0.0
        risk_score = min(100.0, max(0.0, risk_score + device_penalty))

        trust_status = str(device_assessment.get("trust_status", "CONTEXT_UNAVAILABLE")).upper()
        if trust_status in {"REVOKED_DEVICE", "AUTOMATION_BOT_DETECTED", "DEPENDENCY_FAILURE"}:
            result = {
                "decision": "DENY",
                "authorization": "DENY",
                "policy_id": policy.get("policy_id", "pol_standard_login"),
                "policy_version": policy.get("version", "1.0.0"),
                "reason_codes": [trust_status],
                "detailed_reasons": list(device_assessment.get("reasons") or ["Device trust validation failed."]),
                "failed_gates": ["device_trust"],
                "risk_score": 100.0,
                "risk_level": "CRITICAL",
            }
            if audit:
                await cls._audit(context, evidence, result, device_assessment)
            return result

        risk_assessment = dict(risk_assessment)
        risk_assessment["risk_score"] = round(risk_score, 1)
        risk_assessment["risk_level"] = cls._risk_level(risk_score)
        decision_result = AdaptiveDecisionEngine.evaluate(
            policy=policy,
            evidence=evidence,
            risk_assessment=risk_assessment,
            is_session_valid=True,
        )

        if risk_score >= float(getattr(settings, "GATEWAY_DENY_RISK", 70.0)):
            decision = "DENY"
        elif risk_score >= float(getattr(settings, "GATEWAY_STEP_UP_RISK", 35.0)):
            decision = "STEP_UP"
        else:
            decision = decision_result["decision"]

        if decision in {"REVIEW", "STEP-UP OTP", "STEP-UP", "STEP_UP"}:
            decision = "STEP_UP"
        elif decision in {"BLOCK", "REJECT"}:
            decision = "DENY"
        elif decision != "ALLOW":
            decision = "DENY"

        if trust_status in {"UNRECOGNIZED_NEW_DEVICE", "SUSPICIOUS_DEVICE", "CONTEXT_UNAVAILABLE"}:
            if decision == "ALLOW":
                decision = "STEP_UP"

        decision_result["decision"] = decision
        decision_result["authorization"] = decision
        decision_result["risk_score"] = round(risk_score, 1)
        decision_result["risk_level"] = cls._risk_level(risk_score)
        if trust_status in {"UNRECOGNIZED_NEW_DEVICE", "SUSPICIOUS_DEVICE", "CONTEXT_UNAVAILABLE"}:
            decision_result["reason_codes"] = list(dict.fromkeys(
                decision_result.get("reason_codes", []) + ["ADDITIONAL_DEVICE_VERIFICATION_REQUIRED"]
            ))

        if audit:
            await cls._audit(context, evidence, decision_result, device_assessment)
        return decision_result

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
