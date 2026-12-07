import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./app/**/*.{js,ts,jsx,tsx,mdx}",
    "./components/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        groww: {
          green: "#00D09C",
          "green-dark": "#00A57C",
          teal: "#0E7C66",
          "teal-dark": "#0A5F4F",
          ink: "#12211F",
          muted: "#5C6B69",
          line: "#E2EAE7",
          mist: "#F5F8F7",
        },
      },
      boxShadow: {
        card: "0 1px 2px rgba(16, 40, 38, 0.04), 0 8px 24px rgba(16, 40, 38, 0.06)",
      },
      keyframes: {
        "fade-up": {
          "0%": { opacity: "0", transform: "translateY(6px)" },
          "100%": { opacity: "1", transform: "translateY(0)" },
        },
        "bounce-dot": {
          "0%, 80%, 100%": { transform: "translateY(0)", opacity: "0.35" },
          "40%": { transform: "translateY(-4px)", opacity: "1" },
        },
      },
      animation: {
        "fade-up": "fade-up 0.25s ease-out",
        "bounce-dot": "bounce-dot 1.2s infinite ease-in-out",
      },
    },
  },
  plugins: [],
};

export default config;
