import test from 'node:test';
import assert from 'node:assert/strict';
import { createSelector } from '../src/selectors.mjs';

test('createSelector propagates errors thrown by input selectors instead of swallowing them', () => {
  const getBroken = () => {
    throw new Error('Missing slice');
  };
  const derived = createSelector([getBroken], (val) => val.toUpperCase());

  assert.throws(() => derived({}), /Missing slice/);
  assert.equal(derived.recomputations(), 0);
});
