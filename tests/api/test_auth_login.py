"""Credential login regression tests for the production auth route."""

import uuid
import sys
import types
import time
import asyncio
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock

from fastapi import APIRouter, FastAPI
import pytest
from fastapi.testclient import TestClient

_MISSING_MODULE = object()
_PREVIOUS_STUB_MODULES = {}


def _install_test_module(name, module):
    _PREVIOUS_STUB_MODULES.setdefault(name, sys.modules.get(name, _MISSING_MODULE))
    sys.modules[name] = module


import api.routes as _api_routes

_API_ROUTE_NAMES = ("deepfake", "liveness", "multimodal", "face", "voice")
_PREVIOUS_API_ROUTE_MODULES = {
    name: sys.modules.get(f"api.routes.{name}", _MISSING_MODULE)
    for name in _API_ROUTE_NAMES
}

model_loader = types.ModuleType("app.ml.model_loader")
model_loader.models = types.SimpleNamespace(load_all_models=lambda: None)
_install_test_module("app.ml.model_loader", model_loader)

for route_name in (
    "api.routes.deepfake",
    "api.routes.liveness",
    "api.routes.multimodal",
):
    route_module = types.ModuleType(route_name)
    route_module.router = APIRouter()
    _install_test_module(route_name, route_module)

class StubVoiceSessionManager:
    sessions = {}

    @classmethod
    def create_session(cls, user_id=None, purpose="VERIFY", ttl_seconds=300, integration_request_id=None):
        session_id = f"test-session-{uuid.uuid4().hex}"
        session = {
            "session_id": session_id,
            "user_id": user_id,
            "purpose": purpose,
            "challenge_phrase": "Green river table",
            "created_at": time.time(),
            "expires_at": time.time() + ttl_seconds,
            "expires_in": ttl_seconds,
            "duration_seconds": ttl_seconds,
            "consumed": False,
            "is_expired": False,
            "integration_request_id": integration_request_id,
        }
        cls.sessions[session_id] = session
        return session

    @classmethod
    def get_session_status(cls, session_id):
        session = cls.sessions.get(session_id)
        if not session:
            return {"exists": False, "status": "NOT_FOUND", "remaining_seconds": 0.0, "is_expired": True}
        return {
            "exists": True,
            "session_id": session_id,
            "user_id": session["user_id"],
            "created_at": session["created_at"],
            "expires_at": session["expires_at"],
            "duration_seconds": session["duration_seconds"],
            "remaining_seconds": max(0.0, session["expires_at"] - time.time()),
            "is_expired": session["expires_at"] <= time.time(),
            "consumed": session["consumed"],
            "fusion_consumed": False,
            "status": "ACTIVE",
            "challenge_phrase": session["challenge_phrase"],
            "integration_request_id": session["integration_request_id"],
        }

    @classmethod
    def expire_session(cls, session_id):
        session = cls.sessions.get(session_id)
        if not session:
            return False
        session["expires_at"] = time.time() - 1
        session["is_expired"] = True
        return True

    get_session_evidence = staticmethod(lambda *_args: None)
    consume_voice_evidence_for_fusion = staticmethod(lambda *_args: (None, "SESSION_NOT_FOUND"))


voice_service_module = types.ModuleType("app.services.voice_service")
voice_service_module.VoiceSessionManager = StubVoiceSessionManager
voice_service_module.VoiceService = types.SimpleNamespace(verify_voice=None)
_install_test_module("app.services.voice_service", voice_service_module)
for service_module, service_name in (
    ("app.services.face_service", "FaceService"),
    ("app.services.liveness_service", "LivenessService"),
    ("app.services.deepfake_service", "DeepfakeService"),
):
    module = types.ModuleType(service_module)
    setattr(module, service_name, types.SimpleNamespace())
    _install_test_module(service_module, module)

explanation_module = types.ModuleType("app.services.explanation_service")

class StubExplanationService:
    @staticmethod
    async def generate_explanation(*_args):
        return "Test explanation"

explanation_module.ExplanationService = StubExplanationService
_install_test_module("app.services.explanation_service", explanation_module)

for route_name in ("face", "voice"):
    sys.modules.pop(f"api.routes.{route_name}", None)
    if hasattr(_api_routes, route_name):
        delattr(_api_routes, route_name)

try:
    from api.routes import face, voice
    from app.routes import auth, auth_session, verification
finally:
    for module_name, previous_module in _PREVIOUS_STUB_MODULES.items():
        if previous_module is _MISSING_MODULE:
            sys.modules.pop(module_name, None)
        else:
            sys.modules[module_name] = previous_module
    for route_name, previous_module in _PREVIOUS_API_ROUTE_MODULES.items():
        module_name = f"api.routes.{route_name}"
        current_module = sys.modules.get(module_name)
        if previous_module is _MISSING_MODULE:
            sys.modules.pop(module_name, None)
            if hasattr(_api_routes, route_name) and getattr(_api_routes, route_name) is current_module:
                delattr(_api_routes, route_name)
        else:
            sys.modules[module_name] = previous_module
            setattr(_api_routes, route_name, previous_module)

from app.services.email_delivery_service import EmailDeliveryService
from app.database import mongodb
from app.database.repositories import (
    AuthLifecycleRepository,
    FaceTemplateRepository,
    UserRepository,
    VoiceTemplateRepository,
)
from app.config import settings
from app.utils.security import create_pre_auth_token, decode_pre_auth_token
from app.services.authentication_lifecycle_service import AuthenticationLifecycleService


app = FastAPI()
app.include_router(auth.router)
app.include_router(auth_session.router)
app.include_router(verification.router)
app.include_router(face.router)
app.include_router(voice.router)
client = TestClient(app)
_DELIVERED_EMAILS = []


@pytest.fixture(autouse=True)
def configured_test_email(monkeypatch):
    _DELIVERED_EMAILS.clear()
    monkeypatch.setattr(EmailDeliveryService, "is_configured", staticmethod(lambda: True))

    async def capture_email(recipient, subject, body):
        _DELIVERED_EMAILS.append({"recipient": recipient, "subject": subject, "body": body})

    monkeypatch.setattr(EmailDeliveryService, "send_security_email", staticmethod(capture_email))


def _email_token(subject):
    email = next(message for message in reversed(_DELIVERED_EMAILS) if message["subject"] == subject)
    return email["body"].split("Token: ", 1)[1].splitlines()[0]


def _reset_password(email, password):
    requested = client.post("/api/auth/password-reset/request", json={"email": email})
    assert requested.status_code == 200
    reset = client.post("/api/auth/password-reset/confirm", json={
        "token": _email_token("Reset your NIVORA password"),
        "password": password,
    })
    assert reset.status_code == 200


def _verify_email(email, password=None):
    response = client.post(
        "/api/auth/email/verification/confirm",
        json={"token": _email_token("Verify your NIVORA account")},
    )
    assert response.status_code == 200
    assert response.json()["success"] is True
    if password is not None:
        _reset_password(email, password)


def test_register_then_login_uses_same_password_hash_and_user_store():
    email = f"login-{uuid.uuid4().hex}@example.test"
    password = "CorrectHorseBatteryStaple!42"

    registered = client.post("/api/auth/register", json={
        "name": "Login Test",
        "email": email,
        "password": password,
    })
    assert registered.status_code == 200
    user_id = registered.json()["user_id"]
    _verify_email(email, password)

    logged_in = client.post("/api/auth/login", json={"email": email, "password": password})
    assert logged_in.status_code == 200
    body = logged_in.json()
    assert body["success"] is True
    assert body["user_id"] == user_id
    assert body["email"] == email
    assert decode_pre_auth_token(body["token"])["sub"] == user_id
    assert body["requires_biometrics"] is True


def test_login_rejects_wrong_password_and_unknown_user_without_session():
    email = f"login-{uuid.uuid4().hex}@example.test"
    password = "CorrectHorseBatteryStaple!42"
    client.post("/api/auth/register", json={"name": "Login Test", "email": email, "password": password})

    wrong_password = client.post("/api/auth/login", json={"email": email, "password": "incorrect"})
    assert wrong_password.status_code == 401
    assert wrong_password.json()["detail"]["message"] == "Invalid email or password."

    unknown = client.post("/api/auth/login", json={"email": f"missing-{uuid.uuid4().hex}@example.test", "password": password})
    assert unknown.status_code == 401
    assert unknown.json()["detail"]["message"] == "Invalid email or password."


def test_login_rejects_empty_fields_with_validation_error():
    response = client.post("/api/auth/login", json={"email": "", "password": ""})
    assert response.status_code == 422


def test_registration_requires_real_credentials_and_does_not_activate_duplicates():
    missing = client.post("/api/auth/register", json={})
    assert missing.status_code == 422

    email = f"duplicate-{uuid.uuid4().hex}@example.test"
    payload = {"name": "Duplicate Test", "email": email, "password": "CorrectHorseBatteryStaple!42"}
    assert client.post("/api/auth/register", json=payload).status_code == 200
    duplicate = client.post("/api/auth/register", json=payload)
    assert duplicate.status_code == 409


def test_registration_normalizes_email_and_login_requires_verification():
    email = f"  Lifecycle-{uuid.uuid4().hex}@Example.test "
    registered = client.post("/api/auth/register", json={
        "name": "Lifecycle User",
        "email": email,
        "password": "LongEnoughPassword!123",
    })
    assert registered.status_code == 200
    normalized_email = email.strip().casefold()
    assert registered.json()["email"] == normalized_email
    unverified_login = client.post("/api/auth/login", json={
        "email": normalized_email,
        "password": "LongEnoughPassword!123",
    })
    assert unverified_login.status_code == 403
    assert unverified_login.json()["detail"]["error_code"] == "EMAIL_NOT_VERIFIED"
    assert "token" not in unverified_login.json()

    _verify_email(normalized_email, "LongEnoughPassword!123")
    verified_login = client.post("/api/auth/login", json={
        "email": normalized_email,
        "password": "LongEnoughPassword!123",
    })
    assert verified_login.status_code == 200
    assert decode_pre_auth_token(verified_login.json()["token"]) is not None


def test_email_confirmation_cannot_activate_attacker_selected_credentials_or_biometrics():
    email = f"takeover-{uuid.uuid4().hex}@example.test"
    attacker_password = "AttackerChosenPassword!123"
    registered = client.post("/api/auth/register", json={
        "name": "Pending User",
        "email": email,
        "password": attacker_password,
        "consent_biometrics": True,
        "face_embedding": [0.1] * 512,
        "voice_embedding": [0.2] * 192,
    })
    assert registered.status_code == 200
    user_id = registered.json()["user_id"]
    assert "reset your password" in registered.json()["message"].lower()
    assert asyncio.run(FaceTemplateRepository.get_template_by_user_id(user_id)) is None
    assert asyncio.run(VoiceTemplateRepository.get_template_by_user_id(user_id)) is None

    pending_token = asyncio.run(
        AuthenticationLifecycleService.issue_pre_auth_token(user_id, email)
    )
    pending_headers = {"Authorization": f"Bearer {pending_token}"}
    enrollment = client.post(
        "/api/v1/face/enroll",
        json={"user_id": user_id, "images_base64": ["unverified-image"]},
        headers=pending_headers,
    )
    assert enrollment.status_code == 401
    biometric_verification = client.post(
        "/api/v1/face/verify",
        json={"user_id": user_id, "image_base64": "unverified-image"},
        headers=pending_headers,
    )
    assert biometric_verification.status_code == 401
    access = client.post(
        "/api/auth/authenticate",
        headers=pending_headers,
        json={
            "user_id": user_id,
            "email": email,
            "session_id": "unverified-session",
            "face_score": 1.0,
            "liveness_score": 1.0,
            "deepfake_probability": 0.0,
            "voice_similarity": 1.0,
            "voice_spoof_probability": 0.0,
        },
    )
    assert access.status_code == 401

    _verify_email(email)
    user = asyncio.run(UserRepository.get_by_id(user_id))
    assert user["email_verified"] is True
    assert user["password_reset_required"] is True
    assert asyncio.run(FaceTemplateRepository.get_template_by_user_id(user_id)) is None
    assert asyncio.run(VoiceTemplateRepository.get_template_by_user_id(user_id)) is None
    login = client.post("/api/auth/login", json={"email": email, "password": attacker_password})
    assert login.status_code == 403
    assert login.json()["detail"]["error_code"] == "PASSWORD_RESET_REQUIRED"

    _reset_password(email, "EmailOwnerChosenPassword!456")
    assert client.post("/api/auth/login", json={"email": email, "password": attacker_password}).status_code == 401
    owner_login = client.post("/api/auth/login", json={
        "email": email,
        "password": "EmailOwnerChosenPassword!456",
    })
    assert owner_login.status_code == 200
    assert decode_pre_auth_token(owner_login.json()["token"])["sub"] == user_id


def test_password_reset_token_is_expiring_single_use_and_revokes_sessions():
    email = f"reset-{uuid.uuid4().hex}@example.test"
    password = "OriginalPassword!123"
    registration = client.post("/api/auth/register", json={
        "name": "Reset User",
        "email": email,
        "password": password,
    })
    assert registration.status_code == 200
    _verify_email(email, password)
    login = client.post("/api/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200
    pre_auth_token = login.json()["token"]

    reset_requested = client.post("/api/auth/password-reset/request", json={"email": email})
    assert reset_requested.status_code == 200
    assert "token" not in reset_requested.text
    reset_token = _email_token("Reset your NIVORA password")
    reset = client.post("/api/auth/password-reset/confirm", json={
        "token": reset_token,
        "password": "ChangedPassword!456",
    })
    assert reset.status_code == 200
    assert asyncio.run(
        AuthenticationLifecycleService.validate_pre_auth_token(pre_auth_token)
    ) is None
    user_id = registration.json()["user_id"]
    revoked_headers = {"Authorization": f"Bearer {pre_auth_token}"}
    revoked_enrollment = client.post(
        "/api/v1/face/enroll",
        json={"user_id": user_id, "images_base64": ["frame"]},
        headers=revoked_headers,
    )
    assert revoked_enrollment.status_code == 401
    revoked_verification = client.post(
        "/api/v1/face/verify",
        json={"user_id": user_id, "image_base64": "frame"},
        headers=revoked_headers,
    )
    assert revoked_verification.status_code == 401
    revoked_authentication = client.post(
        "/api/auth/authenticate",
        headers=revoked_headers,
        json={
            "user_id": user_id,
            "email": email,
            "session_id": "revoked-session",
            "face_score": 1.0,
            "liveness_score": 1.0,
            "deepfake_probability": 0.0,
            "voice_similarity": 1.0,
            "voice_spoof_probability": 0.0,
        },
    )
    assert revoked_authentication.status_code == 401
    assert "token" not in revoked_authentication.text
    replay = client.post("/api/auth/password-reset/confirm", json={
        "token": reset_token,
        "password": "AnotherPassword!789",
    })
    assert replay.status_code == 400
    assert client.post("/api/auth/login", json={"email": email, "password": password}).status_code == 401
    assert client.post("/api/auth/login", json={"email": email, "password": "ChangedPassword!456"}).status_code == 200


def test_client_supplied_biometric_scores_do_not_grant_access(monkeypatch):
    email = f"biometric-{uuid.uuid4().hex}@example.test"
    client.post("/api/auth/register", json={
        "name": "Biometric User",
        "email": email,
        "password": "BiometricPassword!123",
    })
    _verify_email(email, "BiometricPassword!123")
    login = client.post("/api/auth/login", json={
        "email": email,
        "password": "BiometricPassword!123",
    })
    pre_auth_token = login.json()["token"]
    response = client.post(
        "/api/auth/authenticate",
        headers={"Authorization": f"Bearer {pre_auth_token}"},
        json={
            "user_id": login.json()["user_id"],
            "email": email,
            "session_id": "missing-session",
            "face_score": 1.0,
            "liveness_score": 1.0,
            "deepfake_probability": 0.0,
            "voice_similarity": 1.0,
            "voice_spoof_probability": 0.0,
        },
    )
    assert response.status_code == 401
    assert response.json()["detail"]["error_code"] == "BIOMETRIC_EVIDENCE_REQUIRED"


def test_session_signal_contract_accepts_only_live_service_verdicts():
    valid_session = {
        "face_evidence": {"matched": True, "face_score": 0.99},
        "liveness_evidence": {"success": True, "liveness": "LIVE", "score": 0.91},
        "deepfake_evidence": {"success": True, "deepfake_probability": 0.01, "model_mode": "deepqshield_v1"},
        "voice_evidence": {
            "success": True,
            "final_verdict": "AUTHENTICATED",
            "phrase_match": "MATCHED",
            "voice_similarity": 0.99,
            "voice_spoof_probability": 0.01,
        },
    }
    signals = verification._session_signals(valid_session)
    assert signals is not None
    assert signals["liveness_score"] == 0.91

    valid_session["liveness_evidence"] = {
        "success": True,
        "liveness": "INSUFFICIENT_EVIDENCE",
        "score": 1.0,
    }
    assert verification._session_signals(valid_session) is None


def test_unavailable_liveness_cannot_issue_authentication_or_step_up_tokens(monkeypatch):
    email = f"liveness-unavailable-{uuid.uuid4().hex}@example.test"
    user_id = asyncio.run(UserRepository.create_user({
        "name": "Unavailable Liveness User",
        "email": email,
        "email_verified": True,
        "consent_biometrics": True,
    }))
    pre_auth_token = asyncio.run(
        AuthenticationLifecycleService.issue_pre_auth_token(user_id, email)
    )
    session_id = f"unavailable-liveness-{uuid.uuid4().hex}"
    session = {
        "face_evidence": {"matched": True, "face_score": 0.99},
        "liveness_evidence": {
            "success": False,
            "liveness": "INSUFFICIENT_EVIDENCE",
            "score": 0.0,
            "error_code": "LIVENESS_MODEL_UNAVAILABLE",
        },
        "deepfake_evidence": {
            "success": True,
            "deepfake_probability": 0.01,
            "model_mode": "deepqshield_v1",
        },
        "voice_evidence": {
            "success": True,
            "final_verdict": "AUTHENTICATED",
            "phrase_match": "MATCHED",
            "voice_similarity": 0.99,
            "voice_spoof_probability": 0.01,
        },
    }
    monkeypatch.setattr(
        verification.VoiceSessionManager,
        "get_session_evidence",
        staticmethod(lambda _session_id, _user_id: session),
    )
    issue_access_session = AsyncMock(
        side_effect=AssertionError("Unavailable liveness must not issue an access token.")
    )
    monkeypatch.setattr(
        AuthenticationLifecycleService,
        "issue_access_session",
        issue_access_session,
    )
    headers = {"Authorization": f"Bearer {pre_auth_token}"}

    authentication = client.post(
        "/api/auth/authenticate",
        headers=headers,
        json={
            "user_id": user_id,
            "email": email,
            "session_id": session_id,
            "face_score": 0.99,
            "liveness_score": 0.99,
            "deepfake_probability": 0.01,
            "voice_similarity": 0.99,
            "voice_spoof_probability": 0.01,
        },
    )
    assert authentication.status_code == 401
    assert authentication.json()["detail"]["error_code"] == "BIOMETRIC_EVIDENCE_REQUIRED"
    assert "token" not in authentication.json()

    step_up = client.post(
        "/api/auth/step-up",
        headers=headers,
        json={"user_id": user_id, "session_id": session_id, "otp_code": "123456"},
    )
    assert step_up.status_code == 401
    assert step_up.json()["detail"]["error_code"] == "STEP_UP_NOT_REQUIRED"
    assert "token" not in step_up.json()
    issue_access_session.assert_not_awaited()


def test_access_token_is_issued_only_after_bound_biometrics_and_logout_revokes_it(monkeypatch):
    email = f"verified-{uuid.uuid4().hex}@example.test"
    password = "VerifiedPassword!123"
    client.post("/api/auth/register", json={
        "name": "Verified User",
        "email": email,
        "password": password,
    })
    _verify_email(email, password)
    login = client.post("/api/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200
    user_id = login.json()["user_id"]
    pre_auth_token = login.json()["token"]
    session_id = f"auth-session-{uuid.uuid4().hex}"
    session = {
        "user_id": user_id,
        "expires_at": 4_102_444_800,
        "face_evidence": {"matched": True, "face_score": 0.99},
        "liveness_evidence": {"success": True, "liveness": "LIVE", "score": 0.99},
        "deepfake_evidence": {"success": True, "deepfake_probability": 0.01, "model_mode": "deepqshield_v1"},
        "voice_evidence": {
            "success": True,
            "final_verdict": "AUTHENTICATED",
            "phrase_match": "MATCHED",
            "voice_similarity": 0.99,
            "voice_spoof_probability": 0.01,
        },
    }
    monkeypatch.setattr(
        verification.VoiceSessionManager,
        "get_session_evidence",
        staticmethod(lambda _session_id, _user_id: dict(session)),
    )
    monkeypatch.setattr(
        verification.VoiceSessionManager,
        "consume_voice_evidence_for_fusion",
        staticmethod(lambda _session_id, _user_id: (session["voice_evidence"], None)),
    )

    authenticated = client.post(
        "/api/auth/authenticate",
        headers={"Authorization": f"Bearer {pre_auth_token}"},
        json={
            "user_id": user_id,
            "email": email,
            "session_id": session_id,
            "face_score": 0.0,
            "liveness_score": 0.0,
            "deepfake_probability": 1.0,
            "voice_similarity": 0.0,
            "voice_spoof_probability": 1.0,
        },
    )
    assert authenticated.status_code == 200
    result = authenticated.json()
    assert result["decision"] == "ALLOW"
    assert result["token"]

    logout = client.post("/api/auth/logout", headers={"Authorization": f"Bearer {result['token']}"})
    assert logout.status_code == 200
    replayed_session = client.post("/api/auth/logout", headers={"Authorization": f"Bearer {result['token']}"})
    assert replayed_session.status_code == 401


def test_authentication_session_requires_matching_pre_auth_identity():
    assert client.post("/api/v1/auth-session/start", json={}).status_code == 401
    email = f"session-owner-{uuid.uuid4().hex}@example.test"
    password = "SessionPassword!123"
    registration = client.post("/api/auth/register", json={
        "name": "Session Owner",
        "email": email,
        "password": password,
    })
    assert registration.status_code == 200
    _verify_email(email, password)
    user_id = registration.json()["user_id"]
    token = client.post("/api/auth/login", json={"email": email, "password": password}).json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    started = client.post("/api/v1/auth-session/start", json={
        "user_id": user_id,
        "ttl_seconds": 900,
    }, headers=headers)
    assert started.status_code == 200
    session_id = started.json()["session_id"]
    assert started.json()["duration_seconds"] == 300

    status_result = client.get(f"/api/v1/auth-session/{session_id}/status", headers=headers)
    assert status_result.status_code == 200
    assert "challenge_phrase" not in status_result.json()

    other_email = f"session-other-{uuid.uuid4().hex}@example.test"
    client.post("/api/auth/register", json={
        "name": "Other Session User",
        "email": other_email,
        "password": password,
    })
    _verify_email(other_email, password)
    other_user_token = client.post(
        "/api/auth/login",
        json={"email": other_email, "password": password},
    ).json()["token"]
    other_headers = {"Authorization": f"Bearer {other_user_token}"}
    assert client.get(
        f"/api/v1/auth-session/{session_id}/status",
        headers=other_headers,
    ).status_code == 403


def test_biometric_enrollment_requires_matching_pre_auth_and_consent(monkeypatch):
    email = f"enrollment-{uuid.uuid4().hex}@example.test"
    password = "EnrollmentPassword!123"
    registered = client.post("/api/auth/register", json={
        "name": "Enrollment User",
        "email": email,
        "password": password,
        "consent_biometrics": True,
    })
    assert registered.status_code == 200
    _verify_email(email, password)
    user_id = registered.json()["user_id"]
    token = client.post("/api/auth/login", json={"email": email, "password": password}).json()["token"]
    payload = {"user_id": user_id, "images_base64": ["test-image"]}

    assert client.post("/api/v1/face/enroll", json=payload).status_code == 401
    legacy_verify = client.post("/api/auth/face-verify", json={
        "user_id": user_id,
        "image_base64": "test-image",
    })
    assert legacy_verify.status_code == 401
    other_user_token = create_pre_auth_token({"user_id": "different-user", "email": email})
    mismatch = client.post(
        "/api/v1/face/enroll",
        json=payload,
        headers={"Authorization": f"Bearer {other_user_token}"},
    )
    assert mismatch.status_code == 403

    async def enroll_face(_user_id, _images, **_kwargs):
        return {"success": True}

    monkeypatch.setattr(face.FaceService, "enroll_face", enroll_face, raising=False)
    authorized = client.post(
        "/api/v1/face/enroll",
        json=payload,
        headers={"Authorization": f"Bearer {token}"},
    )
    assert authorized.status_code == 200

    no_consent_email = f"no-consent-{uuid.uuid4().hex}@example.test"
    no_consent_registration = client.post("/api/auth/register", json={
        "name": "No Consent User",
        "email": no_consent_email,
        "password": password,
    })
    assert no_consent_registration.status_code == 200
    no_consent_user_id = no_consent_registration.json()["user_id"]
    _verify_email(no_consent_email, password)
    no_consent_token = client.post(
        "/api/auth/login",
        json={"email": no_consent_email, "password": password},
    ).json()["token"]
    no_consent = client.post(
        "/api/v1/face/enroll",
        json={"user_id": no_consent_user_id, "images_base64": ["test-image"]},
        headers={"Authorization": f"Bearer {no_consent_token}"},
    )
    assert no_consent.status_code == 403
    assert no_consent.json()["detail"]["error_code"] == "BIOMETRIC_CONSENT_REQUIRED"

    assert client.post(
        "/api/v1/voice/session/start",
        json={"user_id": user_id, "purpose": "VERIFY"},
    ).status_code == 401


def test_legacy_face_enrollment_rejects_unauthenticated_account_enumeration(monkeypatch):
    email = f"legacy-enrollment-{uuid.uuid4().hex}@example.test"
    registered = client.post("/api/auth/register", json={
        "name": "Legacy Enrollment User",
        "email": email,
        "password": "LegacyEnrollmentPassword!123",
    })
    assert registered.status_code == 200

    async def lookup_must_not_run(_email):
        raise AssertionError("Unauthenticated legacy enrollment must not look up email addresses.")

    monkeypatch.setattr(UserRepository, "get_by_email", lookup_must_not_run)
    known_email = client.post("/api/auth/enroll-face", json={
        "email": email,
        "images_base64": ["frame-1", "frame-2", "frame-3"],
    })
    unknown_email = client.post("/api/auth/enroll-face", json={
        "email": f"missing-{uuid.uuid4().hex}@example.test",
        "images_base64": ["frame-1", "frame-2", "frame-3"],
    })

    assert known_email.status_code == unknown_email.status_code == 401
    assert known_email.json()["detail"] == unknown_email.json()["detail"]


def test_legacy_face_enrollment_requires_identity_and_confirmed_persistence(monkeypatch):
    email = f"legacy-enrollment-{uuid.uuid4().hex}@example.test"
    password = "LegacyEnrollmentPassword!123"
    registered = client.post("/api/auth/register", json={
        "name": "Legacy Enrollment User",
        "email": email,
        "password": password,
        "consent_biometrics": True,
    })
    assert registered.status_code == 200
    _verify_email(email, password)
    user_id = registered.json()["user_id"]
    token = client.post("/api/auth/login", json={"email": email, "password": password}).json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    payload = {
        "user_id": user_id,
        "email": email,
        "images_base64": ["frame-1", "frame-2", "frame-3"],
    }

    async def persist_face(owner_id, images, **_kwargs):
        assert owner_id == user_id
        assert images == payload["images_base64"]
        template_id = await FaceTemplateRepository.save_template(
            owner_id,
            {"model_name": "test-face-model", "embedding": [0.1] * 512},
        )
        return {
            "success": True,
            "enrolled": True,
            "persisted": True,
            "template_id": template_id,
        }

    monkeypatch.setattr(
        "app.services.face_service.FaceService.enroll_face",
        persist_face,
        raising=False,
    )
    mismatched_owner = client.post(
        "/api/auth/enroll-face",
        json={**payload, "user_id": "different-user"},
        headers=headers,
    )
    assert mismatched_owner.status_code == 403

    enrolled = client.post("/api/auth/enroll-face", json=payload, headers=headers)
    assert enrolled.status_code == 200
    assert enrolled.json()["success"] is True
    assert enrolled.json()["persisted"] is True
    stored_template = asyncio.run(FaceTemplateRepository.get_template_by_user_id(user_id))
    assert stored_template is not None
    assert stored_template["template_id"] == enrolled.json()["template_id"]
    assert "encrypted_template" in stored_template
    assert "embedding" not in stored_template

    async def claim_unpersisted_success(_owner_id, _images, **_kwargs):
        return {
            "success": True,
            "enrolled": True,
            "persisted": True,
            "template_id": "not-persisted",
        }

    monkeypatch.setattr(
        "app.services.face_service.FaceService.enroll_face",
        claim_unpersisted_success,
        raising=False,
    )
    unpersisted = client.post("/api/auth/enroll-face", json=payload, headers=headers)
    assert unpersisted.status_code == 503
    assert unpersisted.json()["detail"]["error_code"] == "TEMPLATE_PERSISTENCE_FAILED"

    no_consent_email = f"legacy-no-consent-{uuid.uuid4().hex}@example.test"
    no_consent_registration = client.post("/api/auth/register", json={
        "name": "Legacy Enrollment Without Consent",
        "email": no_consent_email,
        "password": password,
    })
    assert no_consent_registration.status_code == 200
    _verify_email(no_consent_email, password)
    no_consent_token = client.post(
        "/api/auth/login",
        json={"email": no_consent_email, "password": password},
    ).json()["token"]
    no_consent = client.post(
        "/api/auth/enroll-face",
        json={
            "user_id": no_consent_registration.json()["user_id"],
            "images_base64": payload["images_base64"],
        },
        headers={"Authorization": f"Bearer {no_consent_token}"},
    )
    assert no_consent.status_code == 403
    assert no_consent.json()["detail"]["error_code"] == "BIOMETRIC_CONSENT_REQUIRED"


def test_one_time_challenges_expire_and_cannot_be_replayed():
    async def verify_challenge_lifecycle():
        token_hash = uuid.uuid4().hex
        await AuthLifecycleRepository.create_challenge(
            token_hash,
            "test_one_time",
            "user-1",
            datetime.now(timezone.utc) + timedelta(minutes=1),
        )
        assert await AuthLifecycleRepository.consume_challenge(token_hash, "test_one_time") is not None
        assert await AuthLifecycleRepository.consume_challenge(token_hash, "test_one_time") is None

        expired_hash = uuid.uuid4().hex
        await AuthLifecycleRepository.create_challenge(
            expired_hash,
            "test_expired",
            "user-1",
            datetime.now(timezone.utc) - timedelta(seconds=1),
        )
        assert await AuthLifecycleRepository.consume_challenge(expired_hash, "test_expired") is None

    asyncio.run(verify_challenge_lifecycle())


def test_pre_auth_jti_is_bound_to_owner_and_replay_is_rejected():
    async def verify_pre_auth_binding():
        email = f"preauth-{uuid.uuid4().hex}@example.test"
        user_id = await UserRepository.create_user({
            "name": "Pre-auth Owner",
            "email": email,
            "email_verified": True,
        })

        forged_owner_token = create_pre_auth_token({"user_id": user_id, "email": email})
        forged_claims = decode_pre_auth_token(forged_owner_token)
        await AuthLifecycleRepository.create_challenge(
            forged_claims["jti"],
            "pre_auth",
            "different-user",
            datetime.now(timezone.utc) + timedelta(minutes=5),
        )
        assert await AuthenticationLifecycleService.validate_pre_auth_token(forged_owner_token) is None

        valid_token = await AuthenticationLifecycleService.issue_pre_auth_token(user_id, email)
        valid_claims = decode_pre_auth_token(valid_token)
        assert await AuthenticationLifecycleService.validate_pre_auth_token(valid_token) is not None
        assert await AuthLifecycleRepository.consume_challenge(valid_claims["jti"], "pre_auth") is not None
        assert await AuthenticationLifecycleService.validate_pre_auth_token(valid_token) is None

    asyncio.run(verify_pre_auth_binding())


def test_production_auth_state_fails_closed_without_persistent_database(monkeypatch):
    monkeypatch.setattr(settings, "ENV", "production")
    monkeypatch.setattr(mongodb, "is_mongodb_connected", False)
    monkeypatch.setattr(mongodb, "db", None)
    with pytest.raises(RuntimeError, match="Persistent authentication storage"):
        asyncio.run(AuthLifecycleRepository.create_challenge(
            uuid.uuid4().hex,
            "test",
            "user-1",
            datetime.now(timezone.utc) + timedelta(minutes=1),
        ))
