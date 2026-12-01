"""
Nivora Adaptive Decision Engine.
Evaluates multi-modal evidence against the active dynamic verification policy
and contextual risk score to produce server-authoritative outcomes:
ALLOW, DENY, STEP_UP, or REVIEW with standardized machine-readable reason codes.
"""

from typing import Dict, Any, List, Tuple


class AdaptiveDecisionEngine:
    """
    Server-authoritative decision evaluator. External applications cannot override
    or bypass these results.
    """

    @classmethod
    def evaluate(
        cls,
        policy: Dict[str, Any],
        evidence: Dict[str, Any],
        risk_assessment: Dict[str, Any],
        is_session_valid: bool = True
    ) -> Dict[str, Any]:
        failed_gates: List[str] = []
        reason_codes: List[str] = []
        detailed_reasons: List[str] = []

        # 0. Session Validity Guard
        if not is_session_valid:
            failed_gates.append("session_validity")
            reason_codes.append("SESSION_EXPIRED")
            detailed_reasons.append("Authentication session has elapsed or was already consumed.")
            return {
                "decision": "DENY",
                "authorization": "DENY",
                "policy_id": policy.get("policy_id", "pol_standard_login"),
                "policy_version": policy.get("version", "1.0.0"),
                "reason_codes": reason_codes,
                "detailed_reasons": detailed_reasons,
                "failed_gates": failed_gates,
                "risk_score": risk_assessment.get("risk_score", 100.0),
                "risk_level": risk_assessment.get("risk_level", "CRITICAL")
            }

        required_modules = policy.get("required_modules", ["face_identity", "face_liveness"])
        inconclusive_action = policy.get("inconclusive_action", "DENY")
        max_risk = float(policy.get("max_risk_allowed", 40.0))

        # 1. Gate: Face Identity
        if "face_identity" in required_modules:
            face_matched = evidence.get("face_matched")
            face_sim = float(evidence.get("face_similarity") or 0.0)
            min_face_sim = float(policy.get("min_face_similarity", 0.50))

            if face_matched is False or face_sim < min_face_sim:
                failed_gates.append("face_identity")
                reason_codes.append("FACE_IDENTITY_MISMATCH")
                detailed_reasons.append(f"Face similarity score {face_sim:.2f} did not meet policy threshold {min_face_sim:.2f}.")

        # 2. Gate: Face Liveness
        if "face_liveness" in required_modules:
            liveness_verdict = evidence.get("liveness_verdict")
            liveness_score = float(evidence.get("liveness_score") or 0.0)
            min_liveness = float(policy.get("min_liveness_score", 0.50))

            if liveness_verdict == "SPOOF" or liveness_score < 0.42:
                failed_gates.append("face_liveness")
                reason_codes.append("FACE_LIVENESS_FAILED")
                detailed_reasons.append(f"Presentation attack detected: Liveness score {liveness_score:.2f} failed anti-spoofing checks.")
            elif liveness_verdict == "INSUFFICIENT_EVIDENCE":
                failed_gates.append("face_liveness")
                reason_codes.append("INSUFFICIENT_EVIDENCE")
                detailed_reasons.append("Liveness analysis yielded insufficient physical evidence or active kinematic challenge was incomplete.")

        # 3. Gate: Voice Identity
        if "voice_identity" in required_modules:
            voice_matched = evidence.get("voice_matched")
            voice_sim = float(evidence.get("voice_similarity") or 0.0)
            min_voice_sim = float(policy.get("min_voice_similarity", 0.60))

            if not evidence.get("voice_evaluated"):
                failed_gates.append("voice_identity")
                reason_codes.append("POLICY_REQUIREMENT_NOT_MET")
                detailed_reasons.append("Voice identity was required by active policy but was not submitted.")
            elif voice_matched is False or voice_sim < min_voice_sim:
                failed_gates.append("voice_identity")
                reason_codes.append("SPEAKER_MISMATCH")
                detailed_reasons.append(f"Speaker similarity score {voice_sim:.2f} did not meet policy threshold {min_voice_sim:.2f}.")

        # 4. Gate: Audio Anti-Spoofing
        if "audio_anti_spoofing" in required_modules:
            audio_pad_verdict = evidence.get("audio_pad_verdict")
            if audio_pad_verdict == "SPOOF":
                failed_gates.append("audio_anti_spoofing")
                reason_codes.append("AUDIO_SPOOF_DETECTED")
                detailed_reasons.append("Synthesized voice cloning or acoustic replay attack detected by Audio PAD.")

        # 5. Gate: Deepfake Detection
        if "deepfake_detection" in required_modules:
            deepfake_prob = float(evidence.get("deepfake_probability") or 0.0)
            max_deepfake_prob = float(policy.get("max_deepfake_probability", 0.40))

            if deepfake_prob > max_deepfake_prob:
                failed_gates.append("deepfake_detection")
                reason_codes.append("DEEPFAKE_DETECTED")
                detailed_reasons.append(f"DeepQShield ResNeXt50 neural detector flagged deepfake probability of {deepfake_prob:.2f} (Policy max: {max_deepfake_prob:.2f}).")

        # 6. Gate: Contextual Risk Threshold
        current_risk = float(risk_assessment.get("risk_score", 0.0))
        if current_risk > max_risk:
            failed_gates.append("risk_threshold")
            reason_codes.append("RISK_THRESHOLD_EXCEEDED")
            detailed_reasons.append(f"Computed contextual risk score of {current_risk:.1f} exceeds policy limit of {max_risk:.1f}.")

        # ─────────────────────────────────────────────────────────────────────
        # Outcome Synthesis: ALLOW, DENY, STEP_UP, REVIEW
        # ─────────────────────────────────────────────────────────────────────
        has_critical_attack = any(rc in ["DEEPFAKE_DETECTED", "FACE_LIVENESS_FAILED", "AUDIO_SPOOF_DETECTED"] for rc in reason_codes)
        has_identity_mismatch = any(rc in ["FACE_IDENTITY_MISMATCH", "SPEAKER_MISMATCH"] for rc in reason_codes)
        has_inconclusive = "INSUFFICIENT_EVIDENCE" in reason_codes

        if has_critical_attack or has_identity_mismatch:
            decision = "DENY"
        elif has_inconclusive:
            if inconclusive_action == "STEP_UP":
                decision = "STEP_UP"
                reason_codes.append("ADDITIONAL_VERIFICATION_REQUIRED")
            elif inconclusive_action == "REVIEW":
                decision = "REVIEW"
                reason_codes.append("TRANSACTION_REQUIRES_MANUAL_REVIEW")
            else:
                decision = "DENY"
        elif "RISK_THRESHOLD_EXCEEDED" in reason_codes:
            if inconclusive_action in ["STEP_UP", "REVIEW"]:
                decision = inconclusive_action
                reason_codes.append("ADDITIONAL_VERIFICATION_REQUIRED")
            else:
                decision = "DENY"
        elif len(failed_gates) > 0:
            decision = "DENY"
        else:
            decision = "ALLOW"
            detailed_reasons.append("All mandatory biometric and liveness gates satisfied within configured policy bounds.")

        return {
            "decision": decision,
            "authorization": decision,
            "policy_id": policy.get("policy_id", "pol_standard_login"),
            "policy_name": policy.get("name", "Standard Policy"),
            "policy_version": policy.get("version", "1.0.0"),
            "reason_codes": reason_codes if reason_codes else ["VERIFIED_SUCCESSFUL"],
            "detailed_reasons": detailed_reasons,
            "failed_gates": failed_gates,
            "risk_score": current_risk,
            "risk_level": risk_assessment.get("risk_level", "LOW")
        }
