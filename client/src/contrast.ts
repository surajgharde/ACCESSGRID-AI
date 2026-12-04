// WCAG 2.2 contrast arithmetic, used by the stylesheet regression test.
// Pure functions with no DOM access so they run under jsdom and in Node.
export type Rgb = [number, number, number]

export function parseHex(value: string): Rgb {
  const hex = value.trim().replace('#', '')
  const full = hex.length === 3 ? [...hex].map(part => part + part).join('') : hex
  if (!/^[0-9a-fA-F]{6}$/.test(full)) throw new Error(`Not a six-digit hex colour: ${value}`)
  return [0, 2, 4].map(index => parseInt(full.slice(index, index + 2), 16)) as Rgb
}

/** Resolves CSS color-mix(in srgb, <a> <percent>%, <b>) the way browsers do for opaque colours. */
export function mix(a: Rgb, percent: number, b: Rgb): Rgb {
  const weight = percent / 100
  return a.map((channel, index) => Math.round(channel * weight + b[index] * (1 - weight))) as Rgb
}

const channel = (value: number) => {
  const ratio = value / 255
  return ratio <= 0.04045 ? ratio / 12.92 : ((ratio + 0.055) / 1.055) ** 2.4
}

export const relativeLuminance = ([r, g, b]: Rgb) =>
  0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)

export function contrastRatio(a: Rgb, b: Rgb) {
  const [high, low] = [relativeLuminance(a), relativeLuminance(b)].sort((x, y) => y - x)
  return (high + 0.05) / (low + 0.05)
}

/**
 * Reads `--token:#hex` declarations out of one CSS rule block. The stylesheet is the single
 * source of truth for the palette, so the test fails if a token is edited to a failing value.
 */
export function readTokens(css: string, selector: string): Record<string, string> {
  const start = css.indexOf(selector + '{')
  if (start < 0) throw new Error(`Rule not found: ${selector}`)
  const open = start + selector.length
  const end = css.indexOf('}', open)
  if (end < 0) throw new Error(`Unterminated rule: ${selector}`)
  const block = css.slice(open + 1, end)
  const tokens: Record<string, string> = {}
  for (const [, name, hex] of block.matchAll(/--([a-z-]+)\s*:\s*(#[0-9a-fA-F]{3,6})\b/g)) tokens[name] = hex
  return tokens
}
