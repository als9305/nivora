"""
Tests for Google OAuth 2.0 / OpenID Connect, Duplicate Account Prevention,
Biometric Consent Management, and Enrollment State Machine.
"""

import pytest
import time
from fastapi.testclient import TestClient
from backend.app.main import app
from app.database.repositories import (
    UserRepository,
    ConsentRepository,
    FaceTemplateRepository,
    VoiceTemplateRepository
)


@pytest.fixture
def client():
    return TestClient(app)


def test_google_oauth_session_generation(client):
    """
    Requirement 1: Generates cryptographically secure state and nonce for Google OAuth.
    """
    res = client.get("/api/auth/google/session")
    assert res.status_code == 200
    data = res.json()
    assert data["success"] is True
    assert "state" in data and len(data["state"]) > 20
    assert "nonce" in data and len(data["nonce"]) > 20
    assert "client_id" in data


def test_google_oauth_verify_new_user_and_duplicate_prevention(client):
    """
    Requirement 1 & 2: Validates token, creates new user, prevents duplicate accounts,
    and returns correct initial enrollment state.
    """
    # 1. Start OAuth session
    sess_res = client.get("/api/auth/google/session")
    session = sess_res.json()
    state = session["state"]
    nonce = session["nonce"]

    # 2. Verify new user with mock token
    test_id = f"test_google_{int(time.time())}"
    token_str = f"mock_google_token_{test_id}"

    verify_res = client.post("/api/auth/google/verify-token", json={
        "id_token": token_str,
        "state": state,
        "nonce": nonce
    })
    assert verify_res.status_code == 200
    res_data = verify_res.json()
    assert res_data["success"] is True
    assert res_data["is_new_user"] is True
    assert res_data["requires_biometrics"] is True
    assert res_data["onboarding_step"] == "FACE"
    user_id = res_data["user_id"]
    user_email = res_data["email"]

    # 3. Second login with same Google account (account linking / duplicate prevention)
    sess_res2 = client.get("/api/auth/google/session")
    session2 = sess_res2.json()

    verify_res2 = client.post("/api/auth/google/verify-token", json={
        "id_token": token_str,
        "state": session2["state"],
        "nonce": session2["nonce"]
    })
    assert verify_res2.status_code == 200
    res_data2 = verify_res2.json()
    assert res_data2["success"] is True
    # Must NOT create a duplicate account!
    assert res_data2["is_new_user"] is False
    assert res_data2["user_id"] == user_id
    assert res_data2["email"] == user_email


def test_google_oauth_csrf_state_validation(client):
    """
    Requirement 1: Enforces anti-CSRF state validation. Rejects invalid or expired state.
    """
    res = client.post("/api/auth/google/verify-token", json={
        "id_token": "mock_google_token_csrf_victim",
        "state": "invalid_forged_oauth_state_12345"
    })
    assert res.status_code == 400
    assert "INVALID_STATE" in str(res.json())


def test_registration_records_biometric_consent(client):
    """
    Requirement 3 & 4: Explicit consent during registration is persisted with
    version 2.1.0, timestamp, and BIPA/GDPR compliant retention.
    """
    reg_email = f"consent_user_{int(time.time())}@enterprise.sec"
    res = client.post("/api/auth/register", json={
        "name": "Consent Audit User",
        "email": reg_email,
        "password": "SecurePassword123!",
        "organization": "Security Audit Corp",
        "consent_biometrics": True
    })
    assert res.status_code == 200
    data = res.json()
    user_id = data["user_id"]

    # Verify consent status via Privacy API
    consent_res = client.get("/api/v1/privacy/consent", params={"user_id": user_id})
    assert consent_res.status_code == 200
    consent_data = consent_res.json()
    assert consent_data["has_active_consent"] is True
    assert consent_data["consent"]["consent_version"] == "2.1.0"
    assert consent_data["consent"]["retention_days"] == 365
    assert "recorded_at" in consent_data["consent"]


def test_login_enrollment_state_recovery(client):
    """
    Requirement 8 & 9: Incomplete-enrollment recovery and returning-user login without re-enrollment.
    """
    user_email = f"statemachine_{int(time.time())}@enterprise.sec"
    pwd = "StatePassword123!"

    # 1. Register user (no templates enrolled)
    reg_res = client.post("/api/auth/register", json={
        "name": "State Machine User",
        "email": user_email,
        "password": pwd,
        "consent_biometrics": True
    })
    user_id = reg_res.json()["user_id"]

    # 2. Login immediately -> onboarding_step should be 'FACE'
    login_res1 = client.post("/api/auth/login", json={"email": user_email, "password": pwd})
    assert login_res1.status_code == 200
    d1 = login_res1.json()
    assert d1["onboarding_step"] == "FACE"
    assert d1["face_enrolled"] is False

    # 3. Simulate face template enrolled
    import asyncio
    asyncio.run(FaceTemplateRepository.save_template(user_id, {
        "model_name": "InceptionResnetV1_VGGFace2",
        "embedding": [0.05] * 512
    }))

    # 4. Login after face enrolled -> onboarding_step should be 'VOICE'
    login_res2 = client.post("/api/auth/login", json={"email": user_email, "password": pwd})
    assert login_res2.status_code == 200
    d2 = login_res2.json()
    assert d2["onboarding_step"] == "VOICE"
    assert d2["face_enrolled"] is True
    assert d2["voice_enrolled"] is False

    # 5. Simulate voice template enrolled
    asyncio.run(VoiceTemplateRepository.save_template(user_id, {
        "speaker_model": "ECAPA-TDNN",
        "embedding": [0.02] * 192
    }))

    # 6. Returning-user login -> onboarding_step should be None (fully enrolled, no re-enrollment required)
    login_res3 = client.post("/api/auth/login", json={"email": user_email, "password": pwd})
    assert login_res3.status_code == 200
    d3 = login_res3.json()
    assert d3["onboarding_step"] is None
    assert d3["face_enrolled"] is True
    assert d3["voice_enrolled"] is True


def test_consent_withdrawal_and_biometric_purge(client):
    """
    Requirement 4, 7 & 10: Right-to-be-Forgotten: Purges face & voice AEAD templates,
    revokes consent, and issues an immutable cryptographic erasure digest.
    """
    purge_user = f"purge_user_{int(time.time())}@enterprise.sec"
    reg = client.post("/api/auth/register", json={
        "name": "Purge Subject",
        "email": purge_user,
        "password": "Password123!",
        "consent_biometrics": True
    })
    user_id = reg.json()["user_id"]

    import asyncio
    asyncio.run(FaceTemplateRepository.save_template(user_id, {"embedding": [0.1] * 512}))
    asyncio.run(VoiceTemplateRepository.save_template(user_id, {"embedding": [0.1] * 192}))

    # Execute Right-to-be-Forgotten purge
    purge_res = client.delete("/api/v1/privacy/biometrics", params={"user_id": user_id, "requester_id": "self"})
    assert purge_res.status_code == 200
    purge_data = purge_res.json()
    assert purge_data["success"] is True
    assert purge_data["status"] == "PURGED"
    assert purge_data["face_template_deleted"] is True
    assert purge_data["voice_template_deleted"] is True
    assert "deletion_receipt_hash" in purge_data

    # Verify templates are gone
    face_check = asyncio.run(FaceTemplateRepository.get_template_by_user_id(user_id))
    voice_check = asyncio.run(VoiceTemplateRepository.get_template_by_user_id(user_id))
    assert face_check is None
    assert voice_check is None

    # Verify consent is revoked
    consent_check = asyncio.run(ConsentRepository.get_consent(user_id))
    assert consent_check is None  # Active consent revoked
