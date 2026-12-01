import React, { useState, useEffect, useRef, useCallback } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { ShieldCheck, Camera, CheckCircle2, AlertCircle, Loader2, RefreshCw } from 'lucide-react';
import { useWebcam, computeFaceRegionQuality } from '../hooks/useWebcam';
import { enrollFaceApi, getFaceTemplateStatus, getBiometricConsentStatusApi, recordBiometricConsentApi } from '../services/api';
import { useAuth } from '../auth/AuthContext';
import { ThemeToggle } from '../components/ThemeToggle';

const TARGET_SAMPLES = 6;
const MAX_SCAN_ATTEMPTS = 50;
const MIN_FACE_BLUR_VAR = 50.0; // Matches backend VideoQualityChecker.min_blur_var

export const FaceEnrollmentPage = () => {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const { user, setOnboardingStep } = useAuth();
  const webcam = useWebcam();

  const {
    videoRef,
    canvasRef,
    isCameraActive,
    cameraError,
    startCamera,
    stopCamera,
    waitForFrame,
  } = webcam;

  const isReenroll = searchParams.get('mode') === 'reenroll' || user?.onboarding_step === null;

  const [hasConsent, setHasConsent] = useState(true);
  const [consentLoading, setConsentLoading] = useState(false);
  const [step, setStep] = useState('IDLE'); // 'IDLE' | 'SCANNING' | 'SAVING' | 'COMPLETE' | 'FAILED'
  const [sampleCount, setSampleCount] = useState(0);
  const [qualityHint, setQualityHint] = useState('Center your face inside the guide in even lighting.');
  const [error, setError] = useState(null);
  const [savedMeta, setSavedMeta] = useState(null);

  const captureRunningRef = useRef(false);
  const autoStartedRef = useRef(false);
  const mountedRef = useRef(true);
  const lastVideoTimeRef = useRef(-1);
  const faceDetectorRef = useRef(null);

  useEffect(() => {
    mountedRef.current = true;
    let cancelled = false;

    if (typeof window !== 'undefined' && 'FaceDetector' in window && !faceDetectorRef.current) {
      try {
        faceDetectorRef.current = new window.FaceDetector({ fastMode: true, maxDetectedFaces: 2 });
      } catch (e) {
        faceDetectorRef.current = null;
      }
    }

    const checkConsent = async () => {
      if (user?.user_id) {
        try {
          const res = await getBiometricConsentStatusApi(user.user_id);
          if (cancelled) return;
          if (res?.has_active_consent === false) {
            setHasConsent(false);
            return;
          }
        } catch (e) {}
      }
      if (cancelled) return;
      try {
        await startCamera();
      } catch (e) {
        if (!cancelled && mountedRef.current) {
          setError(e?.message || 'Unable to access live camera.');
          setStep('FAILED');
        }
      }
    };
    checkConsent();

    return () => {
      cancelled = true;
      mountedRef.current = false;
      captureRunningRef.current = false;
      stopCamera();
    };
  }, [user?.user_id, startCamera, stopCamera]);

  const handleGrantConsent = async () => {
    setConsentLoading(true);
    setError(null);
    try {
      await recordBiometricConsentApi({
        user_id: user?.user_id || 'anonymous_user',
        tenant_id: user?.organization || 'default_enterprise',
        purpose: 'MULTIMODAL_AUTHENTICATION_AND_FRAUD_PREVENTION',
        retention_days: 365,
        jurisdiction: 'BIPA_AND_GDPR_COMPLIANT'
      });
      setHasConsent(true);
      await startCamera();
    } catch (err) {
      setError('Failed to record biometric consent. Please try again.');
    } finally {
      setConsentLoading(false);
    }
  };

  const evaluateFrameLocally = useCallback(async () => {
    const video = videoRef.current;
    if (!video || !video.srcObject || video.readyState < 2 || video.videoWidth === 0 || video.videoHeight === 0) {
      return { ok: false, transient: true, reason: 'Waiting for camera video stream...' };
    }

    // Ensure a newly rendered camera frame rather than re-sampling the same video frame
    if (video.currentTime === lastVideoTimeRef.current) {
      return { ok: false, transient: true, reason: 'Waiting for next camera frame...' };
    }
    lastVideoTimeRef.current = video.currentTime;

    const canvas = canvasRef.current || document.createElement('canvas');
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    const ctx = canvas.getContext('2d', { willReadFrequently: true });
    ctx.drawImage(video, 0, 0, canvas.width, canvas.height);

    let detectedBox = null;
    if (faceDetectorRef.current) {
      try {
        const faces = await faceDetectorRef.current.detect(canvas);
        if (faces && faces.length > 1) {
          return { ok: false, reason: 'Multiple faces detected. Only one person may be in frame.' };
        }
        if (faces && faces.length === 1 && faces[0].boundingBox) {
          detectedBox = faces[0].boundingBox;
          if (detectedBox.width < 80 || detectedBox.height < 80) {
            return { ok: false, reason: 'Face is too far away. Move closer to the camera.' };
          }
        }
      } catch (e) {
        // Ignore browser FaceDetector runtime issues and fall back to centered ROI
      }
    }

    const { laplacianVariance, brightness } = computeFaceRegionQuality(
      ctx,
      canvas.width,
      canvas.height,
      detectedBox
    );

    if (brightness < 40) {
      return { ok: false, reason: 'Lighting is too dark. Move to a brighter area.' };
    }
    if (brightness > 220) {
      return { ok: false, reason: 'Lighting is too bright. Reduce direct glare.' };
    }
    if (laplacianVariance < MIN_FACE_BLUR_VAR) {
      return { ok: false, reason: 'Camera focus is soft. Hold steady and face the camera.' };
    }

    const dataUrl = canvas.toDataURL('image/jpeg', 0.92);
    return { ok: true, dataUrl, reason: 'Lighting & sharpness look good. Capturing samples...' };
  }, [videoRef, canvasRef]);

  const runAutoCaptureAndSave = useCallback(async () => {
    if (captureRunningRef.current || !user?.user_id) return;
    captureRunningRef.current = true;

    setError(null);
    setSavedMeta(null);
    setSampleCount(0);
    lastVideoTimeRef.current = -1;
    setStep('SCANNING');
    setQualityHint('Stabilizing camera autofocus and lighting...');

    try {
      await waitForFrame();
      // Allow hardware webcam autofocus & auto-exposure to settle after stream activation
      await new Promise((r) => setTimeout(r, 850));

      const suitableFrames = [];
      let lastNonTransientHint = 'Hold still and look directly into the camera.';

      for (let attempt = 0; attempt < MAX_SCAN_ATTEMPTS && suitableFrames.length < TARGET_SAMPLES; attempt++) {
        if (!mountedRef.current) return;

        const check = await evaluateFrameLocally();
        if (!check.transient) {
          lastNonTransientHint = check.reason;
          if (mountedRef.current) setQualityHint(check.reason);
        }

        if (check.ok && check.dataUrl) {
          suitableFrames.push(check.dataUrl);
          if (mountedRef.current) setSampleCount(suitableFrames.length);
        }

        if (suitableFrames.length < TARGET_SAMPLES) {
          await new Promise((r) => setTimeout(r, check.transient ? 90 : 200));
        }
      }

      if (!mountedRef.current) return;

      if (suitableFrames.length < 3) {
        throw new Error(
          `Could not capture enough suitable face frames (${suitableFrames.length}/3). ${lastNonTransientHint}`
        );
      }

      setStep('SAVING');
      setQualityHint('Verifying single face, generating 512-d embedding & encrypting template...');

      // Registration only captures and saves face biometrics (no active liveness challenge)
      const res = await enrollFaceApi(user.user_id, suitableFrames);
      if (!res?.success || !res?.template_id) {
        throw new Error(res?.message || 'Face registration failed quality or single-face checks.');
      }

      // Confirm encrypted persistence in database before showing success
      const persisted = await getFaceTemplateStatus(user.user_id);
      if (
        !persisted?.enrolled ||
        persisted?.template?.template_id !== res.template_id ||
        !persisted?.template?.encrypted
      ) {
        throw new Error(
          'Encrypted face template could not be verified in database storage. Any previous template has been preserved.'
        );
      }

      if (!mountedRef.current) return;
      setSavedMeta(res);
      setStep('COMPLETE');
    } catch (err) {
      if (!mountedRef.current) return;
      console.error('Face registration error:', err);
      const detail = err?.response?.data?.detail;
      const detailMsg =
        (typeof detail === 'string' ? detail : detail?.message) ||
        err?.message ||
        'Face registration failed. Ensure good lighting and only one face in view.';
      setError(detailMsg);
      setStep('FAILED');
    } finally {
      captureRunningRef.current = false;
    }
  }, [user?.user_id, waitForFrame, evaluateFrameLocally]);

  useEffect(() => {
    if (hasConsent && isCameraActive && !autoStartedRef.current && step === 'IDLE') {
      autoStartedRef.current = true;
      runAutoCaptureAndSave();
    }
  }, [hasConsent, isCameraActive, step, runAutoCaptureAndSave]);

  const handleRetry = async () => {
    setError(null);
    if (!isCameraActive) {
      try {
        await startCamera();
      } catch (e) {
        setError(e?.message || 'Camera access failed.');
        setStep('FAILED');
        return;
      }
    }
    runAutoCaptureAndSave();
  };

  return (
    <div className="min-h-screen bg-slate-50 text-slate-800 flex items-center justify-center p-4 font-sans selection:bg-blue-600 selection:text-white relative overflow-hidden">
      <div className="absolute top-1/4 left-1/4 w-96 h-96 bg-blue-100/60 rounded-full blur-3xl pointer-events-none" />
      <div className="absolute bottom-1/4 right-1/4 w-96 h-96 bg-indigo-100/60 rounded-full blur-3xl pointer-events-none" />

      <div className="w-full max-w-lg bg-white rounded-2xl border border-slate-200/80 shadow-xl p-6 sm:p-8 space-y-6 text-center relative z-10">
        {/* Brand Header */}
        <div className="relative space-y-2">
          <div className="absolute right-0 top-0">
            <ThemeToggle compact />
          </div>
          <div className="w-12 h-12 rounded-xl bg-blue-600 mx-auto flex items-center justify-center shadow-md shadow-blue-500/20">
            <ShieldCheck className="w-6 h-6 text-white" />
          </div>
          <h1 className="text-2xl font-extrabold tracking-tight text-slate-900 font-mono">NIVORA</h1>
          <p className="text-xs text-slate-500 font-medium">Biometric Identity Registration</p>
        </div>

        <div className="space-y-1">
          <h2 className="text-lg font-bold text-slate-900">
            {isReenroll ? 'Re-Enroll Face Profile' : 'Step 1 of 2: Face Registration'}
          </h2>
          <p className="text-xs text-slate-500">
            Look naturally into your live camera. NIVORA automatically checks lighting, sharpness, and single-face framing to enroll your encrypted template.
          </p>
        </div>

        {!hasConsent ? (
          <div className="p-6 rounded-2xl bg-white border border-slate-200 text-left space-y-4 shadow-xs">
            <div className="flex items-center gap-2.5 text-blue-600">
              <ShieldCheck className="w-5 h-5 shrink-0" />
              <h3 className="text-sm font-bold text-slate-900">Explicit Biometric Consent Required</h3>
            </div>
            <p className="text-xs text-slate-600 leading-relaxed">
              Before activating your camera or collecting facial data, NIVORA requires informed consent under BIPA (740 ILCS 14) and GDPR Article 9:
            </p>
            <ul className="text-xs text-slate-600 space-y-2 list-disc pl-4">
              <li><strong>Purpose:</strong> Face quality validation and 512-dimensional identity template generation.</li>
              <li><strong>Protection:</strong> Templates are encrypted with AES-256-GCM AEAD keys. <em>Zero raw camera frames or videos are permanently stored.</em></li>
              <li><strong>Retention:</strong> Maximum 365 days or until consent withdrawal in Settings / Biometric Profiles.</li>
            </ul>
            <button
              type="button"
              onClick={handleGrantConsent}
              disabled={consentLoading}
              className="w-full py-3 rounded-xl bg-blue-600 hover:bg-blue-700 text-white font-semibold text-xs shadow-md shadow-blue-500/20 disabled:opacity-50 transition flex items-center justify-center gap-2 cursor-pointer"
            >
              {consentLoading ? <Loader2 className="w-4 h-4 animate-spin" /> : <ShieldCheck className="w-4 h-4" />}
              <span>{consentLoading ? 'Recording Consent...' : 'I Consent & Continue to Camera'}</span>
            </button>
          </div>
        ) : (
          <>
            {error && (
              <div role="alert" className="p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs flex items-start space-x-2 font-medium text-left">
                <AlertCircle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
                <span>{error}</span>
              </div>
            )}

            {/* Live Webcam Viewport */}
            <div className="relative aspect-video rounded-xl bg-slate-900 overflow-hidden border border-slate-200 shadow-inner flex items-center justify-center">
              <video
                ref={videoRef}
                autoPlay
                playsInline
                muted
                className="w-full h-full object-cover transform -scale-x-100"
              />
              <canvas ref={canvasRef} className="hidden" />

              {isCameraActive && step !== 'COMPLETE' && (
                <div className="absolute inset-0 pointer-events-none flex items-center justify-center">
                  <div className="w-36 h-44 sm:w-40 sm:h-48 rounded-full border-2 border-dashed border-blue-400/60 shadow-[0_0_0_9999px_rgba(2,6,23,0.18)]" />
                </div>
              )}

              {(step === 'SCANNING' || step === 'SAVING') && (
                <div className="absolute inset-x-0 bottom-3 mx-4 p-2.5 rounded-lg bg-slate-900/85 backdrop-blur-sm border border-blue-500/40 text-white flex items-center justify-between gap-2 text-xs">
                  <span className="font-medium text-blue-300 truncate">{qualityHint}</span>
                  <span className="font-mono text-[11px] text-slate-200 shrink-0">
                    {step === 'SAVING' ? 'Encrypting...' : `${sampleCount}/${TARGET_SAMPLES}`}
                  </span>
                </div>
              )}

              {!isCameraActive && (
                <div className="absolute inset-0 bg-slate-900/90 flex flex-col items-center justify-center text-white space-y-2 p-4">
                  <Camera className="w-8 h-8 text-slate-400 animate-pulse" />
                  <p className="text-xs font-mono text-slate-300">
                    {cameraError || 'Initializing Live Camera...'}
                  </p>
                </div>
              )}
            </div>

            {/* Enrollment Stage Progress */}
            <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-3">
              <div className="flex items-center justify-between text-[11px] font-mono font-bold text-slate-500 uppercase tracking-wider">
                <span>Face Registration Pipeline</span>
                <span>{sampleCount}/{TARGET_SAMPLES} samples</span>
              </div>

              <div className="grid grid-cols-3 gap-2 text-[11px] font-mono">
                <div className={`p-2 rounded-lg border transition-all ${
                  step === 'SCANNING'
                    ? 'bg-blue-50 border-blue-200 text-blue-700 font-bold'
                    : step === 'SAVING' || step === 'COMPLETE'
                    ? 'bg-emerald-50 border-emerald-200 text-emerald-700 font-semibold'
                    : 'bg-white border-slate-200 text-slate-400'
                }`}>
                  1. Auto Capture
                </div>

                <div className={`p-2 rounded-lg border transition-all ${
                  step === 'SAVING'
                    ? 'bg-blue-50 border-blue-200 text-blue-700 font-bold'
                    : step === 'COMPLETE'
                    ? 'bg-emerald-50 border-emerald-200 text-emerald-700 font-semibold'
                    : 'bg-white border-slate-200 text-slate-400'
                }`}>
                  2. Quality &amp; Encrypt
                </div>

                <div className={`p-2 rounded-lg border transition-all ${
                  step === 'COMPLETE'
                    ? 'bg-emerald-50 border-emerald-200 text-emerald-700 font-bold'
                    : 'bg-white border-slate-200 text-slate-400'
                }`}>
                  3. Saved to DB
                </div>
              </div>
            </div>

            {/* Action / Status Footer */}
            {step === 'COMPLETE' ? (
              <div className="space-y-4">
                <div className="p-4 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs font-semibold flex items-center justify-center gap-2">
                  <CheckCircle2 className="w-5 h-5 text-emerald-600 shrink-0" />
                  <span>
                    Face template encrypted and persisted ({savedMeta?.samples_valid || sampleCount} quality samples).
                  </span>
                </div>

                {isReenroll ? (
                  <button
                    type="button"
                    onClick={() => navigate('/enrollment')}
                    className="w-full py-3.5 rounded-xl bg-blue-600 hover:bg-blue-700 text-white font-semibold text-xs shadow-md shadow-blue-500/20 transition cursor-pointer"
                  >
                    Return to Biometric Profiles
                  </button>
                ) : (
                  <button
                    type="button"
                    onClick={() => {
                      setOnboardingStep('VOICE');
                      navigate('/enroll-voice');
                    }}
                    className="w-full py-3.5 rounded-xl bg-blue-600 hover:bg-blue-700 text-white font-semibold text-xs shadow-md shadow-blue-500/20 transition cursor-pointer flex items-center justify-center gap-2"
                  >
                    <span>Continue to Voice Registration (Step 2 of 2) →</span>
                  </button>
                )}
              </div>
            ) : step === 'FAILED' ? (
              <div className="flex gap-3">
                {isReenroll && (
                  <button
                    type="button"
                    onClick={() => navigate('/enrollment')}
                    className="w-1/3 py-3.5 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 font-semibold text-xs transition cursor-pointer"
                  >
                    Cancel
                  </button>
                )}
                <button
                  type="button"
                  onClick={handleRetry}
                  className="flex-1 py-3.5 rounded-xl bg-blue-600 hover:bg-blue-700 text-white font-semibold text-xs shadow-md shadow-blue-500/20 transition flex items-center justify-center gap-2 cursor-pointer"
                >
                  <RefreshCw className="w-4 h-4" />
                  <span>Retry Face Capture</span>
                </button>
              </div>
            ) : (
              <button
                type="button"
                disabled
                className="w-full py-3.5 rounded-xl bg-blue-600 text-white font-semibold text-xs opacity-80 flex items-center justify-center gap-2"
              >
                <Loader2 className="w-4 h-4 animate-spin" />
                <span>
                  {step === 'SAVING'
                    ? 'Encrypting & Saving Face Template...'
                    : isCameraActive
                    ? `Capturing Face Samples (${sampleCount}/${TARGET_SAMPLES})...`
                    : 'Waiting for Camera...'}
                </span>
              </button>
            )}
          </>
        )}

        <div className="pt-2 border-t border-slate-100 flex items-center justify-center gap-2 text-[10px] text-slate-400 font-mono">
          <ShieldCheck className="w-3.5 h-3.5 text-blue-600" />
          <span>InceptionResnetV1 512-d • Quality &amp; Single-Face Gate • AES-256-GCM</span>
        </div>
      </div>
    </div>
  );
};

export default FaceEnrollmentPage;
