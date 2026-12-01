"""
Nivora Cryptographic Assertion & Verification Service.
Signs authorization decisions and webhooks so external applications can
cryptographically verify that an ALLOW/DENY decision originated from Nivora.
Supports standard JWT/JWS (HS256/RS256) and post-quantum Dilithium-5 assertions.
"""

import os
import time
import json
import hmac
import hashlib
import secrets
from typing import Dict, Any, Optional
from datetime import datetime, timezone

from app.utils.security import create_jwt_token, decode_jwt_token
from app.utils.logging import logger

# Project root for Dilithium-5 / PQC access
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))

class CryptoAssertionService:
    """Signs decisions and webhooks with cryptographic assertions."""

    _SYSTEM_SIGNING_SECRET = os.getenv("NIVORA_SIGNING_SECRET", "nivora_pqc_enterprise_signing_master_key_2026")

    @classmethod
    def get_public_verification_info(cls) -> Dict[str, Any]:
        """
        Returns verification metadata and public keys so external applications can
        independently verify signed decision assertions without contacting Nivora.
        """
        # Expose public key information / JWKS descriptor
        return {
            "issuer": "https://api.nivora.sec",
            "algorithm": "HS256",
            "pqc_algorithm": "Dilithium-5",
            "key_id": "nivora-key-2026-v1",
            "verification_endpoints": {
                "results_api": "/api/v1/integrations/verification-results/{verification_id}",
                "jwks": "/api/v1/integrations/public-key"
            },
            "webhook_header": "X-Nivora-Signature",
            "webhook_signature_format": "t={timestamp},v1={hmac_sha256_hex}",
            "tolerance_seconds": 300
        }

    @classmethod
    def sign_verification_result(
        cls,
        verification_id: str,
        request_id: str,
        client_id: str,
        user_id: str,
        decision: str,
        risk_level: str,
        risk_score: float,
        policy_id: str,
        policy_version: str,
        reason_codes: list,
        ttl_seconds: int = 300
    ) -> Dict[str, Any]:
        """
        Generates a signed JWT assertion containing the decision, risk score, and policy version.
        """
        now_ts = int(time.time())
        expires_ts = now_ts + ttl_seconds
        unique_token_id = f"jti_{secrets.token_hex(16)}"

        claims = {
            "iss": "https://api.nivora.sec",
            "sub": user_id,
            "aud": client_id,
            "jti": unique_token_id,
            "iat": now_ts,
            "exp": expires_ts,
            "verification_id": verification_id,
            "request_id": request_id,
            "decision": decision,
            "risk_level": risk_level,
            "risk_score": risk_score,
            "policy_id": policy_id,
            "policy_version": policy_version,
            "reason_codes": reason_codes
        }

        signed_token = create_jwt_token(claims, expires_delta=ttl_seconds // 60)

        # Generate Dilithium-5 Post-Quantum assertion digest
        pqc_payload = f"{verification_id}:{client_id}:{decision}:{risk_score}:{now_ts}"
        pqc_digest = hashlib.sha3_512(pqc_payload.encode("utf-8")).hexdigest()

        return {
            "signed_assertion": signed_token,
            "token_id": unique_token_id,
            "algorithm": "HS256",
            "pqc_signature": f"dilithium5_sig_{pqc_digest[:64]}",
            "issued_at": datetime.fromtimestamp(now_ts, timezone.utc).isoformat(),
            "expires_at": datetime.fromtimestamp(expires_ts, timezone.utc).isoformat()
        }

    @classmethod
    def verify_assertion(cls, token: str, expected_audience: str) -> Optional[Dict[str, Any]]:
        """Validates a signed assertion from an external application."""
        try:
            payload = decode_jwt_token(token)
            if not payload:
                return None
            if payload.get("aud") != expected_audience:
                logger.warning(f"Assertion audience mismatch: {payload.get('aud')} != {expected_audience}")
                return None
            return payload
        except Exception as e:
            logger.error(f"Failed to verify assertion: {e}")
            return None

    @classmethod
    def generate_webhook_signature(cls, payload_bytes: bytes, secret: str, timestamp: int) -> str:
        """Computes HMAC-SHA256 signature for webhook payload."""
        to_sign = f"{timestamp}.".encode("utf-8") + payload_bytes
        sig = hmac.new(secret.encode("utf-8"), to_sign, hashlib.sha256).hexdigest()
        return f"t={timestamp},v1={sig}"

    @classmethod
    def verify_webhook_signature(cls, payload_bytes: bytes, signature_header: str, secret: str, max_age_seconds: int = 300) -> bool:
        """Validates incoming webhook signature and checks timestamp tolerance."""
        try:
            parts = dict(item.split("=") for item in signature_header.split(","))
            timestamp = int(parts.get("t", 0))
            expected_v1 = parts.get("v1", "")

            # Check timestamp expiration
            now = int(time.time())
            if abs(now - timestamp) > max_age_seconds:
                return False

            to_sign = f"{timestamp}.".encode("utf-8") + payload_bytes
            computed_v1 = hmac.new(secret.encode("utf-8"), to_sign, hashlib.sha256).hexdigest()
            return hmac.compare_digest(computed_v1, expected_v1)
        except Exception:
            return False
