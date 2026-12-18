"""
Centralized Risk and Policy Engine for NIVORA.

This module is the integration boundary used by the Adaptive Security Gateway.
It validates server-produced evidence, computes normalized risk, evaluates
versioned policies, and records auditable risk decisions.
"""

from __future__ import annotations

import math
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional

from app.config import settings
from app.database.repositories import RiskEvaluationRepository
from app.services.decision_engine import AdaptiveDecisionEngine
from app.services.risk_engine import AdaptiveRiskEngine
from app.utils.logging import logger


ALLOWED_OUTCOMES = {"ALLOW", "DENY", "STEP_UP"}

MANDATORY_CONTROLS = {
    "face_identity": {"floor": 0.50, "field": "min_face_similarity"},
    "face_liveness": {"floor": 0.50, "field": "min_liveness_score"},
    "voice_identity": {"floor": 0.55, "field": "min_voice_similarity"},
    "deepfake_detection": {"floor": 0.50, "field": "max_deepfake_probability"},
}


class CentralizedRiskPolicyEngine:
    """One server-authoritative risk and policy evaluation implementation."""

    @staticmethod
    def _finite(value: Any) -> Optional[float]:
        try:
            number = float(value)
        except (TypeError, ValueError):
            return None
        return number if math.isfinite(number) else None

    @classmethod
    def validate_evidence(cls, evidence: Dict[str, Any]) -> Optional[str]:
        if not isinstance(evidence, dict):
            return "INVALID_EVIDENCE"
        if evidence.get("server_verified") is False:
            return "UNVERIFIED_EVIDENCE"
        if evidence.get("stale") is True:
            return "STALE_EVIDENCE"
        timestamp = evidence.get("evidence_timestamp")
        if timestamp:
            try:
                evidence_time = datetime.fromisoformat(str(timestamp).replace("Z", "+00:00"))
                if evidence_time.tzinfo is None:
                    evidence_time = evidence_time.replace(tzinfo=timezone.utc)
                age_seconds = (datetime.now(timezone.utc) - evidence_time).total_seconds()
                if age_seconds < 0 or age_seconds > 300:
                    return "STALE_EVIDENCE"
            except (TypeError, ValueError):
                return "INVALID_EVIDENCE_TIMESTAMP"
        bounded_fields = (
            "face_similarity",
            "liveness_score",
            "voice_similarity",
            "deepfake_probability",
        )
        for field in bounded_fields:
            if field not in evidence:
                continue
            value = cls._finite(evidence[field])
            if value is None or value < 0.0 or value > 1.0:
                return "INVALID_EVIDENCE_VALUE"
        return None

    @classmethod
    def missing_evidence(cls, policy: Dict[str, Any], evidence: Dict[str, Any]) -> Optional[str]:
        required = policy.get("required_modules") or []
        if "face_identity" in required and evidence.get("face_similarity") is None:
            return "MISSING_REQUIRED_EVIDENCE"
        if "face_liveness" in required and evidence.get("liveness_score") is None:
            return "MISSING_REQUIRED_EVIDENCE"
        if "voice_identity" in required and evidence.get("voice_evaluated") is not True:
            return "MISSING_REQUIRED_EVIDENCE"
        if "audio_anti_spoofing" in required and evidence.get("audio_pad_evaluated") is not True:
            return "MISSING_REQUIRED_EVIDENCE"
        if "deepfake_detection" in required and evidence.get("deepfake_probability") is None:
            return "MISSING_REQUIRED_EVIDENCE"
        return None

    @classmethod
    def validate_policy(cls, policy: Dict[str, Any]) -> Optional[str]:
        if not isinstance(policy, dict):
            return "INVALID_POLICY"
        if not policy.get("is_active", True):
            return "POLICY_INACTIVE"
        expires_at = policy.get("expires_at")
        if expires_at:
            try:
                expiration = datetime.fromisoformat(str(expires_at).replace("Z", "+00:00"))
                if expiration.tzinfo is None:
                    expiration = expiration.replace(tzinfo=timezone.utc)
                if expiration <= datetime.now(timezone.utc):
                    return "POLICY_EXPIRED"
            except (TypeError, ValueError):
                return "INVALID_POLICY_EXPIRATION"

        required = policy.get("required_modules")
        if not isinstance(required, list) or not required:
            return "INVALID_REQUIRED_MODULES"
        allowed_modules = set(MANDATORY_CONTROLS)
        allowed_modules.add("audio_anti_spoofing")
        if any(module not in allowed_modules for module in required):
            return "INVALID_REQUIRED_MODULE"

        inconclusive = str(policy.get("inconclusive_action", "DENY")).upper()
        if inconclusive not in {"ALLOW", "DENY", "STEP_UP", "REVIEW", "STEP-UP OTP"}:
            return "INVALID_INCONCLUSIVE_ACTION"

        for module, control in MANDATORY_CONTROLS.items():
            if module not in required:
                continue
            field = control["field"]
            if field not in policy:
                continue
            value = cls._finite(policy[field])
            if value is None:
                return "INVALID_POLICY_THRESHOLD"
            if module == "deepfake_detection":
                if value > control["floor"]:
                    return "POLICY_WEAKENS_MANDATORY_CONTROL"
            elif value < control["floor"]:
                return "POLICY_WEAKENS_MANDATORY_CONTROL"

        ttl = policy.get("session_ttl_seconds", 300)
        ttl_value = cls._finite(ttl)
        if ttl_value is None or ttl_value < 1 or ttl_value > 300:
            return "INVALID_SESSION_TTL"

        max_risk = cls._finite(policy.get("max_risk_allowed"))
        if max_risk is not None and not 0 <= max_risk <= 100:
            return "INVALID_MAX_RISK"
        return None

    @classmethod
    def normalize_policy(cls, policy: Dict[str, Any]) -> Dict[str, Any]:
        normalized = dict(policy)
        normalized["required_modules"] = list(dict.fromkeys(normalized.get("required_modules") or []))
        normalized["inconclusive_action"] = str(
            normalized.get("inconclusive_action", "DENY")
        ).upper().replace("STEP-UP OTP", "STEP_UP")

        rules = normalized.get("rules")
        if rules is None:
            normalized["rules"] = []
        elif not isinstance(rules, list):
            normalized["rules"] = []

        normalized.setdefault("min_face_similarity", MANDATORY_CONTROLS["face_identity"]["floor"])
        normalized.setdefault("min_liveness_score", MANDATORY_CONTROLS["face_liveness"]["floor"])
        normalized.setdefault("min_voice_similarity", MANDATORY_CONTROLS["voice_identity"]["floor"])
        normalized.setdefault("max_deepfake_probability", MANDATORY_CONTROLS["deepfake_detection"]["floor"])
        normalized.setdefault("max_risk_allowed", 70.0)
        normalized.setdefault("session_ttl_seconds", 300)
        normalized.setdefault("is_active", True)
        normalized.setdefault("version", "1.0.0")
        normalized.setdefault("policy_id", "pol_standard_login")
        return normalized

    @classmethod
    def evaluate_rules(
        cls,
        policy: Dict[str, Any],
        context: Dict[str, Any],
        risk_score: float,
        device_assessment: Dict[str, Any],
    ) -> Optional[str]:
        """Highest-priority matching rule wins; DENY always wins ties/conflicts."""
        matched: List[tuple[int, str, str]] = []
        for index, rule in enumerate(policy.get("rules") or []):
            if not isinstance(rule, dict):
                continue
            action = str(rule.get("action", "")).upper().replace("STEP-UP", "STEP_UP")
            if action not in ALLOWED_OUTCOMES:
                continue
            conditions = rule.get("conditions")
            if not isinstance(conditions, dict):
                continue
            if cls._matches_conditions(conditions, context, risk_score, device_assessment):
                priority = cls._finite(rule.get("priority")) or 0.0
                matched.append((int(priority), action, str(rule.get("rule_id") or f"rule-{index}")))

        if not matched:
            return None
        highest_priority = max(priority for priority, _, _ in matched)
        winners = [action for priority, action, _ in matched if priority == highest_priority]
        if "DENY" in winners:
            return "DENY"
        if "STEP_UP" in winners:
            return "STEP_UP"
        return "ALLOW"

    @classmethod
    def _matches_conditions(
        cls,
        conditions: Dict[str, Any],
        context: Dict[str, Any],
        risk_score: float,
        device_assessment: Dict[str, Any],
    ) -> bool:
        risk_gte = cls._finite(conditions.get("risk_score_gte"))
        if risk_gte is not None and risk_score < risk_gte:
            return False
        risk_lte = cls._finite(conditions.get("risk_score_lte"))
        if risk_lte is not None and risk_score > risk_lte:
            return False

        purpose = conditions.get("purpose")
        if purpose is not None and str(context.get("purpose") or "").upper() != str(purpose).upper():
            return False

        device_status = conditions.get("device_trust_status")
        if device_status is not None:
            actual = str(device_assessment.get("trust_status") or "").upper()
            if actual != str(device_status).upper():
                return False

        amount_gte = cls._finite(conditions.get("amount_gte"))
        if amount_gte is not None:
            amount = cls._finite(context.get("amount")) or 0.0
            if amount < amount_gte:
                return False
        return True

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
        evaluation_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        policy_error = cls.validate_policy(policy)
        evidence_error = cls.validate_evidence(evidence)
        policy = cls.normalize_policy(policy)
        missing_error = cls.missing_evidence(policy, evidence)
        device_assessment = device_assessment if isinstance(device_assessment, dict) else {
            "trust_status": "CONTEXT_UNAVAILABLE",
            "risk_penalty": 50.0,
            "reasons": ["Device context unavailable."],
        }

        if not session_valid:
            return await cls._deny_result(
                policy, context, evidence, device_assessment,
                "SESSION_REPLAY_DETECTED" if replayed else "SESSION_EXPIRED_OR_INVALID",
                evaluation_id,
            )
        if replayed:
            return await cls._deny_result(
                policy, context, evidence, device_assessment,
                "SESSION_REPLAY_DETECTED", evaluation_id,
            )
        if policy_error:
            return await cls._deny_result(
                policy, context, evidence, device_assessment,
                policy_error, evaluation_id,
            )
        if evidence_error:
            return await cls._deny_result(
                policy, context, evidence, device_assessment,
                evidence_error, evaluation_id,
            )
        if missing_error:
            return await cls._deny_result(
                policy, context, evidence, device_assessment,
                missing_error, evaluation_id,
            )

        try:
            risk_assessment = AdaptiveRiskEngine.evaluate_risk(
                context=context,
                evidence=evidence,
                recent_failures_count=max(0, int(recent_failures_count)),
                session_elapsed_ratio=max(0.0, min(1.0, float(session_elapsed_ratio))),
            )
        except Exception as exc:
            logger.error("Centralized risk dependency failed: %s", exc, exc_info=True)
            return await cls._deny_result(
                policy, context, evidence, device_assessment,
                "RISK_ENGINE_DEPENDENCY_FAILURE", evaluation_id,
            )

        risk_score = cls._finite(risk_assessment.get("risk_score"))
        if risk_score is None:
            return await cls._deny_result(
                policy, context, evidence, device_assessment,
                "INVALID_RISK_RESULT", evaluation_id,
            )
        device_penalty = cls._finite(device_assessment.get("risk_penalty")) or 0.0
        risk_score = max(0.0, min(100.0, risk_score + device_penalty))

        trust_status = str(device_assessment.get("trust_status") or "CONTEXT_UNAVAILABLE").upper()
        if trust_status in {"REVOKED_DEVICE", "AUTOMATION_BOT_DETECTED", "DEPENDENCY_FAILURE"}:
            return await cls._deny_result(
                policy, context, evidence, device_assessment,
                trust_status, evaluation_id,
                risk_score=risk_score,
            )

        decision_result = AdaptiveDecisionEngine.evaluate(
            policy=policy,
            evidence=evidence,
            risk_assessment={
                **risk_assessment,
                "risk_score": round(risk_score, 1),
                "risk_level": cls.risk_level(risk_score),
            },
            is_session_valid=True,
        )

        deny_risk = cls._finite(getattr(settings, "GATEWAY_DENY_RISK", 70.0)) or 70.0
        step_up_risk = cls._finite(getattr(settings, "GATEWAY_STEP_UP_RISK", 35.0)) or 35.0
        if risk_score >= deny_risk:
            decision = "DENY"
        elif risk_score >= step_up_risk:
            decision = "STEP_UP"
        else:
            decision = str(decision_result.get("decision") or "DENY").upper()

        if decision in {"BLOCK", "REJECT", "REVIEW"}:
            decision = "DENY" if decision == "BLOCK" or decision == "REJECT" else "DENY"
        if decision in {"STEP-UP OTP", "STEP-UP"}:
            decision = "STEP_UP"
        if decision not in ALLOWED_OUTCOMES:
            decision = "DENY"

        rule_decision = cls.evaluate_rules(policy, context, risk_score, device_assessment)
        if rule_decision == "DENY":
            decision = "DENY"
        elif rule_decision == "STEP_UP" and decision == "ALLOW":
            decision = "STEP_UP"

        if trust_status in {"UNRECOGNIZED_NEW_DEVICE", "SUSPICIOUS_DEVICE", "CONTEXT_UNAVAILABLE"}:
            if decision == "ALLOW":
                decision = "STEP_UP"

        reason_codes = list(decision_result.get("reason_codes") or [])
        if trust_status in {"UNRECOGNIZED_NEW_DEVICE", "SUSPICIOUS_DEVICE", "CONTEXT_UNAVAILABLE"}:
            reason_codes.append("ADDITIONAL_DEVICE_VERIFICATION_REQUIRED")
        reason_codes = list(dict.fromkeys(reason_codes))
        reason_codes = reason_codes or ["VERIFIED_SUCCESSFUL"]

        result = {
            "evaluation_id": evaluation_id or f"risk_eval_{uuid.uuid4().hex[:16]}",
            "decision": decision,
            "authorization": decision,
            "policy_id": policy["policy_id"],
            "policy_version": policy["version"],
            "risk_score": round(risk_score, 1),
            "risk_level": cls.risk_level(risk_score),
            "reason_codes": reason_codes,
            "detailed_reasons": decision_result.get("detailed_reasons", []),
            "risk_factors": risk_assessment.get("contributions", []),
            "signal_status": risk_assessment.get("signal_status", {}),
            "device_trust_status": trust_status,
        }
        await cls._persist_evaluation(context, evidence, device_assessment, policy, result)
        return result

    @staticmethod
    def risk_level(score: float) -> str:
        if score <= 25:
            return "LOW"
        if score <= 50:
            return "MEDIUM"
        if score <= 75:
            return "HIGH"
        return "CRITICAL"

    @classmethod
    async def _deny_result(
        cls,
        policy: Dict[str, Any],
        context: Dict[str, Any],
        evidence: Dict[str, Any],
        device_assessment: Dict[str, Any],
        reason_code: str,
        evaluation_id: Optional[str],
        risk_score: Optional[float] = None,
    ) -> Dict[str, Any]:
        score = 100.0 if risk_score is None else max(0.0, min(100.0, risk_score))
        result = {
            "evaluation_id": evaluation_id or f"risk_eval_{uuid.uuid4().hex[:16]}",
            "decision": "DENY",
            "authorization": "DENY",
            "policy_id": policy.get("policy_id", "pol_standard_login"),
            "policy_version": policy.get("version", "1.0.0"),
            "risk_score": round(score, 1),
            "risk_level": cls.risk_level(score),
            "reason_codes": [reason_code],
            "detailed_reasons": ["The centralized risk and policy engine denied the operation safely."],
            "risk_factors": [],
            "signal_status": {"centralized_engine": "FAIL_CLOSED"},
            "device_trust_status": str(device_assessment.get("trust_status") or "CONTEXT_UNAVAILABLE"),
        }
        await cls._persist_evaluation(context, evidence, device_assessment, policy, result)
        return result

    @staticmethod
    async def _persist_evaluation(
        context: Dict[str, Any],
        evidence: Dict[str, Any],
        device_assessment: Dict[str, Any],
        policy: Dict[str, Any],
        result: Dict[str, Any],
    ) -> None:
        record = {
            "evaluation_id": result["evaluation_id"],
            "tenant_id": context.get("tenant_id"),
            "user_id": context.get("user_id"),
            "session_id": context.get("session_id"),
            "request_id": context.get("request_id"),
            "client_id": context.get("client_id"),
            "policy_id": policy.get("policy_id"),
            "policy_version": policy.get("version"),
            "decision": result["decision"],
            "risk_score": result["risk_score"],
            "risk_level": result["risk_level"],
            "reason_codes": result["reason_codes"],
            "device_trust_status": device_assessment.get("trust_status"),
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        try:
            await RiskEvaluationRepository.save_evaluation(record)
        except Exception as exc:
            logger.error("Risk evaluation audit persistence failed: %s", exc, exc_info=True)
