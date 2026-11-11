import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';
import { resolve } from 'path';

// client/ 를 루트로 빌드 → frontend_build/. 3D 게임(play.html, js/)은 public/ 에서 그대로 복사됨.
// public/ 이 편집 원본이다. 고친 뒤 다시 빌드해 frontend_build/ 사본을 맞춘다(tests/test_edu_runner_build_copy.py).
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
