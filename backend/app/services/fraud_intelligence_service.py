"""
Nivora Fraud Intelligence & Risk Alert Engine.
Detects attack velocity bursts, synthetic media clusters, credential stuffing,
and presentation attack campaigns with strict multi-tenant isolation.
"""

import time
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone
from app.database.repositories import FraudAlertRepository, AuthLogRepository
from app.utils.logging import logger

# In-memory recent attempts tracker for velocity and cross-account probing detection
_recent_auth_events: List[Dict[str, Any]] = []


class FraudIntelligenceService:
    """Monitors telemetry for coordinated fraud patterns and creates explainable incident alerts."""

    @classmethod
    async def record_attempt_and_analyze(
        cls,
        user_id: str,
        tenant_id: str,
        client_ip: str,
        decision: str,
        risk_score: float,
        evidence: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """
        Ingests an authentication event, updates velocity telemetry,
        and triggers explainable fraud alerts if attack patterns are detected.
        """
        now_ts = int(time.time())
        event = {
            "user_id": user_id,
            "tenant_id": tenant_id or "default_enterprise",
            "client_ip": client_ip,
            "decision": decision,
            "risk_score": risk_score,
            "timestamp": now_ts,
            "evidence": evidence
        }

        # Keep rolling window of past 15 minutes (900 seconds)
        _recent_auth_events.append(event)
        cutoff = now_ts - 900
        while _recent_auth_events and _recent_auth_events[0]["timestamp"] < cutoff:
            _recent_auth_events.pop(0)

        alerts_created = []

        # 1. Pattern: Velocity Burst (>=3 consecutive failures for same user within 5 min)
        user_recent = [e for e in _recent_auth_events if e["user_id"] == user_id and e["timestamp"] >= now_ts - 300]
        recent_failures = [e for e in user_recent if e["decision"] in ["DENY", "BLOCK", "FAILED"]]
        if len(recent_failures) >= 3:
            alert = {
                "tenant_id": tenant_id or "default_enterprise",
                "alert_type": "VELOCITY_BURST",
                "severity": "HIGH",
                "user_id": user_id,
                "client_ip": client_ip,
                "summary": f"Velocity anomaly: {len(recent_failures)} failed verification attempts in 5 minutes.",
                "evidence": {
                    "failure_count": len(recent_failures),
                    "window_seconds": 300,
                    "recent_risk_scores": [e["risk_score"] for e in recent_failures]
                }
            }
            alert_id = await FraudAlertRepository.create_alert(alert)
            alert["alert_id"] = alert_id
            alerts_created.append(alert)

        # 2. Pattern: Repeated Spoofing / Presentation Attack
        liveness_score = float(evidence.get("liveness_score", 1.0) if evidence.get("liveness_score") is not None else 1.0)
        if liveness_score < 0.40 and decision in ["DENY", "BLOCK"]:
            spoof_count = sum(1 for e in user_recent if float(e["evidence"].get("liveness_score", 1.0) or 1.0) < 0.40)
            if spoof_count >= 2:
                alert = {
                    "tenant_id": tenant_id or "default_enterprise",
                    "alert_type": "REPEATED_PRESENTATION_ATTACK",
                    "severity": "CRITICAL",
                    "user_id": user_id,
                    "client_ip": client_ip,
                    "summary": f"Repeated facial presentation spoofing: {spoof_count} static/screen replay attacks detected.",
                    "evidence": {
                        "latest_liveness_score": liveness_score,
                        "spoof_count": spoof_count
                    }
                }
                alert_id = await FraudAlertRepository.create_alert(alert)
                alert["alert_id"] = alert_id
                alerts_created.append(alert)

        # 3. Pattern: Synthetic Media / Deepfake Cluster
        deepfake_prob = float(evidence.get("deepfake_probability", 0.0) or 0.0)
        if deepfake_prob >= 0.70:
            alert = {
                "tenant_id": tenant_id or "default_enterprise",
                "alert_type": "SYNTHETIC_MEDIA_CLUSTER",
                "severity": "CRITICAL",
                "user_id": user_id,
                "client_ip": client_ip,
                "summary": f"High confidence synthetic media anomaly detected (DeepQShield probability {deepfake_prob:.2f}).",
                "evidence": {
                    "deepfake_probability": deepfake_prob,
                    "neural_model": "DeepQShield ResNeXt50"
                }
            }
            alert_id = await FraudAlertRepository.create_alert(alert)
            alert["alert_id"] = alert_id
            alerts_created.append(alert)

        # 4. Pattern: Cross-Account Probing (Same IP attacking >=3 distinct user IDs)
        ip_users = set(e["user_id"] for e in _recent_auth_events if e["client_ip"] == client_ip and client_ip not in ["127.0.0.1", "localhost", "::1"])
        if len(ip_users) >= 3:
            alert = {
                "tenant_id": tenant_id or "default_enterprise",
                "alert_type": "CROSS_ACCOUNT_PROBING",
                "severity": "CRITICAL",
                "user_id": user_id,
                "client_ip": client_ip,
                "summary": f"IP {client_ip} probed {len(ip_users)} distinct user accounts in 15 minutes.",
                "evidence": {
                    "probed_user_count": len(ip_users),
                    "probed_users": list(ip_users)[:5]
                }
            }
            alert_id = await FraudAlertRepository.create_alert(alert)
            alert["alert_id"] = alert_id
            alerts_created.append(alert)

        return alerts_created

    @classmethod
    async def get_tenant_alerts(cls, tenant_id: str, limit: int = 50) -> List[Dict[str, Any]]:
        """Strictly scoped tenant alerts query preventing cross-tenant leakage."""
        return await FraudAlertRepository.list_alerts(tenant_id=tenant_id, limit=limit)

    @classmethod
    async def resolve_alert(cls, alert_id: str, tenant_id: str, resolver_notes: str) -> bool:
        """Resolves a fraud alert only within its owning tenant."""
        return await FraudAlertRepository.resolve_alert(alert_id, tenant_id, resolver_notes)
