import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'

// https://vite.dev/config/
export default defineConfig(({ mode }) => ({
  plugins: [react()],
  server: {
    proxy: {
      '/dev-backend': {
        target: loadEnv(mode, process.cwd()).VITE_API_BASE_URL || 'https://zuxter-backend.onrender.com',
        changeOrigin: true,
        rewrite: path => path.slice('/dev-backend'.length),
      },
    },
  },
}))
