import type { Config } from "tailwindcss";

const config: Config = {
  darkMode: "class",
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}", "./lib/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#353535",
        canvas: "#fafafa",
        panel: "#ffffff",
        line: "#e6e6e6",
        muted: "#767676",
        cyan: "#c83200",
        amber: "#8a5f00",
        danger: "#b42318",
        secondary: "#f5f5f5",
      },
      boxShadow: { soft: "0 1px 2px rgba(0,0,0,.02)" },
    },
  },
  plugins: [],
};

export default config;
