import assert from 'node:assert/strict';
import { test } from 'node:test';
import { mkdtempSync, readFileSync, writeFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { createService } from '../service.mjs';
import { FileStore } from '../store.mjs';
import { authenticator } from './authenticator.mjs';

function setup(t) {
  const dir = mkdtempSync(join(tmpdir(), 'fido-local-test-'));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  const file = join(dir, 'credentials.json');
  let time = 1000;
  const store = new FileStore(file);
  const service = createService({ store, origin: 'http://localhost:3000', now: () => time });
  const key = authenticator();
  const begin = (kind, extra = {}) => service.begin({ sessionId: 'browser-a', username: 'test', uv: 'discouraged', kind, ...extra });
  const finish = (kind, pending, response, extra = {}) => service.finish({ sessionId: 'browser-a', kind, ceremonyId: pending.ceremonyId, response, ...extra });
  const register = async () => { const p = await begin('register'); return finish('register', p, key.registration(p.options)); };
  return { dir, file, store, service, key, begin, finish, register, advance: (ms) => { time += ms; } };
}

test('generates external USB options, verifies real registration and ES256 login, persists counter', async (t) => {
  const s = setup(t);
  const p = await s.begin('register');
  assert.equal(p.options.rp.id, 'localhost');
  assert.equal(p.options.authenticatorSelection.authenticatorAttachment, 'cross-platform');
  assert.equal(p.options.authenticatorSelection.userVerification, 'discouraged');
  assert.deepEqual(p.options.pubKeyCredParams.map((x) => x.alg), [-7]);
  const r = await s.finish('register', p, s.key.registration(p.options));
  assert.equal(r.verified, true); assert.equal(r.userPresent, true); assert.equal(r.userVerified, false);
  const a = await s.begin('authenticate');
  assert.deepEqual(a.options.allowCredentials[0].transports, ['usb']);
  const login = await s.finish('authenticate', a, s.key.assertion(a.options));
  assert.equal(login.signatureVerified, true); assert.equal(login.counter, 1);
  const reopened = createService({ store: new FileStore(s.file), origin: 'http://localhost:3000' });
  assert.equal(reopened.status().users[0].credentials[0].counter, 1);
  assert.equal(readFileSync(s.file, 'utf8').includes('privateKey'), false);
  assert.equal(JSON.stringify(reopened.status()).includes('publicKey'), false);
});

for (const [name, changes] of [
  ['origin', { origin: 'http://attacker.example' }], ['challenge', { challenge: 'wrong' }],
  ['RP ID', { rpID: 'attacker.example' }], ['user presence', { flags: 0x40 }],
]) test(`rejects registration with incorrect ${name}`, async (t) => {
  const s = setup(t); const p = await s.begin('register');
  await assert.rejects(s.finish('register', p, s.key.registration(p.options, changes)));
  assert.equal(s.service.status().users[0].credentials.length, 0);
});

for (const [name, changes] of [
  ['signature', { invalidSignature: true }], ['origin', { origin: 'http://evil.example' }],
  ['challenge', { challenge: 'wrong' }], ['RP ID', { rpID: 'evil.example' }],
  ['UP', { flags: 0 }], ['user handle', { userHandle: 'wrong-user' }],
]) test(`rejects authentication with incorrect ${name} and consumes its challenge`, async (t) => {
  const s = setup(t); await s.register(); const p = await s.begin('authenticate');
  await assert.rejects(s.finish('authenticate', p, s.key.assertion(p.options, changes)));
  await assert.rejects(s.finish('authenticate', p, s.key.assertion(p.options)));
  assert.equal(s.service.status().users[0].credentials[0].counter, 0);
});

test('UV required rejects touch alone but accepts signed UV result', async (t) => {
  const s = setup(t); await s.register();
  let p = await s.begin('authenticate', { uv: 'required' });
  assert.equal(p.options.userVerification, 'required');
  await assert.rejects(s.finish('authenticate', p, s.key.assertion(p.options)));
  p = await s.begin('authenticate', { uv: 'required' });
  const result = await s.finish('authenticate', p, s.key.assertion(p.options, { flags: 5 }));
  assert.equal(result.userVerified, true);
});

test('registration enforces UV required independently of browser request', async (t) => {
  const s = setup(t); const p = await s.begin('register', { uv: 'required' });
  await assert.rejects(s.finish('register', p, s.key.registration(p.options)));
});

test('rejects replay, expired, cancelled and wrong-session ceremonies', async (t) => {
  const s = setup(t); await s.register();
  const p = await s.begin('authenticate'); const response = s.key.assertion(p.options);
  await assert.rejects(s.finish('authenticate', p, response, { sessionId: 'browser-b' }));
  await s.finish('authenticate', p, response);
  await assert.rejects(s.finish('authenticate', p, response));
  const expired = await s.begin('authenticate'); s.advance(120001);
  await assert.rejects(s.finish('authenticate', expired, s.key.assertion(expired.options, { counter: 2 })));
  const cancelled = await s.begin('authenticate'); s.service.cancel('browser-a');
  await assert.rejects(s.finish('authenticate', cancelled, s.key.assertion(cancelled.options, { counter: 2 })));
});

test('rejects wrong ceremony type, unknown user, invalid mode and empty account', async (t) => {
  const s = setup(t);
  await assert.rejects(s.begin('authenticate'));
  await assert.rejects(s.begin('register', { uv: 'preferred' }));
  await assert.rejects(s.begin('register', { username: '  ' }));
  const p = await s.begin('register');
  await assert.rejects(s.finish('authenticate', p, s.key.registration(p.options)));
});

test('detects counter rollback and prevents concurrent duplicate verification', async (t) => {
  const s = setup(t); await s.register();
  const p = await s.begin('authenticate');
  const result = await Promise.allSettled([s.finish('authenticate', p, s.key.assertion(p.options)), s.finish('authenticate', p, s.key.assertion(p.options))]);
  assert.equal(result.filter((r) => r.status === 'fulfilled').length, 1);
  const next = await s.begin('authenticate');
  await assert.rejects(s.finish('authenticate', next, s.key.assertion(next.options, { counter: 1 })));
});

test('does not silently overwrite corrupt credential data', (t) => {
  const s = setup(t); writeFileSync(s.file, '{broken');
  assert.throws(() => new FileStore(s.file), /数据文件/);
  assert.equal(readFileSync(s.file, 'utf8'), '{broken');
});

test('rejects an ES256 credential with a P-384 curve before reporting registration success', async (t) => {
  const s = setup(t); const key = authenticator({ curve: 'secp384r1', curveId: 2 });
  const p = await s.begin('register');
  await assert.rejects(s.finish('register', p, key.registration(p.options)), /P-256/);
  assert.equal(s.service.status().users[0].credentials.length, 0);
});

test('rejects mismatched outer credential ID instead of claiming successful registration', async (t) => {
  const s = setup(t); const p = await s.begin('register');
  const response = s.key.registration(p.options); response.id = response.rawId = 'ZGlmZmVyZW50';
  await assert.rejects(s.finish('register', p, response), /凭据 ID/);
});
