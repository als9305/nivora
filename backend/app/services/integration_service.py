"""
Module 5 External Integration & Authorization Service for Nivora.
Enables third-party applications to initiate multimodal biometric authentication,
receive signed server-authoritative decisions (ALLOW/DENY), and verify webhooks.
"""

import time
import os
import sys
import uuid
import hmac
import hashlib
import secrets
from datetime import datetime, timezone
from typing import Dict, Any, Optional, List, Tuple

from app.database.repositories import IntegrationAppRepository, IntegrationTransactionRepository
from app.services.voice_service import VoiceSessionManager
from app.utils.security import create_jwt_token
from app.utils.logging import logger


def _hash_secret(secret: str) -> str:
    salt = secrets.token_hex(16)
    key = hashlib.pbkdf2_hmac("sha256", secret.encode("utf-8"), salt.encode("utf-8"), 100000)
    return f"{salt}:{key.hex()}"


def _verify_secret(secret: str, stored_hash: str) -> bool:
    try:
        parts = stored_hash.split(":")
        if len(parts) != 2:
            return False
        salt, expected_hex = parts[0], parts[1]
        key = hashlib.pbkdf2_hmac("sha256", secret.encode("utf-8"), salt.encode("utf-8"), 100000)
        return hmac.compare_digest(key.hex(), expected_hex)
    except Exception:
        return False


def generate_webhook_signature(payload_bytes: bytes, secret: str, timestamp: int) -> str:
    """Computes HMAC-SHA256 signature: t={timestamp},v1={hex_digest}"""
    to_sign = f"{timestamp}.".encode("utf-8") + payload_bytes
    sig = hmac.new(secret.encode("utf-8"), to_sign, hashlib.sha256).hexdigest()
    return f"t={timestamp},v1={sig}"


class IntegrationService:
    """
    Core engine managing external application API clients, authentication requests,
    and server-authoritative callback and webhook dispatches.
    """

    @classmethod
    async def register_app(
        cls,
        app_name: str,
        allowed_callbacks: List[str],
        webhook_url: Optional[str] = None,
        user_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Registers an external application, generating a client_id and client_secret.
        The plain client_secret is returned ONCE upon creation and hashed for storage.
        """
        app_id = f"app_{uuid.uuid4().hex[:12]}"
        client_id = f"nvr_client_{secrets.token_hex(12)}"
        client_secret = f"nvr_sec_{secrets.token_urlsafe(32)}"
        webhook_secret = secrets.token_hex(24)

        app_doc = {
            "app_id": app_id,
            "app_name": app_name.strip(),
            "client_id": client_id,
            "client_secret_hash": _hash_secret(client_secret),
            "allowed_callbacks": [cb.strip() for cb in allowed_callbacks if cb.strip()],
            "webhook_url": webhook_url.strip() if webhook_url else None,
            "webhook_secret": webhook_secret,
            "user_id": user_id,
            "is_active": True,
            "created_at": datetime.now(timezone.utc).isoformat()
        }

        await IntegrationAppRepository.create_app(app_doc)
        logger.info(f"Registered external integration app '{app_name}' (client_id: {client_id})")

        return {
            "success": True,
            "app_id": app_id,
            "app_name": app_name,
            "client_id": client_id,
            "client_secret": client_secret,  # Displayed only once
            "webhook_secret": webhook_secret,
            "allowed_callbacks": app_doc["allowed_callbacks"],
            "webhook_url": app_doc["webhook_url"],
            "message": "Application registered successfully. Store client_secret securely; it cannot be recovered."
        }

    @classmethod
    async def authenticate_client(cls, client_id: str, client_secret: str) -> Optional[Dict[str, Any]]:
        """Verifies OAuth/API client credentials."""
        app = await IntegrationAppRepository.get_by_client_id(client_id)
        if not app or not app.get("is_active", True):
            return None
        if not _verify_secret(client_secret, app.get("client_secret_hash", "")):
            return None
        return app

    @classmethod
    async def initiate_authentication(
        cls,
        client_id: str,
        user_id: str,
        callback_url: str,
        state: Optional[str] = None,
        policy: str = "STANDARD"
    ) -> Dict[str, Any]:
        """
        Initiates an external application authentication transaction.
        Validates callback URL against registered domains and spawns an active session.
        """
        app = await IntegrationAppRepository.get_by_client_id(client_id)
        if not app:
            return {"success": False, "error_code": "INVALID_CLIENT", "message": "Client ID is not registered."}

        # Validate callback against allowlisted URLs
        allowed = app.get("allowed_callbacks", [])
        if not any(callback_url.startswith(cb) for cb in allowed):
            return {
                "success": False,
                "error_code": "INVALID_CALLBACK_URL",
                "message": f"Callback URL '{callback_url}' is not in the allowlisted domains for this application."
            }

        request_id = f"nvr_req_{uuid.uuid4().hex[:16]}"
        now = time.time()
        ttl_seconds = 300  # 5 minutes default expiry

        # Create linked biometric authentication session
        auth_session = VoiceSessionManager.create_session(
            user_id=user_id,
            purpose="VERIFY",
            ttl_seconds=ttl_seconds,
            integration_request_id=request_id
        )

        tx_doc = {
            "request_id": request_id,
            "client_id": client_id,
            "app_name": app.get("app_name"),
            "user_id": user_id,
            "session_id": auth_session["session_id"],
            "callback_url": callback_url,
            "state": state,
            "policy": policy,
            "status": "PENDING",
            "decision": None,
            "authorization": None,
            "confidence": 0.0,
            "risk_level": "UNKNOWN",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "expires_at": auth_session["expires_at"],
            "completed_at": None,
            "signed_token": None
        }

        await IntegrationTransactionRepository.save_transaction(tx_doc)
        logger.info(f"Initiated integration auth request {request_id} for client {client_id} (user: {user_id})")

        return {
            "success": True,
            "request_id": request_id,
            "session_id": auth_session["session_id"],
            "auth_url": f"/auth?session_id={auth_session['session_id']}&request_id={request_id}",
            "expires_at": auth_session["expires_at"],
            "duration_seconds": ttl_seconds,
            "status": "PENDING",
            "challenge_phrase": auth_session["challenge_phrase"],
            "message": "Authentication request created. Direct user to auth_url to complete biometric verification."
        }

    @classmethod
    def record_authentication_result(
        cls,
        request_id: str,
        user_id: str,
        decision: str,
        authorization: str,
        risk_level: str,
        confidence: float,
        decision_report: Dict[str, Any]
    ) -> None:
        """
        Synchronously updates the integration transaction when Module 5 finishes,
        mints a signed verification JWT, and triggers signed webhook notification.
        """
        import asyncio
        asyncio.create_task(
            cls._async_record_result(
                request_id, user_id, decision, authorization, risk_level, confidence, decision_report
            )
        )

    @classmethod
    async def _async_record_result(
        cls,
        request_id: str,
        user_id: str,
        decision: str,
        authorization: str,
        risk_level: str,
        confidence: float,
        decision_report: Dict[str, Any]
    ) -> None:
        tx = await IntegrationTransactionRepository.get_by_request_id(request_id)
        if not tx:
            return

        is_allowed = (authorization == "ALLOW" or decision in ["AUTHENTICATED", "ALLOW"])
        final_auth_decision = "ALLOW" if is_allowed else "DENY"
        now_iso = datetime.now(timezone.utc).isoformat()

        # Generate a tamper-proof signed JWT assertion for the external application
        claims = {
            "iss": "nivora-security-layer",
            "aud": tx["client_id"],
            "sub": user_id,
            "request_id": request_id,
            "decision": final_auth_decision,
            "authorization": final_auth_decision,
            "assurance_level": decision_report.get("assurance_level", "STANDARD" if is_allowed else "NOT_ESTABLISHED"),
            "confidence": confidence,
            "risk_level": risk_level,
            "timestamp": now_iso
        }
        signed_token = create_jwt_token(claims, expires_delta=60)

        tx["status"] = "COMPLETED"
        tx["decision"] = decision
        tx["authorization"] = final_auth_decision
        tx["risk_level"] = risk_level
        tx["confidence"] = confidence
        tx["completed_at"] = now_iso
        tx["signed_token"] = signed_token
        tx["decision_report"] = {
            "authorization": final_auth_decision,
            "assurance_level": claims["assurance_level"],
            "overall_confidence": confidence,
            "risk_level": risk_level,
            "failed_security_gates": decision_report.get("failed_security_gates", []),
            "attack_indicators": decision_report.get("attack_indicators", []),
            "decision_reasons": decision_report.get("decision_reasons", [])
        }

        await IntegrationTransactionRepository.save_transaction(tx)
        logger.info(f"Integration request {request_id} finalized: {final_auth_decision} (Confidence: {confidence:.2f})")

        # Send signed webhook if configured for application
        app = await IntegrationAppRepository.get_by_client_id(tx["client_id"])
        if app and app.get("webhook_url"):
            try:
                import json
                import urllib.request

                webhook_url = app["webhook_url"]
                webhook_secret = app.get("webhook_secret") or "nvr_default_webhook_secret"
                now_ts = int(time.time())

                webhook_body = json.dumps({
                    "event": "authentication.completed",
                    "request_id": request_id,
                    "user_id": user_id,
                    "decision": final_auth_decision,
                    "authorization": final_auth_decision,
                    "assurance_level": claims["assurance_level"],
                    "confidence": confidence,
                    "risk_level": risk_level,
                    "state": tx.get("state"),
                    "signed_token": signed_token,
                    "timestamp": now_ts
                }).encode("utf-8")

                sig_header = generate_webhook_signature(webhook_body, webhook_secret, now_ts)

                req = urllib.request.Request(
                    webhook_url,
                    data=webhook_body,
                    headers={
                        "Content-Type": "application/json",
                        "X-Nivora-Signature": sig_header,
                        "User-Agent": "Nivora-Security-Webhook/2.5"
                    },
                    method="POST"
                )
                with urllib.request.urlopen(req, timeout=3) as resp:
                    logger.info(f"Webhook dispatched to {webhook_url}: HTTP {resp.status}")
            except Exception as we:
                logger.warning(f"Webhook dispatch failed for request {request_id}: {we}")

    @classmethod
    async def get_request_status(cls, request_id: str) -> Optional[Dict[str, Any]]:
        """
        Queries status of an integration transaction for client polling.
        Exposes decision, confidence, and signed token without any raw biometrics.
        """
        tx = await IntegrationTransactionRepository.get_by_request_id(request_id)
        if not tx:
            return None

        now = time.time()
        is_expired = now > tx.get("expires_at", 0) and tx.get("status") == "PENDING"
        if is_expired:
            tx["status"] = "EXPIRED"
            tx["decision"] = "EXPIRED"
            tx["authorization"] = "DENY"

        return {
            "success": True,
            "request_id": tx["request_id"],
            "client_id": tx["client_id"],
            "app_name": tx.get("app_name"),
            "user_id": tx["user_id"],
            "status": tx["status"],
            "decision": tx.get("decision"),
            "authorization": tx.get("authorization"),
            "confidence": tx.get("confidence", 0.0),
            "risk_level": tx.get("risk_level"),
            "callback_url": tx.get("callback_url"),
            "state": tx.get("state"),
            "created_at": tx.get("created_at"),
            "completed_at": tx.get("completed_at"),
            "signed_token": tx.get("signed_token"),
            "decision_report": tx.get("decision_report")
        }
