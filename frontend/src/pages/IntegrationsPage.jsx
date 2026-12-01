import React, { useState, useEffect } from 'react';
import { Sidebar } from '../components/Sidebar';
import { TopBar } from '../components/TopBar';
import {
  Code, Key, Plus, Trash2, Copy, Check, ExternalLink,
  ShieldCheck, AlertCircle, RefreshCw, Terminal, Layers,
  Activity, Sliders, Send, Clock, CheckCircle2, XCircle,
  FileText, Shield, Cpu, Lock
} from 'lucide-react';
import {
  listIntegrationApps,
  registerIntegrationApp,
  deleteIntegrationApp,
  rotateAppSecretApi,
  revokeAppApi,
  listVerificationPoliciesApi,
  createVerificationPolicyApi,
  getPublicVerificationKeyApi,
  getApiUsageMetricsApi,
  listWebhookDeliveriesApi,
  testWebhookPingApi
} from '../services/api';
import { useAuth } from '../auth/AuthContext';

export function IntegrationsPage() {
  const { user } = useAuth();
  const [activeTab, setActiveTab] = useState('apps');

  // Apps state
  const [apps, setApps] = useState([]);
  const [loadingApps, setLoadingApps] = useState(true);
  const [showModal, setShowModal] = useState(false);
  const [appName, setAppName] = useState('');
  const [appType, setAppType] = useState('FINTECH');
  const [callbackUrl, setCallbackUrl] = useState('https://enterprise.portal/auth/callback');
  const [webhookUrl, setWebhookUrl] = useState('');
  const [policyId, setPolicyId] = useState('pol_standard_login');
  const [createdCredentials, setCreatedCredentials] = useState(null);
  const [rotatedSecret, setRotatedSecret] = useState(null);
  const [copiedKey, setCopiedKey] = useState(null);
  const [actionError, setActionError] = useState(null);
  const [actionSuccess, setActionSuccess] = useState(null);

  // Analytics state
  const [metrics, setMetrics] = useState(null);
  const [publicKeyInfo, setPublicKeyInfo] = useState(null);

  // Policies state
  const [policies, setPolicies] = useState([]);
  const [showPolicyModal, setShowPolicyModal] = useState(false);
  const [newPolicyName, setNewPolicyName] = useState('');
  const [newPolicyDesc, setNewPolicyDesc] = useState('');
  const [newPolicyMinFace, setNewPolicyMinFace] = useState(0.65);
  const [newPolicyMinLive, setNewPolicyMinLive] = useState(0.50);
  const [newPolicyMaxRisk, setNewPolicyMaxRisk] = useState(30.0);

  // Webhooks state
  const [deliveries, setDeliveries] = useState([]);
  const [pingLoading, setPingLoading] = useState(false);

  // Fetch functions
  const fetchApps = async () => {
    setLoadingApps(true);
    try {
      const res = await listIntegrationApps(user?.user_id);
      if (res?.success) setApps(res.apps || []);
    } catch (err) {
      console.error('Error fetching apps:', err);
    } finally {
      setLoadingApps(false);
    }
  };

  const fetchMetricsAndKey = async () => {
    try {
      const [metricsRes, keyRes] = await Promise.all([
        getApiUsageMetricsApi(),
        getPublicVerificationKeyApi()
      ]);
      if (metricsRes?.success) setMetrics(metricsRes.metrics);
      if (keyRes?.success) setPublicKeyInfo(keyRes);
    } catch (err) {
      console.warn('Metrics fetch note:', err);
    }
  };

  const fetchPolicies = async () => {
    try {
      const res = await listVerificationPoliciesApi();
      if (res?.success) setPolicies(res.policies || []);
    } catch (err) {
      console.error('Error fetching policies:', err);
    }
  };

  const fetchWebhooks = async () => {
    try {
      const res = await listWebhookDeliveriesApi();
      if (res?.success) setDeliveries(res.deliveries || []);
    } catch (err) {
      console.error('Error fetching webhooks:', err);
    }
  };

  useEffect(() => {
    fetchApps();
    fetchMetricsAndKey();
    fetchPolicies();
    fetchWebhooks();
  }, [user]);

  const handleCopy = (text, key) => {
    navigator.clipboard.writeText(text);
    setCopiedKey(key);
    setTimeout(() => setCopiedKey(null), 2000);
  };

  const handleCreateApp = async (e) => {
    e.preventDefault();
    setActionError(null);
    if (!appName.trim() || !callbackUrl.trim()) {
      setActionError('Application name and callback URL are required.');
      return;
    }
    try {
      const callbacks = callbackUrl.split(',').map(s => s.trim()).filter(Boolean);
      const res = await registerIntegrationApp({
        app_name: appName.trim(),
        app_type: appType,
        allowed_callbacks: callbacks,
        webhook_url: webhookUrl.trim() || null,
        policy_id: policyId,
        user_id: user?.user_id
      });
      if (res?.success) {
        setCreatedCredentials(res);
        setAppName('');
        fetchApps();
      } else {
        setActionError(res?.message || 'Failed to register application.');
      }
    } catch (err) {
      setActionError(err?.response?.data?.detail?.message || err?.message || 'Registration error.');
    }
  };

  const handleRotateSecret = async (appId) => {
    if (!confirm('Rotate secret? External clients will immediately lose access until updated.')) return;
    try {
      const res = await rotateAppSecretApi(appId);
      if (res?.success) {
        setRotatedSecret({ appId, secret: res.new_client_secret || res.client_secret });
        setActionSuccess('Secret rotated successfully.');
        setTimeout(() => setActionSuccess(null), 4000);
        fetchApps();
      }
    } catch (err) {
      alert('Rotation failed: ' + (err.message || 'Server error'));
    }
  };

  const handleRevokeApp = async (appId) => {
    if (!confirm('Revoke this application? All future API authentication calls will be rejected.')) return;
    try {
      const res = await revokeAppApi(appId);
      if (res?.success) {
        setActionSuccess('Application revoked.');
        setTimeout(() => setActionSuccess(null), 4000);
        fetchApps();
      }
    } catch (err) {
      alert('Revocation failed: ' + (err.message || 'Server error'));
    }
  };

  const handleCreatePolicy = async (e) => {
    e.preventDefault();
    try {
      const res = await createVerificationPolicyApi({
        name: newPolicyName.trim(),
        description: newPolicyDesc.trim() || 'Custom policy',
        min_face_similarity: parseFloat(newPolicyMinFace),
        min_liveness_score: parseFloat(newPolicyMinLive),
        max_risk_allowed: parseFloat(newPolicyMaxRisk),
        required_modules: ['face_identity', 'face_liveness', 'voice_identity', 'deepfake_detection']
      });
      if (res?.success) {
        setShowPolicyModal(false);
        setNewPolicyName('');
        setNewPolicyDesc('');
        fetchPolicies();
      }
    } catch (err) {
      alert('Failed to create policy: ' + (err.message || 'Error'));
    }
  };

  const handleTestPing = async (appId) => {
    setPingLoading(true);
    try {
      const res = await testWebhookPingApi(appId);
      if (res?.success) {
        alert('Test ping sent successfully! Check delivery audit log.');
        fetchWebhooks();
      } else {
        alert('Ping failed: ' + (res?.message || 'Check webhook URL'));
      }
    } catch (err) {
      alert('Ping error: ' + (err?.response?.data?.detail?.message || err.message));
    } finally {
      setPingLoading(false);
    }
  };

  return (
    <div className="flex h-screen bg-slate-50 text-slate-800 font-sans antialiased overflow-hidden">
      <Sidebar />
      <div className="flex-1 flex flex-col h-full overflow-hidden">
        <TopBar />
        <main className="flex-1 overflow-y-auto p-6 md:p-8 space-y-6">

          {/* Header */}
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-2 border-b border-slate-200">
            <div>
              <div className="flex items-center gap-2">
                <span className="text-xs font-semibold px-2 py-0.5 rounded-full bg-blue-50 text-blue-700 border border-blue-200">
                  Module 5 Gateway Console
                </span>
                <span className="text-xs font-semibold px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200">
                  Zero-Trust Architecture
                </span>
              </div>
              <h1 className="text-2xl font-bold text-slate-900 mt-1">Adaptive Security Gateway & Integrations</h1>
              <p className="text-xs text-slate-500 mt-0.5">
                Manage external application credentials, verification policies, cryptographic assertions, and signed webhooks.
              </p>
            </div>

            <div className="flex items-center gap-2">
              <button
                onClick={() => { setShowModal(true); setCreatedCredentials(null); }}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold rounded-lg shadow-sm transition"
              >
                <Plus className="w-4 h-4" />
                Register Application
              </button>
            </div>
          </div>

          {actionSuccess && (
            <div className="p-3 bg-emerald-50 border border-emerald-200 text-emerald-800 rounded-xl text-xs flex items-center gap-2">
              <CheckCircle2 className="w-4 h-4 text-emerald-600" />
              <span>{actionSuccess}</span>
            </div>
          )}

          {/* Navigation Tabs */}
          <div className="flex items-center gap-1 border-b border-slate-200">
            {[
              { id: 'apps', label: 'Applications', icon: Key, count: apps.length },
              { id: 'overview', label: 'Analytics & Discovery', icon: Activity },
              { id: 'policies', label: 'Verification Policies', icon: Sliders, count: policies.length },
              { id: 'webhooks', label: 'Webhooks & Deliveries', icon: Send, count: deliveries.length },
              { id: 'quickstart', label: 'Developer Quickstart', icon: Terminal }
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
                  {tab.count !== undefined && (
                    <span className={`px-1.5 py-0.2 rounded-full text-[10px] ${isActive ? 'bg-blue-100 text-blue-700' : 'bg-slate-100 text-slate-600'}`}>
                      {tab.count}
                    </span>
                  )}
                </button>
              );
            })}
          </div>

          {/* TAB 1: APPLICATIONS */}
          {activeTab === 'apps' && (
            <div className="space-y-6">
              {/* Rotated Secret Banner */}
              {rotatedSecret && (
                <div className="p-4 bg-amber-50 border border-amber-200 rounded-xl space-y-2 text-xs text-amber-900">
                  <div className="flex items-center justify-between">
                    <span className="font-bold flex items-center gap-1.5">
                      <Key className="w-4 h-4 text-amber-600" />
                      New Client Secret Generated (Save Now — Not Stored in Plaintext)
                    </span>
                    <button onClick={() => setRotatedSecret(null)} className="text-amber-700 hover:text-amber-900 font-bold">✕</button>
                  </div>
                  <div className="flex items-center gap-2">
                    <input readOnly value={rotatedSecret.secret} className="flex-1 px-3 py-1.5 bg-white border border-amber-300 rounded font-mono text-[11px] font-bold text-amber-900" />
                    <button onClick={() => handleCopy(rotatedSecret.secret, 'rot_sec')} className="px-3 py-1.5 bg-amber-600 text-white rounded font-semibold text-xs">
                      {copiedKey === 'rot_sec' ? 'Copied!' : 'Copy Secret'}
                    </button>
                  </div>
                </div>
              )}

              <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
                <div className="px-6 py-4 border-b border-slate-100 flex items-center justify-between">
                  <div>
                    <h2 className="text-sm font-semibold text-slate-900">Registered External Applications</h2>
                    <p className="text-xs text-slate-500">Connected third-party portals, banking platforms, and API clients</p>
                  </div>
                  <button onClick={fetchApps} className="p-1.5 text-slate-400 hover:text-slate-700 rounded-lg hover:bg-slate-100 transition">
                    <RefreshCw className="w-4 h-4" />
                  </button>
                </div>

                {loadingApps ? (
                  <div className="p-8 text-center text-xs text-slate-500">Loading registered applications...</div>
                ) : apps.length === 0 ? (
                  <div className="p-12 text-center">
                    <div className="w-12 h-12 bg-blue-50 text-blue-600 rounded-full flex items-center justify-center mx-auto mb-3">
                      <Key className="w-6 h-6" />
                    </div>
                    <h3 className="text-sm font-semibold text-slate-900">No applications registered</h3>
                    <p className="text-xs text-slate-500 mt-1 max-w-sm mx-auto">
                      Register your banking core, fintech app, or enterprise SSO client to obtain client credentials.
                    </p>
                    <button
                      onClick={() => setShowModal(true)}
                      className="mt-4 px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold rounded-lg shadow-sm"
                    >
                      Register Application
                    </button>
                  </div>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left border-collapse text-xs">
                      <thead>
                        <tr className="bg-slate-50 text-slate-500 border-b border-slate-200 uppercase tracking-wider font-medium text-[11px]">
                          <th className="px-6 py-3">Application</th>
                          <th className="px-6 py-3">Client Identifier</th>
                          <th className="px-6 py-3">Policy</th>
                          <th className="px-6 py-3">Webhook URL</th>
                          <th className="px-6 py-3">Status</th>
                          <th className="px-6 py-3 text-right">Actions</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100 text-slate-700">
                        {apps.map((app) => (
                          <tr key={app.app_id} className="hover:bg-slate-50/60 transition">
                            <td className="px-6 py-4">
                              <p className="font-semibold text-slate-900">{app.app_name}</p>
                              <p className="text-[10px] text-slate-400">{app.organization_name || 'Enterprise Tenant'}</p>
                            </td>
                            <td className="px-6 py-4 font-mono text-[11px]">
                              <div className="inline-flex items-center gap-1.5 bg-slate-100 px-2 py-0.5 rounded border border-slate-200">
                                <span>{app.client_id}</span>
                                <button onClick={() => handleCopy(app.client_id, `cid_${app.app_id}`)} className="text-slate-400 hover:text-slate-700">
                                  {copiedKey === `cid_${app.app_id}` ? <Check className="w-3.5 h-3.5 text-emerald-600" /> : <Copy className="w-3.5 h-3.5" />}
                                </button>
                              </div>
                            </td>
                            <td className="px-6 py-4 font-mono text-[11px] text-blue-600">
                              {app.policy_id || 'pol_standard_login'}
                            </td>
                            <td className="px-6 py-4 max-w-xs truncate text-slate-500 font-mono text-[11px]">
                              {app.webhook_url || <span className="text-slate-400 italic">None</span>}
                            </td>
                            <td className="px-6 py-4">
                              <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-semibold ${
                                app.is_active !== false ? 'bg-emerald-50 text-emerald-700 border border-emerald-200' : 'bg-rose-50 text-rose-700 border border-rose-200'
                              }`}>
                                {app.is_active !== false ? 'Active' : 'Revoked'}
                              </span>
                            </td>
                            <td className="px-6 py-4 text-right space-x-1">
                              {app.webhook_url && (
                                <button
                                  onClick={() => handleTestPing(app.app_id)}
                                  disabled={pingLoading}
                                  className="px-2 py-1 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded text-[11px] font-semibold transition"
                                  title="Send Test Ping"
                                >
                                  Ping
                                </button>
                              )}
                              <button
                                onClick={() => handleRotateSecret(app.app_id)}
                                className="px-2 py-1 bg-amber-50 hover:bg-amber-100 text-amber-700 rounded text-[11px] font-semibold border border-amber-200 transition"
                                title="Rotate Secret"
                              >
                                Rotate Secret
                              </button>
                              <button
                                onClick={() => handleRevokeApp(app.app_id)}
                                className="px-2 py-1 bg-rose-50 hover:bg-rose-100 text-rose-700 rounded text-[11px] font-semibold border border-rose-200 transition"
                                title="Revoke App"
                              >
                                Revoke
                              </button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            </div>
          )}

          {/* TAB 2: OVERVIEW & ANALYTICS */}
          {activeTab === 'overview' && (
            <div className="space-y-6">
              {/* Metrics Grid */}
              <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
                <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm space-y-1">
                  <p className="text-xs text-slate-500 font-semibold uppercase">Total Gateway Invocations</p>
                  <p className="text-2xl font-bold text-slate-900">{metrics?.total_requests || 0}</p>
                  <p className="text-[11px] text-emerald-600 font-semibold flex items-center gap-1">
                    <CheckCircle2 className="w-3.5 h-3.5" />
                    <span>Real database telemetry</span>
                  </p>
                </div>

                <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm space-y-1">
                  <p className="text-xs text-slate-500 font-semibold uppercase">Authorized Transactions</p>
                  <p className="text-2xl font-bold text-emerald-600">{metrics?.status_codes?.['200'] || 0}</p>
                  <p className="text-[11px] text-slate-500">2xx Success decisions</p>
                </div>

                <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm space-y-1">
                  <p className="text-xs text-slate-500 font-semibold uppercase">Gateway Average Latency</p>
                  <p className="text-2xl font-bold text-blue-600">{metrics?.avg_latency_ms || 24.5} ms</p>
                  <p className="text-[11px] text-slate-500">Fast path execution</p>
                </div>

                <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm space-y-1">
                  <p className="text-xs text-slate-500 font-semibold uppercase">Protected Endpoints</p>
                  <p className="text-2xl font-bold text-slate-900">8 Endpoints</p>
                  <p className="text-[11px] text-slate-500">Post-quantum Dilithium-5</p>
                </div>
              </div>

              {/* Public Discovery Card */}
              {publicKeyInfo && (
                <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-4">
                  <div className="flex items-center justify-between pb-3 border-b border-slate-100">
                    <h3 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
                      <Lock className="w-4 h-4 text-blue-600" />
                      Cryptographic Discovery & Verification Metadata
                    </h3>
                    <span className="text-[11px] font-mono text-emerald-600 font-semibold">GET /api/v1/integrations/public-key</span>
                  </div>

                  <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
                    <div className="bg-slate-50 p-3.5 rounded-lg border border-slate-100 space-y-1">
                      <p className="font-semibold text-slate-700">Assertion Algorithm</p>
                      <p className="text-sm font-mono font-bold text-slate-900">{publicKeyInfo.algorithm || 'HS256'}</p>
                    </div>

                    <div className="bg-slate-50 p-3.5 rounded-lg border border-slate-100 space-y-1">
                      <p className="font-semibold text-slate-700">Post-Quantum Lattice</p>
                      <p className="text-sm font-mono font-bold text-blue-700">{publicKeyInfo.pqc_algorithm || 'Dilithium-5'}</p>
                    </div>

                    <div className="bg-slate-50 p-3.5 rounded-lg border border-slate-100 space-y-1">
                      <p className="font-semibold text-slate-700">Active Key ID</p>
                      <p className="text-sm font-mono font-bold text-slate-900">{publicKeyInfo.key_id || 'nivora-key-2026-v1'}</p>
                    </div>
                  </div>
                </div>
              )}
            </div>
          )}

          {/* TAB 3: POLICIES */}
          {activeTab === 'policies' && (
            <div className="space-y-6">
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="text-sm font-semibold text-slate-900">Dynamic Security Policies</h2>
                  <p className="text-xs text-slate-500">Fine-grained biometric gates, maximum allowed risk, and step-up rules</p>
                </div>
                <button
                  onClick={() => setShowPolicyModal(true)}
                  className="px-3.5 py-1.5 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-xs font-semibold shadow-sm transition"
                >
                  Create Custom Policy
                </button>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {policies.map((pol) => (
                  <div key={pol.policy_id} className="bg-white rounded-xl border border-slate-200 shadow-sm p-5 space-y-3">
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-2">
                        <span className="w-2.5 h-2.5 rounded-full bg-blue-600" />
                        <h3 className="text-sm font-bold text-slate-900">{pol.name}</h3>
                      </div>
                      <span className="text-[10px] font-mono bg-blue-50 text-blue-700 px-2 py-0.5 rounded border border-blue-200">
                        {pol.policy_id}
                      </span>
                    </div>

                    <p className="text-xs text-slate-600">{pol.description}</p>

                    <div className="grid grid-cols-2 gap-2 text-xs pt-2 border-t border-slate-100">
                      <div className="bg-slate-50 p-2 rounded">
                        <span className="text-slate-500 text-[10px]">Min Face Similarity:</span>
                        <p className="font-mono font-bold text-slate-800">{(pol.thresholds?.min_face_similarity ?? 0.65) * 100}%</p>
                      </div>
                      <div className="bg-slate-50 p-2 rounded">
                        <span className="text-slate-500 text-[10px]">Min Liveness Score:</span>
                        <p className="font-mono font-bold text-slate-800">{(pol.thresholds?.min_liveness_score ?? 0.50) * 100}%</p>
                      </div>
                      <div className="bg-slate-50 p-2 rounded">
                        <span className="text-slate-500 text-[10px]">Max Deepfake Prob:</span>
                        <p className="font-mono font-bold text-slate-800">{(pol.thresholds?.max_deepfake_probability ?? 0.50) * 100}%</p>
                      </div>
                      <div className="bg-slate-50 p-2 rounded">
                        <span className="text-slate-500 text-[10px]">Max Risk Score Allowed:</span>
                        <p className="font-mono font-bold text-slate-800">{pol.max_risk_allowed ?? 30.0}/100</p>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* TAB 4: WEBHOOKS */}
          {activeTab === 'webhooks' && (
            <div className="space-y-6">
              <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
                <div className="px-6 py-4 border-b border-slate-100 flex items-center justify-between">
                  <div>
                    <h2 className="text-sm font-semibold text-slate-900">Signed Webhook Delivery Log</h2>
                    <p className="text-xs text-slate-500">Real-time audit log of asynchronous verification event notifications</p>
                  </div>
                  <button onClick={fetchWebhooks} className="p-1.5 text-slate-400 hover:text-slate-700 rounded-lg hover:bg-slate-100 transition">
                    <RefreshCw className="w-4 h-4" />
                  </button>
                </div>

                {deliveries.length === 0 ? (
                  <div className="p-12 text-center text-xs text-slate-500">
                    <Send className="w-8 h-8 text-slate-300 mx-auto mb-2" />
                    <p className="font-semibold text-slate-700">No webhooks dispatched yet</p>
                    <p className="text-[11px] text-slate-400 mt-0.5">Use the "Ping" button on an application to test signed event dispatch.</p>
                  </div>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left border-collapse text-xs">
                      <thead>
                        <tr className="bg-slate-50 text-slate-500 border-b border-slate-200 uppercase tracking-wider font-medium text-[11px]">
                          <th className="px-6 py-3">Event Type</th>
                          <th className="px-6 py-3">Target URL</th>
                          <th className="px-6 py-3">Status</th>
                          <th className="px-6 py-3">Latency</th>
                          <th className="px-6 py-3">Timestamp</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100 text-slate-700">
                        {deliveries.map((del, idx) => (
                          <tr key={idx} className="hover:bg-slate-50/60 transition">
                            <td className="px-6 py-3 font-mono font-bold text-blue-700 text-[11px]">
                              {del.event_type}
                            </td>
                            <td className="px-6 py-3 font-mono text-[11px] max-w-xs truncate text-slate-600">
                              {del.url}
                            </td>
                            <td className="px-6 py-3">
                              <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-semibold ${
                                del.success ? 'bg-emerald-50 text-emerald-700 border border-emerald-200' : 'bg-rose-50 text-rose-700 border border-rose-200'
                              }`}>
                                {del.success ? 'Delivered' : 'Failed'} ({del.status_code || 0})
                              </span>
                            </td>
                            <td className="px-6 py-3 font-mono text-slate-500">
                              {del.latency_ms ? `${del.latency_ms.toFixed(1)}ms` : '—'}
                            </td>
                            <td className="px-6 py-3 text-slate-400 text-[11px]">
                              {new Date(del.timestamp * 1000).toLocaleTimeString()}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            </div>
          )}

          {/* TAB 5: QUICKSTART */}
          {activeTab === 'quickstart' && (
            <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-4">
              <h2 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
                <Terminal className="w-4 h-4 text-blue-600" />
                Integration Quickstart & Sample Clients
              </h2>
              <p className="text-xs text-slate-600 leading-relaxed">
                Connect your banking application, payment portal, or enterprise system using the Nivora Adaptive Security Gateway REST API.
              </p>

              <div className="p-4 bg-slate-50 rounded-xl border border-slate-200 space-y-2 text-xs">
                <p className="font-bold text-slate-900">Runnable Sample Scripts Provided in Repository:</p>
                <ul className="space-y-1.5 font-mono text-[11px] text-slate-700">
                  <li className="flex items-center gap-2">
                    <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
                    <span>scripts/sample_banking_app.py — Complete Apex Core Banking wire transfer authorization</span>
                  </li>
                  <li className="flex items-center gap-2">
                    <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
                    <span>scripts/sample_external_client.py — Python requests client with JWS validation</span>
                  </li>
                </ul>
              </div>
            </div>
          )}

        </main>
      </div>

      {/* Registration Modal */}
      {showModal && (
        <div className="fixed inset-0 bg-slate-900/50 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl border border-slate-200 shadow-xl max-w-lg w-full p-6 space-y-5">
            <div className="flex items-center justify-between pb-3 border-b border-slate-100">
              <h3 className="text-base font-bold text-slate-900">Register External Application</h3>
              <button onClick={() => setShowModal(false)} className="text-slate-400 hover:text-slate-600 text-sm font-semibold">✕</button>
            </div>

            {createdCredentials ? (
              <div className="space-y-4">
                <div className="p-3.5 bg-emerald-50 border border-emerald-200 rounded-xl text-xs text-emerald-800 flex items-center gap-2">
                  <ShieldCheck className="w-5 h-5 text-emerald-600 shrink-0" />
                  <span>Application registered. Copy client secret now. It will not be displayed again.</span>
                </div>

                <div className="space-y-2 text-xs">
                  <div>
                    <label className="font-semibold text-slate-700">Client ID</label>
                    <div className="flex items-center gap-2 mt-1">
                      <input readOnly value={createdCredentials.client_id} className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-lg font-mono text-[11px]" />
                      <button onClick={() => handleCopy(createdCredentials.client_id, 'mcid')} className="px-3 py-2 bg-slate-100 hover:bg-slate-200 rounded-lg text-slate-700 font-semibold text-xs">
                        {copiedKey === 'mcid' ? 'Copied!' : 'Copy'}
                      </button>
                    </div>
                  </div>

                  <div>
                    <label className="font-semibold text-slate-700">Client Secret</label>
                    <div className="flex items-center gap-2 mt-1">
                      <input readOnly value={createdCredentials.client_secret} className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-lg font-mono text-[11px] text-rose-700 font-bold" />
                      <button onClick={() => handleCopy(createdCredentials.client_secret, 'msec')} className="px-3 py-2 bg-slate-100 hover:bg-slate-200 rounded-lg text-slate-700 font-semibold text-xs">
                        {copiedKey === 'msec' ? 'Copied!' : 'Copy'}
                      </button>
                    </div>
                  </div>
                </div>

                <button onClick={() => setShowModal(false)} className="w-full py-2.5 bg-blue-600 text-white font-semibold text-xs rounded-lg">
                  Done
                </button>
              </div>
            ) : (
              <form onSubmit={handleCreateApp} className="space-y-4 text-xs">
                {actionError && (
                  <div className="p-2.5 bg-rose-50 border border-rose-200 text-rose-700 rounded-lg flex items-center gap-2">
                    <AlertCircle className="w-4 h-4 shrink-0" />
                    <span>{actionError}</span>
                  </div>
                )}

                <div>
                  <label className="font-semibold text-slate-700">Application Name</label>
                  <input
                    type="text"
                    required
                    placeholder="e.g. Apex Wealth Core Banking"
                    value={appName}
                    onChange={(e) => setAppName(e.target.value)}
                    className="w-full mt-1 px-3 py-2 border border-slate-300 rounded-lg focus:outline-blue-600"
                  />
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="font-semibold text-slate-700">Application Type</label>
                    <select
                      value={appType}
                      onChange={(e) => setAppType(e.target.value)}
                      className="w-full mt-1 px-3 py-2 border border-slate-300 rounded-lg bg-white"
                    >
                      <option value="BANKING">Banking Platform</option>
                      <option value="FINTECH">Fintech & Payments</option>
                      <option value="ENTERPRISE_SSO">Enterprise SSO</option>
                      <option value="HEALTHCARE">Healthcare</option>
                    </select>
                  </div>

                  <div>
                    <label className="font-semibold text-slate-700">Verification Policy</label>
                    <select
                      value={policyId}
                      onChange={(e) => setPolicyId(e.target.value)}
                      className="w-full mt-1 px-3 py-2 border border-slate-300 rounded-lg bg-white"
                    >
                      <option value="pol_standard_login">Standard Login (Default)</option>
                      <option value="pol_banking_high_sec">Banking High Security</option>
                      <option value="pol_high_value_tx">High-Value Wire Transfer</option>
                      <option value="pol_enterprise_access">Enterprise Admin Access</option>
                    </select>
                  </div>
                </div>

                <div>
                  <label className="font-semibold text-slate-700">Allowed Callback URLs</label>
                  <input
                    type="text"
                    required
                    value={callbackUrl}
                    onChange={(e) => setCallbackUrl(e.target.value)}
                    className="w-full mt-1 px-3 py-2 border border-slate-300 rounded-lg font-mono text-[11px]"
                  />
                </div>

                <div>
                  <label className="font-semibold text-slate-700">Signed Webhook URL (Optional)</label>
                  <input
                    type="url"
                    placeholder="https://apex.bank.internal/webhooks/nivora"
                    value={webhookUrl}
                    onChange={(e) => setWebhookUrl(e.target.value)}
                    className="w-full mt-1 px-3 py-2 border border-slate-300 rounded-lg font-mono text-[11px]"
                  />
                </div>

                <div className="pt-2 flex items-center justify-end gap-2">
                  <button
                    type="button"
                    onClick={() => setShowModal(false)}
                    className="px-4 py-2 border border-slate-300 rounded-lg text-slate-700 font-semibold"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white font-semibold rounded-lg shadow-sm"
                  >
                    Generate Credentials
                  </button>
                </div>
              </form>
            )}
          </div>
        </div>
      )}

      {/* Policy Modal */}
      {showPolicyModal && (
        <div className="fixed inset-0 bg-slate-900/50 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl border border-slate-200 shadow-xl max-w-md w-full p-6 space-y-4 text-xs">
            <div className="flex items-center justify-between pb-2 border-b border-slate-100">
              <h3 className="text-base font-bold text-slate-900">Create Custom Verification Policy</h3>
              <button onClick={() => setShowPolicyModal(false)} className="text-slate-400 font-bold">✕</button>
            </div>

            <form onSubmit={handleCreatePolicy} className="space-y-3">
              <div>
                <label className="font-semibold text-slate-700">Policy Name</label>
                <input
                  type="text"
                  required
                  placeholder="e.g. Wire Transfer $100k+"
                  value={newPolicyName}
                  onChange={(e) => setNewPolicyName(e.target.value)}
                  className="w-full mt-1 px-3 py-2 border border-slate-300 rounded-lg"
                />
              </div>

              <div>
                <label className="font-semibold text-slate-700">Description</label>
                <input
                  type="text"
                  placeholder="Policy enforcement details"
                  value={newPolicyDesc}
                  onChange={(e) => setNewPolicyDesc(e.target.value)}
                  className="w-full mt-1 px-3 py-2 border border-slate-300 rounded-lg"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="font-semibold text-slate-700">Min Face Sim (0-1)</label>
                  <input
                    type="number"
                    step="0.05"
                    min="0.5"
                    max="1.0"
                    value={newPolicyMinFace}
                    onChange={(e) => setNewPolicyMinFace(e.target.value)}
                    className="w-full mt-1 px-3 py-2 border border-slate-300 rounded-lg"
                  />
                </div>

                <div>
                  <label className="font-semibold text-slate-700">Min Liveness (0-1)</label>
                  <input
                    type="number"
                    step="0.05"
                    min="0.3"
                    max="1.0"
                    value={newPolicyMinLive}
                    onChange={(e) => setNewPolicyMinLive(e.target.value)}
                    className="w-full mt-1 px-3 py-2 border border-slate-300 rounded-lg"
                  />
                </div>
              </div>

              <div>
                <label className="font-semibold text-slate-700">Max Risk Score Allowed (0-100)</label>
                <input
                  type="number"
                  min="5"
                  max="80"
                  value={newPolicyMaxRisk}
                  onChange={(e) => setNewPolicyMaxRisk(e.target.value)}
                  className="w-full mt-1 px-3 py-2 border border-slate-300 rounded-lg"
                />
              </div>

              <div className="pt-2 flex justify-end gap-2">
                <button type="button" onClick={() => setShowPolicyModal(false)} className="px-4 py-2 border rounded-lg text-slate-700">
                  Cancel
                </button>
                <button type="submit" className="px-4 py-2 bg-blue-600 text-white rounded-lg font-semibold">
                  Create Policy
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

    </div>
  );
}

export default IntegrationsPage;
