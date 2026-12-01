import React, { useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { ArrowRight, Menu, X } from 'lucide-react';
import { useAuth } from '../auth/AuthContext';
import { ThemeToggle } from './ThemeToggle';

/**
 * Shared public navigation bar for NIVORA marketing, documentation, and conversion pages.
 */
export function PublicNavbar() {
  const navigate = useNavigate();
  const location = useLocation();
  const { isAuthenticated } = useAuth();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const navItems = [
    { label: 'Product', target: '#product' },
    { label: 'Solutions', target: '#solutions' },
    { label: 'Security', target: '#security' },
    { label: 'Documentation', to: '/docs' },
    { label: 'Company', target: '#company' },
  ];

  const handleSectionLink = (e, target) => {
    setMobileMenuOpen(false);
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
    <header className="h-16 bg-white/95 dark:bg-[#101a2e]/95 backdrop-blur-md border-b border-slate-200 sticky top-0 z-40 shadow-xs">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 h-full flex items-center justify-between gap-4">
        {/* Brand */}
        <Link to="/" className="flex items-center gap-2.5 shrink-0 focus-visible:outline-none">
          <div className="w-8 h-8 rounded-lg bg-blue-600 flex items-center justify-center text-white font-bold text-sm shadow-sm shadow-blue-500/25">
            N
          </div>
          <div className="flex items-center gap-2">
            <span className="text-base font-bold tracking-tight text-slate-900">NIVORA</span>
            <span className="hidden xl:inline-flex text-[10px] bg-blue-50 text-blue-600 px-2 py-0.5 rounded-full font-semibold border border-blue-100">
              Enterprise Identity
            </span>
          </div>
        </Link>

        {/* Desktop Links */}
        <nav className="hidden lg:flex items-center gap-7 text-xs font-semibold text-slate-600" aria-label="Primary navigation">
          {navItems.map((item) =>
            item.to ? (
              <Link
                key={item.label}
                to={item.to}
                className={`transition hover:text-blue-600 ${
                  location.pathname === item.to ? 'text-blue-600 font-bold' : ''
                }`}
              >
                {item.label}
              </Link>
            ) : (
              <Link
                key={item.label}
                to={`/${item.target}`}
                onClick={(e) => handleSectionLink(e, item.target)}
                className="transition hover:text-blue-600"
              >
                {item.label}
              </Link>
            )
          )}
        </nav>

        {/* Actions */}
        <div className="flex items-center gap-2 sm:gap-3">
          <ThemeToggle compact />

          {isAuthenticated ? (
            <Link
              to="/dashboard"
              className="shrink-0 px-3.5 sm:px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-xs font-semibold transition shadow-xs shadow-blue-500/20 flex items-center gap-1.5"
            >
              <span>Dashboard</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          ) : (
            <>
              <Link
                to="/login"
                className="hidden sm:inline-flex px-3.5 py-1.5 text-slate-700 hover:text-slate-900 hover:bg-slate-100 border border-slate-200 rounded-lg text-xs font-semibold transition"
              >
                Login
              </Link>
              <Link
                to="/register"
                className="shrink-0 px-3.5 sm:px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-xs font-semibold transition shadow-xs shadow-blue-500/20 flex items-center gap-1.5"
              >
                <span>Register</span>
                <ArrowRight className="w-3.5 h-3.5" />
              </Link>
            </>
          )}

          {/* Mobile Hamburger */}
          <button
            type="button"
            onClick={() => setMobileMenuOpen((open) => !open)}
            className="lg:hidden p-2 text-slate-600 hover:text-slate-900 hover:bg-slate-100 rounded-lg transition"
            aria-label={mobileMenuOpen ? 'Close navigation menu' : 'Open navigation menu'}
            aria-expanded={mobileMenuOpen}
          >
            {mobileMenuOpen ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
          </button>
        </div>
      </div>

      {/* Mobile Drawer */}
      {mobileMenuOpen && (
        <div className="lg:hidden border-b border-slate-200 bg-white px-6 py-4 space-y-3 shadow-lg">
          <nav className="flex flex-col space-y-1.5 text-sm font-semibold text-slate-700" aria-label="Mobile navigation">
            {navItems.map((item) =>
              item.to ? (
                <Link
                  key={item.label}
                  to={item.to}
                  onClick={() => setMobileMenuOpen(false)}
                  className="px-3 py-2 hover:bg-slate-50 rounded-lg transition"
                >
                  {item.label}
                </Link>
              ) : (
                <Link
                  key={item.label}
                  to={`/${item.target}`}
                  onClick={(e) => handleSectionLink(e, item.target)}
                  className="px-3 py-2 hover:bg-slate-50 rounded-lg transition"
                >
                  {item.label}
                </Link>
              )
            )}

            <div className="pt-3 mt-2 border-t border-slate-100 flex flex-col sm:flex-row gap-2">
              {isAuthenticated ? (
                <button
                  type="button"
                  onClick={() => {
                    setMobileMenuOpen(false);
                    navigate('/dashboard');
                  }}
                  className="flex-1 py-2.5 px-4 text-center text-white font-semibold bg-blue-600 hover:bg-blue-700 rounded-lg text-xs transition"
                >
                  Dashboard
                </button>
              ) : (
                <>
                  <Link
                    to="/login"
                    onClick={() => setMobileMenuOpen(false)}
                    className="flex-1 py-2.5 px-4 text-center text-slate-700 font-semibold bg-slate-100 hover:bg-slate-200 border border-slate-200 rounded-lg text-xs transition"
                  >
                    Login
                  </Link>
                  <Link
                    to="/register"
                    onClick={() => setMobileMenuOpen(false)}
                    className="flex-1 py-2.5 px-4 text-center text-white font-semibold bg-blue-600 hover:bg-blue-700 rounded-lg text-xs transition"
                  >
                    Register
                  </Link>
                </>
              )}
            </div>
          </nav>
        </div>
      )}
    </header>
  );
}

export default PublicNavbar;
