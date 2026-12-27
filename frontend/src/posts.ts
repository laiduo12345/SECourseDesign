import type { Schema } from './api/client'
export const kindName: Record<Schema['PostSummary']['kind'], string> = {
  article: '文章', discussion: '讨论', question: '问答', external: '外链',
}
export function dateText(iso: string) {
  return new Date(iso).toLocaleString('zh-CN', { year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })
}

// Store only navigation metadata. Re-read every page on return to avoid stale visibility.
export const position = { url: '', pages: 1, scroll: 0, focus: '' }
