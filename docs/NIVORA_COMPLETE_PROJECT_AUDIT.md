# NIVORA (DeepGuard) — Complete Technical Audit Report

**Audit Date:** 2026-12-02
**Workspace Audited:** `d:\projects\DeepGuard` (Git HEAD `f41edd8` + uncommitted working-tree features)
**Audit Mode:** Strictly Read-Only Inspection & Non-Destructive Test Execution
**Constraint Notice:** All findings below reflect directly observed source code, configuration files, checkpoints, benchmark reports, and executed verification commands (`pytest` and `vite build`). Any subsystem not directly exercised end-to-end against a live browser/MongoDB daemon is explicitly marked `NOT VERIFIED`.

---

## Executive Summary

NIVORA is an ambitious, feature-rich **multimodal biometric authentication and enterprise security platform** integrating five neural/signal pipelines (Face Identity, Face Liveness, Speaker Recognition, Audio Presentation Attack Detection, and DeepQShield Deepfake Detection) behind an Adaptive Security Gateway, React SaaS Portal, and Post-Quantum Cryptography (PQC) / AEAD abstraction layer.

### The Honest Bottom Line
* **What genuinely works today:**
  * All **132 automated Python tests** across 17 test files pass (`132 passed, 2 warnings in 20.64s`), and the **React/Vite production bundle** builds cleanly (`1452 modules transformed`, `6.20s`, exit code `0`).
  * **Module 1 (Face Identity)** (`InceptionResnetV1`), **Module 2 (Face Liveness)** (`PassiveAntiSpoofNet` + multi-domain heuristics), **Module 3 (Voice Identity + Audio PAD)** (`SpeechBrain ECAPA-TDNN` + `PassiveAudioAntiSpoofNet`), and **Module 4 (DeepQShield)** (`ResNeXt50 + LWE + FeatureFusion + Attention`) have real PyTorch model weights/checkpoints on disk and execute real CPU inference.
  * **AES-256-GCM AEAD biometric template encryption** (`security/biometric_crypto.py`) genuinely encrypts/decrypts embeddings at rest using `cryptography.hazmat.primitives.ciphers.aead.AESGCM`.
  * **Enrollment & Session Hardening:** Face and voice registration cleanly separate enrollment (quality + single-face / natural 10–15s speech checks, no active challenges during onboarding, template rollback on persistence failure) from verification (which preserves active liveness + anti-spoof gates).
* **Critical gaps preventing industry/production readiness:**
  1. **Severe Authentication & Access Control Gaps:** The majority of sensitive backend routes (`/api/dashboard/*`, `/api/v1/privacy/*`, `/api/v1/devices/*`, `/api/v1/fraud/*`, `/api/v1/recovery/*`, `/api/v1/integrations/apps`, `/api/v1/integrations/policies`, `/api/v1/integrations/verification-sessions/{id}/complete`, `/api/v1/authenticate/multimodal`) have **zero user JWT authentication or tenant authorization checks** (`Depends(...)` only protects `/api/v1/integration/auth/*` and `POST /api/v1/integrations/verification-sessions`).
  2. **Simulated PQC & Vulnerable Dilithium Wrapper:** `security/pqc/dilithium.py` and `kyber.py` are SHA-256/SHA3-256 simulations, **not real NIST ML-DSA / ML-KEM**. Worse, `dilithium.py` derives signatures from `secret_key[:32]`, which is identical to `public_key[:32]`, meaning **anyone with the public key can forge valid signatures**.
  3. **Three Disconnected Auth/Risk Pipelines:** `/api/v1/authenticate/multimodal` (`MultimodalFusionService`), `/api/v1/integrations/verification-sessions/{id}/complete` (`AdaptiveRiskEngine` + `AdaptiveDecisionEngine`), and legacy `/api/auth/authenticate` (`RiskEngine`) use **incompatible decision taxonomies**, accept client-supplied evidence in gateway completion, and only the legacy route writes standard `ALLOW`/`BLOCK`/`STEP-UP` dashboard stats to `AuthLogRepository`.
  4. **Benchmark Overclaiming & Misaligned Analytics:** `EnterpriseAnalyticsService` serves hardcoded marketing numbers (e.g., `far=0.001`, `frr=0.015`, `apcer_overall=0.0`, `speaker_eer=0.012`) that directly contradict the project's own empirical benchmark JSON files (`reports/face_identity_benchmark.json` shows `recall=0.5244` / `eer=0.32` at `tau=0.65`; `reports/face_liveness_benchmark.json` shows `apcer=0.125`, `bpcer=0.6667`, `acer=0.3958`; `reports/voice_auth_benchmark.json` shows `eer_speaker=0.1997`).
  5. **Broken Docker & Production Hygiene:** `backend/Dockerfile` only copies `backend/` and omits root `models/`, `security/`, `api/`, `video/`, and `checkpoints/`, making the Docker Compose backend image non-functional out of the box; `USE_IN_MEMORY_DB_FALLBACK=True` silently masks database outages with volatile RAM stores; no rate limiting exists (`0` routes use `slowapi` or equivalent); Google OAuth accepts `mock_google_token_*` in production code.

---

## 1. Independent Audit of Existing Biometric Modules

> **Taxonomy Note:** Codebase docs/UI occasionally number DeepQShield as Module 1 or Module 4 depending on context (`MultimodalAuthConsole.jsx` labels Face Identity `01`, Face Liveness `02`, Voice Identity `03`, Deepfake Detection `04`; `MultimodalFusionService` docstring labels DeepQShield Module 1). Below we audit each of the 5 requested capabilities explicitly.

### 1.1 Face Identity Verification

| Dimension | Audit Evidence |
| :--- | :--- |
| **Architecture & Implementation** | `FaceRecognitionEngine` wrapping `facenet_pytorch.InceptionResnetV1(pretrained="vggface2")` producing 512-d L2-normalized embeddings; scored via cosine similarity clamped to `[0.0, 1.0]`. Burst mode evaluates single-face presence (`face_count > 1` on sustained frames triggers `MULTIPLE_REAL_FACES`), lighting, resolution (`>=80x80`), and Laplacian blur variance (`>=50.0`). |
| **Source Files** | `models/face_recognition.py`, `backend/app/ml/face_model.py`, `backend/app/services/face_service.py`, `video/face_detector.py`, `video/quality_checker.py`, `api/routes/face.py` |
| **Model & Checkpoints** | `InceptionResnetV1(pretrained="vggface2")` loaded via `facenet_pytorch` (downloads/caches weights externally if not in Torch cache). Face detector uses OpenCV `haarcascade_frontalface_default.xml` + `haarcascade_frontalface_alt2.xml` (`video/face_detector.py`). |
| **API Endpoints** | **Primary v1 (`api/routes/face.py`):** `POST /api/v1/face/enroll`, `POST /api/v1/face/verify`, `GET /api/v1/face/template/{user_id}`, `DELETE /api/v1/face/template/{user_id}`.<br>**Legacy Broken Stub (`backend/app/routes/auth.py:285-319`):** `POST /api/auth/enroll-face` extracts an embedding and **returns `success: True` without saving to database**. |
| **Preprocessing & Inference** | BGR crop -> RGB -> `cv2.resize(..., (160, 160))` -> float normalization `(tensor - 127.5) / 128.0` -> `InceptionResnetV1` inference under `torch.no_grad()` -> L2 normalize -> centroid average across `>=3` valid enrollment samples. |
| **Thresholds & Configs** | `FACE_MATCH_THRESHOLD = 0.65` (`backend/app/config.py:28`); `VideoQualityChecker`: `min_blur_var=50.0`, `min_brightness=40.0`, `max_brightness=220.0`, `min_face_size=80` (`video/quality_checker.py:19-22`). |
| **Encryption & Storage** | Stored in MongoDB `face_templates` (or `_in_memory_face_templates`) via `FaceTemplateRepository` (`backend/app/database/repositories.py:86-172`), encrypted via AES-256-GCM AEAD (`security/biometric_crypto.py`). Re-enrollment snapshots `existing_template` and restores it on write/verification failure (`face_service.py:67, 175-205`). |
| **Test Coverage & Status** | `tests/face/test_identity.py` (12 tests), `tests/face/test_enrollment_liveness.py` (8 tests), `tests/face/test_face_detector_deduplication.py` (4 tests) — **all 24 passed in pytest**. |
| **Empirical Benchmark vs Claims** | `reports/face_identity_benchmark.json`: On 328 genuine / 200 impostor held-out pairs at `tau=0.65`, **Accuracy = 70.45%, Precision = 100%, Recall = 52.44% (FRR = 47.56%), ROC-AUC = 0.8391, EER = 32.0%, TAR@FAR=1% = 53.35%**. (Whereas `EnterpriseAnalyticsService` hardcodes `far=0.001, frr=0.015`.) |
| **Known Limitations & Bugs** | 1. **High FRR at 0.65:** `dev_eer_threshold_tau` was `0.8621`, while held-out genuine mean dropped to `0.6435`, causing ~47.6% false rejections on the benchmark test split.<br>2. **AEAD Metadata Bug (`security/biometric_crypto.py:73`):** `encrypt_template()` hardcodes `"model_version": "SpeechBrain_ECAPA_VoxCeleb_v2"` inside the returned dict, overwriting `FaceTemplateRepository`'s face model version.<br>3. **Haar Cascade fragility:** Reliance on OpenCV Haar cascades causes pose/lighting sensitivity vs RetinaFace/MTCNN.<br>4. **Leftover `/api/auth/enroll-face` stub** creates a trap if called. |

### 1.2 Face Liveness Detection

| Dimension | Audit Evidence |
| :--- | :--- |
| **Architecture & Implementation** | Hybrid passive + active system: (1) `PassiveAntiSpoofNet` lightweight CNN (`models/face_liveness.py`), (2) `MultiDomainFeatureExtractor` (LBP micro-texture, 2D FFT Moiré radial energy ratio, YCbCr/HSV chrominance gamut, specular sheen), (3) `TemporalLivenessAggregator` (`min_motion_delta=0.20`, print/screen/3D-mask physical guards), and (4) `LivenessService` active kinematic validation (`TURN_LEFT`, `TURN_RIGHT`, `BLINK_TWICE`). |
| **Source Files** | `models/face_liveness.py`, `backend/app/services/liveness_service.py`, `api/routes/liveness.py`, `scripts/benchmark_face_liveness.py`, `scripts/generate_liveness_dataset.py` |
| **Model & Checkpoints** | `checkpoints/liveness_best.pth` (**5,140,532 bytes** on disk, last modified `2026-11-29`). |
| **API Endpoints** | **Primary v1 (`api/routes/liveness.py`):** `POST /api/v1/liveness/check` (stores evidence into `VoiceSessionManager` if `session_id` & `user_id` supplied).<br>**Legacy (`backend/app/routes/verification.py:46`):** `POST /api/auth/liveness`. |
| **Preprocessing & Inference** | Decodes frames -> face detection/cropping -> extracts 4 domain cues (LBP, FFT Moiré, chroma, specular) + CNN forward pass + temporal motion delta across frame sequence (`frames_base64`). Active challenge compares client-submitted telemetry (`challenge_evidence`) and kinematic frame sequence checks. |
| **Thresholds & Configs** | `decision_threshold = 0.5000`, `min_motion_delta = 0.20` (`models/face_liveness.py`). |
| **Encryption & Storage** | Stateless transient evaluation (no templates stored); intermediate evidence cached in memory inside `VoiceSessionManager` (300s TTL) for Module 5 fusion. |
| **Test Coverage & Status** | `tests/face/test_liveness.py` (**25 tests passed in pytest**). |
| **Empirical Benchmark vs Claims** | `reports/face_liveness_benchmark.json` (executed `2026-11-29` on **30 synthetic videos** generated by `scripts/generate_liveness_dataset.py` using `cv2.ellipse`/`cv2.warpAffine` drawings!): **Test split (3 genuine, 16 spoof): APCER = 12.5%, BPCER = 66.67%, ACER = 39.58%, ROC-AUC = 67.71%, Accuracy = 78.95%, Mask-3D APCER = 50.0%, avg latency = 1,131.69 ms.** Meanwhile `EnterpriseAnalyticsService` hardcodes `apcer_overall=0.0, bpcer_overall=0.0, acer_overall=0.0`. |
| **Known Limitations & Bugs** | 1. **High BPCER (66.67%) & Synthetic Benchmark:** Model and benchmarks were validated on `cv2.ellipse`-drawn synthetic clips (`30` total), not real physical camera print/screen/silicone presentation attacks.<br>2. **1.13s latency** on CPU sequence evaluation.<br>3. **`FaceLivenessConsole.jsx:77` bug:** UI captures 5 frames for passive liveness without passing the selected `challengeType` (`'BLINK'`, etc.) to `checkFaceLiveness(frames, user?.user_id || null)`. |

### 1.3 Voice Identity Verification

| Dimension | Audit Evidence |
| :--- | :--- |
| **Architecture & Implementation** | `SpeechBrain` `ECAPA-TDNN` 192-d speaker embedding extractor integrated in `VoiceAuthEngine` (`models/voice_auth.py`), scored via cosine similarity. Supports natural continuous speech registration (`10–15s`, `enroll_voice_natural`) or legacy 3-sample incremental enrollment (`enroll_voice_sample`), plus session-bound verification with random 3-word phonetic anti-replay challenges (`VoiceSessionManager`). |
| **Source Files** | `models/voice_auth.py`, `backend/app/ml/voice_model.py`, `backend/app/services/voice_service.py`, `backend/app/services/speech_recognition_service.py`, `api/routes/voice.py` |
| **Model & Checkpoints** | `models/ecapa_voxceleb.ckpt` (**83,316,686 bytes** on disk). Optional ASR via `faster_whisper` (`tiny.en` `int8` CPU) in `SpeechRecognitionService`. |
| **API Endpoints** | **Primary v1 (`api/routes/voice.py`):** `POST /api/v1/voice/session/start`, `POST /api/v1/voice/session/{session_id}/verify`, `POST /api/v1/voice/enroll`, `POST /api/v1/voice/verify`, `GET /api/v1/voice/template/{user_id}`, `DELETE /api/v1/voice/template/{user_id}`.<br>**Legacy:** `POST /api/auth/voice`. |
| **Preprocessing & Inference** | `AudioPreprocessor.decode_wav_bytes` (16-bit PCM WAV + `soundfile` fallback, resampled to 16 kHz mono) -> VAD speech trimming -> quality checks (`raw_duration >= min_duration_sec`, `speech_duration >= min_speech_sec`, `raw_clipping_ratio <= 0.05`, `rms_energy >= 0.012`, SNR & spectral flatness) -> 80-bin log-mel -> ECAPA-TDNN 192-d embedding. |
| **Thresholds & Configs** | `VoiceAuthEngine` `tau_speaker = 0.65`; `backend/app/config.py:30` declares `VOICE_MATCH_THRESHOLD: float = 0.55` (unused inconsistency vs `0.65` in engine/fusion). Enrollment natural speech duration guard targets `10–15s` (`9.5s` min tolerance). |
| **Encryption & Storage** | Encrypted via `AES-256-GCM` (`security/biometric_crypto.py`) in `voice_templates` MongoDB collection / `_in_memory_voice_templates` via `VoiceTemplateRepository` (`backend/app/database/repositories.py:178-264`), with rollback snapshot on re-enrollment failure. |
| **Test Coverage & Status** | `tests/voice/test_voice_auth.py` (**25 tests passed in pytest**). |
| **Empirical Benchmark vs Claims** | `reports/voice_auth_benchmark.json`: `speaker_verification_test_metrics`: **`far_speaker = 1.0`, `frr_speaker = 0.0`, `eer_speaker = 0.1997` (19.97% EER)** with explicit disclaimer `"biometric generalization not yet scientifically established."` Contrast with hardcoded `speaker_eer: 0.012` (1.2%) in `EnterpriseAnalyticsService`. |
| **Known Limitations & Bugs** | 1. **High EER (19.97%) & `far_speaker = 1.0`** in `voice_auth_benchmark.json`.<br>2. **ASR Phrase Match Hardcoded UNVALIDATED in `MultimodalFusionService` & `VoiceModel`:** `backend/app/ml/voice_model.py:51-53` states `"There is no validated ASR verifier in this runtime"`, and `faster-whisper` requires runtime download/availability; verification relies cleanly on speaker + PAD while phrase validation fails open/unvalidated if ASR isn't installed (`INCONCLUSIVE` / `UNVALIDATED`).<br>3. **`VoiceSessionManager` is strictly in-memory** (non-shared across workers, lost on restart). |

### 1.4 Voice Anti-Spoof Detection (Audio PAD)

| Dimension | Audit Evidence |
| :--- | :--- |
| **Architecture & Implementation** | `PassiveAudioAntiSpoofNet` CNN trained on dual acoustic inputs (`80`-bin log-mel spectrogram + `64`-d hand-crafted spectral/pitch/ZCR/jitter/MFCC features) to detect Replay Attacks, Synthetic TTS, and Voice Cloning (`models/voice_auth.py`). Executed jointly inside `VoiceAuthEngine.process_voice_pipeline()`. |
| **Source Files** | `models/voice_auth.py`, `scripts/train_pad_model.py` through `train_pad_model_v4.py`, `scripts/pass5_calibration_audit.py`, `scripts/pass6_calibration_audit.py` |
| **Model & Checkpoints** | Four PAD checkpoints in `models/`: `trained_pad_model.pt`, `trained_pad_model_v2.pt`, `trained_pad_model_v3.pt`, and active **`trained_pad_model_v4.pt`** (**74,069 bytes**, sha256 `ec43da6cb...`, last modified `2026-10-21`). |
| **API Endpoints** | Invoked via `POST /api/v1/voice/verify`, `POST /api/v1/voice/session/{id}/verify`, `POST /api/v1/authenticate/multimodal`. |
| **Preprocessing & Inference** | `AudioFeatureExtractor.extract_features` -> 80-mel + 64-d acoustic tensor -> `PassiveAudioAntiSpoofNet` forward pass -> live probability (`liveness_score`), `voice_spoof_probability = 1 - liveness_score`, verdict (`LIVE` vs `SPOOF` + attack category). |
| **Thresholds & Configs** | `tau_liveness = 0.70` (`models/voice_auth.py`, `multimodal_fusion_service.py:351`). |
| **Encryption & Storage** | Stateless per-utterance scoring; stored in `VoiceSessionManager` short-lived memory for fusion. |
| **Test Coverage & Status** | Tested within `tests/voice/test_voice_auth.py` (25 passed). |
| **Empirical Benchmark vs Claims** | `reports/pass6_calibration_audit.json` (calibrated `v3`/`pass5` benchmark on 17 bona fide + 224 spoof ASVspoof/Mini-LibriSpeech samples): At `tau=0.70`: **BPCER = 11.76%, APCER = 16.07%, ACER = 13.92%, EER = 16.86%, ROC-AUC = 0.8883** (`replay_apcer=10.91%`, `tts_apcer=29.31%`, `voice_clone_apcer=12.50%`). Note: `trained_pad_model_v4.pt` exists on disk (`2026-10-21`) with **no committed `v4` benchmark JSON** verifying improvement over `pass6_calibration_audit.json` (`2026-09-21`). |
| **Known Limitations & Bugs** | Small bona fide evaluation pool (`17` utterances); **29.31% synthetic TTS APCER** on the `pass6` audit; no post-`v4` benchmark JSON persisted in `reports/`. |

### 1.5 Deepfake Detection — DeepQShield

| Dimension | Audit Evidence |
| :--- | :--- |
| **Architecture & Implementation** | `DeepQShieldModel` (`models/deepqshield.py`): `ResNeXt50_32x4d` backbone (2048-d) + dual-stage `LWELayer` lattice feature enhancement (2×256-d, Gaussian perturbation std=0.1) + `FeatureFusion` (2304 -> 2048 residual gate) + `FeatureAttention` (16:1 spatial/channel attention) + `ClassifierHead` (2 classes) + `TemporalAggregator(strategy="suspicious_weighted")` (`video/analyzer.py`, `models/temporal_aggregator.py`). Wrapped with `create_signed_deepfake_record` (`security/signing.py`). |
| **Source Files** | `models/deepqshield.py`, `models/resnext_backbone.py`, `models/lwe_layer.py`, `models/feature_fusion.py`, `models/attention.py`, `models/classifier.py`, `models/temporal_aggregator.py`, `video/analyzer.py`, `api/routes/deepfake.py`, `backend/app/ml/deepfake_model.py`, `backend/app/services/deepfake_service.py` |
| **Model & Checkpoints** | `checkpoints/deepqshield_best.pth` (**417,999,757 bytes**, ~398.6 MiB). `DeepfakeService` also has `LightweightMLAdapter` (FFT+YCrCb heuristic) and `DemoModelAdapter` (`use_simulation=True`) in `backend/app/ml/deepfake_model.py`. |
| **API Endpoints** | **Primary v1 (`api/routes/deepfake.py`):** `GET /api/v1/deepfake/model/info`, `POST /api/v1/deepfake/upload`, `POST /api/v1/deepfake/image`, `POST /api/v1/deepfake/video`, `POST /api/v1/deepfake/live/start`, `POST /api/v1/deepfake/live/frame`, `POST /api/v1/deepfake/live/end`, `GET /api/v1/deepfake/history`, `GET /api/v1/deepfake/result/{analysis_id}`.<br>**Legacy:** `POST /api/auth/deepfake` (`backend/app/routes/verification.py`). |
| **Preprocessing & Inference** | `FaceTracker` (single-face policy=`"reject"`) -> `VideoQualityChecker` on crops (`pass_ratio >= 0.50`) -> `preprocess_image_array` -> batched forward pass (`torch.inference_mode()`) -> `softmax[:, 1]` -> `TemporalAggregator` -> PQC signature record. |
| **Thresholds & Configs** | `configs/inference.yaml:7-8` sets `genuine_threshold: 0.60`, `fake_threshold: 0.65`. `MultimodalFusionService._parse_deepfake_evidence` (`lines 84-91`) uses `fake_prob >= 0.65` -> `DEEPFAKE`, `<= 0.50` -> `AUTHENTIC`, else `INDETERMINATE`; `decision_report` (`lines 564-565`) logs `0.60`/`0.70`; `backend/app/config.py:29` sets `DEEPFAKE_THRESHOLD = 0.50`! Four slightly different threshold constants exist across files. |
| **Encryption & Storage** | `_stored_results` and `_live_sessions` are **unbounded Python in-memory dictionaries** in `api/routes/deepfake.py:37-38` — not persisted to MongoDB and cause unbounded RAM growth / loss on worker restart. |
| **Test Coverage & Status** | `tests/api/test_deepfake_api.py` (4 tests), `tests/video/test_face_tracker_multiface_policy.py` (2 tests), `tests/video/test_temporal_aggregator.py` (5 tests) — **all 11 passed in pytest**. |
| **Empirical Benchmark vs Claims** | `reports/test_evaluation.json`: 140 held-out frames (65 real, 75 fake): **Accuracy = 100%, Precision = 100%, Recall = 100%, F1 = 1.0, ROC-AUC = 1.0, avg latency = 112.44 ms/sample**. `reports/adversarial_results.csv`: FGSM 64.29%, BIM 61.43%, PGD 60.71% accuracy (PGD AUC = 0.9481). Caution: 100% clean accuracy on 140 frames suggests small/homogeneous evaluation set rather than broad in-the-wild generalization (Deepfakes, Face2Face, NeuralTextures, diffusion swaps). |
| **Known Limitations & Bugs** | 1. **Stochastic LWE inference:** `LWELayer` injects random Gaussian noise (`std=0.1`) during forward passes — needs evaluation if inference determinism/variance is affected.<br>2. **Memory-only `_stored_results` / `_live_sessions`** leaks RAM and breaks `/api/v1/deepfake/history` across server restarts or multi-worker deployments.<br>3. **No auth on `/api/v1/deepfake/*` endpoints** (open file/video upload DoS vector).<br>4. **Threshold drift** (`0.50`, `0.60`, `0.65`, `0.70`) across `config.py`, `inference.yaml`, and `MultimodalFusionService`. |

---

## 2. Module 5 — Adaptive Security Gateway & Fusion Audit

A major architectural finding is that **Module 5 is actually split into three disconnected decision systems** across the backend:

1. **Multimodal Fusion Orchestrator (`POST /api/v1/authenticate/multimodal` -> `MultimodalFusionService`)**:
   * **What works (`multimodal_fusion_service.py`):** Concurrently executes Modules 1–4 (`asyncio.gather`) or consumes session evidence stored in `VoiceSessionManager`, enforces **Hard Security Gates** (`FACE_IDENTITY_MISMATCH`, `FACE_SPOOF_DETECTED`, `DEEPFAKE_DETECTED`, `SPEAKER_IDENTITY_MISMATCH`, `AUDIO_SPOOF_DETECTED`, `MULTIPLE_FACES_DETECTED`), applies sigmoid confidence calibration, updates linked `IntegrationService` transactions, and emits decisions `"AUTHENTICATED" | "REJECTED" | "RETRY_REQUIRED" | "INSUFFICIENT_EVIDENCE"` with `authorization: "ALLOW" | "REJECT" | "RETRY_REQUIRED"`.
   * **Gaps:** Does **NOT** record attempts into `AuthLogRepository` (so Dashboard `/history` and `/stats` miss v1 multimodal authentications!); single-modality fallback (`lines 464-472`) allows `AUTHENTICATED` if only face passes when voice wasn't submitted (`voice_evaluated` check from `DynamicPolicyEngine` is bypassed here).
2. **Adaptive Gateway (`POST /api/v1/integrations/...` -> `AdaptiveRiskEngine` + `AdaptiveDecisionEngine` + `DynamicPolicyEngine`)**:
   * **Dynamic Policy Engine (`policy_engine.py`):** Defines 4 immutable system policies (`pol_standard_login`, `pol_banking_high_sec`, `pol_high_value_tx`, `pol_enterprise_access`) and supports custom policy creation. **Bug:** Custom policies live solely in `_custom_policies` in RAM (lost on restart, not in MongoDB). **Bug 2:** `IndustryTemplatesService.instantiate_template_as_policy` (`industry_templates_service.py:127`) writes `"thresholds": {...}` nested dict while `AdaptiveDecisionEngine.evaluate` (`decision_engine.py:54-103`) reads flat top-level keys (`policy.get("min_face_similarity")`), causing instantiated industry templates to silently use fallback thresholds!
   * **Adaptive Risk Engine (`risk_engine.py`):** Computes explainable 0–100 score + factor contributions (purpose, transaction amount >\$10k/\$50k, deepfake prob, liveness, face/voice match, retry velocity, elapsed session ratio), and honestly flags `"device_reputation": "UNAVAILABLE_NOT_INVENTED"` and `"ip_threat_intelligence": "UNAVAILABLE_NOT_INVENTED"`.
   * **Decision Engine (`decision_engine.py`):** Synthesizes `"ALLOW" | "DENY" | "STEP_UP" | "REVIEW"` with standardized `reason_codes`.
   * **CRITICAL SECURITY FLAW (`integration_gateway.py:460-498`):** `POST /api/v1/integrations/verification-sessions/{session_id}/complete` has **no authentication** and reads `evidence = req.evidence or {}` directly from the HTTP request body rather than verifying server-side `VoiceSessionManager` evidence! Any unauthenticated caller knowing/guessing a `session_id` can POST fabricated `{face_matched: true, face_similarity: 0.99, liveness_score: 0.99}` and mint a signed `ALLOW` assertion JWT + trigger client webhooks!
3. **Legacy Hackathon Pipeline (`backend/app/routes/verification.py` -> `RiskEngine`)**:
   * `POST /api/auth/authenticate` trusts caller-supplied floats (`face_score`, `liveness_score`, `deepfake_probability`, etc.), logs `"ALLOW" | "STEP-UP" | "BLOCK"` to `AuthLogRepository`, and `POST /api/auth/step-up` accepts **any arbitrary 6-digit number** (`if len(req.otp_code) == 6 and req.otp_code.isdigit()`) to mint a valid JWT with `step_up_verified: True`! This dangerous legacy route is still live in `main.py:71`.

### Additional Gateway Capabilities Inspected
* **Cryptographic Assertions (`crypto_assertion_service.py`):** Issues `HS256` JWT assertions + claims `"pqc_algorithm": "CRYSTALS-Dilithium5"` with `pqc_signature = "dilithium5_sig_<sha3_512_prefix>"`. Because it hashes public claim strings with SHA3-512 rather than a real asymmetric private-key lattice signature, there is no real asymmetric PQC proof.
* **Duplicate Integration Routers:** Both `backend/app/routes/integration.py` (`/api/v1/integration`) and `backend/app/routes/integration_gateway.py` (`/api/v1/integrations`) are mounted simultaneously in `main.py:68-69`, with overlapping `/apps` endpoints and divergent auth models (OAuth `/token` vs `X-Nivora-*` headers).
* **Webhooks (`webhook_service.py`):** Includes real SSRF IP/loopback checks (`is_safe_url`) and HMAC-SHA256 `t=...,v1=...` signatures, but uses synchronous `urllib.request.urlopen(..., timeout=4)` with **no retry queue, dead-letter queue, or exponential backoff**.
* **Transaction Binding (`transaction_binding_service.py`):** Genuinely functional canonical SHA-256 hash + single-use `jti` replay protection (`is_assertion_consumed` / `mark_consumed`).

---

## 3. Frontend & User Experience Audit

### Startup "Hard Reload" & "Reset Cache & Storage" Behavior (User Question Answered)
During inspection of `d:\projects\DeepGuard\frontend\index.html` (`lines 20–76`), we confirmed why startup shows **"Hard Reload (Ctrl + F5)"** and **"Reset Cache & Storage"**:
1. **Pre-Mount Loader inside `<div id="root">` (`index.html:55-76`):** The static HTML places `#nv-pre-mount-loader` ("Initializing Nivora Security Platform...") containing those two buttons *directly inside `#root`*. Before Vite finishes downloading/compiling and executing `/src/main.jsx` -> `ReactDOM.createRoot(...).render(...)`, the browser displays that fallback screen immediately. Once React mounts, React replaces `#root` and those buttons disappear. On cold Vite dev starts (or if any module import hangs/fails), users see them on every load.
2. **Global Startup Error Banner (`index.html:20-54`):** A second hidden banner (`#nv-global-error-banner`) reveals **"Hard Reload (Ctrl + F5)"** and **"Clear Cache & Restart"** if any uncaught `error` or `unhandledrejection` event fires on `window`.

### Route-by-Route & Console Inspection
* **Public Website (`LandingPage.jsx`, `PublicNavbar.jsx`, `PublicFooter.jsx`, `RequestDemoPage.jsx`, `StartTrialPage.jsx`, `TalkToArchitectPage.jsx`, `DocsPage.jsx`):**
  * Enterprise CTA flow (`Request a Demo`, `Start Free Trial`, `Talk to an Architect`, `Login`, `Register`) is consistently styled with dark/light theme support (`ThemeToggle`). Note that `/demo` redirects to `/request-demo` (`App.jsx:46`), and `DemoPage.jsx` re-exports `RequestDemoPage`.
  * **Gap:** `POST /api/auth/demo-request` (`auth.py:269-283`) only calls `logger.info(...)` — submitted Request Demo / Start Trial / Talk to Architect leads are **not persisted to MongoDB or dispatched via email/CRM**.
* **Enrollment Flows (`FaceEnrollmentPage.jsx`, `VoiceEnrollmentPage.jsx`, `EnrollmentManagementPage.jsx`, `hooks/useWebcam.js`, `hooks/useAudioRecorder.js`):**
  * `FaceEnrollmentPage` + `useWebcam` capture frames cleanly without active liveness challenges, perform client-side focus/lighting checks + server quality/embedding/persistence verification.
  * `VoiceEnrollmentPage` records 10–15s natural speech in PCM WAV (`encodeWavPcm16`), validates energy/clipping/duration/noise, and persists encrypted 192-d centroid.
* **Multimodal Authentication (`MultimodalAuthConsole.jsx`, 2,275 lines):**
  * Complex monolithic component coordinating `/api/v1/auth-session/start`, face verification, active liveness (`TURN_LEFT` / `TURN_RIGHT`), voice session challenge, DeepQShield video/frames, and `/api/v1/authenticate/multimodal` with countdown timer sync (`getAuthSessionStatus`), expandable per-module diagnostics, and callback return URL support for external integrations.
* **Dashboard & Secondary Pages (`frontend/src/pages/`):**
  * **`DashboardPage.jsx`:** Renders 3D canvas + fetches `/api/dashboard/stats` and `/history`. However, as noted in Section 2, v1 `/api/v1/authenticate/multimodal` never logs to `auth_logs`, so dashboard counters stay stale after v1 multimodal auths!
  * **`SettingsPage.jsx:37-41`:** **UI Stub** — `handleSavePolicy` sets `setSavedNotice(true)` in React state for 3 seconds and makes **zero backend API calls**! Selected policy/timeout is discarded on refresh.
  * **`ActivityPage.jsx:7-38`:** **Static Hardcoded Array** — displays fake timestamps (`"Just now"`, `"2 mins ago"`) and static `"140 held-out test frames"` text instead of querying backend telemetry.
  * **`SimulationPage.jsx:20-65`:** **Broken Contract** — sends attack IDs `DEEPFAKE_ONLY`, `SPOOF_LIVENESS`, `VOICE_CLONE_ATTACK`, `PQC_SIGNATURE_TAMPER`, none of which exist in `backend/app/routes/verification.py:238-251`, causing all four to hit the `else:` genuine fallback branch and return `ALLOW` instead of `BLOCK`!
  * **`EnterpriseAnalyticsPage.jsx:37`:** Hardcodes `window.open('http://localhost:8000/api/v1/analytics/audit-export', '_blank')` instead of `import.meta.env.VITE_API_URL`. Also displays the misleading hardcoded benchmark metrics from `EnterpriseAnalyticsService`.
  * **`DocumentVerificationPage.jsx` + `document_verification_service.py`:** **Not real OCR** — searches the base64 string for `TD3` regex or falls back to hardcoded `"ID-..."` / `"USA"`, and matches the cropped document face against the user's *enrolled template* instead of 1:1 matching against `live_face_b64`.
  * **Unused/Unrouted Component:** `Navbar.jsx` in `frontend/src/components/` coexists alongside `PublicNavbar.jsx`.

---

## 4. Backend, Database & Infrastructure Audit

* **Database Persistence (`backend/app/database/mongodb.py`, `repositories.py`):**
  * Motor async driver supports 10 logical collections (`users`, `face_templates`, `voice_templates`, `auth_logs`, `integration_apps`, `integration_transactions`, `verification_results`, `webhook_deliveries`, `api_usage`, `transaction_bindings`, `consumed_assertions`, `devices`, `recovery_requests`, `fraud_alerts`, `biometric_consents`), PLUS `_in_memory_*` global dictionaries.
  * **Major Reliability Risk:** `USE_IN_MEMORY_DB_FALLBACK: bool = True` (`config.py:20`, `docker-compose.yml:18`). If MongoDB is unreachable or fails a write (caught with `try...except Exception` in `repositories.py`), Nivora silently falls back to non-shared process-local memory. Meanwhile `VoiceSessionManager`, `_active_enrollment_sessions`, `_google_oauth_states`, `_custom_policies`, `_live_sessions`, and `_stored_results` **only** exist in process RAM even when MongoDB IS connected! Multi-worker Uvicorn/Gunicorn (`--workers > 1`) would immediately break sessions, enrollments, deepfake results, OAuth state, and custom policies.
* **Docker & Deployment Misconfiguration:**
  * `docker-compose.yml` builds `backend` from `./backend/Dockerfile`, which only executes `COPY . .` from inside `backend/` (`uvicorn app.main:app`). That container **excludes root-level `models/`, `security/`, `api/`, `video/`, and `checkpoints/`** — causing startup import failures (`from api.routes import ...`, `from security...`, `from models...`). Conversely, the root `Dockerfile` correctly copies `.` and sets `PYTHONPATH=/app/backend:/app`, but isn't referenced by `docker-compose.yml`.
  * `frontend/Dockerfile` runs `npm run dev -- --host 0.0.0.0` (Vite development server) rather than building `dist/` and serving behind Nginx/Caddy.
* **CI/CD & Environment Hygiene:**
  * `.github/` does not exist (`Test-Path .github` -> `False`) — zero GitHub Actions workflows, zero automated lint/test/build pipelines.
  * `backend/requirements.txt` omits ML dependencies (`torch`, `torchvision`, `facenet-pytorch`, `speechbrain`, `faster-whisper`, `soundfile`, `cryptography`, `pydantic-settings`), relying on root `pyproject.toml` / `.venv312`.
  * Workspace contains scratch/debug artifacts tracked or left in working tree (`backend/debug_module2_face_crop.jpg`, `backend/scratch/temp/debug_module2_face_crop.jpg`, `docs/nivora_*.html`).

---

## 5. Security & Compliance Audit

| Severity | Finding | File & Evidence |
| :---: | :--- | :--- |
| **CRITICAL** | **Forgeable "Dilithium-5" PQC Signatures** | `security/pqc/dilithium.py:40-60`: Computes `SHA256("DILITHIUM5_SIG_" + pk_seed + msg_hash)` where `pk_seed = secret_key[:32] == public_key[:32]`. Any attacker with the public key can forge signatures. (`security/pqc/kyber.py` is similarly SHA3-256 simulation.) |
| **CRITICAL** | **Missing Authentication & Tenant Isolation on Platform/Dashboard APIs** | `Select-String` across all routers shows only `integration.py:108,141` and `integration_gateway.py:330` enforce `Depends(...)`. Routes for `/api/dashboard/*`, `/api/v1/privacy/biometrics` (`DELETE`!), `/api/v1/devices/*`, `/api/v1/fraud/*`, `/api/v1/recovery/*`, `/api/v1/integrations/apps`, `/api/v1/integrations/verification-sessions/{id}/complete`, and `/api/v1/authenticate/multimodal` accept unauthenticated requests with arbitrary `user_id` parameters (IDOR). |
| **CRITICAL** | **Gateway Session Completion Accepts Untrusted Client Evidence** | `backend/app/routes/integration_gateway.py:460-498`: `POST /verification-sessions/{id}/complete` has no auth and scores `req.evidence` directly from caller JSON instead of reading verified `VoiceSessionManager` pipeline state. |
| **HIGH** | **Legacy Step-Up OTP Bypass & Unverified Auth Float Submission** | `backend/app/routes/verification.py:131-228`: `/api/auth/authenticate` trusts caller-submitted floats (`face_score`, etc.) to mint valid JWTs, and `/api/auth/step-up` accepts *any* 6-digit string (`len == 6 and isdigit()`) to grant `step_up_verified=True` JWTs. |
| **HIGH** | **Google OAuth Mock Token Backdoor Enabled Without ENV Guard** | `backend/app/routes/auth.py:140-163`: If `id_token.startswith("mock_google_token_")`, backend skips Google `tokeninfo` verification and mints a real session JWT regardless of `settings.ENV`. |
| **HIGH** | **Recovery OTP Exposed in API Response** | `backend/app/services/account_recovery_service.py` (via `/api/v1/recovery/initiate`) returns `dev_challenge_code` in JSON rather than sending out-of-band. |
| **HIGH** | **Hardcoded Default Secrets & Wildcard CORS** | `backend/app/config.py:14,25`: Hardcoded default `JWT_SECRET` and `BIOMETRIC_ENCRYPTION_KEY`; `main.py:31-38` combines explicit localhost origins + `"*"`. |
| **MEDIUM** | **Zero Rate Limiting Across All Endpoints** | `Select-String` found zero rate limiters (`slowapi` / Redis) on login, OTP, recovery, video upload, or inference endpoints. |
| **MEDIUM** | **AEAD `model_version` Overwrite Bug** | `security/biometric_crypto.py:73`: `encrypt_template()` stamps `"SpeechBrain_ECAPA_VoxCeleb_v2"` onto encrypted face templates as well as voice templates. |
| **INFO (Good)** | **Password & Biometric Template Crypto** | Passwords use `bcrypt` (`utils/security.py`); templates use `AES-256-GCM` AEAD with 12-byte random nonces (`biometric_crypto.py`); integration secrets use `PBKDF2-HMAC-SHA256` (`integration_service.py`); webhook dispatcher blocks private/loopback SSRF IPs (`webhook_service.py`). |

---

## 6. Testing & Verification Matrix

### Directly Executed Checks (2026-12-02)
1. **Backend Test Suite:**
   * **Command:** `.venv312\Scripts\python.exe -m pytest tests backend\tests -v`
   * **Result:** **`132 passed, 2 warnings in 20.64s`** (0 failed, 0 skipped) across all 17 test files (`tests/api/*`, `tests/face/*`, `tests/multimodal/*`, `tests/video/*`, `tests/voice/*`, `backend/tests/*`).
2. **Frontend Production Build:**
   * **Command:** `cd frontend && cmd /c "npm run build"`
   * **Result:** **Exit code `0`** (`1452 modules transformed`, `dist/index.html 5.28 kB`, `dist/assets/index-NMdc8W71.css 55.58 kB`, `dist/assets/index-DP3OZaPt.js 640.58 kB`, `built in 6.20s`).
3. **Browser E2E / UI Automation / Live Camera-Mic Integration:** `NOT VERIFIED` (no Vitest, Jest, or Playwright/Cypress suite exists in `frontend/package.json`; `scripts/test_viewports.js` is an ad-hoc script).

### Empirical Model Benchmarks vs UI/API Claims
| Module | Reported by `EnterpriseAnalyticsService` | Actual `reports/*.json` Empirical Measurement |
| :--- | :--- | :--- |
| **Face Identity** | `far=0.001, frr=0.015` (hardcoded) | `face_identity_benchmark.json`: `accuracy=0.7045, recall=0.5244 (FRR=47.56%), eer=0.32, auc=0.8391` @ `tau=0.65` |
| **Face Liveness** | `apcer=0.0, bpcer=0.0, acer=0.0` (hardcoded) | `face_liveness_benchmark.json`: `apcer=0.125, bpcer=0.6667, acer=0.3958, auc=0.6771` on 30 synthetic videos |
| **Voice Identity** | `speaker_eer=0.012` (hardcoded) | `voice_auth_benchmark.json`: `eer_speaker=0.1997, far_speaker=1.0, frr_speaker=0.0` |
| **Audio PAD** | `pad_spoof_detection_rate=0.985` (hardcoded) | `pass6_calibration_audit.json` (`v3` @ `tau=0.70`): `apcer=0.1607, bpcer=0.1176, acer=0.1392, auc=0.8883` (`v4` untested in `reports/`) |
| **DeepQShield** | `deepfake_auc=0.992` (hardcoded) | `test_evaluation.json`: `accuracy=1.0, roc_auc=1.0` (140 samples); `adversarial_results.csv`: `PGD_Acc=0.6071` |

---

## 7. AttackLab Readiness Assessment

* **Available Assets:**
  * `datasets/` contains **76 files** across 9 directories (`deepfake`: 26, `voice_fake`: 10, `genuine`: 7, `printed_photo`: 6, `screen_photo`: 6, `screen_video`: 6, `mask_3d`: 6, `replay`: 5, `borderline`: 4). Crucially, `scripts/generate_liveness_dataset.py` shows the liveness attack videos are **OpenCV geometric/affine synthetic simulations**, not captured real-world presentation attack recordings.
  * `adversarial/` (`fgsm.py`, `bim.py`, `pgd.py`, `evaluation.py`) + `scripts/run_adversarial_eval.py` provide working gradient-based adversarial perturbation testing against DeepQShield.
  * `scripts/sample_banking_app.py` and `scripts/sample_external_client.py` demonstrate external client integration flows against `/api/v1/integrations/`.
* **What Blocks a Credible Interactive AttackLab:**
  * `SimulationPage.jsx` currently hits `/api/auth/simulate` with mismatched enum IDs (`DEEPFAKE_ONLY`, etc.) that fall back to hardcoded `GENUINE_USER` numbers rather than running real ML pipelines on actual attack media.
  * No media-replay harness feeds `datasets/` audio/video files through live `/api/v1/authenticate/multimodal` to display side-by-side raw model scores, latency, FFT/LBP/spectral evidence, and PQC signatures.

---

## 8. Honest Completion Percentages by Subsystem

| Subsystem | Completion | Rationale |
| :--- | :---: | :--- |
| **1. Face Identity Pipeline** | **75%** | Solid enrollment/verification + AES-GCM + tests pass, but high FRR (47.56%) on held-out benchmark, Haar cascade dependency, and AEAD `model_version` bug. |
| **2. Face Liveness Pipeline** | **60%** | Passive CNN + heuristics + active challenges work in code, but benchmarked only on 30 synthetic videos (BPCER 66.67%) and `FaceLivenessConsole` omits active challenge parameter. |
| **3. Voice Identity & Audio PAD** | **70%** | Strong natural speech enrollment, ECAPA-TDNN + PAD v4 checkpoints, and 25 passing tests; held back by high speaker benchmark EER (19.97%), missing `v4` benchmark JSON, and unvalidated ASR phrase enforcement. |
| **4. DeepQShield Deepfake Engine** | **80%** | Real ResNeXt+LWE+Attention checkpoint, batched tracking/quality pipeline, adversarial scripts, and 100% test-set metrics; threshold drift & RAM-only result storage remain. |
| **5. Module 5 Fusion & Gateway** | **55%** | Good architectural structure (hard gates, policy engine, tx binding, webhooks), but split into 3 incompatible pipelines, client-supplied evidence flaw on `/complete`, and broken template threshold schema. |
| **6. Platform Security & Auth** | **30%** | Strong AEAD/bcrypt/SSRF primitives undermined by missing JWT auth/RBAC across most endpoints, forgeable Dilithium simulation, mock Google token backdoor, recovery OTP leak, and no rate limiting. |
| **7. Frontend UX & Enterprise Portal** | **75%** | Polished UI, theming, webcam/mic hooks, and clean Vite build; penalized by stubbed `SettingsPage`/`ActivityPage`, broken `SimulationPage` presets, hardcoded URLs, and cold pre-mount loader visibility. |
| **8. DevOps, DB & CI/CD** | **25%** | Broken `backend/Dockerfile`, dev-mode `frontend/Dockerfile`, non-persistent RAM stores, silent in-memory DB fallback, and zero CI/CD workflows. |
| **9. AttackLab Readiness** | **40%** | Good white-box adversarial scripts and sample fixtures, but synthetic liveness clips and disconnected UI simulator. |
| **Overall Product Readiness** | **~58%** | Strong multi-module prototype / v0.8 engineering foundation; requires focused security hardening, pipeline unification, and real-world dataset validation before production/enterprise launch. |

---

## 9. Two-Colleague Work Allocation Plan

To eliminate merge conflicts and parallelize efficiently without touching locked ML architectures until security & plumbing are fixed:

### Track A — Backend Security, Auth Hardening, Gateway Unification & DevOps (Owner 1)
1. **Enforce AuthZ & Close Critical Security Holes:** Add JWT `get_current_user` + tenant ownership checks (`Depends`) to `/api/dashboard/*`, `/api/v1/privacy/*`, `/api/v1/devices/*`, `/api/v1/fraud/*`, `/api/v1/integrations/apps|policies|webhooks|analytics`, and `/api/v1/deepfake/*`. Gate `mock_google_token_*` behind explicit `ENV == "test"`, strip `dev_challenge_code` from recovery responses, retire legacy `/api/auth/step-up`, `/api/auth/simulate`, `/api/auth/enroll-face`, and consolidate `/api/v1/integration` vs `/api/v1/integrations`.
2. **Fix Module 5 Server-Authoritative Evidence & Persistence:** Update `/api/v1/integrations/verification-sessions/{id}/complete` to read evidence from server-side `VoiceSessionManager` (not caller JSON), persist custom policies/sessions/deepfake results to MongoDB (or Redis), write all `/api/v1/authenticate/multimodal` outcomes to `AuthLogRepository`, and flatten `IndustryTemplatesService` policy keys to match `AdaptiveDecisionEngine`.
3. **Replace Simulated PQC + Fix Crypto Metadata + Add Rate Limiting:** Replace `security/pqc/dilithium.py` and `crypto_assertion_service.py` with real asymmetric signatures (Ed25519/ECDSA immediately, or real `liboqs`/`pqcrypto` bindings if PQC is required — never publish forgeable schemes), fix `encrypt_template()` `model_version` parameter, fail-closed on missing prod `JWT_SECRET`/`BIOMETRIC_ENCRYPTION_KEY`/`USE_IN_MEMORY_DB_FALLBACK`, and add `slowapi` rate limits.
4. **Fix Docker & CI:** Point `docker-compose.yml` to root `Dockerfile`, convert `frontend/Dockerfile` to multi-stage build + Nginx, add `.github/workflows/ci.yml` running `pytest` + `npm run build`.

### Track B — Biometric Calibration, Analytics Honesty, Frontend Completion & AttackLab (Owner 2)
1. **Connect Stubbed & Broken Frontend Pages:** Wire `SettingsPage.jsx` policy settings to real `DynamicPolicyEngine` backend endpoints; replace static arrays in `ActivityPage.jsx` with real `AuthLogRepository` telemetry; update `EnterpriseAnalyticsPage.jsx` to use `VITE_API_URL`; pass `challengeType` in `FaceLivenessConsole.jsx`; fix `index.html` pre-mount loader delay/UX (or add subtle 500ms delayed reveal for recovery buttons so normal loads don't flash "Hard Reload / Reset Cache").
2. **Make Benchmarks & Document Verification Honest:** Fix `EnterpriseAnalyticsService` to dynamically parse real `reports/*.json` metrics (fixing `"attack_breakdown"` key mismatch and removing fabricated hardcoded numbers); either integrate real OCR (Tesseract/PaddleOCR) + live-to-portrait 1:1 matching in `DocumentVerificationService` or mark MRZ parsing explicitly experimental.
3. **Calibrate Thresholds & Validate `PAD v4` + AttackLab:** Reconcile `FACE_MATCH_THRESHOLD` (`0.65` vs 47.6% FRR), `VOICE_MATCH_THRESHOLD` (`0.55` vs `0.65`), and `DEEPFAKE_THRESHOLD` (`0.50`–`0.70`); run and commit `reports/voice_pad_v4_benchmark.json`; wire `SimulationPage.jsx` / AttackLab to execute genuine backend inference against real curated media samples (face swap, replay, TTS voice clone) instead of preset float tables; add frontend Vitest/Playwright E2E tests.

---

## 10. Prioritized Industry-Readiness Roadmap

### P0 — Critical Security & Deployment Blockers (Must Fix Before Any External Demo/Staging)
1. Enforce JWT/tenant authentication on all private, admin, privacy (`DELETE`), device, recovery, and gateway endpoints; fix `/verification-sessions/{id}/complete` to forbid client-supplied `req.evidence`.
2. Remove or replace forgeable `dilithium.py` simulation with real asymmetric signing (`Ed25519` / `liboqs`), and remove production `mock_google_token_*` & hardcoded `/api/auth/step-up` 6-digit OTP bypass.
3. Fix `backend/Dockerfile` vs root `Dockerfile` packaging mismatch, require non-default `JWT_SECRET` / `BIOMETRIC_ENCRYPTION_KEY` in non-dev `ENV`, and persist demo/trial inquiries instead of logging only.

### P1 — Architectural Unification & Core Functionality
4. Unify the 3 decision pipelines (`MultimodalFusionService`, `AdaptiveDecisionEngine`, legacy `RiskEngine`) into one canonical state machine writing uniform `AuthLogRepository` records; fix `IndustryTemplatesService` schema mismatch and `encrypt_template()` `model_version` bug.
5. Move volatile in-memory state (`VoiceSessionManager`, custom policies, `_stored_results`, OAuth states) to MongoDB/Redis; integrate `slowapi` rate limiting and async webhook retry queues.
6. Replace stubbed UI logic (`SettingsPage.jsx`, `ActivityPage.jsx`, `EnterpriseAnalyticsPage.jsx` hardcoded URL/metrics, `FaceLivenessConsole.jsx` missing challenge) and add a delayed/cleaner loading transition in `index.html`.

### P2 — Empirical Generalization, AttackLab & Compliance Maturity
7. Curate real physical-spoof video & diverse voice/deepfake evaluation sets (replacing 30 synthetic `cv2.ellipse` liveness clips), benchmark `trained_pad_model_v4.pt`, and calibrate production thresholds (`FAR`/`FRR`/`APCER`/`BPCER`) empirically.
8. Build real media-driven AttackLab on top of `/api/v1/authenticate/multimodal` + `adversarial/`, integrate real OCR + portrait-to-selfie matching in `DocumentVerificationService`, and add Playwright E2E + GitHub Actions CI.
