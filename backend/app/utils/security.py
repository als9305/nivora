import jwt
import bcrypt
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Any, List, Union
from app.config import settings

def hash_password(password: str) -> str:
    if len(password.encode("utf-8")) > 72:
        raise ValueError("Password exceeds bcrypt's 72-byte limit.")
    salt = bcrypt.gensalt()
    hashed = bcrypt.hashpw(password.encode('utf-8'), salt)
    return hashed.decode('utf-8')

def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        if len(plain_password.encode("utf-8")) > 72:
            return False
        return bcrypt.checkpw(plain_password.encode('utf-8'), hashed_password.encode('utf-8'))
    except Exception:
        return False

def _encode_jwt_token(
    data: Dict[str, Any],
    expires_delta: Optional[Any] = None,
    issued_at: Optional[datetime] = None
) -> str:
    to_encode = data.copy()
    issued_at = issued_at or datetime.now(timezone.utc)
    if expires_delta is not None:
        if isinstance(expires_delta, (int, float)):
            delta = timedelta(seconds=expires_delta)
        elif isinstance(expires_delta, timedelta):
            delta = expires_delta
        else:
            delta = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
        expire = issued_at + delta
    else:
        expire = issued_at + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)
    return encoded_jwt


def _duration_seconds(expires_delta: Optional[Any], default_minutes: Optional[int] = None) -> timedelta:
    if expires_delta is None:
        return timedelta(minutes=default_minutes if default_minutes is not None else settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    if isinstance(expires_delta, (int, float)):
        return timedelta(seconds=float(expires_delta))
    if isinstance(expires_delta, timedelta):
        return expires_delta
    return timedelta(minutes=default_minutes if default_minutes is not None else settings.ACCESS_TOKEN_EXPIRE_MINUTES)


def _validated_scopes(data: Dict[str, Any]) -> Optional[Union[str, List[str]]]:
    def is_scope_token(value: str) -> bool:
        return bool(value) and all(
            character == "!" or "#" <= character <= "[" or "]" <= character <= "~"
            for character in value
        )

    scopes = data.get("scope")
    if scopes is None:
        scopes = data.get("scopes")
    if isinstance(scopes, str):
        normalized = scopes.strip()
        if not normalized:
            return None
        scope_tokens = normalized.split(" ")
        if not all(is_scope_token(scope) for scope in scope_tokens):
            return None
        return " ".join(scope_tokens)
    if isinstance(scopes, (list, tuple, set)):
        if not scopes:
            return None
        normalized = []
        for scope in scopes:
            if not isinstance(scope, str) or not scope.strip():
                return None
            scope = scope.strip()
            if not is_scope_token(scope):
                return None
            if scope not in normalized:
                normalized.append(scope)
        return normalized
    return None


def create_jwt_token(data: Dict[str, Any], expires_delta: Optional[Any] = None) -> str:
    """Create a legacy JWT that strict typed-token decoders will not accept."""
    to_encode = data.copy()
    to_encode.pop("type", None)
    to_encode.setdefault("jti", secrets.token_urlsafe(24))
    return _encode_jwt_token(to_encode, expires_delta)


def _create_typed_jwt_token(
    data: Dict[str, Any],
    token_type: str,
    audience: str,
    expires_delta: Optional[Any] = None
) -> str:
    subject = data.get("sub") or data.get("user_id") or data.get("client_id")
    if not isinstance(subject, str) or not subject.strip():
        raise ValueError("A non-empty sub, user_id, or client_id is required to create a token.")

    issued_at = datetime.now(timezone.utc)
    to_encode = data.copy()
    to_encode.update({
        "iss": settings.JWT_ISSUER,
        "aud": audience,
        "sub": subject,
        "iat": issued_at,
        "jti": secrets.token_urlsafe(24),
        "type": token_type,
    })
    return _encode_jwt_token(to_encode, expires_delta=expires_delta, issued_at=issued_at)


def create_pre_auth_token(data: Dict[str, Any], expires_delta: Optional[Any] = None) -> str:
    delta = _duration_seconds(expires_delta, settings.PRE_AUTH_TOKEN_EXPIRE_MINUTES)
    if delta.total_seconds() <= 0:
        raise ValueError("Pre-auth token lifetime must be positive.")
    max_lifetime = timedelta(minutes=settings.PRE_AUTH_TOKEN_EXPIRE_MINUTES)
    if max_lifetime.total_seconds() <= 0:
        raise ValueError("PRE_AUTH_TOKEN_EXPIRE_MINUTES must be positive.")
    delta = min(delta, max_lifetime)
    subject = data.get("sub") or data.get("user_id")
    restricted_claims = {"sub": subject}
    if isinstance(data.get("email"), str):
        restricted_claims["email"] = data["email"]
    return _create_typed_jwt_token(
        restricted_claims,
        token_type="pre_auth",
        audience=settings.JWT_PRE_AUTH_AUDIENCE,
        expires_delta=delta
    )


def create_access_token(data: Dict[str, Any], expires_delta: Optional[Any] = None) -> str:
    return _create_typed_jwt_token(
        data,
        token_type="access",
        audience=settings.JWT_MEMBER_AUDIENCE,
        expires_delta=expires_delta
    )


def create_integration_token(data: Dict[str, Any], expires_delta: Optional[Any] = None) -> str:
    scopes = _validated_scopes(data)
    if scopes is None:
        raise ValueError("Integration tokens require a validated, non-empty scope or scopes claim.")
    to_encode = data.copy()
    to_encode["scope"] = scopes
    to_encode.pop("scopes", None)
    return _create_typed_jwt_token(
        to_encode,
        token_type="integration",
        audience=settings.JWT_INTEGRATION_AUDIENCE,
        expires_delta=expires_delta
    )


def _decode_typed_jwt_token(token: str, expected_type: str, audience: str) -> Optional[Dict[str, Any]]:
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET,
            algorithms=[settings.JWT_ALGORITHM],
            issuer=settings.JWT_ISSUER,
            audience=audience,
            options={
                "require": ["iss", "aud", "sub", "iat", "exp", "jti", "type"],
                "verify_aud": True,
            },
        )
        if payload.get("type") != expected_type:
            return None
        if not isinstance(payload.get("sub"), str) or not payload["sub"].strip():
            return None
        if not isinstance(payload.get("jti"), str) or not payload["jti"].strip():
            return None
        return payload
    except Exception:
        return None


def decode_pre_auth_token(token: str) -> Optional[Dict[str, Any]]:
    payload = _decode_typed_jwt_token(
        token,
        expected_type="pre_auth",
        audience=settings.JWT_PRE_AUTH_AUDIENCE
    )
    if payload is None:
        return None
    try:
        lifetime = payload["exp"] - payload["iat"]
        if lifetime > settings.PRE_AUTH_TOKEN_EXPIRE_MINUTES * 60 or lifetime < 0:
            return None
    except (KeyError, TypeError):
        return None
    return payload


def decode_access_token(token: str) -> Optional[Dict[str, Any]]:
    return _decode_typed_jwt_token(
        token,
        expected_type="access",
        audience=settings.JWT_MEMBER_AUDIENCE
    )


def decode_integration_token(token: str) -> Optional[Dict[str, Any]]:
    payload = _decode_typed_jwt_token(
        token,
        expected_type="integration",
        audience=settings.JWT_INTEGRATION_AUDIENCE
    )
    if payload is None:
        return None
    if _validated_scopes(payload) is None:
        return None
    return payload


def decode_jwt_token(token: str, options: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
    try:
        opts = {"verify_aud": False}
        if options:
            opts.update(options)
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM], options=opts)
        if not isinstance(payload, dict):
            return None
        if payload.get("type") in {"pre_auth", "access", "integration"}:
            return None
        if "type" in payload and isinstance(payload["type"], str) and payload["type"].strip():
            return None
        return payload
    except Exception:
        return None
