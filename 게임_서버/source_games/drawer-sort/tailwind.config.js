/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        cozy: {
          bg: '#F7F4EB',
          wood: '#8B5A2B',
          woodDark: '#5C3A21',
          woodLight: '#D2B48C',
          drawer: '#EED9C4',
          shelf: '#E2CEBA',
          accent: '#E67E22',
          chalk: '#2C3E50',
          paper: '#FDFBF7',
          ink: '#2B2B2B',
        }
      },
      fontFamily: {
        sans: ['"Pretendard"', '"Noto Sans KR"', 'sans-serif'],
      },
      boxShadow: {
        'cozy': '0 4px 12px rgba(92, 58, 33, 0.12)',
        'lifted': '0 16px 32px rgba(92, 58, 33, 0.22)',
        'inner-soft': 'inset 0 2px 6px rgba(0, 0, 0, 0.08)',
      }
    },
  },
  plugins: [],
}
