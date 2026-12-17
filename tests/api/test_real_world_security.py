"""
Test suite for Nivora Real-World Enterprise Security & Fraud Prevention capabilities.
Verifies:
  1. Transaction-Bound Authentication (tamper rejection, zero-replay single-use).
  2. Device Trust & Session Intelligence (fingerprint recognition, bot detection).
  3. Secure Account Recovery (lost device challenge, re-enrollment tickets).
  4. Fraud Intelligence (velocity bursts, presentation spoofs, tenant isolation).
  5. Privacy-Preserving Claims & Biometric Erasure (minimal claims, BIPA/GDPR consent).
  6. Document Verification (quality checks, OCR metadata).
  7. Enterprise Analytics (empirical benchmarks vs runtime telemetry).
  8. Industry-Specific Policy Templates (Banking, Enterprise, Healthcare, Proctoring, Retail).
"""

import asyncio
import time
import base64
import uuid
from datetime import datetime, timezone
import numpy as np
import cv2
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.transaction_binding_service import TransactionBindingService
from app.services.device_trust_service import DeviceTrustService
from app.services.account_recovery_service import AccountRecoveryService
from app.services.fraud_intelligence_service import FraudIntelligenceService
from app.services.privacy_service import PrivacyService
from app.services.industry_templates_service import IndustryTemplatesService
from app.services.email_delivery_service import EmailDeliveryService
from app.database.repositories import (
    AuthLifecycleRepository,
    AuthLogRepository,
    UserRepository,
    VerificationResultRepository,
)
from app.services.authentication_lifecycle_service import AuthenticationLifecycleService
from app.utils.security import create_access_token, decode_access_token

client = TestClient(app)


def _create_pre_auth_user():
    email = f"privacy-{uuid.uuid4().hex}@example.test"
    user_id = asyncio.run(UserRepository.create_user({
        "email": email,
        "email_verified": True,
        "password_reset_required": False,
    }))
    token = asyncio.run(
        AuthenticationLifecycleService.issue_pre_auth_token(user_id, email)
    )
    return user_id, {"Authorization": f"Bearer {token}"}


def _create_tenant_access_headers(user_id, tenant_id):
    token = create_access_token({"user_id": user_id, "tenant_id": tenant_id})
    claims = decode_access_token(token)
    asyncio.run(AuthLifecycleRepository.create_session(
        claims["jti"],
        user_id,
        datetime.fromtimestamp(claims["exp"], timezone.utc),
    ))
    return {"Authorization": f"Bearer {token}"}


def test_transaction_bound_authentication_flow():
    """Verify transaction binding, tamper resistance, and single-use replay protection."""
    # 1. Register test client
    reg_res = client.post("/api/v1/integrations/applications", json={
        "app_name": "Zurich Private Bank",
        "allowed_callbacks": ["https://zurich.bank.internal/callback"],
        "policy_id": "pol_banking_high_sec"
    })
    client_id = reg_res.json()["client_id"]

    # 2. Bind a transaction
    tx_data = {
        "amount": 50000.00,
        "currency": "USD",
        "recipient": "SWISS-VAULT-88912",
        "transaction_reference": f"TX-WIRE-{int(time.time())}",
        "purpose": "HIGH_VALUE_WIRE"
    }
    bind_res = client.post(
        "/api/v1/transactions/bindings",
        json={
            "session_id": "vsess_test_tx_001",
            "user_id": "usr_executive_john",
            **tx_data
        },
        headers={"X-Nivora-Client-Id": client_id}
    )
    assert bind_res.status_code == 200
    bind_data = bind_res.json()
    assert bind_data["success"] is True
    binding_hash = bind_data["binding_hash"]

    # 3. Mint signed transaction approval assertion
    import asyncio
    signed_pack = asyncio.run(TransactionBindingService.generate_transaction_assertion(
        verification_id="verif_tx_9912",
        session_id="vsess_test_tx_001",
        client_id=client_id,
        user_id="usr_executive_john",
        decision="ALLOW",
        risk_level="LOW",
        risk_score=12.5,
        transaction=tx_data
    ))
    assertion_token = signed_pack["signed_assertion"]
    assert signed_pack["binding_hash"] == binding_hash

    # 4. Verify Approval with exact matching transaction (SHOULD SUCCEED)
    exec_res = client.post(
        "/api/v1/transactions/verify-approval",
        json={
            "assertion_token": assertion_token,
            "expected_transaction": tx_data
        },
        headers={"X-Nivora-Client-Id": client_id}
    )
    assert exec_res.status_code == 200
    exec_data = exec_res.json()
    assert exec_data["success"] is True
    assert exec_data["status"] == "EXECUTED"

    # 5. Replay Attack Test: Attempt to execute the same assertion again (MUST FAIL 409)
    replay_res = client.post(
        "/api/v1/transactions/verify-approval",
        json={
            "assertion_token": assertion_token,
            "expected_transaction": tx_data
        },
        headers={"X-Nivora-Client-Id": client_id}
    )
    assert replay_res.status_code == 409
    assert "ALREADY_CONSUMED" in replay_res.json()["detail"]["error_code"]

    # 6. Tampering Attack Test: Mint a new assertion, but alter the transaction amount (MUST FAIL 400)
    signed_pack_2 = asyncio.run(TransactionBindingService.generate_transaction_assertion(
        verification_id="verif_tx_9913",
        session_id="vsess_test_tx_002",
        client_id=client_id,
        user_id="usr_executive_john",
        decision="ALLOW",
        risk_level="LOW",
        risk_score=14.0,
        transaction=tx_data
    ))
    tampered_tx = dict(tx_data)
    tampered_tx["amount"] = 999999.00  # Altered monetary amount!

    tamper_res = client.post(
        "/api/v1/transactions/verify-approval",
        json={
            "assertion_token": signed_pack_2["signed_assertion"],
            "expected_transaction": tampered_tx
        },
        headers={"X-Nivora-Client-Id": client_id}
    )
    assert tamper_res.status_code == 400
    assert "TRANSACTION_DETAILS_ALTERED" in tamper_res.json()["detail"]["error_code"]


def test_device_trust_and_intelligence():
    """Verify device registration, unrecognized device detection, and bot identification."""
    user_id, pre_auth_headers = _create_pre_auth_user()
    other_user_id, other_pre_auth_headers = _create_pre_auth_user()
    access_headers = {
        "Authorization": "Bearer " + asyncio.run(
            AuthenticationLifecycleService.issue_access_session(user_id)
        )
    }
    other_access_headers = {
        "Authorization": "Bearer " + asyncio.run(
            AuthenticationLifecycleService.issue_access_session(other_user_id)
        )
    }
    telemetry = {
        "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0",
        "screen_resolution": "2560x1440",
        "platform": "Win32",
        "language": "en-US",
        "timezone": "America/New_York"
    }

    # Device registration and trust evaluation are owner-bound.
    assert client.post("/api/v1/devices/register", json={
        "user_id": user_id,
        "device_name": "Executive ThinkPad X1",
        "telemetry": telemetry,
    }).status_code == 401
    eval_res = client.post("/api/v1/devices/evaluate-trust", json={
        "user_id": user_id,
        "telemetry": telemetry
    }, headers=pre_auth_headers)
    assert eval_res.status_code == 200
    eval_data = eval_res.json()
    assert eval_data["trust_status"] == "UNRECOGNIZED_NEW_DEVICE"
    assert eval_data["is_new_device"] is True
    assert eval_data["attestation"]["hardware_tpm_attestation_enforced"] is False
    assert client.post("/api/v1/devices/evaluate-trust", json={
        "user_id": user_id,
        "telemetry": telemetry,
    }, headers=other_pre_auth_headers).status_code == 403

    # Register only after full authentication.
    reg_res = client.post("/api/v1/devices/register", json={
        "user_id": user_id,
        "device_name": "Executive ThinkPad X1",
        "telemetry": telemetry
    }, headers=access_headers)
    assert reg_res.status_code == 200
    dev_id = reg_res.json()["device_id"]
    assert client.post("/api/v1/devices/register", json={
        "user_id": user_id,
        "device_name": "Attacker device",
        "telemetry": telemetry,
    }, headers=other_access_headers).status_code == 403
    assert client.get(
        "/api/v1/devices",
        params={"user_id": user_id},
        headers=other_access_headers,
    ).status_code == 403
    assert client.get(
        "/api/v1/devices",
        params={"user_id": user_id},
    ).status_code == 401

    # Evaluation uses the owner-bound pre-auth token during login.
    eval_res2 = client.post("/api/v1/devices/evaluate-trust", json={
        "user_id": user_id,
        "telemetry": telemetry
    }, headers=pre_auth_headers)
    assert eval_res2.status_code == 200
    assert eval_res2.json()["trust_status"] == "TRUSTED"
    assert eval_res2.json()["risk_penalty"] == 0.0

    # 4. Bot Automation Detection
    bot_telemetry = dict(telemetry)
    bot_telemetry["is_webdriver"] = True
    bot_eval = client.post("/api/v1/devices/evaluate-trust", json={
        "user_id": user_id,
        "telemetry": bot_telemetry
    }, headers=pre_auth_headers)
    assert bot_eval.status_code == 200
    assert bot_eval.json()["trust_status"] == "AUTOMATION_BOT_DETECTED"
    assert bot_eval.json()["risk_penalty"] >= 70.0
    assert client.post(
        f"/api/v1/devices/{dev_id}/revoke",
        params={"user_id": user_id},
        headers=other_access_headers,
    ).status_code == 403
    assert client.post(
        f"/api/v1/devices/{dev_id}/revoke",
        params={"user_id": user_id},
    ).status_code == 401
    revoke_res = client.post(
        f"/api/v1/devices/{dev_id}/revoke",
        params={"user_id": user_id},
        headers=access_headers,
    )
    assert revoke_res.status_code == 200
    assert client.post("/api/v1/devices/evaluate-trust", json={
        "user_id": user_id,
        "telemetry": telemetry,
    }, headers=pre_auth_headers).json()["trust_status"] == "REVOKED_DEVICE"


def test_secure_account_recovery(monkeypatch):
    """Verify emergency challenge generation, verification, and re-enrollment authorization."""
    messages = []
    monkeypatch.setattr(EmailDeliveryService, "is_configured", staticmethod(lambda: True))

    async def capture_email(recipient, subject, body):
        messages.append({"recipient": recipient, "subject": subject, "body": body})

    monkeypatch.setattr(EmailDeliveryService, "send_security_email", staticmethod(capture_email))

    # 1. Register a test user
    client.post("/api/auth/register", json={
        "email": "sarah.connor@enterprise.sec",
        "password": "Password123!Secure",
        "name": "Sarah Connor",
        "organization": "Cyberdyne Systems"
    })

    # 2. Initiate Recovery
    rec_res = client.post("/api/v1/recovery/initiate", json={
        "email": "sarah.connor@enterprise.sec",
        "reason": "LOST_PHONE_HARDWARE"
    })
    assert rec_res.status_code == 200
    rec_data = rec_res.json()
    recovery_id = rec_data["recovery_id"]
    assert "dev_challenge_code" not in rec_data
    challenge_code = messages[-1]["body"].split("code is ", 1)[1].split(".", 1)[0]

    # 3. Verify Challenge Code
    verify_res = client.post(f"/api/v1/recovery/{recovery_id}/verify-challenge", json={
        "challenge_code": challenge_code
    })
    assert verify_res.status_code == 200
    vdata = verify_res.json()
    assert vdata["status"] == "AUTHORIZED_FOR_REENROLLMENT"
    assert "re_enrollment_ticket" not in vdata
    ticket = messages[-1]["body"].split("ticket is ", 1)[1].split(".", 1)[0]
    replay = client.post(f"/api/v1/recovery/{recovery_id}/verify-challenge", json={
        "challenge_code": challenge_code
    })
    assert replay.status_code == 400

    # 4. Execute Biometric Re-enrollment
    reenroll_res = client.post(f"/api/v1/recovery/{recovery_id}/re-enroll", json={
        "re_enrollment_ticket": ticket,
        "new_face_embedding": [0.05] * 512,
        "new_voice_embedding": [0.02] * 192
    })
    assert reenroll_res.status_code == 200
    assert reenroll_res.json()["status"] == "COMPLETED"
    assert client.post(f"/api/v1/recovery/{recovery_id}/re-enroll", json={
        "re_enrollment_ticket": ticket,
    }).status_code == 400


def test_fraud_intelligence_and_tenant_alerts():
    """Verify velocity anomaly detection and tenant alert resolution."""
    tenant = f"tenant_{uuid.uuid4().hex}"
    other_tenant = f"tenant_{uuid.uuid4().hex}"

    # Simulate 3 rapid failed attempts
    for i in range(3):
        asyncio.run(FraudIntelligenceService.record_attempt_and_analyze(
            user_id="target_account_007",
            tenant_id=tenant,
            client_ip="198.51.100.42",
            decision="DENY",
            risk_score=78.5,
            evidence={"liveness_score": 0.85, "deepfake_probability": 0.10}
        ))

    alert = asyncio.run(FraudIntelligenceService.get_tenant_alerts(tenant_id=tenant))[0]
    alert_id = alert["alert_id"]
    assert client.get(f"/api/v1/fraud/alerts?tenant_id={tenant}").status_code == 401
    assert client.post(f"/api/v1/fraud/alerts/{alert_id}/resolve", json={
        "resolver_notes": "Unauthenticated attempt must not mutate the alert.",
    }).status_code == 401

    unbound_headers = {
        "Authorization": "Bearer " + asyncio.run(
           AuthenticationLifecycleService.issue_access_session("fraud-user-unbound")
        )
    }
    assert client.get(
        f"/api/v1/fraud/alerts?tenant_id={tenant}",
        headers=unbound_headers,
    ).status_code == 503
    assert client.post(
        f"/api/v1/fraud/alerts/{alert_id}/resolve",
        json={"resolver_notes": "Tenant binding is missing."},
        headers=unbound_headers,
    ).status_code == 503

    tenant_headers = _create_tenant_access_headers("fraud-user-a", tenant)
    other_tenant_headers = _create_tenant_access_headers("fraud-user-b", other_tenant)
    alerts_res = client.get(
        f"/api/v1/fraud/alerts?tenant_id={tenant}",
        headers=tenant_headers,
    )
    assert alerts_res.status_code == 200
    alerts = alerts_res.json()["alerts"]
    assert len(alerts) >= 1
    target_alert = alerts[0]
    alert_id = target_alert["alert_id"]
    assert client.get(
        f"/api/v1/fraud/alerts?tenant_id={tenant}",
        headers=other_tenant_headers,
    ).status_code == 403

    # A different tenant cannot resolve this alert; the owner can.
    cross_tenant_resolve = client.post(
        f"/api/v1/fraud/alerts/{alert_id}/resolve",
        json={"resolver_notes": "Cross-tenant attempt."},
        headers=other_tenant_headers,
    )
    assert cross_tenant_resolve.status_code == 404
    resolve_res = client.post(
        f"/api/v1/fraud/alerts/{alert_id}/resolve",
        json={"resolver_notes": "Reviewed and confirmed automated brute-force activity."},
        headers=tenant_headers,
    )
    assert resolve_res.status_code == 200
    assert resolve_res.json()["status"] == "RESOLVED"


def test_privacy_preserving_claims_and_consent():
    """Verify minimal claim projection, zero embedding exposure, and biometric deletion."""
    user_id, headers = _create_pre_auth_user()

    # 1. Record Biometric Consent
    consent_res = client.post("/api/v1/privacy/consent", json={
        "user_id": user_id,
        "tenant_id": "tenant_eu_branch",
        "purpose": "AUTHENTICATION_AND_FRAUD_PREVENTION",
        "retention_days": 180,
        "jurisdiction": "EU_GDPR_ARTICLE_9"
    }, headers=headers)
    assert consent_res.status_code == 200
    assert consent_res.json()["status"] == "ACTIVE_CONSENT"

    # 2. Check minimal claim projection
    mock_result = {
        "user_id": user_id,
        "decision": "ALLOW",
        "risk_level": "LOW",
        "embedding": [0.99] * 512,  # Should be stripped
        "frames_base64": ["data:image/jpeg;base64,..."]  # Should be stripped
    }
    claims = PrivacyService.project_minimal_claims(mock_result, tenant_id="tenant_eu_branch")
    assert claims["is_verified"] is True
    assert claims["assurance_level"] == "HIGH"
    assert "pseudonymous_subject" in claims
    assert claims["pseudonymous_subject"].startswith("anon_sub_")
    # Verify strict safety: NO embeddings or frames exposed
    assert "embedding" not in claims
    assert "frames_base64" not in claims

    # 3. Right-to-be-Forgotten / Purge Biometric Data
    purge_res = client.delete(
        f"/api/v1/privacy/biometrics?user_id={user_id}&requester_id=data_protection_officer",
        headers=headers,
    )
    assert purge_res.status_code == 200
    pdata = purge_res.json()
    assert pdata["status"] == "PURGED"
    assert "deletion_receipt_hash" in pdata


def test_privacy_and_dashboard_access_is_authenticated_and_owner_scoped():
    """Privacy actions and dashboard records require live credentials and owner identity."""
    user_id, pre_auth_headers = _create_pre_auth_user()
    other_user_id, other_pre_auth_headers = _create_pre_auth_user()
    access_headers = {
        "Authorization": "Bearer " + asyncio.run(
            AuthenticationLifecycleService.issue_access_session(user_id)
        )
    }
    other_access_headers = {
        "Authorization": "Bearer " + asyncio.run(
            AuthenticationLifecycleService.issue_access_session(other_user_id)
        )
    }

    assert client.post("/api/v1/privacy/consent", json={"user_id": user_id}).status_code == 401
    assert client.get("/api/v1/privacy/consent", params={"user_id": user_id}).status_code == 401
    assert client.delete("/api/v1/privacy/biometrics", params={"user_id": user_id}).status_code == 401
    assert client.get("/api/v1/privacy/claims/not-a-session").status_code == 401
    for path in (
        "/api/dashboard/stats",
        "/api/dashboard/history",
        "/api/dashboard/incidents",
        "/api/dashboard/incident/not-a-log",
        "/api/dashboard/log/not-a-log",
    ):
        assert client.get(path).status_code == 401
    assert client.get("/api/v1/analytics/audit-export").status_code == 401

    consent_res = client.post(
        "/api/v1/privacy/consent",
        json={"user_id": user_id},
        headers=pre_auth_headers,
    )
    assert consent_res.status_code == 200
    assert client.get(
        "/api/v1/privacy/consent",
        params={"user_id": user_id},
        headers=other_pre_auth_headers,
    ).status_code == 403
    assert client.delete(
        "/api/v1/privacy/biometrics",
        params={"user_id": user_id},
        headers=other_pre_auth_headers,
    ).status_code == 403

    verification_id = f"owner-result-{uuid.uuid4().hex}"
    asyncio.run(VerificationResultRepository.save_result({
        "verification_id": verification_id,
        "user_id": user_id,
        "decision": "ALLOW",
        "risk_level": "LOW",
    }))
    assert client.get(
        f"/api/v1/privacy/claims/{verification_id}",
        headers=pre_auth_headers,
    ).status_code == 200
    assert client.get(
        f"/api/v1/privacy/claims/{verification_id}",
        headers=other_pre_auth_headers,
    ).status_code == 403

    owner_log_id = asyncio.run(AuthLogRepository.log_attempt({
        "user_id": user_id,
        "decision": "BLOCK",
        "deepfake_probability": 0.9,
    }))
    other_log_id = asyncio.run(AuthLogRepository.log_attempt({
        "user_id": other_user_id,
        "decision": "BLOCK",
        "deepfake_probability": 0.9,
    }))
    stats_res = client.get("/api/dashboard/stats", headers=access_headers)
    assert stats_res.status_code == 200
    assert stats_res.json()["data"]["total_attempts"] == 2
    history_res = client.get("/api/dashboard/history", headers=access_headers)
    assert history_res.status_code == 200
    history_ids = {log["id"] for log in history_res.json()["logs"]}
    assert owner_log_id in history_ids
    assert other_log_id not in history_ids
    assert client.get(
        f"/api/dashboard/incident/{other_log_id}",
        headers=access_headers,
    ).status_code == 404
    assert client.get(
        f"/api/dashboard/incident/{owner_log_id}",
        headers=other_access_headers,
    ).status_code == 404
    assert client.get(
        f"/api/dashboard/log/{owner_log_id}",
        headers=access_headers,
    ).status_code == 200
    audit_export = client.get(
        "/api/v1/analytics/audit-export",
        headers=access_headers,
    )
    assert audit_export.status_code == 200
    assert user_id in audit_export.text
    assert other_user_id not in audit_export.text


def test_document_verification_endpoint():
    """Verify document image processing, quality analysis, and OCR response structure."""
    # Create a synthetic 400x600 test ID document image
    img = np.full((400, 600, 3), 240, dtype=np.uint8)
    cv2.putText(img, "NATIONAL IDENTITY CARD", (50, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (20, 20, 20), 2)
    cv2.putText(img, "DOC NO: ID-9982142", (50, 120), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (40, 40, 40), 2)
    cv2.putText(img, "EXPIRY: 2028-12-31", (50, 160), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (40, 40, 40), 2)
    # Add a mock face circle
    cv2.circle(img, (500, 200), 50, (180, 150, 130), -1)

    _, buf = cv2.imencode(".jpg", img)
    doc_b64 = "data:image/jpeg;base64," + base64.b64encode(buf).decode("utf-8")

    user_id = asyncio.run(UserRepository.create_user({
        "email": f"doc-{uuid.uuid4().hex}@example.test",
        "email_verified": True,
        "consent_biometrics": True,
        "password_reset_required": False,
    }))
    pre_token = asyncio.run(AuthenticationLifecycleService.issue_pre_auth_token(
        user_id,
        asyncio.run(UserRepository.get_by_id(user_id))["email"],
    ))
    res = client.post("/api/v1/documents/verify", json={
        "user_id": user_id,
        "document_image_b64": doc_b64,
        "document_type": "NATIONAL_ID"
    }, headers={"Authorization": f"Bearer {pre_token}"})
    assert res.status_code == 200
    data = res.json()
    assert "document_number" in data
    assert "quality_metrics" in data
    assert data["quality_metrics"]["aspect_ratio"] == 1.5
    assert data["is_expired"] is False


def test_enterprise_analytics_and_industry_templates():
    """Verify empirical benchmarks distinction and industry policy templates."""
    # 1. Analytics Overview
    user_id = asyncio.run(UserRepository.create_user({
        "email": f"analytics-{uuid.uuid4().hex}@example.test",
        "email_verified": True,
        "password_reset_required": False,
    }))
    access_token = asyncio.run(AuthenticationLifecycleService.issue_access_session(user_id))
    over_res = client.get("/api/v1/analytics/overview", headers={"Authorization": f"Bearer {access_token}"})
    assert over_res.status_code == 200
    over_data = over_res.json()
    assert over_data["metric_type"] == "RUNTIME_TELEMETRY"
    assert "decision_distribution" in over_data

    # 2. Model Performance Benchmarks
    bench_res = client.get("/api/v1/analytics/model-performance", headers={"Authorization": f"Bearer {access_token}"})
    assert bench_res.status_code == 200
    bdata = bench_res.json()
    assert bdata["metric_type"] == "EMPIRICAL_BENCHMARK"
    models = bdata["models"]
    assert "module1_face_identity" in models
    assert "module2_face_liveness" in models
    assert "module3_voice_identity" in models
    assert "module4_deepfake_detection" in models

    # 3. Industry Policy Templates
    tpl_res = client.get("/api/v1/policies/templates", headers={"Authorization": f"Bearer {access_token}"})
    assert tpl_res.status_code == 200
    templates = tpl_res.json()["templates"]
    tpl_ids = [t["template_id"] for t in templates]
    assert "tpl_banking_fintech" in tpl_ids
    assert "tpl_enterprise_workforce" in tpl_ids
    assert "tpl_healthcare_hipaa" in tpl_ids
    assert "tpl_education_proctoring" in tpl_ids
    assert "tpl_ecommerce_retail" in tpl_ids

    # 4. Apply a Template as active policy
    apply_res = client.post(
        "/api/v1/policies/templates/tpl_banking_fintech/apply?custom_name=Apex%20Core%20Wire%20Policy",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert apply_res.status_code == 200
    applied_policy = apply_res.json()["policy"]
    assert applied_policy["requires_transaction_binding"] is True
    assert applied_policy["max_risk_allowed"] == 25.0
