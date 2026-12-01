import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import {
  ArrowRight,
  CheckCircle2,
  AlertCircle,
  AlertTriangle,
  Loader2,
  ShieldCheck,
  Lock,
  Layers,
  Copy,
  Check,
  RotateCcw
} from 'lucide-react';
import { requestDemoApi } from '../services/api';
import { PublicNavbar } from '../components/PublicNavbar';
import { PublicFooter } from '../components/PublicFooter';

const COMPANY_SIZES = [
  '1 - 50 employees',
  '51 - 250 employees',
  '251 - 1,000 employees',
  '1,001 - 5,000 employees',
  '5,000+ employees',
];

const AREAS_OF_INTEREST = [
  'Full 5-Module Enterprise Platform',
  'Workforce IAM & Step-Up Authentication',
  'Deepfake & Synthetic Media Defense',
  'Face Identity & Active Liveness',
  'Voice Biometrics & Anti-Spoofing',
  'Module 5 Policy Gateway & Webhooks',
];

const INITIAL_FORM = {
  fullName: '',
  businessEmail: '',
  company: '',
  jobTitle: '',
  companySize: '251 - 1,000 employees',
  areaOfInterest: 'Full 5-Module Enterprise Platform',
  requirements: '',
};

export function RequestDemoPage() {
  const [formData, setFormData] = useState(INITIAL_FORM);
  const [fieldErrors, setFieldErrors] = useState({});
  const [loading, setLoading] = useState(false);
  const [submitMode, setSubmitMode] = useState(null); // 'backend_logged' | 'frontend_only' | null
  const [error, setError] = useState(null);
  const [copiedSummary, setCopiedSummary] = useState(false);

  const validate = () => {
    const errors = {};
    if (!formData.fullName.trim()) {
      errors.fullName = 'Full name is required.';
    }
    const email = formData.businessEmail.trim();
    if (!email) {
      errors.businessEmail = 'Business email is required.';
    } else if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
      errors.businessEmail = 'Enter a valid business email address.';
    }
    if (!formData.company.trim()) {
      errors.company = 'Company name is required.';
    }
    if (!formData.jobTitle.trim()) {
      errors.jobTitle = 'Job title is required.';
    }
    if (!formData.companySize) {
      errors.companySize = 'Please select a company size.';
    }
    if (!formData.areaOfInterest) {
      errors.areaOfInterest = 'Please select an area of interest.';
    }
    if (!formData.requirements.trim() || formData.requirements.trim().length < 10) {
      errors.requirements = 'Please provide a brief description of your requirements (at least 10 characters).';
    }
    setFieldErrors(errors);
    return Object.keys(errors).length === 0;
  };

  const handleFieldChange = (field, value) => {
    setFormData((prev) => ({ ...prev, [field]: value }));
    if (fieldErrors[field]) {
      setFieldErrors((prev) => {
        const next = { ...prev };
        delete next[field];
        return next;
      });
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError(null);

    if (!validate()) {
      setError('Please review the highlighted fields before submitting.');
      return;
    }

    setLoading(true);
    try {
      const payload = {
        name: formData.fullName.trim(),
        email: formData.businessEmail.trim(),
        organization: formData.company.trim(),
        estimated_volume: formData.companySize,
        use_case: formData.areaOfInterest,
        notes: [
          `Job Title: ${formData.jobTitle.trim()}`,
          `Company Size: ${formData.companySize}`,
          `Area of Interest: ${formData.areaOfInterest}`,
          `Requirements: ${formData.requirements.trim()}`,
        ].join(' | '),
      };

      const res = await requestDemoApi(payload);
      if (res?.success) {
        setSubmitMode('backend_logged');
      } else {
        setError(res?.message || 'The demo request endpoint returned an unexpected response.');
      }
    } catch (err) {
      const detail = err?.response?.data?.detail;
      const msg =
        (typeof detail === 'string' ? detail : detail?.message) ||
        err?.response?.data?.message ||
        'Unable to reach the backend contact endpoint (/api/auth/demo-request).';
      setError(msg);
    } finally {
      setLoading(false);
    }
  };

  const handleFrontendPreviewFallback = () => {
    setError(null);
    if (!validate()) {
      setError('Please complete all required fields to generate a local request summary.');
      return;
    }
    setSubmitMode('frontend_only');
  };

  const formattedSummary = [
    'NIVORA — Enterprise Demo Request Summary',
    `Full Name: ${formData.fullName.trim()}`,
    `Business Email: ${formData.businessEmail.trim()}`,
    `Company: ${formData.company.trim()}`,
    `Job Title: ${formData.jobTitle.trim()}`,
    `Company Size: ${formData.companySize}`,
    `Area of Interest: ${formData.areaOfInterest}`,
    `Requirements: ${formData.requirements.trim()}`,
  ].join('\n');

  const handleCopySummary = () => {
    navigator.clipboard.writeText(formattedSummary);
    setCopiedSummary(true);
    setTimeout(() => setCopiedSummary(false), 2000);
  };

  const handleReset = () => {
    setSubmitMode(null);
    setError(null);
    setFieldErrors({});
    setFormData(INITIAL_FORM);
  };

  return (
    <div className="min-h-screen bg-slate-50 text-slate-800 font-sans antialiased flex flex-col justify-between selection:bg-blue-600 selection:text-white">
      <PublicNavbar />

      <main className="max-w-5xl mx-auto px-6 py-12 w-full flex-1">
        {submitMode ? (
          <div className="bg-white rounded-2xl border border-slate-200 p-8 sm:p-10 shadow-sm max-w-2xl mx-auto space-y-6">
            <div className="flex items-start gap-4">
              <div className="w-12 h-12 rounded-xl bg-amber-50 border border-amber-200 text-amber-700 flex items-center justify-center shrink-0">
                <AlertTriangle className="w-6 h-6" />
              </div>
              <div className="space-y-1.5">
                <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-[10px] font-bold uppercase tracking-wider bg-amber-50 text-amber-700 border border-amber-200">
                  {submitMode === 'backend_logged'
                    ? 'Logged to Local Backend Only — Delivery Integration Pending'
                    : 'Frontend-Only Submission Preview — Not Delivered'}
                </span>
                <h1 className="text-2xl font-extrabold text-slate-900">
                  {submitMode === 'backend_logged'
                    ? 'Demo Request Recorded Locally'
                    : 'Demo Request Summary Prepared Locally'}
                </h1>
              </div>
            </div>

            <div className="p-4 rounded-xl bg-amber-50 border border-amber-200 text-xs text-amber-800 leading-relaxed space-y-1.5">
              {submitMode === 'backend_logged' ? (
                <>
                  <p className="font-semibold">Backend integration notice:</p>
                  <p>
                    Your form was validated and recorded in the server application log via <code className="font-mono">/api/auth/demo-request</code>.
                    Persistent database storage, CRM synchronization, email delivery, and automated meeting scheduling are not yet configured in this environment, so this request has <strong>not</strong> been dispatched to an external sales or email system.
                  </p>
                </>
              ) : (
                <>
                  <p className="font-semibold">Frontend-only submission state:</p>
                  <p>
                    The backend endpoint could not be reached, so this submission exists only in your browser session. No request was transmitted or delivered, and backend contact integration remains necessary.
                  </p>
                </>
              )}
            </div>

            <div className="bg-slate-50 rounded-xl border border-slate-200 p-5 space-y-2.5 text-xs">
              <div className="flex items-center justify-between pb-2 border-b border-slate-200">
                <span className="font-bold text-slate-900">Captured Request Details</span>
                <button
                  type="button"
                  onClick={handleCopySummary}
                  className="inline-flex items-center gap-1 text-blue-600 hover:text-blue-700 font-semibold"
                >
                  {copiedSummary ? <Check className="w-3.5 h-3.5 text-emerald-600" /> : <Copy className="w-3.5 h-3.5" />}
                  <span>{copiedSummary ? 'Copied' : 'Copy Summary'}</span>
                </button>
              </div>
              <dl className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1">
                <div>
                  <dt className="text-[11px] text-slate-500">Full Name</dt>
                  <dd className="font-semibold text-slate-900">{formData.fullName}</dd>
                </div>
                <div>
                  <dt className="text-[11px] text-slate-500">Business Email</dt>
                  <dd className="font-semibold text-slate-900">{formData.businessEmail}</dd>
                </div>
                <div>
                  <dt className="text-[11px] text-slate-500">Company</dt>
                  <dd className="font-semibold text-slate-900">{formData.company}</dd>
                </div>
                <div>
                  <dt className="text-[11px] text-slate-500">Job Title</dt>
                  <dd className="font-semibold text-slate-900">{formData.jobTitle}</dd>
                </div>
                <div>
                  <dt className="text-[11px] text-slate-500">Company Size</dt>
                  <dd className="font-semibold text-slate-900">{formData.companySize}</dd>
                </div>
                <div>
                  <dt className="text-[11px] text-slate-500">Area of Interest</dt>
                  <dd className="font-semibold text-slate-900">{formData.areaOfInterest}</dd>
                </div>
                <div className="sm:col-span-2">
                  <dt className="text-[11px] text-slate-500">Requirements</dt>
                  <dd className="font-medium text-slate-800 whitespace-pre-wrap">{formData.requirements}</dd>
                </div>
              </dl>
            </div>

            <div className="pt-2 flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap gap-3">
                <Link
                  to="/"
                  className="px-5 py-2.5 bg-blue-600 hover:bg-blue-700 text-white rounded-xl text-xs font-bold transition shadow-xs"
                >
                  Return to Overview
                </Link>
                <Link
                  to="/docs"
                  className="px-5 py-2.5 bg-white hover:bg-slate-50 border border-slate-200 text-slate-700 rounded-xl text-xs font-semibold transition shadow-xs"
                >
                  Explore Documentation
                </Link>
              </div>
              <button
                type="button"
                onClick={handleReset}
                className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-600 hover:text-slate-900 transition"
              >
                <RotateCcw className="w-3.5 h-3.5" />
                <span>Submit Another Request</span>
              </button>
            </div>
          </div>
        ) : (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-10 items-start">
            {/* Left Enterprise Value Props */}
            <div className="lg:col-span-5 space-y-6">
              <div>
                <span className="text-[10px] font-bold uppercase tracking-wider bg-blue-50 text-blue-600 px-2.5 py-1 rounded-full border border-blue-100">
                  Enterprise Evaluation
                </span>
                <h1 className="text-3xl font-extrabold text-slate-900 mt-3 leading-tight">
                  Request a Demo of the NIVORA Platform
                </h1>
                <p className="text-xs text-slate-600 mt-2.5 leading-relaxed">
                  Share your organization's identity security goals to schedule a tailored technical walkthrough of NIVORA's 5-module biometric and anti-deepfake defense pipeline.
                </p>
              </div>

              <div className="space-y-4 pt-2">
                <div className="flex items-start gap-3">
                  <div className="w-7 h-7 rounded-lg bg-blue-50 text-blue-600 flex items-center justify-center shrink-0 mt-0.5 border border-blue-100">
                    <ShieldCheck className="w-4 h-4" />
                  </div>
                  <div>
                    <p className="text-xs font-bold text-slate-900">End-to-End 5-Module Walkthrough</p>
                    <p className="text-[11px] text-slate-500">Review Face Identity, Passive &amp; Kinematic Liveness, ECAPA-TDNN Voice PAD, DeepQShield, and Policy Fusion.</p>
                  </div>
                </div>

                <div className="flex items-start gap-3">
                  <div className="w-7 h-7 rounded-lg bg-emerald-50 text-emerald-600 flex items-center justify-center shrink-0 mt-0.5 border border-emerald-100">
                    <Lock className="w-4 h-4" />
                  </div>
                  <div>
                    <p className="text-xs font-bold text-slate-900">Cryptographic Governance Review</p>
                    <p className="text-[11px] text-slate-500">Examine AES-256-GCM AEAD template protection, 300s replay-immune sessions, and Dilithium-5 assertions.</p>
                  </div>
                </div>

                <div className="flex items-start gap-3">
                  <div className="w-7 h-7 rounded-lg bg-indigo-50 dark:bg-indigo-500/15 text-indigo-600 dark:text-indigo-300 flex items-center justify-center shrink-0 mt-0.5 border border-indigo-100 dark:border-indigo-500/30">
                    <Layers className="w-4 h-4" />
                  </div>
                  <div>
                    <p className="text-xs font-bold text-slate-900">Deployment &amp; Policy Alignment</p>
                    <p className="text-[11px] text-slate-500">Align authentication policies, OAuth 2.0 integration, and webhook assertions with your security standards.</p>
                  </div>
                </div>
              </div>

              <div className="p-4 rounded-xl bg-white border border-slate-200 space-y-2 text-xs">
                <p className="font-bold text-slate-900">Need architecture guidance first?</p>
                <p className="text-[11px] text-slate-500 leading-relaxed">
                  Looking to scope custom IAM workflows, latency budgets, or deployment topology?
                </p>
                <div className="flex flex-wrap gap-3 pt-1">
                  <Link to="/talk-to-architect" className="font-semibold text-blue-600 hover:text-blue-700 inline-flex items-center gap-1">
                    <span>Talk to an Architect</span>
                    <ArrowRight className="w-3.5 h-3.5" />
                  </Link>
                  <Link to="/start-trial" className="font-semibold text-slate-700 hover:text-slate-900">
                    Start Free Trial
                  </Link>
                </div>
              </div>
            </div>

            {/* Right Request a Demo Form */}
            <div className="lg:col-span-7 bg-white rounded-2xl border border-slate-200 p-6 sm:p-8 shadow-sm">
              <h2 className="text-base font-bold text-slate-900 mb-1">Enterprise Demo Request</h2>
              <p className="text-xs text-slate-500 mb-6">
                All fields marked with * are required.
              </p>

              {error && (
                <div role="alert" className="mb-5 p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-700 space-y-2">
                  <div className="flex items-start gap-2">
                    <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
                    <span>{error}</span>
                  </div>
                  {Object.keys(fieldErrors).length === 0 && (
                    <div className="pl-6">
                      <button
                        type="button"
                        onClick={handleFrontendPreviewFallback}
                        className="font-semibold underline hover:text-rose-900"
                      >
                        Generate frontend-only local summary instead
                      </button>
                    </div>
                  )}
                </div>
              )}

              <form onSubmit={handleSubmit} noValidate className="space-y-4">
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <div>
                    <label htmlFor="demo-full-name" className="block text-xs font-semibold text-slate-700 mb-1">
                      Full Name *
                    </label>
                    <input
                      id="demo-full-name"
                      type="text"
                      required
                      aria-invalid={Boolean(fieldErrors.fullName)}
                      aria-describedby={fieldErrors.fullName ? 'demo-full-name-error' : undefined}
                      value={formData.fullName}
                      onChange={(e) => handleFieldChange('fullName', e.target.value)}
                      placeholder="Elena Rostova"
                      className="w-full px-3.5 py-2.5 rounded-lg border border-slate-200 text-xs focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-600 transition"
                    />
                    {fieldErrors.fullName && (
                      <p id="demo-full-name-error" className="mt-1 text-[11px] text-rose-600">{fieldErrors.fullName}</p>
                    )}
                  </div>

                  <div>
                    <label htmlFor="demo-business-email" className="block text-xs font-semibold text-slate-700 mb-1">
                      Business Email *
                    </label>
                    <input
                      id="demo-business-email"
                      type="email"
                      required
                      aria-invalid={Boolean(fieldErrors.businessEmail)}
                      aria-describedby={fieldErrors.businessEmail ? 'demo-business-email-error' : undefined}
                      value={formData.businessEmail}
                      onChange={(e) => handleFieldChange('businessEmail', e.target.value)}
                      placeholder="elena@enterprise.com"
                      className="w-full px-3.5 py-2.5 rounded-lg border border-slate-200 text-xs focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-600 transition"
                    />
                    {fieldErrors.businessEmail && (
                      <p id="demo-business-email-error" className="mt-1 text-[11px] text-rose-600">{fieldErrors.businessEmail}</p>
                    )}
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <div>
                    <label htmlFor="demo-company" className="block text-xs font-semibold text-slate-700 mb-1">
                      Company *
                    </label>
                    <input
                      id="demo-company"
                      type="text"
                      required
                      aria-invalid={Boolean(fieldErrors.company)}
                      aria-describedby={fieldErrors.company ? 'demo-company-error' : undefined}
                      value={formData.company}
                      onChange={(e) => handleFieldChange('company', e.target.value)}
                      placeholder="Apex CyberSystems Inc."
                      className="w-full px-3.5 py-2.5 rounded-lg border border-slate-200 text-xs focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-600 transition"
                    />
                    {fieldErrors.company && (
                      <p id="demo-company-error" className="mt-1 text-[11px] text-rose-600">{fieldErrors.company}</p>
                    )}
                  </div>

                  <div>
                    <label htmlFor="demo-job-title" className="block text-xs font-semibold text-slate-700 mb-1">
                      Job Title *
                    </label>
                    <input
                      id="demo-job-title"
                      type="text"
                      required
                      aria-invalid={Boolean(fieldErrors.jobTitle)}
                      aria-describedby={fieldErrors.jobTitle ? 'demo-job-title-error' : undefined}
                      value={formData.jobTitle}
                      onChange={(e) => handleFieldChange('jobTitle', e.target.value)}
                      placeholder="VP of Security Engineering"
                      className="w-full px-3.5 py-2.5 rounded-lg border border-slate-200 text-xs focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-600 transition"
                    />
                    {fieldErrors.jobTitle && (
                      <p id="demo-job-title-error" className="mt-1 text-[11px] text-rose-600">{fieldErrors.jobTitle}</p>
                    )}
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <div>
                    <label htmlFor="demo-company-size" className="block text-xs font-semibold text-slate-700 mb-1">
                      Company Size *
                    </label>
                    <select
                      id="demo-company-size"
                      value={formData.companySize}
                      onChange={(e) => handleFieldChange('companySize', e.target.value)}
                      className="w-full px-3.5 py-2.5 rounded-lg border border-slate-200 text-xs focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-600 transition bg-white"
                    >
                      {COMPANY_SIZES.map((size) => (
                        <option key={size} value={size}>{size}</option>
                      ))}
                    </select>
                  </div>

                  <div>
                    <label htmlFor="demo-area-interest" className="block text-xs font-semibold text-slate-700 mb-1">
                      Area of Interest *
                    </label>
                    <select
                      id="demo-area-interest"
                      value={formData.areaOfInterest}
                      onChange={(e) => handleFieldChange('areaOfInterest', e.target.value)}
                      className="w-full px-3.5 py-2.5 rounded-lg border border-slate-200 text-xs focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-600 transition bg-white"
                    >
                      {AREAS_OF_INTEREST.map((area) => (
                        <option key={area} value={area}>{area}</option>
                      ))}
                    </select>
                  </div>
                </div>

                <div>
                  <label htmlFor="demo-requirements" className="block text-xs font-semibold text-slate-700 mb-1">
                    Brief Description of Requirements *
                  </label>
                  <textarea
                    id="demo-requirements"
                    rows={3}
                    required
                    aria-invalid={Boolean(fieldErrors.requirements)}
                    aria-describedby={fieldErrors.requirements ? 'demo-requirements-error' : undefined}
                    value={formData.requirements}
                    onChange={(e) => handleFieldChange('requirements', e.target.value)}
                    placeholder="Describe your target authentication flows, compliance requirements (e.g., BIPA, GDPR, SOC 2), or timeline..."
                    className="w-full px-3.5 py-2.5 rounded-lg border border-slate-200 text-xs focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-600 transition"
                  />
                  {fieldErrors.requirements && (
                    <p id="demo-requirements-error" className="mt-1 text-[11px] text-rose-600">{fieldErrors.requirements}</p>
                  )}
                </div>

                <button
                  type="submit"
                  disabled={loading}
                  className="w-full py-3 bg-blue-600 hover:bg-blue-700 text-white rounded-xl text-xs font-bold transition shadow-md shadow-blue-500/20 flex items-center justify-center gap-2 disabled:opacity-50 cursor-pointer"
                >
                  {loading ? (
                    <>
                      <Loader2 className="w-4 h-4 animate-spin" />
                      <span>Submitting Demo Request...</span>
                    </>
                  ) : (
                    <>
                      <span>Request a Demo</span>
                      <ArrowRight className="w-4 h-4" />
                    </>
                  )}
                </button>
              </form>
            </div>
          </div>
        )}
      </main>

      <PublicFooter />
    </div>
  );
}

export default RequestDemoPage;
