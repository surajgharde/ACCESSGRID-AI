// Remove repeated seed annotations only where a surrounding notice identifies samples.
export function displayTitle(value: string, isDemo?: boolean): string {
  if (!isDemo) return value
  return value.replace(/^DEMO\s*[—–:·-]?\s*/i, '').replace(/\s*\(demo\)\s*$/i, '').replace(/\s*[—–:·-]\s*DEMO(?: area)?\s*$/i, '').trim()
}
