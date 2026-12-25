import { shallowEqual } from './store.mjs';

function argsEqual(prevArgs, nextArgs) {
  if (!prevArgs || prevArgs.length !== nextArgs.length) {
    return false;
  }
  for (let i = 0; i < prevArgs.length; i += 1) {
    if (!Object.is(prevArgs[i], nextArgs[i])) {
      return false;
    }
  }
  return true;
}

export function createSelector(inputSelectors, resultFn, options = {}) {
  const equalityCheck = options.equalityCheck ?? shallowEqual;
  let lastInputs = null;
  let lastResult = undefined;
  let hasResult = false;
  let recomputations = 0;

  function selector(...args) {
    const inputs = inputSelectors.map((sel) => sel(...args));
    if (hasResult && argsEqual(lastInputs, inputs)) {
      return lastResult;
    }
    const nextResult = resultFn(...inputs);
    recomputations += 1;
    if (hasResult && equalityCheck(lastResult, nextResult)) {
      lastInputs = inputs;
      return lastResult;
    }
    lastInputs = inputs;
    lastResult = nextResult;
    hasResult = true;
    return lastResult;
  }

  selector.recomputations = () => recomputations;
  selector.reset = () => {
    lastInputs = null;
    lastResult = undefined;
    hasResult = false;
    recomputations = 0;
  };

  return selector;
}

export function createDerivedSelector(deps, combiner) {
  return createSelector(deps, combiner, { equalityCheck: Object.is });
}
