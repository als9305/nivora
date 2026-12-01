import React from 'react';
import { NavLink } from 'react-router-dom';
import { Menu, Play } from 'lucide-react';
import { ThemeToggle } from './ThemeToggle';

export function TopBar({ title = "Security & Authentication Overview", subtitle = "" }) {
  return (
    <header className="h-16 bg-white border-b border-slate-200 flex items-center justify-between px-4 md:px-8 shrink-0 z-20 shadow-xs">
      {/* Title Area */}
      <div className="flex items-center gap-3">
        <button
          type="button"
          className="nv-mobile-menu"
          onClick={() => window.dispatchEvent(new Event('nivora:toggle-navigation'))}
          aria-label="Toggle navigation"
        >
          <Menu className="w-4 h-4" />
        </button>
        <ThemeToggle />
        <div className="min-w-0">
          <h1 className="text-sm md:text-base font-semibold text-slate-900 truncate">{title}</h1>
          {subtitle && <p className="text-[11px] text-slate-500 truncate">{subtitle}</p>}
        </div>
      </div>

      {/* Cluster Status & Live Verification Quick Action */}
      <div className="flex items-center gap-3">
        <span className="hidden md:inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-medium bg-emerald-50 text-emerald-700 border border-emerald-200">
          <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" />
          <span>Node Cluster: Operational</span>
        </span>

        <NavLink
          to="/auth"
          className="hidden sm:inline-flex items-center gap-1.5 px-3 py-1.5 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-xs font-semibold transition shadow-xs"
        >
          <Play className="w-3.5 h-3.5 fill-white" />
          <span>Start Verification</span>
        </NavLink>
      </div>
    </header>
  );
}

export default TopBar;
