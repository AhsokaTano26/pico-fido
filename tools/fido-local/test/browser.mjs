import assert from 'node:assert/strict';
import { mkdtempSync, readFileSync, rmSync, mkdirSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import { startLocalServer } from '../server.mjs';

// Separate browser profile + temporary database: never uses a physical security key.
let chromium;
try { ({ chromium } = await import(process.env.PLAYWRIGHT_MODULE ? pathToFileURL(resolve(process.env.PLAYWRIGHT_MODULE)).href : 'playwright')); }
catch { throw new Error('浏览器测试需要 Playwright。可临时安装 npm install --no-save --package-lock=false playwright，或设置 PLAYWRIGHT_MODULE 为已有 Playwright 模块路径。'); }
const dir = mkdtempSync(join(tmpdir(), 'fido-browser-test-'));
const app = await startLocalServer({ port: 0, dataFile: join(dir, 'credentials.json') });
let browser;
let page;
try {
  browser = await chromium.launch({ headless: true,
    ...(process.env.CHROMIUM_EXECUTABLE && { executablePath: process.env.CHROMIUM_EXECUTABLE }) });
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  page = await context.newPage();
  page.setDefaultTimeout(10000);
  const errors = [];
  const expectedWarnings = [];
  page.on('pageerror', (error) => errors.push(error.message));
  page.on('console', (message) => {
    if (message.type() === 'warning' && message.text().startsWith('publicKey.pubKeyCredParams is missing at least one of the default algorithm identifiers: ES256 and RS256.')) {
      expectedWarnings.push(message.text()); // This ESP32 test intentionally negotiates ES256 only.
    } else if (['error', 'warning'].includes(message.type())) errors.push(message.text());
  });
  const cdp = await context.newCDPSession(page);
  await cdp.send('WebAuthn.enable');
  const { authenticatorId } = await cdp.send('WebAuthn.addVirtualAuthenticator', { options: {
    protocol: 'ctap2', transport: 'usb', hasResidentKey: false, hasUserVerification: true,
    isUserVerified: true, automaticPresenceSimulation: true,
  } });
  await page.goto(app.origin);
  assert.equal(new URL(page.url()).origin, app.origin);
  assert.match(await page.title(), /FIDO 本地验证/);
  await page.getByText('WebAuthn · 可用', { exact: true }).waitFor();
  assert.equal(await page.evaluate(() => window.isSecureContext), true);
  assert.equal(await page.locator('#authenticate').isDisabled(), true);
  await page.locator('#register').click();
  await page.getByRole('heading', { name: '注册通过', exact: true }).waitFor();
  assert.equal(await page.locator('#credential-rows tr').count(), 1);
  await page.locator('#authenticate').click();
  await page.getByRole('heading', { name: '登录签名通过', exact: true }).waitFor();
  assert.equal(await page.locator('#up-value').innerText(), '已确认');
  assert.equal(await page.locator('#uv-value').innerText(), '未验证');
  assert.equal(await page.locator('#signature-value').innerText(), 'ES256 验签通过');
  await page.reload();
  await page.locator('#authenticate:not([disabled])').waitFor();
  await page.locator('input[value="required"]').check();
  await cdp.send('WebAuthn.setUserVerified', { authenticatorId, isUserVerified: true });
  await page.locator('#authenticate').click();
  await page.getByRole('heading', { name: '登录签名通过', exact: true }).waitFor();
  assert.equal(await page.locator('#uv-value').innerText(), '已验证');
  const screenshotDir = process.env.FIDO_SCREENSHOT_DIR;
  if (screenshotDir) mkdirSync(screenshotDir, { recursive: true });
  for (const [width, height] of [[1440, 1000], [1280, 800], [768, 1024], [390, 844], [320, 640]]) {
    await page.setViewportSize({ width, height });
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), true, `overflow at ${width}`);
    if (screenshotDir) await page.screenshot({ path: join(screenshotDir, `fido-${width}.png`), fullPage: true });
  }
  const downloadEvent = page.waitForEvent('download');
  await page.locator('#export').click();
  const download = await downloadEvent;
  const report = JSON.parse(readFileSync(await download.path(), 'utf8'));
  assert.equal(report.events.some((e) => e.result?.signatureVerified), true);
  assert.equal(JSON.stringify(report).includes('privateKey'), false);
  await cdp.send('WebAuthn.setAutomaticPresenceSimulation', { authenticatorId, enabled: false });
  await page.locator('#authenticate').click();
  await page.locator('#cancel').waitFor({ state: 'visible' });
  await page.locator('#cancel').click();
  await page.getByRole('heading', { name: '已取消', exact: true }).waitFor();
  await page.locator('#register:not([disabled])').waitFor();
  await page.locator('#username').fill('not-registered');
  assert.equal(await page.locator('#authenticate').isDisabled(), true);
  await page.locator('#username').fill('');
  assert.equal(await page.locator('#register').isDisabled(), true);
  assert.deepEqual(errors, []);
  console.log(`PASS: Chromium virtual USB CTAP2 registration → signed login → reload → UV → export → cancel; 5 viewports; no app console errors. Expected ES256-only compatibility warnings: ${expectedWarnings.length}. Screenshots: ${screenshotDir || 'not requested'}`);
} catch (error) {
  if (page) {
    console.error('Diagnostic events:', JSON.stringify(await page.evaluate(() => state.events)));
    console.error('Browser failure state:', await page.locator('body').innerText());
    await page.screenshot({ path: join(tmpdir(), 'fido-browser-failure.png'), fullPage: true });
  }
  throw error;
} finally {
  if (browser) await browser.close();
  await app.close();
  rmSync(dir, { recursive: true, force: true });
}
