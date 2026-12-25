export function parseCookies(header) {
  const cookies = {};
  if (!header || typeof header !== 'string') return cookies;

  for (const pair of header.split(';')) {
    const trimmed = pair.trim();
    if (!trimmed) continue;
    const eqIndex = trimmed.indexOf('=');
    if (eqIndex === -1) continue;
    const name = trimmed.slice(0, eqIndex).trim();
    const rawValue = trimmed.slice(eqIndex + 1).trim();
    if (!name) continue;
    cookies[name] = decodeURIComponent(rawValue);
  }
  return cookies;
}

export function serializeCookie(name, value, options = {}) {
  const parts = [`${name}=${encodeURIComponent(value)}`];

  if (options.maxAge !== undefined && options.maxAge !== null) {
    parts.push(`Max-Age=${Math.floor(options.maxAge)}`);
  }
  if (options.domain) {
    parts.push(`Domain=${options.domain}`);
  }
  if (options.path) {
    parts.push(`Path=${options.path}`);
  }
  if (options.httpOnly) {
    parts.push('HttpOnly');
  }
  if (options.secure) {
    parts.push('Secure');
  }
  if (options.sameSite) {
    const normalized = String(options.sameSite).toLowerCase();
    const map = { strict: 'Strict', lax: 'Lax', none: 'None' };
    if (!map[normalized]) {
      throw new TypeError(`Invalid SameSite value: ${options.sameSite}`);
    }
    parts.push(`SameSite=${map[normalized]}`);
  }

  return parts.join('; ');
}
