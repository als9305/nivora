import React, { useEffect, useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import {
  ShieldAlert,
  ArrowRight,
  Lock,
  Layers,
  Activity,
  CheckCircle2,
  Mic,
  Camera,
  Clock,
  ChevronRight,
  Check,
  Copy,
  Building2,
  ShieldCheck,
  FileCheck2,
  Server
} from 'lucide-react';
import { PublicNavbar } from '../components/PublicNavbar';
import { PublicFooter } from '../components/PublicFooter';

export function LandingPage() {
  const location = useLocation();
  const [activeCodeLang, setActiveCodeLang] = useState('curl');
  const [copiedCode, setCopiedCode] = useState(false);

  useEffect(() => {
    if (location.hash) {
      const target = document.querySelector(location.hash);
      if (target) {
        target.scrollIntoView({ behavior: 'smooth', block: 'start' });
      }
    }
  }, [location.hash]);

  const pythonSnippet = `import requests

# Nivora Enterprise Verification Client
response = requests.post(
    "https://api.nivora.sec/api/v1/integration/auth/request",
    headers={
        "X-Nivora-Client-Id": "client_apex_9921",
        "X-Nivora-Client-Secret": "sec_prod_ae9281...",
        "Content-Type": "application/json"
    },
    json={
        "user_id": "usr_executive_001",
        "callback_url": "https://enterprise.portal/auth/callback"
    }
)
auth_session = response.json()
print("Verification URL:", auth_session["verification_url"])`;

  const curlSnippet = `curl -X POST https://api.nivora.sec/api/v1/integration/auth/request \\
  -H "X-Nivora-Client-Id: client_apex_9921" \\
  -H "X-Nivora-Client-Secret: sec_prod_ae9281..." \\
  -H "Content-Type: application/json" \\
  -d '{
    "user_id": "usr_executive_001",
    "callback_url": "https://enterprise.portal/auth/callback"
  }'`;

  const handleCopyCode = () => {
    navigator.clipboard.writeText(activeCodeLang === 'curl' ? curlSnippet : pythonSnippet);
    setCopiedCode(true);
    setTimeout(() => setCopiedCode(false), 2000);
  };

  return (
    <div className="min-h-screen bg-slate-50 text-slate-800 font-sans antialiased selection:bg-blue-600 selection:text-white flex flex-col justify-between">
      <PublicNavbar />

      {/* Hero Section */}
      <section className="max-w-7xl mx-auto px-6 pt-14 sm:pt-16 pb-14 w-full">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-12 items-center">
          <div className="lg:col-span-7 space-y-6">
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-blue-50 border border-blue-200 text-blue-700 text-xs font-semibold">
              <span className="w-2 h-2 rounded-full bg-blue-600 animate-pulse" />
              <span>Enterprise Multimodal Identity Security</span>
            </div>

            <h1 className="text-4xl sm:text-5xl font-extrabold tracking-tight text-slate-900 leading-[1.12]">
              Identity You Can Trust. <br className="hidden sm:inline" />
              <span className="text-blue-600">Security You Can Prove.</span>
            </h1>

            <p className="text-base text-slate-600 leading-relaxed max-w-xl">
              Multimodal biometric authentication, deepfake detection, and adaptive policy enforcement engineered to protect high-assurance enterprise workflows against impersonation and synthetic media attacks.
            </p>

            {/* Primary & Secondary Hero CTAs */}
            <div className="flex flex-wrap items-center gap-3 pt-2">
              <Link
                to="/request-demo"
                className="px-6 py-3.5 bg-blue-600 hover:bg-blue-700 text-white rounded-xl text-xs font-bold shadow-md shadow-blue-500/20 transition flex items-center gap-2"
              >
                <span>Request a Demo</span>
                <ArrowRight className="w-4 h-4" />
              </Link>

              <Link
                to="/talk-to-architect"
                className="px-6 py-3.5 bg-white hover:bg-slate-50 border border-slate-200 text-slate-700 rounded-xl text-xs font-semibold shadow-xs transition flex items-center gap-2"
              >
                <span>Talk to an Architect</span>
              </Link>
            </div>

            <div className="flex flex-wrap items-center gap-6 pt-4 text-xs text-slate-500 border-t border-slate-200/80">
              <div className="flex items-center gap-1.5">
                <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                <span>Zero Plaintext Embeddings</span>
              </div>
              <div className="flex items-center gap-1.5">
                <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                <span>PQC Dilithium-5 Signed</span>
              </div>
              <div className="flex items-center gap-1.5">
                <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                <span>300s Session Replay Immunity</span>
              </div>
            </div>
          </div>

          {/* Right Hero Graphic Card */}
          <div className="lg:col-span-5">
            <div className="bg-white rounded-2xl border border-slate-200 shadow-lg p-6 space-y-4 relative overflow-hidden">
              <div className="flex items-center justify-between pb-3 border-b border-slate-100">
                <div className="flex items-center gap-2">
                  <div className="w-2.5 h-2.5 rounded-full bg-emerald-500 animate-pulse" />
                  <span className="text-xs font-semibold text-slate-900">Verification Pipeline</span>
                </div>
                <span className="text-[11px] font-mono text-slate-500">5 Modules</span>
              </div>

              {/* Module Stepper Visualization */}
              <div className="space-y-2.5 text-xs">
                <div className="p-3 bg-slate-50 rounded-lg border border-slate-100 flex items-center justify-between">
                  <div className="flex items-center gap-2.5">
                    <Camera className="w-4 h-4 text-blue-600" />
                    <div>
                      <p className="font-semibold text-slate-900">01. Face Identity</p>
                      <p className="text-[11px] text-slate-500">InceptionResnetV1 (512-d)</p>
                    </div>
                  </div>
                  <span className="px-2 py-0.5 rounded text-[10px] font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
                    Active
                  </span>
                </div>

                <div className="p-3 bg-slate-50 rounded-lg border border-slate-100 flex items-center justify-between">
                  <div className="flex items-center gap-2.5">
                    <Activity className="w-4 h-4 text-blue-600" />
                    <div>
                      <p className="font-semibold text-slate-900">02. Face Liveness</p>
                      <p className="text-[11px] text-slate-500">Passive FFT + Active Kinematics</p>
                    </div>
                  </div>
                  <span className="px-2 py-0.5 rounded text-[10px] font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
                    Active
                  </span>
                </div>

                <div className="p-3 bg-slate-50 rounded-lg border border-slate-100 flex items-center justify-between">
                  <div className="flex items-center gap-2.5">
                    <Mic className="w-4 h-4 text-blue-600" />
                    <div>
                      <p className="font-semibold text-slate-900">03. Voice Identity &amp; PAD</p>
                      <p className="text-[11px] text-slate-500">ECAPA-TDNN 192-d Speaker</p>
                    </div>
                  </div>
                  <span className="px-2 py-0.5 rounded text-[10px] font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
                    Active
                  </span>
                </div>

                <div className="p-3 bg-slate-50 rounded-lg border border-slate-100 flex items-center justify-between">
                  <div className="flex items-center gap-2.5">
                    <ShieldAlert className="w-4 h-4 text-blue-600" />
                    <div>
                      <p className="font-semibold text-slate-900">04. Deepfake Detection</p>
                      <p className="text-[11px] text-slate-500">DeepQShield ResNeXt50 Neural</p>
                    </div>
                  </div>
                  <span className="px-2 py-0.5 rounded text-[10px] font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
                    Active
                  </span>
                </div>

                <div className="p-3 bg-blue-50 rounded-lg border border-blue-200 flex items-center justify-between">
                  <div className="flex items-center gap-2.5">
                    <Lock className="w-4 h-4 text-blue-700" />
                    <div>
                      <p className="font-bold text-blue-900">05. Adaptive Security Gateway</p>
                      <p className="text-[11px] text-blue-700">Dynamic Policy, Risk Scoring &amp; Signed PQC Assertion</p>
                    </div>
                  </div>
                  <span className="px-2.5 py-0.5 rounded text-[11px] font-bold bg-blue-600 text-white shadow-xs shrink-0">
                    Policy Engine
                  </span>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Product / Modules Grid Section */}
      <section id="product" className="max-w-7xl mx-auto px-6 py-12 w-full scroll-mt-20">
        <div className="text-center max-w-2xl mx-auto mb-10 space-y-2">
          <span className="text-[10px] font-bold uppercase tracking-wider bg-blue-50 text-blue-600 px-2.5 py-1 rounded-full border border-blue-100">
            Product Architecture
          </span>
          <h2 className="text-2xl font-bold text-slate-900">Five Independent Security Modules</h2>
          <p className="text-xs text-slate-500">
            Every authentication request passes through five empirical verification controls before enterprise access is authorized.
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 lg:grid-cols-5 gap-4">
          <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm space-y-3">
            <div className="w-8 h-8 rounded-lg bg-blue-50 text-blue-600 flex items-center justify-center font-bold text-xs">
              01
            </div>
            <h3 className="text-sm font-semibold text-slate-900">Face Identity</h3>
            <p className="text-xs text-slate-500 leading-relaxed">
              512-dimensional InceptionResnetV1 embedding cosine matching against AES-256-GCM AEAD encrypted templates.
            </p>
          </div>

          <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm space-y-3">
            <div className="w-8 h-8 rounded-lg bg-blue-50 text-blue-600 flex items-center justify-center font-bold text-xs">
              02
            </div>
            <h3 className="text-sm font-semibold text-slate-900">Face Liveness</h3>
            <p className="text-xs text-slate-500 leading-relaxed">
              Multi-domain passive skin texture FFT moiré and LBP analysis combined with active kinematic head rotation challenges.
            </p>
          </div>

          <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm space-y-3">
            <div className="w-8 h-8 rounded-lg bg-blue-50 text-blue-600 flex items-center justify-center font-bold text-xs">
              03
            </div>
            <h3 className="text-sm font-semibold text-slate-900">Voice Identity</h3>
            <p className="text-xs text-slate-500 leading-relaxed">
              Pretrained ECAPA-TDNN 192-d speaker embeddings and acoustic Presentation Attack Detection against voice cloning.
            </p>
          </div>

          <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm space-y-3">
            <div className="w-8 h-8 rounded-lg bg-blue-50 text-blue-600 flex items-center justify-center font-bold text-xs">
              04
            </div>
            <h3 className="text-sm font-semibold text-slate-900">Deepfake Detection</h3>
            <p className="text-xs text-slate-500 leading-relaxed">
              DeepQShield ResNeXt50 neural architecture with lattice-based feature enhancement and Dilithium-5 cryptographic signatures.
            </p>
          </div>

          <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm space-y-3">
            <div className="w-8 h-8 rounded-lg bg-blue-50 text-blue-600 flex items-center justify-center font-bold text-xs">
              05
            </div>
            <h3 className="text-sm font-semibold text-slate-900">Adaptive Security Gateway</h3>
            <p className="text-xs text-slate-500 leading-relaxed">
              Dynamic policy enforcement, context-aware risk engine, issuing signed cryptographic verification assertions and webhooks.
            </p>
          </div>
        </div>
      </section>

      {/* Enterprise Solutions & API Integration Section */}
      <section id="solutions" className="max-w-7xl mx-auto px-6 py-12 w-full border-t border-slate-200 space-y-12 scroll-mt-20">
        <div className="flex flex-col md:flex-row md:items-end justify-between gap-4">
          <div className="space-y-2 max-w-2xl">
            <span className="text-[10px] font-bold uppercase tracking-wider bg-blue-50 text-blue-600 px-2.5 py-1 rounded-full border border-blue-100">
              Enterprise Solutions
            </span>
            <h2 className="text-2xl font-bold text-slate-900">Built for High-Consequence Identity Workflows</h2>
            <p className="text-xs text-slate-600 leading-relaxed">
              Deploy adaptive multimodal verification across workforce authentication, privileged approvals, and customer onboarding without disrupting legitimate users.
            </p>
          </div>
          <Link
            to="/talk-to-architect"
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-blue-600 hover:text-blue-700 shrink-0"
          >
            <span>Talk to an Architect</span>
            <ChevronRight className="w-4 h-4" />
          </Link>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
          <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm space-y-2.5">
            <Building2 className="w-5 h-5 text-blue-600" />
            <h3 className="text-sm font-bold text-slate-900">Workforce IAM &amp; Step-Up</h3>
            <p className="text-xs text-slate-600 leading-relaxed">
              Protect privileged admin consoles, helpdesk resets, and executive actions against social engineering and credential compromise.
            </p>
          </div>

          <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm space-y-2.5">
            <ShieldCheck className="w-5 h-5 text-blue-600" />
            <h3 className="text-sm font-bold text-slate-900">Transaction-Bound Auth</h3>
            <p className="text-xs text-slate-600 leading-relaxed">
              Cryptographically bind live biometric proof and signed assertions to sensitive wire transfers and treasury authorizations.
            </p>
          </div>

          <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm space-y-2.5">
            <FileCheck2 className="w-5 h-5 text-blue-600" />
            <h3 className="text-sm font-bold text-slate-900">Identity &amp; Document KYC</h3>
            <p className="text-xs text-slate-600 leading-relaxed">
              Pair document verification with passive + kinematic liveness checks to stop synthetic identity onboarding.
            </p>
          </div>

          <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm space-y-2.5">
            <ShieldAlert className="w-5 h-5 text-blue-600" />
            <h3 className="text-sm font-bold text-slate-900">Deepfake &amp; Voice Clone Defense</h3>
            <p className="text-xs text-slate-600 leading-relaxed">
              Screen real-time video and audio sessions using DeepQShield ResNeXt50 and ECAPA-TDNN presentation attack detection.
            </p>
          </div>
        </div>

        {/* Interactive Integration Snippet */}
        <div id="integration" className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-center pt-2">
          <div className="lg:col-span-5 space-y-4">
            <span className="text-[10px] font-bold uppercase tracking-wider bg-blue-50 text-blue-600 px-2.5 py-1 rounded-full border border-blue-100">
              Module 5 Integration
            </span>
            <h3 className="text-2xl font-bold text-slate-900">Connect NIVORA to Any Tech Stack</h3>
            <p className="text-xs text-slate-600 leading-relaxed">
              Initiate authentication sessions from external applications and receive server-authoritative ALLOW/DENY decisions via cryptographically signed webhooks.
            </p>
            <div className="pt-2">
              <Link
                to="/docs"
                className="inline-flex items-center gap-1.5 text-xs font-semibold text-blue-600 hover:text-blue-700"
              >
                <span>Read Full API Specification</span>
                <ChevronRight className="w-4 h-4" />
              </Link>
            </div>
          </div>

          <div className="lg:col-span-7 bg-slate-900 rounded-2xl p-6 text-slate-100 shadow-md">
            <div className="flex items-center justify-between pb-3 border-b border-slate-800">
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => setActiveCodeLang('curl')}
                  className={`px-2.5 py-1 rounded text-[11px] font-mono font-bold transition ${
                    activeCodeLang === 'curl' ? 'bg-blue-600 text-white' : 'text-slate-400 hover:text-white'
                  }`}
                >
                  cURL
                </button>
                <button
                  type="button"
                  onClick={() => setActiveCodeLang('python')}
                  className={`px-2.5 py-1 rounded text-[11px] font-mono font-bold transition ${
                    activeCodeLang === 'python' ? 'bg-blue-600 text-white' : 'text-slate-400 hover:text-white'
                  }`}
                >
                  Python
                </button>
              </div>

              <button
                type="button"
                onClick={handleCopyCode}
                className="text-xs text-slate-400 hover:text-white flex items-center gap-1 transition"
              >
                {copiedCode ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5" />}
                <span>{copiedCode ? 'Copied' : 'Copy'}</span>
              </button>
            </div>

            <div className="pt-4 overflow-x-auto text-xs font-mono text-slate-300">
              <pre>{activeCodeLang === 'curl' ? curlSnippet : pythonSnippet}</pre>
            </div>
          </div>
        </div>
      </section>

      {/* Technology & Security Section */}
      <section id="security" className="max-w-7xl mx-auto px-6 py-12 w-full border-t border-slate-200 scroll-mt-20">
        <div className="mb-8 space-y-2 max-w-2xl">
          <span className="text-[10px] font-bold uppercase tracking-wider bg-emerald-50 text-emerald-700 px-2.5 py-1 rounded-full border border-emerald-200">
            Cryptographic Security
          </span>
          <h2 className="text-2xl font-bold text-slate-900">Zero-Trust Biometric &amp; Session Architecture</h2>
        </div>

        <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-8 grid grid-cols-1 md:grid-cols-3 gap-8">
          <div className="space-y-2">
            <div className="w-9 h-9 rounded-lg bg-blue-50 text-blue-600 flex items-center justify-center">
              <Lock className="w-5 h-5" />
            </div>
            <h3 className="text-base font-bold text-slate-900">AEAD Template Protection</h3>
            <p className="text-xs text-slate-600 leading-relaxed">
              Zero plaintext biometrics stored on disk or database. Templates are encrypted with 256-bit AES-GCM and decrypted transiently in RAM for scoring.
            </p>
          </div>

          <div className="space-y-2">
            <div className="w-9 h-9 rounded-lg bg-emerald-50 text-emerald-600 flex items-center justify-center">
              <Clock className="w-5 h-5" />
            </div>
            <h3 className="text-base font-bold text-slate-900">300s Session Security</h3>
            <p className="text-xs text-slate-600 leading-relaxed">
              Server-enforced 5-minute countdown timer. Expired or already-consumed attempts are permanently rejected, stopping replay and presentation attacks.
            </p>
          </div>

          <div className="space-y-2">
            <div className="w-9 h-9 rounded-lg bg-indigo-50 dark:bg-indigo-500/15 text-indigo-600 dark:text-indigo-300 flex items-center justify-center">
              <Layers className="w-5 h-5" />
            </div>
            <h3 className="text-base font-bold text-slate-900">System Integration Layer</h3>
            <p className="text-xs text-slate-600 leading-relaxed">
              Standardized OAuth 2.0 Client Credentials and API keys allow third-party portals to initiate authentication and receive signed assertions.
            </p>
          </div>
        </div>
      </section>

      {/* Company & Enterprise Posture Section */}
      <section id="company" className="max-w-7xl mx-auto px-6 py-12 w-full border-t border-slate-200 scroll-mt-20">
        <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-8 grid grid-cols-1 lg:grid-cols-12 gap-8 items-center">
          <div className="lg:col-span-7 space-y-3">
            <span className="text-[10px] font-bold uppercase tracking-wider bg-blue-50 text-blue-600 px-2.5 py-1 rounded-full border border-blue-100">
              Company &amp; Deployment
            </span>
            <h2 className="text-2xl font-bold text-slate-900">Engineered for Verifiable Enterprise Assurance</h2>
            <p className="text-xs text-slate-600 leading-relaxed">
              NIVORA delivers deterministic biometric policy governance, BIPA and GDPR consent lifecycle controls, and auditable verification telemetry for security-critical organizations.
            </p>
            <div className="pt-2 flex flex-wrap gap-3">
              <Link
                to="/talk-to-architect"
                className="inline-flex items-center gap-1.5 text-xs font-semibold text-blue-600 hover:text-blue-700"
              >
                <span>Talk to an Architect</span>
                <ChevronRight className="w-4 h-4" />
              </Link>
            </div>
          </div>

          <div className="lg:col-span-5 grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
            <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-1">
              <Server className="w-4 h-4 text-blue-600 mb-1" />
              <p className="font-bold text-slate-900">Flexible Deployment</p>
              <p className="text-[11px] text-slate-600">Cloud, VPC-isolated, or containerized self-hosted architectures.</p>
            </div>
            <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-1">
              <ShieldCheck className="w-4 h-4 text-emerald-600 mb-1" />
              <p className="font-bold text-slate-900">Privacy Governance</p>
              <p className="text-[11px] text-slate-600">Explicit biometric consent tracking and template purge controls.</p>
            </div>
          </div>
        </div>
      </section>

      {/* Enterprise Conversion Section */}
      <section className="max-w-7xl mx-auto px-6 py-12 w-full">
        <div className="bg-blue-600 rounded-2xl p-8 sm:p-12 text-white flex flex-col lg:flex-row items-center justify-between gap-6 shadow-lg shadow-blue-500/20">
          <div className="space-y-2 text-center lg:text-left">
            <h2 className="text-2xl font-bold">Ready to Secure Your Enterprise Identity?</h2>
            <p className="text-xs text-blue-100 max-w-xl">
              Evaluate the 5-module defense pipeline with an enterprise walkthrough or begin workspace onboarding with full authentication controls.
            </p>
          </div>

          <div className="flex flex-wrap items-center justify-center gap-3 shrink-0">
            <Link
              to="/start-trial"
              className="px-6 py-3 bg-white text-blue-600 dark:text-blue-400 hover:bg-blue-50 dark:hover:bg-slate-800 rounded-xl text-xs font-bold transition shadow-sm"
            >
              Start Free Trial
            </Link>
            <Link
              to="/request-demo"
              className="px-6 py-3 bg-blue-700 hover:bg-blue-800 text-white border border-blue-500 rounded-xl text-xs font-semibold transition flex items-center gap-1.5"
            >
              <span>Request a Demo</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          </div>
        </div>
      </section>

      <PublicFooter />
    </div>
  );
}

export default LandingPage;
