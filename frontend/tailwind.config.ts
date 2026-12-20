import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/features/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/content/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      fontFamily: {
        sans: ["var(--font-sans)", "system-ui", "-apple-system", "sans-serif"],
        display: ["var(--font-display)", "Georgia", "serif"],
      },
      colors: {
        canvas: "#F7F9F6",
        forest: {
          950: "#0D3528",
          900: "#124835",
          800: "#176B45",
          700: "#1F7D52",
        },
        leaf: {
          600: "#2F855A",
          500: "#78A987",
          200: "#CFE4D4",
          100: "#E8F2E9",
        },
        graphite: {
          950: "#17251D",
          900: "#17251D",
          800: "#28382F",
          700: "#3C4E43",
          600: "#536358",
          500: "#68766C",
          400: "#8B988F",
          200: "#E4EAE3",
          100: "#EFF3EE",
          50: "#F7F9F6",
        },
      },
    },
  },
  plugins: [],
};

export default config;
