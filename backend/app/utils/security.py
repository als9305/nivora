import jwt
import bcrypt
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Any
from app.config import settings

def hash_password(password: str) -> str:
    salt = bcrypt.gensalt()
    hashed = bcrypt.hashpw(password.encode('utf-8'), salt)
    return hashed.decode('utf-8')

def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        return bcrypt.checkpw(plain_password.encode('utf-8'), hashed_password.encode('utf-8'))
    except Exception:
        return False

def create_jwt_token(data: Dict[str, Any], expires_delta: Optional[Any] = None) -> str:
    to_encode = data.copy()
    if expires_delta is not None:
        if isinstance(expires_delta, (int, float)):
            delta = timedelta(seconds=expires_delta)
        elif isinstance(expires_delta, timedelta):
            delta = expires_delta
        else:
            delta = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
        expire = datetime.now(timezone.utc) + delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)
    return encoded_jwt

def decode_jwt_token(token: str, options: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
    try:
        opts = {"verify_aud": False}
        if options:
            opts.update(options)
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM], options=opts)
        return payload
    except Exception:
        return None
