import os
import sys
import hmac
import hashlib
import threading
import uuid
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any
from pymongo import ReturnDocument
from app.database import mongodb
from app.config import settings
from app.utils.logging import logger

# Add project root to sys.path for security module
root_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
if root_dir not in sys.path:
    sys.path.insert(0, root_dir)

from security.biometric_crypto import encrypt_template, decrypt_template

# In-memory stores fallback
_in_memory_users: Dict[str, Dict[str, Any]] = {}
_in_memory_logs: List[Dict[str, Any]] = []
_in_memory_face_templates: Dict[str, Dict[str, Any]] = {}
_in_memory_risk_evaluations: Dict[str, Dict[str, Any]] = {}


class UserRepository:
    @staticmethod
    async def create_user(user_data: Dict[str, Any]) -> str:
        requires_persistent_storage = (
            settings.ENV.strip().lower() in {"production", "prod"}
            or not settings.USE_IN_MEMORY_DB_FALLBACK
        )
        user_id = str(uuid.uuid4())
        user_data["user_id"] = user_id
        user_data["created_at"] = datetime.now(timezone.utc).isoformat()

        if mongodb.is_mongodb_connected and mongodb.db is not None:
            try:
                await mongodb.db.users.insert_one(user_data)
                return user_id
            except Exception as e:
                if requires_persistent_storage:
                    raise RuntimeError("Could not persist user account.") from e
                logger.error(f"Failed to insert user to MongoDB: {e}. Falling back to in-memory.")
        elif requires_persistent_storage:
            raise RuntimeError("Persistent user storage is unavailable.")

        _in_memory_users[user_data["email"].lower()] = dict(user_data)
        _in_memory_users[user_id] = dict(user_data)
        return user_id

    @staticmethod
    async def get_by_email(email: str) -> Optional[Dict[str, Any]]:
        email = email.strip().casefold()
        requires_persistent_storage = (
            settings.ENV.strip().lower() in {"production", "prod"}
            or not settings.USE_IN_MEMORY_DB_FALLBACK
        )
        if mongodb.is_mongodb_connected and mongodb.db is not None:
            try:
                user = await mongodb.db.users.find_one({"email": email})
                if user:
                    user["_id"] = str(user["_id"])
                    return user
            except Exception as e:
                if requires_persistent_storage:
                    raise RuntimeError("Could not read user account.") from e
                logger.error(f"Failed to query MongoDB by email: {e}")
        elif requires_persistent_storage:
            raise RuntimeError("Persistent user storage is unavailable.")

        return None if requires_persistent_storage else _in_memory_users.get(email)

    @staticmethod
    async def get_by_id(user_id: str) -> Optional[Dict[str, Any]]:
        requires_persistent_storage = (
            settings.ENV.strip().lower() in {"production", "prod"}
            or not settings.USE_IN_MEMORY_DB_FALLBACK
        )
        if mongodb.is_mongodb_connected and mongodb.db is not None:
            try:
                user = await mongodb.db.users.find_one({"user_id": user_id})
                if user:
                    user["_id"] = str(user["_id"])
                    return user
            except Exception as e:
                if requires_persistent_storage:
                    raise RuntimeError("Could not read user account.") from e
                logger.error(f"Failed to query MongoDB by user_id: {e}")
        elif requires_persistent_storage:
            raise RuntimeError("Persistent user storage is unavailable.")

        return None if requires_persistent_storage else _in_memory_users.get(user_id)

    @staticmethod
    async def update_user(user_id: str, update_fields: Dict[str, Any]) -> bool:
        update_fields["updated_at"] = datetime.now(timezone.utc).isoformat()
        requires_persistent_storage = (
            settings.ENV.strip().lower() in {"production", "prod"}
            or not settings.USE_IN_MEMORY_DB_FALLBACK
        )
        if mongodb.is_mongodb_connected and mongodb.db is not None:
            try:
                result = await mongodb.db.users.update_one(
                    {"user_id": user_id},
                    {"$set": update_fields}
                )
                if result.matched_count != 1:
                    return False
            except Exception as e:
                if requires_persistent_storage:
                    raise RuntimeError("Could not update user account.") from e
                logger.error(f"Failed to update user in MongoDB: {e}")
                return False
        elif requires_persistent_storage:
            raise RuntimeError("Persistent user storage is unavailable.")
        if not requires_persistent_storage and user_id in _in_memory_users:
            _in_memory_users[user_id].update(update_fields)
            email = _in_memory_users[user_id].get("email")
            if email and email.lower() in _in_memory_users:
                _in_memory_users[email.lower()].update(update_fields)
        return True


class FaceTemplateRepository:
    """
    Repository for user face identity templates.
    Enforces AES-256-GCM AEAD encrypted storage (zero plaintext embedding storage).
    """
    @staticmethod
    async def save_template(user_id: str, template_data: Dict[str, Any]) -> str:
        template_id = str(uuid.uuid4())
        record_copy = dict(template_data)
        record_copy.pop("_id", None)

        # Extract plaintext embedding if present and perform AEAD encryption
        raw_embedding = record_copy.pop("embedding", None)
        if raw_embedding is not None:
            encrypted_payload = encrypt_template(raw_embedding)
            record_copy.update(encrypted_payload)

        record_copy["template_id"] = template_id
        record_copy["user_id"] = user_id
        record_copy["updated_at"] = datetime.now(timezone.utc).isoformat()
        if "created_at" not in record_copy:
            record_copy["created_at"] = record_copy["updated_at"]

        # Ensure plaintext embedding key is completely removed
        record_copy.pop("embedding", None)

        if mongodb.is_mongodb_connected and mongodb.db is not None:
            mongo_doc = dict(record_copy)
            res = await mongodb.db.face_templates.update_one(
                {"user_id": user_id},
                {"$set": mongo_doc},
                upsert=True
            )
            if not getattr(res, "acknowledged", True):
                raise RuntimeError("MongoDB did not acknowledge face template persistence.")

        _in_memory_face_templates[user_id] = dict(record_copy)
        return template_id

    @staticmethod
    async def restore_template(user_id: str, previous_doc: Optional[Dict[str, Any]]) -> bool:
        """Restores a previously persisted encrypted template snapshot on rollback."""
        if not previous_doc:
            return False
        restore_doc = dict(previous_doc)
        restore_doc.pop("_id", None)
        restore_doc.pop("embedding", None)
        restore_doc["user_id"] = user_id

        if mongodb.is_mongodb_connected and mongodb.db is not None:
            await mongodb.db.face_templates.replace_one(
                {"user_id": user_id},
                restore_doc,
                upsert=True
            )
        _in_memory_face_templates[user_id] = dict(restore_doc)
        return True

    @staticmethod
    async def get_template_by_user_id(user_id: str) -> Optional[Dict[str, Any]]:
        if mongodb.is_mongodb_connected and mongodb.db is not None:
            try:
                doc = await mongodb.db.face_templates.find_one({"user_id": user_id})
                if doc:
                    doc["_id"] = str(doc["_id"])
                    return doc
            except Exception as e:
                logger.error(f"Failed to query face template by user_id: {e}")

        return _in_memory_face_templates.get(user_id)

    @staticmethod
    async def delete_template(user_id: str) -> bool:
        deleted = False
        if mongodb.is_mongodb_connected and mongodb.db is not None:
            try:
                res = await mongodb.db.face_templates.delete_one({"user_id": user_id})
            except Exception:
                raise RuntimeError("Could not delete the persisted face template.") from None
            if not getattr(res, "acknowledged", True):
                raise RuntimeError("MongoDB did not acknowledge face template deletion.")
            deleted = res.deleted_count > 0

        if user_id in _in_memory_face_templates:
            del _in_memory_face_templates[user_id]
            deleted = True

        return deleted


_in_memory_voice_templates: Dict[str, Dict[str, Any]] = {}


class VoiceTemplateRepository:
    """
    Repository for user voice identity templates.
    Enforces AES-256-GCM AEAD encrypted storage (zero plaintext embedding storage).
    """
    @staticmethod
    async def save_template(user_id: str, template_data: Dict[str, Any]) -> str:
        template_id = str(uuid.uuid4())
        record_copy = dict(template_data)
        record_copy.pop("_id", None)

        # Extract plaintext embedding if present and perform AEAD encryption
        raw_embedding = record_copy.pop("embedding", None)
        if raw_embedding is not None:
            encrypted_payload = encrypt_template(raw_embedding)
            record_copy.update(encrypted_payload)

        record_copy["template_id"] = template_id
        record_copy["user_id"] = user_id
        record_copy["updated_at"] = datetime.now(timezone.utc).isoformat()
        if "created_at" not in record_copy:
            record_copy["created_at"] = record_copy["updated_at"]

        # Ensure plaintext embedding key is completely removed
        record_copy.pop("embedding", None)

        if mongodb.is_mongodb_connected and mongodb.db is not None:
            mongo_doc = dict(record_copy)
            res = await mongodb.db.voice_templates.update_one(
                {"user_id": user_id},
                {"$set": mongo_doc},
                upsert=True
            )
            if not getattr(res, "acknowledged", True):
                raise RuntimeError("MongoDB did not acknowledge voice template persistence.")

        _in_memory_voice_templates[user_id] = dict(record_copy)
        return template_id

    @staticmethod
    async def restore_template(user_id: str, previous_doc: Optional[Dict[str, Any]]) -> bool:
        """Restores a previously persisted encrypted template snapshot on rollback."""
        if not previous_doc:
            return False
        restore_doc = dict(previous_doc)
        restore_doc.pop("_id", None)
        restore_doc.pop("embedding", None)
        restore_doc["user_id"] = user_id

        if mongodb.is_mongodb_connected and mongodb.db is not None:
            await mongodb.db.voice_templates.replace_one(
                {"user_id": user_id},
                restore_doc,
                upsert=True
            )
        _in_memory_voice_templates[user_id] = dict(restore_doc)
        return True

    @staticmethod
    async def get_template_by_user_id(user_id: str) -> Optional[Dict[str, Any]]:
        if mongodb.is_mongodb_connected and mongodb.db is not None:
            try:
                doc = await mongodb.db.voice_templates.find_one({"user_id": user_id})
                if doc:
                    doc["_id"] = str(doc["_id"])
                    return doc
            except Exception as e:
                logger.error(f"Failed to query voice template by user_id: {e}")

        return _in_memory_voice_templates.get(user_id)

    @staticmethod
    async def delete_template(user_id: str) -> bool:
        deleted = False
        if mongodb.is_mongodb_connected and mongodb.db is not None:
            try:
                res = await mongodb.db.voice_templates.delete_one({"user_id": user_id})
            except Exception:
                raise RuntimeError("Could not delete the persisted voice template.") from None
            if not getattr(res, "acknowledged", True):
                raise RuntimeError("MongoDB did not acknowledge voice template deletion.")
            deleted = res.deleted_count > 0

        if user_id in _in_memory_voice_templates:
            del _in_memory_voice_templates[user_id]
            deleted = True

        return deleted


class AuthLogRepository:
    @staticmethod
    async def log_attempt(log_data: Dict[str, Any]) -> str:
        log_id = str(uuid.uuid4())
        log_data["id"] = log_id
        if "timestamp" not in log_data:
            log_data["timestamp"] = datetime.now(timezone.utc).isoformat()

        if mongodb.is_mongodb_connected and mongodb.db is not None:
            try:
                await mongodb.db.auth_logs.insert_one(log_data)
                return log_id
            except Exception as e:
                logger.error(f"Failed to log auth attempt to MongoDB: {e}")

        _in_memory_logs.append(dict(log_data))
        return log_id

    @staticmethod
    async def get_all_logs(
        limit: int = 100,
        decision_filter: Optional[str] = None,
        user_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        if mongodb.is_mongodb_connected and mongodb.db is not None:
            try:
                query = {}
                if user_id is not None:
                    query["user_id"] = user_id
                if decision_filter and decision_filter.upper() != "ALL":
                    query["decision"] = decision_filter.upper()

                cursor = mongodb.db.auth_logs.find(query).sort("timestamp", -1).limit(limit)
                logs = []
                async for doc in cursor:
                    doc["_id"] = str(doc["_id"])
                    logs.append(doc)
                return logs
            except Exception as e:
                logger.error(f"Failed to fetch auth logs from MongoDB: {e}")

        # Fallback in-memory
        logs = list(reversed(_in_memory_logs))
        if user_id is not None:
            logs = [l for l in logs if l.get("user_id") == user_id]
        if decision_filter and decision_filter.upper() != "ALL":
            filter_val = decision_filter.upper()
            logs = [l for l in logs if l.get("decision") == filter_val or l.get("attack_type") == filter_val]
        return logs[:limit]

    @staticmethod
    async def get_log_by_id(log_id: str, user_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
        if mongodb.is_mongodb_connected and mongodb.db is not None:
            try:
                query = {"id": log_id}
                if user_id is not None:
                    query["user_id"] = user_id
                doc = await mongodb.db.auth_logs.find_one(query)
                if doc:
                    doc["_id"] = str(doc["_id"])
                    return doc
            except Exception as e:
                logger.error(f"Failed to fetch log by ID from MongoDB: {e}")

        for l in _in_memory_logs:
            if l.get("id") == log_id and (user_id is None or l.get("user_id") == user_id):
                return l
        return None

    @staticmethod
    async def get_dashboard_stats(user_id: Optional[str] = None) -> Dict[str, Any]:
        logs = await AuthLogRepository.get_all_logs(limit=500, user_id=user_id)
        total = len(logs)
        allowed = sum(1 for l in logs if l.get("decision") == "ALLOW")
        blocked = sum(1 for l in logs if l.get("decision") == "BLOCK")
        step_up = sum(1 for l in logs if l.get("decision") == "STEP-UP")
        deepfake_attacks = sum(1 for l in logs if l.get("deepfake_probability", 0) > 0.5 or l.get("attack_type") == "DEEPFAKE_ATTACK")

        avg_risk = round(sum(l.get("risk_score", 0) for l in logs) / max(1, total), 1)

        return {
            "total_attempts": total,
            "allowed_count": allowed,
            "blocked_count": blocked,
            "step_up_count": step_up,
            "deepfake_attacks_count": deepfake_attacks,
            "average_risk_score": avg_risk
        }

    # Method aliases for platform security services
    create_log = log_attempt
    get_recent_logs = get_all_logs


class PolicyRepository:
    """Tenant-scoped persistence for versioned verification policies."""

    _lock = threading.RLock()
    _memory: Dict[str, Dict[str, Any]] = {}

    @staticmethod
    async def save_policy(policy: Dict[str, Any]) -> str:
        policy_id = policy["policy_id"]
        with PolicyRepository._lock:
            PolicyRepository._memory[policy_id] = dict(policy)
        if mongodb.is_mongodb_connected and mongodb.db is not None:
            try:
                record = dict(policy)
                await mongodb.db.verification_policies.update_one(
                    {"policy_id": policy_id, "version": policy.get("version")},
                    {"$set": record},
                    upsert=True,
                )
            except Exception as exc:
                logger.error("Failed to persist verification policy: %s", exc)
        return policy_id

    @staticmethod
    async def get_policy(policy_id: str, tenant_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
        if mongodb.is_mongodb_connected and mongodb.db is not None:
            try:
                query: Dict[str, Any] = {"policy_id": policy_id}
                if tenant_id is not None:
                    query["organization_id"] = tenant_id
                doc = await mongodb.db.verification_policies.find_one(query)
                if doc:
                    doc["_id"] = str(doc["_id"])
                    return doc
            except Exception as exc:
                logger.error("Failed to retrieve verification policy: %s", exc)
        with PolicyRepository._lock:
            policy = PolicyRepository._memory.get(policy_id)
            if policy and (tenant_id is None or policy.get("organization_id") == tenant_id):
                return dict(policy)
        return None

    @staticmethod
    async def update_policy(
        policy_id: str,
        tenant_id: str,
        expected_version: str,
        updates: Dict[str, Any],
    ) -> Optional[Dict[str, Any]]:
        if mongodb.is_mongodb_connected and mongodb.db is not None:
            try:
                result = await mongodb.db.verification_policies.find_one_and_update(
                    {
                        "policy_id": policy_id,
                        "organization_id": tenant_id,
                        "version": expected_version,
                        "is_system": False,
                    },
                    {"$set": updates},
                    return_document=ReturnDocument.AFTER,
                )
                if result:
                    result["_id"] = str(result["_id"])
                    with PolicyRepository._lock:
                        PolicyRepository._memory[policy_id] = dict(result)
                    return result
                return None
            except Exception as exc:
                raise RuntimeError("Atomic policy update failed.") from exc
        with PolicyRepository._lock:
            policy = PolicyRepository._memory.get(policy_id)
            if (
                not policy
                or policy.get("organization_id") != tenant_id
                or policy.get("version") != expected_version
                or policy.get("is_system")
            ):
                return None
            policy.update(updates)
            return dict(policy)


class RiskEvaluationRepository:
    """Persists normalized, explainable risk evaluations without raw evidence."""

    _lock = threading.RLock()

    @staticmethod
    async def save_evaluation(record: Dict[str, Any]) -> str:
        evaluation_id = record.get("evaluation_id") or f"risk_eval_{uuid.uuid4().hex[:16]}"
        record["evaluation_id"] = evaluation_id
        if "created_at" not in record:
            record["created_at"] = datetime.now(timezone.utc).isoformat()

        with RiskEvaluationRepository._lock:
            _in_memory_risk_evaluations[evaluation_id] = dict(record)

        if mongodb.is_mongodb_connected and mongodb.db is not None:
            try:
                await mongodb.db.risk_evaluations.insert_one(dict(record))
            except Exception as exc:
                logger.error("Failed to persist risk evaluation: %s", exc)
        return evaluation_id

    @staticmethod
    async def get_evaluation(evaluation_id: str, tenant_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
        if mongodb.is_mongodb_connected and mongodb.db is not None:
            try:
                query: Dict[str, Any] = {"evaluation_id": evaluation_id}
                if tenant_id is not None:
                    query["tenant_id"] = tenant_id
                doc = await mongodb.db.risk_evaluations.find_one(query)
                if doc:
                    doc["_id"] = str(doc["_id"])
                    return doc
            except Exception as exc:
                logger.error("Failed to retrieve risk evaluation: %s", exc)

        with RiskEvaluationRepository._lock:
            record = _in_memory_risk_evaluations.get(evaluation_id)
            if record and (tenant_id is None or record.get("tenant_id") == tenant_id):
                return dict(record)
        return None

    @staticmethod
    async def list_evaluations(
        tenant_id: Optional[str] = None,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        limit = max(1, min(limit, 200))
        if mongodb.is_mongodb_connected and mongodb.db is not None:
            try:
                query = {"tenant_id": tenant_id} if tenant_id is not None else {}
                cursor = mongodb.db.risk_evaluations.find(query).sort("created_at", -1).limit(limit)
                records = []
                async for doc in cursor:
                    doc["_id"] = str(doc["_id"])
                    records.append(doc)
                return records
            except Exception as exc:
                logger.error("Failed to list risk evaluations: %s", exc)

        with RiskEvaluationRepository._lock:
            records = list(_in_memory_risk_evaluations.values())
        records = [
            record for record in records
            if tenant_id is None or record.get("tenant_id") == tenant_id
        ]
        records.sort(key=lambda item: item.get("created_at", ""), reverse=True)
        return records[:limit]


_in_memory_integration_apps: Dict[str, Dict[str, Any]] = {}
_in_memory_integration_txs: Dict[str, Dict[str, Any]] = {}


class IntegrationAppRepository:
    """Repository for registered external client applications."""
    @staticmethod
    async def create_app(app_data: Dict[str, Any]) -> str:
        app_id = app_data.get("app_id") or f"app_{uuid.uuid4().hex[:12]}"
        app_data["app_id"] = app_id
        app_data["created_at"] = datetime.now(timezone.utc).isoformat()

        _in_memory_integration_apps[app_id] = dict(app_data)
        if app_data.get("client_id"):
            _in_memory_integration_apps[app_data["client_id"]] = dict(app_data)

        if mongodb.is_mongodb_connected and mongodb.db is not None:
            try:
                await mongodb.db.integration_apps.insert_one(dict(app_data))
            except Exception as e:
                logger.error(f"Failed to insert integration app to MongoDB: {e}")

        return app_id

    @staticmethod
    async def get_by_client_id(client_id: str) -> Optional[Dict[str, Any]]:
        if mongodb.is_mongodb_connected and mongodb.db is not None:
            try:
                doc = await mongodb.db.integration_apps.find_one({"client_id": client_id})
                if doc:
                    doc["_id"] = str(doc["_id"])
                    return doc
            except Exception as e:
                logger.error(f"Failed to query integration app by client_id: {e}")

        return _in_memory_integration_apps.get(client_id)

    @staticmethod
    async def get_by_app_id(app_id: str) -> Optional[Dict[str, Any]]:
        if mongodb.is_mongodb_connected and mongodb.db is not None:
            try:
                doc = await mongodb.db.integration_apps.find_one({"app_id": app_id})
                if doc:
                    doc["_id"] = str(doc["_id"])
                    return doc
            except Exception as e:
                logger.error(f"Failed to query integration app by app_id: {e}")

        for k, v in _in_memory_integration_apps.items():
            if v.get("app_id") == app_id:
                return v
        return None

    @staticmethod
    async def update_app(app_id: str, updates: Dict[str, Any]) -> bool:
        updates["updated_at"] = datetime.now(timezone.utc).isoformat()
        if mongodb.is_mongodb_connected and mongodb.db is not None:
            try:
                res = await mongodb.db.integration_apps.update_one(
                    {"app_id": app_id},
                    {"$set": updates}
                )
            except Exception as e:
                logger.error(f"Failed to update integration app in MongoDB: {e}")

        for k, v in _in_memory_integration_apps.items():
            if v.get("app_id") == app_id:
                v.update(updates)
        return True

    @staticmethod
    async def rotate_secret(app_id: str, new_secret_hash: str) -> bool:
        return await IntegrationAppRepository.update_app(app_id, {"client_secret_hash": new_secret_hash})

    @staticmethod
    async def list_apps(user_id: Optional[str] = None) -> List[Dict[str, Any]]:
        if mongodb.is_mongodb_connected and mongodb.db is not None:
            try:
                query = {"user_id": user_id} if user_id else {}
                cursor = mongodb.db.integration_apps.find(query).sort("created_at", -1)
                apps = []
                async for doc in cursor:
                    doc["_id"] = str(doc["_id"])
                    # Never return client_secret_hash in listings
                    doc.pop("client_secret_hash", None)
                    apps.append(doc)
                return apps
            except Exception as e:
                logger.error(f"Failed to list integration apps from MongoDB: {e}")

        apps = []
        seen = set()
        for k, v in _in_memory_integration_apps.items():
            aid = v.get("app_id")
            if aid and aid not in seen:
                seen.add(aid)
                if not user_id or v.get("user_id") == user_id:
                    copy_app = dict(v)
                    copy_app.pop("client_secret_hash", None)
                    apps.append(copy_app)
        return apps

    @staticmethod
    async def delete_app(app_id: str) -> bool:
        deleted = False
        if mongodb.is_mongodb_connected and mongodb.db is not None:
            try:
                res = await mongodb.db.integration_apps.delete_one({"app_id": app_id})
                if res.deleted_count > 0:
                    deleted = True
            except Exception as e:
                logger.error(f"Failed to delete integration app from MongoDB: {e}")

        to_del = [k for k, v in _in_memory_integration_apps.items() if v.get("app_id") == app_id]
        for k in to_del:
            del _in_memory_integration_apps[k]
            deleted = True
        return deleted


class IntegrationTransactionRepository:
    """Repository for external application authentication transactions."""
    _completion_locks = threading.RLock()

    @classmethod
    async def claim_completion(cls, session_id: str) -> Optional[Dict[str, Any]]:
        """Atomically moves a pending transaction to in-progress finalization."""
        if mongodb.is_mongodb_connected and mongodb.db is not None:
            try:
                doc = await mongodb.db.integration_transactions.find_one_and_update(
                    {"session_id": session_id, "status": "PENDING"},
                    {"$set": {"status": "FINALIZING", "updated_at": datetime.now(timezone.utc).isoformat()}},
                    return_document=ReturnDocument.AFTER,
                )
                if doc:
                    doc["_id"] = str(doc["_id"])
                    return doc
                return None
            except Exception as exc:
                raise RuntimeError("Could not atomically reserve verification transaction.") from exc
        with cls._completion_locks:
            tx = next(
                (value for value in _in_memory_integration_txs.values()
                 if value.get("session_id") == session_id),
                None,
            )
            if not tx or tx.get("status") != "PENDING":
                return None
            tx["status"] = "FINALIZING"
            tx["updated_at"] = datetime.now(timezone.utc).isoformat()
            return dict(tx)
    @staticmethod
    async def save_transaction(tx_data: Dict[str, Any]) -> str:
        req_id = tx_data["request_id"]
        tx_data["updated_at"] = datetime.now(timezone.utc).isoformat()
        _in_memory_integration_txs[req_id] = dict(tx_data)

        if mongodb.is_mongodb_connected and mongodb.db is not None:
            try:
                await mongodb.db.integration_transactions.update_one(
                    {"request_id": req_id},
                    {"$set": dict(tx_data)},
                    upsert=True
                )
            except Exception as e:
                logger.error(f"Failed to save integration transaction to MongoDB: {e}")

        return req_id

    @staticmethod
    async def get_by_request_id(req_id: str) -> Optional[Dict[str, Any]]:
        if mongodb.is_mongodb_connected and mongodb.db is not None:
            try:
                doc = await mongodb.db.integration_transactions.find_one({"request_id": req_id})
                if doc:
                    doc["_id"] = str(doc["_id"])
                    return doc
            except Exception as e:
                logger.error(f"Failed to query integration transaction: {e}")

        return _in_memory_integration_txs.get(req_id)

    @staticmethod
    async def get_by_session_id(session_id: str) -> Optional[Dict[str, Any]]:
        if mongodb.is_mongodb_connected and mongodb.db is not None:
            try:
                doc = await mongodb.db.integration_transactions.find_one({"session_id": session_id})
                if doc:
                    doc["_id"] = str(doc["_id"])
                    return doc
            except Exception as e:
                logger.error(f"Failed to query integration transaction by session_id: {e}")

        for tx in _in_memory_integration_txs.values():
            if tx.get("session_id") == session_id:
                return tx
        return None

    @staticmethod
    async def list_transactions(client_id: Optional[str] = None, limit: int = 50) -> List[Dict[str, Any]]:
        if mongodb.is_mongodb_connected and mongodb.db is not None:
            try:
                query = {"client_id": client_id} if client_id else {}
                cursor = mongodb.db.integration_transactions.find(query).sort("created_at", -1).limit(limit)
                txs = []
                async for doc in cursor:
                    doc["_id"] = str(doc["_id"])
                    txs.append(doc)
                return txs
            except Exception as e:
                logger.error(f"Failed to list transactions from MongoDB: {e}")

        txs = list(reversed(list(_in_memory_integration_txs.values())))
        if client_id:
            txs = [t for t in txs if t.get("client_id") == client_id]
        return txs[:limit]


_in_memory_verification_results: Dict[str, Dict[str, Any]] = {}
_in_memory_webhook_deliveries: List[Dict[str, Any]] = []
_in_memory_api_usage: List[Dict[str, Any]] = []


class VerificationResultRepository:
    """Stores and retrieves signed, immutable verification decision records."""
    @staticmethod
    async def save_result(result_doc: Dict[str, Any]) -> str:
        verif_id = result_doc.get("verification_id") or f"verif_{uuid.uuid4().hex[:16]}"
        result_doc["verification_id"] = verif_id
        if "created_at" not in result_doc:
            result_doc["created_at"] = datetime.now(timezone.utc).isoformat()
        _in_memory_verification_results[verif_id] = dict(result_doc)
        if result_doc.get("request_id"):
            _in_memory_verification_results[result_doc["request_id"]] = dict(result_doc)
        if result_doc.get("session_id"):
            _in_memory_verification_results[result_doc["session_id"]] = dict(result_doc)

        if mongodb.is_mongodb_connected and mongodb.db is not None:
            try:
                await mongodb.db.verification_results.update_one(
                    {"verification_id": verif_id},
                    {"$set": dict(result_doc)},
                    upsert=True
                )
            except Exception as e:
                logger.error(f"Failed to save verification result to MongoDB: {e}")

        return verif_id

    @staticmethod
    async def get_by_verification_id(verification_id: str) -> Optional[Dict[str, Any]]:
        if mongodb.is_mongodb_connected and mongodb.db is not None:
            try:
                doc = await mongodb.db.verification_results.find_one({
                    "$or": [
                        {"verification_id": verification_id},
                        {"session_id": verification_id},
                        {"request_id": verification_id}
                    ]
                })
                if doc:
                    doc["_id"] = str(doc["_id"])
                    return doc
            except Exception as e:
                logger.error(f"Failed to query verification result: {e}")

        return _in_memory_verification_results.get(verification_id)


class WebhookDeliveryRepository:
    """Audit log of all dispatched external application webhooks."""
    @staticmethod
    async def log_delivery(delivery_doc: Dict[str, Any]) -> str:
        deliv_id = f"evt_{uuid.uuid4().hex[:16]}"
        delivery_doc["delivery_id"] = deliv_id
        if "timestamp" not in delivery_doc:
            delivery_doc["timestamp"] = datetime.now(timezone.utc).isoformat()
        _in_memory_webhook_deliveries.append(dict(delivery_doc))

        if mongodb.is_mongodb_connected and mongodb.db is not None:
            try:
                await mongodb.db.webhook_deliveries.insert_one(dict(delivery_doc))
            except Exception as e:
                logger.error(f"Failed to log webhook delivery to MongoDB: {e}")

        return deliv_id

    @staticmethod
    async def list_deliveries(app_id: Optional[str] = None, limit: int = 50) -> List[Dict[str, Any]]:
        if mongodb.is_mongodb_connected and mongodb.db is not None:
            try:
                query = {"app_id": app_id} if app_id else {}
                cursor = mongodb.db.webhook_deliveries.find(query).sort("timestamp", -1).limit(limit)
                docs = []
                async for d in cursor:
                    d["_id"] = str(d["_id"])
                    docs.append(d)
                return docs
            except Exception as e:
                logger.error(f"Failed to list webhook deliveries from MongoDB: {e}")

        deliveries = list(reversed(_in_memory_webhook_deliveries))
        if app_id:
            deliveries = [d for d in deliveries if d.get("app_id") == app_id]
        return deliveries[:limit]


class ApiUsageRepository:
    """Records real API requests, status codes, and latency metrics."""
    @staticmethod
    async def record_request(data: Dict[str, Any]) -> None:
        data["timestamp"] = datetime.now(timezone.utc).isoformat()
        _in_memory_api_usage.append(dict(data))
        if len(_in_memory_api_usage) > 1000:
            _in_memory_api_usage.pop(0)

        if mongodb.is_mongodb_connected and mongodb.db is not None:
            try:
                await mongodb.db.api_usage.insert_one(dict(data))
            except Exception:
                pass

    @staticmethod
    async def get_usage_metrics(client_id: Optional[str] = None) -> Dict[str, Any]:
        records = _in_memory_api_usage
        if client_id:
            records = [r for r in records if r.get("client_id") == client_id]

        total_reqs = len(records)
        status_200 = sum(1 for r in records if 200 <= r.get("status_code", 200) < 300)
        status_4xx = sum(1 for r in records if 400 <= r.get("status_code", 200) < 500)
        status_5xx = sum(1 for r in records if r.get("status_code", 200) >= 500)
        avg_latency = round(sum(r.get("latency_ms", 10.0) for r in records) / max(1, total_reqs), 2)

        return {
            "total_requests": total_reqs,
            "status_2xx": status_200,
            "status_4xx": status_4xx,
            "status_5xx": status_5xx,
            "avg_latency_ms": avg_latency
        }


# ─────────────────────────────────────────────────────────────────────────────
# In-Memory Stores for Expanded Real-World Capabilities
# ─────────────────────────────────────────────────────────────────────────────
_in_memory_tx_bindings: Dict[str, Dict[str, Any]] = {}
_in_memory_consumed_assertions: Dict[str, Dict[str, Any]] = {}
_in_memory_devices: Dict[str, Dict[str, Any]] = {}
_in_memory_recovery_requests: Dict[str, Dict[str, Any]] = {}
_in_memory_fraud_alerts: List[Dict[str, Any]] = []
_in_memory_fraud_rules: Dict[str, Dict[str, Any]] = {}
_in_memory_consents: Dict[str, Dict[str, Any]] = {}
_in_memory_documents: Dict[str, Dict[str, Any]] = {}


class TransactionBindingRepository:
    """Stores and tracks cryptographic transaction bindings to prevent approval reuse or tampering."""

    @staticmethod
    async def save_binding(binding: Dict[str, Any]) -> str:
        binding_id = binding.get("binding_id") or f"txb_{uuid.uuid4().hex[:12]}"
        binding["binding_id"] = binding_id
        if "created_at" not in binding:
            binding["created_at"] = datetime.now(timezone.utc).isoformat()
        binding["is_consumed"] = False

        _in_memory_tx_bindings[binding_id] = dict(binding)
        if binding.get("session_id"):
            _in_memory_tx_bindings[binding["session_id"]] = dict(binding)
        if binding.get("transaction_reference"):
            _in_memory_tx_bindings[binding["transaction_reference"]] = dict(binding)

        if mongodb.is_mongodb_connected and mongodb.db is not None:
            try:
                await mongodb.db.transaction_bindings.update_one(
                    {"binding_id": binding_id},
                    {"$set": dict(binding)},
                    upsert=True
                )
            except Exception as e:
                logger.error(f"MongoDB save_binding error: {e}")
        return binding_id

    @staticmethod
    async def get_by_session_or_ref(identifier: str) -> Optional[Dict[str, Any]]:
        if mongodb.is_mongodb_connected and mongodb.db is not None:
            try:
                doc = await mongodb.db.transaction_bindings.find_one({
                    "$or": [
                        {"binding_id": identifier},
                        {"session_id": identifier},
                        {"transaction_reference": identifier}
                    ]
                })
                if doc:
                    doc["_id"] = str(doc["_id"])
                    return doc
            except Exception as e:
                logger.error(f"MongoDB get_binding error: {e}")
        return _in_memory_tx_bindings.get(identifier)

    @staticmethod
    async def mark_consumed(binding_id: str, assertion_jti: str, consumption_meta: Optional[Dict[str, Any]] = None) -> bool:
        """Atomically marks a transaction approval assertion as consumed to prevent replay attacks."""
        now_iso = datetime.now(timezone.utc).isoformat()
        consumed_record = {
            "assertion_jti": assertion_jti,
            "binding_id": binding_id,
            "consumed_at": now_iso,
            "metadata": consumption_meta or {}
        }
        _in_memory_consumed_assertions[assertion_jti] = consumed_record

        # Update in-memory binding
        if binding_id in _in_memory_tx_bindings:
            _in_memory_tx_bindings[binding_id]["is_consumed"] = True
            _in_memory_tx_bindings[binding_id]["consumed_at"] = now_iso

        if mongodb.is_mongodb_connected and mongodb.db is not None:
            try:
                await mongodb.db.consumed_assertions.insert_one(dict(consumed_record))
                await mongodb.db.transaction_bindings.update_one(
                    {"binding_id": binding_id},
                    {"$set": {"is_consumed": True, "consumed_at": now_iso}}
                )
            except Exception as e:
                logger.error(f"MongoDB mark_consumed error: {e}")
        return True

    @staticmethod
    async def is_assertion_consumed(assertion_jti: str) -> bool:
        if mongodb.is_mongodb_connected and mongodb.db is not None:
            try:
                doc = await mongodb.db.consumed_assertions.find_one({"assertion_jti": assertion_jti})
                if doc:
                    return True
            except Exception as e:
                logger.error(f"MongoDB is_consumed error: {e}")
        return assertion_jti in _in_memory_consumed_assertions


class DeviceRepository:
    """Manages secure device registration, fingerprints, and trust evaluations."""

    @staticmethod
    async def register_device(device_data: Dict[str, Any]) -> str:
        device_id = device_data.get("device_id") or f"dev_{uuid.uuid4().hex[:12]}"
        device_data["device_id"] = device_id
        if "created_at" not in device_data:
            device_data["created_at"] = datetime.now(timezone.utc).isoformat()
        device_data["last_seen"] = device_data["created_at"]
        device_data["trust_status"] = device_data.get("trust_status", "TRUSTED")

        _in_memory_devices[device_id] = dict(device_data)
        if mongodb.is_mongodb_connected and mongodb.db is not None:
            try:
                await mongodb.db.devices.update_one(
                    {"device_id": device_id},
                    {"$set": dict(device_data)},
                    upsert=True
                )
            except Exception as e:
                logger.error(f"MongoDB register_device error: {e}")
        return device_id

    @staticmethod
    async def get_device(device_id: str) -> Optional[Dict[str, Any]]:
        if mongodb.is_mongodb_connected and mongodb.db is not None:
            try:
                doc = await mongodb.db.devices.find_one({"device_id": device_id})
                if doc:
                    doc["_id"] = str(doc["_id"])
                    return doc
            except Exception as e:
                logger.error(f"MongoDB get_device error: {e}")
        return _in_memory_devices.get(device_id)

    @staticmethod
    async def list_user_devices(user_id: str) -> List[Dict[str, Any]]:
        if mongodb.is_mongodb_connected and mongodb.db is not None:
            try:
                cursor = mongodb.db.devices.find({"user_id": user_id})
                devices = []
                async for d in cursor:
                    d["_id"] = str(d["_id"])
                    devices.append(d)
                if devices:
                    return devices
            except Exception as e:
                logger.error(f"MongoDB list_user_devices error: {e}")
        return [d for d in _in_memory_devices.values() if d.get("user_id") == user_id]

    @staticmethod
    async def update_device(device_id: str, updates: Dict[str, Any]) -> bool:
        updates["updated_at"] = datetime.now(timezone.utc).isoformat()
        if device_id in _in_memory_devices:
            _in_memory_devices[device_id].update(updates)
        if mongodb.is_mongodb_connected and mongodb.db is not None:
            try:
                await mongodb.db.devices.update_one(
                    {"device_id": device_id},
                    {"$set": updates}
                )
            except Exception as e:
                logger.error(f"MongoDB update_device error: {e}")
        return True


class AccountRecoveryRepository:
    """Manages multi-factor account recovery, emergency tokens, and re-enrollment audits."""

    @staticmethod
    async def create_recovery_request(req_data: Dict[str, Any]) -> str:
        requires_persistent_storage = (
            settings.ENV.strip().lower() in {"production", "prod"}
            or not settings.USE_IN_MEMORY_DB_FALLBACK
        )
        rec_id = req_data.get("recovery_id") or f"rec_{uuid.uuid4().hex[:12]}"
        req_data["recovery_id"] = rec_id
        req_data["created_at"] = datetime.now(timezone.utc).isoformat()
        req_data["status"] = req_data.get("status", "PENDING_CHALLENGE")

        if mongodb.is_mongodb_connected and mongodb.db is not None:
            try:
                await mongodb.db.recovery_requests.insert_one(dict(req_data))
            except Exception as e:
                if requires_persistent_storage:
                    raise RuntimeError("Could not persist account recovery request.") from e
                logger.error(f"MongoDB recovery insert error: {e}")
        elif requires_persistent_storage:
            raise RuntimeError("Persistent account recovery storage is unavailable.")
        if not requires_persistent_storage:
            _in_memory_recovery_requests[rec_id] = dict(req_data)
        return rec_id

    @staticmethod
    async def get_recovery_request(recovery_id: str) -> Optional[Dict[str, Any]]:
        requires_persistent_storage = (
            settings.ENV.strip().lower() in {"production", "prod"}
            or not settings.USE_IN_MEMORY_DB_FALLBACK
        )
        if mongodb.is_mongodb_connected and mongodb.db is not None:
            try:
                doc = await mongodb.db.recovery_requests.find_one({"recovery_id": recovery_id})
                if doc:
                    doc["_id"] = str(doc["_id"])
                    return doc
            except Exception as e:
                if requires_persistent_storage:
                    raise RuntimeError("Could not read account recovery request.") from e
                logger.error(f"MongoDB get_recovery error: {e}")
        elif requires_persistent_storage:
            raise RuntimeError("Persistent account recovery storage is unavailable.")
        return None if requires_persistent_storage else _in_memory_recovery_requests.get(recovery_id)

    @staticmethod
    async def update_recovery_request(recovery_id: str, updates: Dict[str, Any]) -> bool:
        updates["updated_at"] = datetime.now(timezone.utc).isoformat()
        requires_persistent_storage = (
            settings.ENV.strip().lower() in {"production", "prod"}
            or not settings.USE_IN_MEMORY_DB_FALLBACK
        )
        if mongodb.is_mongodb_connected and mongodb.db is not None:
            try:
                result = await mongodb.db.recovery_requests.update_one(
                    {"recovery_id": recovery_id},
                    {"$set": updates}
                )
                if result.matched_count != 1:
                    return False
            except Exception as e:
                if requires_persistent_storage:
                    raise RuntimeError("Could not update account recovery request.") from e
                logger.error(f"MongoDB update_recovery error: {e}")
                return False
        elif requires_persistent_storage:
            raise RuntimeError("Persistent account recovery storage is unavailable.")
        if not requires_persistent_storage and recovery_id in _in_memory_recovery_requests:
            _in_memory_recovery_requests[recovery_id].update(updates)
        return True


class AuthLifecycleRepository:
    """Persists one-time auth challenges, revocable sessions, and rate-limit buckets."""

    _memory: Dict[str, Dict[str, Any]] = {
        "challenges": {},
        "sessions": {},
        "rate_limits": {},
    }
    _lock = threading.RLock()

    @staticmethod
    def _collection(name: str):
        if mongodb.is_mongodb_connected and mongodb.db is not None:
            return getattr(mongodb.db, name)
        if settings.ENV.strip().lower() in {"production", "prod"} or not settings.USE_IN_MEMORY_DB_FALLBACK:
            raise RuntimeError("Persistent authentication storage is unavailable.")
        return None

    @classmethod
    async def create_challenge(
        cls,
        token_hash: str,
        purpose: str,
        user_id: Optional[str],
        expires_at: datetime,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        record = {
            "_id": token_hash,
            "purpose": purpose,
            "user_id": user_id,
            "expires_at": expires_at,
            "metadata": metadata or {},
            "used": False,
            "created_at": datetime.now(timezone.utc),
        }
        collection = cls._collection("auth_challenges")
        if collection is not None:
            try:
                await collection.insert_one(record)
                return
            except Exception as exc:
                raise RuntimeError("Could not persist authentication challenge.") from exc
        with cls._lock:
            cls._memory["challenges"][token_hash] = record

    @classmethod
    async def consume_challenge(cls, token_hash: str, purpose: str) -> Optional[Dict[str, Any]]:
        now = datetime.now(timezone.utc)
        collection = cls._collection("auth_challenges")
        if collection is not None:
            try:
                return await collection.find_one_and_update(
                    {
                        "_id": token_hash,
                        "purpose": purpose,
                        "used": False,
                        "expires_at": {"$gt": now},
                    },
                    {"$set": {"used": True, "used_at": now}},
                    return_document=True,
                )
            except Exception as exc:
                raise RuntimeError("Could not consume authentication challenge.") from exc
        with cls._lock:
            record = cls._memory["challenges"].get(token_hash)
            if (
                not record
                or record["purpose"] != purpose
                or record["used"]
                or record["expires_at"] <= now
            ):
                return None
            record["used"] = True
            record["used_at"] = now
            return dict(record)

    @classmethod
    async def is_challenge_active(
        cls,
        token_hash: str,
        purpose: str,
        user_id: str,
    ) -> bool:
        now = datetime.now(timezone.utc)
        collection = cls._collection("auth_challenges")
        if collection is not None:
            try:
                return await collection.find_one({
                    "_id": token_hash,
                    "purpose": purpose,
                    "user_id": user_id,
                    "used": False,
                    "expires_at": {"$gt": now},
                }) is not None
            except Exception as exc:
                raise RuntimeError("Could not validate authentication challenge.") from exc
        with cls._lock:
            record = cls._memory["challenges"].get(token_hash)
            return bool(
                record
                and record["purpose"] == purpose
                and record["user_id"] == user_id
                and not record["used"]
                and record["expires_at"] > now
            )

    @classmethod
    async def create_session(cls, jti: str, user_id: str, expires_at: datetime) -> None:
        record = {
            "_id": jti,
            "user_id": user_id,
            "expires_at": expires_at,
            "revoked_at": None,
            "created_at": datetime.now(timezone.utc),
        }
        collection = cls._collection("auth_sessions")
        if collection is not None:
            try:
                await collection.insert_one(record)
                return
            except Exception as exc:
                raise RuntimeError("Could not persist authentication session.") from exc
        with cls._lock:
            cls._memory["sessions"][jti] = record

    @classmethod
    async def is_session_active(cls, jti: str) -> bool:
        now = datetime.now(timezone.utc)
        collection = cls._collection("auth_sessions")
        if collection is not None:
            try:
                return await collection.find_one({
                    "_id": jti,
                    "revoked_at": None,
                    "expires_at": {"$gt": now},
                }) is not None
            except Exception as exc:
                raise RuntimeError("Could not validate authentication session.") from exc
        with cls._lock:
            record = cls._memory["sessions"].get(jti)
            return bool(
                record
                and record["revoked_at"] is None
                and record["expires_at"] > now
            )

    @classmethod
    async def revoke_session(cls, jti: str, user_id: Optional[str] = None) -> bool:
        now = datetime.now(timezone.utc)
        query: Dict[str, Any] = {"_id": jti, "revoked_at": None}
        if user_id is not None:
            query["user_id"] = user_id
        collection = cls._collection("auth_sessions")
        if collection is not None:
            try:
                result = await collection.update_one(query, {"$set": {"revoked_at": now}})
                return result.modified_count == 1
            except Exception as exc:
                raise RuntimeError("Could not revoke authentication session.") from exc
        with cls._lock:
            record = cls._memory["sessions"].get(jti)
            if not record or record["revoked_at"] is not None:
                return False
            if user_id is not None and record["user_id"] != user_id:
                return False
            record["revoked_at"] = now
            return True

    @classmethod
    async def revoke_user_sessions(cls, user_id: str) -> None:
        now = datetime.now(timezone.utc)
        collection = cls._collection("auth_sessions")
        if collection is not None:
            try:
                await collection.update_many(
                    {"user_id": user_id, "revoked_at": None},
                    {"$set": {"revoked_at": now}},
                )
                return
            except Exception as exc:
                raise RuntimeError("Could not revoke user authentication sessions.") from exc
        with cls._lock:
            for record in cls._memory["sessions"].values():
                if record["user_id"] == user_id and record["revoked_at"] is None:
                    record["revoked_at"] = now

    @classmethod
    async def revoke_user_pre_auth_challenges(cls, user_id: str) -> None:
        now = datetime.now(timezone.utc)
        collection = cls._collection("auth_challenges")
        if collection is not None:
            try:
                await collection.update_many(
                    {
                        "user_id": user_id,
                        "purpose": "pre_auth",
                        "used": False,
                    },
                    {"$set": {"used": True, "used_at": now}},
                )
                return
            except Exception as exc:
                raise RuntimeError("Could not revoke user pre-authentication challenges.") from exc
        with cls._lock:
            for record in cls._memory["challenges"].values():
                if (
                    record["user_id"] == user_id
                    and record["purpose"] == "pre_auth"
                    and not record["used"]
                ):
                    record["used"] = True
                    record["used_at"] = now

    @classmethod
    async def consume_rate_limit(cls, key: str, limit: int, window_seconds: int) -> int:
        now = datetime.now(timezone.utc)
        bucket = int(now.timestamp()) // window_seconds
        key_digest = hmac.new(
            settings.JWT_SECRET.encode("utf-8"),
            key.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        bucket_id = f"{key_digest}:{bucket}"
        expires_at = datetime.fromtimestamp((bucket + 1) * window_seconds, timezone.utc)
        collection = cls._collection("auth_rate_limits")
        if collection is not None:
            try:
                await collection.update_one(
                    {"_id": bucket_id},
                    {"$inc": {"count": 1}, "$setOnInsert": {"expires_at": expires_at}},
                    upsert=True,
                )
                record = await collection.find_one({"_id": bucket_id}, {"count": 1})
                return int(record["count"])
            except Exception as exc:
                raise RuntimeError("Could not persist authentication rate limit.") from exc
        with cls._lock:
            records = cls._memory["rate_limits"]
            for expired_id in [
                stored_id for stored_id, value in records.items() if value["expires_at"] <= now
            ]:
                records.pop(expired_id, None)
            record = records.setdefault(bucket_id, {"count": 0, "expires_at": expires_at})
            record["count"] += 1
            return int(record["count"])


class FraudAlertRepository:
    """Stores real-time fraud alerts, anomaly detection events, and tenant-scoped rules."""

    @staticmethod
    async def create_alert(alert_data: Dict[str, Any]) -> str:
        alert_id = alert_data.get("alert_id") or f"alt_{uuid.uuid4().hex[:12]}"
        alert_data["alert_id"] = alert_id
        alert_data["created_at"] = datetime.now(timezone.utc).isoformat()
        alert_data["is_resolved"] = False

        _in_memory_fraud_alerts.insert(0, dict(alert_data))
        if len(_in_memory_fraud_alerts) > 1000:
            _in_memory_fraud_alerts.pop()

        if mongodb.is_mongodb_connected and mongodb.db is not None:
            try:
                await mongodb.db.fraud_alerts.insert_one(dict(alert_data))
            except Exception as e:
                logger.error(f"MongoDB fraud alert error: {e}")
        return alert_id

    @staticmethod
    async def list_alerts(tenant_id: Optional[str] = None, limit: int = 50) -> List[Dict[str, Any]]:
        if mongodb.is_mongodb_connected and mongodb.db is not None:
            try:
                query = {"tenant_id": tenant_id} if tenant_id else {}
                cursor = mongodb.db.fraud_alerts.find(query).sort("created_at", -1).limit(limit)
                alerts = []
                async for a in cursor:
                    a["_id"] = str(a["_id"])
                    alerts.append(a)
                if alerts:
                    return alerts
            except Exception as e:
                logger.error(f"MongoDB list_alerts error: {e}")

        alerts = _in_memory_fraud_alerts
        if tenant_id:
            alerts = [a for a in alerts if a.get("tenant_id") == tenant_id]
        return alerts[:limit]

    @staticmethod
    async def resolve_alert(alert_id: str, tenant_id: str, resolver_notes: str) -> bool:
        now_iso = datetime.now(timezone.utc).isoformat()
        if mongodb.is_mongodb_connected and mongodb.db is not None:
            try:
                result = await mongodb.db.fraud_alerts.update_one(
                    {"alert_id": alert_id, "tenant_id": tenant_id},
                    {"$set": {"is_resolved": True, "resolved_at": now_iso, "resolution_notes": resolver_notes}}
                )
            except Exception as e:
                logger.error(f"MongoDB tenant-scoped resolve_alert error: {e}")
                raise RuntimeError("Could not resolve tenant-scoped fraud alert.") from e
            if result.matched_count != 1:
                return False

        found = False
        for alert in _in_memory_fraud_alerts:
            if alert.get("alert_id") == alert_id and alert.get("tenant_id") == tenant_id:
                alert["is_resolved"] = True
                alert["resolved_at"] = now_iso
                alert["resolution_notes"] = resolver_notes
                found = True
        return found or (mongodb.is_mongodb_connected and mongodb.db is not None)


class ConsentRepository:
    """Manages BIPA/GDPR biometric consent records, retention terms, and deletion proofs."""

    @staticmethod
    async def record_consent(consent_doc: Dict[str, Any]) -> str:
        consent_id = consent_doc.get("consent_id") or f"cns_{uuid.uuid4().hex[:12]}"
        consent_doc["consent_id"] = consent_id
        consent_doc["recorded_at"] = datetime.now(timezone.utc).isoformat()
        consent_doc["is_active"] = True

        _in_memory_consents[consent_doc["user_id"]] = dict(consent_doc)
        _in_memory_consents[consent_id] = dict(consent_doc)

        if mongodb.is_mongodb_connected and mongodb.db is not None:
            try:
                await mongodb.db.biometric_consents.update_one(
                    {"user_id": consent_doc["user_id"]},
                    {"$set": dict(consent_doc)},
                    upsert=True
                )
            except Exception as e:
                logger.error(f"MongoDB record_consent error: {e}")
        return consent_id

    @staticmethod
    async def get_consent(user_id: str) -> Optional[Dict[str, Any]]:
        if mongodb.is_mongodb_connected and mongodb.db is not None:
            try:
                doc = await mongodb.db.biometric_consents.find_one({"user_id": user_id, "is_active": True})
                if doc:
                    doc["_id"] = str(doc["_id"])
                    return doc
            except Exception as e:
                logger.error(f"MongoDB get_consent error: {e}")
        doc = _in_memory_consents.get(user_id)
        if doc and doc.get("is_active"):
            return doc
        return None

    @staticmethod
    async def revoke_consent(user_id: str, reason: str = "USER_REQUEST") -> bool:
        now_iso = datetime.now(timezone.utc).isoformat()
        if user_id in _in_memory_consents:
            _in_memory_consents[user_id]["is_active"] = False
            _in_memory_consents[user_id]["revoked_at"] = now_iso
            _in_memory_consents[user_id]["revocation_reason"] = reason

        if mongodb.is_mongodb_connected and mongodb.db is not None:
            try:
                await mongodb.db.biometric_consents.update_one(
                    {"user_id": user_id},
                    {"$set": {"is_active": False, "revoked_at": now_iso, "revocation_reason": reason}}
                )
            except Exception as e:
                logger.error(f"MongoDB revoke_consent error: {e}")
        return True


class DocumentVerificationRepository:
    """Stores OCR extraction metadata, document integrity audits, and facial cross-match results."""

    @staticmethod
    async def save_document_record(record: Dict[str, Any]) -> str:
        doc_id = record.get("document_id") or f"doc_{uuid.uuid4().hex[:12]}"
        record["document_id"] = doc_id
        record["created_at"] = datetime.now(timezone.utc).isoformat()

        _in_memory_documents[doc_id] = dict(record)
        if mongodb.is_mongodb_connected and mongodb.db is not None:
            try:
                await mongodb.db.document_verifications.insert_one(dict(record))
            except Exception as e:
                logger.error(f"MongoDB save_document error: {e}")
        return doc_id

    @staticmethod
    async def get_document_record(doc_id: str) -> Optional[Dict[str, Any]]:
        if mongodb.is_mongodb_connected and mongodb.db is not None:
            try:
                doc = await mongodb.db.document_verifications.find_one({"document_id": doc_id})
                if doc:
                    doc["_id"] = str(doc["_id"])
                    return doc
            except Exception as e:
                logger.error(f"MongoDB get_document error: {e}")
        return _in_memory_documents.get(doc_id)
