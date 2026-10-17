import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';
import { resolve } from 'path';

// client/ 를 루트로 빌드 → dist/. 3D 게임(play.html, game.js)은 public/ 에서 그대로 복사됨.
export default defineConfig({
  root: 'client',
  base: './',
  publicDir: resolve(__dirname, 'public'),
  plugins: [react(), tailwindcss()],
  build: {
    outDir: resolve(__dirname, 'frontend_build'),
    emptyOutDir: true,
    rollupOptions: { input: { main: resolve(__dirname, 'client/index.html'), teacher: resolve(__dirname, 'client/teacher.html') } },
  },
  server: {
    port: 5173,
    proxy: {
      '/api': 'http://localhost:3000',
      '/vendor': 'http://localhost:3000',
      '/socket.io': { target: 'http://localhost:3000', ws: true },
    },
  },
});
