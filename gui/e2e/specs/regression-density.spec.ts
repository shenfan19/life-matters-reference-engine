// regression-density.spec.ts — the display style (ADR 0171): compact draws the rail as icons only and keeps its own
// font size, the choice comes back after a reload, and switching back finds the standard style as it was.

import { test, expect, type Page } from '@playwright/test';
import { waitForTree } from './helpers';

const rootFont = (page: Page) => page.locator('[data-density]').evaluate(e => getComputedStyle(e).fontSize);

test('the compact style is a setting that keeps its own font size and comes back after a reload', async ({ page }) => {
  test.setTimeout(180_000);
  await page.goto('/');
  await waitForTree(page);
  await page.evaluate(() => localStorage.clear());
  await page.reload();
  await waitForTree(page);
  await expect(page.locator('[data-density="standard"]')).toHaveCount(1);
  const standardFont = await rootFont(page);
  const railWide = (await page.getByTestId('view-rail').first().boundingBox())!.width;

  await page.locator('.anticon-setting').first().click();
  await page.getByTestId('settings-density').selectOption('compact');
  await expect(page.locator('[data-density="compact"]')).toHaveCount(1);
  expect(await rootFont(page)).toBe('14px');
  expect((await page.getByTestId('view-rail').first().boundingBox())!.width).toBeLessThan(railWide / 2);

  await page.reload();
  await waitForTree(page);
  await expect(page.locator('[data-density="compact"]')).toHaveCount(1);

  await page.locator('.anticon-setting').first().click();
  await page.getByTestId('settings-density').selectOption('standard');
  expect(await rootFont(page)).toBe(standardFont);
});
