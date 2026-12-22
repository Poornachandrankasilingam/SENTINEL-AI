/** @type {import('tailwindcss').Config} */
export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        navy: {
          950: "#020611",
          900: "#050c1d",
          800: "#0a142c"
        },
        sentinel: {
          bg: "#020611",
          sidebar: "#050c1d",
          panel: "#081229",
          elevated: "#0d1b38",
          border: "#163257",
          accent: "#00f0ff",
          cyan: "#00f0ff",
          blue: "#1a8cff",
          emerald: "#00ff9d",
          crimson: "#ff2a55",
          amber: "#ff9900",
          violet: "#b366ff",
          red: "#ff2a55"
        }
      },
      fontFamily: {
        display: ["Orbitron", "Segoe UI", "system-ui", "sans-serif"],
        sans: ["Inter", "Segoe UI", "system-ui", "-apple-system", "sans-serif"],
        mono: ["JetBrains Mono", "Cascadia Code", "Consolas", "monospace"]
      }
    }
  },
  plugins: []
};
