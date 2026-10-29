import { chromium } from '../frontend/node_modules/playwright/index.mjs';

const browser = await chromium.launch({ headless: true });
const page = await browser.newPage({ viewport: { width: 1366, height: 768 }, deviceScaleFactor: 1 });
const region = 'biodivtab:region:2e3d0a937b9a:da19ea412737c9';
await page.goto(`http://127.0.0.1:5177/boundary-editor?dataset=biodivtab&region=${encodeURIComponent(region)}`);
await page.getByTestId('context-lanes').waitFor({ timeout: 60000 });
await page.getByTestId('entity-diagnosis').waitFor({ timeout: 60000 });
const folder = 'docs/screenshots/context-lanes';
await page.screenshot({ path: `${folder}/01-discover-1366x768.png` });
await page.getByLabel('Search for an entity').fill('Q130914');
await page.getByRole('button', { name: 'Search', exact: true }).click();
await page.getByRole('button', { name: 'Actinobacteria', exact: true }).waitFor({ timeout: 30000 });
await page.getByRole('button', { name: 'Actinobacteria', exact: true }).click();
await page.waitForTimeout(200);
await page.screenshot({ path: `${folder}/02-compare-1366x768.png` });
await page.getByRole('button', { name: 'Use alternative' }).click();
await page.getByText('Change to target 21').waitFor({ timeout: 60000 });
await page.screenshot({ path: `${folder}/03-teach-1366x768.png` });
const phylumLane = page.getByTestId('context-lane').nth(1);
await phylumLane.locator('button[aria-label^="Inspect "]').first().click();
await Promise.all([
  page.waitForResponse(response => response.url().includes('/api/boundary-proposals') && response.request().method() === 'POST'),
  page.getByRole('button', { name: 'Use as supporting example' }).click(),
]);
await page.waitForTimeout(350);
await page.screenshot({ path: `${folder}/04-support-1366x768.png` });
const classLane = page.getByTestId('context-lane').first();
await classLane.locator('button').first().click();
await page.waitForTimeout(200);
await page.screenshot({ path: `${folder}/05-linked-class-1366x768.png` });
await Promise.all([
  page.waitForResponse(response => response.url().includes('/api/boundary-proposals') && response.request().method() === 'POST'),
  page.getByLabel('Source-header scope').selectOption('phylum'),
]);
await page.waitForTimeout(350);
await page.screenshot({ path: `${folder}/06-scoped-1366x768.png` });
await page.getByRole('button', { name: 'Inspect consequences' }).click();
await page.screenshot({ path: `${folder}/07-impact-1366x768.png` });
const data = await page.evaluate(() => ({
  lanes: [...document.querySelectorAll('[data-testid="context-lane"]')].map(x => x.textContent?.trim()),
  sourceCase: document.querySelector('[data-testid="source-diagnosis"]')?.getAttribute('data-selected-case-id'),
  diagnosisCase: document.querySelector('[data-testid="entity-diagnosis"]')?.getAttribute('data-selected-case-id'),
  impact: document.querySelector('[data-testid="consequence-diff-panel"]')?.textContent?.slice(0, 700),
}));
console.log(JSON.stringify(data, null, 2));
await browser.close();
