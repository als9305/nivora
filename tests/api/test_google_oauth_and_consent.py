"""
Tests for Google OAuth 2.0 / OpenID Connect, Duplicate Account Prevention,
Biometric Consent Management, and Enrollment State Machine.
"""

import asyncio
import pytest
import time
import uuid
from types import SimpleNamespace
from fastapi.testclient import TestClient
from backend.app.main import app
from app.config import settings
from app.routes import auth as auth_routes
from app.database import mongodb
from app.services.email_delivery_service import EmailDeliveryService
from app.database.repositories import (
    UserRepository,
    ConsentRepository,
    FaceTemplateRepository,
    VoiceTemplateRepository
)
from app.utils.security import verify_password


@pytest.fixture
def client():
    return TestClient(app)

_DELIVERED_EMAILS = []


@pytest.fixture(autouse=True)
def configured_external_providers(monkeypatch):
    _DELIVERED_EMAILS.clear()
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "test-google-client-id")
    monkeypatch.setattr(EmailDeliveryService, "is_configured", staticmethod(lambda: True))

    async def capture_email(recipient, subject, body):
        _DELIVERED_EMAILS.append({"recipient": recipient, "subject": subject, "body": body})

    monkeypatch.setattr(EmailDeliveryService, "send_security_email", staticmethod(capture_email))


def _confirm_registration(client, email):
    message = next(
        item for item in reversed(_DELIVERED_EMAILS)
        if item["recipient"] == email and item["subject"] == "Verify your NIVORA account"
    )
    token = message["body"].split("Token: ", 1)[1].splitlines()[0]
    return client.post("/api/auth/email/verification/confirm", json={"token": token})


def _reset_password(client, email, password):
    requested = client.post("/api/auth/password-reset/request", json={"email": email})
    assert requested.status_code == 200
    message = next(
        item for item in reversed(_DELIVERED_EMAILS)
        if item["recipient"] == email and item["subject"] == "Reset your NIVORA password"
    )
    token = message["body"].split("Token: ", 1)[1].splitlines()[0]
    return client.post("/api/auth/password-reset/confirm", json={
        "token": token,
        "password": password,
    })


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


def test_google_oauth_verify_new_user_and_duplicate_prevention(client, monkeypatch):
    """
    Requirement 1 & 2: Validates token, creates new user, prevents duplicate accounts,
    and returns correct initial enrollment state.
    """
    # 1. Start OAuth session
    sess_res = client.get("/api/auth/google/session")
    session = sess_res.json()
    state = session["state"]
    nonce = session["nonce"]

    # 2. Verify a Google token accepted by the test-only provider verifier.
    test_id = f"test_google_{int(time.time())}"
    token_str = f"test-google-token-{test_id}"
    claims = {
        "aud": settings.GOOGLE_CLIENT_ID,
        "sub": f"google-sub-{test_id}",
        "email": f"{test_id}@example.test",
        "email_verified": True,
        "iss": "https://accounts.google.com",
        "exp": int(time.time()) + 3600,
        "nonce": nonce,
        "name": "Verified Google User",
    }

    async def verify_google_for_test(_token):
        return dict(claims)

    monkeypatch.setattr(auth_routes, "_verify_google_id_token", verify_google_for_test)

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
    claims["nonce"] = session2["nonce"]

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
    assert res_data["token"] != ""
    assert "mock_google_token" not in res_data["token"]


def test_google_linking_pending_password_account_requires_secure_recovery(client, monkeypatch):
    email = f"pending-link-{int(time.time() * 1000)}@example.test"
    password = "AttackerChosenPassword!123"
    registered = client.post("/api/auth/register", json={
        "name": "Pending Password Account",
        "email": email,
        "password": password,
        "consent_biometrics": True,
        "face_embedding": [0.1] * 512,
        "voice_embedding": [0.2] * 192,
    })
    assert registered.status_code == 200
    user_id = registered.json()["user_id"]
    assert asyncio.run(FaceTemplateRepository.get_template_by_user_id(user_id)) is None
    assert asyncio.run(VoiceTemplateRepository.get_template_by_user_id(user_id)) is None

    session = client.get("/api/auth/google/session").json()
    claims = {
        "aud": settings.GOOGLE_CLIENT_ID,
        "sub": f"google-sub-{user_id}",
        "email": email,
        "email_verified": True,
        "iss": "https://accounts.google.com",
        "exp": int(time.time()) + 3600,
        "nonce": session["nonce"],
        "name": "Verified Google User",
    }

    async def verify_google_for_test(_token):
        return dict(claims)

    monkeypatch.setattr(auth_routes, "_verify_google_id_token", verify_google_for_test)
    link_attempt = client.post("/api/auth/google/verify-token", json={
        "id_token": "verified-google-token",
        "state": session["state"],
        "nonce": session["nonce"],
    })
    assert link_attempt.status_code == 409
    assert link_attempt.json()["detail"]["error_code"] == "PASSWORD_RESET_REQUIRED"
    pending_user = asyncio.run(UserRepository.get_by_id(user_id))
    assert pending_user["email_verified"] is True
    assert pending_user["google_link_pending"] is True
    assert pending_user.get("google_sub") is None
    assert pending_user["consent_biometrics"] is False
    assert not verify_password(password, pending_user["password_hash"])
    assert asyncio.run(FaceTemplateRepository.get_template_by_user_id(user_id)) is None
    assert asyncio.run(VoiceTemplateRepository.get_template_by_user_id(user_id)) is None
    assert "token" not in link_attempt.text

    replay = client.post("/api/auth/google/verify-token", json={
        "id_token": "verified-google-token",
        "state": session["state"],
        "nonce": session["nonce"],
    })
    assert replay.status_code == 400
    assert replay.json()["detail"]["error_code"] == "INVALID_STATE"

    reset_requested = client.post("/api/auth/password-reset/request", json={"email": email})
    assert reset_requested.status_code == 200
    reset_token = next(
        message["body"].split("Token: ", 1)[1].splitlines()[0]
        for message in reversed(_DELIVERED_EMAILS)
        if message["subject"] == "Reset your NIVORA password"
    )
    reset = client.post("/api/auth/password-reset/confirm", json={
        "token": reset_token,
        "password": "OwnerResetPassword!456",
    })
    assert reset.status_code == 200
    recovered_user = asyncio.run(UserRepository.get_by_id(user_id))
    assert recovered_user["google_link_pending"] is False
    assert recovered_user["password_reset_required"] is False
    assert verify_password("OwnerResetPassword!456", recovered_user["password_hash"])

    second_session = client.get("/api/auth/google/session").json()
    claims["nonce"] = second_session["nonce"]
    linked = client.post("/api/auth/google/verify-token", json={
        "id_token": "verified-google-token",
        "state": second_session["state"],
        "nonce": second_session["nonce"],
    })
    assert linked.status_code == 200
    assert linked.json()["user_id"] == user_id
    assert asyncio.run(UserRepository.get_by_id(user_id))["google_sub"] == claims["sub"]


def test_google_cannot_link_verified_account_until_owner_resets_password(client, monkeypatch):
    email = f"verified-link-{uuid.uuid4().hex}@example.test"
    password = "AttackerChosenPassword!123"
    registered = client.post("/api/auth/register", json={
        "name": "Pending Link User",
        "email": email,
        "password": password,
    })
    assert registered.status_code == 200
    user_id = registered.json()["user_id"]
    assert _confirm_registration(client, email).status_code == 200

    session = client.get("/api/auth/google/session").json()
    claims = {
        "aud": settings.GOOGLE_CLIENT_ID,
        "sub": f"google-sub-{user_id}",
        "email": email,
        "email_verified": True,
        "iss": "https://accounts.google.com",
        "exp": int(time.time()) + 3600,
        "nonce": session["nonce"],
        "name": "Verified Google User",
    }

    async def verify_google_for_test(_token):
        return dict(claims)

    monkeypatch.setattr(auth_routes, "_verify_google_id_token", verify_google_for_test)
    link_attempt = client.post("/api/auth/google/verify-token", json={
        "id_token": "verified-google-token",
        "state": session["state"],
        "nonce": session["nonce"],
    })
    assert link_attempt.status_code == 409
    assert link_attempt.json()["detail"]["error_code"] == "PASSWORD_RESET_REQUIRED"
    pending_user = asyncio.run(UserRepository.get_by_id(user_id))
    assert pending_user["email_verified"] is True
    assert pending_user["password_reset_required"] is True
    assert pending_user.get("google_sub") is None
    assert "token" not in link_attempt.text

    reset = _reset_password(client, email, "EmailOwnerPassword!456")
    assert reset.status_code == 200
    retry_session = client.get("/api/auth/google/session").json()
    claims["nonce"] = retry_session["nonce"]
    linked = client.post("/api/auth/google/verify-token", json={
        "id_token": "verified-google-token",
        "state": retry_session["state"],
        "nonce": retry_session["nonce"],
    })
    assert linked.status_code == 200
    assert linked.json()["user_id"] == user_id
    assert asyncio.run(UserRepository.get_by_id(user_id))["google_sub"] == claims["sub"]


@pytest.mark.parametrize(
    ("repository", "collection_name", "expected_error"),
    [
        (FaceTemplateRepository, "face_templates", "persisted face template"),
        (VoiceTemplateRepository, "voice_templates", "persisted voice template"),
    ],
)
def test_template_deletion_fails_closed_on_database_errors(
    monkeypatch, repository, collection_name, expected_error
):
    class FailingCollection:
        async def delete_one(self, _query):
            raise OSError("database unavailable")

    monkeypatch.setattr(mongodb, "is_mongodb_connected", True)
    monkeypatch.setattr(
        mongodb,
        "db",
        SimpleNamespace(**{collection_name: FailingCollection()}),
    )
    with pytest.raises(RuntimeError, match=expected_error):
        asyncio.run(repository.delete_template(f"cleanup-{time.time_ns()}"))


def test_mock_google_token_is_sent_to_google_verifier_and_rejected(client, monkeypatch):
    session = client.get("/api/auth/google/session").json()
    requested = {}

    class RejectingGoogleClient:
        def __init__(self, timeout):
            self.timeout = timeout

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def get(self, url, params):
            requested.update({"url": url, "params": params})
            return type("Response", (), {"status_code": 400})()

    monkeypatch.setattr(auth_routes.httpx, "AsyncClient", RejectingGoogleClient)
    response = client.post("/api/auth/google/verify-token", json={
        "id_token": "mock_google_token_victim",
        "state": session["state"],
        "nonce": session["nonce"],
    })
    assert response.status_code == 401
    assert requested["url"] == "https://oauth2.googleapis.com/tokeninfo"
    assert requested["params"]["id_token"] == "mock_google_token_victim"


def test_google_oauth_csrf_state_validation(client):
    """
    Requirement 1: Enforces anti-CSRF state validation. Rejects invalid or expired state.
    """
    res = client.post("/api/auth/google/verify-token", json={
        "id_token": "invalid-google-token",
        "state": "invalid_forged_oauth_state_12345",
        "nonce": "nonce",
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
    assert _confirm_registration(client, reg_email).status_code == 200
    assert _reset_password(client, reg_email, "SecurePassword123!").status_code == 200
    login_res = client.post("/api/auth/login", json={
        "email": reg_email,
        "password": "SecurePassword123!",
    })
    assert login_res.status_code == 200
    headers = {"Authorization": f"Bearer {login_res.json()['token']}"}

    # Verify consent status via Privacy API
    consent_res = client.get(
        "/api/v1/privacy/consent",
        params={"user_id": user_id},
        headers=headers,
    )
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
    assert _confirm_registration(client, user_email).status_code == 200
    assert _reset_password(client, user_email, pwd).status_code == 200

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
    assert _confirm_registration(client, purge_user).status_code == 200
    assert _reset_password(client, purge_user, "Password123!").status_code == 200
    login_res = client.post("/api/auth/login", json={
        "email": purge_user,
        "password": "Password123!",
    })
    assert login_res.status_code == 200
    headers = {"Authorization": f"Bearer {login_res.json()['token']}"}

    import asyncio
    asyncio.run(FaceTemplateRepository.save_template(user_id, {"embedding": [0.1] * 512}))
    asyncio.run(VoiceTemplateRepository.save_template(user_id, {"embedding": [0.1] * 192}))

    # Execute Right-to-be-Forgotten purge
    purge_res = client.delete(
        "/api/v1/privacy/biometrics",
        params={"user_id": user_id, "requester_id": "self"},
        headers=headers,
    )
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
