import test from 'node:test';
import assert from 'node:assert/strict';
import { createRouter } from '../src/router.mjs';

test('static route takes precedence over parameterized route regardless of registration order', () => {
  const router = createRouter();
  router.get('/users/:id', () => 'param');
  router.get('/users/me', () => 'static');

  const matchMe = router.match('GET', '/users/me');
  assert.ok(matchMe);
  assert.equal(matchMe.handler(), 'static');
  assert.deepEqual(matchMe.params, {});

  const matchOther = router.match('GET', '/users/42');
  assert.ok(matchOther);
  assert.equal(matchOther.handler(), 'param');
  assert.deepEqual(matchOther.params, { id: '42' });
});
