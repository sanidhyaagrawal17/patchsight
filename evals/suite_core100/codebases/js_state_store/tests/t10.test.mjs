import test from 'node:test';
import assert from 'node:assert/strict';
import { createStore } from '../src/store.mjs';
import { applySnapshot } from '../src/diff.mjs';

test('applySnapshot resets stale subscribers and replaces state cleanly', () => {
  const store = createStore((s, a) => ({ value: a.value ?? s.value }), { value: 1 });
  let staleCalls = 0;
  store.subscribe(() => {
    staleCalls += 1;
  });

  assert.equal(store.getListenerCount(), 1);
  applySnapshot(store, { value: 42 });

  assert.deepEqual(store.getState(), { value: 42 });
  assert.equal(store.getListenerCount(), 0, 'stale subscribers must be cleared on snapshot restore');
  assert.equal(staleCalls, 0);

  let freshCalls = 0;
  store.subscribe(() => {
    freshCalls += 1;
  });
  store.dispatch({ type: 'SET', value: 99 });
  assert.equal(staleCalls, 0);
  assert.equal(freshCalls, 1);
});
