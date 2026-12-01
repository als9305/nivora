/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        nv: {
          bg: "var(--nv-bg)",
          surface: "var(--nv-surface)",
          "surface-raised": "var(--nv-surface-raised)",
          border: "var(--nv-border)",
          text: "var(--nv-text)",
          "text-muted": "var(--nv-text-muted)",
          primary: "var(--nv-blue)",
        },
        slate: {
          850: "#131e32",
          925: "#0c1424",
          950: "#070c18",
        },
        darkBg: "#0a101d",
        cardBg: "#101a2e",
        cardBorder: "#1e2f4d",
        neonBlue: "#3b82f6",
        neonGlow: "#60a5fa",
        panelBg: "#101a2e",
        primaryCyan: "#06B6D4",
        accentEmerald: "#10B981",
        alertAmber: "#F59E0B",
        dangerRose: "#EF4444",
      },
      fontFamily: {
        sans: ['Inter', 'Manrope', 'system-ui', '-apple-system', 'sans-serif'],
        mono: ['JetBrains Mono', 'Fira Code', 'monospace'],
      },
      boxShadow: {
        xs: '0 1px 2px 0 rgba(0, 0, 0, 0.04)',
        card: '0 1px 3px 0 rgba(0, 0, 0, 0.05), 0 1px 2px -1px rgba(0, 0, 0, 0.05)',
        elevated: '0 4px 6px -1px rgba(0, 0, 0, 0.07), 0 2px 4px -2px rgba(0, 0, 0, 0.05)',
        floating: '0 10px 15px -3px rgba(0, 0, 0, 0.08), 0 4px 6px -4px rgba(0, 0, 0, 0.04)',
      }
    },
  },
  plugins: [],
}
