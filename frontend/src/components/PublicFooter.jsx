import React from 'react';
import { Link, useLocation } from 'react-router-dom';
import { ArrowRight } from 'lucide-react';

/**
 * Shared public footer with organized enterprise conversion pathways and platform links.
 */
export function PublicFooter() {
  const location = useLocation();

  const handleAnchor = (e, target) => {
    if (location.pathname === '/') {
      e.preventDefault();
      const el = document.querySelector(target);
      if (el) {
        el.scrollIntoView({ behavior: 'smooth', block: 'start' });
        window.history.replaceState(null, '', `/${target}`);
      }
    }
  };

  return (
    <footer className="bg-white border-t border-slate-200 py-10 text-xs text-slate-500">
      <div className="max-w-7xl mx-auto px-6 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-8 mb-8">
        {/* Brand & Positioning */}
        <div className="space-y-3">
          <Link to="/" className="flex items-center gap-2">
            <div className="w-6 h-6 rounded bg-blue-600 flex items-center justify-center text-white font-bold text-xs">
              N
            </div>
            <span className="font-bold text-slate-900 text-sm tracking-tight">NIVORA</span>
          </Link>
          <p className="text-slate-500 text-[11px] leading-relaxed">
            Enterprise multimodal identity security and deepfake defense platform protecting critical workforce and customer interactions.
          </p>
        </div>

        {/* Platform */}
        <div className="space-y-2.5">
          <p className="font-bold text-slate-900 text-xs">Platform</p>
          <ul className="space-y-1.5 text-[11px]">
            <li>
              <Link to="/#product" onClick={(e) => handleAnchor(e, '#product')} className="hover:text-slate-900 transition">
                Product Modules
              </Link>
            </li>
            <li>
              <Link to="/#solutions" onClick={(e) => handleAnchor(e, '#solutions')} className="hover:text-slate-900 transition">
                Enterprise Solutions
              </Link>
            </li>
            <li>
              <Link to="/#security" onClick={(e) => handleAnchor(e, '#security')} className="hover:text-slate-900 transition">
                Security &amp; Cryptography
              </Link>
            </li>
            <li>
              <Link to="/#company" onClick={(e) => handleAnchor(e, '#company')} className="hover:text-slate-900 transition">
                Company &amp; Trust Posture
              </Link>
            </li>
            <li>
              <Link to="/docs" className="hover:text-slate-900 transition">
                Developer Documentation
              </Link>
            </li>
          </ul>
        </div>

        {/* Get Started / Enterprise Conversion */}
        <div className="space-y-2.5">
          <p className="font-bold text-slate-900 text-xs">Enterprise Engagement</p>
          <ul className="space-y-2 text-[11px]">
            <li>
              <Link
                to="/request-demo"
                className="inline-flex items-center gap-1.5 font-semibold text-blue-600 hover:text-blue-700 transition"
              >
                <span>Request a Demo</span>
                <ArrowRight className="w-3 h-3" />
              </Link>
            </li>
            <li>
              <Link
                to="/start-trial"
                className="inline-flex items-center gap-1.5 font-semibold text-slate-700 hover:text-slate-900 transition"
              >
                <span>Start Free Trial</span>
              </Link>
            </li>
            <li>
              <Link
                to="/talk-to-architect"
                className="inline-flex items-center gap-1.5 font-semibold text-slate-700 hover:text-slate-900 transition"
              >
                <span>Talk to an Architect</span>
              </Link>
            </li>
          </ul>
        </div>

        {/* Security & Standards */}
        <div className="space-y-2.5">
          <p className="font-bold text-slate-900 text-xs">Architecture &amp; Standards</p>
          <ul className="space-y-1.5 text-[11px]">
            <li><span className="text-slate-500">AES-256-GCM AEAD Templates</span></li>
            <li><span className="text-slate-500">Post-Quantum Dilithium-5 Assertions</span></li>
            <li><span className="text-slate-500">BIPA &amp; GDPR Biometric Consent</span></li>
            <li><span className="text-slate-500">300s Replay-Immune Sessions</span></li>
          </ul>
        </div>
      </div>

      <div className="max-w-7xl mx-auto px-6 pt-6 border-t border-slate-100 flex flex-col sm:flex-row items-center justify-between gap-4">
        <p>&copy; {new Date().getFullYear()} NIVORA Security Technologies. All rights reserved.</p>
        <div className="flex items-center gap-6">
          <Link to="/docs" className="hover:text-slate-900 transition">Documentation</Link>
          <Link to="/login" className="hover:text-slate-900 transition">Sign In</Link>
          <Link to="/register" className="hover:text-slate-900 transition">Create Account</Link>
        </div>
      </div>
    </footer>
  );
}

export default PublicFooter;
