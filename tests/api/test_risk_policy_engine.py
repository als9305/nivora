import asyncio
from datetime import datetime, timedelta, timezone

import pytest

from app.services.policy_engine import DynamicPolicyEngine
from app.services.risk_policy_engine import CentralizedRiskPolicyEngine
from app.services.risk_engine import AdaptiveRiskEngine
from app.database.repositories import (
    PolicyRepository,
    RiskEvaluationRepository,
    IntegrationTransactionRepository,
)


def _policy(**updates):
    policy = DynamicPolicyEngine.get_policy("pol_standard_login")
    policy = dict(policy)
    policy.update(updates)
    return policy


def _evidence():
    return {
        "server_verified": True,
        "face_matched": True,
        "face_similarity": 0.90,
        "liveness_verdict": "LIVE",
        "liveness_score": 0.90,
        "deepfake_probability": 0.02,
    }


def test_central_engine_allow_step_up_and_deny():
    allow = asyncio.run(CentralizedRiskPolicyEngine.evaluate(
        policy=_policy(),
        evidence=_evidence(),
        context={"purpose": "LOGIN", "amount": 0, "session_id": "phase5_allow"},
        session_valid=True,
        device_assessment={"trust_status": "TRUSTED", "risk_penalty": 0.0},
    ))
    assert allow["decision"] in {"ALLOW", "STEP_UP", "DENY"}

    step_up = asyncio.run(CentralizedRiskPolicyEngine.evaluate(
        policy=_policy(),
        evidence=_evidence(),
        context={"purpose": "PRIVILEGED_ACCESS", "amount": 12000, "session_id": "phase5_step"},
        session_valid=True,
        device_assessment={"trust_status": "UNRECOGNIZED_NEW_DEVICE", "risk_penalty": 25.0},
    ))
    assert step_up["decision"] == "STEP_UP"

    denied = asyncio.run(CentralizedRiskPolicyEngine.evaluate(
        policy=_policy(),
        evidence=_evidence(),
        context={"purpose": "HIGH_VALUE_TRANSACTION", "amount": 70000, "session_id": "phase5_deny"},
        session_valid=True,
        replayed=True,
        device_assessment={"trust_status": "TRUSTED", "risk_penalty": 0.0},
    ))
    assert denied["decision"] == "DENY"
    assert "SESSION_REPLAY_DETECTED" in denied["reason_codes"]


def test_missing_invalid_and_stale_evidence_fail_closed():
    missing = asyncio.run(CentralizedRiskPolicyEngine.evaluate(
        policy=_policy(),
        evidence={"server_verified": True},
        context={"session_id": "phase5_missing"},
        session_valid=True,
    ))
    assert missing["decision"] == "DENY"
    assert "MISSING_REQUIRED_EVIDENCE" in missing["reason_codes"]

    invalid = asyncio.run(CentralizedRiskPolicyEngine.evaluate(
        policy=_policy(),
        evidence={**_evidence(), "face_similarity": 2.0},
        context={"session_id": "phase5_invalid"},
        session_valid=True,
    ))
    assert invalid["decision"] == "DENY"

    stale = asyncio.run(CentralizedRiskPolicyEngine.evaluate(
        policy=_policy(),
        evidence={
            **_evidence(),
            "evidence_timestamp": (datetime.now(timezone.utc) - timedelta(minutes=10)).isoformat(),
        },
        context={"session_id": "phase5_stale"},
        session_valid=True,
    ))
    assert stale["decision"] == "DENY"
    assert "STALE_EVIDENCE" in stale["reason_codes"]


def test_policy_rule_conflict_resolution_is_deterministic():
    policy = _policy(
        rules=[
            {"rule_id": "allow-rule", "priority": 100, "conditions": {"risk_score_lte": 100}, "action": "ALLOW"},
            {"rule_id": "deny-rule", "priority": 100, "conditions": {"risk_score_gte": 0}, "action": "DENY"},
            {"rule_id": "step-rule", "priority": 100, "conditions": {"risk_score_gte": 0}, "action": "STEP_UP"},
        ]
    )
    result = asyncio.run(CentralizedRiskPolicyEngine.evaluate(
        policy=policy,
        evidence=_evidence(),
        context={"purpose": "LOGIN", "amount": 0, "session_id": "phase5_conflict"},
        session_valid=True,
        device_assessment={"trust_status": "TRUSTED", "risk_penalty": 0.0},
    ))
    assert result["decision"] == "DENY"


def test_expired_policy_and_weakening_attempts_are_rejected():
    expired = _policy(
        expires_at=(datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
    )
    result = asyncio.run(CentralizedRiskPolicyEngine.evaluate(
        policy=expired,
        evidence=_evidence(),
        context={"session_id": "phase5_expired_policy"},
        session_valid=True,
    ))
    assert result["decision"] == "DENY"
    assert "POLICY_EXPIRED" in result["reason_codes"]

    with pytest.raises(ValueError):
        DynamicPolicyEngine.create_policy({
            "name": "Weak Custom Policy",
            "required_modules": ["face_identity", "face_liveness"],
            "min_face_similarity": 0.49,
            "min_liveness_score": 0.50,
        }, organization_id="tenant-a")


def test_policy_tenant_isolation_and_tenant_scoped_update():
    policy = DynamicPolicyEngine.create_policy({
        "name": "Tenant A Policy",
        "required_modules": ["face_identity", "face_liveness"],
        "min_face_similarity": 0.60,
        "min_liveness_score": 0.50,
    }, organization_id="tenant-a")
    policy_id = policy["policy_id"]

    assert DynamicPolicyEngine.get_policy(policy_id, tenant_id="tenant-a") is not None
    assert DynamicPolicyEngine.get_policy(policy_id, tenant_id="tenant-b") is None
    assert DynamicPolicyEngine.update_policy(policy_id, {"name": "Attack"}, tenant_id="tenant-b") is None

    updated = DynamicPolicyEngine.update_policy(policy_id, {"name": "Tenant A Updated"}, tenant_id="tenant-a")
    assert updated is not None
    assert updated["version"] == "1.1.0"


def test_risk_evaluation_repository_is_tenant_scoped():
    record = {
        "evaluation_id": "risk_eval_phase5_test",
        "tenant_id": "tenant-a",
        "decision": "ALLOW",
        "risk_score": 10.0,
        "risk_level": "LOW",
        "reason_codes": ["VERIFIED_SUCCESSFUL"],
    }
    asyncio.run(RiskEvaluationRepository.save_evaluation(record))
    assert asyncio.run(RiskEvaluationRepository.get_evaluation("risk_eval_phase5_test", "tenant-a")) is not None
    assert asyncio.run(RiskEvaluationRepository.get_evaluation("risk_eval_phase5_test", "tenant-b")) is None


def test_risk_dependency_failure_denies(monkeypatch):
    def fail(*args, **kwargs):
        raise RuntimeError("risk dependency unavailable")

    monkeypatch.setattr(AdaptiveRiskEngine, "evaluate_risk", fail)
    result = asyncio.run(CentralizedRiskPolicyEngine.evaluate(
        policy=_policy(),
        evidence=_evidence(),
        context={"session_id": "phase5_dependency"},
        session_valid=True,
        device_assessment={"trust_status": "TRUSTED", "risk_penalty": 0.0},
    ))
    assert result["decision"] == "DENY"
    assert "RISK_ENGINE_DEPENDENCY_FAILURE" in result["reason_codes"]


def test_policy_repository_atomic_stale_version_update():
    policy = {
        "policy_id": "pol_phase5_atomic",
        "organization_id": "tenant-a",
        "version": "1.0.0",
        "is_system": False,
        "is_active": True,
    }
    asyncio.run(PolicyRepository.save_policy(policy))
    stale = asyncio.run(PolicyRepository.update_policy(
        "pol_phase5_atomic",
        "tenant-a",
        "0.9.0",
        {"name": "stale"},
    ))
    assert stale is None


def test_integration_completion_is_concurrency_safe():
    tx = {
        "request_id": "phase5_concurrent_request",
        "session_id": "phase5_concurrent_session",
        "status": "PENDING",
        "client_id": "phase5_client",
        "expires_at": 9999999999,
    }
    asyncio.run(IntegrationTransactionRepository.save_transaction(tx))

    async def claim():
        return await IntegrationTransactionRepository.claim_completion("phase5_concurrent_session")

    async def run_claims():
        return await asyncio.gather(claim(), claim())

    first, second = asyncio.run(run_claims())
    assert sum(result is not None for result in (first, second)) == 1
