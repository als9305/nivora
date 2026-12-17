import asyncio
import uuid

import pytest

from app.database.repositories import UserRepository
from app.services.authentication_lifecycle_service import AuthenticationLifecycleService


@pytest.fixture
def access_headers():
    user_id = asyncio.run(UserRepository.create_user({
        "email": f"test-access-{uuid.uuid4().hex}@example.test",
        "email_verified": True,
        "password_reset_required": False,
        "consent_biometrics": True,
    }))
    token = asyncio.run(AuthenticationLifecycleService.issue_access_session(user_id))
    return {"Authorization": f"Bearer {token}"}, user_id


@pytest.fixture
def pre_auth_headers():
    user_id = asyncio.run(UserRepository.create_user({
        "email": f"test-preauth-{uuid.uuid4().hex}@example.test",
        "email_verified": True,
        "password_reset_required": False,
        "consent_biometrics": True,
    }))
    email = asyncio.run(UserRepository.get_by_id(user_id))["email"]
    token = asyncio.run(AuthenticationLifecycleService.issue_pre_auth_token(user_id, email))
    return {"Authorization": f"Bearer {token}"}, user_id
