function parseMediaRange(raw, index) {
  const parts = raw.split(';').map((p) => p.trim()).filter(Boolean);
  if (parts.length === 0) return null;
  const type = parts[0].toLowerCase();
  let q = 1;
  let specificity = 0;

  if (type === '*/*') {
    specificity = 0;
  } else if (type.endsWith('/*')) {
    specificity = 1;
  } else {
    specificity = 2;
  }

  for (let i = 1; i < parts.length; i += 1) {
    const [k, v] = parts[i].split('=').map((s) => s.trim());
    if (k.toLowerCase() === 'q') {
      const parsed = Number.parseFloat(v);
      q = Number.isFinite(parsed) ? parsed : 0;
    }
  }

  return { type, q, specificity, index };
}

function matchesType(pattern, offered) {
  if (pattern === '*/*') return true;
  if (pattern.endsWith('/*')) {
    const prefix = pattern.slice(0, pattern.indexOf('/'));
    return offered.startsWith(`${prefix}/`);
  }
  return pattern === offered;
}

export function negotiateAccept(acceptHeader, availableTypes) {
  if (!availableTypes || availableTypes.length === 0) return null;
  if (!acceptHeader || !acceptHeader.trim()) return availableTypes[0];

  const ranges = acceptHeader
    .split(',')
    .map((entry, idx) => parseMediaRange(entry, idx))
    .filter((item) => item !== null && item.q > 0)
    .sort((a, b) => {
      if (b.q !== a.q) return b.q - a.q;
      if (b.specificity !== a.specificity) return b.specificity - a.specificity;
      return a.index - b.index;
    });

  for (const range of ranges) {
    for (const offered of availableTypes) {
      if (matchesType(range.type, offered.toLowerCase())) {
        return offered;
      }
    }
  }

  return null;
}
