import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./app/**/*.{js,ts,jsx,tsx}",
    "./components/**/*.{js,ts,jsx,tsx}",
  ],
  darkMode: "class",
  theme: {
    extend: {
      colors: {
        spine: {
          bg: "#0d1117",
          surface: "#161b22",
          border: "#30363d",
          text: "#e6edf3",
          muted: "#8b949e",
          accent: "#1f6feb",
          "accent-hover": "#388bfd",
          danger: "#f85149",
          success: "#3fb950",
          warning: "#d29922",
        },
      },
    },
  },
  plugins: [],
};

export default config;
