import http from 'node:http';
import { readFileSync } from 'node:fs';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { randomBytes } from 'node:crypto';
import { join, dirname, resolve } from 'node:path';
import { FileStore, acquireDataFile } from './store.mjs';
import { createService, ValidationError } from './service.mjs';

const root = dirname(fileURLToPath(import.meta.url));
const assets = new Map([
  ['/', ['public/index.html', 'text/html; charset=utf-8']],
  ['/app.js', ['public/app.js', 'text/javascript; charset=utf-8']],
  ['/style.css', ['public/style.css', 'text/css; charset=utf-8']],
  ['/vendor/webauthn.js', ['node_modules/@simplewebauthn/browser/dist/bundle/index.umd.min.js', 'text/javascript; charset=utf-8']],
]);
const policy = "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'";

async function bodyJSON(req) {
  if (req.headers['content-type']?.split(';')[0].trim().toLowerCase() !== 'application/json') throw new ValidationError('需要 application/json', 415);
  let size = 0; const chunks = [];
  for await (const chunk of req) {
    size += chunk.length;
    if (size > 131072) throw new ValidationError('请求超过 128 KiB', 413);
    chunks.push(chunk);
  }
  try {
    const body = JSON.parse(Buffer.concat(chunks).toString());
    if (!body || typeof body !== 'object' || Array.isArray(body)) throw new Error();
    return body;
  } catch { throw new ValidationError('JSON 请求格式错误'); }
}

export async function startLocalServer({ port = 3000, dataFile = join(root, 'data/credentials.json') } = {}) {
  if (!Number.isInteger(port) || port < 0 || port > 65535) throw new Error('端口必须为 1–65535 的整数');
  const lease = acquireDataFile(dataFile);
  dataFile = lease.file;
  let store;
  try { store = new FileStore(dataFile); } catch (error) { lease.release(); throw error; }
  const sessions = new Map();
  let origin; let service;
  function session(req, res) {
    const now = Date.now();
    for (const [id, expires] of sessions) if (expires < now) { sessions.delete(id); service.cancel(id); }
    let id = req.headers.cookie?.match(/(?:^|;\s*)fido_session=([A-Za-z0-9_-]{43})(?:;|$)/)?.[1];
    if (!id || !sessions.has(id)) {
      if (sessions.size >= 1000) throw new ValidationError('本地会话过多，请稍后重试', 429);
      id = randomBytes(32).toString('base64url');
      res.setHeader('Set-Cookie', `fido_session=${id}; Path=/; HttpOnly; SameSite=Strict`);
    }
    sessions.set(id, now + 1800000);
    return id;
  }
  const server = http.createServer(async (req, res) => {
    res.setHeader('Cache-Control', 'no-store');
    res.setHeader('X-Content-Type-Options', 'nosniff');
    res.setHeader('Referrer-Policy', 'no-referrer');
    res.setHeader('Content-Security-Policy', policy);
    const json = (status, value) => { res.writeHead(status, { 'Content-Type': 'application/json; charset=utf-8' }); res.end(JSON.stringify(value)); };
    try {
      if (req.headers.host !== new URL(origin).host) throw new ValidationError(`请通过 ${origin} 访问`, 403);
      const path = new URL(req.url, origin).pathname;
      if (req.method === 'GET' && assets.has(path)) {
        const [file, type] = assets.get(path);
        res.writeHead(200, { 'Content-Type': type }); res.end(readFileSync(join(root, file))); return;
      }
      if (req.method === 'GET' && path === '/favicon.ico') { res.writeHead(204); res.end(); return; }
      if (req.method === 'GET' && path === '/api/status') { session(req, res); json(200, service.status()); return; }
      if (req.method !== 'POST' || !path.startsWith('/api/')) throw new ValidationError('接口不存在', 404);
      if (req.headers.origin !== origin || req.headers['sec-fetch-site'] === 'cross-site') throw new ValidationError('只接受来自本地验证页面的请求', 403);
      const sessionId = session(req, res);
      const body = await bodyJSON(req);
      if (path === '/api/cancel') { service.cancel(sessionId); json(200, { cancelled: true }); return; }
      const match = path.match(/^\/api\/(register|authenticate)\/(options|verify)$/);
      if (!match) throw new ValidationError('接口不存在', 404);
      const [, kind, action] = match;
      const result = action === 'options'
        ? await service.begin({ sessionId, kind, username: body.username, uv: body.uv })
        : await service.finish({ sessionId, kind, ceremonyId: body.ceremonyId, response: body.response });
      json(200, result);
    } catch (error) {
      if (res.headersSent) { res.end(); return; }
      if (!(error instanceof ValidationError)) console.error('本地验证服务错误：', error);
      json(error.status || 500, { error: error instanceof ValidationError ? error.message : '本地服务异常，请查看启动终端' });
    }
  });
  server.requestTimeout = 15000;
  server.headersTimeout = 10000;
  server.once('close', lease.release);
  try { await new Promise((ok, reject) => { server.once('error', reject); server.listen(port, '127.0.0.1', ok); }); }
  catch (error) { lease.release(); throw error; }
  origin = `http://localhost:${server.address().port}`;
  service = createService({ origin, store });
  return { server, origin, dataFile, close: () => new Promise((ok, reject) => server.close((err) => err ? reject(err) : ok())) };
}

if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) {
  try {
    const arg = (name) => { const i = process.argv.indexOf(name); return i < 0 ? undefined : process.argv[i + 1]; };
    const portText = arg('--port') ?? process.env.PORT ?? '3000';
    if (!/^\d+$/.test(portText) || Number(portText) < 1) throw new Error('端口必须为 1–65535 的整数');
    const app = await startLocalServer({ port: Number(portText), dataFile: arg('--data') ? resolve(arg('--data')) : undefined });
    console.log(`\nFIDO 本地验证已启动：${app.origin}\n测试公钥数据：${app.dataFile}\n连接 ESP32-S3，选择浏览器中的 USB 安全密钥。Ctrl+C 停止。\n`);
    for (const signal of ['SIGINT', 'SIGTERM']) process.once(signal, () => {
      app.close().catch((error) => { console.error(error.message); process.exitCode = 1; });
    });
  } catch (error) {
    console.error(error.code === 'EADDRINUSE' ? '端口已占用。可使用 npm start -- --port 3001' : error.message);
    process.exitCode = 1;
  }
}
