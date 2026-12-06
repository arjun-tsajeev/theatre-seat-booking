import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'

// In local dev (npm run dev) /api calls are forwarded to the backend.
// The backend address comes from frontend/.env (see .env.example).
// In Docker, nginx does the same job instead (see nginx.conf).
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  return {
    plugins: [react()],
    server: {
      port: Number(env.DEV_PORT || 5173),
      proxy: {
        '/api': env.API_PROXY_TARGET || 'http://localhost:8000',
      },
    },
  }
})
