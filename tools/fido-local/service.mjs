import { randomBytes, createPublicKey } from 'node:crypto';
import { decodeCredentialPublicKey } from '@simplewebauthn/server/helpers';
import {
  generateRegistrationOptions, generateAuthenticationOptions,
  verifyRegistrationResponse, verifyAuthenticationResponse,
} from '@simplewebauthn/server';

export class ValidationError extends Error {
  constructor(message, status = 400) { super(message); this.status = status; }
}
const fail = (message) => { throw new ValidationError(message); };
const token = () => randomBytes(32).toString('base64url');
const lifetime = 120000;

function p256Key(bytes) {
  const key = decodeCredentialPublicKey(bytes);
  const x = key.get(-2); const y = key.get(-3);
  if (key.get(1) !== 2 || key.get(3) !== -7 || key.get(-1) !== 1
    || !(x instanceof Uint8Array) || !(y instanceof Uint8Array) || x.length !== 32 || y.length !== 32) fail('仅接受 ES256 / P-256 公钥');
  // Node rejects points that are not on P-256, even when the COSE labels are valid.
  createPublicKey({ format: 'jwk', key: { kty: 'EC', crv: 'P-256',
    x: Buffer.from(x).toString('base64url'), y: Buffer.from(y).toString('base64url') } });
  return bytes;
}

export function createService({ origin, store, now = Date.now }) {
  const rpID = 'localhost';
  const pending = new Map();
  function status() {
    return { origin, rpID, users: store.read().users.map((u) => ({ username: u.username,
      credentials: u.credentials.map(({ publicKey, ...safe }) => safe) })) };
  }
  async function begin({ sessionId, username, kind, uv }) {
    if (!['register', 'authenticate'].includes(kind)) fail('操作类型无效');
    if (!['discouraged', 'required'].includes(uv)) fail('验证模式无效');
    if (typeof username !== 'string' || !username.trim() || username.trim().length > 64) fail('测试账户需为 1–64 个字符');
    username = username.trim();
    // Starting again invalidates the previous request even if generation fails.
    pending.delete(sessionId);
    for (const [id, p] of pending) if (now() >= p.expires) pending.delete(id);
    if (pending.size >= 1000) fail('等待请求过多，请稍后重试');
    let user = store.read().users.find((u) => u.username === username);
    if (kind === 'authenticate' && !user?.credentials.length) fail('此账户还没有注册密钥，请先完成第 1 步');
    if (!user) {
      user = { username, id: token(), credentials: [] };
      store.update((state) => {
        if (state.users.length >= 100) fail('测试账户已达 100 个，请使用现有账户');
        state.users.push(user);
      });
    }
    const options = kind === 'register' ? await generateRegistrationOptions({
      rpName: 'Pico FIDO 本地验证', rpID, userName: username, userDisplayName: username,
      userID: new Uint8Array(Buffer.from(user.id, 'base64url')), timeout: lifetime,
      attestationType: 'none', supportedAlgorithmIDs: [-7],
      authenticatorSelection: { authenticatorAttachment: 'cross-platform', residentKey: 'discouraged', userVerification: uv },
      excludeCredentials: user.credentials.map((c) => ({ id: c.id, transports: ['usb'] })),
    }) : await generateAuthenticationOptions({ rpID, timeout: lifetime, userVerification: uv,
      allowCredentials: user.credentials.map((c) => ({ id: c.id, transports: ['usb'] })),
    });
    options.hints = ['security-key'];
    const ceremonyId = token();
    pending.set(sessionId, { kind, username, uv, challenge: options.challenge, ceremonyId, expires: now() + lifetime });
    return { options, ceremonyId };
  }
  async function finish({ sessionId, kind, ceremonyId, response }) {
    const p = pending.get(sessionId);
    if (!p || p.ceremonyId !== ceremonyId) fail('请求不存在或已经使用，请重新点击验证');
    pending.delete(sessionId); // Consume before asynchronous verification, including failed attempts.
    if (p.kind !== kind || now() >= p.expires) fail('请求类型不符或已超过 120 秒，请重新开始');
    const user = store.read().users.find((u) => u.username === p.username);
    if (!user) fail('测试账户不存在');
    const shared = { response, expectedChallenge: p.challenge, expectedOrigin: origin,
      expectedRPID: rpID, requireUserVerification: p.uv === 'required', requireUserPresence: true };
    try {
      let result;
      if (kind === 'register') {
        const verified = await verifyRegistrationResponse({ ...shared, supportedAlgorithmIDs: [-7] });
        if (!verified.verified || !verified.registrationInfo) fail('注册响应校验失败');
        const info = verified.registrationInfo;
        p256Key(info.credential.publicKey);
        if (response.id !== info.credential.id || response.rawId !== info.credential.id) fail('外层凭据 ID 与认证器数据不一致');
        const credential = { ...info.credential, publicKey: Buffer.from(info.credential.publicKey).toString('base64url'),
          transports: ['usb'], aaguid: info.aaguid, createdAt: new Date(now()).toISOString() };
        store.update((state) => {
          if (state.users.some((u) => u.credentials.some((c) => c.id === credential.id))) fail('此凭据已注册');
          const target = state.users.find((u) => u.id === user.id);
          if (target.credentials.length >= 20) fail('此测试账户最多保存 20 个凭据');
          target.credentials.push(credential);
        });
        result = { credentialId: credential.id, counter: credential.counter, userVerified: info.userVerified,
          aaguid: info.aaguid, signatureVerified: null };
      } else {
        const credential = user.credentials.find((c) => c.id === response?.id);
        if (!credential) fail('返回的凭据不属于此测试账户');
        if (response.response?.userHandle && response.response.userHandle !== user.id) fail('返回的用户标识与账户不符');
        const verified = await verifyAuthenticationResponse({ ...shared,
          credential: { ...credential, publicKey: p256Key(new Uint8Array(Buffer.from(credential.publicKey, 'base64url'))) } });
        if (!verified.verified) fail('登录签名校验失败');
        const info = verified.authenticationInfo;
        store.update((state) => {
          const target = state.users.find((u) => u.id === user.id).credentials.find((c) => c.id === credential.id);
          // Re-check against the latest value after await, including concurrent browser sessions.
          if ((target.counter !== 0 || info.newCounter !== 0) && info.newCounter <= target.counter) fail('签名计数器没有递增，请检查设备是否重置或重复响应');
          target.counter = info.newCounter;
          target.lastUsedAt = new Date(now()).toISOString();
        });
        result = { credentialId: credential.id, counter: info.newCounter, userVerified: info.userVerified,
          aaguid: credential.aaguid, signatureVerified: true };
      }
      return { kind, verified: true, username: p.username, userPresent: true, challengeVerified: true,
        originVerified: true, rpIDVerified: true, origin, rpID, algorithm: 'ES256 / P-256', ...result };
    } catch (error) {
      if (error instanceof ValidationError) throw error;
      throw new ValidationError(`WebAuthn 校验失败：${error.message}`);
    }
  }
  return { status, begin, finish, cancel: (sessionId) => pending.delete(sessionId) };
}
