// WCAG contrast helpers and the repair a brand board applies before showing a palette.
const expand = (h) => (h.length === 4 ? "#" + [...h.slice(1)].map((c) => c + c).join("") : h).toLowerCase();
const rgb = (h) => { h = expand(h); return [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16)); };
const hex = (v) => "#" + v.map((n) => Math.max(0, Math.min(255, Math.round(n))).toString(16).padStart(2, "0")).join("");
const lin = (c) => { c /= 255; return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; };
export const luminance = (h) => { const [r, g, b] = rgb(h); return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b); };

/** WCAG contrast ratio of two hex colors, 1 to 21. */
export function ratio(a, b) {
  const [x, y] = [luminance(a), luminance(b)].sort((p, q) => q - p);
  return (x + 0.05) / (y + 0.05);
}

/**
 * Move `fg` toward white or black (whichever helps against `bg`) until it reaches `min`.
 * Returns the best it could do; the caller must compare the ratio, because a mid-tone ground
 * can make `min` unreachable in the chosen direction.
 */
export function lift(fg, bg, min) {
  if (ratio(fg, bg) >= min) return fg;
  const target = luminance(bg) < 0.4 ? [255, 255, 255] : [0, 0, 0];
  const base = rgb(fg);
  let best = fg;
  for (let t = 0.02; t <= 1.0001; t += 0.02) {
    const c = hex(base.map((v, i) => v + (target[i] - v) * t));
    best = c;
    if (ratio(c, bg) >= min) return c;
  }
  return best;
}

/**
 * Lift ink to 4.5:1 against ground, derive `palette.accentText` (small accent text, 4.5:1) when the exact accent fails there, and
 * the light ink against the light ground, and derives `palette.lightAccent` when the accent fails on the light ground. Pure. Every note states what actually happened,
 * including when the target was not reached.
 */
export function fixContrast(direction) {
  const d = JSON.parse(JSON.stringify(direction));
  const notes = [];
  const p = d.palette;
  const fix = (key, bgKey, min, label) => {
    if (!p[key] || !p[bgKey]) return;
    const before = ratio(p[key], p[bgKey]);
    if (before >= min) return;
    const next = lift(p[key], p[bgKey], min);
    const after = ratio(next, p[bgKey]);
    notes.push(after >= min
      ? `${label} ${p[key]} on ${p[bgKey]} was ${before.toFixed(1)}:1, lifted to ${next} (${after.toFixed(1)}:1)`
      : `${label} ${p[key]} on ${p[bgKey]} was ${before.toFixed(1)}:1 and could only be lifted to ${next} (${after.toFixed(1)}:1; target ${min}:1 not reached)`);
    p[key] = next;
  };
  fix("ink", "ground", 4.5, "ink");
  // THE BRAND ACCENT IS NEVER MOVED (#66). A saturated accent on a dark ground (dc0000 on 252525) fails
  // 4.5:1 as small text, and lifting it made the exact brand red impossible to hold for marks and fills.
  // The accent stays exact; small accent text (labels, links) gets its own token, accentText, lifted to 4.5:1.
  if (p.accent && p.ground) {
    const before = ratio(p.accent, p.ground);
    const kept = p.accentText && ratio(p.accentText, p.ground) >= 4.5;
    if (before < 4.5 && !kept) {
      const next = lift(p.accentText || p.accent, p.ground, 4.5);
      const after = ratio(next, p.ground);
      const large = before >= 3 ? "" : `; the accent itself is under 3:1, so it reads only as a large fill, never as a thin line or large text`;
      notes.push(after >= 4.5
        ? `accent ${p.accent} on ${p.ground} is ${before.toFixed(1)}:1: kept exact for marks and fills, and small accent text uses accentText ${next} (${after.toFixed(1)}:1)${large}`
        : `accent ${p.accent} on ${p.ground} is ${before.toFixed(1)}:1: kept exact for marks and fills, and accentText could only be lifted to ${next} (${after.toFixed(1)}:1; target 4.5:1 not reached)${large}`);
      p.accentText = next;
    }
  }
  fix("lightInk", "lightGround", 4.5, "light ink");
  // Light mode: the dark-mode accent is rarely right on a light ground. When it fails there, derive a
  // lightAccent: the closest darkening of the accent (or of a weak supplied lightAccent) that reaches 4.5:1.
  if (p.lightGround) {
    const base = p.lightAccent || p.accent;
    const before = ratio(base, p.lightGround);
    if (before < 4.5) {
      const next = lift(base, p.lightGround, 4.5);
      const after = ratio(next, p.lightGround);
      notes.push(after >= 4.5
        ? `light accent ${base} on ${p.lightGround} was ${before.toFixed(1)}:1, darkened to ${next} (${after.toFixed(1)}:1)`
        : `light accent ${base} on ${p.lightGround} was ${before.toFixed(1)}:1 and could only be darkened to ${next} (${after.toFixed(1)}:1; target 4.5:1 not reached)`);
      p.lightAccent = next;
    }
  }
  return { direction: d, notes };
}
