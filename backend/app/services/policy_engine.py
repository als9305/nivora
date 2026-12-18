"""
Nivora Dynamic Policy Engine.
Allows external applications and organizations to configure custom or standard
authentication policies with specific module requirements, threshold limits,
risk limits, and inconclusive-result workflows.
Every policy has immutable versioning recorded with every verification decision.
"""

import uuid
from typing import Dict, Any, Optional, List
from datetime import datetime, timezone
from app.utils.logging import logger
from app.database import mongodb
from app.services.risk_policy_engine import CentralizedRiskPolicyEngine

SYSTEM_POLICIES = {
    "pol_standard_login": {
        "policy_id": "pol_standard_login",
        "name": "Standard Login Policy",
        "description": "Baseline workforce and customer login requiring Face Identity and Live Liveness.",
        "version": "1.0.0",
        "is_system": True,
        "is_active": True,
        "required_modules": ["face_identity", "face_liveness"],
        "min_face_similarity": 0.50,
        "min_liveness_score": 0.50,
        "min_voice_similarity": 0.0,
        "max_deepfake_probability": 1.0,
        "max_risk_allowed": 45.0,
        "inconclusive_action": "DENY",
        "session_ttl_seconds": 300,
        "requires_transaction_binding": False,
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z"
    },
    "pol_banking_high_sec": {
        "policy_id": "pol_banking_high_sec",
        "name": "Banking High-Security Policy",
        "description": "Mandatory 5-gate defense for high-risk financial accounts, wire transfers, and core banking access.",
        "version": "1.0.0",
        "is_system": True,
        "is_active": True,
        "required_modules": [
            "face_identity",
            "face_liveness",
            "voice_identity",
            "audio_anti_spoofing",
            "deepfake_detection"
        ],
        "min_face_similarity": 0.65,
        "min_liveness_score": 0.50,
        "min_voice_similarity": 0.65,
        "max_deepfake_probability": 0.35,
        "max_risk_allowed": 25.0,
        "inconclusive_action": "STEP_UP",
        "session_ttl_seconds": 180,
        "requires_transaction_binding": False,
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z"
    },
    "pol_high_value_tx": {
        "policy_id": "pol_high_value_tx",
        "name": "High-Value Transaction Policy",
        "description": "Transaction-bound biometric policy for funds transfers, payments, and high-privilege authorizations.",
        "version": "1.0.0",
        "is_system": True,
        "is_active": True,
        "required_modules": [
            "face_identity",
            "face_liveness",
            "voice_identity",
            "deepfake_detection"
        ],
        "min_face_similarity": 0.65,
        "min_liveness_score": 0.50,
        "min_voice_similarity": 0.65,
        "max_deepfake_probability": 0.30,
        "max_risk_allowed": 20.0,
        "inconclusive_action": "REVIEW",
        "session_ttl_seconds": 180,
        "requires_transaction_binding": True,
        "step_up_amount_threshold": 10000.0,
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z"
    },
    "pol_enterprise_access": {
        "policy_id": "pol_enterprise_access",
        "name": "Enterprise Workforce Access Policy",
        "description": "Adaptive zero-trust single sign-on verification for privileged employee portals and administrative tools.",
        "version": "1.0.0",
        "is_system": True,
        "is_active": True,
        "required_modules": [
            "face_identity",
            "face_liveness",
            "deepfake_detection"
        ],
        "min_face_similarity": 0.55,
        "min_liveness_score": 0.50,
        "min_voice_similarity": 0.0,
        "max_deepfake_probability": 0.45,
        "max_risk_allowed": 35.0,
        "inconclusive_action": "STEP_UP",
        "session_ttl_seconds": 300,
        "requires_transaction_binding": False,
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z"
    }
}

# In-memory storage for custom organization policies
_custom_policies: Dict[str, Dict[str, Any]] = {}


class DynamicPolicyEngine:
    """Manages system and custom verification policies with semantic validation and versioning."""

    @classmethod
    def get_policy(cls, policy_id: str, tenant_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """Retrieves a policy by ID (system policies take priority, followed by custom policies)."""
        if policy_id in SYSTEM_POLICIES:
            return dict(SYSTEM_POLICIES[policy_id])
        if policy_id in _custom_policies:
            policy = _custom_policies[policy_id]
            if tenant_id is None or policy.get("organization_id") == tenant_id:
                return dict(policy)
            return None
        collection = mongodb.get_sync_collection("verification_policies")
        if collection is not None:
            try:
                doc = collection.find_one({"policy_id": policy_id})
                if doc:
                    doc.pop("_id", None)
                    if tenant_id is not None and doc.get("organization_id") != tenant_id:
                        return None
                    _custom_policies[policy_id] = dict(doc)
                    return dict(doc)
            except Exception as exc:
                logger.error("Could not load verification policy %s: %s", policy_id, exc)
        # Aliases
        if policy_id.upper() == "STANDARD" or policy_id.lower() == "standard_login":
            return dict(SYSTEM_POLICIES["pol_standard_login"])
        if policy_id.upper() == "STRICT" or policy_id.lower() == "banking_high_security":
            return dict(SYSTEM_POLICIES["pol_banking_high_sec"])
        if policy_id.lower() == "high_value_transaction":
            return dict(SYSTEM_POLICIES["pol_high_value_tx"])
        if policy_id.lower() == "enterprise_access":
            return dict(SYSTEM_POLICIES["pol_enterprise_access"])
        return None

    @classmethod
    def list_policies(cls, organization_id: Optional[str] = None) -> List[Dict[str, Any]]:
        """Lists all system policies and policies belonging to the specified organization."""
        results = [dict(p) for p in SYSTEM_POLICIES.values()]
        collection = mongodb.get_sync_collection("verification_policies")
        if collection is not None:
            try:
                query = {} if organization_id is None else {"organization_id": organization_id}
                for doc in collection.find(query):
                    doc.pop("_id", None)
                    policy_id = doc.get("policy_id")
                    if policy_id:
                        _custom_policies[policy_id] = dict(doc)
            except Exception as exc:
                logger.error("Could not list persisted verification policies: %s", exc)
        for p in _custom_policies.values():
            if not organization_id or p.get("organization_id") == organization_id:
                results.append(dict(p))
        return results

    @classmethod
    def create_policy(cls, data: Dict[str, Any], organization_id: Optional[str] = None) -> Dict[str, Any]:
        """Creates and validates a new custom verification policy."""
        thresholds = data.get("thresholds") if isinstance(data.get("thresholds"), dict) else {}
        name = data.get("name", "").strip()
        if not name:
            raise ValueError("Policy name cannot be empty.")

        req_modules = data.get("required_modules", ["face_identity", "face_liveness"])
        if not req_modules:
            raise ValueError("A policy must mandate at least one verification module.")
        if not isinstance(req_modules, list):
            raise ValueError("required_modules must be a list.")
        allowed_modules = {"face_identity", "face_liveness", "voice_identity", "audio_anti_spoofing", "deepfake_detection"}
        if any(module not in allowed_modules for module in req_modules):
            raise ValueError("Policy contains an unsupported verification module.")

        # Security Invariant: Face Identity and Face Liveness cannot be decoupled in standard flows
        if "face_identity" in req_modules and "face_liveness" not in req_modules:
            logger.warning("[POLICY WARNING] Adding mandatory face_liveness alongside face_identity.")
            req_modules.append("face_liveness")

        policy_id = f"pol_cst_{uuid.uuid4().hex[:12]}"
        now_iso = datetime.now(timezone.utc).isoformat()

        policy_doc = {
            "policy_id": policy_id,
            "name": name,
            "description": data.get("description", "Custom enterprise verification policy."),
            "version": "1.0.0",
            "organization_id": organization_id,
            "is_system": False,
            "is_active": True,
            "required_modules": req_modules,
            "min_face_similarity": float(thresholds.get("min_face_similarity", data.get("min_face_similarity", 0.60))),
            "min_liveness_score": float(thresholds.get("min_liveness_score", data.get("min_liveness_score", 0.50))),
            "min_voice_similarity": float(thresholds.get("min_voice_similarity", data.get("min_voice_similarity", 0.60))) if "voice_identity" in req_modules else 0.0,
            "max_deepfake_probability": float(thresholds.get("max_deepfake_probability", data.get("max_deepfake_probability", 0.40))),
            "max_risk_allowed": float(data.get("max_risk_allowed", 30.0)),
            "inconclusive_action": data.get("inconclusive_action", "STEP_UP"),
            "session_ttl_seconds": int(data.get("session_ttl_seconds", 300)),
            "requires_transaction_binding": bool(data.get("requires_transaction_binding", False)),
            "conditions": data.get("conditions") if isinstance(data.get("conditions"), dict) else {},
            "rules": data.get("rules") if isinstance(data.get("rules"), list) else [],
            "expires_at": data.get("expires_at"),
            "step_up_on_new_device": bool(data.get("step_up_on_new_device", False)),
            "metadata": data.get("metadata") if isinstance(data.get("metadata"), dict) else {},
            "created_at": now_iso,
            "updated_at": now_iso
        }

        policy_error = CentralizedRiskPolicyEngine.validate_policy(policy_doc)
        if policy_error:
            raise ValueError(f"Invalid policy: {policy_error}")

        _custom_policies[policy_id] = policy_doc
        collection = mongodb.get_sync_collection("verification_policies")
        if collection is not None:
            try:
                record = dict(policy_doc)
                record["_id"] = policy_id
                collection.replace_one({"policy_id": policy_id}, record, upsert=True)
            except Exception as exc:
                logger.error("Could not persist custom verification policy: %s", exc)
        logger.info(f"Registered custom verification policy '{name}' (ID: {policy_id})")
        return policy_doc

    @classmethod
    def update_policy(cls, policy_id: str, updates: Dict[str, Any], tenant_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """Updates a custom policy and bumps its version (e.g. 1.0.0 -> 1.1.0)."""
        if policy_id in SYSTEM_POLICIES:
            raise ValueError("System policies are immutable and cannot be modified.")
        if policy_id not in _custom_policies:
            return None
        if tenant_id is not None and _custom_policies[policy_id].get("organization_id") != tenant_id:
            return None

        pol = _custom_policies[policy_id]
        parts = pol.get("version", "1.0.0").split(".")
        minor = int(parts[1]) + 1 if len(parts) >= 2 else 1
        new_version = f"{parts[0]}.{minor}.0"

        for k in ["name", "description", "required_modules", "min_face_similarity",
                  "min_liveness_score", "min_voice_similarity", "max_deepfake_probability",
                  "max_risk_allowed", "inconclusive_action", "session_ttl_seconds",
                  "requires_transaction_binding", "is_active", "conditions", "rules",
                  "expires_at", "step_up_on_new_device", "metadata"]:
            if k in updates:
                pol[k] = updates[k]

        req_modules = pol.get("required_modules")
        if "face_identity" in req_modules and "face_liveness" not in req_modules:
            raise ValueError("Face identity requires face liveness as a mandatory control.")
        pol["version"] = new_version
        pol["updated_at"] = datetime.now(timezone.utc).isoformat()
        policy_error = CentralizedRiskPolicyEngine.validate_policy(pol)
        if policy_error:
            raise ValueError(f"Invalid policy: {policy_error}")
        _custom_policies[policy_id] = pol
        collection = mongodb.get_sync_collection("verification_policies")
        if collection is not None:
            try:
                record = dict(pol)
                record["_id"] = policy_id
                collection.replace_one({"policy_id": policy_id}, record, upsert=True)
            except Exception as exc:
                logger.error("Could not persist verification policy update: %s", exc)
        logger.info(f"Updated policy {policy_id} to version {new_version}")
        return pol
