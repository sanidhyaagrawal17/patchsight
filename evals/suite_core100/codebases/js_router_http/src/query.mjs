export function stripTrailingSlash(path) {
  if (!path || path === '/') return '/';
  let end = path.length;
  while (end > 1 && path.charCodeAt(end - 1) === 47) {
    end -= 1;
  }
  return path.slice(0, end);
}

export function normalizeUrlPath(rawUrl) {
  const qIndex = rawUrl.indexOf('?');
  const path = qIndex === -1 ? rawUrl : rawUrl.slice(0, qIndex);
  const query = qIndex === -1 ? '' : rawUrl.slice(qIndex);
  const normalized = stripTrailingSlash(path.startsWith('/') ? path : `/${path}`);
  return `${normalized}${query}`;
}

function decodeFormComponent(value) {
  return decodeURIComponent(value.replace(/\+/g, ' '));
}

export function parseQuery(queryString) {
  const result = {};
  if (!queryString) return result;
  const cleaned = queryString.startsWith('?') ? queryString.slice(1) : queryString;
  if (!cleaned) return result;

  for (const part of cleaned.split('&')) {
    if (!part) continue;
    const eqIndex = part.indexOf('=');
    const rawKey = eqIndex === -1 ? part : part.slice(0, eqIndex);
    const rawVal = eqIndex === -1 ? '' : part.slice(eqIndex + 1);
    const key = decodeFormComponent(rawKey);
    const val = decodeFormComponent(rawVal);

    if (Object.prototype.hasOwnProperty.call(result, key)) {
      if (Array.isArray(result[key])) {
        result[key].push(val);
      } else {
        result[key] = [result[key], val];
      }
    } else {
      result[key] = val;
    }
  }
  return result;
}
