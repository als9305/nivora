import React, { useState, useEffect } from 'react';
import { Sidebar } from '../components/Sidebar';
import { TopBar } from '../components/TopBar';
import {
  Lock, ShieldCheck, Key, FileText, Cpu, CheckCircle2,
  Layers, Sparkles, AlertTriangle, ShieldAlert, Laptop,
  Trash2, RefreshCw, Check, Send, AlertCircle
} from 'lucide-react';
import {
  listUserDevicesApi,
  registerDeviceApi,
  revokeDeviceApi,
  listFraudAlertsApi,
  resolveFraudAlertApi,
  getBiometricConsentStatusApi,
  purgeBiometricDataApi,
  initiateAccountRecoveryApi
} from '../services/api';
import { useAuth } from '../auth/AuthContext';

export function SecurityPage() {
  const { user } = useAuth();
  const [activeTab, setActiveTab] = useState('architecture');

  // Device state
  const [devices, setDevices] = useState([]);
  const [loadingDevices, setLoadingDevices] = useState(false);
  const [registeringDevice, setRegisteringDevice] = useState(false);

  // Fraud alerts state
  const [alerts, setAlerts] = useState([]);
  const [loadingAlerts, setLoadingAlerts] = useState(false);
  const [selectedAlert, setSelectedAlert] = useState(null);
  const [resolutionNotes, setResolutionNotes] = useState('');

  // Privacy & Consent state
  const [consent, setConsent] = useState(null);
  const [purging, setPurging] = useState(false);
  const [purgeSuccess, setPurgeSuccess] = useState(null);

  // Recovery state
  const [recoveryEmail, setRecoveryEmail] = useState('');
  const [recoverySent, setRecoverySent] = useState(false);

  const fetchDevices = async () => {
    if (!user?.user_id) return;
    setLoadingDevices(true);
    try {
      const res = await listUserDevicesApi(user.user_id);
      if (res?.success) setDevices(res.devices || []);
    } catch (e) {
      console.error('Device load error:', e);
    } finally {
      setLoadingDevices(false);
    }
  };

  const fetchAlerts = async () => {
    setLoadingAlerts(true);
    try {
      const res = await listFraudAlertsApi();
      if (res?.success) setAlerts(res.alerts || []);
    } catch (e) {
      console.error('Alerts load error:', e);
    } finally {
      setLoadingAlerts(false);
    }
  };

  const fetchConsent = async () => {
    if (!user?.user_id) return;
    try {
      const res = await getBiometricConsentStatusApi(user.user_id);
      if (res?.success) setConsent(res.consent);
    } catch (e) {
      console.warn('Consent load error:', e);
    }
  };

  useEffect(() => {
    fetchDevices();
    fetchAlerts();
    fetchConsent();
    if (user?.email) setRecoveryEmail(user.email);
  }, [user]);

  const handleRegisterCurrentDevice = async () => {
    setRegisteringDevice(true);
    try {
      const telemetry = {
        user_agent: navigator.userAgent,
        screen_resolution: `${window.screen.width}x${window.screen.height}`,
        platform: navigator.platform,
        language: navigator.language,
        timezone: Intl.DateTimeFormat().resolvedOptions().timeZone
      };
      const res = await registerDeviceApi({
        user_id: user?.user_id,
        device_name: `${navigator.platform || 'Workstation'} Browser Client`,
        telemetry
      });
      if (res?.success) {
        alert('Device enrolled successfully!');
        fetchDevices();
      }
    } catch (e) {
      alert('Enrollment error: ' + e.message);
    } finally {
      setRegisteringDevice(false);
    }
  };

  const handleRevokeDevice = async (deviceId) => {
    if (!confirm('Revoke this device? Future logins from this browser will require step-up re-authorization.')) return;
    try {
      await revokeDeviceApi(deviceId, user?.user_id);
      fetchDevices();
    } catch (e) {
      alert('Revocation error: ' + e.message);
    }
  };

  const handleResolveAlert = async (e) => {
    e.preventDefault();
    if (!selectedAlert || !resolutionNotes.trim()) return;
    try {
      await resolveFraudAlertApi(selectedAlert.alert_id, resolutionNotes.trim());
      setSelectedAlert(null);
      setResolutionNotes('');
      fetchAlerts();
    } catch (e) {
      alert('Resolution error: ' + e.message);
    }
  };

  const handlePurgeBiometrics = async () => {
    if (!confirm('PERMANENT DELETION: Are you sure you want to permanently erase all AEAD face and voice templates? You will need to re-enroll biometrics to authenticate.')) return;
    setPurging(true);
    try {
      const res = await purgeBiometricDataApi(user?.user_id);
      if (res?.success) {
        setPurgeSuccess(res);
        fetchConsent();
      }
    } catch (e) {
      alert('Purge error: ' + e.message);
    } finally {
      setPurging(false);
    }
  };

  const handleInitiateRecovery = async (e) => {
    e.preventDefault();
    try {
      const res = await initiateAccountRecoveryApi(recoveryEmail);
      if (res?.success) {
        setRecoverySent(true);
      }
    } catch (e) {
      alert('Recovery error: ' + e.message);
    }
  };

  return (
    <div className="flex h-screen bg-slate-50 text-slate-800 font-sans antialiased overflow-hidden">
      <Sidebar />
      <div className="flex-1 flex flex-col h-full overflow-hidden">
        <TopBar />
        <main className="flex-1 overflow-y-auto p-6 md:p-8 space-y-6">

          {/* Section Header */}
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-2 border-b border-slate-200">
            <div>
              <div className="flex items-center gap-2">
                <span className="text-xs font-semibold px-2 py-0.5 rounded-full bg-blue-50 text-blue-700 border border-blue-200">
                  Zero-Trust Controls
                </span>
                <span className="text-xs font-semibold px-2 py-0.5 rounded-full bg-indigo-50 text-indigo-700 border border-indigo-200">
                  Dilithium-5 PQC
                </span>
              </div>
              <h1 className="text-2xl font-bold text-slate-900 mt-1">Platform Security, Device Trust & Governance</h1>
              <p className="text-xs text-slate-500 mt-0.5">
                Manage registered device trust, monitor real-time fraud alerts, and exercise GDPR/BIPA biometric deletion rights.
              </p>
            </div>
          </div>

          {/* Tabs */}
          <div className="flex items-center gap-1 border-b border-slate-200">
            {[
              { id: 'architecture', label: 'Security Architecture', icon: Lock },
              { id: 'devices', label: 'Device Trust & Credentials', icon: Laptop, count: devices.length },
              { id: 'fraud', label: 'Fraud Alerts & Anomaly Intel', icon: ShieldAlert, count: alerts.filter(a => !a.is_resolved).length },
              { id: 'privacy', label: 'Biometric Privacy & Consent', icon: ShieldCheck },
              { id: 'recovery', label: 'Account Recovery', icon: Key }
            ].map((tab) => {
              const Icon = tab.icon;
              const isActive = activeTab === tab.id;
              return (
                <button
                  key={tab.id}
                  onClick={() => setActiveTab(tab.id)}
                  className={`flex items-center gap-2 px-4 py-2.5 text-xs font-semibold border-b-2 transition ${
                    isActive
                      ? 'border-blue-600 text-blue-600'
                      : 'border-transparent text-slate-500 hover:text-slate-800'
                  }`}
                >
                  <Icon className="w-4 h-4" />
                  <span>{tab.label}</span>
                  {tab.count !== undefined && tab.count > 0 && (
                    <span className="px-1.5 py-0.2 rounded-full text-[10px] bg-blue-100 text-blue-700 font-bold">
                      {tab.count}
                    </span>
                  )}
                </button>
              );
            })}
          </div>

          {/* TAB 1: ARCHITECTURE */}
          {activeTab === 'architecture' && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
              <div className="bg-white rounded-xl border border-slate-200 p-6 space-y-3 shadow-sm">
                <div className="w-10 h-10 rounded-lg bg-blue-50 flex items-center justify-center text-blue-600">
                  <ShieldCheck className="w-5 h-5" />
                </div>
                <h3 className="text-base font-bold text-slate-900">Module 1: Facial Identity Verification</h3>
                <p className="text-xs text-slate-600 leading-relaxed">
                  512-dimensional InceptionResnetV1 embedding cosine matching against AES-256-GCM AEAD encrypted templates.
                </p>
                <div className="flex items-center gap-1.5 text-xs font-semibold text-emerald-700">
                  <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                  <span>Zero Plaintext Embeddings on Disk</span>
                </div>
              </div>

              <div className="bg-white rounded-xl border border-slate-200 p-6 space-y-3 shadow-sm">
                <div className="w-10 h-10 rounded-lg bg-emerald-50 flex items-center justify-center text-emerald-600">
                  <Cpu className="w-5 h-5" />
                </div>
                <h3 className="text-base font-bold text-slate-900">Module 2: Face Liveness Detection</h3>
                <p className="text-xs text-slate-600 leading-relaxed">
                  Passive optical micro-motion FFT tracking combined with randomized challenge kinematics to thwart 2D and screen replays.
                </p>
                <div className="flex items-center gap-1.5 text-xs font-semibold text-emerald-700">
                  <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                  <span>APCER 0.00% on Verified Attack Callsets</span>
                </div>
              </div>

              <div className="bg-white rounded-xl border border-slate-200 p-6 space-y-3 shadow-sm">
                <div className="w-10 h-10 rounded-lg bg-indigo-50 flex items-center justify-center text-indigo-600">
                  <Layers className="w-5 h-5" />
                </div>
                <h3 className="text-base font-bold text-slate-900">Module 3: Voice Identity & Audio PAD</h3>
                <p className="text-xs text-slate-600 leading-relaxed">
                  192-dimensional ECAPA-TDNN acoustic speaker embedding verification paired with domain-adapted audio PAD defense.
                </p>
                <div className="flex items-center gap-1.5 text-xs font-semibold text-emerald-700">
                  <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                  <span>98.5% Synthetic Voice Clone Interception</span>
                </div>
              </div>

              <div className="bg-white rounded-xl border border-slate-200 p-6 space-y-3 shadow-sm">
                <div className="w-10 h-10 rounded-lg bg-purple-50 flex items-center justify-center text-purple-600">
                  <Sparkles className="w-5 h-5" />
                </div>
                <h3 className="text-base font-bold text-slate-900">Module 4: DeepQShield Deepfake Detection</h3>
                <p className="text-xs text-slate-600 leading-relaxed">
                  ResNeXt50 neural architecture with spatial-temporal lattice boundary analysis and Dilithium-5 signed assertions.
                </p>
                <div className="flex items-center gap-1.5 text-xs font-semibold text-emerald-700">
                  <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                  <span>Post-Quantum Dilithium-5 Cryptography</span>
                </div>
              </div>
            </div>
          )}

          {/* TAB 2: DEVICE TRUST */}
          {activeTab === 'devices' && (
            <div className="space-y-6">
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="text-sm font-semibold text-slate-900">Registered Trusted Devices</h2>
                  <p className="text-xs text-slate-500">Software fingerprint credentials used to identify recognized login environments.</p>
                </div>
                <button
                  onClick={handleRegisterCurrentDevice}
                  disabled={registeringDevice}
                  className="px-3.5 py-1.5 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-xs font-semibold shadow-sm transition"
                >
                  {registeringDevice ? 'Registering...' : 'Enroll Current Device'}
                </button>
              </div>

              <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
                {devices.length === 0 ? (
                  <div className="p-8 text-center text-xs text-slate-500">No devices enrolled. Enroll your workstation to establish trust.</div>
                ) : (
                  <table className="w-full text-left border-collapse text-xs">
                    <thead>
                      <tr className="bg-slate-50 text-slate-500 border-b border-slate-200 uppercase tracking-wider font-medium text-[11px]">
                        <th className="px-6 py-3">Device Name</th>
                        <th className="px-6 py-3">Fingerprint</th>
                        <th className="px-6 py-3">Platform</th>
                        <th className="px-6 py-3">Status</th>
                        <th className="px-6 py-3 text-right">Actions</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 text-slate-700">
                      {devices.map((dev) => (
                        <tr key={dev.device_id} className="hover:bg-slate-50/60 transition">
                          <td className="px-6 py-4 font-semibold text-slate-900 flex items-center gap-2">
                            <Laptop className="w-4 h-4 text-blue-600 shrink-0" />
                            <span>{dev.device_name}</span>
                          </td>
                          <td className="px-6 py-4 font-mono text-[11px] text-slate-500">
                            {dev.fingerprint?.slice(0, 16)}...
                          </td>
                          <td className="px-6 py-4 text-slate-600">{dev.platform || 'Browser'}</td>
                          <td className="px-6 py-4">
                            <span className={`px-2 py-0.5 rounded text-[10px] font-semibold ${
                              dev.trust_status === 'TRUSTED' ? 'bg-emerald-50 text-emerald-700 border border-emerald-200' : 'bg-rose-50 text-rose-700 border border-rose-200'
                            }`}>
                              {dev.trust_status}
                            </span>
                          </td>
                          <td className="px-6 py-4 text-right">
                            {dev.trust_status !== 'REVOKED' && (
                              <button
                                onClick={() => handleRevokeDevice(dev.device_id)}
                                className="px-2 py-1 bg-rose-50 text-rose-700 hover:bg-rose-100 rounded text-[11px] font-semibold border border-rose-200"
                              >
                                Revoke
                              </button>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </div>
            </div>
          )}

          {/* TAB 3: FRAUD ALERTS */}
          {activeTab === 'fraud' && (
            <div className="space-y-6">
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="text-sm font-semibold text-slate-900">Fraud Intelligence Incidents</h2>
                  <p className="text-xs text-slate-500">Real-time alerts triggered by attack velocity bursts, deepfake clusters, and presentation spoofs.</p>
                </div>
                <button onClick={fetchAlerts} className="p-1.5 text-slate-400 hover:text-slate-700 rounded-lg hover:bg-slate-100">
                  <RefreshCw className="w-4 h-4" />
                </button>
              </div>

              <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
                {alerts.length === 0 ? (
                  <div className="p-12 text-center text-xs text-slate-500">
                    <ShieldCheck className="w-8 h-8 text-emerald-500 mx-auto mb-2" />
                    <p className="font-semibold text-slate-800">Zero active threat anomalies detected</p>
                    <p className="text-[11px] text-slate-400">All authentication telemetry falls within safe confidence bounds.</p>
                  </div>
                ) : (
                  <div className="divide-y divide-slate-100 text-xs">
                    {alerts.map((alt) => (
                      <div key={alt.alert_id} className="p-4 hover:bg-slate-50/60 flex items-start justify-between gap-4">
                        <div className="space-y-1">
                          <div className="flex items-center gap-2">
                            <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                              alt.severity === 'CRITICAL' ? 'bg-rose-100 text-rose-800' : 'bg-amber-100 text-amber-800'
                            }`}>
                              {alt.severity}
                            </span>
                            <span className="font-mono font-bold text-slate-900">{alt.alert_type}</span>
                            <span className="text-slate-400 text-[11px]">{new Date(alt.created_at).toLocaleTimeString()}</span>
                          </div>
                          <p className="text-slate-700">{alt.summary}</p>
                          <p className="text-slate-500 text-[11px] font-mono">User: {alt.user_id} | Client IP: {alt.client_ip}</p>
                        </div>

                        <div>
                          {alt.is_resolved ? (
                            <span className="text-emerald-700 text-xs font-semibold flex items-center gap-1">
                              <CheckCircle2 className="w-4 h-4" /> Resolved
                            </span>
                          ) : (
                            <button
                              onClick={() => setSelectedAlert(alt)}
                              className="px-3 py-1 bg-blue-50 text-blue-700 hover:bg-blue-100 border border-blue-200 rounded text-xs font-semibold"
                            >
                              Review & Resolve
                            </button>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}

          {/* TAB 4: BIOMETRIC PRIVACY & CONSENT */}
          {activeTab === 'privacy' && (
            <div className="space-y-6">
              {purgeSuccess && (
                <div className="p-4 bg-rose-50 border border-rose-200 rounded-xl space-y-1 text-xs text-rose-900">
                  <p className="font-bold flex items-center gap-1.5">
                    <CheckCircle2 className="w-4 h-4 text-rose-600" />
                    Biometric Templates Erased Permanently (Right-to-be-Forgotten)
                  </p>
                  <p className="font-mono text-[11px] text-rose-700">Receipt Digest: {purgeSuccess.deletion_receipt_hash}</p>
                </div>
              )}

              <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-4">
                <h2 className="text-sm font-semibold text-slate-900">BIPA & GDPR Biometric Consent Status</h2>
                <div className="p-4 bg-slate-50 rounded-xl border border-slate-100 grid grid-cols-2 gap-4 text-xs">
                  <div>
                    <span className="text-slate-500 text-[10px]">Processing Consent</span>
                    <p className="font-bold text-slate-800">{consent ? 'ACTIVE (EXPLICIT CONSENT)' : 'DEFAULT NOTICE'}</p>
                  </div>
                  <div>
                    <span className="text-slate-500 text-[10px]">Jurisdiction Framework</span>
                    <p className="font-semibold text-slate-800">{consent?.jurisdiction || 'BIPA & GDPR ARTICLE 9'}</p>
                  </div>
                  <div>
                    <span className="text-slate-500 text-[10px]">Data Retention Window</span>
                    <p className="font-semibold text-slate-800">{consent?.retention_days || 365} Days Max</p>
                  </div>
                  <div>
                    <span className="text-slate-500 text-[10px]">Storage Encryption</span>
                    <p className="font-mono font-bold text-emerald-700">AES-256-GCM AEAD</p>
                  </div>
                </div>

                <div className="pt-4 border-t border-slate-100 flex items-center justify-between">
                  <div>
                    <h3 className="text-xs font-bold text-slate-900">Right-to-be-Forgotten / Purge Biometric Data</h3>
                    <p className="text-[11px] text-slate-500">Permanently delete your encrypted facial and voice templates from the server.</p>
                  </div>
                  <button
                    onClick={handlePurgeBiometrics}
                    disabled={purging}
                    className="px-4 py-2 bg-rose-600 hover:bg-rose-700 text-white rounded-lg text-xs font-semibold shadow-sm transition flex items-center gap-1.5"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                    <span>{purging ? 'Purging Biometrics...' : 'Purge All Biometrics'}</span>
                  </button>
                </div>
              </div>
            </div>
          )}

          {/* TAB 5: ACCOUNT RECOVERY */}
          {activeTab === 'recovery' && (
            <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-4 max-w-xl">
              <h2 className="text-sm font-semibold text-slate-900">Lost Device / Account Recovery</h2>
              <p className="text-xs text-slate-600 leading-relaxed">
                If you have lost access to your registered device or need to reset your biometric profiles, initiate an emergency identity challenge.
              </p>

              {recoverySent ? (
                <div className="p-4 bg-emerald-50 border border-emerald-200 text-emerald-800 rounded-xl text-xs space-y-1">
                  <p className="font-bold">Recovery Challenge Dispatched</p>
                  <p className="text-[11px]">Check your registered email for your 6-digit emergency verification code.</p>
                </div>
              ) : (
                <form onSubmit={handleInitiateRecovery} className="space-y-3 text-xs">
                  <div>
                    <label className="font-semibold text-slate-700">Account Email</label>
                    <input
                      type="email"
                      required
                      value={recoveryEmail}
                      onChange={(e) => setRecoveryEmail(e.target.value)}
                      className="w-full mt-1 px-3 py-2 border border-slate-300 rounded-lg"
                    />
                  </div>

                  <button
                    type="submit"
                    className="w-full py-2.5 bg-blue-600 hover:bg-blue-700 text-white font-semibold rounded-lg shadow-sm"
                  >
                    Send Emergency Recovery Challenge
                  </button>
                </form>
              )}
            </div>
          )}

        </main>
      </div>

      {/* Resolve Alert Modal */}
      {selectedAlert && (
        <div className="fixed inset-0 bg-slate-900/50 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl border border-slate-200 shadow-xl max-w-md w-full p-6 space-y-4 text-xs">
            <h3 className="text-sm font-bold text-slate-900">Resolve Fraud Incident Alert</h3>
            <p className="text-slate-600">{selectedAlert.summary}</p>
            <form onSubmit={handleResolveAlert} className="space-y-3">
              <div>
                <label className="font-semibold text-slate-700">Security Officer Notes</label>
                <textarea
                  required
                  rows={3}
                  placeholder="Document review findings and resolution actions taken..."
                  value={resolutionNotes}
                  onChange={(e) => setResolutionNotes(e.target.value)}
                  className="w-full mt-1 p-2 border border-slate-300 rounded-lg"
                />
              </div>
              <div className="flex justify-end gap-2">
                <button type="button" onClick={() => setSelectedAlert(null)} className="px-3 py-1.5 border rounded-lg text-slate-700">
                  Cancel
                </button>
                <button type="submit" className="px-3 py-1.5 bg-blue-600 text-white rounded-lg font-semibold">
                  Confirm Resolution
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

    </div>
  );
}

export default SecurityPage;
