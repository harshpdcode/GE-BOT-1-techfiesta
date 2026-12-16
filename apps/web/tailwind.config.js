/** @type {import('tailwindcss').Config} */
export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        canvas: "var(--bg-canvas)",
        surface: "var(--bg-surface)",
        borderline: "var(--border-subtle)",
        ink: "var(--text-ink)",
        muted: "var(--text-muted)",
        accent: {
          DEFAULT: "#2F7D5B",
          soft: "#E6F1EA",
          deep: "#1F5A41",
        },
        status: {
          amber: "#D98E04",
          red: "#C8453B",
          blue: "#3B6EA5",
        },
      },
      fontFamily: {
        sans: [
          '"Noto Sans"',
          '"Noto Sans Devanagari"',
          '"Noto Sans Gujarati"',
          "system-ui",
          "sans-serif",
        ],
      },
      borderRadius: {
        card: "18px",
      },
    },
  },
  plugins: [],
};
