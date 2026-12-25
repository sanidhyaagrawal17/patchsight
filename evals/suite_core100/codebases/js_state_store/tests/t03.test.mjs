import test from 'node:test';
import assert from 'node:assert/strict';
import { createStore } from '../src/store.mjs';

test('unsubscribing during notification does not skip subsequent listeners', () => {
  const store = createStore((s, a) => ({ count: s.count + (a.delta ?? 0) }), { count: 0 });
  const calls = [];

  const unsub1 = store.subscribe(() => {
    calls.push('first');
    unsub1();
  });
  store.subscribe(() => {
    calls.push('second');
  });
  store.subscribe(() => {
    calls.push('third');
  });

  store.dispatch({ type: 'INC', delta: 1 });
  assert.deepEqual(calls, ['first', 'second', 'third']);

  calls.length = 0;
  store.dispatch({ type: 'INC', delta: 1 });
  assert.deepEqual(calls, ['second', 'third']);
});
