import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Copy,
  Check,
  ExternalLink,
  ChevronRight
} from 'lucide-react';
import { PublicNavbar } from '../components/PublicNavbar';
import { PublicFooter } from '../components/PublicFooter';

export function DocsPage() {
  const [activeTab, setActiveTab] = useState('quickstart');
  const [copiedSnippet, setCopiedSnippet] = useState(null);

  const copyCode = (key, text) => {
    navigator.clipboard.writeText(text);
    setCopiedSnippet(key);
    setTimeout(() => setCopiedSnippet(null), 2000);
  };

  const sections = [
    { id: 'quickstart', label: '1. Platform Quickstart' },
    { id: 'sessions', label: '2. Session Lifecycle (300s)' },
    { id: 'module-api', label: '3. Multi-Modal Verification' },
    { id: 'webhooks', label: '4. Signed Webhooks & PQC' },
    { id: 'error-codes', label: '5. Error Code Reference' },
  ];

  return (
    <div className="min-h-screen bg-slate-50 text-slate-800 font-sans antialiased flex flex-col justify-between selection:bg-blue-600 selection:text-white">
      <PublicNavbar />

      {/* Docs Body Layout */}
      <div className="max-w-7xl mx-auto px-6 py-10 w-full flex-1 grid grid-cols-1 md:grid-cols-12 gap-8">
        {/* Left Sidebar Nav */}
        <aside className="md:col-span-3 space-y-2">
          <div className="p-4 bg-white rounded-xl border border-slate-200 shadow-xs sticky top-24">
            <p className="text-[11px] font-bold uppercase tracking-wider text-slate-400 mb-3 px-2">
              API Documentation
            </p>
            <nav className="space-y-1">
              {sections.map((sec) => (
                <button
                  type="button"
                  key={sec.id}
                  onClick={() => setActiveTab(sec.id)}
                  className={`w-full text-left px-3 py-2 rounded-lg text-xs font-semibold transition flex items-center justify-between ${
                    activeTab === sec.id
                      ? 'bg-blue-50 text-blue-700 border border-blue-100'
                      : 'text-slate-600 hover:bg-slate-50 hover:text-slate-900 border border-transparent'
                  }`}
                >
                  <span>{sec.label}</span>
                  {activeTab === sec.id && <ChevronRight className="w-3.5 h-3.5 text-blue-600" />}
                </button>
              ))}
            </nav>

            <div className="mt-6 pt-6 border-t border-slate-100 px-2 space-y-2.5">
              <p className="text-[11px] font-semibold text-slate-900">Developer Resources</p>
              <Link to="/integrations" className="text-xs text-blue-600 hover:underline flex items-center gap-1">
                <span>Manage API Keys</span>
                <ExternalLink className="w-3 h-3" />
              </Link>
              <Link to="/talk-to-architect" className="text-xs text-slate-600 hover:text-blue-600 hover:underline block">
                Talk to an Architect
              </Link>
              <p className="text-[11px] text-slate-400">Spec Version: OpenAPI 3.1.0</p>
            </div>
          </div>
        </aside>

        {/* Right Main Content */}
        <main className="md:col-span-9 space-y-8">
          {activeTab === 'quickstart' && (
            <div className="bg-white rounded-2xl border border-slate-200 p-8 shadow-xs space-y-6">
              <div className="border-b border-slate-100 pb-4">
                <span className="text-[10px] font-bold uppercase tracking-wider bg-blue-50 text-blue-600 px-2.5 py-1 rounded-full border border-blue-100">
                  Quickstart Guide
                </span>
                <h1 className="text-2xl font-extrabold text-slate-900 mt-2">Integrating NIVORA Enterprise Multi-Modal Auth</h1>
                <p className="text-xs text-slate-500 mt-1">
                  Connect third-party enterprise web applications to NIVORA's 5-module biometric authentication pipeline.
                </p>
              </div>

              <div className="space-y-4">
                <h2 className="text-sm font-bold text-slate-900">Architecture Overview</h2>
                <div className="p-4 bg-slate-50 rounded-xl border border-slate-200 text-xs font-mono text-slate-700 leading-relaxed">
                  [External Application] <br />
                  &nbsp;&nbsp;↓ POST /api/v1/integration/auth/request (Client Credentials)<br />
                  [NIVORA Authentication Server]<br />
                  &nbsp;&nbsp;↓ Issues unique Request ID &amp; Redirects User to /auth<br />
                  [Five Autonomous Verification Modules (Face, Liveness, Voice, Deepfake, Fusion)]<br />
                  &nbsp;&nbsp;↓ Server-Authoritative Decision (ALLOW / DENY / STEP-UP)<br />
                  [External Application Webhook / Callback] (Signed with Dilithium-5 / HMAC-SHA256)
                </div>
              </div>

              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <h2 className="text-sm font-bold text-slate-900">Step 1: Initiate Verification Session</h2>
                  <button
                    type="button"
                    onClick={() => copyCode('curl1', `curl -X POST https://api.nivora.sec/api/v1/integration/auth/request \\
  -H "X-Nivora-Client-Id: your_client_id" \\
  -H "X-Nivora-Client-Secret: your_client_secret" \\
  -H "Content-Type: application/json" \\
  -d '{"user_id": "usr_99182", "callback_url": "https://yourapp.com/auth/callback"}'`)}
                    className="text-xs text-blue-600 hover:text-blue-700 flex items-center gap-1 font-semibold"
                  >
                    {copiedSnippet === 'curl1' ? <Check className="w-3.5 h-3.5 text-emerald-600" /> : <Copy className="w-3.5 h-3.5" />}
                    <span>{copiedSnippet === 'curl1' ? 'Copied' : 'Copy cURL'}</span>
                  </button>
                </div>

                <div className="bg-slate-900 text-slate-100 p-4 rounded-xl text-xs font-mono overflow-x-auto">
                  <pre>{`curl -X POST https://api.nivora.sec/api/v1/integration/auth/request \\
  -H "X-Nivora-Client-Id: your_client_id" \\
  -H "X-Nivora-Client-Secret: your_client_secret" \\
  -H "Content-Type: application/json" \\
  -d '{"user_id": "usr_99182", "callback_url": "https://yourapp.com/auth/callback"}'`}</pre>
                </div>
              </div>
            </div>
          )}

          {activeTab === 'sessions' && (
            <div className="bg-white rounded-2xl border border-slate-200 p-8 shadow-xs space-y-6">
              <div className="border-b border-slate-100 pb-4">
                <span className="text-[10px] font-bold uppercase tracking-wider bg-emerald-50 text-emerald-700 px-2.5 py-1 rounded-full border border-emerald-100">
                  Security Protection
                </span>
                <h1 className="text-2xl font-extrabold text-slate-900 mt-2">Server-Authoritative Session Lifecycle</h1>
                <p className="text-xs text-slate-500 mt-1">
                  How NIVORA eliminates replay attacks, token hoarding, and presentation reuse using synchronized 300s TTL session bounds.
                </p>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                <div className="p-4 bg-slate-50 rounded-xl border border-slate-100 space-y-2">
                  <p className="text-xs font-bold text-slate-900">1. Server Genesis</p>
                  <p className="text-xs text-slate-500">
                    Client requests session start. Server computes cryptographic timestamp <code className="text-blue-600 font-mono">expires_at = now + 300s</code> and stores non-reusable state.
                  </p>
                </div>
                <div className="p-4 bg-slate-50 rounded-xl border border-slate-100 space-y-2">
                  <p className="text-xs font-bold text-slate-900">2. Real-Time Sync</p>
                  <p className="text-xs text-slate-500">
                    Frontend countdown displays <code className="text-blue-600 font-mono">MM:SS</code> driven by true server delta. Page refreshes do not grant bonus time.
                  </p>
                </div>
                <div className="p-4 bg-slate-50 rounded-xl border border-slate-100 space-y-2">
                  <p className="text-xs font-bold text-slate-900">3. Invalidation</p>
                  <p className="text-xs text-slate-500">
                    At T=0 or upon decision consumption, session state transitions to <code className="text-rose-600 font-mono">EXPIRED</code> / <code className="text-emerald-600 font-mono">CONSUMED</code>.
                  </p>
                </div>
              </div>
            </div>
          )}

          {activeTab === 'module-api' && (
            <div className="bg-white rounded-2xl border border-slate-200 p-8 shadow-xs space-y-6">
              <div className="border-b border-slate-100 pb-4">
                <span className="text-[10px] font-bold uppercase tracking-wider bg-blue-50 text-blue-600 px-2.5 py-1 rounded-full border border-blue-100">
                  Verification Endpoints
                </span>
                <h1 className="text-2xl font-extrabold text-slate-900 mt-2">Core Verification Endpoints</h1>
                <p className="text-xs text-slate-500 mt-1">Direct REST endpoints for all 5 security modules.</p>
              </div>

              <div className="space-y-4 text-xs">
                <div className="p-4 bg-slate-50 rounded-xl border border-slate-200 flex items-start gap-3">
                  <span className="px-2 py-0.5 rounded font-mono font-bold bg-blue-600 text-white">POST</span>
                  <div className="space-y-1">
                    <p className="font-mono font-bold text-slate-900">/api/v1/face/verify</p>
                    <p className="text-slate-500">Verifies probe frame against enrolled AEAD encrypted InceptionResnetV1 template.</p>
                  </div>
                </div>

                <div className="p-4 bg-slate-50 rounded-xl border border-slate-200 flex items-start gap-3">
                  <span className="px-2 py-0.5 rounded font-mono font-bold bg-blue-600 text-white">POST</span>
                  <div className="space-y-1">
                    <p className="font-mono font-bold text-slate-900">/api/v1/liveness/check</p>
                    <p className="text-slate-500">Evaluates passive texture FFT/LBP and verifies active kinematic challenge (e.g. TURN_LEFT).</p>
                  </div>
                </div>

                <div className="p-4 bg-slate-50 rounded-xl border border-slate-200 flex items-start gap-3">
                  <span className="px-2 py-0.5 rounded font-mono font-bold bg-blue-600 text-white">POST</span>
                  <div className="space-y-1">
                    <p className="font-mono font-bold text-slate-900">/api/v1/voice/verify</p>
                    <p className="text-slate-500">ECAPA-TDNN 192-d speaker cosine similarity matching and anti-spoofing spectral checks.</p>
                  </div>
                </div>

                <div className="p-4 bg-slate-50 rounded-xl border border-slate-200 flex items-start gap-3">
                  <span className="px-2 py-0.5 rounded font-mono font-bold bg-blue-600 text-white">POST</span>
                  <div className="space-y-1">
                    <p className="font-mono font-bold text-slate-900">/api/v1/deepfake/video</p>
                    <p className="text-slate-500">DeepQShield ResNeXt50 neural artifact analysis across sampled probe frames.</p>
                  </div>
                </div>

                <div className="p-4 bg-slate-50 rounded-xl border border-slate-200 flex items-start gap-3">
                  <span className="px-2 py-0.5 rounded font-mono font-bold bg-emerald-600 text-white">POST</span>
                  <div className="space-y-1">
                    <p className="font-mono font-bold text-slate-900">/api/v1/authenticate/multimodal</p>
                    <p className="text-slate-500">Unified Module 5 orchestrator. Consumes all evidence and produces server-authoritative ALLOW/DENY.</p>
                  </div>
                </div>
              </div>
            </div>
          )}

          {activeTab === 'webhooks' && (
            <div className="bg-white rounded-2xl border border-slate-200 p-8 shadow-xs space-y-6">
              <div className="border-b border-slate-100 pb-4">
                <span className="text-[10px] font-bold uppercase tracking-wider bg-indigo-50 text-indigo-600 px-2.5 py-1 rounded-full border border-indigo-100">
                  Webhooks &amp; PQC
                </span>
                <h1 className="text-2xl font-extrabold text-slate-900 mt-2">Cryptographic Webhook Signatures</h1>
                <p className="text-xs text-slate-500 mt-1">
                  How external applications verify that decision assertions originate from NIVORA without tampering.
                </p>
              </div>

              <div className="space-y-3">
                <p className="text-xs text-slate-600 leading-relaxed">
                  Every webhook payload dispatched to your registered <code className="bg-slate-100 px-1 py-0.5 rounded text-slate-800 font-mono">webhook_url</code> includes the header:
                </p>
                <div className="bg-slate-900 text-slate-100 p-4 rounded-xl text-xs font-mono">
                  <p>X-Nivora-Signature: sha256_hmac_hex_digest</p>
                  <p>X-Nivora-Timestamp: 1732881200</p>
                  <p>X-Nivora-PQC-Algorithm: Dilithium-5</p>
                </div>
                <p className="text-xs text-slate-500">
                  Compute HMAC-SHA256 of the raw request body with your <code className="font-mono text-slate-800">client_secret</code> and ensure difference between current timestamp and <code className="font-mono text-slate-800">X-Nivora-Timestamp</code> is within 300 seconds.
                </p>
              </div>
            </div>
          )}

          {activeTab === 'error-codes' && (
            <div className="bg-white rounded-2xl border border-slate-200 p-8 shadow-xs space-y-6">
              <div className="border-b border-slate-100 pb-4">
                <span className="text-[10px] font-bold uppercase tracking-wider bg-rose-50 text-rose-600 px-2.5 py-1 rounded-full border border-rose-100">
                  Error Code Reference
                </span>
                <h1 className="text-2xl font-extrabold text-slate-900 mt-2">Standardized Error Codes</h1>
                <p className="text-xs text-slate-500 mt-1">Consistent error identifiers returned across all REST endpoints.</p>
              </div>

              <div className="divide-y divide-slate-100 text-xs">
                <div className="py-3 flex items-center justify-between gap-4">
                  <span className="font-mono font-bold text-rose-700">SESSION_EXPIRED</span>
                  <span className="text-slate-500 text-right">The 300-second authentication session has elapsed.</span>
                </div>
                <div className="py-3 flex items-center justify-between gap-4">
                  <span className="font-mono font-bold text-rose-700">SESSION_ALREADY_CONSUMED</span>
                  <span className="text-slate-500 text-right">Replay attempt blocked. A decision was already recorded.</span>
                </div>
                <div className="py-3 flex items-center justify-between gap-4">
                  <span className="font-mono font-bold text-amber-700">INSUFFICIENT_ENROLLMENT_FRAMES</span>
                  <span className="text-slate-500 text-right">Enrollment requires at least 3 live multi-frame samples.</span>
                </div>
                <div className="py-3 flex items-center justify-between gap-4">
                  <span className="font-mono font-bold text-rose-700">ENROLLMENT_LIVENESS_FAILED_SPOOF</span>
                  <span className="text-slate-500 text-right">Presentation attack detected during face enrollment.</span>
                </div>
                <div className="py-3 flex items-center justify-between gap-4">
                  <span className="font-mono font-bold text-amber-700">ENROLLMENT_LIVENESS_INSUFFICIENT_EVIDENCE</span>
                  <span className="text-slate-500 text-right">Active challenge incomplete. Retry with natural movement.</span>
                </div>
                <div className="py-3 flex items-center justify-between gap-4">
                  <span className="font-mono font-bold text-slate-700">USER_NOT_ENROLLED</span>
                  <span className="text-slate-500 text-right">No AEAD encrypted biometric template exists for specified user ID.</span>
                </div>
              </div>
            </div>
          )}
        </main>
      </div>

      <PublicFooter />
    </div>
  );
}

export default DocsPage;
