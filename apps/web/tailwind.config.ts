import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{ts,tsx}", "./tokens/**/*.{ts,css}"],
  theme: {
    extend: {
      colors: {
        canvas: "var(--bg-canvas)",
        surface: "var(--bg-surface)",
        subtle: "var(--bg-subtle)",
        hairline: "var(--border-hairline)",
        ink: {
          primary: "var(--ink-primary)",
          secondary: "var(--ink-secondary)",
          muted: "var(--ink-muted)",
        },
        chart: {
          claimed: "var(--line-claimed)",
          "realistic-pos": "var(--line-realistic-pos)",
          "realistic-neg": "var(--line-realistic-neg)",
          forgot: "var(--line-forgot)",
        },
        severity: {
          "critical-bg": "var(--severity-critical-bg)",
          "critical-border": "var(--severity-critical-border)",
          "critical-ink": "var(--severity-critical-ink)",
          "warning-bg": "var(--severity-warning-bg)",
          "warning-border": "var(--severity-warning-border)",
          "warning-ink": "var(--severity-warning-ink)",
          "verified-bg": "var(--severity-verified-bg)",
          "verified-border": "var(--severity-verified-border)",
          "verified-ink": "var(--severity-verified-ink)",
          "embargo-bg": "var(--severity-embargo-bg)",
          "embargo-border": "var(--severity-embargo-border)",
          "embargo-ink": "var(--severity-embargo-ink)",
          "neutral-bg": "var(--severity-neutral-bg)",
          "neutral-border": "var(--severity-neutral-border)",
          "neutral-ink": "var(--severity-neutral-ink)",
        },
      },
      minHeight: {
        tap: "48px",
      },
      minWidth: {
        tap: "48px",
      },
      fontFamily: {
        sans: ["var(--font-sans)"],
        mono: ["var(--font-mono)"],
      },
    },
  },
  plugins: [],
};

export default config;
