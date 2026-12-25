export function shallowEqual(a, b) {
  if (Object.is(a, b)) {
    return true;
  }
  if (typeof a !== 'object' || a === null || typeof b !== 'object' || b === null) {
    return false;
  }
  const keysA = Object.keys(a);
  const keysB = Object.keys(b);
  if (keysA.length !== keysB.length) {
    return false;
  }
  for (const key of keysA) {
    if (!Object.prototype.hasOwnProperty.call(b, key) || !Object.is(a[key], b[key])) {
      return false;
    }
  }
  return true;
}

export function deepFreeze(value) {
  if (value === null || typeof value !== 'object') {
    return value;
  }
  if (Object.isFrozen(value)) {
    return value;
  }
  Object.freeze(value);
  for (const key of Object.keys(value)) {
    deepFreeze(value[key]);
  }
  return value;
}

export function createStore(reducer, initialState, enhancer = null) {
  if (typeof enhancer === 'function') {
    return enhancer(createStore)(reducer, initialState);
  }

  let currentState = deepFreeze(structuredClone(initialState));
  let currentListeners = new Set();
  let batchDepth = 0;
  let hasPendingNotify = false;
  let history = null;

  function getState() {
    return currentState;
  }

  function subscribe(listener) {
    if (typeof listener !== 'function') {
      throw new TypeError('Listener must be a function');
    }
    currentListeners.add(listener);
    let active = true;
    return function unsubscribe() {
      if (!active) return;
      active = false;
      currentListeners.delete(listener);
    };
  }

  function notify() {
    const snapshot = Array.from(currentListeners);
    for (const listener of snapshot) {
      if (currentListeners.has(listener)) {
        listener();
      }
    }
  }

  function flushNotify() {
    if (batchDepth === 0 && hasPendingNotify) {
      hasPendingNotify = false;
      notify();
    }
  }

  function dispatch(action) {
    if (!action || typeof action.type !== 'string') {
      throw new TypeError('Action must be an object with a string type');
    }
    const prevState = currentState;
    const nextRaw = reducer(prevState, action);
    const nextState = deepFreeze(structuredClone(nextRaw));
    if (!shallowEqual(prevState, nextState)) {
      currentState = nextState;
      if (history && typeof history.record === 'function') {
        history.record(currentState);
      }
      hasPendingNotify = true;
      flushNotify();
    }
    return action;
  }

  function batch(fn) {
    batchDepth += 1;
    try {
      return fn();
    } finally {
      batchDepth -= 1;
      flushNotify();
    }
  }

  function replaceState(nextState, { resetSubscribers = false } = {}) {
    currentState = deepFreeze(structuredClone(nextState));
    if (resetSubscribers) {
      currentListeners.clear();
    }
    hasPendingNotify = true;
    flushNotify();
  }

  function attachHistory(historyInstance) {
    history = historyInstance;
    history.init(currentState);
  }

  function getListenerCount() {
    return currentListeners.size;
  }

  return {
    getState,
    dispatch,
    subscribe,
    batch,
    replaceState,
    attachHistory,
    getListenerCount,
  };
}
