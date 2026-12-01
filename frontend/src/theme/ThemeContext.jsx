import React, { createContext, useContext, useEffect, useLayoutEffect, useState } from 'react';

const ThemeContext = createContext({ theme: 'light', toggleTheme: () => {} });
const storageKey = 'nivora-theme';

function resolveTheme() {
  const saved = localStorage.getItem(storageKey);
  if (saved === 'light' || saved === 'dark') return saved;
  return window.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
}

function applyTheme(theme) {
  document.documentElement.classList.toggle('dark', theme === 'dark');
  document.documentElement.dataset.theme = theme;
  document.documentElement.style.colorScheme = theme;
}

export function ThemeProvider({ children }) {
  const [theme, setTheme] = useState(resolveTheme);

  useLayoutEffect(() => applyTheme(theme), [theme]);
  useEffect(() => {
    const onSystemThemeChange = (event) => {
      if (!localStorage.getItem(storageKey)) setTheme(event.matches ? 'dark' : 'light');
    };
    const query = window.matchMedia?.('(prefers-color-scheme: dark)');
    query?.addEventListener('change', onSystemThemeChange);
    return () => query?.removeEventListener('change', onSystemThemeChange);
  }, []);

  const setPersistedTheme = (nextTheme) => {
    localStorage.setItem(storageKey, nextTheme);
    setTheme(nextTheme);
  };

  return (
    <ThemeContext.Provider value={{ theme, setTheme: setPersistedTheme, toggleTheme: () => setPersistedTheme(theme === 'dark' ? 'light' : 'dark') }}>
      {children}
    </ThemeContext.Provider>
  );
}

export const useTheme = () => useContext(ThemeContext);
