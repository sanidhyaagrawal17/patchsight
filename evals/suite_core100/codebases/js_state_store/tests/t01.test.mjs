import test from 'node:test';
import assert from 'node:assert/strict';
import { shallowEqual, createStore } from '../src/store.mjs';
import { createSelector } from '../src/selectors.mjs';

test('shallowEqual and createSelector use Object.is semantics for NaN and signed zeros', () => {
  assert.equal(shallowEqual({ a: NaN }, { a: NaN }), true);
  assert.equal(shallowEqual({ a: +0 }, { a: -0 }), false);
  assert.equal(shallowEqual(NaN, NaN), true);
  assert.equal(shallowEqual(+0, -0), false);

  const selectVal = createSelector([(s) => s.value], (v) => v);
  assert.equal(Number.isNaN(selectVal({ value: NaN })), true);
  assert.equal(Number.isNaN(selectVal({ value: NaN })), true);
  assert.equal(selectVal.recomputations(), 1, 'NaN input should hit selector cache under Object.is');
  assert.equal(Object.is(selectVal({ value: -0 }), -0), true);
  assert.equal(Object.is(selectVal({ value: +0 }), +0), true);
  assert.equal(selectVal.recomputations(), 3, '+0 and -0 must not collide in selector cache');

  let notifications = 0;
  const store = createStore((s, a) => ({ ...s, value: a.value }), { value: NaN });
  store.subscribe(() => {
    notifications += 1;
  });

  store.dispatch({ type: 'SET', value: NaN });
  assert.equal(notifications, 0, 'dispatching identical NaN should not notify');

  store.dispatch({ type: 'SET', value: -0 });
  assert.equal(notifications, 1, 'dispatching -0 over NaN should notify');

  store.dispatch({ type: 'SET', value: +0 });
  assert.equal(notifications, 2, 'dispatching +0 over -0 should notify');
});
