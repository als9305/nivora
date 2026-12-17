"""
Nivora Adaptive Security Gateway — Full Integration Test Suite.
Tests API Gateway, Application Registry, Dynamic Policies, Risk Engine,
Cryptographic Assertions (Dilithium-5 / JWS), and Webhook dispatching with SSRF protection.
"""

import time
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.crypto_assertion_service import CryptoAssertionService
from app.services.policy_engine import DynamicPolicyEngine
from app.services.risk_engine import AdaptiveRiskEngine
from app.services.decision_engine import AdaptiveDecisionEngine
from app.services.webhook_service import WebhookService

client = TestClient(app)


def test_public_key_discovery(access_headers):
    """Verify public verification key and metadata are returned."""
    headers, _ = access_headers
    res = client.get("/api/v1/integrations/public-key", headers=headers)
    assert res.status_code == 200
    data = res.json()
    assert data["success"] is True
    assert "algorithm" in data
    assert "pqc_algorithm" in data
    assert "Dilithium" in data["pqc_algorithm"]
    assert "key_id" in data


def test_policies_endpoint(access_headers):
    """Verify predefined system policies can be retrieved."""
    headers, _ = access_headers
    res = client.get("/api/v1/integrations/policies", headers=headers)
    assert res.status_code == 200
    data = res.json()
    assert data["success"] is True
    policies = data["policies"]
    policy_ids = [p["policy_id"] for p in policies]
    assert "pol_standard_login" in policy_ids
    assert "pol_banking_high_sec" in policy_ids
    assert "pol_high_value_tx" in policy_ids


def test_application_lifecycle():
    """Test full app lifecycle: register -> rotate secret -> list -> revoke."""
    # 1. Register App
    reg_res = client.post("/api/v1/integrations/applications", json={
        "app_name": "Apex Core Banking",
        "organization_name": "Apex Global Bank",
        "app_type": "BANKING",
        "allowed_callbacks": ["https://apex.bank.internal/auth/callback"],
        "policy_id": "pol_banking_high_sec",
        "webhook_url": "https://apex.bank.internal/webhooks/nivora"
    })
    assert reg_res.status_code == 200
    reg_data = reg_res.json()
    assert reg_data["success"] is True
    app_id = reg_data["app_id"]
    client_id = reg_data["client_id"]
    client_secret = reg_data["client_secret"]
    assert client_id.startswith("nvr_client_")
    assert client_secret.startswith("nvr_sec_")

    # 2. List Apps
    creds = {
        "X-Nivora-Client-Id": client_id,
        "X-Nivora-Client-Secret": client_secret,
    }
    list_res = client.get("/api/v1/integrations/applications", headers=creds)
    assert list_res.status_code == 200
    list_data = list_res.json()
    assert any(a["app_id"] == app_id for a in list_data["apps"])

    # 3. Rotate Secret
    rot_res = client.post(f"/api/v1/integrations/applications/{app_id}/rotate-secret", headers=creds)
    assert rot_res.status_code == 200
    rot_data = rot_res.json()
    assert rot_data["success"] is True
    new_secret = rot_data["new_client_secret"]
    assert new_secret != client_secret

    # 4. Revoke (Delete) App
    creds["X-Nivora-Client-Secret"] = new_secret
    del_res = client.delete(f"/api/v1/integrations/applications/{app_id}", headers=creds)
    assert del_res.status_code == 200
    del_data = del_res.json()
    assert del_data["success"] is True


def test_verification_session_and_assertion():
    """Test creating verification session, authenticating, and checking signed assertion."""
    # 1. Register a client
    reg_res = client.post("/api/v1/integrations/applications", json={
        "app_name": "Payment Gateway Test",
        "organization_name": "Fintech LLC",
        "app_type": "FINTECH",
        "allowed_callbacks": ["https://fintech.example.com/callback"],
        "policy_id": "pol_standard_login"
    })
    reg_data = reg_res.json()
    cid = reg_data["client_id"]
    csec = reg_data["client_secret"]

    # 2. Create Verification Session
    now_ts = str(int(time.time()))
    session_res = client.post(
        "/api/v1/integrations/verification-sessions",
        json={
            "user_id": "cust_sarah_09",
            "purpose": "HIGH_VALUE_TRANSACTION",
            "amount": 25000.0,
            "currency": "USD",
            "callback_url": "https://fintech.example.com/callback",
            "metadata": {"account_tier": "PRIVATE_WEALTH"}
        },
        headers={
            "X-Nivora-Client-Id": cid,
            "X-Nivora-Client-Secret": csec,
            "X-Nivora-Timestamp": now_ts
        }
    )
    assert session_res.status_code == 200
    sdata = session_res.json()
    assert sdata["success"] is True
    session_id = sdata["session_id"]
    verification_url = sdata["verification_url"]
    assert session_id in verification_url

    # 3. Complete Verification Session (as worker)
    complete_res = client.post(
        f"/api/v1/integrations/verification-sessions/{session_id}/complete",
        json={
            "decision_override": "ALLOW",
            "evidence": {
                "face_similarity": 0.88,
                "liveness_score": 0.94,
                "voice_similarity": 0.82,
                "deepfake_probability": 0.02
            }
        },
        headers={
            "X-Nivora-Client-Id": cid,
            "X-Nivora-Client-Secret": csec,
            "X-Nivora-Timestamp": now_ts,
        }
    )
    assert complete_res.status_code == 200
    cdata = complete_res.json()
    assert cdata["success"] is True
    assert cdata["decision"] == "ALLOW"
    assert "signed_assertion" in cdata
    assert isinstance(cdata["signed_assertion"], str)
    assert cdata["signed_assertion"].startswith("eyJ")

    # 4. Fetch Verification Result
    result_res = client.get(
        f"/api/v1/integrations/verification-results/{cdata['verification_id']}",
        headers={
            "X-Nivora-Client-Id": cid,
            "X-Nivora-Client-Secret": csec,
            "X-Nivora-Timestamp": str(int(time.time()))
        }
    )
    assert result_res.status_code == 200
    rdata = result_res.json()
    assert rdata["success"] is True
    assert rdata["result"]["authorization_decision"] == "ALLOW"
    assert rdata["result"]["risk_level"] in ("LOW", "MEDIUM", "HIGH", "CRITICAL")


def test_ssrf_webhook_protection():
    """Verify that dangerous private IP endpoints are rejected for webhooks."""
    reg_res = client.post("/api/v1/integrations/applications", json={
        "app_name": "SSRF Test App",
        "allowed_callbacks": ["https://example.test/callback"],
        "policy_id": "pol_standard_login",
    })
    reg = reg_res.json()
    res = client.post(
        "/api/v1/integrations/webhooks/test-ping",
        json={"webhook_url": "http://169.254.169.254/latest/meta-data/", "secret": "test_secret_123"},
        headers={
            "X-Nivora-Client-Id": reg["client_id"],
            "X-Nivora-Client-Secret": reg["client_secret"],
        },
    )
    # Should be rejected with 400 Bad Request
    assert res.status_code == 400
    detail = res.json()["detail"]
    assert "SSRF" in detail.get("error_code", "") or "blocked" in detail.get("message", "").lower() or "rejected" in detail.get("message", "").lower()
