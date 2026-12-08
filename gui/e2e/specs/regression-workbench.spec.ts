// regression-workbench.spec.ts — projects as tabs (ADR 0169): each tab keeps its own model, tabs split into panes
// side by side, the layout and the models come back after a reload, and a project saved to a file opens again.

import { test, expect, type Page, type Locator } from '@playwright/test';
import fs from 'node:fs';
import { waitForTree } from './helpers';

const MODEL_A = 'test_fixtures/valid/test_valid_equation_condition.yaml';
const MODEL_B = 'test_fixtures/valid/test_valid_banister_v1_step_1h.yaml';

const tabs = (page: Page) => page.locator('[data-testid^="project-tab-"]');
const shownProjects = (page: Page) => page.locator('[data-testid^="project-p"]:visible');

async function pidOf(tab: Locator): Promise<string> {
  return (await tab.getAttribute('data-testid'))!.replace('project-tab-', '');
}

// Opens a model in the given project through its own model tree.
async function openModel(page: Page, pid: string, key: string) {
  const project = page.getByTestId(`project-${pid}`);
  const parts = key.split('/');
  for (let i = 1; i < parts.length; i++) {
    const folder = project.getByTestId(`model-tree-folder-${parts.slice(0, i).join('/')}`);
    const leafOrNext = project.getByTestId(i === parts.length - 1 ? `model-tree-leaf-${key}` : `model-tree-folder-${parts.slice(0, i + 1).join('/')}`);
    if (!(await leafOrNext.isVisible())) await folder.click();
  }
  await project.getByTestId(`model-tree-leaf-${key}`).click();
}

test('two projects keep their own models, split side by side and come back after a reload', async ({ page }) => {
  test.setTimeout(180_000);
  await page.goto('/');
  await waitForTree(page);
  await expect(tabs(page)).toHaveCount(1);
  const first = await pidOf(tabs(page).first());

  await openModel(page, first, MODEL_A);
  await expect(tabs(page).first()).toContainText(/equation|condition|thermostat/i, { timeout: 15_000 });
  const labelA = (await tabs(page).first().innerText()).trim();

  // a second project starts empty and opens another model
  await page.getByTestId('project-new').click();
  await expect(tabs(page)).toHaveCount(2);
  const second = await pidOf(tabs(page).nth(1));
  await expect(page.getByTestId(`project-${second}`)).toBeVisible();
  await expect(page.getByTestId(`project-${first}`)).toBeHidden();
  await waitForTree(page);
  await openModel(page, second, MODEL_B);
  await expect(tabs(page).nth(1)).not.toHaveText(labelA, { timeout: 15_000 });

  // the first project still has its own model
  await tabs(page).first().click();
  await expect(page.getByTestId(`project-${first}`)).toBeVisible();
  await expect(tabs(page).first()).toHaveText(labelA);

  // dragging the second tab onto the right edge of the pane splits it: both projects are shown
  // the drop zones appear once a drag has started, so the pointer is moved step by step
  const box = (await page.getByTestId(`project-${first}`).boundingBox())!;
  const tab = (await tabs(page).nth(1).boundingBox())!;
  await page.mouse.move(tab.x + tab.width / 2, tab.y + tab.height / 2);
  await page.mouse.down();
  await page.mouse.move(tab.x + tab.width / 2 + 20, tab.y + tab.height / 2 + 40, { steps: 5 });
  await page.mouse.move(box.x + box.width - 15, box.y + box.height / 2, { steps: 10 });
  await page.mouse.up();
  await expect(shownProjects(page)).toHaveCount(2);
  await expect(page.locator('[data-testid^="pane-gutter-"]')).toHaveCount(1);

  // a reload brings back both panes and both models
  await page.reload();
  await waitForTree(page);
  await expect(shownProjects(page)).toHaveCount(2);
  await expect(page.getByTestId(`project-tab-${first}`)).toHaveText(labelA, { timeout: 15_000 });
  await expect(page.getByTestId(`project-tab-${second}`)).not.toHaveText(labelA);
});

test('a project saved to a file opens again as a new tab, and a closed project is gone', async ({ page }) => {
  test.setTimeout(180_000);
  await page.goto('/');
  await waitForTree(page);
  const first = await pidOf(tabs(page).first());
  await openModel(page, first, MODEL_A);
  await expect(tabs(page).first()).toContainText(/equation|condition|thermostat/i, { timeout: 15_000 });
  const label = (await tabs(page).first().innerText()).trim();

  // save through the tab's menu
  await tabs(page).first().click({ button: 'right' });
  const downloading = page.waitForEvent('download');
  await page.getByRole('menuitem', { name: /save|保存/i }).click();
  const file = await (await downloading).path();
  const saved = JSON.parse(fs.readFileSync(file!, 'utf-8'));
  expect(saved.format).toBe('lm-project');
  expect(saved.sim_persist.selectedKey).toBe(MODEL_A);

  // open it: a new tab with the same model
  await page.locator('input[type="file"][accept=".json"]').setInputFiles(file!);
  await expect(tabs(page)).toHaveCount(2);
  const opened = await pidOf(tabs(page).nth(1));
  await expect(page.getByTestId(`project-${opened}`)).toBeVisible();
  await expect(page.getByTestId(`project-tab-${opened}`)).toHaveText(label, { timeout: 15_000 });

  // close it with the cross, after the confirmation
  await page.getByTestId(`project-tab-${opened}`).getByRole('button').click();
  await page.locator('.ant-modal-confirm-btns .ant-btn-dangerous').click();
  await expect(tabs(page)).toHaveCount(1);
  const left = await page.evaluate(pid => Object.keys(localStorage).filter(k => k.startsWith(`lm_p:${pid}:`)), opened);
  expect(left).toEqual([]);
});
