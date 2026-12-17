import asyncio
import uuid

from fastapi.testclient import TestClient

from app.main import app
from app.database.repositories import UserRepository
from app.services.authentication_lifecycle_service import AuthenticationLifecycleService


client = TestClient(app)


def _access_headers():
    user_id = asyncio.run(UserRepository.create_user({
        "email": f"phase3-{uuid.uuid4().hex}@example.test",
        "email_verified": True,
        "password_reset_required": False,
    }))
    token = asyncio.run(AuthenticationLifecycleService.issue_access_session(user_id))
    return {"Authorization": f"Bearer {token}"}, user_id


def test_unauthenticated_api_route_is_rejected_and_security_headers_present():
    response = client.get("/api/dashboard/stats")
    assert response.status_code == 401
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["cache-control"] == "no-store"


def test_owner_mismatch_is_forbidden():
    headers, user_id = _access_headers()
    response = client.get("/api/dashboard/history", params={"limit": 10}, headers=headers)
    assert response.status_code == 200
    other = f"usr-{uuid.uuid4().hex}"
    response = client.post(
        "/api/v1/devices/register",
        json={"user_id": other, "device_name": "attacker", "telemetry": {}},
        headers=headers,
    )
    assert response.status_code == 403


def test_mass_assignment_is_rejected():
    headers, _ = _access_headers()
    response = client.post(
        "/api/v1/devices/register",
        json={"user_id": "unused", "device_name": "bad", "telemetry": {}, "is_admin": True},
        headers=headers,
    )
    assert response.status_code == 422


def test_request_and_upload_size_limits():
    response = client.post(
        "/api/auth/login",
        content=b"x" * (10 * 1024 * 1024 + 1),
        headers={"content-type": "application/json"},
    )
    assert response.status_code in {413, 422}

    headers, _ = _access_headers()
    response = client.post(
        "/api/v1/deepfake/upload",
        files={"file": ("bad.exe", b"MZ" + b"x" * 100, "application/octet-stream")},
        headers=headers,
    )
    assert response.status_code == 415
