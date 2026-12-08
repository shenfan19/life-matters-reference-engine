// The view rail: the model editor is added to it when it opens from the model library, the buttons can be dragged
// into another order, and the order and the pages stay with the project after a reload (ADR 0163, 0170, 0173).

import { test, expect, type Page } from '@playwright/test';
import { waitForTree, addPage } from './helpers';

const order = (page: Page) => page.evaluate(() =>
  [...document.querySelectorAll('[data-testid^="rail-slot-"]')].map(e => e.getAttribute('data-testid')!.replace('rail-slot-', '')));

test('model editor from the library, drag to reorder, pages kept after a reload', async ({ page }) => {
  test.setTimeout(240_000);
  await page.goto('/');
  await waitForTree(page);
  await page.evaluate(() => localStorage.clear());
  await page.reload();
  await waitForTree(page);
  expect(await order(page)).toEqual(['library', 'intro']);

  // the edit button of the library opens the editor, whose button joins the rail; the library is beside it, and
  // the page that was beside comes back when the editor closes
  await addPage(page, 'simulation');
  await page.getByTestId('rail-slot-simulation').click({ button: 'right' });
  await page.getByTestId('rail-beside-simulation').click();
  await page.getByTestId('rail-slot-library').click({ button: 'right' });
  await page.getByTestId('rail-beside-library').click();
  await page.getByTestId('model-library-edit').click();
  await expect(page.getByTestId('view-rail-builder-close')).toBeVisible();
  expect(await order(page)).toEqual(['library', 'intro', 'simulation', 'builder']);
  await expect(page.getByTestId('center-tab-simulation')).toHaveAttribute('aria-disabled', 'true');
  await expect(page.getByTestId('page-beside-library')).toBeVisible();
  await page.getByTestId('view-rail-builder-close').click();
  await expect(page.getByTestId('view-rail-builder-close')).toHaveCount(0);
  await expect(page.getByTestId('page-beside-library')).toBeVisible();

  // drag Simulation above Overview
  await page.getByTestId('rail-slot-simulation').dragTo(page.getByTestId('rail-slot-intro'));
  expect((await order(page)).slice(0, 3)).toEqual(['library', 'simulation', 'intro']);
  await page.reload();
  await waitForTree(page);
  expect(await order(page)).toEqual(['library', 'simulation', 'intro', 'builder']);
});
