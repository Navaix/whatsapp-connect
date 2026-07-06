import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    // Dev proxy so the SPA can call the backend without CORS.
    proxy: {
      '/api': { target: 'http://localhost:8091', changeOrigin: true }
    }
  }
})
