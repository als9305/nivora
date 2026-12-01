# Nivora Session Security Specification

## Server-Authoritative Authentication Time Limit & Expiry Protocol

---

## 1. Threat Model & Purpose

Biometric evidence collected on a client device is susceptible to several critical threat vectors if not constrained by rigorous temporal boundaries:
1. **Replay Attacks**: Stale camera frames or audio recordings injected into an active session.
2. **Delayed Biometric Manipulation**: An attacker performing real-time face-swapping or neural voice synthesis across an indefinitely open challenge window.
3. **Session Hijacking**: Unattended browser terminals where an initiated verification attempt remains valid indefinitely.

To eliminate these vulnerabilities, Nivora implements a **Server-Authoritative Session Lifecycle** enforcing a strict 300-second (5-minute) timeout window per authentication attempt.

---

## 2. Server-Authoritative Architecture

Unlike client-side JavaScript timers that can be paused, manipulated in developer tools, or reset by refreshing the page, Nivora calculates and enforces session expiration on the backend:

```
[Client Frontend]                                        [Nivora Backend]
       │                                                         │
       │ 1. POST /api/v1/auth-session/start                      │
       ├────────────────────────────────────────────────────────►│
       │                                                         │ Creates session doc:
       │                                                         │ - created_at = now
       │ 2. Return { session_id, expires_at, expires_in: 300 }   │ - expires_at = now + 300s
       │◄────────────────────────────────────────────────────────┤
       │                                                         │
       │ 3. Frontend displays MM:SS timer synced to expires_at   │
       │                                                         │
       │ [User Refreshes Page / Reconnects]                      │
       │ 4. GET /api/v1/auth-session/{id}/status                 │
       ├────────────────────────────────────────────────────────►│ Calculates:
       │                                                         │ remaining = expires_at - now
       │ 5. Return { status: "ACTIVE", remaining_seconds: 245 }  │
       │◄────────────────────────────────────────────────────────┤
       │                                                         │
       │ [Time passes: 301 seconds]                              │
       │ 6. Probe Evidence Submitted                             │
       ├────────────────────────────────────────────────────────►│ Server Checks Expiry:
       │                                                         │ now > expires_at
       │ 7. HTTP 400 Bad Request: "Session has expired"          │ Rejects evidence!
       │◄────────────────────────────────────────────────────────┤
```

---

## 3. Server-Side Evidence Rejection

Every biometric intake route enforces hard session validation before executing neural inference or reading decrypted biometric templates:

- **Module 1 (Face Identity)**: `verifyFaceApi` verifies `VoiceSessionManager.validate_session(session_id)`. If expired, returns `SESSION_EXPIRED`.
- **Module 2 (Face Liveness)**: `checkFaceLiveness` refuses frame kinematics evaluation if the bound session has expired.
- **Module 3 (Voice Identity)**: `verifyVoiceSession` immediately rejects audio PCM chunks if `now > expires_at`.
- **Module 4 (DeepQShield)**: Rejects batch frames associated with an expired token.
- **Module 5 (Final Verification)**: `MultimodalFusionService.verify_multimodal_request` returns `DENY` with decision reason `"Authentication session expired"` and clamps overall confidence to `0.0`.

---

## 4. Distinction from User Login Session

Nivora strictly decouples the **Authentication Attempt Session** from the **User Login Session**:

| Property | User Login Session | Authentication Attempt Session |
| :--- | :--- | :--- |
| **Scope** | Overall dashboard access & navigation | Single biometric verification pipeline attempt |
| **Duration** | Configurable (e.g. 24 hours / 8 hours) | Strict 300 seconds (5 minutes) |
| **Lifecycle** | Persisted via secure JWT auth header | Single-use; consumed or expired upon conclusion |
| **Storage** | Secure browser session / token store | Session storage linked to active verification pipeline |
| **Action on Expiry** | Redirect to `/login` | Blocks evidence submission & prompts session restart |

---

## 5. Client Synchronization & Warning States

The frontend countdown timer displays the exact remaining time in **MM:SS** format:
- **Green/Neutral Tier** ($> 120\text{s}$): Standard active status.
- **Amber Warning Tier** ($61\text{s} - 120\text{s}$): Visual indication of approaching expiration.
- **Critical Expiry Warning** ($\le 60\text{s}$): Animated pulsing rose warning badge alerting the user that the session will expire soon.
- **Expired State** ($0\text{s}$): An overlay barrier locks the viewport, informs the user that the server will reject further evidence, and provides a one-click **"Restart Authentication Attempt"** action calling `POST /api/v1/auth-session/{id}/restart`.
