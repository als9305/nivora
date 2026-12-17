"""
PyTest Suite for NIVORA Biometric Face Registration & Authentication Liveness Separation.

Verifies:
1. Face registration ONLY captures and saves face biometrics (quality, lighting, sharpness,
   single-face detection, 512-d embedding extraction, AEAD encryption, and DB persistence).
2. Active liveness challenges (TURN_LEFT, TURN_RIGHT, BLINK_TWICE) are NOT performed or enforced
   during face registration.
3. Invalid samples (insufficient frames, blurry/dark frames, multi-face frames) are rejected.
4. Re-enrollment preserves the previous valid biometric template on quality or persistence failure.
5. Main authentication (/api/v1/liveness/check & LivenessService) STILL retains all active
   liveness challenge and passive anti-spoof checks.
"""

import os
import sys
import asyncio
from unittest.mock import patch
import pytest
import numpy as np
import cv2
from fastapi.testclient import TestClient

root_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
backend_dir = os.path.join(root_dir, "backend")
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)
if root_dir not in sys.path:
    sys.path.insert(0, root_dir)

from app.services.face_service import FaceService
from app.services.liveness_service import LivenessService
from app.database.repositories import FaceTemplateRepository, UserRepository
from app.services.authentication_lifecycle_service import AuthenticationLifecycleService
from app.main import app


def create_synthetic_face_image(color=(200, 180, 160)) -> np.ndarray:
    """Generates a synthetic 200x200 BGR image with a valid face region."""
    img = np.full((200, 200, 3), color, dtype=np.uint8)
    cv2.circle(img, (70, 80), 12, (20, 20, 20), -1)   # Left eye
    cv2.circle(img, (130, 80), 12, (20, 20, 20), -1)  # Right eye
    cv2.ellipse(img, (100, 140), (35, 18), 0, 0, 180, (50, 50, 180), -1)  # Mouth
    cv2.line(img, (100, 95), (100, 120), (80, 80, 80), 3)  # Nose
    noise = np.random.normal(0, 5, img.shape).astype(np.int16)
    noisy_img = np.clip(img.astype(np.int16) + noise, 0, 255).astype(np.uint8)
    return noisy_img


def cv2_to_base64(img: np.ndarray) -> str:
    import base64
    _, buf = cv2.imencode(".jpg", img)
    return base64.b64encode(buf).decode("utf-8")


class TestFaceRegistrationQualityAndPersistence:
    """Tests face registration without active liveness challenges and with atomic re-enrollment."""

    def test_enrollment_rejected_on_insufficient_frames(self):
        """Registration must reject fewer than 3 frames without persisting a template."""
        async def run_test():
            user_id = "test_enroll_user_insufficient_frames"
            await FaceTemplateRepository.delete_template(user_id)

            img = create_synthetic_face_image()
            b64 = cv2_to_base64(img)

            res = await FaceService.enroll_face(user_id, [b64, b64])
            assert res["success"] is False
            assert res["error_code"] == "INSUFFICIENT_ENROLLMENT_FRAMES"

            saved = await FaceTemplateRepository.get_template_by_user_id(user_id)
            assert saved is None

        asyncio.run(run_test())

    def test_enrollment_does_not_perform_active_liveness_challenges(self):
        """Registration must NOT invoke LivenessService or reject for active liveness challenges."""
        async def run_test():
            user_id = "test_enroll_user_no_active_challenge"
            await FaceTemplateRepository.delete_template(user_id)

            img = create_synthetic_face_image()
            b64 = cv2_to_base64(img)
            frames = [b64, b64, b64, b64]

            with patch(
                "app.services.liveness_service.LivenessService.evaluate_passive_liveness",
                side_effect=AssertionError("LivenessService must not be called during face registration!"),
            ):
                res = await FaceService.enroll_face(user_id, frames)
                assert res["success"] is True
                assert res["enrolled"] is True
                assert res["persisted"] is True
                assert res["template_id"] is not None

            saved = await FaceTemplateRepository.get_template_by_user_id(user_id)
            assert saved is not None
            assert saved["template_id"] == res["template_id"]
            assert "encrypted_template" in saved
            assert "embedding" not in saved

            await FaceTemplateRepository.delete_template(user_id)

        asyncio.run(run_test())

    def test_enrollment_rejects_poor_lighting_and_blur_preserving_existing_template(self):
        """Failed re-enrollment due to dark/blurry frames must preserve the previous valid template."""
        async def run_test():
            user_id = "test_enroll_user_reenroll_preserve"
            await FaceTemplateRepository.delete_template(user_id)

            good_img = create_synthetic_face_image()
            good_b64 = cv2_to_base64(good_img)
            first_res = await FaceService.enroll_face(user_id, [good_b64, good_b64, good_b64])
            assert first_res["success"] is True
            first_template_id = first_res["template_id"]

            # Attempt re-enrollment with pitch-black frames
            dark_img = np.zeros((200, 200, 3), dtype=np.uint8)
            dark_b64 = cv2_to_base64(dark_img)
            fail_res = await FaceService.enroll_face(user_id, [dark_b64, dark_b64, dark_b64])
            assert fail_res["success"] is False

            # Previous valid template MUST remain untouched
            preserved = await FaceTemplateRepository.get_template_by_user_id(user_id)
            assert preserved is not None
            assert preserved["template_id"] == first_template_id

            await FaceTemplateRepository.delete_template(user_id)

        asyncio.run(run_test())

    def test_enrollment_rejects_multiple_faces_preserving_existing_template(self):
        """Re-enrollment with multiple faces detected must fail and preserve previous template."""
        async def run_test():
            user_id = "test_enroll_user_multi_face"
            await FaceTemplateRepository.delete_template(user_id)

            good_img = create_synthetic_face_image()
            good_b64 = cv2_to_base64(good_img)
            first_res = await FaceService.enroll_face(user_id, [good_b64, good_b64, good_b64])
            assert first_res["success"] is True
            first_template_id = first_res["template_id"]

            with patch(
                "app.ml.face_model.face_model_instance.detector.has_persistent_second_face",
                return_value=(True, 2),
            ):
                fail_res = await FaceService.enroll_face(user_id, [good_b64, good_b64, good_b64])
                assert fail_res["success"] is False
                assert fail_res["error_code"] == "MULTIPLE_FACES_DETECTED"

            preserved = await FaceTemplateRepository.get_template_by_user_id(user_id)
            assert preserved is not None
            assert preserved["template_id"] == first_template_id

            await FaceTemplateRepository.delete_template(user_id)

        asyncio.run(run_test())

    def test_enrollment_preserves_existing_template_on_persistence_failure(self):
        """If DB persistence fails during re-enrollment, previous valid template is restored."""
        async def run_test():
            user_id = "test_enroll_user_db_rollback"
            await FaceTemplateRepository.delete_template(user_id)

            good_img = create_synthetic_face_image()
            good_b64 = cv2_to_base64(good_img)
            first_res = await FaceService.enroll_face(user_id, [good_b64, good_b64, good_b64])
            assert first_res["success"] is True
            first_template_id = first_res["template_id"]

            with patch(
                "app.database.repositories.FaceTemplateRepository.save_template",
                side_effect=RuntimeError("Simulated DB write failure"),
            ):
                fail_res = await FaceService.enroll_face(user_id, [good_b64, good_b64, good_b64])
                assert fail_res["success"] is False
                assert fail_res["error_code"] == "TEMPLATE_PERSISTENCE_FAILED"

            preserved = await FaceTemplateRepository.get_template_by_user_id(user_id)
            assert preserved is not None
            assert preserved["template_id"] == first_template_id

            await FaceTemplateRepository.delete_template(user_id)

        asyncio.run(run_test())

    def test_api_face_enrollment_succeeds_without_active_challenge(self):
        """A valid pre-authenticated owner can enroll without an active liveness challenge."""
        email = f"api-enroll-{os.urandom(8).hex()}@example.test"
        user_id = asyncio.run(UserRepository.create_user({
            "name": "API Enrollment User",
            "email": email,
            "email_verified": True,
            "consent_biometrics": True,
        }))
        token = asyncio.run(AuthenticationLifecycleService.issue_pre_auth_token(user_id, email))

        with TestClient(app) as client:
            img = create_synthetic_face_image()
            b64 = cv2_to_base64(img)

            resp = client.post("/api/v1/face/enroll", json={
                "user_id": user_id,
                "images_base64": [b64, b64, b64]
            }, headers={"Authorization": f"Bearer {token}"})
            assert resp.status_code == 200
            data = resp.json()
            assert data["success"] is True
            assert data["persisted"] is True
            assert data["template_id"]

            asyncio.run(FaceTemplateRepository.delete_template(user_id))

    def test_api_face_enrollment_rejects_unauthenticated_requests(self):
        """Enrollment must reject missing authentication before processing biometrics."""
        with TestClient(app) as client:
            img = create_synthetic_face_image()
            b64 = cv2_to_base64(img)

            with patch(
                "api.routes.face.FaceService.enroll_face",
                side_effect=AssertionError("Unauthenticated enrollment must not run."),
            ):
                resp = client.post("/api/v1/face/enroll", json={
                    "user_id": "unauthenticated_enrollment_attempt",
                    "images_base64": [b64, b64, b64],
                })

            assert resp.status_code == 401
            assert resp.json()["error_code"] == "AUTHENTICATION_REQUIRED"

    def test_enrollment_rejects_genuinely_blurred_frames_and_accepts_clear_repeated(self):
        """Genuinely blurry frames must be rejected; clear frames and repeated enrollments must succeed."""
        async def run_test():
            user_id = "test_enroll_blur_vs_clear"
            await FaceTemplateRepository.delete_template(user_id)

            clear_img = create_synthetic_face_image()
            # Apply strong Gaussian blur to simulate out-of-focus camera
            blurred_img = cv2.GaussianBlur(clear_img, (21, 21), 8.0)
            blurred_b64 = cv2_to_base64(blurred_img)

            blur_res = await FaceService.enroll_face(user_id, [blurred_b64, blurred_b64, blurred_b64])
            assert blur_res["success"] is False
            assert blur_res["error_code"] == "FRAME_BLURRY"
            assert await FaceTemplateRepository.get_template_by_user_id(user_id) is None

            # Now enroll with clear samples, then repeat registration (re-enrollment)
            clear_b64 = cv2_to_base64(clear_img)
            res1 = await FaceService.enroll_face(user_id, [clear_b64, clear_b64, clear_b64])
            assert res1["success"] is True
            tid1 = res1["template_id"]

            res2 = await FaceService.enroll_face(user_id, [clear_b64, clear_b64, clear_b64, clear_b64])
            assert res2["success"] is True
            assert res2["template_id"] != tid1

            await FaceTemplateRepository.delete_template(user_id)

        asyncio.run(run_test())

    def test_authentication_liveness_still_enforces_active_challenge(self, access_headers):
        """Main authentication (/api/v1/liveness/check) must still enforce active challenges."""
        img = create_synthetic_face_image()
        b64 = cv2_to_base64(img)
        with TestClient(app) as client:
            headers, _ = access_headers
            resp = client.post("/api/v1/liveness/check", json={
                "frames_base64": [b64, b64, b64],
                "challenge": "TURN_LEFT"
            }, headers=headers)
            assert resp.status_code == 200
            data = resp.json()
            assert data["liveness"] in ("SPOOF", "INSUFFICIENT_EVIDENCE")
            assert data["liveness"] != "LIVE"
