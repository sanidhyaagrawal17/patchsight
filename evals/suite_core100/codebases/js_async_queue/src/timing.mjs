export function debounce(fn, waitMs) {
  let timer = null;
  let lastArgs = null;
  let lastThis = null;

  function debounced(...args) {
    lastArgs = args;
    lastThis = this;
    if (timer !== null) {
      clearTimeout(timer);
    }
    timer = setTimeout(() => {
      timer = null;
      const argsToUse = lastArgs;
      const thisToUse = lastThis;
      lastArgs = null;
      lastThis = null;
      fn.apply(thisToUse, argsToUse);
    }, waitMs);
  }

  debounced.cancel = () => {
    if (timer !== null) {
      clearTimeout(timer);
      timer = null;
    }
    lastArgs = null;
    lastThis = null;
  };

  return debounced;
}

export function throttle(fn, intervalMs) {
  let lastCallTime = 0;
  let timer = null;
  let trailingArgs = null;
  let trailingThis = null;

  return function throttled(...args) {
    const now = Date.now();
    const remaining = intervalMs - (now - lastCallTime);

    if (remaining <= 0) {
      if (timer !== null) {
        clearTimeout(timer);
        timer = null;
      }
      trailingArgs = null;
      trailingThis = null;
      lastCallTime = now;
      fn.apply(this, args);
    } else {
      trailingArgs = args;
      trailingThis = this;
      if (timer === null) {
        timer = setTimeout(() => {
          timer = null;
          lastCallTime = Date.now();
          const argsToUse = trailingArgs;
          const thisToUse = trailingThis;
          trailingArgs = null;
          trailingThis = null;
          if (argsToUse !== null) {
            fn.apply(thisToUse, argsToUse);
          }
        }, remaining);
      }
    }
  };
}
