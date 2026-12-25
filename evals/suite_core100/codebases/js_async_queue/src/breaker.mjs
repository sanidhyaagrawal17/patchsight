export function createCircuitBreaker(options = {}) {
  const failureThreshold = options.failureThreshold ?? 3;
  const cooldownMs = options.cooldownMs ?? 100;
  const now = options.now ?? (() => Date.now());

  let state = 'closed';
  let failures = 0;
  let openedAt = 0;

  function canExecute() {
    if (state === 'closed') return true;
    if (state === 'open') {
      if (now() - openedAt >= cooldownMs) {
        state = 'half-open';
        return true;
      }
      return false;
    }
    // half-open allows probe
    return true;
  }

  function recordSuccess() {
    failures = 0;
    state = 'closed';
    openedAt = 0;
  }

  function recordFailure() {
    if (state === 'half-open') {
      state = 'open';
      openedAt = now();
      failures = failureThreshold;
      return;
    }
    failures += 1;
    if (failures >= failureThreshold) {
      state = 'open';
      openedAt = now();
    }
  }

  function getState() {
    if (state === 'open' && now() - openedAt >= cooldownMs) {
      return 'half-open';
    }
    return state;
  }

  return {
    canExecute,
    recordSuccess,
    recordFailure,
    getState,
    getFailures: () => failures,
  };
}
