import assert from 'node:assert/strict';
import { test } from 'node:test';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { request } from 'node:http';
import { startLocalServer } from '../server.mjs';

test('HTTP serves local UI, isolates session cookies, validates origin, host, JSON and routes', async (t) => {
  const dir = mkdtempSync(join(tmpdir(), 'fido-http-test-'));
  const app = await startLocalServer({ port: 0, dataFile: join(dir, 'credentials.json') });
  t.after(async () => { await app.close(); rmSync(dir, { recursive: true, force: true }); });
  const get = await fetch(`${app.origin}/api/status`);
  assert.equal(get.status, 200);
  assert.match(get.headers.get('set-cookie'), /HttpOnly; SameSite=Strict/);
  assert.equal(get.headers.get('access-control-allow-origin'), null);
  const cookie = get.headers.get('set-cookie').split(';')[0];
  const post = (path, body, headers = {}) => fetch(`${app.origin}${path}`, { method: 'POST',
    headers: { origin: app.origin, 'content-type': 'application/json', cookie, ...headers }, body: JSON.stringify(body) });
  const r = await post('/api/register/options', { username: 'http-test', uv: 'discouraged' });
  assert.equal(r.status, 200); assert.ok((await r.json()).options.challenge);
  assert.equal((await post('/api/cancel', {}, { origin: 'http://evil.example' })).status, 403);
  assert.equal((await post('/api/cancel', {}, { 'content-type': 'text/plain' })).status, 415);
  const badHost = await new Promise((ok, reject) => {
    const req = request(app.origin, { headers: { host: 'evil.example' } }, (res) => { res.resume(); ok(res.statusCode); });
    req.on('error', reject); req.end();
  });
  assert.equal(badHost, 403);
  assert.equal((await post('/api/unknown', {})).status, 404);
  const malformed = await fetch(`${app.origin}/api/cancel`, { method: 'POST', headers: { origin: app.origin, 'content-type': 'application/json', cookie }, body: '{bad' });
  assert.equal(malformed.status, 400);
  const ui = await fetch(app.origin);
  assert.equal(ui.status, 200);
  assert.match(await ui.text(), /FIDO/);
  assert.match(ui.headers.get('content-security-policy'), /default-src 'self'/);
  assert.equal((await fetch(`${app.origin}/vendor/webauthn.js`)).status, 200);
  assert.equal((await fetch(`${app.origin}/service.mjs`)).status, 404);
});

test('rejects a second writer on a different port and releases its data lock on shutdown', async (t) => {
  const dir = mkdtempSync(join(tmpdir(), 'fido-lock-test-'));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  const dataFile = join(dir, 'credentials.json');
  const first = await startLocalServer({ port: 0, dataFile });
  let unexpected;
  try {
    await assert.rejects(async () => { unexpected = await startLocalServer({ port: 0, dataFile }); }, /数据文件.*使用/);
  } finally { await first.close(); if (unexpected) await unexpected.close(); }
  const second = await startLocalServer({ port: 0, dataFile });
  await second.close();
});
