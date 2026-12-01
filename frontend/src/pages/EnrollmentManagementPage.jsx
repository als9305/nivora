import React, { useState, useEffect } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { Sidebar } from '../components/Sidebar';
import { TopBar } from '../components/TopBar';
import {
  Camera, Mic, ShieldCheck, AlertCircle, CheckCircle2,
  RefreshCw, Trash2, Key, Lock, ArrowRight, ShieldAlert,
  Loader2, Info
} from 'lucide-react';
import {
  getFaceTemplateStatus,
  getVoiceTemplateStatus,
  deleteFaceTemplate,
  deleteVoiceTemplate,
  getBiometricConsentStatusApi,
  purgeBiometricDataApi,
  recordBiometricConsentApi
} from '../services/api';
import { useAuth } from '../auth/AuthContext';

export function EnrollmentManagementPage() {
  const navigate = useNavigate();
  const { user } = useAuth();

  const [faceStatus, setFaceStatus] = useState(null);
  const [voiceStatus, setVoiceStatus] = useState(null);
  const [consentStatus, setConsentStatus] = useState(null);
  const [loading, setLoading] = useState(true);
  const [actionLoading, setActionLoading] = useState(null);
  const [message, setMessage] = useState(null);
  const [error, setError] = useState(null);

  const fetchStatuses = async () => {
    if (!user?.user_id) return;
    setLoading(true);
    setError(null);
    try {
      const [faceRes, voiceRes, consentRes] = await Promise.all([
        getFaceTemplateStatus(user.user_id),
        getVoiceTemplateStatus(user.user_id),
        getBiometricConsentStatusApi(user.user_id).catch(() => ({ has_active_consent: false })),
      ]);
      setFaceStatus(faceRes);
      setVoiceStatus(voiceRes);
      setConsentStatus(consentRes);
    } catch (err) {
      console.error("Error fetching biometric status:", err);
      setError("Unable to retrieve biometric enrollment metadata from security server.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchStatuses();
  }, [user?.user_id]);

  const handleDeleteFace = async () => {
    if (!window.confirm("Are you sure you want to revoke and delete your enrolled Face template? You will need to re-enroll before initiating verification.")) return;
    setActionLoading('delete-face');
    try {
      const res = await deleteFaceTemplate(user.user_id);
      if (res?.success) {
        setMessage("Face template permanently revoked from secure storage.");
        await fetchStatuses();
      } else {
        setError(res?.message || "Failed to delete face template.");
      }
    } catch (err) {
      setError("Failed to revoke face template.");
    } finally {
      setActionLoading(null);
    }
  };

  const handleDeleteVoice = async () => {
    if (!window.confirm("Are you sure you want to revoke and delete your enrolled Voice template? You will need to re-enroll before initiating verification.")) return;
    setActionLoading('delete-voice');
    try {
      const res = await deleteVoiceTemplate(user.user_id);
      if (res?.success) {
        setMessage("Voice template permanently revoked from secure storage.");
        await fetchStatuses();
      } else {
        setError(res?.message || "Failed to delete voice template.");
      }
    } catch (err) {
      setError("Failed to revoke voice template.");
    } finally {
      setActionLoading(null);
    }
  };

  const handlePurgeAllBiometrics = async () => {
    if (!window.confirm("CRITICAL ACTION: Are you sure you want to withdraw biometric consent and permanently purge all biometric templates? This will delete both face and voice templates, revoke consent under BIPA/GDPR Article 17 (Right to be Forgotten), and generate an immutable cryptographic erasure receipt.")) return;
    setActionLoading('purge-all');
    try {
      const res = await purgeBiometricDataApi(user.user_id, 'self');
      if (res?.success) {
        setMessage(`All biometric templates permanently purged. Deletion Receipt Hash: ${res.deletion_receipt_hash?.slice(0, 16)}...`);
        await fetchStatuses();
      } else {
        setError(res?.message || "Failed to execute biometric purge.");
      }
    } catch (err) {
      setError("Failed to purge biometric templates and revoke consent.");
    } finally {
      setActionLoading(null);
    }
  };

  const handleGrantConsent = async () => {
    setActionLoading('grant-consent');
    try {
      const res = await recordBiometricConsentApi({
        user_id: user.user_id,
        tenant_id: user?.organization || 'default_enterprise',
        purpose: 'MULTIMODAL_AUTHENTICATION_AND_FRAUD_PREVENTION',
        retention_days: 365,
        jurisdiction: 'BIPA_AND_GDPR_COMPLIANT'
      });
      if (res?.success) {
        setMessage("Biometric consent version 2.1.0 successfully recorded under BIPA & GDPR compliance.");
        await fetchStatuses();
      }
    } catch (err) {
      setError("Failed to record biometric consent.");
    } finally {
      setActionLoading(null);
    }
  };

  const isFaceEnrolled = faceStatus?.enrolled === true || faceStatus?.exists === true || faceStatus?.status === 'ENROLLED';
  const isVoiceEnrolled = voiceStatus?.enrolled === true || voiceStatus?.exists === true || voiceStatus?.status === 'ENROLLED';

  return (
    <div className="flex h-screen bg-slate-50 text-slate-800 font-sans overflow-hidden">
      <Sidebar />

      <div className="flex-1 flex flex-col min-w-0 overflow-y-auto">
        <TopBar
          title="Biometric Profiles & Enrollment"
          subtitle="Manage AEAD encrypted face and voice identity templates"
        />

        <main className="flex-1 p-6 md:p-8 space-y-6 max-w-6xl mx-auto w-full">
          {/* Header Action Banner */}
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-2 border-b border-slate-200">
            <div>
              <h2 className="text-xl font-extrabold text-slate-900">Enrolled Identity Baselines</h2>
              <p className="text-xs text-slate-500 mt-0.5">
                Biometric templates for <strong className="text-slate-800">{user?.name || user?.email}</strong> in <strong className="text-slate-800">{user?.organization || 'Enterprise'}</strong>
              </p>
            </div>

            <button
              onClick={fetchStatuses}
              disabled={loading}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-white border border-slate-200 rounded-lg text-xs font-semibold text-slate-700 hover:bg-slate-50 shadow-xs transition disabled:opacity-50"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin text-blue-600' : ''}`} />
              <span>Refresh Status</span>
            </button>
          </div>

          {message && (
            <div className="p-3.5 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs flex items-center justify-between">
              <div className="flex items-center gap-2">
                <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
                <span>{message}</span>
              </div>
              <button onClick={() => setMessage(null)} className="text-emerald-700 font-bold hover:underline">Dismiss</button>
            </div>
          )}

          {error && (
            <div className="p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 text-xs flex items-center justify-between">
              <div className="flex items-center gap-2">
                <AlertCircle className="w-4 h-4 text-rose-600 shrink-0" />
                <span>{error}</span>
              </div>
              <button onClick={() => setError(null)} className="text-rose-700 font-bold hover:underline">Dismiss</button>
            </div>
          )}

          {/* Biometric Cards Grid */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            {/* Card 1: Face Biometric Profile */}
            <div className="bg-white rounded-2xl border border-slate-200 shadow-xs p-6 space-y-5">
              <div className="flex items-start justify-between">
                <div className="flex items-center gap-3">
                  <div className="w-10 h-10 rounded-xl bg-blue-50 text-blue-600 flex items-center justify-center border border-blue-100">
                    <Camera className="w-5 h-5" />
                  </div>
                  <div>
                    <h3 className="text-sm font-bold text-slate-900">Module 1: Facial Identity Baseline</h3>
                    <p className="text-xs text-slate-500">InceptionResnetV1 512-Dimensional Vector</p>
                  </div>
                </div>

                <span className={`inline-flex px-2.5 py-1 rounded-full text-[11px] font-semibold border ${
                  isFaceEnrolled
                    ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                    : 'bg-amber-50 text-amber-700 border-amber-200'
                }`}>
                  {isFaceEnrolled ? 'Enrolled & Verified' : 'Action Required: Unenrolled'}
                </span>
              </div>

              <div className="p-4 bg-slate-50 rounded-xl border border-slate-100 space-y-2 text-xs">
                <div className="flex items-center justify-between">
                  <span className="text-slate-500">Encryption Scheme</span>
                  <span className="font-mono font-semibold text-slate-800">AES-256-GCM (AEAD)</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-slate-500">Authentication Tag</span>
                  <span className="font-mono text-slate-800">128-bit Poly1305 / GCM Tag</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-slate-500">Model Dimensions</span>
                  <span className="font-mono text-slate-800">512 Features (L2-Normalized)</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-slate-500">Raw Media Storage</span>
                  <span className="font-semibold text-emerald-700">Zero Raw Video Persisted</span>
                </div>
              </div>

              <div className="flex items-center justify-between pt-2">
                {isFaceEnrolled ? (
                  <>
                    <button
                      onClick={handleDeleteFace}
                      disabled={actionLoading === 'delete-face'}
                      className="px-3 py-1.5 text-xs font-semibold text-rose-600 hover:text-rose-700 hover:bg-rose-50 rounded-lg border border-rose-200 transition flex items-center gap-1.5 disabled:opacity-50"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                      <span>{actionLoading === 'delete-face' ? 'Revoking...' : 'Revoke Template'}</span>
                    </button>

                    <button
                      onClick={() => navigate('/enroll-face?mode=reenroll')}
                      className="px-4 py-1.5 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-xs font-semibold shadow-xs transition flex items-center gap-1.5"
                    >
                      <span>Re-Enroll Face Profile</span>
                      <ArrowRight className="w-3.5 h-3.5" />
                    </button>
                  </>
                ) : (
                  <button
                    onClick={() => navigate('/enroll-face')}
                    className="w-full py-2.5 bg-blue-600 hover:bg-blue-700 text-white rounded-xl text-xs font-bold shadow-xs transition flex items-center justify-center gap-2"
                  >
                    <span>Start Face Enrollment</span>
                    <ArrowRight className="w-4 h-4" />
                  </button>
                )}
              </div>
            </div>

            {/* Card 2: Voice Biometric Profile */}
            <div className="bg-white rounded-2xl border border-slate-200 shadow-xs p-6 space-y-5">
              <div className="flex items-start justify-between">
                <div className="flex items-center gap-3">
                  <div className="w-10 h-10 rounded-xl bg-indigo-50 text-indigo-600 flex items-center justify-center border border-indigo-100">
                    <Mic className="w-5 h-5" />
                  </div>
                  <div>
                    <h3 className="text-sm font-bold text-slate-900">Module 3: Vocal Identity Baseline</h3>
                    <p className="text-xs text-slate-500">ECAPA-TDNN 192-Dimensional Speaker Model</p>
                  </div>
                </div>

                <span className={`inline-flex px-2.5 py-1 rounded-full text-[11px] font-semibold border ${
                  isVoiceEnrolled
                    ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                    : 'bg-amber-50 text-amber-700 border-amber-200'
                }`}>
                  {isVoiceEnrolled ? 'Enrolled & Verified' : 'Action Required: Unenrolled'}
                </span>
              </div>

              <div className="p-4 bg-slate-50 rounded-xl border border-slate-100 space-y-2 text-xs">
                <div className="flex items-center justify-between">
                  <span className="text-slate-500">Speaker Model</span>
                  <span className="font-mono font-semibold text-slate-800">ECAPA-TDNN (Pretrained)</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-slate-500">Feature Representation</span>
                  <span className="font-mono text-slate-800">192-d d-vector (Unit Sphere)</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-slate-500">Audio PAD Engine</span>
                  <span className="font-semibold text-slate-800">Acoustic Anti-Replay Active</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-slate-500">Raw Audio Storage</span>
                  <span className="font-semibold text-emerald-700">Zero Audio Clips Persisted</span>
                </div>
              </div>

              <div className="flex items-center justify-between pt-2">
                {isVoiceEnrolled ? (
                  <>
                    <button
                      onClick={handleDeleteVoice}
                      disabled={actionLoading === 'delete-voice'}
                      className="px-3 py-1.5 text-xs font-semibold text-rose-600 hover:text-rose-700 hover:bg-rose-50 rounded-lg border border-rose-200 transition flex items-center gap-1.5 disabled:opacity-50"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                      <span>{actionLoading === 'delete-voice' ? 'Revoking...' : 'Revoke Template'}</span>
                    </button>

                    <button
                      onClick={() => navigate('/enroll-voice?mode=reenroll')}
                      className="px-4 py-1.5 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-xs font-semibold shadow-xs transition flex items-center gap-1.5"
                    >
                      <span>Re-Enroll Voice Profile</span>
                      <ArrowRight className="w-3.5 h-3.5" />
                    </button>
                  </>
                ) : (
                  <button
                    onClick={() => navigate('/enroll-voice')}
                    className="w-full py-2.5 bg-blue-600 hover:bg-blue-700 text-white rounded-xl text-xs font-bold shadow-xs transition flex items-center justify-center gap-2"
                  >
                    <span>Start Voice Enrollment</span>
                    <ArrowRight className="w-4 h-4" />
                  </button>
                )}
              </div>
            </div>
          </div>

          {/* Consent, Retention & Right-to-be-Forgotten Control */}
          <div className="p-6 bg-white rounded-2xl border border-slate-200 shadow-xs space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div className="flex items-center gap-3">
                <div className="w-10 h-10 rounded-xl bg-emerald-50 text-emerald-600 flex items-center justify-center border border-emerald-100">
                  <ShieldCheck className="w-5 h-5" />
                </div>
                <div>
                  <h3 className="text-sm font-bold text-slate-900">Biometric Consent & Retention Policy</h3>
                  <p className="text-xs text-slate-500">BIPA 740 ILCS 14 & GDPR Article 9/17 Compliant Governance</p>
                </div>
              </div>

              <span className={`inline-flex px-2.5 py-1 rounded-full text-[11px] font-semibold border ${
                consentStatus?.has_active_consent
                  ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                  : 'bg-amber-50 text-amber-700 border-amber-200'
              }`}>
                {consentStatus?.has_active_consent ? 'Active Informed Consent' : 'Consent Action Pending'}
              </span>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 p-3.5 bg-slate-50 rounded-xl border border-slate-100 text-xs">
              <div>
                <span className="text-slate-500 block text-[11px]">Consent Policy Version</span>
                <span className="font-mono font-semibold text-slate-800">
                  {consentStatus?.consent?.consent_version || '2.1.0 (Enterprise)'}
                </span>
              </div>
              <div>
                <span className="text-slate-500 block text-[11px]">Retention Limit</span>
                <span className="font-mono font-semibold text-slate-800">
                  {consentStatus?.consent?.retention_days ? `${consentStatus.consent.retention_days} Days Max` : '365 Days Max'}
                </span>
              </div>
              <div>
                <span className="text-slate-500 block text-[11px]">Recorded Timestamp</span>
                <span className="font-mono text-slate-800">
                  {consentStatus?.consent?.recorded_at ? new Date(consentStatus.consent.recorded_at).toLocaleDateString() : 'Active session baseline'}
                </span>
              </div>
            </div>

            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pt-2 border-t border-slate-100">
              <p className="text-xs text-slate-500 max-w-xl">
                You have the permanent right to withdraw consent and delete all biometric templates under GDPR Article 17 (Right to be Forgotten). Purging templates permanently deletes AEAD encrypted profiles and generates an immutable cryptographic erasure certificate.
              </p>

              <div className="flex items-center gap-2 shrink-0">
                {!consentStatus?.has_active_consent && (
                  <button
                    onClick={handleGrantConsent}
                    disabled={actionLoading === 'grant-consent'}
                    className="px-3.5 py-2 text-xs font-semibold bg-emerald-600 hover:bg-emerald-700 text-white rounded-lg transition disabled:opacity-50"
                  >
                    {actionLoading === 'grant-consent' ? 'Recording...' : 'Grant Biometric Consent'}
                  </button>
                )}
                <button
                  onClick={handlePurgeAllBiometrics}
                  disabled={actionLoading === 'purge-all'}
                  className="px-3.5 py-2 text-xs font-semibold text-rose-600 hover:text-rose-700 hover:bg-rose-50 rounded-lg border border-rose-200 transition flex items-center gap-1.5 disabled:opacity-50"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                  <span>{actionLoading === 'purge-all' ? 'Purging All Biometrics...' : 'Withdraw Consent & Purge Templates'}</span>
                </button>
              </div>
            </div>
          </div>

          {/* Privacy & Compliance Assurance Box */}
          <div className="p-6 bg-white rounded-2xl border border-slate-200 shadow-xs space-y-3">
            <div className="flex items-center gap-2">
              <Lock className="w-4 h-4 text-blue-600" />
              <h3 className="text-xs font-bold uppercase tracking-wider text-slate-900">
                Enterprise Zero-Trust Biometric Compliance
              </h3>
            </div>
            <p className="text-xs text-slate-600 leading-relaxed">
              In accordance with BIPA (Biometric Information Privacy Act), GDPR Article 9, and SOC 2 Type II compliance controls, Nivora never stores raw images, video streams, or microphone audio recordings. All templates are one-way non-reversible mathematical projections protected by individual per-template 256-bit AES-GCM keys. Decryption occurs strictly transiently in memory for the duration of mathematical similarity computation.
            </p>
          </div>
        </main>
      </div>
    </div>
  );
}

export default EnrollmentManagementPage;
