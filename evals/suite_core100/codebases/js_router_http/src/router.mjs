import { parseQuery, stripTrailingSlash } from './query.mjs';

function splitPath(rawPath) {
  const normalized = stripTrailingSlash(rawPath);
  if (normalized === '/') return [];
  return normalized.slice(1).split('/');
}

function classifySegment(seg) {
  if (seg === '*') return 0; // wildcard lowest priority
  if (seg.startsWith(':')) return 1; // param medium priority
  return 2; // static highest priority
}

function compareRoutes(a, b) {
  const len = Math.min(a.segments.length, b.segments.length);
  for (let i = 0; i < len; i += 1) {
    const scoreA = classifySegment(a.segments[i]);
    const scoreB = classifySegment(b.segments[i]);
    if (scoreA !== scoreB) {
      return scoreB - scoreA;
    }
  }
  const hasWildA = a.segments.includes('*');
  const hasWildB = b.segments.includes('*');
  if (hasWildA !== hasWildB) {
    return hasWildA ? 1 : -1;
  }
  return b.segments.length - a.segments.length;
}

function matchSegments(routeSegs, reqSegs) {
  const params = {};
  let r = 0;
  let u = 0;

  while (r < routeSegs.length && u < reqSegs.length) {
    const seg = routeSegs[r];
    if (seg === '*') {
      const remaining = reqSegs.slice(u).map((part) => decodeURIComponent(part));
      params['*'] = remaining.join('/');
      return params;
    }
    if (seg.startsWith(':')) {
      const key = seg.slice(1);
      params[key] = decodeURIComponent(reqSegs[u]);
      r += 1;
      u += 1;
      continue;
    }
    if (seg !== reqSegs[u]) {
      return null;
    }
    r += 1;
    u += 1;
  }

  if (r === routeSegs.length && u === reqSegs.length) {
    return params;
  }
  if (r === routeSegs.length - 1 && routeSegs[r] === '*' && u === reqSegs.length) {
    params['*'] = '';
    return params;
  }
  return null;
}

export function createRouter() {
  const routes = [];

  function add(method, pattern, handler) {
    const upperMethod = method.toUpperCase();
    const segments = splitPath(pattern);
    routes.push({ method: upperMethod, pattern, segments, handler });
    routes.sort(compareRoutes);
    return router;
  }

  function match(method, rawUrl) {
    const upperMethod = method.toUpperCase();
    const qIndex = rawUrl.indexOf('?');
    const pathPart = qIndex === -1 ? rawUrl : rawUrl.slice(0, qIndex);
    const queryPart = qIndex === -1 ? '' : rawUrl.slice(qIndex + 1);
    const reqSegs = splitPath(pathPart);
    const query = parseQuery(queryPart);

    const candidateMethods = upperMethod === 'HEAD' ? ['HEAD', 'GET'] : [upperMethod];
    for (const candidateMethod of candidateMethods) {
      for (const route of routes) {
        if (route.method !== candidateMethod) continue;
        const params = matchSegments(route.segments, reqSegs);
        if (params !== null) {
          return {
            handler: route.handler,
            params,
            query,
            matchedMethod: candidateMethod,
            pattern: route.pattern,
            isHeadFallback: upperMethod === 'HEAD' && candidateMethod === 'GET',
          };
        }
      }
    }
    return null;
  }

  const router = {
    add,
    get: (pattern, handler) => add('GET', pattern, handler),
    post: (pattern, handler) => add('POST', pattern, handler),
    head: (pattern, handler) => add('HEAD', pattern, handler),
    match,
  };

  return router;
}
