from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any

class UserRegisterRequest(BaseModel):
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
    email: str = Field(..., min_length=1)
    password: str = Field(..., min_length=1)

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
    id_token: str
    state: Optional[str] = None
    nonce: Optional[str] = None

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

class DemoRequest(BaseModel):
    name: str = Field(..., min_length=1)
    email: str = Field(..., min_length=1)
    organization: str = Field(..., min_length=1)
    estimated_volume: Optional[str] = "1,000 - 10,000 / month"
    use_case: Optional[str] = "Workforce IAM"
    notes: Optional[str] = None
