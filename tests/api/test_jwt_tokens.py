import asyncio
import jwt
import pytest
import secrets
from datetime import datetime, timedelta, timezone

from app.config import settings, validate_production_security_settings
from app.services.crypto_assertion_service import CryptoAssertionService
from app.services.transaction_binding_service import TransactionBindingService
from app.utils.security import (
    create_access_token,
    create_integration_token,
    create_jwt_token,
    create_pre_auth_token,
    decode_access_token,
    decode_integration_token,
    decode_jwt_token,
    decode_pre_auth_token,
)


def test_typed_tokens_require_claims_and_round_trip():
    cases = (
        (
            create_pre_auth_token({"user_id": "user-1"}),
            decode_pre_auth_token,
            "pre_auth",
            settings.JWT_PRE_AUTH_AUDIENCE,
        ),
        (
            create_access_token({"user_id": "user-1"}),
            decode_access_token,
            "access",
            settings.JWT_MEMBER_AUDIENCE,
        ),
        (
            create_integration_token({"client_id": "client-1", "scope": "nivora:auth"}),
            decode_integration_token,
            "integration",
            settings.JWT_INTEGRATION_AUDIENCE,
        ),
    )

    for token, decoder, expected_type, expected_audience in cases:
        payload = decoder(token)
        assert payload is not None
        assert payload["iss"] == settings.JWT_ISSUER
        assert payload["sub"]
        assert payload["aud"] == expected_audience
        assert payload["iat"]
        assert payload["exp"]
        assert payload["jti"]
        assert payload["type"] == expected_type


def test_strict_decoders_reject_other_token_types_and_audiences():
    tokens = (
        create_pre_auth_token({"user_id": "user-1"}),
        create_access_token({"user_id": "user-1"}),
        create_integration_token({"client_id": "client-1", "scope": "nivora:auth"}),
    )
    decoders = (decode_pre_auth_token, decode_access_token, decode_integration_token)

    for token_index, token in enumerate(tokens):
        for decoder_index, decoder in enumerate(decoders):
            if token_index == decoder_index:
                assert decoder(token) is not None
            else:
                assert decoder(token) is None


def test_pre_auth_token_does_not_copy_privileged_or_authorization_claims():
    token = create_pre_auth_token({
        "user_id": "user-1",
        "email": "user@example.test",
        "role": "admin",
        "permissions": ["*"],
        "biometric_verified": True,
    })

    payload = decode_pre_auth_token(token)
    assert payload is not None
    assert payload["sub"] == "user-1"
    assert payload["email"] == "user@example.test"
    assert "role" not in payload
    assert "permissions" not in payload
    assert "biometric_verified" not in payload


def test_typed_tokens_get_unique_jtis_and_legacy_tokens_remain_decodable():
    tokens = [
        create_pre_auth_token({"user_id": "user-1"}),
        create_access_token({"user_id": "user-1"}),
        create_access_token({"user_id": "user-1"}),
        create_integration_token({"client_id": "client-1", "scope": "nivora:auth"}),
    ]
    jtis = [jwt.decode(token, options={"verify_signature": False})["jti"] for token in tokens]
    assert len(set(jtis)) == len(jtis)

    legacy = create_jwt_token({"sub": "legacy-user"})
    assert decode_jwt_token(legacy)["sub"] == "legacy-user"
    assert jwt.decode(legacy, options={"verify_signature": False})["jti"]


def test_typed_tokens_are_rejected_by_legacy_decoder_but_legacy_compatibility_remains():
    for typed in (
        create_pre_auth_token({"user_id": "user-1"}),
        create_access_token({"user_id": "user-1"}),
        create_integration_token({"client_id": "client-1", "scope": "nivora:auth"}),
    ):
        assert decode_jwt_token(typed) is None

    legacy = create_jwt_token({
        "sub": "legacy-user",
        "client_id": "legacy-client",
        "scope": "nivora:auth",
        "iss": "legacy-issuer",
        "aud": "legacy-audience",
    })
    assert decode_jwt_token(legacy)["sub"] == "legacy-user"


def test_legacy_decoder_preserves_claims_required_by_existing_callers():
    now = int(datetime.now(timezone.utc).timestamp())
    caller_claims = (
        {"client_id": "client-1", "app_name": "Client", "scope": "nivora:auth"},
        {
            "iss": "nivora-security-layer",
            "aud": "client-1",
            "sub": "user-1",
            "request_id": "request-1",
            "decision": "ALLOW",
        },
        {
            "iss": settings.JWT_ISSUER,
            "aud": "client-1",
            "sub": "user-1",
            "jti": "assertion-1",
            "iat": now,
            "verification_id": "verification-1",
        },
        {
            "iss": settings.JWT_ISSUER,
            "aud": "client-1",
            "sub": "user-1",
            "jti": "transaction-1",
            "iat": now,
            "tx_binding": {"tx_hash": "binding-hash"},
        },
        {"sub": "user-1", "email": "user@example.test", "session_id": "session-1"},
        {"sub": "user-1", "session_id": "session-1", "step_up_verified": True},
    )
    typed_decoders = (decode_pre_auth_token, decode_access_token, decode_integration_token)

    for claims in caller_claims:
        token = create_jwt_token(claims, expires_delta=timedelta(minutes=5))
        payload = decode_jwt_token(token)
        assert payload is not None
        assert all(decoder(token) is None for decoder in typed_decoders)
        for key, value in claims.items():
            assert payload[key] == value


def test_legacy_assertion_callers_keep_requested_lifetime():
    ttl_seconds = 120
    assertion = CryptoAssertionService.sign_verification_result(
        verification_id="verification-1",
        request_id="request-1",
        client_id="client-1",
        user_id="user-1",
        decision="ALLOW",
        risk_level="LOW",
        risk_score=0.1,
        policy_id="policy-1",
        policy_version="1",
        reason_codes=[],
        ttl_seconds=ttl_seconds,
    )
    transaction_assertion = asyncio.run(
        TransactionBindingService.generate_transaction_assertion(
            verification_id="verification-1",
            session_id="session-1",
            client_id="client-1",
            user_id="user-1",
            decision="ALLOW",
            risk_level="LOW",
            risk_score=0.1,
            transaction={"amount": 10, "currency": "USD", "recipient": "merchant"},
            ttl_seconds=ttl_seconds,
        )
    )

    for token in (assertion["signed_assertion"], transaction_assertion["signed_assertion"]):
        payload = decode_jwt_token(token)
        assert payload is not None
        assert payload["exp"] - payload["iat"] in (ttl_seconds, ttl_seconds + 1)
        assert decode_pre_auth_token(token) is None
        assert decode_access_token(token) is None
        assert decode_integration_token(token) is None


@pytest.mark.parametrize(
    "scope",
    [None, "", "   ", "nivora:auth  nivora:read", "nivora:auth\tadmin", ["", "  "], ["nivora: auth"]],
)
def test_integration_tokens_reject_invalid_scopes_on_creation(scope):
    claims = {"client_id": "client-1"}
    if scope is not None:
        claims["scope"] = scope
    with pytest.raises(ValueError, match="scope"):
        create_integration_token(claims)


def test_integration_token_decoder_rejects_missing_or_invalid_scopes():
    token = create_integration_token({
        "client_id": "client-1",
        "scope": ["nivora:auth", "nivora:read"],
    })
    payload = decode_integration_token(token)
    assert payload is not None
    assert payload["scope"] == ["nivora:auth", "nivora:read"]

    claims = jwt.decode(token, options={"verify_signature": False})
    for invalid_scope in (None, " ", "nivora:auth  nivora:read", "nivora:auth\tadmin", ["nivora: auth"]):
        invalid_claims = dict(claims)
        if invalid_scope is None:
            invalid_claims.pop("scope")
        else:
            invalid_claims["scope"] = invalid_scope
        unsigned = jwt.encode(invalid_claims, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)
        assert decode_integration_token(unsigned) is None


def test_pre_auth_lifetime_is_capped_by_configured_maximum(monkeypatch):
    monkeypatch.setattr(settings, "PRE_AUTH_TOKEN_EXPIRE_MINUTES", 2)
    token = create_pre_auth_token(
        {"user_id": "user-1"},
        expires_delta=timedelta(hours=1),
    )
    payload = decode_pre_auth_token(token)
    assert payload is not None
    assert payload["exp"] - payload["iat"] <= 120

    token = create_pre_auth_token(
        {"user_id": "user-1"},
        expires_delta=601,
    )
    payload = decode_pre_auth_token(token)
    assert payload is not None
    assert payload["exp"] - payload["iat"] <= 120


def test_pre_auth_lifetime_boundary_and_overlong_token():
    max_lifetime = settings.PRE_AUTH_TOKEN_EXPIRE_MINUTES * 60
    boundary_token = create_pre_auth_token(
        {"user_id": "user-1"},
        expires_delta=timedelta(seconds=max_lifetime),
    )
    boundary_payload = decode_pre_auth_token(boundary_token)
    assert boundary_payload is not None
    assert boundary_payload["exp"] - boundary_payload["iat"] == max_lifetime

    issued_at = int(datetime.now(timezone.utc).timestamp())
    claims = {
        "iss": settings.JWT_ISSUER,
        "aud": settings.JWT_PRE_AUTH_AUDIENCE,
        "sub": "user-1",
        "iat": issued_at,
        "exp": issued_at + max_lifetime + 1,
        "jti": "overlong-pre-auth",
        "type": "pre_auth",
    }
    overlong_token = jwt.encode(claims, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)
    assert decode_pre_auth_token(overlong_token) is None


@pytest.mark.parametrize("missing_claim", ["iss", "aud", "sub", "iat", "exp", "jti", "type"])
def test_strict_decoder_rejects_missing_required_claims(missing_claim):
    claims = {
        "iss": settings.JWT_ISSUER,
        "aud": settings.JWT_MEMBER_AUDIENCE,
        "sub": "user-1",
        "iat": 1,
        "exp": 4_102_444_800,
        "jti": "test-jti",
        "type": "access",
    }
    claims.pop(missing_claim)
    incomplete = jwt.encode(claims, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)

    assert decode_access_token(incomplete) is None


@pytest.mark.parametrize(
    ("claim", "value"),
    [("iss", "https://untrusted.example"), ("aud", "another-audience")],
)
def test_strict_decoder_rejects_wrong_issuer_or_audience(claim, value):
    claims = {
        "iss": settings.JWT_ISSUER,
        "aud": settings.JWT_MEMBER_AUDIENCE,
        "sub": "user-1",
        "iat": 1,
        "exp": 4_102_444_800,
        "jti": "test-jti",
        "type": "access",
    }
    claims[claim] = value
    token = jwt.encode(claims, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)
    assert decode_access_token(token) is None


def test_strict_decoder_rejects_expired_or_invalid_signature_tokens():
    expired = create_access_token({"user_id": "user-1"}, expires_delta=-1)
    assert decode_access_token(expired) is None

    valid = create_access_token({"user_id": "user-1"})
    header_and_payload, signature = valid.rsplit(".", 1)
    invalid_signature = header_and_payload + "." + ("a" if signature[0] != "a" else "b") + signature[1:]
    assert decode_access_token(invalid_signature) is None


def test_legacy_and_typed_decoders_reject_future_issued_tokens():
    now = int(datetime.now(timezone.utc).timestamp())
    future_claims = {
        "iss": settings.JWT_ISSUER,
        "aud": settings.JWT_MEMBER_AUDIENCE,
        "sub": "user-1",
        "iat": now + 3600,
        "exp": now + 7200,
        "jti": "future-issued",
        "type": "access",
    }
    future_typed = jwt.encode(future_claims, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)
    assert decode_access_token(future_typed) is None
    assert decode_jwt_token(future_typed) is None

    future_claims.pop("type")
    future_legacy = jwt.encode(future_claims, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)
    assert decode_jwt_token(future_legacy) is None


def test_legacy_token_is_not_accepted_by_strict_decoders():
    legacy = create_jwt_token({
        "iss": settings.JWT_ISSUER,
        "aud": settings.JWT_MEMBER_AUDIENCE,
        "sub": "legacy-user",
        "type": "access",
    })
    assert decode_pre_auth_token(legacy) is None
    assert decode_access_token(legacy) is None
    assert decode_integration_token(legacy) is None


def test_development_secret_is_allowed_but_production_requires_strong_secret():
    validate_production_security_settings("development", settings.JWT_SECRET)
    validate_production_security_settings("test", settings.JWT_SECRET)

    for weak_secret in (
        "deepguard_super_secret_hackathon_key_2026_change_in_prod",
        "",
        "   ",
        "a" * 64,
        "0" * 63 + "1",
        "0123456789abcdef" * 4,
        secrets.token_hex(31),
        secrets.token_hex(32) + "g",
    ):
        with pytest.raises(RuntimeError, match="Production requires"):
            validate_production_security_settings("production", weak_secret)

    validate_production_security_settings(
        "production",
        secrets.token_hex(32),
        secrets.token_hex(32),
    )
    with pytest.raises(RuntimeError, match="BIOMETRIC_ENCRYPTION_KEY"):
        validate_production_security_settings("production", secrets.token_hex(32))
