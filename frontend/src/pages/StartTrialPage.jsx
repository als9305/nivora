import React from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  ArrowRight,
  CheckCircle2,
  Info,
  Lock,
  ShieldCheck,
  UserPlus,
  Fingerprint,
  LayoutDashboard
} from 'lucide-react';
import { useAuth } from '../auth/AuthContext';
import { PublicNavbar } from '../components/PublicNavbar';
import { PublicFooter } from '../components/PublicFooter';

export function StartTrialPage() {
  const navigate = useNavigate();
  const { isAuthenticated, user } = useAuth();

  return (
    <div className="min-h-screen bg-slate-50 text-slate-800 font-sans antialiased flex flex-col justify-between selection:bg-blue-600 selection:text-white">
      <PublicNavbar />

      <main className="max-w-5xl mx-auto px-6 py-12 w-full flex-1 space-y-10">
        {/* Header */}
        <div className="max-w-3xl space-y-3">
          <span className="text-[10px] font-bold uppercase tracking-wider bg-blue-50 text-blue-600 px-2.5 py-1 rounded-full border border-blue-100">
            Enterprise Trial Onboarding
          </span>
          <h1 className="text-3xl sm:text-4xl font-extrabold text-slate-900 tracking-tight leading-tight">
            Start Free Trial — Workspace Onboarding
          </h1>
          <p className="text-xs sm:text-sm text-slate-600 leading-relaxed">
            Begin evaluating NIVORA's multimodal identity security platform by creating an authenticated workspace account and completing mandatory biometric enrollment.
          </p>
        </div>

        {/* Availability & Provisioning Limitations Notice */}
        <div className="p-5 rounded-2xl bg-amber-50 border border-amber-200 text-amber-800 flex items-start gap-3.5">
          <Info className="w-5 h-5 shrink-0 mt-0.5" />
          <div className="space-y-1 text-xs leading-relaxed">
            <p className="font-bold">Availability &amp; Provisioning Notice</p>
            <p>
              Automated commercial trial provisioning, subscription tier management, and billing are not currently implemented in this deployment.
              Proceeding creates a standard workspace account in the active environment and enforces full authentication and biometric enrollment—no commercial trial license is automatically activated and no unauthenticated access is permitted.
            </p>
          </div>
        </div>

        {/* 3-Step Authenticated Onboarding Path */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
          <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-xs space-y-3">
            <div className="w-9 h-9 rounded-xl bg-blue-50 text-blue-600 border border-blue-100 flex items-center justify-center">
              <UserPlus className="w-4 h-4" />
            </div>
            <p className="text-[11px] font-bold uppercase tracking-wider text-blue-600">Step 01</p>
            <h2 className="text-sm font-bold text-slate-900">Create Workspace Account</h2>
            <p className="text-xs text-slate-600 leading-relaxed">
              Register using email/password or Google OAuth 2.0 and review explicit BIPA/GDPR biometric processing consent.
            </p>
          </div>

          <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-xs space-y-3">
            <div className="w-9 h-9 rounded-xl bg-blue-50 text-blue-600 border border-blue-100 flex items-center justify-center">
              <Fingerprint className="w-4 h-4" />
            </div>
            <p className="text-[11px] font-bold uppercase tracking-wider text-blue-600">Step 02</p>
            <h2 className="text-sm font-bold text-slate-900">Enroll Biometric Baselines</h2>
            <p className="text-xs text-slate-600 leading-relaxed">
              Complete live Face and Voice enrollment. Templates are encrypted with AES-256-GCM AEAD before storage.
            </p>
          </div>

          <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-xs space-y-3">
            <div className="w-9 h-9 rounded-xl bg-emerald-50 text-emerald-600 border border-emerald-100 flex items-center justify-center">
              <LayoutDashboard className="w-4 h-4" />
            </div>
            <p className="text-[11px] font-bold uppercase tracking-wider text-emerald-600">Step 03</p>
            <h2 className="text-sm font-bold text-slate-900">Access Security Console</h2>
            <p className="text-xs text-slate-600 leading-relaxed">
              Test the 5-stage authentication flow, review risk engine telemetry, and configure policy templates inside your authenticated workspace.
            </p>
          </div>
        </div>

        {/* Action Panel */}
        <div className="bg-white rounded-2xl border border-slate-200 p-6 sm:p-8 shadow-sm flex flex-col lg:flex-row lg:items-center justify-between gap-6">
          <div className="space-y-2 max-w-xl">
            <div className="flex items-center gap-2 text-xs font-semibold text-emerald-700">
              <Lock className="w-4 h-4" />
              <span>Authenticated Onboarding Required</span>
            </div>
            {isAuthenticated ? (
              <>
                <h2 className="text-lg font-bold text-slate-900">
                  Signed in as {user?.name || user?.email}
                </h2>
                <p className="text-xs text-slate-600 leading-relaxed">
                  You already have an active authenticated session for <strong>{user?.organization || 'your workspace'}</strong>. Continue directly to your console or start a verification session.
                </p>
              </>
            ) : (
              <>
                <h2 className="text-lg font-bold text-slate-900">Ready to register your workspace?</h2>
                <p className="text-xs text-slate-600 leading-relaxed">
                  Proceed to account registration to initialize your operator credentials and biometric enrollment.
                </p>
              </>
            )}

            <ul className="pt-2 flex flex-wrap gap-x-6 gap-y-2 text-[11px] text-slate-500">
              <li className="flex items-center gap-1.5">
                <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
                <span>Full 5-stage verification pipeline</span>
              </li>
              <li className="flex items-center gap-1.5">
                <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
                <span>AES-256-GCM AEAD encrypted templates</span>
              </li>
              <li className="flex items-center gap-1.5">
                <ShieldCheck className="w-3.5 h-3.5 text-blue-600" />
                <span>300s server-authoritative session bounds</span>
              </li>
            </ul>
          </div>

          <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-3 shrink-0">
            {isAuthenticated ? (
              <>
                <button
                  type="button"
                  onClick={() => navigate('/dashboard')}
                  className="px-6 py-3 bg-blue-600 hover:bg-blue-700 text-white rounded-xl text-xs font-bold transition shadow-md shadow-blue-500/20 flex items-center justify-center gap-2 cursor-pointer"
                >
                  <span>Open Dashboard</span>
                  <ArrowRight className="w-4 h-4" />
                </button>
                <Link
                  to="/auth"
                  className="px-6 py-3 bg-white hover:bg-slate-50 border border-slate-200 text-slate-700 rounded-xl text-xs font-semibold transition text-center"
                >
                  Start Verification
                </Link>
              </>
            ) : (
              <>
                <Link
                  to="/register"
                  className="px-6 py-3 bg-blue-600 hover:bg-blue-700 text-white rounded-xl text-xs font-bold transition shadow-md shadow-blue-500/20 flex items-center justify-center gap-2"
                >
                  <span>Continue to Registration</span>
                  <ArrowRight className="w-4 h-4" />
                </Link>
                <Link
                  to="/login"
                  className="px-6 py-3 bg-white hover:bg-slate-50 border border-slate-200 text-slate-700 rounded-xl text-xs font-semibold transition text-center"
                >
                  Sign In
                </Link>
              </>
            )}
          </div>
        </div>

        {/* Alternative Enterprise CTAs */}
        <div className="flex flex-wrap items-center justify-between gap-4 text-xs text-slate-500 border-t border-slate-200 pt-6">
          <p>Prefer a guided evaluation or custom enterprise scoping before registering?</p>
          <div className="flex items-center gap-4">
            <Link to="/request-demo" className="font-semibold text-blue-600 hover:text-blue-700">
              Request a Demo
            </Link>
            <Link to="/talk-to-architect" className="font-semibold text-slate-700 hover:text-slate-900">
              Talk to an Architect
            </Link>
          </div>
        </div>
      </main>

      <PublicFooter />
    </div>
  );
}

export default StartTrialPage;
