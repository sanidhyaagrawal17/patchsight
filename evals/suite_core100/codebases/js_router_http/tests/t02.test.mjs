import test from 'node:test';
import assert from 'node:assert/strict';
import { createRouter } from '../src/router.mjs';

test('URL-encoded route parameters (%2F and %20) are decoded cleanly', () => {
  const router = createRouter();
  router.get('/files/:name', (params) => params.name);

  const match = router.match('GET', '/files/my%20dir%2Freport.pdf');
  assert.ok(match);
  assert.equal(match.params.name, 'my dir/report.pdf');

  const matchWild = createRouter();
  matchWild.get('/assets/*', (params) => params['*']);
  const wild = matchWild.match('GET', '/assets/img/my%20photo.png');
  assert.ok(wild);
  assert.equal(wild.params['*'], 'img/my photo.png');
});
