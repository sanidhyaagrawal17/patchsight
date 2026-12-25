import test from 'node:test';
import assert from 'node:assert/strict';
import { computeDiff } from '../src/diff.mjs';

test('computeDiff clones array entries so mutating diff output cannot leak into inputs', () => {
  const prev = { items: [{ id: 1, label: 'old' }] };
  const next = { items: [{ id: 1, label: 'old' }, { id: 2, label: 'new' }] };

  const diffs = computeDiff(prev, next);
  assert.equal(diffs.length, 1);
  assert.equal(diffs[0].op, 'add');
  assert.equal(diffs[0].path, 'items[1]');

  diffs[0].value.label = 'MUTATED';
  assert.equal(next.items[1].label, 'new', 'mutating diff entry must not mutate source array item');

  const removedDiffs = computeDiff(next, prev);
  assert.equal(removedDiffs.length, 1);
  assert.equal(removedDiffs[0].op, 'remove');
  removedDiffs[0].oldValue.label = 'MUTATED_OLD';
  assert.equal(next.items[1].label, 'new', 'mutating remove diff oldValue must not mutate source');
});
