import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// The finished site is served by Flask at /app/ (see app/ui.py) from app/vue_dist.
export default defineConfig({
  base: '/app/',
  plugins: [vue()],
  build: {
    outDir: '../app/vue_dist',
    emptyOutDir: true,
    assetsInlineLimit: 0, // never inline files as data: URIs; the Hub's Content-Security-Policy only allows self-hosted fonts
  },
  server: {
    // npm run dev talks to the Flask server (python run.py) on port 5000.
    proxy: { '/api': process.env.VITE_PROXY_TARGET || 'http://127.0.0.1:5000' },
  },
  test: { environment: 'happy-dom', env: { VITE_USE_MOCK: 'true' }, exclude: ['node_modules/**', 'src/contract/**'], testTimeout: 20000 },
})
