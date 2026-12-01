import React, { useState, useRef } from 'react';
import {
  Scan,
  ShieldCheck,
  ShieldAlert,
  AlertTriangle,
  Camera,
  Play,
  Layers,
  Activity,
  CheckCircle2,
  FileText
} from 'lucide-react';
import { checkFaceLiveness } from '../services/api';
import { useAuth } from '../auth/AuthContext';

export function FaceLivenessConsole() {
  const { user } = useAuth();
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);

  // Challenge Response state
  const [challengeType, setChallengeType] = useState('BLINK'); // 'BLINK' | 'TURN_LEFT' | 'TURN_RIGHT' | 'SMILE'
  const [recordedFrames, setRecordedFrames] = useState([]);

  // Live Camera state
  const videoRef = useRef(null);
  const [webcamActive, setWebcamActive] = useState(false);

  const startWebcam = async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: { width: 640, height: 480 } });
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        setWebcamActive(true);
      }
    } catch (err) {
      console.error("Webcam access error:", err);
      setError("Unable to access live webcam. Please ensure camera permissions are granted.");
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

  const handleRunLiveness = async () => {
    setLoading(true);
    setError(null);
    setResult(null);

    try {
      const frames = [];
      if (webcamActive) {
        // Capture 5 frames over 1.5s
        for (let i = 0; i < 5; i++) {
          const f = captureFrameBase64();
          if (f) frames.push(f);
          await new Promise(res => setTimeout(res, 300));
        }
      }

      const res = await checkFaceLiveness(frames, user?.user_id || null);
      setResult(res);
    } catch (err) {
      console.error("Liveness check error:", err);
      setError(err?.response?.data?.detail?.message || err?.message || "Failed to execute liveness check.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6 text-slate-800 dark:text-slate-200 font-sans">
      {/* Module Banner Header */}
      <div className="bg-white dark:bg-slate-850 border border-slate-200 dark:border-slate-800 rounded-xl p-6 shadow-sm">
        <div className="flex flex-col md:flex-row items-start md:items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2 mb-1">
              <span className="px-2.5 py-0.5 rounded text-xs font-semibold bg-emerald-50 text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-400 border border-emerald-200 dark:border-emerald-800">
                MODULE 2 ACTIVE
              </span>
              <span className="text-xs text-slate-500 font-mono">ISO/IEC 30107-3 PAD Standard</span>
            </div>
            <h2 className="text-xl font-bold text-slate-900 dark:text-white flex items-center gap-2">
              <Scan className="w-5 h-5 text-blue-600" />
              Face Liveness Detection Console
            </h2>
            <p className="text-slate-500 dark:text-slate-400 text-xs mt-1">
              Evaluates passive RGB spatial texture, 2D FFT frequency moiré patterns, and temporal micro-motion to reject photo prints, screen replays, and video presentation attacks.
            </p>
          </div>

          <div className="flex items-center gap-3">
            {!webcamActive ? (
              <button
                onClick={startWebcam}
                className="px-4 py-2 bg-blue-50 hover:bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-400 text-xs font-semibold rounded-lg border border-blue-200 dark:border-blue-800 transition flex items-center gap-2 cursor-pointer shadow-xs"
              >
                <Camera className="w-3.5 h-3.5" />
                Enable Camera
              </button>
            ) : (
              <button
                onClick={stopWebcam}
                className="px-4 py-2 bg-rose-50 hover:bg-rose-100 text-rose-700 dark:bg-rose-950/30 dark:text-rose-400 text-xs font-semibold rounded-lg border border-rose-200 dark:border-rose-900 transition flex items-center gap-2 cursor-pointer shadow-xs"
              >
                <Camera className="w-3.5 h-3.5" />
                Stop Camera
              </button>
            )}
          </div>
        </div>
      </div>

      {/* Main Console Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left Column: Camera Viewport & Capture */}
        <div className="lg:col-span-6 space-y-4">
          <div className="bg-white dark:bg-slate-850 border border-slate-200 dark:border-slate-800 rounded-xl p-6 shadow-sm relative overflow-hidden">
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-xs font-bold text-slate-900 dark:text-white uppercase tracking-wider font-mono">Live Video Stream</h3>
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
                <div className="absolute inset-0 bg-slate-900/90 flex flex-col items-center justify-center text-slate-400 space-y-2 p-4">
                  <Camera className="w-8 h-8 text-slate-500" />
                  <p className="text-xs font-mono">Camera Disconnected</p>
                </div>
              )}
            </div>

            <button
              onClick={handleRunLiveness}
              disabled={loading || !webcamActive}
              className="mt-4 w-full py-2.5 rounded-xl bg-blue-600 hover:bg-blue-700 text-white font-semibold text-xs shadow-md shadow-blue-500/20 disabled:opacity-50 transition cursor-pointer flex items-center justify-center gap-2"
            >
              <Play className="w-4 h-4 fill-white" />
              <span>{loading ? "Analyzing Liveness & Micro-motion..." : "Execute Liveness Check"}</span>
            </button>
          </div>
        </div>

        {/* Right Column: Structured Decision & Metrics */}
        <div className="lg:col-span-6 space-y-4">
          <div className="bg-white dark:bg-slate-850 border border-slate-200 dark:border-slate-800 rounded-xl p-6 shadow-sm h-full flex flex-col justify-between">
            <div>
              <h3 className="text-xs font-bold text-slate-900 dark:text-white uppercase tracking-wider mb-4 flex items-center gap-2 font-mono">
                <Activity className="w-4 h-4 text-blue-600" />
                Anti-Spoofing Verdict & Evidence
              </h3>

              {error && (
                <div className="p-4 bg-rose-50 border border-rose-200 dark:bg-rose-950/20 dark:border-rose-900 rounded-xl text-rose-700 dark:text-rose-300 text-xs flex items-start gap-3 mb-4 shadow-xs">
                  <AlertTriangle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
                  <div>
                    <p className="font-bold text-rose-700 dark:text-rose-300">Liveness Error</p>
                    <p className="text-xs mt-0.5 text-rose-600 dark:text-rose-400">{error}</p>
                  </div>
                </div>
              )}

              {!result && !error && (
                <div className="py-16 text-center border border-dashed border-slate-200 dark:border-slate-800 rounded-xl bg-slate-50 dark:bg-slate-925">
                  <Layers className="w-10 h-10 text-slate-400 mx-auto mb-2" />
                  <p className="text-sm text-slate-800 dark:text-slate-200 font-bold">Awaiting Evaluation</p>
                  <p className="text-xs text-slate-500 max-w-xs mx-auto mt-1">
                    Execute a liveness check to view structured verdict, confidence scores, and physical feature descriptors.
                  </p>
                </div>
              )}

              {result && (
                <div className="space-y-4">
                  {/* Status Banner Card */}
                  <div className={`p-4 rounded-xl border flex items-center justify-between shadow-xs ${
                    result.liveness === 'LIVE'
                      ? 'bg-emerald-50 border-emerald-200 text-emerald-700 dark:bg-emerald-950/20 dark:border-emerald-800 dark:text-emerald-400'
                      : result.liveness === 'SPOOF'
                      ? 'bg-rose-50 border-rose-200 text-rose-700 dark:bg-rose-950/20 dark:border-rose-900 dark:text-rose-400'
                      : 'bg-amber-50 border-amber-200 text-amber-700 dark:bg-amber-950/20 dark:border-amber-800 dark:text-amber-400'
                  }`}>
                    <div className="flex items-center gap-3">
                      {result.liveness === 'LIVE' ? (
                        <ShieldCheck className="w-8 h-8 text-emerald-600 dark:text-emerald-400 shrink-0" />
                      ) : result.liveness === 'SPOOF' ? (
                        <ShieldAlert className="w-8 h-8 text-rose-600 dark:text-rose-400 shrink-0" />
                      ) : (
                        <AlertTriangle className="w-8 h-8 text-amber-600 dark:text-amber-400 shrink-0" />
                      )}
                      <div>
                        <div className="text-xs font-mono tracking-wider uppercase font-bold text-slate-500">
                          VERDICT STATUS
                        </div>
                        <div className="text-xl font-extrabold tracking-tight mt-0.5">
                          {result.liveness}
                        </div>
                      </div>
                    </div>

                    <div className="text-right">
                      <span className="text-xs font-mono text-slate-500 block font-semibold">SCORE</span>
                      <span className="text-xl font-extrabold font-mono text-slate-900 dark:text-white">
                        {typeof result.score === 'number' ? result.score.toFixed(4) : result.score}
                      </span>
                    </div>
                  </div>

                  {/* Attack Type & Details if Spoof */}
                  {result.attack_type && (
                    <div className="p-3 bg-rose-50 border border-rose-200 dark:bg-rose-950/20 dark:border-rose-900 rounded-xl text-xs text-rose-700 dark:text-rose-300 flex items-center gap-2">
                      <AlertTriangle className="w-4 h-4 text-rose-600 shrink-0" />
                      <span><strong>ATTACK TYPE:</strong> {result.attack_type}</span>
                    </div>
                  )}

                  {/* Metrics Table */}
                  <div className="grid grid-cols-2 gap-3 text-sm">
                    <div className="bg-slate-50 dark:bg-slate-925 p-3.5 rounded-lg border border-slate-200 dark:border-slate-800">
                      <span className="text-xs text-slate-500 block font-mono font-semibold">THRESHOLD (τ*)</span>
                      <span className="text-base font-bold text-slate-900 dark:text-white font-mono">
                        {result.threshold ? result.threshold.toFixed(4) : '0.6500'}
                      </span>
                    </div>

                    <div className="bg-slate-50 dark:bg-slate-925 p-3.5 rounded-lg border border-slate-200 dark:border-slate-800">
                      <span className="text-xs text-slate-500 block font-mono font-semibold">CONFIDENCE</span>
                      <span className="text-base font-bold text-slate-900 dark:text-white font-mono">
                        {result.confidence ? (result.confidence * 100).toFixed(1) + '%' : 'N/A'}
                      </span>
                    </div>

                    <div className="bg-slate-50 dark:bg-slate-925 p-3.5 rounded-lg border border-slate-200 dark:border-slate-800">
                      <span className="text-xs text-slate-500 block font-mono font-semibold">FRAMES ANALYZED</span>
                      <span className="text-base font-bold text-slate-900 dark:text-white font-mono">
                        {result.frames_analyzed || 0} frames
                      </span>
                    </div>

                    <div className="bg-slate-50 dark:bg-slate-925 p-3.5 rounded-lg border border-slate-200 dark:border-slate-800">
                      <span className="text-xs text-slate-500 block font-mono font-semibold">MOTION DELTA</span>
                      <span className="text-base font-bold text-slate-900 dark:text-white font-mono">
                        {result.details?.motion_delta !== undefined ? result.details.motion_delta : 'N/A'}
                      </span>
                    </div>
                  </div>

                  {/* Message Detail Box */}
                  <div className="p-4 bg-slate-50 dark:bg-slate-925 rounded-lg border border-slate-200 dark:border-slate-800 text-xs text-slate-700 dark:text-slate-300">
                    <span className="text-slate-500 font-bold block mb-1">EVIDENCE RATIONALE:</span>
                    <p className="leading-relaxed font-medium">{result.message}</p>
                  </div>
                </div>
              )}
            </div>

            <div className="mt-4 pt-3 border-t border-slate-200 dark:border-slate-800 text-[11px] text-slate-500 flex items-center justify-between font-mono">
              <span>NIVORA ANTI-SPOOF ENGINE</span>
              <span>INDEPENDENT MODULE 2</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

export default FaceLivenessConsole;
