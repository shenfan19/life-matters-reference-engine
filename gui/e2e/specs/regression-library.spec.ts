// regression-library.spec.ts — the model library is a page of the project (ADR 0172): a star marks a favorite, the
// favorites are listed at the top of the library and in the model picker of every project, and the picker finds and
// opens any model by its title.

import { test, expect, type Page } from '@playwright/test';
import { waitForTree, libraryBeside } from './helpers';

const MODEL_A = 'test_fixtures/valid/test_valid_equation_condition.yaml';
const MODEL_B = 'test_fixtures/valid/test_valid_banister_v1_step_1h.yaml';

const shown = (page: Page) => page.locator('[data-testid^="project-p"]:visible');

async function openInLibrary(page: Page, key: string) {
  const project = shown(page);
  const parts = key.split('/');
  for (let i = 1; i < parts.length; i++) {
    const next = project.getByTestId(i === parts.length - 1 ? `model-tree-leaf-${key}` : `model-tree-folder-${parts.slice(0, i + 1).join('/')}`);
    if (!(await next.isVisible())) await project.getByTestId(`model-tree-folder-${parts.slice(0, i).join('/')}`).click();
  }
  await project.getByTestId(`model-tree-leaf-${key}`).click();
}

test('a starred model is a favorite in the library and in the picker of every project', async ({ page }) => {
  test.setTimeout(240_000);
  await page.goto('/');
  await waitForTree(page);
  await page.evaluate(() => localStorage.clear());
  await page.reload();
  await waitForTree(page);
  await libraryBeside(page);

  // star a model in the library: it is listed under the favorites
  await openInLibrary(page, MODEL_A);
  await expect(shown(page).getByTestId('model-picker')).toContainText(/equation|condition|thermostat/i, { timeout: 15_000 });
  await shown(page).getByTestId(`model-tree-leaf-${MODEL_A}`).hover();
  await shown(page).getByTestId(`model-fav-${MODEL_A}`).click();
  await expect(shown(page).getByTestId(`model-favorite-row-${MODEL_A}`)).toBeVisible();

  // the picker finds another model by its title and opens it
  await shown(page).getByTestId('model-picker').click();
  await page.getByTestId('model-picker-search').fill('banister_v1_step_1h');
  await page.getByTestId(`model-picker-row-${MODEL_B}`).click();
  await expect(shown(page).getByTestId('model-picker')).toContainText(/banister/i, { timeout: 15_000 });

  // a new project opens on the library with the favorite at the top; a click opens it on its overview, and the
  // picker of that project lists it too
  await page.getByTestId('project-new').click();
  await expect(shown(page)).toHaveCount(1);
  await shown(page).getByTestId(`model-favorite-row-${MODEL_A}`).click();
  await expect(shown(page).getByTestId('model-picker')).toContainText(/equation|condition|thermostat/i, { timeout: 15_000 });
  await shown(page).getByTestId('model-picker').click();
  await expect(page.getByTestId(`model-picker-row-${MODEL_A}`)).toBeVisible();
  await page.keyboard.press('Escape');

  // the favorite stays after a reload, and the star takes it away
  await page.reload();
  await waitForTree(page);
  await shown(page).getByTestId('center-tab-library').click();
  await expect(shown(page).getByTestId(`model-favorite-row-${MODEL_A}`)).toBeVisible();
  await shown(page).getByTestId(`model-favorite-row-${MODEL_A}`).getByTestId(`model-fav-${MODEL_A}`).click();
  await expect(shown(page).getByTestId('model-favorites')).toHaveCount(0);
});
