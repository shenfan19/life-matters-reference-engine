// regression-pages.spec.ts — the pages of a project (ADR 0170, 0173): a page opens beside the main one and the two
// swap, a plugin works beside a view, the choice comes back after a reload, and each project adds its own pages from
// the plugin library and removes them from the rail.

import { test, expect, type Page } from '@playwright/test';
import { waitForTree, addPage } from './helpers';

const firstProject = async (page: Page) => {
  const id = (await page.locator('[data-testid^="project-tab-"]').first().getAttribute('data-testid'))!.replace('project-tab-', '');
  return page.getByTestId(`project-${id}`);
};

test('a page opens beside the main one, the two swap, and the choice comes back after a reload', async ({ page }) => {
  test.setTimeout(240_000);
  await page.goto('/');
  await waitForTree(page);
  await page.evaluate(() => localStorage.clear());
  await page.reload();
  await waitForTree(page);
  const project = await firstProject(page);

  // a new project shows one page, the model library, with nothing beside it
  await expect(project.getByTestId('center-tab-library')).toHaveAttribute('aria-pressed', 'true');
  await expect(project.locator('[data-testid^="page-beside-"]')).toHaveCount(0);

  // Overview is the main page; Simulation, added from the library, opens beside it from its button's menu
  await addPage(page, 'simulation');
  await addPage(page, 've_graph');
  await project.getByTestId('center-tab-intro').click();
  await project.getByTestId('rail-slot-simulation').click({ button: 'right' });
  await page.getByTestId('rail-beside-simulation').click();
  await expect(project.getByTestId('page-beside-simulation')).toBeVisible();
  await expect(project.getByTestId('center-tab-simulation')).toHaveAttribute('data-beside', 'true');
  await expect(project.getByTestId('center-tab-intro')).toHaveAttribute('aria-pressed', 'true');
  // the page beside moves to the other side
  await expect(project.getByTestId('page-area')).toHaveAttribute('data-side-at', 'right');
  await project.getByTestId('page-side-flip').click();
  await expect(project.getByTestId('page-area')).toHaveAttribute('data-side-at', 'left');
  await project.getByTestId('page-side-flip').click();

  // the swap button puts Simulation on the main page and Overview beside it
  await project.getByTestId('page-swap').click();
  await expect(project.getByTestId('page-beside-intro')).toBeVisible();
  await expect(project.getByTestId('center-tab-simulation')).toHaveAttribute('aria-pressed', 'true');

  // clicking the button of the page beside swaps as well
  await project.getByTestId('center-tab-intro').click();
  await expect(project.getByTestId('page-beside-simulation')).toBeVisible();

  // a plugin beside a view: the plugin's page is in the side, the view stays on the main page
  await project.getByTestId('rail-slot-ve_graph').click({ button: 'right' });
  await page.getByTestId('rail-beside-ve_graph').click();
  await expect(project.getByTestId('page-beside-ve_graph').getByTestId('plugin-host-ve_graph')).toBeVisible({ timeout: 60_000 });
  await expect(project.getByTestId('page-main').getByTestId('plugin-host-ve_graph')).toHaveCount(0);

  // the line between them shares the width
  const before = (await project.getByTestId('page-main').boundingBox())!.width;
  const gutter = (await project.getByTestId('page-gutter').boundingBox())!;
  await page.mouse.move(gutter.x + 2, gutter.y + 100);
  await page.mouse.down();
  await page.mouse.move(gutter.x - 150, gutter.y + 100, { steps: 5 });
  await page.mouse.up();
  expect((await project.getByTestId('page-main').boundingBox())!.width).toBeLessThan(before - 100);

  // after a reload the same two pages are shown
  await page.reload();
  await waitForTree(page);
  const again = await firstProject(page);
  await expect(again.getByTestId('page-beside-ve_graph')).toBeVisible({ timeout: 60_000 });
  await expect(again.getByTestId('center-tab-intro')).toHaveAttribute('aria-pressed', 'true');

  // the cross closes the page beside
  await again.getByTestId('page-beside-close').click();
  await expect(again.locator('[data-testid^="page-beside-"]')).toHaveCount(0);
});

test('each project adds its own pages from the plugin library and removes them from the rail', async ({ page }) => {
  test.setTimeout(240_000);
  await page.goto('/');
  await waitForTree(page);
  await page.evaluate(() => localStorage.clear());
  await page.reload();
  await waitForTree(page);
  const first = await firstProject(page);
  const rail = (p: typeof first) => p.locator('[data-testid^="rail-slot-"]');

  // a new project has the model library and the overview
  await expect(rail(first)).toHaveCount(2);
  await expect(first.getByTestId('rail-slot-library')).toBeVisible();
  await expect(first.getByTestId('rail-slot-intro')).toBeVisible();

  // the plugin library lists the pages by group, and adds one to the end of the rail
  await first.getByTestId('view-rail-add').click();
  const library = page.getByTestId('plugin-library');
  await expect(library).toContainText(/basic|基本/i);
  await expect(library).toContainText(/models|模型/i);
  await expect(library).toContainText(/analysis|分析/i);
  await expect(library).toContainText(/export|导出/i);
  await expect(page.getByTestId('plugin-library-add-intro')).toBeDisabled();
  await page.getByTestId('plugin-library-add-ve_graph').click({ timeout: 60_000 });
  await expect(page.getByTestId('plugin-library-add-ve_graph')).toBeDisabled();
  await page.getByTestId('plugin-library-add-optimization').click();
  await page.keyboard.press('Escape');
  await expect(rail(first)).toHaveCount(4);
  await expect(first.getByTestId('plugin-rail-ve_graph')).toBeVisible();

  // a button removed from its own menu goes
  await first.getByTestId('rail-slot-optimization').click({ button: 'right' });
  await page.getByTestId('rail-remove-optimization').click();
  await expect(first.getByTestId('center-tab-optimization')).toHaveCount(0);

  // removing the main page shows the first page left on the rail
  await first.getByTestId('plugin-rail-ve_graph').click();
  await first.getByTestId('rail-slot-ve_graph').click({ button: 'right' });
  await page.getByTestId('rail-remove-ve_graph').click();
  await expect(first.getByTestId('plugin-host-ve_graph')).toHaveCount(0);
  await expect(first.getByTestId('center-tab-library')).toHaveAttribute('aria-pressed', 'true');

  // the model library can go too, and the last page stays
  await first.getByTestId('rail-slot-library').click({ button: 'right' });
  await page.getByTestId('rail-remove-library').click();
  await expect(first.locator('[data-testid^="page-beside-"]')).toHaveCount(0);
  await first.getByTestId('rail-slot-intro').click({ button: 'right' });
  await expect(page.locator('.ant-dropdown-menu-item-disabled').filter({ has: page.getByTestId('rail-remove-intro') })).toHaveCount(1);
  await page.keyboard.press('Escape');

  // a new project has the default pages, and the first project kept its own
  await page.getByTestId('project-new').click();
  const second = page.locator('[data-testid^="project-p"]:visible');
  await expect(second).toHaveCount(1);
  await expect(rail(second)).toHaveCount(2);
  await page.locator('[data-testid^="project-tab-"]').first().click();
  await expect(rail(first)).toHaveCount(1);

  // the menu of the empty strip restores the default pages
  await first.getByTestId('plugin-rail-end').click({ button: 'right' });
  await page.getByTestId('rail-menu-reset').click();
  await expect(rail(first)).toHaveCount(2);
});
