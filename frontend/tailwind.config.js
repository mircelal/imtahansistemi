/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ["system-ui", "-apple-system", "Segoe UI", "Roboto", "Helvetica Neue", "Arial", "sans-serif"]
      },
      colors: {
        brand: {
          DEFAULT: "#007aff",
          dark: "#0066d6"
        },
        sidebar: {
          bg: "#16855a",
          muted: "#b4e0c9",
          subtle: "#2b9a6d",
          text: "#e6f5ec",
          active: "#f5f5f7"
        },
        surface: {
          DEFAULT: "#f2f2f7",
          card: "#ffffff"
        }
      },
      borderRadius: {
        card: "16px",
        pill: "9999px"
      },
      maxWidth: {
        content: "1600px",
        contentWide: "1920px"
      }
    }
  },
  plugins: []
};
