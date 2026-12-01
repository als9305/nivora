import React from 'react';
import { Moon, Sun } from 'lucide-react';
import { useTheme } from '../theme/ThemeContext';

export function ThemeToggle({ compact = false }) {
  const { theme, toggleTheme } = useTheme();
  const next = theme === 'dark' ? 'light' : 'dark';
  return (
    <button
      type="button"
      onClick={toggleTheme}
      title={`Switch to ${next} mode`}
      aria-label={`Switch to ${next} mode`}
      aria-pressed={theme === 'dark'}
      className={`theme-toggle ${compact ? 'theme-toggle--compact' : ''}`}
    >
      <Sun aria-hidden="true" className="h-3.5 w-3.5 transition-transform dark:rotate-90" />
      <span className="theme-toggle__thumb" />
      <Moon aria-hidden="true" className="h-3.5 w-3.5 transition-transform dark:-rotate-12" />
    </button>
  );
}
