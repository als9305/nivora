import re
from pydantic import BaseModel, Field, field_validator, ConfigDict
from typing import Optional, List, Dict, Any

class UserRegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(..., min_length=1)
    full_name: Optional[str] = None
    username: Optional[str] = None
    email: str = Field(..., min_length=1)
    password: str = Field(..., min_length=1)
    organization: Optional[str] = "Default Organization"
    consent_biometrics: Optional[bool] = False
    face_embedding: Optional[List[float]] = None
    voice_embedding: Optional[List[float]] = None
    image_base64: Optional[str] = None
    face_image: Optional[str] = None
    device_info: Optional[Dict[str, Any]] = None

    @field_validator("email")
    @classmethod
    def normalize_registration_email(cls, value: str) -> str:
        normalized = value.strip().casefold()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", normalized):
            raise ValueError("A valid email address is required.")
        return normalized

    @field_validator("password")
    @classmethod
    def validate_registration_password(cls, value: str) -> str:
        if len(value) < 12 or len(value.encode("utf-8")) > 72:
            raise ValueError("Password must be at least 12 characters and no more than 72 UTF-8 bytes.")
        return value

class FaceEnrollRequest(BaseModel):
    user_id: Optional[str] = None
    email: Optional[str] = None
    image_base64: Optional[str] = None
    face_image: Optional[str] = None
    face_embedding: Optional[List[float]] = None

class UserRegisterResponse(BaseModel):
    success: bool
    user_id: str
    email: str
    name: str
    organization: Optional[str] = None
    message: str

class UserLoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(..., min_length=1)
    password: str = Field(..., min_length=1)

    @field_validator("email")
    @classmethod
    def normalize_login_email(cls, value: str) -> str:
        normalized = value.strip().casefold()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", normalized):
            raise ValueError("A valid email address is required.")
        return normalized

    @field_validator("password")
    @classmethod
    def limit_login_password_bytes(cls, value: str) -> str:
        if len(value.encode("utf-8")) > 72:
            raise ValueError("Password exceeds the supported length.")
        return value

class UserLoginResponse(BaseModel):
    success: bool
    token: Optional[str] = None
    user_id: Optional[str] = None
    email: Optional[str] = None
    name: Optional[str] = None
    organization: Optional[str] = None
    requires_biometrics: bool = True
    challenge_phrase: Optional[str] = None
    liveness_challenges: List[str] = []
    onboarding_step: Optional[str] = None
    face_enrolled: Optional[bool] = None
    voice_enrolled: Optional[bool] = None
    message: str

class GoogleSessionResponse(BaseModel):
    success: bool
    state: str
    nonce: str
    client_id: str

class GoogleVerifyTokenRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id_token: str = Field(..., min_length=1)
    state: str = Field(..., min_length=1)
    nonce: str = Field(..., min_length=1)

class GoogleVerifyTokenResponse(BaseModel):
    success: bool
    token: Optional[str] = None
    user_id: str
    email: str
    name: str
    organization: str
    requires_biometrics: bool = True
    is_new_user: bool = False
    onboarding_step: Optional[str] = None
    face_enrolled: bool = False
    voice_enrolled: bool = False
    message: str

class EmailAddressRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(..., min_length=1)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        normalized = value.strip().casefold()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", normalized):
            raise ValueError("A valid email address is required.")
        return normalized

class OneTimeTokenRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str = Field(..., min_length=1)

class PasswordResetConfirmRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str = Field(..., min_length=1)
    password: str = Field(..., min_length=12)

    @field_validator("password")
    @classmethod
    def validate_password_bytes(cls, value: str) -> str:
        if len(value.encode("utf-8")) > 72:
            raise ValueError("Password exceeds the supported length.")
        return value

class DemoRequest(BaseModel):
    name: str = Field(..., min_length=1)
    email: str = Field(..., min_length=1)
    organization: str = Field(..., min_length=1)
    estimated_volume: Optional[str] = "1,000 - 10,000 / month"
    use_case: Optional[str] = "Workforce IAM"
    notes: Optional[str] = None
