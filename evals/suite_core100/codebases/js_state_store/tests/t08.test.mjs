import test from 'node:test';
import assert from 'node:assert/strict';
import { createStore } from '../src/store.mjs';

test('store deeply freezes nested state objects and arrays', () => {
  const store = createStore(
    (state, action) => (action.type === 'SET' ? action.payload : state),
    { user: { name: 'Ada', tags: ['admin'] } },
  );

  const initial = store.getState();
  assert.equal(Object.isFrozen(initial), true);
  assert.equal(Object.isFrozen(initial.user), true);
  assert.equal(Object.isFrozen(initial.user.tags), true);
  assert.throws(() => {
    initial.user.name = 'Grace';
  }, TypeError);

  store.dispatch({ type: 'SET', payload: { user: { name: 'Bob', tags: ['user'] } } });
  const updated = store.getState();
  assert.equal(Object.isFrozen(updated.user), true);
  assert.equal(Object.isFrozen(updated.user.tags), true);
  assert.throws(() => {
    updated.user.tags.push('hacked');
  }, TypeError);
});
