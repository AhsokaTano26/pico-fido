// Protocol fixture: real ES256 keys and signatures, never used by the application.
import { createHash, generateKeyPairSync, randomBytes, sign } from 'node:crypto';

export const b64 = (value) => Buffer.from(value).toString('base64url');
const hash = (value) => createHash('sha256').update(value).digest();
const head = (major, size) => size < 24 ? Buffer.from([major * 32 + size])
  : size < 256 ? Buffer.from([major * 32 + 24, size])
    : Buffer.from([major * 32 + 25, size >> 8, size & 255]);
function cbor(value) {
  if (typeof value === 'number') return head(value < 0 ? 1 : 0, value < 0 ? -1 - value : value);
  if (typeof value === 'string') { const bytes = Buffer.from(value); return Buffer.concat([head(3, bytes.length), bytes]); }
  if (Buffer.isBuffer(value)) return Buffer.concat([head(2, value.length), value]);
  const entries = [...value];
  return Buffer.concat([head(5, entries.length), ...entries.flatMap(([key, item]) => [cbor(key), cbor(item)])]);
}

export function authenticator({ curve = 'prime256v1', curveId = 1 } = {}) {
  const { privateKey, publicKey } = generateKeyPairSync('ec', { namedCurve: curve });
  const jwk = publicKey.export({ format: 'jwk' });
  const id = randomBytes(32);
  const cose = cbor(new Map([[1, 2], [3, -7], [-1, curveId], [-2, Buffer.from(jwk.x, 'base64url')], [-3, Buffer.from(jwk.y, 'base64url')]]));
  function client(type, options, changes) {
    return Buffer.from(JSON.stringify({ type, challenge: options.challenge, origin: 'http://localhost:3000', ...changes }));
  }
  function data(rpID, flags, counter) {
    const count = Buffer.alloc(4); count.writeUInt32BE(counter);
    return Buffer.concat([hash(rpID), Buffer.from([flags]), count]);
  }
  return {
    id: b64(id),
    registration(options, { origin, challenge, rpID = 'localhost', flags = 0x41 } = {}) {
      const clientData = client('webauthn.create', options, { ...(origin && { origin }), ...(challenge && { challenge }) });
      const len = Buffer.alloc(2); len.writeUInt16BE(id.length);
      const authData = Buffer.concat([data(rpID, flags, 0), Buffer.alloc(16), len, id, cose]);
      return { id: b64(id), rawId: b64(id), type: 'public-key', clientExtensionResults: {}, authenticatorAttachment: 'cross-platform',
        response: { clientDataJSON: b64(clientData), attestationObject: b64(cbor(new Map([['fmt', 'none'], ['authData', authData], ['attStmt', new Map()]]))), transports: ['usb'] } };
    },
    assertion(options, { origin, challenge, rpID = 'localhost', flags = 1, counter = 1, invalidSignature = false, userHandle = null } = {}) {
      const clientData = client('webauthn.get', options, { ...(origin && { origin }), ...(challenge && { challenge }) });
      const authData = data(rpID, flags, counter);
      const signature = sign('sha256', Buffer.concat([authData, hash(clientData)]), privateKey);
      if (invalidSignature) signature[signature.length - 1] ^= 1;
      return { id: b64(id), rawId: b64(id), type: 'public-key', clientExtensionResults: {}, authenticatorAttachment: 'cross-platform',
        response: { clientDataJSON: b64(clientData), authenticatorData: b64(authData), signature: b64(signature), userHandle } };
    },
  };
}
