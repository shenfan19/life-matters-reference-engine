// regression-editor.spec.ts — the model editor shows the models selected (ADR 0175): one card for a model, a card for
// each member of a composition; the compose button of the library opens it on the models selected; and the model
// picker lists the compositions the project opened, which come back with the sources they were last used with; a
// selection made one model at a time is one entry, its first model included, until a run or an edit uses it; an entry
// that was there before is kept; and an entry is taken out by its cross.

import { test, expect, type Page } from '@playwright/test';
import { waitForTree, addPage } from './helpers';

const DIR = 'test_fixtures/valid';
const A = `${DIR}/test_valid_equation_condition.yaml`;
const B = `${DIR}/test_valid_banister_v1_step_1h.yaml`;
const C = `${DIR}/test_valid_banister_v1_analytical.yaml`;
const AB = `composition/${[A, B].sort().join('|')}`;
const ABC = `composition/${[A, B, C].sort().join('|')}`;

async function openFolder(page: Page) {
  if (!(await page.getByTestId(`model-tree-folder-${DIR}`).isVisible())) await page.getByTestId('model-tree-folder-test_fixtures').click();
  if (!(await page.getByTestId(`model-tree-leaf-${A}`).isVisible())) await page.getByTestId(`model-tree-folder-${DIR}`).click();
}

test('the editor shows the selection, the library composes, the picker brings a composition back', async ({ page }) => {
  test.setTimeout(240_000);
  await page.goto('/');
  await waitForTree(page);
  await page.evaluate(() => localStorage.clear());
  await page.reload();
  await waitForTree(page);

  // a new project opens on the library; a click opens the model, and the editor shows it with no list of its own
  await openFolder(page);
  await page.getByTestId(`model-tree-leaf-${A}`).click();
  await expect(page.getByTestId('model-picker')).toContainText('test_valid_equation_condition', { timeout: 15_000 });
  await addPage(page, 'builder');
  await page.getByTestId('view-rail-builder').click();
  await expect(page.getByTestId(`editor-card-${A}`)).toBeVisible({ timeout: 15_000 });
  await expect(page.locator('[data-testid^="editor-card-"]')).toHaveCount(1);

  // Ctrl with a click in the library selects a second model; the compose button opens the editor on both
  await page.getByTestId('center-tab-library').click();
  await expect(page.getByTestId('model-library-compose')).toHaveCount(0);
  await page.getByTestId(`model-tree-leaf-${B}`).click({ modifiers: ['Control'] });
  await page.getByTestId('model-library-compose').click();
  await expect(page.getByTestId('view-rail-builder')).toHaveAttribute('aria-pressed', 'true');
  await expect(page.getByTestId('composition-bar')).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId(`editor-card-${A}`)).toBeVisible({ timeout: 15_000 });
  await expect(page.getByTestId(`editor-card-${B}`)).toBeVisible({ timeout: 15_000 });

  // the plans come from none; the picker opens the single model and then the composition, with that source
  await page.getByTestId('combo-source-plans').click();
  await page.locator('.ant-select-item-option', { hasText: /^(None|无|無|Aucun)$/ }).click();
  await expect(page.getByTestId('combo-source-plans')).toContainText(/None|无|無|Aucun/);
  await page.getByTestId('model-picker').click();
  await page.getByTestId('model-picker-search').fill('equation_condition');
  await page.getByTestId(`model-picker-row-${A}`).click();
  await expect(page.getByTestId('composition-bar')).toHaveCount(0, { timeout: 15_000 });
  await expect(page.locator('[data-testid^="editor-card-"]')).toHaveCount(1);
  await page.getByTestId('model-picker').click();
  await page.getByTestId(`model-picker-row-${AB}`).click();
  await expect(page.getByTestId('composition-bar')).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId('combo-source-plans')).toContainText(/None|无|無|Aucun/);

  // the history stays with the project after a reload
  await page.reload();
  await waitForTree(page);
  await page.getByTestId('model-picker').click();
  await expect(page.getByTestId(`model-picker-row-${AB}`)).toBeVisible();
  await expect(page.getByTestId(`model-picker-row-${A}`)).toBeVisible();
});

test('models selected one at a time are one entry of the history, and its cross takes an entry out', async ({ page }) => {
  test.setTimeout(240_000);
  await page.goto('/');
  await waitForTree(page);
  await page.evaluate(() => localStorage.clear());
  await page.reload();
  await waitForTree(page);
  await openFolder(page);
  const rows = () => page.locator('[data-testid^="model-picker-row-"]');

  // A, then B and C with Ctrl: the history has A + B + C alone, the steps A and A + B are not kept
  await page.getByTestId(`model-tree-leaf-${A}`).click();
  await expect(page.getByTestId('model-picker')).toContainText('test_valid_equation_condition', { timeout: 15_000 });
  await page.getByTestId('center-tab-library').click();
  await page.getByTestId(`model-tree-leaf-${B}`).click({ modifiers: ['Control'] });
  await expect(page.getByTestId('model-library-compose')).toContainText('2', { timeout: 30_000 });
  await page.getByTestId(`model-tree-leaf-${C}`).click({ modifiers: ['Control'] });
  await expect(page.getByTestId('model-library-compose')).toContainText('3', { timeout: 30_000 });
  await page.getByTestId('center-tab-intro').click();
  await expect(page.locator('[data-testid^="combo-member-"]')).toHaveCount(3, { timeout: 30_000 });
  await page.getByTestId('model-picker').click();
  await expect(page.getByTestId(`model-picker-row-${ABC}`)).toBeVisible();
  await expect(rows()).toHaveCount(1);
  await page.keyboard.press('Escape');

  // an edit uses the selection: taking C out with Ctrl then makes an entry of its own
  await page.getByTestId('combo-source-plans').click();
  await page.locator('.ant-select-item-option', { hasText: /^(None|无|無|Aucun)$/ }).click();
  await expect(page.getByTestId('combo-source-plans')).toContainText(/None|无|無|Aucun/);
  await page.getByTestId('center-tab-library').click();
  await page.getByTestId(`model-tree-leaf-${C}`).click({ modifiers: ['Control'] });
  await expect(page.getByTestId('model-library-compose')).toContainText('2', { timeout: 30_000 });
  await page.getByTestId('center-tab-intro').click();
  await expect(page.locator('[data-testid^="combo-member-"]')).toHaveCount(2, { timeout: 30_000 });
  await page.getByTestId('model-picker').click();
  await expect(page.getByTestId(`model-picker-row-${AB}`)).toBeVisible();
  await expect(page.getByTestId(`model-picker-row-${ABC}`)).toBeVisible();

  // the cross takes an entry out, and it stays out after a reload
  await page.getByTestId(`model-picker-forget-${ABC}`).click();
  await expect(page.getByTestId(`model-picker-row-${ABC}`)).toHaveCount(0);
  await expect(page.getByTestId(`model-picker-row-${AB}`)).toBeVisible();
  await page.keyboard.press('Escape');
  await page.reload();
  await waitForTree(page);
  await page.getByTestId('model-picker').click();
  await expect(page.getByTestId(`model-picker-row-${AB}`)).toBeVisible();
  await expect(page.getByTestId(`model-picker-row-${ABC}`)).toHaveCount(0);

  // a selection that starts from an entry the history had keeps that entry: A + B opened from the picker, then C
  // with Ctrl, leaves both
  await page.getByTestId(`model-picker-row-${AB}`).click();
  await expect(page.locator('[data-testid^="combo-member-"]')).toHaveCount(2, { timeout: 30_000 });
  await page.getByTestId('center-tab-library').click();
  await openFolder(page);
  await page.getByTestId(`model-tree-leaf-${C}`).click({ modifiers: ['Control'] });
  await expect(page.getByTestId('model-library-compose')).toContainText('3', { timeout: 30_000 });
  await page.getByTestId('center-tab-intro').click();
  await page.getByTestId('model-picker').click();
  await expect(page.getByTestId(`model-picker-row-${ABC}`)).toBeVisible();
  await expect(page.getByTestId(`model-picker-row-${AB}`)).toBeVisible();
});
