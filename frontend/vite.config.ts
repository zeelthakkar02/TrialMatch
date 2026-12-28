import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    strictPort: true, // the API only trusts this exact address
    // The browser sees one website, so the login cookie works without CORS.
    proxy: { '/api': 'http://127.0.0.1:8010' },
  },
  test: { environment: 'jsdom', include: ['src/**/*.test.tsx'] },
})
