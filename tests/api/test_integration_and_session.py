"""
Integration and Session Expiry Test Suite for Nivora.
Verifies Requirement 3 (Session Timer & Expiry) and Requirement 4 (Module 5 System Integration Layer).
"""

import pytest
import asyncio
import uuid
from fastapi.testclient import TestClient
from app.main import app
from app.database.repositories import UserRepository
from app.services.integration_service import IntegrationService
from app.services.authentication_lifecycle_service import AuthenticationLifecycleService

client = TestClient(app)


def test_auth_session_lifecycle():
    email = f"session-{uuid.uuid4().hex}@example.test"
    user_id = asyncio.run(UserRepository.create_user({
        "name": "Session Test User",
        "email": email,
        "email_verified": True,
        "consent_biometrics": True,
    }))
    pre_auth_token = asyncio.run(
        AuthenticationLifecycleService.issue_pre_auth_token(user_id, email)
    )
    headers = {"Authorization": f"Bearer {pre_auth_token}"}
    # 1. Start auth session
    res = client.post("/api/v1/auth-session/start", json={
        "user_id": user_id,
        "ttl_seconds": 300,
        "integration_request_id": "req_test_123"
    }, headers=headers)
    assert res.status_code == 200
    data = res.json()
    assert data["success"] is True
    assert "session_id" in data
    session_id = data["session_id"]
    assert data["duration_seconds"] == 300
    assert data["expires_in"] <= 300

    # 2. Query status
    status_res = client.get(f"/api/v1/auth-session/{session_id}/status", headers=headers)
    assert status_res.status_code == 200
    status_data = status_res.json()
    assert status_data["exists"] is True
    assert status_data["status"] == "ACTIVE"
    assert status_data["remaining_seconds"] > 290

    # 3. Restart session
    restart_res = client.post(f"/api/v1/auth-session/{session_id}/restart", json={
        "user_id": user_id,
        "ttl_seconds": 300
    }, headers=headers)
    assert restart_res.status_code == 200
    restart_data = restart_res.json()
    assert restart_data["success"] is True
    assert restart_data["duration_seconds"] == 300


def test_integration_flow():
    # 1. Register application
    reg_res = client.post("/api/v1/integration/apps", json={
        "app_name": "Fintech Portal",
        "allowed_callbacks": ["https://fintech.example.com/auth/callback"],
        "user_id": "admin_user_1"
    })
    assert reg_res.status_code == 200
    app_data = reg_res.json()
    assert app_data["success"] is True
    client_id = app_data["client_id"]
    client_secret = app_data["client_secret"]

    # 2. Obtain token using client credentials
    token_res = client.post("/api/v1/integration/token", json={
        "grant_type": "client_credentials",
        "client_id": client_id,
        "client_secret": client_secret
    })
    assert token_res.status_code == 200
    token_data = token_res.json()
    assert "access_token" in token_data
    access_token = token_data["access_token"]

    # 3. Initiate authentication request
    init_res = client.post(
        "/api/v1/integration/auth/initiate",
        json={
            "user_id": "cust_12345",
            "callback_url": "https://fintech.example.com/auth/callback",
            "state": "csrf_nonce_999",
            "policy": "STANDARD"
        },
        headers={"Authorization": f"Bearer {access_token}"}
    )
    assert init_res.status_code == 200
    init_data = init_res.json()
    assert init_data["success"] is True
    request_id = init_data["request_id"]
    assert "auth_url" in init_data
    assert request_id in init_data["auth_url"]

    # 4. Check status of initial request (PENDING)
    status_res = client.get(
        f"/api/v1/integration/auth/status/{request_id}",
        headers={"Authorization": f"Bearer {access_token}"}
    )
    assert status_res.status_code == 200
    poll_data = status_res.json()
    assert poll_data["success"] is True
    assert poll_data["status"] == "PENDING"
    assert poll_data["decision"] in (None, "PENDING")

    # 5. Finalize transaction as Module 5 does
    asyncio.run(IntegrationService._async_record_result(
        request_id=request_id,
        user_id="cust_12345",
        decision="AUTHENTICATED",
        authorization="ALLOW",
        risk_level="LOW",
        confidence=0.942,
        decision_report={"assurance_level": "HIGH", "decision_reasons": ["All gates passed."]}
    ))

    # 6. Check updated status (ALLOW)
    final_status = client.get(
        f"/api/v1/integration/auth/status/{request_id}",
        headers={"Authorization": f"Bearer {access_token}"}
    )
    assert final_status.status_code == 200
    final_data = final_status.json()
    assert final_data["status"] == "COMPLETED"
    assert final_data["authorization"] == "ALLOW"
    assert final_data["confidence"] == 0.942
    assert "signed_token" in final_data
