/// <reference types="vitest/config" />
import vue from '@vitejs/plugin-vue';
import { defineConfig, loadEnv } from 'vite';

// En desarrollo el navegador llama a /api del mismo origen y Vite lo reenvía a Django: no hace falta CORS
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, '.', 'SIG_');
  const backend = env.SIG_BACKEND_ORIGIN || 'http://127.0.0.1:8000';
  // Sin changeOrigin: Django recibe el host del frontend y arma los enlaces de paginación en el mismo origen
  const proxy = { target: backend, changeOrigin: false };
  return {
    plugins: [vue()],
    server: { host: '127.0.0.1', port: 5173, strictPort: true, proxy: { '/api': proxy, '/admin': proxy } },
    preview: { host: '127.0.0.1', port: 4173, proxy: { '/api': proxy, '/admin': proxy } },
    test: { environment: 'jsdom', include: ['tests/**/*.test.ts'] },
  };
});
