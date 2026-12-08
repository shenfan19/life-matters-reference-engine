// regression-pages.spec.ts — the pages of a project (ADR 0170): a page opens beside the main one and the two swap,
// a plugin works beside a view, the choice comes back after a reload, and each project chooses its own pages from a
// menu grouped by kind.

import { test, expect, type Page } from '@playwright/test';
import { waitForTree } from './helpers';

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

  // a new project shows the model library on the left of the main page, where the model tree was
  await expect(project.getByTestId('page-beside-library')).toBeVisible();
  await expect(project.getByTestId('page-area')).toHaveAttribute('data-side-at', 'left');
  await project.getByTestId('page-side-flip').click();
  await expect(project.getByTestId('page-area')).toHaveAttribute('data-side-at', 'right');

  // Overview is the main page; Simulation opens beside it from its button's menu
  await project.getByTestId('center-tab-intro').click();
  await project.getByTestId('rail-slot-simulation').click({ button: 'right' });
  await page.getByTestId('rail-beside-simulation').click();
  await expect(project.getByTestId('page-beside-simulation')).toBeVisible();
  await expect(project.getByTestId('center-tab-simulation')).toHaveAttribute('data-beside', 'true');
  await expect(project.getByTestId('center-tab-intro')).toHaveAttribute('aria-pressed', 'true');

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

test('each project chooses its own pages from a menu grouped by kind', async ({ page }) => {
  test.setTimeout(240_000);
  await page.goto('/');
  await waitForTree(page);
  await page.evaluate(() => localStorage.clear());
  await page.reload();
  await waitForTree(page);
  const first = await firstProject(page);
  await expect(first.getByTestId('plugin-rail-ve_graph')).toBeVisible({ timeout: 60_000 });

  // the pages menu lists the built-in views and the plugins under their groups
  await first.getByTestId('view-rail-pages').click();
  const menu = page.locator('.ant-dropdown:visible');
  await expect(menu.locator('.ant-dropdown-menu-item-group-title')).toHaveText([/basic|基本/i, /models|模型/i, /analysis|分析/i, /export|导出/i]);
  await page.getByTestId('rail-menu-ve_graph').click();
  await expect(first.getByTestId('plugin-rail-ve_graph')).toHaveCount(0);
  await page.keyboard.press('Escape');

  // a button hidden from its own menu goes too
  await first.getByTestId('rail-slot-optimization').click({ button: 'right' });
  await page.getByTestId('rail-hide-optimization').click();
  await expect(first.getByTestId('center-tab-optimization')).toHaveCount(0);

  // a new project shows every page
  await page.getByTestId('project-new').click();
  const second = page.locator('[data-testid^="project-p"]:visible');
  await expect(second).toHaveCount(1);
  await expect(second.getByTestId('center-tab-optimization')).toBeVisible();
  await expect(second.getByTestId('plugin-rail-ve_graph')).toBeVisible({ timeout: 60_000 });

  // and the first project kept its choice
  await page.locator('[data-testid^="project-tab-"]').first().click();
  await expect(first.getByTestId('center-tab-optimization')).toHaveCount(0);
  await expect(first.getByTestId('plugin-rail-ve_graph')).toHaveCount(0);
});
