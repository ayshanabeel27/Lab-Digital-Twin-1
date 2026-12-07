import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'

// https://vite.dev/config/
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, '.', 'VITE_')
  const proxy = { '/api': env.VITE_DEV_API_TARGET || 'http://localhost:5000' }
  return {
    plugins: [react()],
    // In development and preview, /api requests go to the Flask backend.
    server: { proxy },
    preview: { proxy },
    build: {
      // The 3D page's chunk is mostly three.js (~1 MB) and is loaded only
      // when that page opens, so the default 500 kB warning is raised.
      chunkSizeWarningLimit: 1100,
    },
  }
})
