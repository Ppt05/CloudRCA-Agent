import { defineConfig } from '@playwright/test';
export default defineConfig({
  testDir: './tests', workers: 1, timeout: 360000,
  outputDir: '../.local/playwright',
  use: { baseURL: 'http://127.0.0.1:3000', channel: 'msedge', headless: true, viewport: { width: 1440, height: 1000 }, trace: 'off', actionTimeout: 15000 },
});
