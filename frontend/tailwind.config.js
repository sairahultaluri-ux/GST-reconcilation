/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        navy: {
          950: "#07182B",
          900: "#0F2942",
          800: "#163A5C",
          700: "#1E4D78",
        },
      },
    },
  },
  plugins: [],
};
