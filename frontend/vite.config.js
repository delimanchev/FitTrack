import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '');
  return {
    plugins: [react()],
    server: {
      proxy: {
        '/api': {
          target: env.FITTRACK_GATEWAY_URL || 'http://localhost:8080',
          changeOrigin: true,
        },
      },
    },
  };
});
