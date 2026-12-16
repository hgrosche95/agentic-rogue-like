import { defineConfig } from 'vitest/config'

// Unit tests for the frontend's plain logic (src/**/*.test.ts). happy-dom
// stands in for the browser, so modules that keep things in localStorage
// (records, threat level, hints) run as they do in the page.
export default defineConfig({
  test: {
    environment: 'happy-dom',
    include: ['src/**/*.test.ts'],
  },
})
