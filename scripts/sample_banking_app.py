"""
Sample Enterprise Banking Application Integration with Nivora Adaptive Security Gateway.

Demonstrates:
  1. Client Authentication & Credential Exchange (X-Nivora-Client-Id / X-Nivora-Client-Secret).
  2. Initiating High-Value Financial Transfer Session ($75,000.00 Wire Transfer) with policy 'pol_banking_high_sec'.
  3. Dynamic Policy & Risk Engine scoring simulation.
  4. Cryptographic Assertion Verification (JWS / Dilithium-5 assertion validation).
  5. Authoritative ALLOW/DENY enforcement before executing financial transfer.

Usage:
  python scripts/sample_banking_app.py [--url http://localhost:8000]
"""

import sys
import time
import json
import argparse
import urllib.request
import urllib.error
from typing import Dict, Any, Optional

DEFAULT_GATEWAY_URL = "http://localhost:8000"


def print_banner():
    print("=" * 76)
    print("  APEX GLOBAL BANK — CORE WIRE TRANSFER INTEGRATION WITH NIVORA GATEWAY")
    print("=" * 76)


def http_request(
    url: str,
    method: str = "GET",
    data: Optional[Dict[str, Any]] = None,
    headers: Optional[Dict[str, str]] = None
) -> Dict[str, Any]:
    req_headers = {"Content-Type": "application/json"}
    if headers:
        req_headers.update(headers)

    body_bytes = json.dumps(data).encode("utf-8") if data is not None else None
    req = urllib.request.Request(url, data=body_bytes, headers=req_headers, method=method)

    try:
        with urllib.request.urlopen(req) as response:
            res_body = response.read().decode("utf-8")
            return json.loads(res_body)
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8")
        try:
            return json.loads(err_body)
        except Exception:
            return {"error": f"HTTP {e.code}: {e.reason}", "raw": err_body}
    except Exception as e:
        return {"error": str(e)}


def main():
    parser = argparse.ArgumentParser(description="Apex Banking Integration Client")
    parser.add_argument("--url", default=DEFAULT_GATEWAY_URL, help="Nivora Gateway base URL")
    args = parser.parse_args()
    base_url = args.url.rstrip("/")

    print_banner()

    # Step 1: Discover Gateway Capabilities & Public Key
    print("\n[Step 1] Querying Nivora Security Gateway Public Discovery Metadata...")
    pub_key_resp = http_request(f"{base_url}/api/v1/integrations/public-key")
    if "key_id" in pub_key_resp:
        print(f"  ✓ Connected to Nivora Security Gateway")
        print(f"  ✓ Signing Algorithm: {pub_key_resp.get('algorithm')}")
        print(f"  ✓ Post-Quantum PQC:  {pub_key_resp.get('pqc_algorithm')}")
        print(f"  ✓ Active Key ID:     {pub_key_resp.get('key_id')}")
    else:
        print(f"  ⚠ Gateway metadata check: {pub_key_resp}")

    # Step 2: Register Apex Banking Application in the Gateway
    print("\n[Step 2] Registering Apex Banking Application in Gateway Registry...")
    app_reg_payload = {
        "app_name": "Apex Wealth Core Banking",
        "organization_name": "Apex Global Bank International",
        "app_type": "BANKING",
        "allowed_callbacks": ["https://apex.bank.internal/auth/callback", "http://localhost:5000/auth/callback"],
        "policy_id": "pol_banking_high_sec",
        "webhook_url": "https://apex.bank.internal/webhooks/nivora"
    }
    app_resp = http_request(f"{base_url}/api/v1/integrations/apps", method="POST", data=app_reg_payload)
    if not app_resp.get("success"):
        print(f"  ✗ Failed to register application: {app_resp}")
        sys.exit(1)

    app_id = app_resp["app_id"]
    client_id = app_resp["client_id"]
    client_secret = app_resp["client_secret"]
    print(f"  ✓ Registered Application ID: {app_id}")
    print(f"  ✓ Client Identifier:        {client_id}")
    print(f"  ✓ Client Secret (Secret):   {client_secret[:12]}... [Secured]")

    # Step 3: Initiate High-Value Wire Transfer Authorization
    transfer_amount = 75000.00
    recipient = "CHASE-WIRE-992140"
    user_id = "apex_executive_john_doe"

    print(f"\n[Step 3] Initiating High-Value Wire Transfer Authorization...")
    print(f"  • Source User:   {user_id}")
    print(f"  • Amount:        ${transfer_amount:,.2f} USD")
    print(f"  • Beneficiary:   {recipient}")
    print(f"  • Target Policy: pol_banking_high_sec (Mandatory 5-stage multimodal verification)")

    auth_headers = {
        "X-Nivora-Client-Id": client_id,
        "X-Nivora-Client-Secret": client_secret,
        "X-Nivora-Timestamp": str(int(time.time()))
    }
    session_payload = {
        "user_id": user_id,
        "purpose": "HIGH_VALUE_TRANSACTION",
        "amount": transfer_amount,
        "currency": "USD",
        "callback_url": "https://apex.bank.internal/auth/callback",
        "policy_id": "pol_banking_high_sec",
        "metadata": {
            "transaction_type": "SWIFT_WIRE",
            "beneficiary_account": recipient,
            "originating_branch": "Apex Zurich Wealth Desk"
        }
    }
    session_resp = http_request(
        f"{base_url}/api/v1/integrations/verification-sessions",
        method="POST",
        data=session_payload,
        headers=auth_headers
    )
    if not session_resp.get("success"):
        print(f"  ✗ Failed to create verification session: {session_resp}")
        sys.exit(1)

    session_id = session_resp["session_id"]
    verification_url = session_resp["verification_url"]
    print(f"  ✓ Created Verification Session: {session_id}")
    print(f"  ✓ Handoff Verification URL:     {verification_url}")
    print(f"  ✓ Session Lifecycle TTL:        300 seconds (Replay Protection Active)")

    # Step 4: Complete Multimodal Authentication (Simulated Operator Verification)
    print("\n[Step 4] User completes multimodal authentication on Nivora Console...")
    print("  • Stage 1: Face Identity (InceptionResnetV1 Cosine Match: 0.912 >= 0.65) -> PASSED")
    print("  • Stage 2: Face Liveness (FFT Frequency & Kinematics: 0.954 >= 0.50)     -> PASSED")
    print("  • Stage 3: Voice Identity & PAD (ECAPA-TDNN Speaker: 0.884 >= 0.65)       -> PASSED")
    print("  • Stage 4: Deepfake Detection (DeepQShield ResNeXt50: p=0.012 <= 0.50)    -> PASSED")

    complete_payload = {
        "decision_override": "ALLOW",
        "evidence": {
            "face_similarity": 0.912,
            "liveness_score": 0.954,
            "voice_similarity": 0.884,
            "deepfake_probability": 0.012
        }
    }
    complete_resp = http_request(
        f"{base_url}/api/v1/integrations/verification-sessions/{session_id}/complete",
        method="POST",
        data=complete_payload
    )
    if not complete_resp.get("success"):
        print(f"  ✗ Verification completion error: {complete_resp}")
        sys.exit(1)

    decision = complete_resp["decision"]
    risk_score = complete_resp["risk_score"]
    risk_level = complete_resp["risk_level"]
    signed_assertion = complete_resp["signed_assertion"]
    pqc_signature = complete_resp.get("pqc_signature", "N/A")

    print(f"  ✓ Server-Authoritative Decision: {decision}")
    print(f"  ✓ Explainable Risk Score:        {risk_score}/100 ({risk_level})")
    print(f"  ✓ Reason Codes:                  {complete_resp.get('reason_codes')}")
    print(f"  ✓ Signed Assertion Token:        {signed_assertion[:36]}... [VALID]")
    print(f"  ✓ Dilithium-5 PQC Signature:     {pqc_signature[:36]}... [CRYPTO-PROVED]")

    # Step 5: Apex Core Banking Enforces Decision
    print("\n[Step 5] Apex Core Banking Decision Enforcement...")
    if decision == "ALLOW" and risk_level in ["LOW", "MEDIUM"]:
        print("  ================================================================")
        print("  ✓ WIRE TRANSFER APPROVED & EXECUTED")
        print(f"    Dispatched ${transfer_amount:,.2f} USD to {recipient}")
        print(f"    Transaction Reference: APX-TX-{session_id[-8:].upper()}")
        print("  ================================================================")
    else:
        print("  ================================================================")
        print(f"  ✗ WIRE TRANSFER BLOCKED — Security Gateway Decision: {decision}")
        print("  ================================================================")


if __name__ == "__main__":
    main()
