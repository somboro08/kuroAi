import type { Config } from "tailwindcss";

const config: Config = {
  darkMode: "class",
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}", "./lib/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#080b12",
        panel: "#101621",
        line: "#202938",
        muted: "#8792a7",
        cyan: "#53d6c7",
        amber: "#f0b668",
        danger: "#ef7d82",
      },
      boxShadow: { soft: "0 16px 40px rgba(0,0,0,.2)" },
    },
  },
  plugins: [],
};

export default config;
