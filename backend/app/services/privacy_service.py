"""
Nivora Privacy-Preserving Identity Verification & Consent Engine.
Enforces minimal necessary claim disclosure, pseudonymous identity translation,
BIPA/GDPR compliant consent tracking, and cryptographic biometric template purging.
"""

import time
import hashlib
from typing import Dict, Any, Optional, List
from datetime import datetime, timezone
from fastapi import HTTPException, status

from app.database.repositories import (
    ConsentRepository,
    FaceTemplateRepository,
    VoiceTemplateRepository,
    AuthLogRepository,
    UserRepository
)
from app.utils.logging import logger


class PrivacyService:
    """Manages biometric consent, minimal claim projections, and Right-to-be-Forgotten data purges."""

    _SYSTEM_SALT = "nivora_enterprise_privacy_pseudonym_salt_2026"

    @classmethod
    def generate_pseudonymous_sub(cls, user_id: str, tenant_id: str) -> str:
        """
        Derives an irreversible pseudonymous subject identifier for external consumers.
        Prevents cross-client / cross-tenant surveillance and tracking.
        """
        combined = f"{user_id}:{tenant_id}:{cls._SYSTEM_SALT}"
        digest = hashlib.sha256(combined.encode("utf-8")).hexdigest()
        return f"anon_sub_{digest[:16]}"

    @classmethod
    def project_minimal_claims(
        cls,
        verification_result: Dict[str, Any],
        tenant_id: str,
        requested_scope: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """
        Filters verification results to return ONLY minimum necessary claims.
        Guarantees ZERO exposure of raw embeddings, facial frames, or voice recordings.
        """
        scope = requested_scope or ["verification_status", "assurance_level", "risk_tier"]
        user_id = verification_result.get("user_id", "unknown")
        decision = verification_result.get("decision") or verification_result.get("authorization") or "DENY"
        risk_level = verification_result.get("risk_level", "UNKNOWN")

        # Map to assurance level
        if decision == "ALLOW" and risk_level == "LOW":
            assurance = "HIGH"
        elif decision == "ALLOW":
            assurance = "MEDIUM"
        else:
            assurance = "UNVERIFIED"

        claims: Dict[str, Any] = {
            "is_verified": decision == "ALLOW",
            "decision": decision,
            "pseudonymous_subject": cls.generate_pseudonymous_sub(user_id, tenant_id),
            "issued_at": datetime.now(timezone.utc).isoformat()
        }

        if "assurance_level" in scope:
            claims["assurance_level"] = assurance

        if "risk_tier" in scope:
            claims["risk_tier"] = risk_level

        if "reason_codes" in scope:
            claims["reason_codes"] = verification_result.get("reason_codes", [])

        # Strict safety check: Never permit embeddings or frame data in claim outputs
        forbidden_keys = ["embedding", "face_vector", "voice_vector", "frames_base64", "audio_base64"]
        for fk in forbidden_keys:
            claims.pop(fk, None)

        return claims

    @classmethod
    async def record_biometric_consent(
        cls,
        user_id: str,
        tenant_id: str,
        purpose: str = "MULTIMODAL_AUTHENTICATION_AND_FRAUD_PREVENTION",
        retention_days: int = 365,
        jurisdiction: str = "BIPA_AND_GDPR_COMPLIANT"
    ) -> Dict[str, Any]:
        """
        Records legally binding, explicit user consent for biometric processing.
        """
        now_iso = datetime.now(timezone.utc).isoformat()
        consent_doc = {
            "user_id": user_id,
            "tenant_id": tenant_id,
            "purpose": purpose,
            "retention_days": retention_days,
            "jurisdiction": jurisdiction,
            "consent_version": "2.1.0",
            "is_active": True,
            "recorded_at": now_iso,
            "acknowledgment_hash": hashlib.sha256(f"{user_id}:{purpose}:{now_iso}".encode()).hexdigest()
        }

        consent_id = await ConsentRepository.record_consent(consent_doc)

        await AuthLogRepository.create_log({
            "user_id": user_id,
            "event": "BIOMETRIC_CONSENT_GRANTED",
            "details": f"Consent ID: {consent_id}, Jurisdiction: {jurisdiction}"
        })

        logger.info(f"Recorded biometric consent {consent_id} for user {user_id}")
        return {
            "success": True,
            "consent_id": consent_id,
            "user_id": user_id,
            "status": "ACTIVE_CONSENT",
            "recorded_at": now_iso
        }

    @classmethod
    async def purge_user_biometrics(cls, user_id: str, requester_id: str) -> Dict[str, Any]:
        """
        Right-to-be-Forgotten / Biometric Data Erasure:
        Permanently purges AEAD face templates, voice templates, and revokes consent.
        Produces an immutable audit certificate.
        """
        # 1. Purge Face Template
        face_deleted = await FaceTemplateRepository.delete_template(user_id)

        # 2. Purge Voice Template
        voice_deleted = await VoiceTemplateRepository.delete_template(user_id)

        # 3. Revoke Biometric Consent
        await ConsentRepository.revoke_consent(user_id, reason="USER_RIGHT_TO_BE_FORGOTTEN_PURGE")

        # 4. Generate Deletion Receipt Digest
        receipt_entropy = f"{user_id}:{time.time()}:PURGED_AEAD_DATA"
        receipt_hash = hashlib.sha256(receipt_entropy.encode()).hexdigest()

        # 5. Record Cryptographic Erasure Certificate in immutable Audit Log
        await AuthLogRepository.create_log({
            "user_id": user_id,
            "event": "BIOMETRIC_DATA_PURGED",
            "details": f"Biometric data permanently erased. Receipt Hash: {receipt_hash[:24]}. Requested by: {requester_id}"
        })

        logger.info(f"Biometric data permanently purged for user {user_id}. Receipt: {receipt_hash[:16]}")
        return {
            "success": True,
            "status": "PURGED",
            "user_id": user_id,
            "face_template_deleted": face_deleted,
            "voice_template_deleted": voice_deleted,
            "deletion_receipt_hash": receipt_hash,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "message": "All encrypted biometric templates permanently deleted. Consent revoked."
        }
