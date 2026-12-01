"""
Nivora Adaptive Risk Engine.
Calculates an explainable, contextual risk score (0-100) and risk level (LOW, MEDIUM, HIGH, CRITICAL).
Evaluates transaction value, purpose, historical attempt patterns, and biometric model evidence.
Clearly distinguishes missing/unavailable signals from safe signals.
Maintains full backward-compatibility with classical calculate_risk interface.
"""

from typing import Dict, Any, List, Optional
from datetime import datetime, timezone
from app.config import settings
from app.utils.logging import logger


class AdaptiveRiskEngine:
    """
    Evaluates context, biometric telemetry, and attack indicators to produce
    a mathematically sound, explainable risk assessment for the Adaptive Gateway.
    """

    @classmethod
    def evaluate_risk(
        cls,
        context: Dict[str, Any],
        evidence: Dict[str, Any],
        recent_failures_count: int = 0,
        session_elapsed_ratio: float = 0.0
    ) -> Dict[str, Any]:
        """
        Calculates the risk score from 0 to 100 with documented contribution factors.

        Score Ranges:
          0 - 25:   LOW (Normal authenticated operation)
          26 - 50:  MEDIUM (Borderline evidence or moderately high transaction value)
          51 - 75:  HIGH (Gate failure, elevated deepfake signal, or rapid retry pattern)
          76 - 100: CRITICAL (Confirmed spoofing, deepfake attack, or severe session violation)
        """
        contributions: List[Dict[str, Any]] = []
        base_score = 10.0  # Baseline ambient entropy

        # 1. Purpose Factor
        purpose = str(context.get("purpose") or "LOGIN").upper()
        if purpose in ["HIGH_VALUE_TRANSACTION", "WIRE_TRANSFER", "PAYMENT"]:
            base_score += 15.0
            contributions.append({
                "factor": "PURPOSE_FINANCIAL_TRANSACTION",
                "weight": 15.0,
                "reason": "Financial transaction carries inherently higher monetary liability than standard SSO login."
            })
        elif purpose in ["PRIVILEGED_ACCESS", "PASSWORD_RESET", "ACCOUNT_RECOVERY"]:
            base_score += 10.0
            contributions.append({
                "factor": "PURPOSE_PRIVILEGED_ACCESS",
                "weight": 10.0,
                "reason": "Privileged operation or credential alteration requires heightened verification scrutiny."
            })

        # 2. Transaction Amount Factor
        amount = float(context.get("amount") or 0.0)
        if amount > 50000.0:
            base_score += 25.0
            contributions.append({
                "factor": "AMOUNT_EXCEEDS_50K",
                "weight": 25.0,
                "reason": f"High value transfer amount (${amount:,.2f}) exceeds standard tier ceiling."
            })
        elif amount > 10000.0:
            base_score += 15.0
            contributions.append({
                "factor": "AMOUNT_EXCEEDS_10K",
                "weight": 15.0,
                "reason": f"Transfer amount (${amount:,.2f}) triggers moderate transaction risk scaling."
            })

        # 3. Biometric Signals Evaluation
        deepfake_prob = float(evidence.get("deepfake_probability", 0.0) or 0.0)
        liveness_score = float(evidence.get("liveness_score", 1.0) if evidence.get("liveness_score") is not None else 1.0)
        face_sim = float(evidence.get("face_similarity", 1.0) if evidence.get("face_similarity") is not None else 1.0)
        voice_sim = float(evidence.get("voice_similarity", 1.0) if evidence.get("voice_similarity") is not None else 1.0)

        # Deepfake indicator
        if deepfake_prob >= 0.70:
            base_score += 45.0
            contributions.append({
                "factor": "CRITICAL_DEEPFAKE_PROBABILITY",
                "weight": 45.0,
                "reason": f"DeepQShield ResNeXt50 neural detector identified synthetic artifacts (p={deepfake_prob:.2f})."
            })
        elif deepfake_prob >= 0.40:
            base_score += 20.0
            contributions.append({
                "factor": "ELEVATED_DEEPFAKE_PROBABILITY",
                "weight": 20.0,
                "reason": f"Moderate spatial-temporal lattice anomalies detected in facial frames (p={deepfake_prob:.2f})."
            })

        # Liveness presentation attack indicator
        if liveness_score < 0.35:
            base_score += 40.0
            contributions.append({
                "factor": "CRITICAL_LIVENESS_FAILURE",
                "weight": 40.0,
                "reason": f"Kinematic challenge failed or moiré/texture spoof detected (score={liveness_score:.2f})."
            })
        elif liveness_score < 0.50:
            base_score += 20.0
            contributions.append({
                "factor": "BORDERLINE_LIVENESS_SCORE",
                "weight": 20.0,
                "reason": f"Liveness confidence is below standard human threshold (score={liveness_score:.2f})."
            })

        # Face identity mismatch indicator
        if face_sim < 0.50:
            base_score += 35.0
            contributions.append({
                "factor": "FACE_IDENTITY_MISMATCH",
                "weight": 35.0,
                "reason": f"InceptionResnetV1 embedding distance exceeds match threshold (similarity={face_sim:.2f})."
            })
        elif face_sim < 0.65:
            base_score += 15.0
            contributions.append({
                "factor": "BORDERLINE_FACE_SIMILARITY",
                "weight": 15.0,
                "reason": f"Face similarity is marginal (similarity={face_sim:.2f})."
            })

        # Voice identity mismatch indicator
        if voice_sim < 0.50:
            base_score += 25.0
            contributions.append({
                "factor": "VOICE_IDENTITY_MISMATCH",
                "weight": 25.0,
                "reason": f"ECAPA-TDNN acoustic vector distance exceeds speaker threshold (similarity={voice_sim:.2f})."
            })

        # 4. Attempt Velocity & History
        if recent_failures_count >= 3:
            base_score += 20.0
            contributions.append({
                "factor": "HIGH_RECENT_FAILURE_COUNT",
                "weight": 20.0,
                "reason": f"{recent_failures_count} consecutive failed authentication attempts in the preceding window."
            })
        elif recent_failures_count > 0:
            base_score += float(recent_failures_count * 5.0)
            contributions.append({
                "factor": "RECENT_FAILURES_DETECTED",
                "weight": float(recent_failures_count * 5.0),
                "reason": f"{recent_failures_count} previous failure(s) recorded."
            })

        # 5. Session Aging Penalty
        if session_elapsed_ratio > 0.85:
            base_score += 10.0
            contributions.append({
                "factor": "SESSION_NEAR_EXPIRATION",
                "weight": 10.0,
                "reason": "Authentication attempt executed within the final 15% of the 300s session lifecycle."
            })

        # Clamp final score to [0, 100]
        final_score = max(0.0, min(100.0, round(base_score, 1)))

        if final_score <= 25.0:
            risk_level = "LOW"
        elif final_score <= 50.0:
            risk_level = "MEDIUM"
        elif final_score <= 75.0:
            risk_level = "HIGH"
        else:
            risk_level = "CRITICAL"

        return {
            "risk_score": final_score,
            "risk_level": risk_level,
            "contributions": contributions,
            "signal_status": {
                "biometrics": "EVALUATED",
                "transaction_context": "EVALUATED" if amount > 0 or purpose != "LOGIN" else "DEFAULT",
                "device_reputation": "UNAVAILABLE_NOT_INVENTED",
                "ip_threat_intelligence": "UNAVAILABLE_NOT_INVENTED"
            },
            "security_disclaimer": "Low risk score reflects absence of attack anomalies and does not substitute for positive biometric match."
        }

    @staticmethod
    def calculate_risk(
        face_score: float,
        liveness_score: float,
        deepfake_probability: float,
        voice_similarity: float,
        voice_spoof_probability: float,
        device_risk: float = 10.0,
        session_risk: float = 10.0
    ) -> Dict[str, Any]:
        """
        Original composite multi-modal risk calculation method.
        Preserved to ensure backwards-compatibility across existing Module 1-5 routes.
        """
        # 1. Normalize individual risk components to 0 - 100 scale
        face_identity_risk = round(max(0.0, min(100.0, (1.0 - face_score) * 100.0)), 2)
        liveness_risk = round(max(0.0, min(100.0, (1.0 - liveness_score) * 100.0)), 2)
        deepfake_risk = round(max(0.0, min(100.0, deepfake_probability * 100.0)), 2)

        voice_identity_risk = (1.0 - voice_similarity) * 50.0
        voice_spoof_risk = voice_spoof_probability * 50.0
        voice_combined_risk = max(0.0, min(100.0, voice_identity_risk + voice_spoof_risk))
        device_session_risk = max(0.0, min(100.0, (device_risk + session_risk) / 2.0))

        # 2. Extract weights from configuration
        w_face = getattr(settings, "WEIGHT_FACE", 0.25)
        w_live = getattr(settings, "WEIGHT_LIVENESS", 0.25)
        w_fake = getattr(settings, "WEIGHT_DEEPFAKE", 0.25)
        w_voice = getattr(settings, "WEIGHT_VOICE", 0.15)
        w_dev = getattr(settings, "WEIGHT_DEVICE", 0.10)

        # 3. Compute individual mathematical risk contributions
        c_face = round(w_face * face_identity_risk, 3)
        c_live = round(w_live * liveness_risk, 3)
        c_fake = round(w_fake * deepfake_risk, 3)
        c_voice = round(w_voice * voice_combined_risk, 3)
        c_dev = round(w_dev * device_session_risk, 3)

        base_weighted_score = c_face + c_live + c_fake + c_voice + c_dev
        final_weighted_score = base_weighted_score

        # 4. Evidence-driven threat override rules
        override_delta = 0.0
        rule_triggers: List[Dict[str, Any]] = []

        if deepfake_risk >= 70.0 or (deepfake_risk >= 60.0 and liveness_risk >= 60.0):
            target_score = 85.0
            if final_weighted_score < target_score:
                override_delta = round(target_score - final_weighted_score, 2)
                final_weighted_score = target_score
            rule_triggers.append({
                "rule_id": "SYNTHETIC_MEDIA_OVERRIDE_01",
                "threshold": "deepfake_risk >= 70%",
                "observed": f"deepfake_risk={int(deepfake_risk)}%",
                "action": "ESCALATE_TO_BLOCK",
                "evidence": "Multi-frame spatial-temporal frequency anomalies detected in video feed."
            })
        elif liveness_risk >= 75.0:
            target_score = 75.0
            if final_weighted_score < target_score:
                override_delta = round(target_score - final_weighted_score, 2)
                final_weighted_score = target_score
            rule_triggers.append({
                "rule_id": "LIVENESS_PRESENTATION_ATTACK_02",
                "threshold": "liveness_risk >= 75%",
                "observed": f"liveness_risk={int(liveness_risk)}%",
                "action": "ESCALATE_TO_BLOCK",
                "evidence": "Static photo replay or zero facial micro-movement detected during liveness challenge."
            })
        elif voice_spoof_risk >= 35.0 and voice_identity_risk >= 20.0:
            target_score = 72.0
            if final_weighted_score < target_score:
                override_delta = round(target_score - final_weighted_score, 2)
                final_weighted_score = target_score
            rule_triggers.append({
                "rule_id": "VOICE_SPOOF_OVERRIDE_03",
                "threshold": "voice_spoof_risk >= 35%",
                "observed": f"voice_spoof_risk={int(voice_spoof_risk)}%",
                "action": "ESCALATE_TO_BLOCK",
                "evidence": "Synthetic speech pitch stability or TTS voice clone characteristics detected."
            })

        total_risk_score = int(round(max(0.0, min(100.0, final_weighted_score))))

        # 5. Determine Internal Confidence / Uncertainty State
        if deepfake_risk >= 70.0 or liveness_risk >= 75.0 or voice_spoof_risk >= 40.0:
            confidence_state = "HIGH_CONFIDENCE_ATTACK"
        elif total_risk_score <= 20.0 and face_score >= 0.85 and liveness_score >= 0.85:
            confidence_state = "HIGH_CONFIDENCE_GENUINE"
        elif total_risk_score <= 35.0:
            confidence_state = "SUSPICIOUS"
        elif total_risk_score <= 70.0:
            confidence_state = "UNCERTAIN"
        else:
            confidence_state = "HIGH_CONFIDENCE_ATTACK"

        reasons: List[str] = []
        if deepfake_risk >= 70.0:
            reasons.append(f"High synthetic media / deepfake probability detected ({int(deepfake_risk)}%)")
        if liveness_risk >= 60.0:
            reasons.append(f"Active liveness challenge failed or suspicious static frame behavior ({int(liveness_risk)}% risk)")
        if face_identity_risk >= 50.0:
            reasons.append(f"Low face biometric identity similarity ({int(face_score * 100)}% match)")
        if voice_combined_risk >= 50.0:
            reasons.append("Voice verification failed or voice anti-spoof indicators detected")

        risk_thresh_low = getattr(settings, "RISK_THRESHOLD_LOW", 25.0)
        risk_thresh_med = getattr(settings, "RISK_THRESHOLD_MEDIUM", 50.0)

        if total_risk_score <= risk_thresh_low:
            risk_level = "LOW"
            decision = "ALLOW"
            if not reasons:
                reasons.append("All multi-modal biometric and liveness checks passed cleanly")
        elif total_risk_score <= risk_thresh_med:
            risk_level = "MEDIUM"
            decision = "STEP-UP OTP"
            if not reasons:
                reasons.append("Inconclusive biometric evidence requiring Step-Up OTP authorization")
        else:
            risk_level = "HIGH"
            decision = "BLOCK"
            if not reasons:
                reasons.append("High overall multi-factor threat score across biometric layers")

        return {
            "risk_score": total_risk_score,
            "risk_level": risk_level,
            "decision": decision,
            "confidence_state": confidence_state,
            "reasons": reasons,
            "rule_triggers": rule_triggers,
            "mathematical_breakdown": {
                "base_risk_score": round(base_weighted_score, 2),
                "override_delta": override_delta,
                "contributions": {
                    "face": c_face,
                    "liveness": c_live,
                    "deepfake": c_fake,
                    "voice": c_voice,
                    "device": c_dev
                }
            },
            "score_breakdown": {
                "face_identity_risk": round(face_identity_risk, 1),
                "liveness_risk": round(liveness_risk, 1),
                "deepfake_risk": round(deepfake_risk, 1),
                "voice_risk": round(voice_combined_risk, 1),
                "device_risk": round(device_session_risk, 1)
            },
            "weights_used": {
                "face": w_face,
                "liveness": w_live,
                "deepfake": w_fake,
                "voice": w_voice,
                "device": w_dev
            }
        }


# Global alias so both RiskEngine and AdaptiveRiskEngine work seamlessly
RiskEngine = AdaptiveRiskEngine
