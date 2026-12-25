import test from 'node:test';
import assert from 'node:assert/strict';
import { createSelector } from '../src/selectors.mjs';

test('createSelector invalidates cache when any input selector changes', () => {
  const getItems = (state) => state.items;
  const getMultiplier = (state) => state.multiplier;
  const getDiscount = (state) => state.discount;

  const getTotal = createSelector(
    [getItems, getMultiplier, getDiscount],
    (items, multiplier, discount) => items.reduce((a, b) => a + b, 0) * multiplier - discount,
  );

  const items = [10, 20];
  const s1 = { items, multiplier: 2, discount: 5 };
  assert.equal(getTotal(s1), 55);
  assert.equal(getTotal.recomputations(), 1);

  // Same inputs -> cache hit
  assert.equal(getTotal(s1), 55);
  assert.equal(getTotal.recomputations(), 1);

  // Only third argument changes -> must recompute
  const s2 = { items, multiplier: 2, discount: 10 };
  assert.equal(getTotal(s2), 50);
  assert.equal(getTotal.recomputations(), 2);

  // Only second argument changes -> must recompute
  const s3 = { items, multiplier: 3, discount: 10 };
  assert.equal(getTotal(s3), 80);
  assert.equal(getTotal.recomputations(), 3);
});
