import test from 'node:test';
import assert from 'node:assert/strict';
import { createRouter } from '../src/router.mjs';
import { normalizeUrlPath } from '../src/query.mjs';

test('trailing slash normalization matches consistently across router and query helpers', () => {
  assert.equal(normalizeUrlPath('/users/'), '/users');
  assert.equal(normalizeUrlPath('/users///?a=1'), '/users?a=1');
  assert.equal(normalizeUrlPath('/'), '/');

  const router = createRouter();
  router.get('/users/', () => 'users');

  const m1 = router.match('GET', '/users');
  const m2 = router.match('GET', '/users/');
  const m3 = router.match('GET', '/users//');
  assert.ok(m1);
  assert.ok(m2);
  assert.ok(m3);
  assert.equal(m1.handler(), 'users');
  assert.equal(m2.handler(), 'users');
  assert.equal(m3.handler(), 'users');
});
