import test from 'node:test';
import assert from 'node:assert/strict';
import { parseCookies } from '../src/cookies.mjs';

test('parseCookies preserves = characters inside cookie values', () => {
  const cookies = parseCookies('token=abc=def==; theme=dark; empty=');
  assert.equal(cookies.token, 'abc=def==');
  assert.equal(cookies.theme, 'dark');
  assert.equal(cookies.empty, '');
});
