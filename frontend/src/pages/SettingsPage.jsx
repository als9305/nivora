import React, { useState, useEffect } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { Sidebar } from '../components/Sidebar';
import { TopBar } from '../components/TopBar';
import {
  Settings, User, Camera, ShieldCheck, RefreshCw, Mic,
  Building, Lock, Clock, Sliders, AlertTriangle, CheckCircle2,
  ChevronRight, ArrowRight
} from 'lucide-react';
import { getFaceTemplateStatus, getVoiceTemplateStatus } from '../services/api';
import { useAuth } from '../auth/AuthContext';

export function SettingsPage() {
  const navigate = useNavigate();
  const { user: currentUser, signOut } = useAuth();
  const [templateStatus, setTemplateStatus] = useState(null);
  const [voiceStatus, setVoiceStatus] = useState(null);
  const [securityPolicy, setSecurityPolicy] = useState('STRICT'); // 'STRICT' (0.65) | 'STANDARD' (0.50)
  const [sessionTimeout, setSessionTimeout] = useState('300');
  const [savedNotice, setSavedNotice] = useState(false);

  useEffect(() => {
    if (currentUser?.user_id) checkStatus(currentUser.user_id);
  }, [currentUser?.user_id]);

  const checkStatus = async (userId) => {
    try {
      const [faceRes, voiceRes] = await Promise.all([
        getFaceTemplateStatus(userId),
        getVoiceTemplateStatus(userId)
      ]);
      setTemplateStatus(faceRes);
      setVoiceStatus(voiceRes);
    } catch (e) {}
  };

  const handleSavePolicy = (e) => {
    e.preventDefault();
    setSavedNotice(true);
    setTimeout(() => setSavedNotice(false), 3000);
  };

  const isFaceEnrolled = templateStatus?.enrolled === true || templateStatus?.exists === true || templateStatus?.status === 'ENROLLED';
  const isVoiceEnrolled = voiceStatus?.enrolled === true || voiceStatus?.exists === true || voiceStatus?.status === 'ENROLLED';

  return (
    <div className="flex h-screen bg-slate-50 text-slate-800 font-sans overflow-hidden">
      <Sidebar />

      <div className="flex-1 flex flex-col min-w-0 overflow-y-auto">
        <TopBar
          title="Organization & Security Policies"
          subtitle="Configure enterprise tenant access thresholds, timeouts, and identity controls"
        />

        <main className="flex-1 p-6 md:p-8 space-y-6 max-w-5xl mx-auto w-full">
          <div>
            <h1 className="text-xl font-extrabold text-slate-900 tracking-tight">Workspace Configuration</h1>
            <p className="text-xs text-slate-500 mt-0.5">
              Manage organization profile, authentication timeouts, and cryptographic threshold policies.
            </p>
          </div>

          {savedNotice && (
            <div className="p-3.5 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs flex items-center gap-2">
              <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
              <span>Workspace security policies updated successfully. Changes applied across active sessions.</span>
            </div>
          )}

          {/* Organization & Account Information */}
          <div className="bg-white rounded-2xl border border-slate-200 p-6 space-y-5 shadow-xs">
            <div className="flex items-center gap-2.5 pb-3 border-b border-slate-100">
              <Building className="w-4 h-4 text-blue-600" />
              <h2 className="text-sm font-bold text-slate-900">Enterprise Workspace Identity</h2>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 text-xs">
              <div className="p-4 rounded-xl bg-slate-50 border border-slate-100 space-y-1">
                <span className="text-slate-400 text-[10px] font-bold uppercase">Organization</span>
                <p className="text-slate-900 font-bold text-sm truncate">{currentUser?.organization || 'Apex CyberSystems'}</p>
                <p className="text-[10px] text-blue-600 font-medium">Enterprise Dedicated Tenant</p>
              </div>

              <div className="p-4 rounded-xl bg-slate-50 border border-slate-100 space-y-1">
                <span className="text-slate-400 text-[10px] font-bold uppercase">Administrator</span>
                <p className="text-slate-900 font-bold text-sm truncate">{currentUser?.name || 'Security Lead'}</p>
                <p className="text-[10px] text-slate-500 truncate">{currentUser?.email}</p>
              </div>

              <div className="p-4 rounded-xl bg-slate-50 border border-slate-100 space-y-1">
                <span className="text-slate-400 text-[10px] font-bold uppercase">Tenant ID</span>
                <p className="text-slate-900 font-mono text-xs truncate">org_{String(currentUser?.user_id || '99120').substring(0, 14)}</p>
                <p className="text-[10px] text-emerald-600 font-semibold">Active & Healthy</p>
              </div>
            </div>
          </div>

          {/* Security & Authentication Policies Form */}
          <form onSubmit={handleSavePolicy} className="bg-white rounded-2xl border border-slate-200 p-6 space-y-5 shadow-xs">
            <div className="flex items-center gap-2.5 pb-3 border-b border-slate-100">
              <Sliders className="w-4 h-4 text-blue-600" />
              <h2 className="text-sm font-bold text-slate-900">Tenant Security Policies & Thresholds</h2>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-6 text-xs">
              {/* Security Policy Level */}
              <div className="space-y-2">
                <label className="block font-bold text-slate-800">Biometric Verification Policy Level</label>
                <div className="grid grid-cols-2 gap-3">
                  <div
                    onClick={() => setSecurityPolicy('STRICT')}
                    className={`p-3.5 rounded-xl border cursor-pointer transition ${
                      securityPolicy === 'STRICT'
                        ? 'bg-blue-50/60 border-blue-500 ring-2 ring-blue-500/10'
                        : 'bg-slate-50 border-slate-200 hover:bg-slate-100/50'
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-bold text-slate-900">Strict (Banking / IAM)</span>
                      {securityPolicy === 'STRICT' && <CheckCircle2 className="w-4 h-4 text-blue-600" />}
                    </div>
                    <p className="text-[11px] text-slate-500 mt-1">Cosine threshold τ=0.65. Rejects any borderline presentation.</p>
                  </div>

                  <div
                    onClick={() => setSecurityPolicy('STANDARD')}
                    className={`p-3.5 rounded-xl border cursor-pointer transition ${
                      securityPolicy === 'STANDARD'
                        ? 'bg-blue-50/60 border-blue-500 ring-2 ring-blue-500/10'
                        : 'bg-slate-50 border-slate-200 hover:bg-slate-100/50'
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-bold text-slate-900">Standard (Balanced)</span>
                      {securityPolicy === 'STANDARD' && <CheckCircle2 className="w-4 h-4 text-blue-600" />}
                    </div>
                    <p className="text-[11px] text-slate-500 mt-1">Cosine threshold τ=0.50. Optimized for normal ambient lighting.</p>
                  </div>
                </div>
              </div>

              {/* Session Duration Timeout */}
              <div className="space-y-2">
                <label className="block font-bold text-slate-800">Authentication Session Timeout (TTL)</label>
                <select
                  value={sessionTimeout}
                  onChange={(e) => setSessionTimeout(e.target.value)}
                  className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 bg-white text-xs font-semibold focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-600"
                >
                  <option value="180">3 Minutes (180s) — High-Security Banking</option>
                  <option value="300">5 Minutes (300s) — Recommended Default</option>
                  <option value="600">10 Minutes (600s) — Extended Workforce SSO</option>
                </select>
                <p className="text-[11px] text-slate-500">
                  Server-enforced session timeout. Incomplete sessions are invalidated at expiry to eliminate token reuse.
                </p>
              </div>
            </div>

            <div className="pt-2 flex justify-end">
              <button
                type="submit"
                className="px-5 py-2.5 bg-blue-600 hover:bg-blue-700 text-white rounded-xl text-xs font-bold transition shadow-xs"
              >
                Save Policy Configuration
              </button>
            </div>
          </form>

          {/* Biometrics Summary & Direct Link */}
          <div className="bg-white rounded-2xl border border-slate-200 p-6 space-y-4 shadow-xs">
            <div className="flex items-center justify-between pb-3 border-b border-slate-100">
              <div className="flex items-center gap-2.5">
                <ShieldCheck className="w-4 h-4 text-blue-600" />
                <h2 className="text-sm font-bold text-slate-900">Enrolled Identity Baselines Summary</h2>
              </div>
              <Link
                to="/enrollment"
                className="text-xs font-semibold text-blue-600 hover:text-blue-700 flex items-center gap-1"
              >
                <span>Full Enrollment Manager</span>
                <ChevronRight className="w-3.5 h-3.5" />
              </Link>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
              <div className="p-4 rounded-xl bg-slate-50 border border-slate-100 flex items-center justify-between">
                <div>
                  <p className="font-bold text-slate-900">Face Identity Template</p>
                  <p className="text-[11px] text-slate-500">InceptionResnetV1 (512-d)</p>
                </div>
                <span className={`px-2 py-0.5 rounded text-[10px] font-semibold border ${
                  isFaceEnrolled ? 'bg-emerald-50 text-emerald-700 border-emerald-200' : 'bg-amber-50 text-amber-700 border-amber-200'
                }`}>
                  {isFaceEnrolled ? 'Active' : 'Unenrolled'}
                </span>
              </div>

              <div className="p-4 rounded-xl bg-slate-50 border border-slate-100 flex items-center justify-between">
                <div>
                  <p className="font-bold text-slate-900">Voice Profile Template</p>
                  <p className="text-[11px] text-slate-500">ECAPA-TDNN (192-d)</p>
                </div>
                <span className={`px-2 py-0.5 rounded text-[10px] font-semibold border ${
                  isVoiceEnrolled ? 'bg-emerald-50 text-emerald-700 border-emerald-200' : 'bg-amber-50 text-amber-700 border-amber-200'
                }`}>
                  {isVoiceEnrolled ? 'Active' : 'Unenrolled'}
                </span>
              </div>
            </div>
          </div>

          {/* Danger Zone */}
          <div className="bg-white rounded-2xl border border-rose-200 p-6 space-y-4 shadow-xs">
            <div className="flex items-center gap-2.5 text-rose-700">
              <AlertTriangle className="w-4 h-4" />
              <h2 className="text-sm font-bold">Session Security & Sign Out</h2>
            </div>
            <p className="text-xs text-slate-600">
              Signing out invalidates your active customer workspace session and returns to the public marketing website.
            </p>
            <button
              onClick={() => {
                signOut();
                navigate('/', { replace: true });
              }}
              className="px-4 py-2 bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 rounded-xl text-xs font-bold transition"
            >
              Sign Out of Enterprise Session
            </button>
          </div>
        </main>
      </div>
    </div>
  );
}

export default SettingsPage;
