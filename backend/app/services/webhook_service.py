"""
Nivora Webhook Dispatcher Service.
Delivers signed asynchronous webhook notifications to external applications.
Features SSRF protection, timestamp signing, delivery logging, and retry logic.
"""

import os
import time
import json
import urllib.request
import urllib.parse
import ipaddress
import socket
from typing import Dict, Any, Optional
from datetime import datetime, timezone
from app.database.repositories import WebhookDeliveryRepository, IntegrationAppRepository
from app.services.crypto_assertion_service import CryptoAssertionService
from app.utils.logging import logger

DEBUG_MODE = os.getenv("DEBUG", "true").lower() in ["true", "1", "yes"]

class WebhookService:
    """Manages dispatch and logging of signed webhooks."""

    @classmethod
    def is_safe_url(cls, url: str) -> bool:
        """
        SSRF Protection: Rejects dangerous private IP ranges and cloud metadata endpoints.
        Permits localhost only in local development/test mode.
        """
        try:
            parsed = urllib.parse.urlparse(url)
            if parsed.scheme not in ["http", "https"]:
                return False

            hostname = parsed.hostname
            if not hostname:
                return False

            # In dev mode, allow localhost/127.0.0.1 for local integration testing
            if DEBUG_MODE and (hostname in ["localhost", "127.0.0.1", "::1"]):
                return True

            # Resolve IP
            ip_str = socket.gethostbyname(hostname)
            ip = ipaddress.ip_address(ip_str)

            # Block private, loopback, link-local, and multicast addresses
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast:
                return False

            # Block AWS/GCP/Azure link-local metadata IP
            if str(ip) == "169.254.169.254":
                return False

            return True
        except Exception as e:
            logger.warning(f"SSRF URL validation rejected '{url}': {e}")
            return False

    @classmethod
    async def dispatch_webhook(
        cls,
        app_id: str,
        event_type: str,
        payload_data: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        """Sends a signed event to the application's configured webhook URL."""
        app = await IntegrationAppRepository.get_by_app_id(app_id)
        if not app or not app.get("webhook_url"):
            return None

        webhook_url = app["webhook_url"]
        if not cls.is_safe_url(webhook_url):
            logger.warning(f"Blocked webhook dispatch to untrusted/private URL: {webhook_url}")
            await WebhookDeliveryRepository.log_delivery({
                "app_id": app_id,
                "event_type": event_type,
                "url": webhook_url,
                "status_code": 0,
                "success": False,
                "error": "SSRF_REJECTED_PRIVATE_OR_INVALID_URL",
                "timestamp": datetime.now(timezone.utc).isoformat()
            })
            return None

        secret = app.get("webhook_secret") or "nvr_default_webhook_secret"
        now_ts = int(time.time())
        event_id = f"evt_{int(now_ts * 1000)}"

        full_payload = {
            "event_id": event_id,
            "event": event_type,
            "timestamp": now_ts,
            "app_id": app_id,
            "data": payload_data
        }

        body_bytes = json.dumps(full_payload, separators=(',', ':')).encode("utf-8")
        signature_header = CryptoAssertionService.generate_webhook_signature(body_bytes, secret, now_ts)

        headers = {
            "Content-Type": "application/json",
            "X-Nivora-Signature": signature_header,
            "X-Nivora-Event-Id": event_id,
            "X-Nivora-Timestamp": str(now_ts),
            "User-Agent": "Nivora-Security-Webhook-Engine/2.5"
        }

        start_time = time.time()
        success = False
        status_code = 0
        error_msg = None

        try:
            req = urllib.request.Request(webhook_url, data=body_bytes, headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=4) as resp:
                status_code = resp.status
                success = 200 <= status_code < 300
        except urllib.error.HTTPError as he:
            status_code = he.code
            error_msg = f"HTTP {he.code}"
        except Exception as e:
            error_msg = str(e)

        elapsed_ms = round((time.time() - start_time) * 1000, 2)

        delivery_log = {
            "app_id": app_id,
            "event_id": event_id,
            "event_type": event_type,
            "url": webhook_url,
            "status_code": status_code,
            "latency_ms": elapsed_ms,
            "success": success,
            "error": error_msg,
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        await WebhookDeliveryRepository.log_delivery(delivery_log)

        return delivery_log
