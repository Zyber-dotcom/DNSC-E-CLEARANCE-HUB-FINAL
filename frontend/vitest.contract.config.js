// Contract tests: the UI's own API layer and screens talking to a REAL running Hub (see docs/ui_vue.md).
import { defineConfig } from 'vitest/config'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
  test: {
    environment: 'node',
    environmentOptions: { happyDOM: { url: process.env.HUB_URL || 'http://127.0.0.1:5000' } }, // makes relative /api calls go to the Hub
    include: ['src/contract/**/*.test.js'],
    env: { VITE_USE_MOCK: 'false' },
    testTimeout: 40000,
    fileParallelism: false,
  },
})
