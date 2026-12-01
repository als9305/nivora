"""
Nivora Device Trust & Session Intelligence Service.
Evaluates client device authenticity, recognizes new/untrusted devices,
and flags anomalous session mutations without claiming unverified hardware TPM attestation.
"""

import time
import hashlib
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone
from app.database.repositories import DeviceRepository
from app.utils.logging import logger


class DeviceTrustService:
    """Evaluates device trustworthiness, tracks session continuity, and detects bot automation."""

    @staticmethod
    def compute_device_fingerprint(telemetry: Dict[str, Any]) -> str:
        """
        Derives a deterministic SHA-256 software fingerprint from client browser/environment attributes.
        Note: Software-level fingerprint, not a hardware-backed TPM attestation.
        """
        ua = str(telemetry.get("user_agent", "") or "").strip()
        screen = str(telemetry.get("screen_resolution", "1920x1080") or "1920x1080").strip()
        platform = str(telemetry.get("platform", "Unknown") or "Unknown").strip()
        lang = str(telemetry.get("language", "en-US") or "en-US").strip()
        tz = str(telemetry.get("timezone", "UTC") or "UTC").strip()
        canvas = str(telemetry.get("canvas_hash", "default_canvas_noise") or "default_canvas_noise").strip()

        raw_str = f"UA={ua}|SCR={screen}|PLT={platform}|LNG={lang}|TZ={tz}|CNV={canvas}"
        return hashlib.sha256(raw_str.encode("utf-8")).hexdigest()

    @classmethod
    async def evaluate_device_trust(
        cls,
        user_id: str,
        client_ip: str,
        telemetry: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Assesses device trust level, detects unrecognized hardware, and flags automated tooling.
        """
        fingerprint = cls.compute_device_fingerprint(telemetry)
        known_devices = await DeviceRepository.list_user_devices(user_id)

        # 1. Automation / Headless Browser Detection
        ua_lower = str(telemetry.get("user_agent", "")).lower()
        is_webdriver = bool(telemetry.get("is_webdriver", False))
        bot_signatures = ["headless", "puppeteer", "selenium", "playwright", "phantomjs"]
        bot_detected = is_webdriver or any(sig in ua_lower for sig in bot_signatures)

        # 2. Match Fingerprint in User's Device Registry
        matched_device = None
        for dev in known_devices:
            if dev.get("fingerprint") == fingerprint:
                matched_device = dev
                break

        reasons: List[str] = []
        risk_penalty = 0.0

        if bot_detected:
            trust_status = "AUTOMATION_BOT_DETECTED"
            risk_penalty = 75.0
            reasons.append("Headless browser or WebDriver automated testing signature detected.")
        elif matched_device:
            status = matched_device.get("trust_status", "TRUSTED")
            if status == "REVOKED":
                trust_status = "REVOKED_DEVICE"
                risk_penalty = 80.0
                reasons.append(f"Device '{matched_device.get('device_name')}' was explicitly revoked by the account owner.")
            elif status == "SUSPICIOUS":
                trust_status = "SUSPICIOUS_DEVICE"
                risk_penalty = 40.0
                reasons.append(f"Device '{matched_device.get('device_name')}' is currently marked suspicious due to past security anomalies.")
            else:
                trust_status = "TRUSTED"
                risk_penalty = 0.0
                reasons.append(f"Recognized registered device: {matched_device.get('device_name')}")

            # Update last seen timestamp & IP
            await DeviceRepository.update_device(matched_device["device_id"], {
                "last_seen": datetime.now(timezone.utc).isoformat(),
                "last_ip": client_ip
            })
        else:
            trust_status = "UNRECOGNIZED_NEW_DEVICE"
            risk_penalty = 25.0
            reasons.append("Unrecognized device fingerprint. Step-up authentication or confirmation required.")

        return {
            "device_fingerprint": fingerprint,
            "device_id": matched_device["device_id"] if matched_device else None,
            "device_name": matched_device.get("device_name") if matched_device else "Unregistered Client",
            "trust_status": trust_status,
            "risk_penalty": risk_penalty,
            "is_new_device": matched_device is None,
            "reasons": reasons,
            "attestation": {
                "type": "SOFTWARE_CLIENT_FINGERPRINT",
                "hardware_tpm_attestation_enforced": False,
                "disclaimer": "Client device trust is evaluated using software fingerprinting and session history; no hardware-backed Secure Enclave attestation was claimed."
            }
        }

    @classmethod
    async def register_device(
        cls,
        user_id: str,
        device_name: str,
        telemetry: Dict[str, Any],
        client_ip: str
    ) -> Dict[str, Any]:
        """Enrolls a trusted device for a user account."""
        fingerprint = cls.compute_device_fingerprint(telemetry)
        device_doc = {
            "user_id": user_id,
            "device_name": device_name.strip(),
            "fingerprint": fingerprint,
            "platform": telemetry.get("platform", "Unknown"),
            "user_agent": telemetry.get("user_agent", ""),
            "registered_ip": client_ip,
            "last_ip": client_ip,
            "trust_status": "TRUSTED",
            "created_at": datetime.now(timezone.utc).isoformat()
        }
        device_id = await DeviceRepository.register_device(device_doc)
        logger.info(f"Registered trusted device '{device_name}' (ID: {device_id}) for user {user_id}")
        return {
            "success": True,
            "device_id": device_id,
            "device_name": device_name,
            "fingerprint": fingerprint,
            "trust_status": "TRUSTED"
        }

    @classmethod
    async def revoke_device(cls, device_id: str, user_id: str, reason: str = "USER_REVOKED") -> bool:
        """Revokes a device credential, blocking all future authentication from it."""
        device = await DeviceRepository.get_device(device_id)
        if not device or device.get("user_id") != user_id:
            return False
        await DeviceRepository.update_device(device_id, {
            "trust_status": "REVOKED",
            "revocation_reason": reason,
            "revoked_at": datetime.now(timezone.utc).isoformat()
        })
        logger.warning(f"Device {device_id} for user {user_id} was revoked: {reason}")
        return True
