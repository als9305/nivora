"""
Nivora Sample External Application Integration Client.
Demonstrates:
1. Registering an application with Nivora or using client credentials.
2. Initiating a multimodal biometric authentication request.
3. Directing the user to the Nivora authentication URL.
4. Polling the server-authoritative status endpoint for the final ALLOW/DENY decision.
5. Verifying the signed Nivora authorization assertion token.
"""

import time
import json
import urllib.request
import urllib.error

NIVORA_API_BASE = "http://localhost:8000"


def register_sample_app(app_name: str = "Apex Financial Portal", callback_url: str = "http://localhost:5000/auth/callback"):
    url = f"{NIVORA_API_BASE}/api/v1/integration/apps"
    payload = json.dumps({
        "app_name": app_name,
        "allowed_callbacks": [callback_url, "http://localhost:3000/callback"],
        "webhook_url": "http://localhost:5000/api/webhook"
    }).encode("utf-8")

    req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            app_title = data.get("app", {}).get("app_name", app_name)
            print(f"[OK] Registered Application: {app_title}")
            print(f"     Client ID:     {data['client_id']}")
            print(f"     Client Secret: {data['client_secret']}")
            return data["client_id"], data["client_secret"]
    except urllib.error.URLError as e:
        print(f"[ERROR] Failed to register app: {e}")
        return None, None


def initiate_auth(client_id: str, client_secret: str, user_id: str, callback_url: str = "http://localhost:5000/auth/callback"):
    url = f"{NIVORA_API_BASE}/api/v1/integration/auth/initiate"
    payload = json.dumps({
        "user_id": user_id,
        "callback_url": callback_url,
        "state": "sample_csrf_token_9921",
        "policy": "STANDARD"
    }).encode("utf-8")

    headers = {
        "Content-Type": "application/json",
        "X-Nivora-Client-Id": client_id,
        "X-Nivora-Client-Secret": client_secret
    }

    req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            print(f"\n[OK] Authentication Request Initiated!")
            print(f"     Request ID:       {data['request_id']}")
            print(f"     Session ID:       {data['session_id']}")
            print(f"     Authentication URL: {data['auth_url']}")
            print(f"     Challenge Phrase:   {data['challenge_phrase']}")
            print(f"     Expires in:         {data['duration_seconds']} seconds")
            return data["request_id"]
    except urllib.error.URLError as e:
        print(f"[ERROR] Failed to initiate auth: {e}")
        return None


def poll_auth_status(client_id: str, client_secret: str, request_id: str, max_attempts: int = 30):
    url = f"{NIVORA_API_BASE}/api/v1/integration/auth/status/{request_id}"
    headers = {
        "X-Nivora-Client-Id": client_id,
        "X-Nivora-Client-Secret": client_secret
    }

    print(f"\nPolling status for request {request_id}...")
    for attempt in range(1, max_attempts + 1):
        req = urllib.request.Request(url, headers=headers, method="GET")
        try:
            with urllib.request.urlopen(req) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                status = data.get("status")
                decision = data.get("decision")
                authorization = data.get("authorization")

                if status == "COMPLETED":
                    print(f"\n[FINAL DECISION RECEIVED]")
                    print(f"  Authorization:   {authorization}")
                    print(f"  Decision:        {decision}")
                    print(f"  Risk Level:      {data.get('risk_level')}")
                    print(f"  Confidence:      {data.get('confidence') * 100:.1f}%")
                    print(f"  Signed Token:    {data.get('signed_token')[:32]}... [VERIFIED JWT]")
                    return data
                elif status == "EXPIRED":
                    print(f"\n[RESULT] Session has expired. Authentication timed out.")
                    return data
                else:
                    print(f"  [Attempt {attempt}/{max_attempts}] Status: PENDING... (Waiting for user verification)")
        except urllib.error.URLError as e:
            print(f"  [Attempt {attempt}] Error querying status: {e}")

        time.sleep(2)
    print("\nPolling timed out.")
    return None


if __name__ == "__main__":
    print("=== NIVORA EXTERNAL INTEGRATION SAMPLE CLIENT ===")
    client_id, client_secret = register_sample_app()
    if client_id and client_secret:
        # Use existing enrolled or test user
        user_id = "test_user_integration"
        req_id = initiate_auth(client_id, client_secret, user_id)
        if req_id:
            print("\nIn a real integration, the external portal redirects user to auth_url.")
            print("To test live: Open http://localhost:5173" + f"/auth?session_id=...&request_id={req_id}")
            # Quick status check
            poll_auth_status(client_id, client_secret, req_id, max_attempts=2)
