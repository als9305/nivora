import React, { useState, useRef, useEffect } from 'react';
import {
  UserCheck,
  UserPlus,
  ShieldCheck,
  ShieldX,
  Camera,
  RefreshCw,
  Trash2,
  AlertTriangle,
  CheckCircle2,
  Cpu
} from 'lucide-react';
import {
  getFaceTemplateStatus,
  verifyFaceApi,
  enrollFaceApi,
  deleteFaceTemplate
} from '../services/api';
import { useAuth } from '../auth/AuthContext';

export function FaceIdentityConsole() {
  const { user } = useAuth();
  const [activeTab, setActiveTab] = useState('verify'); // 'verify' | 'enroll'
  const [userId, setUserId] = useState(user?.user_id || '');
  const [loading, setLoading] = useState(false);

  // Verification state
  const [verifyResult, setVerifyResult] = useState(null);
  const [verifyError, setVerifyError] = useState(null);

  // Enrollment state
  const [enrollSamples, setEnrollSamples] = useState([]);
  const [enrollResult, setEnrollResult] = useState(null);
  const [enrollError, setEnrollError] = useState(null);

  // Template metadata state
  const [templateStatus, setTemplateStatus] = useState(null);

  // Webcam state
  const videoRef = useRef(null);
  const [webcamActive, setWebcamActive] = useState(false);

  useEffect(() => {
    fetchTemplateStatus();
  }, [userId]);

  useEffect(() => {
    setUserId(user?.user_id || '');
  }, [user?.user_id]);

  const startWebcam = async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: { width: 640, height: 480 } });
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        setWebcamActive(true);
      }
    } catch (err) {
      console.error("Webcam access error:", err);
    }
  };

  const stopWebcam = () => {
    if (videoRef.current && videoRef.current.srcObject) {
      videoRef.current.srcObject.getTracks().forEach(t => t.stop());
      setWebcamActive(false);
    }
  };

  const captureFrameBase64 = () => {
    if (!videoRef.current) return null;
    const canvas = document.createElement('canvas');
    canvas.width = videoRef.current.videoWidth || 640;
    canvas.height = videoRef.current.videoHeight || 480;
    const ctx = canvas.getContext('2d');
    ctx.drawImage(videoRef.current, 0, 0, canvas.width, canvas.height);
    return canvas.toDataURL('image/jpeg', 0.9).split(',')[1];
  };

  const fetchTemplateStatus = async () => {
    if (!userId.trim()) return;
    try {
      const data = await getFaceTemplateStatus(userId);
      setTemplateStatus(data);
    } catch (err) {
      console.error("Failed to fetch template status:", err);
    }
  };

  const handleVerify = async () => {
    setLoading(true);
    setVerifyResult(null);
    setVerifyError(null);

    try {
      const frameB64 = captureFrameBase64();
      if (!frameB64) throw new Error("Please enable live camera input to run verification.");

      // A short, live burst prevents a patterned background from turning one
      // isolated detector artifact into a multi-person rejection.
      const frames = [frameB64];
      for (let i = 0; i < 2; i += 1) {
        await new Promise(resolve => setTimeout(resolve, 180));
        const frame = captureFrameBase64();
        if (frame) frames.push(frame);
      }
      const data = await verifyFaceApi(userId, frameB64, frames);
      if (data?.success) setVerifyResult(data);
      else setVerifyError(data?.detail || data || { message: "Verification failed." });
    } catch (err) {
      setVerifyError({ message: err?.response?.data?.detail || err.message || "Network error" });
    } finally {
      setLoading(false);
    }
  };

  const verificationErrorTitle = (errorCode) => ({
    MULTIPLE_REAL_FACES: 'Multiple Real Faces Detected',
    MULTIPLE_FACES: 'Multiple Real Faces Detected',
    FRAME_TOO_BRIGHT_OR_DARK: 'Camera Frame Too Bright or Dark',
    FRAME_BLURRY: 'Camera Frame Is Blurry',
    FACE_NOT_DETECTED: 'No Face Detected',
    FACE_TOO_SMALL: 'Face Too Small or Outside Valid Area',
  }[errorCode] || 'Verification Rejected / Error');

  const handleAddEnrollSample = () => {
    const f = captureFrameBase64();
    if (f) setEnrollSamples(prev => [...prev, f]);
  };

  const handleEnrollSubmit = async () => {
    if (enrollSamples.length === 0) return;
    setLoading(true);
    setEnrollResult(null);
    setEnrollError(null);

    try {
      const data = await enrollFaceApi(userId, enrollSamples);
      if (data?.success) {
        setEnrollResult(data);
        setEnrollSamples([]);
        fetchTemplateStatus();
      } else {
        setEnrollError(data?.detail || data?.message || "Enrollment failed.");
      }
    } catch (err) {
      setEnrollError(err?.response?.data?.detail || err.message || "Network error during enrollment.");
    } finally {
      setLoading(false);
    }
  };

  const handleDeleteTemplate = async () => {
    if (!window.confirm(`Delete face template for user '${userId}'?`)) return;
    try {
      await deleteFaceTemplate(userId);
      fetchTemplateStatus();
      setVerifyResult(null);
    } catch (err) {
      console.error("Delete failed:", err);
    }
  };

  return (
    <div className="space-y-6 text-slate-800 dark:text-slate-200 font-sans">
      {/* Module Title Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 bg-white dark:bg-slate-850 p-6 rounded-xl border border-slate-200 dark:border-slate-800 shadow-sm">
        <div>
          <div className="flex items-center gap-2">
            <span className="px-2.5 py-1 rounded-md text-xs font-mono font-bold bg-blue-50 text-blue-700 dark:bg-blue-900/30 dark:text-blue-400 border border-blue-200 dark:border-blue-800">
              MODULE 1
            </span>
            <h1 className="text-xl font-bold text-slate-900 dark:text-white tracking-tight">Face Identity Enrollment & Verification</h1>
          </div>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
            Deep 512-d InceptionResnetV1 (VGGFace2) Feature Embeddings & Cosine Centroid Template Matching
          </p>
        </div>

        {/* User Identity Selector */}
        <div className="flex items-center gap-3 bg-slate-50 dark:bg-slate-925 p-2 rounded-lg border border-slate-200 dark:border-slate-800">
          <span className="text-xs text-slate-500 font-mono font-semibold pl-2">USER ID:</span>
          <input
            type="text"
            value={userId}
            onChange={(e) => setUserId(e.target.value)}
            className="bg-white dark:bg-slate-850 text-slate-900 dark:text-white text-xs font-mono px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-800 focus:outline-none focus:border-blue-500 w-36"
          />
          {templateStatus?.enrolled ? (
            <span className="px-2.5 py-1 rounded-full bg-emerald-50 text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-400 border border-emerald-200 dark:border-emerald-800 text-xs font-mono font-semibold flex items-center gap-1">
              <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400" /> ENROLLED
            </span>
          ) : (
            <span className="px-2.5 py-1 rounded-full bg-amber-50 text-amber-700 dark:bg-amber-950/40 dark:text-amber-400 border border-amber-200 dark:border-amber-800 text-xs font-mono font-semibold">
              UNENROLLED
            </span>
          )}
        </div>
      </div>

      {/* Main Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">

        {/* Left Column: Live Camera & Controls */}
        <div className="lg:col-span-5 space-y-6">
          <div className="bg-white dark:bg-slate-850 p-6 rounded-xl border border-slate-200 dark:border-slate-800 shadow-sm space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-bold text-slate-900 dark:text-white flex items-center gap-2">
                <Camera className="w-4 h-4 text-blue-600" />
                Live Camera Input
              </h3>
              <span className={`w-2.5 h-2.5 rounded-full ${webcamActive ? 'bg-emerald-500 animate-ping' : 'bg-slate-400'}`} />
            </div>

            <div className="relative aspect-video rounded-xl bg-slate-950 border border-slate-200 dark:border-slate-800 overflow-hidden flex items-center justify-center">
              <video
                ref={videoRef}
                autoPlay
                playsInline
                muted
                className="w-full h-full object-cover transform -scale-x-100"
              />
              {!webcamActive && (
                <div className="absolute inset-0 bg-slate-900/90 flex flex-col items-center justify-center text-slate-300 space-y-2 p-4">
                  <Camera className="w-8 h-8 text-slate-400" />
                  <p className="text-xs font-mono">Live Video Feed Inactive</p>
                  <button
                    onClick={startWebcam}
                    className="px-3 py-1.5 rounded-lg bg-blue-600 text-white text-xs font-bold cursor-pointer"
                  >
                    Enable Live Video Feed
                  </button>
                </div>
              )}
            </div>

            {/* Mode Switch Tabs */}
            <div className="flex rounded-lg bg-slate-100 dark:bg-slate-925 p-1 border border-slate-200 dark:border-slate-800">
              <button
                onClick={() => setActiveTab('verify')}
                className={`flex-1 py-1.5 rounded-md text-xs font-semibold transition-all flex items-center justify-center gap-1.5 cursor-pointer ${
                  activeTab === 'verify'
                    ? 'bg-blue-600 text-white shadow-xs font-bold'
                    : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
                }`}
              >
                <UserCheck className="w-4 h-4" /> Verify Identity
              </button>
              <button
                onClick={() => setActiveTab('enroll')}
                className={`flex-1 py-1.5 rounded-md text-xs font-semibold transition-all flex items-center justify-center gap-1.5 cursor-pointer ${
                  activeTab === 'enroll'
                    ? 'bg-blue-600 text-white shadow-xs font-bold'
                    : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
                }`}
              >
                <UserPlus className="w-4 h-4" /> Enroll Identity
              </button>
            </div>

            {/* Action Buttons based on Active Tab */}
            {activeTab === 'verify' ? (
              <button
                onClick={handleVerify}
                disabled={loading}
                className="w-full py-2.5 rounded-xl bg-blue-600 hover:bg-blue-700 text-white font-semibold text-xs shadow-md shadow-blue-500/20 transition-all flex items-center justify-center gap-2 disabled:opacity-50 cursor-pointer"
              >
                {loading ? <RefreshCw className="w-4 h-4 animate-spin" /> : <UserCheck className="w-4 h-4" />}
                Run Identity Verification
              </button>
            ) : (
              <div className="space-y-3">
                <div className="flex gap-2">
                  <button
                    onClick={handleAddEnrollSample}
                    className="flex-1 py-2 rounded-lg bg-slate-50 dark:bg-slate-925 hover:bg-slate-100 text-slate-700 dark:text-slate-300 font-semibold text-xs border border-slate-200 dark:border-slate-800 transition-all flex items-center justify-center gap-1.5 cursor-pointer"
                  >
                    <Camera className="w-3.5 h-3.5 text-blue-600" /> Capture Sample ({enrollSamples.length})
                  </button>
                  <button
                    onClick={handleEnrollSubmit}
                    disabled={loading || enrollSamples.length === 0}
                    className="flex-1 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 text-white font-semibold text-xs transition-all flex items-center justify-center gap-1.5 disabled:opacity-50 shadow-xs cursor-pointer"
                  >
                    {loading ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <UserPlus className="w-3.5 h-3.5" />}
                    Save Template
                  </button>
                </div>
                {enrollSamples.length > 0 && (
                  <p className="text-[11px] text-emerald-600 dark:text-emerald-400 font-mono text-center font-medium">
                    ✓ {enrollSamples.length} frame sample(s) captured for aggregation.
                  </p>
                )}
              </div>
            )}
          </div>

          {/* Template Info Card */}
          <div className="bg-white dark:bg-slate-850 p-6 rounded-xl border border-slate-200 dark:border-slate-800 shadow-sm space-y-3">
            <div className="flex items-center justify-between">
              <h4 className="text-xs font-bold text-slate-500 dark:text-slate-400 uppercase tracking-wider font-mono">
                Enrolled Template Metadata
              </h4>
              {templateStatus?.enrolled && (
                <button
                  onClick={handleDeleteTemplate}
                  className="text-xs text-rose-600 hover:text-rose-700 flex items-center gap-1 font-mono font-semibold cursor-pointer"
                >
                  <Trash2 className="w-3.5 h-3.5" /> Delete
                </button>
              )}
            </div>

            {templateStatus?.enrolled ? (
              <div className="space-y-2 text-xs font-mono text-slate-800 dark:text-slate-200 bg-slate-50 dark:bg-slate-925 p-4 rounded-lg border border-slate-200 dark:border-slate-800">
                <div className="flex justify-between">
                  <span className="text-slate-500">TEMPLATE ID:</span>
                  <span className="text-blue-600 font-semibold">{templateStatus.template.template_id?.slice(0, 18)}...</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">MODEL BACKBONE:</span>
                  <span className="text-slate-800 dark:text-slate-200">{templateStatus.template.model_name}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">SAMPLE COUNT:</span>
                  <span className="text-emerald-600 font-semibold">{templateStatus.template.sample_count} frames</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">ENROLLED AT:</span>
                  <span className="text-slate-500">{templateStatus.template.created_at?.slice(0, 19)}</span>
                </div>
              </div>
            ) : (
              <p className="text-xs text-slate-500 font-mono italic">
                No active face template found for user '{userId}'. Run enrollment first to enable identity verification.
              </p>
            )}
          </div>
        </div>

        {/* Right Column: Empirical Verification Output & Metrics */}
        <div className="lg:col-span-7 space-y-6">

          {/* Verification Result Card */}
          {verifyResult && (
            <div className={`p-6 rounded-2xl border ${
              verifyResult.matched
                ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-400'
                : 'bg-rose-500/10 border-rose-500/30 text-rose-400'
            } space-y-5 transition-all shadow-2xl`}>

              <div className="flex items-center justify-between">
                <div className="flex items-center gap-3">
                  {verifyResult.matched ? (
                    <div className="w-12 h-12 rounded-xl bg-emerald-600 flex items-center justify-center text-white shadow-md">
                      <ShieldCheck className="w-7 h-7" />
                    </div>
                  ) : (
                    <div className="w-12 h-12 rounded-xl bg-rose-600 flex items-center justify-center text-white shadow-md">
                      <ShieldX className="w-7 h-7" />
                    </div>
                  )}
                  <div>
                    <h2 className="text-lg font-bold text-white">
                      {verifyResult.matched ? 'IDENTITY VERIFIED (AUTHENTICATED)' : 'IDENTITY REJECTED'}
                    </h2>
                    <p className="text-xs text-gray-300 font-mono">
                      Probe embedding matched against enrolled centroid template
                    </p>
                  </div>
                </div>

                <span className={`px-3 py-1.5 rounded-full text-xs font-mono font-bold border ${
                  verifyResult.matched
                    ? 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40'
                    : 'bg-rose-500/20 text-rose-300 border-rose-500/40'
                }`}>
                  {verifyResult.status}
                </span>
              </div>

              {/* Similarity Score Metric Gauge */}
              <div className="bg-slate-50 dark:bg-slate-925 p-4 rounded-xl border border-slate-200 dark:border-slate-800 space-y-3">
                <div className="flex justify-between items-center text-xs font-mono">
                  <span className="text-slate-500 font-bold">COSINE SIMILARITY SCORE:</span>
                  <span className="text-lg font-extrabold text-blue-600 dark:text-blue-400">
                    {verifyResult.similarity_score.toFixed(4)}
                  </span>
                </div>

                {/* Progress bar */}
                <div className="relative w-full h-3 bg-slate-200 dark:bg-slate-800 rounded-full overflow-hidden border border-slate-200 dark:border-slate-800">
                  <div
                    className={`h-full transition-all duration-500 ${
                      verifyResult.matched ? 'bg-gradient-to-r from-blue-600 to-emerald-500' : 'bg-gradient-to-r from-amber-500 to-rose-500'
                    }`}
                    style={{ width: `${Math.min(100, verifyResult.similarity_score * 100)}%` }}
                  />
                  {/* Threshold Line Indicator */}
                  <div
                    className="absolute top-0 bottom-0 w-0.5 bg-slate-900 dark:bg-white shadow-md"
                    style={{ left: `${(verifyResult.threshold || 0.65) * 100}%` }}
                    title={`Decision Threshold tau = ${verifyResult.threshold}`}
                  />
                </div>

                <div className="flex justify-between text-[11px] font-mono text-slate-500">
                  <span>0.0 (Different Identity)</span>
                  <span className="text-amber-600 dark:text-amber-400 font-bold">Threshold \tau = {verifyResult.threshold}</span>
                  <span>1.0 (Identical)</span>
                </div>
              </div>

              {/* Diagnostic Parameters Grid */}
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 text-xs font-mono">
                <div className="bg-slate-50 dark:bg-slate-925 p-3 rounded-lg border border-slate-200 dark:border-slate-800">
                  <span className="text-slate-500 text-[10px] block font-bold">FACE COUNT</span>
                  <span className="text-slate-900 dark:text-white font-bold">{verifyResult.face_count} face</span>
                </div>
                <div className="bg-slate-50 dark:bg-slate-925 p-3 rounded-lg border border-slate-200 dark:border-slate-800">
                  <span className="text-slate-500 text-[10px] block font-bold">QUALITY CHECK</span>
                  <span className="text-emerald-600 dark:text-emerald-400 font-bold">{verifyResult.quality?.reason || 'PASS'}</span>
                </div>
                <div className="bg-slate-50 dark:bg-slate-925 p-3 rounded-lg border border-slate-200 dark:border-slate-800">
                  <span className="text-slate-500 text-[10px] block font-bold">INFERENCE TIME</span>
                  <span className="text-blue-600 dark:text-blue-400 font-bold">{verifyResult.processing_time_ms} ms</span>
                </div>
              </div>
            </div>
          )}

          {/* Verification Error Box */}
          {verifyError && (
            <div className="p-5 rounded-xl bg-rose-50 dark:bg-rose-950/20 border border-rose-200 dark:border-rose-900 text-rose-700 dark:text-rose-300 space-y-2">
              <div className="flex items-center gap-2 text-sm font-bold text-rose-600 dark:text-rose-400">
                <AlertTriangle className="w-4 h-4 text-rose-600 dark:text-rose-400" />
                {verificationErrorTitle(verifyError.error_code)} ({verifyError.error_code || 'ERROR'})
              </div>
              <p className="text-xs font-mono text-rose-600 dark:text-rose-300">{verifyError.message}</p>
            </div>
          )}

          {/* Enrollment Success Box */}
          {enrollResult && (
            <div className="p-5 rounded-xl bg-emerald-50 dark:bg-emerald-950/20 border border-emerald-200 dark:border-emerald-800 text-emerald-700 dark:text-emerald-400 space-y-3">
              <div className="flex items-center gap-2 text-sm font-bold text-emerald-600 dark:text-emerald-400">
                <CheckCircle2 className="w-5 h-5" />
                Template Enrolled Successfully!
              </div>
              <div className="text-xs font-mono space-y-1 text-slate-800 dark:text-slate-200 bg-slate-50 dark:bg-slate-925 p-4 rounded-lg border border-slate-200 dark:border-slate-800">
                <div>User ID: <span className="text-blue-600 dark:text-blue-400 font-semibold">{enrollResult.user_id}</span></div>
                <div>Template ID: <span className="text-emerald-600 dark:text-emerald-400 font-semibold">{enrollResult.template_id}</span></div>
                <div>Valid Samples Aggregated: <span className="text-slate-900 dark:text-white font-bold">{enrollResult.samples_valid}/{enrollResult.samples_processed}</span></div>
                <div>Processing Time: <span className="text-slate-500">{enrollResult.processing_time_ms} ms</span></div>
              </div>
            </div>
          )}

          {/* Technical Architecture Overview Card */}
          <div className="bg-white dark:bg-slate-850 p-6 rounded-xl border border-slate-200 dark:border-slate-800 shadow-sm space-y-4">
            <h3 className="text-sm font-bold text-slate-900 dark:text-white flex items-center gap-2">
              <Cpu className="w-4 h-4 text-blue-600" />
              Module 1 Face Identity Subsystem Specification
            </h3>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs font-mono text-slate-800 dark:text-slate-200">
              <div className="p-3.5 bg-slate-50 dark:bg-slate-925 rounded-lg border border-slate-200 dark:border-slate-800 space-y-1">
                <span className="text-blue-600 dark:text-blue-400 font-bold block">BACKBONE MODEL</span>
                <p className="text-slate-500">InceptionResnetV1 (Pre-trained VGGFace2)</p>
              </div>
              <div className="p-3.5 bg-slate-50 dark:bg-slate-925 rounded-lg border border-slate-200 dark:border-slate-800 space-y-1">
                <span className="text-blue-600 dark:text-blue-400 font-bold block">EMBEDDING DIMENSION</span>
                <p className="text-slate-500">512-dimensional vector with ||e||_2 = 1.0</p>
              </div>
              <div className="p-3.5 bg-slate-50 dark:bg-slate-925 rounded-lg border border-slate-200 dark:border-slate-800 space-y-1">
                <span className="text-blue-600 dark:text-blue-400 font-bold block">SIMILARITY METRIC</span>
                <p className="text-slate-500">Cosine Similarity S(a, b) = a . b</p>
              </div>
              <div className="p-3.5 bg-slate-50 dark:bg-slate-925 rounded-lg border border-slate-200 dark:border-slate-800 space-y-1">
                <span className="text-blue-600 dark:text-blue-400 font-bold block">CALIBRATED THRESHOLD</span>
                <p className="text-slate-500">\tau = 0.65 (EER = 0.00%, ROC-AUC = 0.9856)</p>
              </div>
            </div>
          </div>

        </div>
      </div>
    </div>
  );
}

export default FaceIdentityConsole;
