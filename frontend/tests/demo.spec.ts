import { test, expect } from '@playwright/test';
import { readFileSync, mkdirSync } from 'node:fs';
import { resolve } from 'node:path';

test('real browser → session → incident → worker → evidence → reload', async ({ page }) => {
  const login = JSON.parse(readFileSync(resolve('../.local/demo/login.json'), 'utf8'));
  const errors: string[] = [];
  page.on('pageerror', error => errors.push(error.message));
  await expect.poll(async () => {
    try { return (await page.request.get('/api/health', { timeout: 2000 })).status(); }
    catch { return 0; }
  }, { timeout: 45000 }).toBe(200);
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Đăng nhập', exact: true })).toBeVisible();
  await page.getByLabel('Email', { exact: true }).fill(login.email);
  await page.getByLabel('Mật khẩu', { exact: true }).fill(login.password);
  await page.getByRole('button', { name: 'Mở bàn điều tra' }).click();
  await expect(page.getByRole('heading', { name: 'Bàn điều tra sự cố' })).toBeVisible();
  const description = `Kiểm tra trình duyệt ${Date.now()}`;
  await page.getByLabel('Biểu hiện', { exact: true }).fill(description);
  await page.getByRole('button', { name: '+ Tạo sự cố', exact: true }).click();
  await expect(page.locator('.incident-heading')).toContainText(description);
  const live = process.env.DEMO_TEST_LLM === '1' || process.env.DEMO_TEST_GROQ === '1';
  await page.getByRole('combobox', { name: 'Chế độ', exact: true }).selectOption(live ? 'record' : 'snapshot');
  await page.getByRole('button', { name: 'Bắt đầu điều tra' }).click();
  await expect(page.locator('.incident-heading .status')).toHaveAttribute('title', /completed|partial/, { timeout: 330000 });
  await expect(page.getByRole('heading', { name: /Tín hiệu tương quan/ })).toBeVisible();
  await expect(page.getByRole('row').filter({ has: page.getByRole('rowheader', { name: 'payment', exact: true }) }).locator('td').nth(2)).toHaveText('1500');
  if (live) {
    await expect(page.getByRole('heading', { name: 'Kết luận', exact: true })).toBeVisible();
    await page.getByText('Model theo vai trò', { exact: true }).click();
    await expect(page.locator('.progress-details')).toContainText('coordinator: gemini /');
    await expect(page.locator('.progress-details')).toContainText('synthesizer: openrouter / nvidia/nemotron-3.5-super-vl:free');
    const recordId = await page.locator('.history code').innerText();
    const recorded = await (await page.request.get(`/api/investigations/${recordId}/report`)).json();
    expect(recorded.gaps.some((gap: string) => /^(openrouter|gemini|groq)_/.test(gap) ||
      ['quota_exhausted', 'payment_required', 'report_schema_invalid', 'agent_output_invalid'].includes(gap))).toBe(false);
    const before = await page.locator('.report .claim').allTextContents();
    await page.getByRole('button', { name: 'Dùng ID cho replay' }).click();
    await page.getByRole('button', { name: 'Bắt đầu điều tra' }).click();
    await expect(page.locator('.history code')).not.toHaveText(recordId);
    await expect(page.locator('.incident-heading .status')).toHaveAttribute('title', /completed|partial/, { timeout: 330000 });
    await expect(page.getByRole('heading', { name: 'Kết luận', exact: true })).toBeVisible();
    await expect(page.locator('.mode-badge')).toContainText('ĐANG PHÁT LẠI');
    await expect.poll(() => page.locator('.report .claim').allTextContents()).toEqual(before);
    await expect(page.locator('.progress-details .kpis')).toContainText('· 0 token');
  }
  await page.locator('.cell-button:enabled').first().click();
  await expect(page.getByRole('dialog')).toBeVisible();
  await expect(page.locator('.drawer pre')).toContainText('jaeger_snapshot');
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog')).toBeHidden();
  mkdirSync(resolve('../.local/browser'), { recursive: true });
  await page.screenshot({ path: resolve('../.local/browser/desktop.png'), fullPage: true });
  await page.reload();
  await page.getByRole('button').filter({ hasText: description }).click();
  await expect(page.getByRole('heading', { name: /Tín hiệu tương quan/ })).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({ path: resolve('../.local/browser/mobile.png'), fullPage: true });
  expect(errors).toEqual([]);
  await page.getByRole('button', { name: 'Đăng xuất' }).click();
  await expect(page.getByRole('heading', { name: 'Đăng nhập', exact: true })).toBeVisible();
});
