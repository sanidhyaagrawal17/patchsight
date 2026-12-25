import test from 'node:test';
import assert from 'node:assert/strict';
import { createStore } from '../src/store.mjs';

test('nested batch calls notify subscribers exactly once after outermost batch completes', () => {
  const store = createStore((s, a) => ({ count: s.count + (a.delta ?? 0) }), { count: 0 });
  const observedCounts = [];

  store.subscribe(() => {
    observedCounts.push(store.getState().count);
  });

  store.batch(() => {
    store.dispatch({ type: 'ADD', delta: 1 });
    store.batch(() => {
      store.dispatch({ type: 'ADD', delta: 2 });
      assert.equal(observedCounts.length, 0, 'must not notify inside inner batch');
    });
    assert.equal(observedCounts.length, 0, 'must not notify after inner batch exits');
    store.dispatch({ type: 'ADD', delta: 3 });
  });

  assert.deepEqual(observedCounts, [6]);
});
