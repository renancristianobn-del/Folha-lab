import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/features/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        forest: {
          950: "#0D2419",
          900: "#143324",
          800: "#1B4332",
          700: "#2D6A4F",
        },
        leaf: {
          600: "#40916C",
          500: "#52B788",
          100: "#E8F5EE",
        },
        graphite: {
          950: "#161A18",
          900: "#1F2421",
          800: "#2D3430",
          700: "#3C443F",
          600: "#525D56",
          500: "#636E67",
          400: "#8A968F",
          200: "#DCE2DE",
          100: "#EEF2EF",
          50: "#F6F8F6",
        },
      },
    },
  },
  plugins: [],
};

export default config;
