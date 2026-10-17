import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';

// https://vitejs.dev/config/
export default defineConfig({
  base: './',
  plugins: [
    react(),
    tailwindcss(),
  ],
  server: {
    port: 5188,
    strictPort: true,
    host: true,
  },
  preview: {
    port: 5188,
    strictPort: true,
    host: true,
  },
});
