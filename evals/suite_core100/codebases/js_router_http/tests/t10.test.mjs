import test from 'node:test';
import assert from 'node:assert/strict';
import { createRouter } from '../src/router.mjs';

test('HEAD falls back to GET handler when no explicit HEAD route exists', () => {
  const router = createRouter();
  router.get('/status', () => 'ok');
  router.get('/explicit', () => 'from-get');
  router.head('/explicit', () => 'from-head');

  const fallback = router.match('HEAD', '/status');
  assert.ok(fallback);
  assert.equal(fallback.handler(), 'ok');
  assert.equal(fallback.matchedMethod, 'GET');
  assert.equal(fallback.isHeadFallback, true);

  const explicit = router.match('HEAD', '/explicit');
  assert.ok(explicit);
  assert.equal(explicit.handler(), 'from-head');
  assert.equal(explicit.matchedMethod, 'HEAD');
  assert.equal(explicit.isHeadFallback, false);
});
