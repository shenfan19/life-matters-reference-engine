// regression-composition.spec.ts — models selected together run as one (ADR 0174): Ctrl with a click makes a
// composition, the bar shows its members and the member each block of settings comes from, it runs, it comes back
// after a reload and from its link, Shift with a click selects a range, the multi-select switch shows checkboxes, and
// taking a member out leaves the single model.

import { test, expect, type Page } from '@playwright/test';
import { waitForTree, addPage, libraryBeside } from './helpers';

const DIR = 'test_fixtures/valid';
const A = `${DIR}/test_valid_equation_condition.yaml`;
const B = `${DIR}/test_valid_banister_v1_step_1h.yaml`;
const R1 = `${DIR}/test_valid_banister_v1_analytical.yaml`;
const R3 = `${DIR}/test_valid_banister_v1_step_1h.yaml`;

async function openFolder(page: Page) {
  if (!(await page.getByTestId(`model-tree-folder-${DIR}`).isVisible())) await page.getByTestId('model-tree-folder-test_fixtures').click();
  if (!(await page.getByTestId(`model-tree-leaf-${A}`).isVisible())) await page.getByTestId(`model-tree-folder-${DIR}`).click();
}

test('Ctrl with a click makes a composition that shows its sources, runs, and comes back', async ({ page }) => {
  test.setTimeout(240_000);
  await page.goto('/');
  await waitForTree(page);
  await page.evaluate(() => localStorage.clear());
  await page.reload();
  await waitForTree(page);
  await libraryBeside(page);
  await openFolder(page);

  await page.getByTestId(`model-tree-leaf-${A}`).click();
  await expect(page.getByTestId('model-picker')).toContainText('test_valid_equation_condition', { timeout: 15_000 });
  await page.getByTestId(`model-tree-leaf-${B}`).click({ modifiers: ['Control'] });
  const bar = page.getByTestId('composition-bar');
  await expect(bar).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId(`combo-member-${A}`)).toBeVisible();
  await expect(page.getByTestId(`combo-member-${B}`)).toBeVisible();
  await expect(page.getByTestId('model-picker')).toContainText('test_valid_equation_condition + test_valid_banister_v1_step_1h');
  // the simulation settings come from the first member, the plans from the only member that has them
  await expect(page.getByTestId('combo-source-simulation')).toContainText('test_valid_equation_condition');
  await expect(page.getByTestId('combo-source-plans')).toContainText('test_valid_banister_v1_step_1h');
  expect(new URL(page.url()).pathname).toBe('/composition/overview');
  expect(new URL(page.url()).searchParams.getAll('m')).toEqual([A, B]);

  // the plans come from nowhere: the source shows None and the link says so
  await page.getByTestId('combo-source-plans').click();
  await page.locator('.ant-select-item-option', { hasText: /^(None|无|無|Aucun)$/ }).click();
  await expect(page.getByTestId('combo-source-plans')).toContainText(/None|无|無|Aucun/);
  await expect.poll(() => new URL(page.url()).searchParams.get('plans')).toBe('');

  // it runs: the outputs of both members are drawn
  await addPage(page, 'simulation');
  await page.getByTestId('center-tab-simulation').click();
  await page.getByTestId('sim-run-button').click();
  await expect(page.getByTestId('sim-points-value')).toHaveText(/^[1-9]\d*$/, { timeout: 60_000 });

  // after a reload, and from its link in a fresh browser, the same composition opens
  const link = page.url();
  await page.reload();
  await waitForTree(page);
  await expect(page.getByTestId(`combo-member-${B}`)).toBeVisible({ timeout: 30_000 });
  await page.evaluate(() => localStorage.clear());
  await page.goto(link);
  await waitForTree(page);
  await expect(page.getByTestId(`combo-member-${A}`)).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId('combo-source-plans')).toContainText(/None|无|無|Aucun/);

  // taking a member out leaves the other one, as a single model
  await page.getByTestId(`combo-remove-${B}`).click();
  await expect(page.getByTestId('composition-bar')).toHaveCount(0);
  await expect(page.getByTestId('model-picker')).toContainText('test_valid_equation_condition');
});

test('Shift with a click selects a range, and the switch shows checkboxes', async ({ page }) => {
  test.setTimeout(240_000);
  await page.goto('/');
  await waitForTree(page);
  await page.evaluate(() => localStorage.clear());
  await page.reload();
  await waitForTree(page);
  await libraryBeside(page);
  await openFolder(page);

  await page.getByTestId(`model-tree-leaf-${R1}`).click();
  await page.getByTestId(`model-tree-leaf-${R3}`).click({ modifiers: ['Shift'] });
  await expect(page.locator('[data-testid^="combo-member-"]')).toHaveCount(3, { timeout: 30_000 });

  // with the switch on, every model has a checkbox, and ticking one adds it
  await page.getByTestId('model-tree-pick-many').click();
  await page.getByTestId(`model-tree-check-${A}`).click();
  await expect(page.locator('[data-testid^="combo-member-"]')).toHaveCount(4, { timeout: 30_000 });
  await expect(page.getByTestId(`model-tree-check-${A}`)).toBeChecked();
});
