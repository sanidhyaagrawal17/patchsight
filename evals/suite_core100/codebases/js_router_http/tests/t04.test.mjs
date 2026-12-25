import test from 'node:test';
import assert from 'node:assert/strict';
import { parseQuery } from '../src/query.mjs';
import { createRouter } from '../src/router.mjs';

test('parseQuery and router coerce repeated keys into arrays and decode + as space', () => {
  const parsed = parseQuery('?tag=js&tag=node&tag=http&q=hello+world&empty=');
  assert.deepEqual(parsed.tag, ['js', 'node', 'http']);
  assert.equal(parsed.q, 'hello world');
  assert.equal(parsed.empty, '');

  const router = createRouter();
  router.get('/search', () => 'ok');
  const match = router.match('GET', '/search?tag=a&tag=b&q=two+words');
  assert.ok(match);
  assert.deepEqual(match.query.tag, ['a', 'b']);
  assert.equal(match.query.q, 'two words');
});
