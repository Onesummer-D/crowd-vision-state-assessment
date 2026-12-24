import { defineConfig } from 'vitest/config'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
  base: './',
  build: {
    chunkSizeWarningLimit: 1500,
  },
  test: {
    environment: 'jsdom',
    globals: true,
    // Vitest 默认 fixture 模式：保留 W1 全部回归语义；HTTP provider 用例自行覆盖。
    setupFiles: ['./src/__tests__/setup.ts'],
  },
})
