export function articleProgress(rect: Pick<DOMRect, 'top'|'height'>, header: number, viewport: number) {
  const distance = rect.height - (viewport - header)
  if (rect.top + rect.height <= viewport + 1) return 100
  if (distance <= 0) return 0
  return Math.max(0, Math.floor(100 * (header - rect.top) / distance))
}
