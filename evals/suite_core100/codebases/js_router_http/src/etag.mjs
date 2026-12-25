export function parseETag(tag) {
  if (typeof tag !== 'string') return null;
  const trimmed = tag.trim();
  if (!trimmed) return null;
  if (trimmed === '*') return { weak: false, value: '*', wildcard: true };
  const weak = trimmed.startsWith('W/');
  const opaque = weak ? trimmed.slice(2).trim() : trimmed;
  if (!opaque.startsWith('"') || !opaque.endsWith('"')) {
    return null;
  }
  return { weak, value: opaque, wildcard: false };
}

export function matchETag(ifNoneMatchHeader, currentETag) {
  if (!ifNoneMatchHeader || !currentETag) return false;
  const current = parseETag(currentETag);
  if (!current) return false;

  const candidates = ifNoneMatchHeader.split(',').map((s) => s.trim()).filter(Boolean);
  for (const rawCandidate of candidates) {
    const candidate = parseETag(rawCandidate);
    if (!candidate) continue;
    if (candidate.wildcard) return true;
    // RFC 9110 weak comparison for If-None-Match: opaque tag values match regardless of W/ prefix
    if (candidate.value === current.value) {
      return true;
    }
  }
  return false;
}

export function strongMatchETag(ifMatchHeader, currentETag) {
  if (!ifMatchHeader || !currentETag) return false;
  const current = parseETag(currentETag);
  if (!current || current.weak) return false;

  const candidates = ifMatchHeader.split(',').map((s) => s.trim()).filter(Boolean);
  for (const rawCandidate of candidates) {
    const candidate = parseETag(rawCandidate);
    if (!candidate || candidate.weak) continue;
    if (candidate.wildcard) return true;
    if (candidate.value === current.value) return true;
  }
  return false;
}
