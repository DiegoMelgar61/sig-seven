/// <reference types="vitest/config" />
import vue from '@vitejs/plugin-vue';
import { defineConfig, loadEnv } from 'vite';

// En desarrollo el navegador llama a /api del mismo origen y Vite lo reenvía a Django: no hace falta CORS
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, '.', 'SIG_');
  const backend = env.SIG_BACKEND_ORIGIN || 'http://127.0.0.1:8000';
  // Sin changeOrigin: Django recibe el host del frontend y arma los enlaces de paginación en el mismo origen
  const proxy = { target: backend, changeOrigin: false };
  // /admin y sus estáticos se sirven en el mismo origen: la sesión y el CSRF de Django no cruzan dominios
  const routes = { '/api': proxy, '/admin': proxy, '/static': proxy };
  return {
    plugins: [vue()],
    server: { host: '127.0.0.1', port: 5173, strictPort: true, proxy: routes },
    preview: { host: '127.0.0.1', port: 4173, proxy: routes },
    test: { environment: 'jsdom', include: ['tests/**/*.test.ts'] },
  };
});
