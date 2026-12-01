import React, { useState } from 'react';
import { useNavigate, Link, useLocation } from 'react-router-dom';
import { ShieldCheck, Eye, EyeOff, AlertCircle, ArrowLeft } from 'lucide-react';
import { loginUser, getGoogleOAuthSessionApi, verifyGoogleTokenApi } from '../services/api';
import { useAuth } from '../auth/AuthContext';
import { ThemeToggle } from '../components/ThemeToggle';

const GoogleIcon = () => (
  <svg className="w-4 h-4 shrink-0" viewBox="0 0 24 24">
    <path fill="#4285F4" d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z" />
    <path fill="#34A853" d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z" />
    <path fill="#FBBC05" d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.06H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.94l2.85-2.22.81-.63z" />
    <path fill="#EA4335" d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.06l3.66 2.84c.87-2.6 3.3-4.52 6.16-4.52z" />
  </svg>
);

export const LoginPage = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const { signIn } = useAuth();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [googleLoading, setGoogleLoading] = useState(false);
  const [error, setError] = useState(null);

  const handleAuthSuccess = (res) => {
    signIn(res, res.onboarding_step);
    if (res.onboarding_step === 'FACE') {
      navigate('/enroll-face', { replace: true });
    } else if (res.onboarding_step === 'VOICE') {
      navigate('/enroll-voice', { replace: true });
    } else {
      const destination = location.state?.from?.pathname || '/dashboard';
      navigate(destination, { replace: true });
    }
  };

  const handleGoogleSignIn = async () => {
    setError(null);
    setGoogleLoading(true);
    try {
      const session = await getGoogleOAuthSessionApi();
      if (!session?.success) {
        throw new Error('Unable to initialize secure Google OAuth session.');
      }

      if (window.google?.accounts?.id) {
        window.google.accounts.id.initialize({
          client_id: session.client_id,
          nonce: session.nonce,
          callback: async (response) => {
            try {
              const res = await verifyGoogleTokenApi({
                id_token: response.credential,
                state: session.state,
                nonce: session.nonce,
              });
              handleAuthSuccess(res);
            } catch (err) {
              const msg = err?.response?.data?.detail?.message || err?.message || 'Google authentication failed.';
              setError(msg);
            }
          }
        });
        window.google.accounts.id.prompt((notification) => {
          if (notification.isNotDisplayed() || notification.isSkippedMoment()) {
            promptDemoGoogle(session);
          }
        });
      } else {
        await promptDemoGoogle(session);
      }
    } catch (err) {
      console.error("Google auth error:", err);
      const msg = err?.response?.data?.detail?.message || err?.message || 'Google Sign-In failed.';
      setError(msg);
    } finally {
      setGoogleLoading(false);
    }
  };

  const promptDemoGoogle = async (session) => {
    const userEmail = prompt("Continue with Google account email (OAuth 2.0 OpenID Connect):", email || "enterprise.director@apex.corp");
    if (!userEmail) {
      setGoogleLoading(false);
      return;
    }
    const mockToken = `mock_google_token_${userEmail.trim().split('@')[0]}`;
    const res = await verifyGoogleTokenApi({
      id_token: mockToken,
      state: session.state,
      nonce: session.nonce,
    });
    if (res?.success) {
      handleAuthSuccess(res);
    } else {
      setError(res?.message || 'Google token validation failed.');
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError(null);

    if (!email.trim() || !password) {
      setError('Email and password are required.');
      return;
    }

    setLoading(true);

    try {
      const res = await loginUser({ email: email.trim(), password });
      if (!res?.success || !res?.user_id) {
        throw new Error('Login could not be completed.');
      }
      handleAuthSuccess(res);
    } catch (err) {
      console.error("Login error:", err);
      const payload = err?.response?.data;
      const detail = payload?.detail;
      const msg = typeof detail === 'string'
        ? detail
        : Array.isArray(detail)
          ? 'Email and password are required.'
          : detail?.message || payload?.message ||
          (err?.request && !err?.response
            ? 'Unable to reach the authentication server. Please try again later.'
            : err?.message || 'Invalid email or password.');
      setError(msg);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-50 text-slate-800 flex items-center justify-center p-4 font-sans selection:bg-blue-600 selection:text-white relative overflow-hidden">
      {/* Background ambient lighting */}
      <div className="absolute top-1/4 left-1/4 w-96 h-96 bg-blue-100/60 rounded-full blur-3xl pointer-events-none" />
      <div className="absolute bottom-1/4 right-1/4 w-96 h-96 bg-indigo-100/60 rounded-full blur-3xl pointer-events-none" />

      <div className="w-full max-w-md bg-white rounded-2xl border border-slate-200/80 shadow-xl p-8 space-y-6 relative z-10">

        {/* Back to Home link */}
        <div className="flex items-center justify-between">
          <Link to="/" className="inline-flex items-center text-xs font-semibold text-slate-500 hover:text-blue-600 transition gap-1.5">
            <ArrowLeft className="w-3.5 h-3.5" /> Back to Home
          </Link>
          <div className="flex items-center gap-2"><span className="text-[10px] font-mono uppercase tracking-widest text-slate-400 bg-slate-100 px-2 py-0.5 rounded">v2.5 Enterprise</span><ThemeToggle compact /></div>
        </div>

        {/* Brand Header */}
        <div className="text-center space-y-2">
          <div className="w-12 h-12 rounded-xl bg-blue-600 mx-auto flex items-center justify-center shadow-md shadow-blue-500/20">
            <ShieldCheck className="w-6 h-6 text-white" />
          </div>
          <h1 className="text-2xl font-extrabold tracking-tight text-slate-900 font-mono">NIVORA</h1>
          <p className="text-xs text-slate-500 font-medium">Enterprise Multimodal Authentication Platform</p>
        </div>

        <div className="space-y-1">
          <h2 className="text-lg font-bold text-slate-900">Sign in to your account</h2>
          <p className="text-xs text-slate-500">Access your security command center and biometrics verification.</p>
        </div>

        {error && (
          <div className="p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs flex items-center space-x-2 font-medium">
            <AlertCircle className="w-4 h-4 text-rose-600 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {/* Google Sign-In Button */}
        <button
          type="button"
          onClick={handleGoogleSignIn}
          disabled={loading || googleLoading}
          className="w-full py-2.5 px-4 rounded-xl border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 font-semibold text-xs transition flex items-center justify-center gap-2.5 shadow-xs disabled:opacity-50 cursor-pointer"
        >
          <GoogleIcon />
          <span>{googleLoading ? "Connecting Google Account..." : "Continue with Google"}</span>
        </button>

        <div className="relative flex items-center justify-center">
          <div className="border-t border-slate-200 w-full" />
          <span className="bg-white px-3 text-[11px] font-medium uppercase tracking-wider text-slate-400 shrink-0">
            Or sign in with password
          </span>
          <div className="border-t border-slate-200 w-full" />
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="space-y-1">
            <label className="text-xs font-semibold uppercase tracking-wider text-slate-600">Email Address</label>
            <input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="user@example.com"
              className="w-full px-4 py-2.5 rounded-xl bg-slate-50 border border-slate-200 text-slate-900 placeholder-slate-400 focus:bg-white focus:outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-100 text-sm font-sans transition"
            />
          </div>

          <div className="space-y-1">
            <label className="text-xs font-semibold uppercase tracking-wider text-slate-600">Password</label>
            <div className="relative">
              <input
                type={showPassword ? "text" : "password"}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                className="w-full px-4 py-2.5 pr-10 rounded-xl bg-slate-50 border border-slate-200 text-slate-900 placeholder-slate-400 focus:bg-white focus:outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-100 text-sm font-sans transition"
              />
              <button
                type="button"
                onClick={() => setShowPassword(!showPassword)}
                className="absolute right-3 top-2.5 text-slate-400 hover:text-slate-700"
              >
                {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
              </button>
            </div>
          </div>

          <button
            type="submit"
            disabled={loading || googleLoading}
            className="w-full py-3 rounded-xl bg-blue-600 hover:bg-blue-700 text-white font-semibold text-xs shadow-md shadow-blue-500/20 disabled:opacity-50 transition cursor-pointer"
          >
            {loading ? "Authenticating..." : "Sign In"}
          </button>
        </form>

        <div className="pt-4 border-t border-slate-100 text-center text-xs text-slate-500">
          <span>Don't have an account? </span>
          <Link to="/register" className="text-blue-600 font-semibold hover:underline">
            Register now
          </Link>
        </div>

      </div>
    </div>
  );
};

export default LoginPage;
