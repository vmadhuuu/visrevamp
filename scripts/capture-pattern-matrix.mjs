import { chromium } from '../frontend/node_modules/playwright/index.mjs';
import { mkdir } from 'node:fs/promises';

const browser = await chromium.launch({ headless: true });
const region = 'biodivtab:region:2e3d0a937b9a:da19ea412737c9';
const folder = 'docs/screenshots/pattern-matrix';
await mkdir(folder, { recursive: true });
for (const [width, height] of [[1366, 768], [1440, 900]]) {
  const page = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: 1 });
  await page.goto(`http://127.0.0.1:5177/boundary-editor?dataset=biodivtab&region=${encodeURIComponent(region)}`);
  await page.getByTestId('annotation-pattern-matrix').waitFor({ timeout: 60000 });
  await page.getByTestId('entity-diagnosis').waitFor({ timeout: 60000 });
  const observed = await page.evaluate(() => ({
    dots: [...document.querySelectorAll('[data-testid="pattern-dot"]')].map(dot => ({ count: Number(dot.getAttribute('data-count')), ids: dot.getAttribute('data-case-ids')?.split(' ') ?? [], label: dot.getAttribute('aria-label'), diameter: Number(dot.getAttribute('data-diameter')) })),
    rows: [...document.querySelectorAll('[data-testid="pattern-matrix-row"]')].map(row => row.textContent?.trim()),
    source: document.querySelector('[data-testid="source-diagnosis"]')?.getAttribute('data-selected-case-id'),
    diagnosis: document.querySelector('[data-testid="entity-diagnosis"]')?.getAttribute('data-selected-case-id'),
  }));
  if (observed.dots.reduce((sum, dot) => sum + dot.count, 0) !== 52 || observed.dots.some(dot => dot.count !== dot.ids.length)) throw new Error(`Matrix count mismatch: ${JSON.stringify(observed)}`);
  await page.screenshot({ path: `${folder}/01-overview-${width}x${height}.png` });
  const dot = page.getByRole('button', { name: /^phylum × Mollusca/i });
  const exactIds = (await dot.getAttribute('data-case-ids')).split(' ');
  await dot.click();
  const linked = await page.evaluate(() => ({
    source: document.querySelector('[data-testid="source-diagnosis"]')?.getAttribute('data-selected-case-id'),
    diagnosis: document.querySelector('[data-testid="entity-diagnosis"]')?.getAttribute('data-selected-case-id'),
    filter: document.querySelector('[data-testid="source-filter-stepper"]')?.textContent?.trim(),
  }));
  if (!exactIds.includes(linked.source) || linked.source !== linked.diagnosis) throw new Error(`Linked selection mismatch: ${JSON.stringify(linked)}`);
  await page.screenshot({ path: `${folder}/02-linked-${width}x${height}.png` });
  await page.getByRole('button', { name: 'Search', exact: true }).click();
  await page.getByLabel('Search for an entity').fill('Q130914');
  await page.getByRole('button', { name: 'Find entities' }).click();
  await page.getByRole('button', { name: 'Actinobacteria', exact: true }).waitFor({ timeout: 30000 });
  await page.getByRole('button', { name: 'Actinobacteria', exact: true }).click();
  if (!await page.getByTestId('entity-contrast').getByText('Actinobacteria').count()) throw new Error('URI-resolved comparison missing');
  await page.screenshot({ path: `${folder}/03-entity-contrast-${width}x${height}.png` });
  await page.getByRole('button', { name: 'Use this entity' }).click();
  await page.getByTestId(`spectrum-case-${linked.source}`).waitFor({ timeout: 60000 });
  await page.screenshot({ path: `${folder}/04-boundary-${width}x${height}.png` });
  console.log(JSON.stringify({ viewport: `${width}x${height}`, matrix: observed.rows, dots: observed.dots.map(({ count, label, diameter }) => ({ count, label, diameter })), linked, comparison: await page.getByTestId('entity-contrast').innerText() }, null, 2));
  await page.close();
}
await browser.close();
