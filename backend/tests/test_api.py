from fastapi.testclient import TestClient
from app.main import app
import asyncio
from app.database.repositories import UserRepository
from app.services.authentication_lifecycle_service import AuthenticationLifecycleService

client = TestClient(app)

def test_health_endpoint():
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["service"] == "DeepGuard Security API"

def test_risk_calculation_api():
    payload = {
        "face_score": 0.95,
        "liveness_score": 0.90,
        "deepfake_probability": 0.05,
        "voice_similarity": 0.92,
        "voice_spoof_probability": 0.05,
        "device_risk": 10.0,
        "session_risk": 10.0
    }
    user_id = asyncio.run(UserRepository.create_user({
        "email": "risk-test@example.test",
        "email_verified": True,
        "password_reset_required": False,
    }))
    token = asyncio.run(AuthenticationLifecycleService.issue_access_session(user_id))
    response = client.post("/api/auth/calculate-risk", json=payload, headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    data = response.json()
    assert data["decision"] == "ALLOW"
    assert "risk_score" in data

def test_attack_simulation_api():
    response = client.post("/api/auth/simulate?simulation_type=DEEPFAKE_ATTACK")
    assert response.status_code == 410
