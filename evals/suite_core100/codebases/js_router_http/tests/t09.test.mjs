import test from 'node:test';
import assert from 'node:assert/strict';
import { createRouter } from '../src/router.mjs';

test('wildcard route does not greedily shadow more specific static or param routes', () => {
  const router = createRouter();
  router.get('/api/*', () => 'wildcard');
  router.get('/api/health', () => 'health');
  router.get('/api/v1/:resource', () => 'v1-resource');

  assert.equal(router.match('GET', '/api/health')?.handler(), 'health');
  assert.equal(router.match('GET', '/api/v1/users')?.handler(), 'v1-resource');
  const wild = router.match('GET', '/api/a/b/c');
  assert.ok(wild);
  assert.equal(wild.handler(), 'wildcard');
  assert.equal(wild.params['*'], 'a/b/c');
});
