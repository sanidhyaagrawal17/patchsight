import test from 'node:test';
import assert from 'node:assert/strict';
import { serializeCookie } from '../src/cookies.mjs';

test('serializeCookie emits Max-Age=0 and normalized SameSite attribute', () => {
  const header = serializeCookie('session', '', {
    maxAge: 0,
    path: '/',
    httpOnly: true,
    secure: true,
    sameSite: 'lax',
  });
  assert.ok(header.includes('Max-Age=0'), `expected Max-Age=0 in ${header}`);
  assert.ok(header.includes('SameSite=Lax'), `expected SameSite=Lax in ${header}`);
  assert.ok(header.includes('HttpOnly'));
  assert.ok(header.includes('Secure'));
  assert.ok(header.includes('Path=/'));
});
