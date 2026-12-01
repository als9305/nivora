import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import {
  ArrowRight,
  AlertCircle,
  AlertTriangle,
  Loader2,
  ShieldCheck,
  Server,
  KeyRound,
  Copy,
  Check,
  RotateCcw
} from 'lucide-react';
import { PublicNavbar } from '../components/PublicNavbar';
import { PublicFooter } from '../components/PublicFooter';

const DEPLOYMENT_MODELS = [
  'Cloud-Hosted Enterprise SaaS',
  'Dedicated Single-Tenant VPC',
  'Self-Hosted / Containerized On-Premises',
  'Hybrid (On-Prem Biometrics + Cloud Policy)',
  'Evaluating Options with Architect',
];

const INITIAL_FORM = {
  fullName: '',
  businessEmail: '',
  organization: '',
  role: '',
  architectureRequirements: '',
  deploymentNeeds: 'Dedicated Single-Tenant VPC',
  integrationNotes: '',
};

export function TalkToArchitectPage() {
  const [formData, setFormData] = useState(INITIAL_FORM);
  const [fieldErrors, setFieldErrors] = useState({});
  const [loading, setLoading] = useState(false);
  const [submitted, setSubmitted] = useState(false);
  const [error, setError] = useState(null);
  const [copiedBrief, setCopiedBrief] = useState(false);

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
    if (!formData.organization.trim()) {
      errors.organization = 'Organization name is required.';
    }
    if (!formData.role.trim()) {
      errors.role = 'Role is required.';
    }
    if (!formData.architectureRequirements.trim() || formData.architectureRequirements.trim().length < 15) {
      errors.architectureRequirements = 'Please outline your architecture requirements (at least 15 characters).';
    }
    if (!formData.deploymentNeeds) {
      errors.deploymentNeeds = 'Please select an expected deployment model.';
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

  const handleSubmit = (e) => {
    e.preventDefault();
    setError(null);

    if (!validate()) {
      setError('Please complete all required fields before preparing your consultation brief.');
      return;
    }

    setLoading(true);
    // No backend architect consultation / scheduling endpoint exists yet;
    // validate and prepare a clearly labelled frontend-only brief without claiming delivery.
    setTimeout(() => {
      setLoading(false);
      setSubmitted(true);
    }, 250);
  };

  const formattedBrief = [
    'NIVORA — Identity Security Architecture Brief (Frontend-Only Preview)',
    `Full Name: ${formData.fullName.trim()}`,
    `Business Email: ${formData.businessEmail.trim()}`,
    `Organization: ${formData.organization.trim()}`,
    `Role: ${formData.role.trim()}`,
    `Expected Deployment Model: ${formData.deploymentNeeds}`,
    `Architecture Requirements: ${formData.architectureRequirements.trim()}`,
    formData.integrationNotes.trim()
      ? `Integration Stack & Notes: ${formData.integrationNotes.trim()}`
      : null,
  ]
    .filter(Boolean)
    .join('\n');

  const handleCopyBrief = () => {
    navigator.clipboard.writeText(formattedBrief);
    setCopiedBrief(true);
    setTimeout(() => setCopiedBrief(false), 2000);
  };

  return (
    <div className="min-h-screen bg-slate-50 text-slate-800 font-sans antialiased flex flex-col justify-between selection:bg-blue-600 selection:text-white">
      <PublicNavbar />

      <main className="max-w-5xl mx-auto px-6 py-12 w-full flex-1">
        {submitted ? (
          <div className="bg-white rounded-2xl border border-slate-200 p-8 sm:p-10 shadow-sm max-w-2xl mx-auto space-y-6">
            <div className="flex items-start gap-4">
              <div className="w-12 h-12 rounded-xl bg-amber-50 border border-amber-200 text-amber-700 flex items-center justify-center shrink-0">
                <AlertTriangle className="w-6 h-6" />
              </div>
              <div className="space-y-1.5">
                <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-[10px] font-bold uppercase tracking-wider bg-amber-50 text-amber-700 border border-amber-200">
                  Frontend-Only Submission Preview — Backend Consultation Endpoint Required
                </span>
                <h1 className="text-2xl font-extrabold text-slate-900">
                  Architecture Brief Prepared Locally
                </h1>
              </div>
            </div>

            <div className="p-4 rounded-xl bg-amber-50 border border-amber-200 text-xs text-amber-800 leading-relaxed space-y-1.5">
              <p className="font-semibold">Backend integration required:</p>
              <p>
                No backend architect consultation, email dispatch, or meeting scheduling endpoint is currently connected in this environment.
                Your brief has been validated and formatted locally in your browser—it has <strong>not</strong> been transmitted to the NIVORA team and no consultation has been booked.
              </p>
            </div>

            <div className="bg-slate-50 rounded-xl border border-slate-200 p-5 space-y-3 text-xs">
              <div className="flex items-center justify-between pb-2 border-b border-slate-200">
                <span className="font-bold text-slate-900">Architecture Consultation Brief</span>
                <button
                  type="button"
                  onClick={handleCopyBrief}
                  className="inline-flex items-center gap-1 text-blue-600 hover:text-blue-700 font-semibold"
                >
                  {copiedBrief ? <Check className="w-3.5 h-3.5 text-emerald-600" /> : <Copy className="w-3.5 h-3.5" />}
                  <span>{copiedBrief ? 'Copied' : 'Copy Brief'}</span>
                </button>
              </div>
              <dl className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <dt className="text-[11px] text-slate-500">Full Name</dt>
                  <dd className="font-semibold text-slate-900">{formData.fullName}</dd>
                </div>
                <div>
                  <dt className="text-[11px] text-slate-500">Business Email</dt>
                  <dd className="font-semibold text-slate-900">{formData.businessEmail}</dd>
                </div>
                <div>
                  <dt className="text-[11px] text-slate-500">Organization</dt>
                  <dd className="font-semibold text-slate-900">{formData.organization}</dd>
                </div>
                <div>
                  <dt className="text-[11px] text-slate-500">Role</dt>
                  <dd className="font-semibold text-slate-900">{formData.role}</dd>
                </div>
                <div className="sm:col-span-2">
                  <dt className="text-[11px] text-slate-500">Expected Deployment / Integration Needs</dt>
                  <dd className="font-semibold text-slate-900">{formData.deploymentNeeds}</dd>
                </div>
                <div className="sm:col-span-2">
                  <dt className="text-[11px] text-slate-500">Architecture Requirements</dt>
                  <dd className="font-medium text-slate-800 whitespace-pre-wrap">{formData.architectureRequirements}</dd>
                </div>
                {formData.integrationNotes.trim() && (
                  <div className="sm:col-span-2">
                    <dt className="text-[11px] text-slate-500">Integration Stack Details</dt>
                    <dd className="font-medium text-slate-800 whitespace-pre-wrap">{formData.integrationNotes}</dd>
                  </div>
                )}
              </dl>
            </div>

            <div className="pt-2 flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap gap-3">
                <button
                  type="button"
                  onClick={() => setSubmitted(false)}
                  className="px-5 py-2.5 bg-blue-600 hover:bg-blue-700 text-white rounded-xl text-xs font-bold transition shadow-xs cursor-pointer"
                >
                  Edit Brief
                </button>
                <Link
                  to="/docs"
                  className="px-5 py-2.5 bg-white hover:bg-slate-50 border border-slate-200 text-slate-700 rounded-xl text-xs font-semibold transition shadow-xs"
                >
                  Review API Docs
                </Link>
              </div>
              <button
                type="button"
                onClick={() => {
                  setSubmitted(false);
                  setFormData(INITIAL_FORM);
                  setFieldErrors({});
                }}
                className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-600 hover:text-slate-900 transition"
              >
                <RotateCcw className="w-3.5 h-3.5" />
                <span>Start New Brief</span>
              </button>
            </div>
          </div>
        ) : (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-10 items-start">
            {/* Left Consultation Scope */}
            <div className="lg:col-span-5 space-y-6">
              <div>
                <span className="text-[10px] font-bold uppercase tracking-wider bg-blue-50 text-blue-600 px-2.5 py-1 rounded-full border border-blue-100">
                  Security Architecture Consultation
                </span>
                <h1 className="text-3xl font-extrabold text-slate-900 mt-3 leading-tight">
                  Let&apos;s architect your identity security.
                </h1>
                <p className="text-xs text-slate-600 mt-2.5 leading-relaxed">
                  Discuss your authentication requirements, integration architecture, security policies and deployment needs with the NIVORA team.
                </p>
              </div>

              <div className="space-y-4 pt-2">
                <div className="flex items-start gap-3">
                  <div className="w-7 h-7 rounded-lg bg-blue-50 text-blue-600 border border-blue-100 flex items-center justify-center shrink-0 mt-0.5">
                    <KeyRound className="w-4 h-4" />
                  </div>
                  <div>
                    <p className="text-xs font-bold text-slate-900">IAM &amp; Integration Architecture</p>
                    <p className="text-[11px] text-slate-500">Design OAuth 2.0 Client Credentials, callback flows, and signed PQC webhook verification for your stack.</p>
                  </div>
                </div>

                <div className="flex items-start gap-3">
                  <div className="w-7 h-7 rounded-lg bg-emerald-50 text-emerald-600 border border-emerald-100 flex items-center justify-center shrink-0 mt-0.5">
                    <ShieldCheck className="w-4 h-4" />
                  </div>
                  <div>
                    <p className="text-xs font-bold text-slate-900">Risk &amp; Security Policy Tuning</p>
                    <p className="text-[11px] text-slate-500">Calibrate fusion thresholds, step-up triggers, and industry policy templates for your risk posture.</p>
                  </div>
                </div>

                <div className="flex items-start gap-3">
                  <div className="w-7 h-7 rounded-lg bg-indigo-50 dark:bg-indigo-500/15 text-indigo-600 dark:text-indigo-300 border border-indigo-100 dark:border-indigo-500/30 flex items-center justify-center shrink-0 mt-0.5">
                    <Server className="w-4 h-4" />
                  </div>
                  <div>
                    <p className="text-xs font-bold text-slate-900">Deployment &amp; Compliance Topology</p>
                    <p className="text-[11px] text-slate-500">Scope VPC isolation, latency budgets, and BIPA/GDPR biometric consent retention controls.</p>
                  </div>
                </div>
              </div>

              <div className="p-4 rounded-xl bg-white border border-slate-200 space-y-2 text-xs">
                <p className="font-bold text-slate-900">Looking for a product walkthrough or workspace onboarding?</p>
                <div className="flex flex-wrap gap-4 pt-1">
                  <Link to="/request-demo" className="font-semibold text-blue-600 hover:text-blue-700 inline-flex items-center gap-1">
                    <span>Request a Demo</span>
                    <ArrowRight className="w-3.5 h-3.5" />
                  </Link>
                  <Link to="/start-trial" className="font-semibold text-slate-700 hover:text-slate-900">
                    Start Free Trial
                  </Link>
                </div>
              </div>
            </div>

            {/* Right Consultation Form */}
            <div className="lg:col-span-7 bg-white rounded-2xl border border-slate-200 p-6 sm:p-8 shadow-sm">
              <h2 className="text-base font-bold text-slate-900 mb-1">Talk to an Architect</h2>
              <p className="text-xs text-slate-500 mb-6">
                Outline your architectural context below. Required fields are marked with *.
              </p>

              {error && (
                <div role="alert" className="mb-5 p-3.5 rounded-xl bg-rose-50 border border-rose-200 flex items-start gap-2 text-xs text-rose-700">
                  <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
                  <span>{error}</span>
                </div>
              )}

              <form onSubmit={handleSubmit} noValidate className="space-y-4">
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <div>
                    <label htmlFor="arch-full-name" className="block text-xs font-semibold text-slate-700 mb-1">
                      Full Name *
                    </label>
                    <input
                      id="arch-full-name"
                      type="text"
                      required
                      aria-invalid={Boolean(fieldErrors.fullName)}
                      aria-describedby={fieldErrors.fullName ? 'arch-full-name-error' : undefined}
                      value={formData.fullName}
                      onChange={(e) => handleFieldChange('fullName', e.target.value)}
                      placeholder="Jordan Hayes"
                      className="w-full px-3.5 py-2.5 rounded-lg border border-slate-200 text-xs focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-600 transition"
                    />
                    {fieldErrors.fullName && (
                      <p id="arch-full-name-error" className="mt-1 text-[11px] text-rose-600">{fieldErrors.fullName}</p>
                    )}
                  </div>

                  <div>
                    <label htmlFor="arch-business-email" className="block text-xs font-semibold text-slate-700 mb-1">
                      Business Email *
                    </label>
                    <input
                      id="arch-business-email"
                      type="email"
                      required
                      aria-invalid={Boolean(fieldErrors.businessEmail)}
                      aria-describedby={fieldErrors.businessEmail ? 'arch-business-email-error' : undefined}
                      value={formData.businessEmail}
                      onChange={(e) => handleFieldChange('businessEmail', e.target.value)}
                      placeholder="jordan@organization.com"
                      className="w-full px-3.5 py-2.5 rounded-lg border border-slate-200 text-xs focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-600 transition"
                    />
                    {fieldErrors.businessEmail && (
                      <p id="arch-business-email-error" className="mt-1 text-[11px] text-rose-600">{fieldErrors.businessEmail}</p>
                    )}
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <div>
                    <label htmlFor="arch-organization" className="block text-xs font-semibold text-slate-700 mb-1">
                      Organization *
                    </label>
                    <input
                      id="arch-organization"
                      type="text"
                      required
                      aria-invalid={Boolean(fieldErrors.organization)}
                      aria-describedby={fieldErrors.organization ? 'arch-organization-error' : undefined}
                      value={formData.organization}
                      onChange={(e) => handleFieldChange('organization', e.target.value)}
                      placeholder="Meridian Financial Group"
                      className="w-full px-3.5 py-2.5 rounded-lg border border-slate-200 text-xs focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-600 transition"
                    />
                    {fieldErrors.organization && (
                      <p id="arch-organization-error" className="mt-1 text-[11px] text-rose-600">{fieldErrors.organization}</p>
                    )}
                  </div>

                  <div>
                    <label htmlFor="arch-role" className="block text-xs font-semibold text-slate-700 mb-1">
                      Role *
                    </label>
                    <input
                      id="arch-role"
                      type="text"
                      required
                      aria-invalid={Boolean(fieldErrors.role)}
                      aria-describedby={fieldErrors.role ? 'arch-role-error' : undefined}
                      value={formData.role}
                      onChange={(e) => handleFieldChange('role', e.target.value)}
                      placeholder="Principal Security Architect"
                      className="w-full px-3.5 py-2.5 rounded-lg border border-slate-200 text-xs focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-600 transition"
                    />
                    {fieldErrors.role && (
                      <p id="arch-role-error" className="mt-1 text-[11px] text-rose-600">{fieldErrors.role}</p>
                    )}
                  </div>
                </div>

                <div>
                  <label htmlFor="arch-deployment-needs" className="block text-xs font-semibold text-slate-700 mb-1">
                    Expected Integration or Deployment Needs *
                  </label>
                  <select
                    id="arch-deployment-needs"
                    value={formData.deploymentNeeds}
                    onChange={(e) => handleFieldChange('deploymentNeeds', e.target.value)}
                    className="w-full px-3.5 py-2.5 rounded-lg border border-slate-200 text-xs focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-600 transition bg-white"
                  >
                    {DEPLOYMENT_MODELS.map((model) => (
                      <option key={model} value={model}>{model}</option>
                    ))}
                  </select>
                </div>

                <div>
                  <label htmlFor="arch-requirements" className="block text-xs font-semibold text-slate-700 mb-1">
                    Architecture Requirements *
                  </label>
                  <textarea
                    id="arch-requirements"
                    rows={3}
                    required
                    aria-invalid={Boolean(fieldErrors.architectureRequirements)}
                    aria-describedby={fieldErrors.architectureRequirements ? 'arch-requirements-error' : undefined}
                    value={formData.architectureRequirements}
                    onChange={(e) => handleFieldChange('architectureRequirements', e.target.value)}
                    placeholder="Detail authentication flows, step-up risk policies, throughput expectations, or cryptographic requirements..."
                    className="w-full px-3.5 py-2.5 rounded-lg border border-slate-200 text-xs focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-600 transition"
                  />
                  {fieldErrors.architectureRequirements && (
                    <p id="arch-requirements-error" className="mt-1 text-[11px] text-rose-600">{fieldErrors.architectureRequirements}</p>
                  )}
                </div>

                <div>
                  <label htmlFor="arch-integration-notes" className="block text-xs font-semibold text-slate-700 mb-1">
                    Target Identity Providers &amp; Integration Stack (Optional)
                  </label>
                  <textarea
                    id="arch-integration-notes"
                    rows={2}
                    value={formData.integrationNotes}
                    onChange={(e) => handleFieldChange('integrationNotes', e.target.value)}
                    placeholder="e.g., Okta / Entra ID OIDC, custom FastAPI/Node backend, webhook consumers..."
                    className="w-full px-3.5 py-2.5 rounded-lg border border-slate-200 text-xs focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-600 transition"
                  />
                </div>

                <button
                  type="submit"
                  disabled={loading}
                  className="w-full py-3 bg-blue-600 hover:bg-blue-700 text-white rounded-xl text-xs font-bold transition shadow-md shadow-blue-500/20 flex items-center justify-center gap-2 disabled:opacity-50 cursor-pointer"
                >
                  {loading ? (
                    <>
                      <Loader2 className="w-4 h-4 animate-spin" />
                      <span>Preparing Consultation Brief...</span>
                    </>
                  ) : (
                    <>
                      <span>Talk to an Architect</span>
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

export default TalkToArchitectPage;
