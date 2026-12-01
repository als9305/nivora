import React, { useEffect, useState } from 'react';
import { NavLink, useNavigate } from 'react-router-dom';
import {
  LayoutDashboard,
  ShieldCheck,
  History,
  Lock,
  Settings,
  Layers,
  BarChart3,
  LogOut,
  ChevronRight,
  Fingerprint,
  FileCode2,
  Building
} from 'lucide-react';
import { useAuth } from '../auth/AuthContext';
import { ThemeToggle } from './ThemeToggle';

export function Sidebar() {
  const navigate = useNavigate();
  const { user, signOut } = useAuth();
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    const toggle = () => setMobileOpen((open) => !open);
    const close = () => setMobileOpen(false);
    window.addEventListener('nivora:toggle-navigation', toggle);
    window.addEventListener('nivora:close-navigation', close);
    return () => {
      window.removeEventListener('nivora:toggle-navigation', toggle);
      window.removeEventListener('nivora:close-navigation', close);
    };
  }, []);

  const handleLogout = () => {
    signOut();
    navigate('/', { replace: true });
  };

  const navItems = [
    { name: 'Overview', path: '/dashboard', icon: LayoutDashboard },
    { name: 'Start Verification', path: '/auth', icon: ShieldCheck },
    { name: 'ID Document Check', path: '/id-verification', icon: FileCode2 },
    { name: 'Verification History', path: '/history', icon: History },
    { name: 'Biometric Profiles', path: '/enrollment', icon: Fingerprint },
    { name: 'Security & Fraud Alerts', path: '/security', icon: Lock },
    { name: 'Enterprise Analytics', path: '/analytics', icon: BarChart3 },
    { name: 'API Integrations', path: '/integrations', icon: Layers },
    { name: 'Developer Docs', path: '/docs', icon: FileCode2 },
    { name: 'Settings & Policies', path: '/settings', icon: Settings },
  ];

  const userInitial = (user?.name?.charAt(0) || user?.email?.charAt(0) || 'U').toUpperCase();

  return (
    <>
      {mobileOpen && <button className="nv-navigation-scrim" onClick={() => setMobileOpen(false)} aria-label="Close navigation" />}
      <aside className={`nv-sidebar w-64 bg-white border-r border-slate-200 flex flex-col justify-between h-screen shrink-0 select-none shadow-sm z-30 ${mobileOpen ? 'nv-sidebar--open' : ''}`} aria-label="Primary navigation">
      <div>
        {/* Brand Header */}
        <div className="h-16 flex items-center px-6 border-b border-slate-100 justify-between">
          <NavLink to="/dashboard" className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-blue-600 flex items-center justify-center text-white font-bold text-sm shadow-sm shadow-blue-500/20">
              N
            </div>
            <div>
              <span className="text-base font-bold tracking-tight text-slate-900 block leading-none">Nivora</span>
              <span className="text-[10px] text-slate-500 font-medium">Customer Portal</span>
            </div>
          </NavLink>
          <ThemeToggle compact />
        </div>

        {/* Workspace Badge */}
        <div className="px-4 pt-3 pb-1">
          <div className="p-2 rounded-lg bg-slate-50 border border-slate-100 flex items-center gap-2 text-xs text-slate-600">
            <Building className="w-3.5 h-3.5 text-blue-600 shrink-0" />
            <span className="font-semibold text-slate-800 truncate text-[11px]">{user?.organization || 'Enterprise Workspace'}</span>
          </div>
        </div>

        {/* Navigation Links */}
        <nav className="p-4 space-y-1">
          {navItems.map((item, idx) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={idx}
                to={item.path}
                onClick={() => setMobileOpen(false)}
                className={({ isActive }) =>
                  `flex items-center justify-between px-3.5 py-2.5 rounded-lg text-xs font-semibold transition ${
                    isActive
                      ? 'bg-blue-50 text-blue-700 border border-blue-100 shadow-xs'
                      : 'text-slate-600 hover:bg-slate-50 hover:text-slate-900 border border-transparent'
                  }`
                }
              >
                <div className="flex items-center gap-3">
                  <Icon className="w-4 h-4" />
                  <span>{item.name}</span>
                </div>
                <ChevronRight className="w-3.5 h-3.5 opacity-40" />
              </NavLink>
            );
          })}
        </nav>
      </div>

      {/* User Profile & Logout Footer */}
      <div className="p-4 border-t border-slate-100 bg-slate-50/60 flex items-center justify-between gap-3">
        <div className="flex items-center gap-3 overflow-hidden">
          <div className="w-8 h-8 rounded-full bg-blue-100 text-blue-700 border border-blue-200 flex items-center justify-center font-bold text-xs shrink-0">
            {userInitial}
          </div>
          <div className="overflow-hidden min-w-0">
            <p className="text-xs font-semibold text-slate-900 truncate">{user?.name || 'Authorized User'}</p>
            <p className="text-[10px] text-slate-500 truncate">{user?.email}</p>
          </div>
        </div>
        <button
          onClick={handleLogout}
          className="p-1.5 text-slate-400 hover:text-rose-600 hover:bg-rose-50 rounded-lg transition shrink-0"
          title="Sign out to Public Homepage"
          aria-label="Sign out"
        >
          <LogOut className="w-4 h-4" />
        </button>
      </div>
      </aside>
    </>
  );
}

export default Sidebar;
