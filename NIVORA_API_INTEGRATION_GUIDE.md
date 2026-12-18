# Nivora API Integration Guide

## Extending Module 5 as an Enterprise System Integration Layer

---

## 1. Overview

### Adaptive gateway completion contract

`POST /api/v1/integrations/verification-sessions/{session_id}/complete` requires
valid integration credentials and a pending, tenant-matching verification
session. Completion is single-use and uses evidence stored server-side by the
authentication modules. Payload fields named `evidence` or `decision_override`
are deprecated and cannot grant access.

The response decision is one of `ALLOW`, `DENY`, or `STEP_UP`. Missing evidence,
expired/replayed sessions, revoked or suspicious devices, and dependency failures
fail closed.

### Risk and policy audit

Normalized risk evaluations are immutable audit records. They contain decision,
risk score, policy version, reason codes, tenant scope, and device trust status,
but not credentials, JWTs, embeddings, or raw biometric evidence.

Nivora provides an external integration layer enabling third-party enterprise applications (such as banking portals, privileged access gateways, telemedicine platforms, or critical infrastructure systems) to delegate multimodal identity and deepfake verification to Nivora.

### The Integration Workflow
```
[External Application]
      │
      │ 1. POST /api/v1/integration/token (Client Credentials Grant)
      ▼
[Nivora Integration API]
      │
      │ 2. POST /api/v1/integration/auth/initiate
      │    Returns: request_id, auth_url, expires_at
      ▼
[User Redirected to Nivora Console]
      │
      │ 3. User passes 5-Module Verification Pipeline
      ▼
[Module 5 Final Decision: ALLOW or DENY]
      │
      ├─────────────────────────────────────────────────┐
      │                                                 │
      ▼                                                 ▼
[Client Polls Status]                    [Signed Webhook Notification]
GET /api/v1/integration/auth/status      X-Nivora-Signature: t=...,v1=...
      │                                                 │
      └────────────────────────┬────────────────────────┘
                               ▼
            [External App Verifies JWT Token]
```

---

## 2. Authentication & Credentials

External applications authenticate using OAuth 2.0 Client Credentials:
- Each application receives a unique `client_id` (e.g. `nvr_client_xxx`) and a secret `client_secret` (e.g. `nvr_sec_xxx`).
- Secret keys are hashed using PBKDF2 with SHA-256 (100,000 iterations) and salt. The raw secret is only displayed once upon generation.
- Access tokens are signed JWTs valid for 2 hours with the `nivora:auth` scope.

---

## 3. API Endpoints

### 3.1 Register an External Application
**Endpoint**: `POST /api/v1/integration/apps`
**Description**: Registers a third-party application, allowlists return URLs, and provisions API credentials.

**Request Body**:
```json
{
  "app_name": "Fintech Portal",
  "allowed_callbacks": [
    "https://fintech.example.com/auth/callback"
  ],
  "webhook_url": "https://fintech.example.com/api/webhooks/nivora"
}
```

**Response (200 OK)**:
```json
{
  "success": true,
  "client_id": "nvr_client_946ed3c72b2789562d228771",
  "client_secret": "nvr_sec_3e89a5df...",
  "message": "Store client_secret securely. It will not be shown again."
}
```

---

### 3.2 Obtain OAuth 2.0 Access Token
**Endpoint**: `POST /api/v1/integration/token`
**Description**: Generates a Bearer token using application client credentials.

**Request Body**:
```json
{
  "grant_type": "client_credentials",
  "client_id": "nvr_client_946ed3c72b2789562d228771",
  "client_secret": "nvr_sec_3e89a5df..."
}
```

**Response (200 OK)**:
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "token_type": "Bearer",
  "expires_in": 7200,
  "scope": "nivora:auth"
}
```

---

### 3.3 Initiate Authentication Request
**Endpoint**: `POST /api/v1/integration/auth/initiate`
**Headers**: `Authorization: Bearer <access_token>`
**Description**: Initiates a single-use verification transaction bound to the 300s server countdown timer.

**Request Body**:
```json
{
  "user_id": "cust_12345",
  "callback_url": "https://fintech.example.com/auth/callback",
  "state": "csrf_nonce_999",
  "policy": "STANDARD"
}
```

**Response (200 OK)**:
```json
{
  "success": true,
  "request_id": "nvr_req_5c9db5ab91014475",
  "session_id": "vsess_e0730c7806894c96",
  "auth_url": "/auth?session_id=vsess_e0730c7806894c96&request_id=nvr_req_5c9db5ab91014475",
  "expires_at": 1793388558.15,
  "duration_seconds": 300,
  "status": "PENDING",
  "challenge_phrase": "Summer morning paper",
  "message": "Authentication request created. Direct user to auth_url to complete biometric verification."
}
```

---

### 3.4 Poll Authentication Status
**Endpoint**: `GET /api/v1/integration/auth/status/{request_id}`
**Headers**: `Authorization: Bearer <access_token>`
**Description**: Queries the final decision. Returns `PENDING`, `COMPLETED`, or `EXPIRED`.

**Response (200 OK - Completed)**:
```json
{
  "success": true,
  "request_id": "nvr_req_5c9db5ab91014475",
  "client_id": "nvr_client_946ed3c72b2789562d228771",
  "status": "COMPLETED",
  "authorization": "ALLOW",
  "confidence": 0.942,
  "risk_level": "LOW",
  "callback_url": "https://fintech.example.com/auth/callback",
  "signed_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "completed_at": "2026-10-31T01:05:00Z"
}
```

---

## 4. Signed Webhooks & HMAC Verification

When an application registers a `webhook_url`, Nivora asynchronously delivers events when Module 5 concludes. Each delivery contains a signature header:

`X-Nivora-Signature: t=1793388558,v1=9f8a3c2...`

### Signature Verification Algorithm (Python)
```python
import hmac
import hashlib

def verify_nivora_webhook(payload_bytes: bytes, header_val: str, webhook_secret: str) -> bool:
    pairs = dict(item.split("=") for item in header_val.split(","))
    timestamp = pairs["t"]
    expected_sig = pairs["v1"]

    # Sign timestamp + "." + payload
    signed_payload = f"{timestamp}.".encode("utf-8") + payload_bytes
    computed_sig = hmac.new(
        webhook_secret.encode("utf-8"),
        signed_payload,
        hashlib.sha256
    ).hexdigest()

    return hmac.compare_digest(computed_sig, expected_sig)
```

---

## 5. Security & Privacy Guarantees

1. **Zero Raw Biometric Exposure**: Nivora **never** returns facial embeddings, voice spectrograms, probe images, audio recordings, or private keys to external clients. Only high-level authorizations (`ALLOW` / `DENY`), assurance tiers, risk levels, and calibrated confidence metrics are provided.
2. **Callback Allowlisting**: Callbacks are strictly validated against allowlisted domain prefixes to prevent open-redirect vulnerabilities.
3. **Replay Defense**: Each authentication request has a server-enforced 300-second expiry timestamp and single-use consumption.
