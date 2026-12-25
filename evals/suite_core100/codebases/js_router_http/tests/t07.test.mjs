import test from 'node:test';
import assert from 'node:assert/strict';
import { matchETag, strongMatchETag } from '../src/etag.mjs';

test('If-None-Match uses weak comparison while If-Match uses strong comparison', () => {
  assert.equal(matchETag('W/"abc"', '"abc"'), true);
  assert.equal(matchETag('"abc"', 'W/"abc"'), true);
  assert.equal(matchETag('"xyz", W/"abc"', '"abc"'), true);
  assert.equal(matchETag('"xyz"', '"abc"'), false);
  assert.equal(matchETag('*', '"abc"'), true);

  assert.equal(strongMatchETag('W/"abc"', '"abc"'), false);
  assert.equal(strongMatchETag('"abc"', 'W/"abc"'), false);
  assert.equal(strongMatchETag('"abc"', '"abc"'), true);
});
