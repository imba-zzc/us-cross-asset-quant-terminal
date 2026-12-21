/** @type {import('tailwindcss').Config} */
module.exports = {
  darkMode: "class",
  content: [
    "./src/pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        terminal: {
          bg: "rgb(var(--terminal-bg) / <alpha-value>)",
          surface: "rgb(var(--terminal-surface) / <alpha-value>)",
          card: "rgb(var(--terminal-card) / <alpha-value>)",
          cardHover: "rgb(var(--terminal-card-hover) / <alpha-value>)",
          border: "rgb(var(--terminal-border) / <alpha-value>)",
          borderGlow: "rgb(var(--terminal-border-glow) / <alpha-value>)",
        },
        skew: {
          high: "#f97316",     // Orange-red
          highGlow: "#ef4444",
          balanced: "#38bdf8", // Cyan-blue
          balancedGlow: "#0284c7",
          low: "#22c55e",      // Green
          lowGlow: "#16a34a",
          unavailable: "#64748b",
        },
      },
      fontSize: {
        xs: ["0.875rem", { lineHeight: "1.25rem" }],
        sm: ["0.9375rem", { lineHeight: "1.375rem" }],
        base: ["1.0625rem", { lineHeight: "1.55rem" }],
        lg: ["1.25rem", { lineHeight: "1.75rem" }],
        xl: ["1.375rem", { lineHeight: "1.875rem" }],
        "2xl": ["1.5625rem", { lineHeight: "2rem" }],
        "3xl": ["1.9375rem", { lineHeight: "2.35rem" }],
        "4xl": ["2.5rem", { lineHeight: "2.75rem" }],
      },
      fontFamily: {
        mono: [
          "ui-monospace",
          "SFMono-Regular",
          "Menlo",
          "Monaco",
          "Consolas",
          "Liberation Mono",
          "Courier New",
          "monospace",
        ],
      },
    },
  },
  plugins: [],
};
