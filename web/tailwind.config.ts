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
        accent: "#ff3b00",
        // Kept as a compatibility alias while existing screens are migrated.
        cyan: "#ff3b00",
        amber: "#805a00",
        danger: "#b42318",
        success: "#267346",
        secondary: "#f5f5f5",
      },
      boxShadow: { soft: "0 1px 2px rgba(0,0,0,.02)" },
      transitionDuration: { 140: "140ms", 180: "180ms", 200: "200ms" },
    },
  },
  plugins: [],
};

export default config;
