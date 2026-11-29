'use strict';
const $ = (id) => document.getElementById(id);
const state = { data: null, ready: false, run: null, events: [] };
const environment = { secureContext: window.isSecureContext,
  webauthn: Boolean(window.PublicKeyCredential && navigator.credentials),
  origin: location.origin, userAgent: navigator.userAgent };
const text = (id, value) => { $(id).textContent = value; };
function mark(id, label, ok) { text(id, `${label} · ${ok ? '可用' : '不可用'}`); $(id).className = ok ? 'ok' : 'bad'; }
mark('context-check', '安全上下文', environment.secureContext);
mark('webauthn-check', 'WebAuthn', environment.webauthn);

async function api(path, body) {
  const response = await fetch(`/api/${path}`, { credentials: 'same-origin',
    ...(body !== undefined && { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }),
    signal: AbortSignal.timeout(15000) });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || `本地服务返回 ${response.status}`);
  return data;
}
function account() { return $('username').value.trim(); }
function mode() { return document.querySelector('input[name="uv"]:checked').value; }
function controls() {
  const busy = Boolean(state.run);
  const supported = state.ready && environment.secureContext && environment.webauthn && window.SimpleWebAuthnBrowser;
  const valid = Boolean(account());
  $('username').disabled = busy;
  $('mode-fields').disabled = busy;
  $('register').disabled = busy || !supported || !valid;
  $('authenticate').disabled = busy || !supported || !valid || !state.data?.users.some((u) => u.username === account() && u.credentials.length);
  $('refresh').disabled = busy;
  $('cancel').hidden = !busy || state.run?.verifying;
}
function resetResult() {
  text('result-tag', 'READY'); text('result-title', '等待验证');
  text('result-message', '完成注册后，继续验证登录签名。');
  for (const id of ['up-value', 'uv-value', 'counter-value']) text(id, '—');
  for (const id of ['challenge-value', 'origin-value']) text(id, '待校验');
  text('signature-value', '待登录');
}
function rows() {
  const list = $('credential-rows'); list.replaceChildren();
  let count = 0;
  for (const user of state.data.users) for (const credential of user.credentials) {
    count++;
    const row = document.createElement('tr');
    const values = [user.username, `${credential.id.slice(0, 10)}…${credential.id.slice(-8)}`, String(credential.counter),
      credential.lastUsedAt ? new Date(credential.lastUsedAt).toLocaleString('zh-CN', { hour12: false }) : '尚未登录'];
    for (const [i, value] of values.entries()) {
      const cell = document.createElement('td');
      cell.dataset.label = ['测试账户', '凭据 ID', '计数器', '最近登录'][i];
      if (i === 1) { const code = document.createElement('code'); code.textContent = value; code.title = credential.id; cell.append(code); }
      else cell.textContent = value;
      row.append(cell);
    }
    list.append(row);
  }
  text('record-count', count);
  $('records-empty').hidden = count > 0;
  $('records-table').hidden = count === 0;
}
async function refresh() {
  try {
    state.data = await api('status'); state.ready = true;
    mark('server-check', '本地服务', true); rows();
    if (!state.run) text('operation-state', '准备就绪 · 先注册，再验证登录');
  } catch (error) {
    state.ready = false; mark('server-check', '本地服务', false);
    text('operation-state', `无法连接：${error.message}。检查终端后点击刷新记录。`);
  }
  controls();
}
function explain(error) {
  const source = error.cause?.name || error.name;
  const messages = {
    NotAllowedError: '操作未完成：可能已取消、超过等待时间，或没有可用密钥。检查 USB 连接后重试。',
    InvalidStateError: '此密钥可能已在该账户注册。请点击「验证登录」，或使用另一个测试账户。',
    NotSupportedError: '浏览器或密钥不支持此配置。请尝试触摸确认模式，并检查固件。',
    SecurityError: '来源不匹配。请使用启动终端显示的 http://localhost 地址。',
    AbortError: '本次操作已取消，可以重新开始。',
  };
  return messages[source] || error.message || '操作失败，请重试并查看诊断记录。';
}
async function run(kind) {
  if (state.run) return;
  const current = { kind, username: account(), uv: mode(), cancelled: false, verifying: false, started: Date.now() };
  state.run = current; resetResult(); controls();
  text('result-tag', 'WAITING'); text('result-title', kind === 'register' ? '等待注册确认' : '等待登录确认');
  text('result-message', '选择 USB 安全密钥，在设备提示后轻触并松开。');
  const timer = setInterval(() => {
    const seconds = Math.max(0, 120 - Math.floor((Date.now() - current.started) / 1000));
    text('operation-state', current.verifying ? '浏览器已返回 · 服务端校验中…' : `等待密钥确认 · 剩余 ${seconds} 秒`);
  }, 500);
  let outcome = '操作未完成';
  try {
    text('operation-state', '正在请求随机挑战…');
    const pending = await api(`${kind}/options`, { username: current.username, uv: current.uv });
    if (current.cancelled) { await api('cancel', {}); throw new DOMException('Cancelled', 'AbortError'); }
    const method = kind === 'register' ? 'startRegistration' : 'startAuthentication';
    const response = await window.SimpleWebAuthnBrowser[method]({ optionsJSON: pending.options });
    if (current.cancelled) throw new DOMException('Cancelled', 'AbortError');
    current.verifying = true; controls(); text('operation-state', '浏览器已返回 · 服务端校验中…');
    const result = await api(`${kind}/verify`, { ceremonyId: pending.ceremonyId, response });
    if (result.verified !== true) throw new Error('服务端没有确认验证通过');
    text('result-tag', 'VERIFIED'); text('result-title', kind === 'register' ? '注册通过' : '登录签名通过');
    text('result-message', kind === 'register' ? `${current.username} · 公钥已保存，请继续第 2 步验证签名。`
      : `${current.username} · 挑战、来源、RP ID 和签名均已通过校验。`);
    text('up-value', result.userPresent ? '已确认' : '未确认');
    text('uv-value', result.userVerified ? '已验证' : '未验证');
    text('challenge-value', '一次性挑战通过'); text('origin-value', 'localhost 校验通过');
    text('signature-value', result.signatureVerified ? 'ES256 验签通过' : '等待第 2 步');
    text('counter-value', result.counter);
    state.events.push({ time: new Date().toISOString(), kind, username: current.username, uv: current.uv, result });
    outcome = kind === 'register' ? '注册完成 · 现在可以验证登录' : '登录验证通过 · 可再次验证或导出诊断';
  } catch (error) {
    const message = current.cancelled ? '本次操作已取消，可以重新开始。' : explain(error);
    text('result-tag', current.cancelled ? 'CANCELLED' : 'INCOMPLETE');
    text('result-title', current.cancelled ? '已取消' : '未通过'); text('result-message', message);
    state.events.push({ time: new Date().toISOString(), kind, username: current.username, uv: current.uv,
      error: { name: error.name, code: error.code, message: error.message } });
    outcome = message;
    // Also remove abandoned server challenges when a native browser dialog is dismissed.
    try { await api('cancel', {}); } catch { /* Request expiry still applies if service is unreachable. */ }
  } finally {
    clearInterval(timer);
    if (current.cancelPromise) await current.cancelPromise;
    state.events = state.events.slice(-100);
    // Keep controls locked through refresh, so an older response cannot replace new UI state.
    await refresh(); state.run = null; controls(); text('operation-state', outcome);
  }
}
$('register').addEventListener('click', () => run('register'));
$('authenticate').addEventListener('click', () => run('authenticate'));
$('cancel').addEventListener('click', () => {
  const current = state.run; if (!current || current.verifying || current.cancelled) return;
  current.cancelled = true;
  window.SimpleWebAuthnBrowser.WebAuthnAbortService.cancelCeremony();
  current.cancelPromise = api('cancel', {}).catch(() => {});
});
function configChanged() {
  resetResult(); controls();
  text('mode-help', mode() === 'required' ? '此模式要求设备已配置 PIN / UV；触摸本身不等于 UV。'
    : '轻触表示用户在场；网页无法区分 TTP223 与 BOOT 按钮。');
  if (state.ready) text('operation-state', $('authenticate').disabled ? '此账户尚未注册 · 请先完成第 1 步' : '账户已有凭据 · 可以验证登录');
}
$('username').addEventListener('input', configChanged);
$('mode-fields').addEventListener('change', configChanged);
$('refresh').addEventListener('click', refresh);
$('export').addEventListener('click', () => {
  const report = { generatedAt: new Date().toISOString(), environment,
    note: '网页不能确认板型、传感器或物理触摸；UP/UV 是认证器返回并经服务端验证的标志。',
    credentials: state.data, events: state.events };
  const url = URL.createObjectURL(new Blob([JSON.stringify(report, null, 2)], { type: 'application/json' }));
  const link = document.createElement('a'); link.href = url; link.download = `fido-diagnostic-${Date.now()}.json`;
  link.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
});
refresh();
