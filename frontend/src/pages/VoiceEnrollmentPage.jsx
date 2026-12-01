import React, { useState, useRef, useEffect } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { ShieldCheck, Mic, CheckCircle2, AlertCircle, Loader2, Square, RefreshCw } from 'lucide-react';
import { useAudioRecorder } from '../hooks/useAudioRecorder';
import { enrollVoiceNaturalApi, getVoiceTemplateStatus } from '../services/api';
import { useAuth } from '../auth/AuthContext';
import { ThemeToggle } from '../components/ThemeToggle';

const MIN_DURATION_SEC = 10;
const TARGET_DURATION_SEC = 15;

export const VoiceEnrollmentPage = () => {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const { user, setOnboardingStep } = useAuth();
  const audioRecorder = useAudioRecorder();

  const isReenroll = searchParams.get('mode') === 'reenroll' || user?.onboarding_step === null;

  const [step, setStep] = useState('IDLE'); // 'IDLE' | 'RECORDING' | 'SAVING' | 'COMPLETE' | 'FAILED'
  const [error, setError] = useState(null);
  const [savedMeta, setSavedMeta] = useState(null);

  const pendingSubmitRef = useRef(false);
  const autoStoppedRef = useRef(false);

  const formatTimer = (seconds) => {
    const mins = Math.floor(seconds / 60);
    const secs = seconds % 60;
    return `${mins.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`;
  };

  // Sync microphone permission / stream errors
  useEffect(() => {
    if (audioRecorder.status === 'FAILED' && audioRecorder.micError) {
      pendingSubmitRef.current = false;
      setError(audioRecorder.micError);
      setStep('FAILED');
    }
  }, [audioRecorder.status, audioRecorder.micError]);

  // Auto-stop at 15 seconds for natural 10-15s enrollment window
  useEffect(() => {
    if (
      audioRecorder.isRecording &&
      audioRecorder.recordingTimeSec >= TARGET_DURATION_SEC &&
      !autoStoppedRef.current
    ) {
      autoStoppedRef.current = true;
      pendingSubmitRef.current = true;
      setStep('SAVING');
      audioRecorder.stopRecording();
    }
  }, [audioRecorder.isRecording, audioRecorder.recordingTimeSec, audioRecorder]);

  // Once WAV base64 encoding finishes after stopping, submit to backend and verify DB persistence
  useEffect(() => {
    const submitRecordedVoice = async () => {
      if (
        !pendingSubmitRef.current ||
        audioRecorder.status !== 'SUCCESS' ||
        !audioRecorder.audioBase64 ||
        !user?.user_id
      ) {
        return;
      }

      pendingSubmitRef.current = false;
      setStep('SAVING');
      setError(null);

      try {
        const res = await enrollVoiceNaturalApi(user.user_id, audioRecorder.audioBase64);
        if (!res?.success || !res?.template_id) {
          throw new Error(res?.message || 'Voice enrollment quality check failed.');
        }

        // Verify encrypted template persistence in database before showing success
        const persisted = await getVoiceTemplateStatus(user.user_id);
        if (
          !persisted?.enrolled ||
          persisted?.template?.template_id !== res.template_id ||
          !persisted?.template?.encrypted
        ) {
          throw new Error(
            'Encrypted voice template could not be verified in database storage. Any previous template has been preserved.'
          );
        }

        setSavedMeta(res);
        setStep('COMPLETE');
      } catch (err) {
        console.error('[NIVORA VOICE ENROLL] Submission error:', err);
        const detail = err?.response?.data?.detail;
        const msg =
          (typeof detail === 'string' ? detail : detail?.message) ||
          err?.message ||
          'Failed to save voice profile. Please record again in a quiet environment.';
        setError(msg);
        setStep('FAILED');
      }
    };

    submitRecordedVoice();
  }, [audioRecorder.status, audioRecorder.audioBase64, user?.user_id]);

  const handleStart = async () => {
    setError(null);
    setSavedMeta(null);
    pendingSubmitRef.current = false;
    autoStoppedRef.current = false;
    setStep('RECORDING');
    await audioRecorder.startRecording();
  };

  const handleStopAndSave = () => {
    if (audioRecorder.recordingTimeSec < MIN_DURATION_SEC) {
      setError(`Please speak naturally for at least ${MIN_DURATION_SEC} seconds (currently ${audioRecorder.recordingTimeSec}s).`);
      return;
    }
    setError(null);
    pendingSubmitRef.current = true;
    setStep('SAVING');
    audioRecorder.stopRecording();
  };

  const progressPct = Math.min(100, Math.round((audioRecorder.recordingTimeSec / TARGET_DURATION_SEC) * 100));
  const canFinishEarly = audioRecorder.isRecording && audioRecorder.recordingTimeSec >= MIN_DURATION_SEC;

  return (
    <div className="min-h-screen bg-slate-50 text-slate-800 flex flex-col justify-center items-center p-4 sm:p-6 relative font-sans selection:bg-blue-600 selection:text-white">
      <div className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-96 h-96 bg-blue-100/60 blur-[120px] rounded-full pointer-events-none" />

      <div className="w-full max-w-lg bg-white border border-slate-200/80 rounded-2xl p-6 sm:p-8 space-y-6 shadow-xl relative z-10">
        {/* Header */}
        <div className="relative text-center space-y-2">
          <div className="absolute right-0 top-0">
            <ThemeToggle compact />
          </div>
          <div className="inline-flex p-3 rounded-2xl bg-blue-50 border border-blue-100 text-blue-600 mb-1">
            <Mic className="w-8 h-8" />
          </div>
          <h1 className="text-xl sm:text-2xl font-bold text-slate-900 tracking-tight">
            {isReenroll ? 'Re-Enroll Voice Profile' : 'Step 2 of 2: Voice Registration'}
          </h1>
          <p className="text-xs text-slate-500 font-medium max-w-md mx-auto">
            Speak naturally into your live microphone for 10–15 seconds to generate your encrypted 192-d speaker template.
          </p>
        </div>

        {/* Error Alert */}
        {error && (
          <div role="alert" className="p-4 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs flex items-start gap-3">
            <AlertCircle className="w-4 h-4 shrink-0 mt-0.5 text-rose-600" />
            <div className="flex-1">
              <span className="font-bold">Audio Check Notice: </span>
              <span>{error}</span>
            </div>
          </div>
        )}

        {/* Natural Speech Recording Card */}
        {step !== 'COMPLETE' && (
          <div className="p-5 rounded-2xl bg-slate-50 border border-slate-200 space-y-4 text-center">
            <div className="space-y-1">
              <p className="text-[11px] font-mono font-bold uppercase tracking-wider text-blue-600">
                Natural Speech Capture (10–15 Seconds)
              </p>
              <p className="text-xs text-slate-600 leading-relaxed max-w-sm mx-auto">
                Talk naturally in your normal voice in a quiet environment—for example, introduce yourself or describe your work. No fixed phrase is required.
              </p>
            </div>

            {/* Spectrum Visualizer */}
            <div className="flex items-end justify-center gap-1.5 h-14 pt-2 px-4">
              {audioRecorder.audioFrequencies.map((freq, i) => (
                <div
                  key={i}
                  className={`w-2 rounded-full transition-all duration-75 ${
                    audioRecorder.isRecording
                      ? 'bg-blue-600 shadow-sm shadow-blue-500/40'
                      : 'bg-slate-300'
                  }`}
                  style={{ height: audioRecorder.isRecording ? `${Math.max(15, freq)}%` : '15%' }}
                />
              ))}
            </div>

            {/* Timer & Progress Bar */}
            <div className="space-y-1.5">
              <div className="flex items-center justify-between text-[11px] font-mono text-slate-500">
                <span>
                  {audioRecorder.isRecording
                    ? `Recording ${formatTimer(audioRecorder.recordingTimeSec)}`
                    : step === 'SAVING'
                    ? 'Validating quality & saving...'
                    : 'Ready to record'}
                </span>
                <span>{formatTimer(audioRecorder.recordingTimeSec)} / 00:{TARGET_DURATION_SEC}</span>
              </div>
              <div className="w-full h-2 rounded-full bg-slate-200 overflow-hidden">
                <div
                  className={`h-full transition-all duration-300 ${
                    audioRecorder.recordingTimeSec >= MIN_DURATION_SEC ? 'bg-emerald-500' : 'bg-blue-600'
                  }`}
                  style={{ width: `${progressPct}%` }}
                />
              </div>
              <p className="text-[11px] text-slate-500 font-mono">
                {audioRecorder.isRecording
                  ? audioRecorder.recordingTimeSec < MIN_DURATION_SEC
                    ? `Keep speaking naturally (${MIN_DURATION_SEC - audioRecorder.recordingTimeSec}s remaining to minimum)...`
                    : 'Minimum 10s reached. You can finish now or keep speaking up to 15s.'
                  : step === 'SAVING'
                  ? 'Checking duration, noise, clipping & encrypting 192-d template...'
                  : 'Click Start Microphone to begin.'}
              </p>
            </div>
          </div>
        )}

        {/* Action Controls */}
        {step !== 'COMPLETE' ? (
          <div className="space-y-3">
            {audioRecorder.isRecording ? (
              <button
                type="button"
                onClick={handleStopAndSave}
                disabled={!canFinishEarly}
                className={`w-full py-4 rounded-xl font-bold text-xs uppercase tracking-wider font-mono shadow-md transition flex items-center justify-center gap-2 ${
                  canFinishEarly
                    ? 'bg-emerald-600 hover:bg-emerald-700 text-white shadow-emerald-500/20 cursor-pointer'
                    : 'bg-slate-200 text-slate-500 cursor-not-allowed'
                }`}
              >
                <Square className="w-4 h-4 fill-current" />
                <span>
                  {canFinishEarly
                    ? `Stop & Save Voice Profile (${audioRecorder.recordingTimeSec}s)`
                    : `Recording... Speak for at least ${MIN_DURATION_SEC}s (${audioRecorder.recordingTimeSec}s)`}
                </span>
              </button>
            ) : (
              <div className="flex gap-3">
                {isReenroll && step !== 'SAVING' && (
                  <button
                    type="button"
                    onClick={() => navigate('/enrollment')}
                    className="w-1/3 py-4 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 font-semibold text-xs transition cursor-pointer"
                  >
                    Cancel
                  </button>
                )}
                <button
                  type="button"
                  onClick={handleStart}
                  disabled={step === 'SAVING'}
                  className="flex-1 py-4 rounded-xl bg-blue-600 hover:bg-blue-700 text-white font-bold text-xs uppercase tracking-wider font-mono shadow-md shadow-blue-500/20 disabled:opacity-60 transition flex items-center justify-center gap-2 cursor-pointer"
                >
                  {step === 'SAVING' ? (
                    <>
                      <Loader2 className="w-4 h-4 animate-spin" />
                      <span>Extracting &amp; Saving Voiceprint...</span>
                    </>
                  ) : step === 'FAILED' ? (
                    <>
                      <RefreshCw className="w-4 h-4" />
                      <span>Record Again (10–15s)</span>
                    </>
                  ) : (
                    <>
                      <Mic className="w-4 h-4" />
                      <span>Start Microphone (10–15s)</span>
                    </>
                  )}
                </button>
              </div>
            )}
          </div>
        ) : (
          <div className="space-y-4">
            <div className="p-5 rounded-2xl bg-emerald-50 border border-emerald-200 text-emerald-800 space-y-2 text-center">
              <div className="inline-flex p-2.5 rounded-full bg-emerald-100 mb-1">
                <CheckCircle2 className="w-7 h-7 text-emerald-600" />
              </div>
              <h2 className="text-base font-bold text-slate-900">Voice Profile Saved Successfully</h2>
              <p className="text-xs text-slate-600 leading-relaxed max-w-sm mx-auto">
                {savedMeta?.duration_sec ? `${savedMeta.duration_sec}s of natural speech validated. ` : ''}
                192-dimensional ECAPA-TDNN speaker template generated, AES-256-GCM encrypted, and confirmed in database storage.
              </p>
            </div>

            <button
              type="button"
              onClick={() => {
                if (isReenroll) {
                  navigate('/enrollment', { replace: true });
                } else {
                  setOnboardingStep(null);
                  navigate('/dashboard', { replace: true });
                }
              }}
              className="w-full py-4 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white font-bold text-xs uppercase tracking-wider font-mono shadow-md shadow-emerald-500/20 transition cursor-pointer flex items-center justify-center gap-2"
            >
              <span>{isReenroll ? 'Return to Biometric Profiles →' : 'Continue to Dashboard →'}</span>
            </button>
          </div>
        )}

        <div className="pt-2 border-t border-slate-100 flex items-center justify-center gap-2 text-[10px] text-slate-400 font-mono">
          <ShieldCheck className="w-3.5 h-3.5 text-blue-600" />
          <span>SpeechBrain ECAPA-TDNN 192-d • Quality, Noise &amp; Clipping Gate • AES-256-GCM</span>
        </div>
      </div>
    </div>
  );
};

export default VoiceEnrollmentPage;
