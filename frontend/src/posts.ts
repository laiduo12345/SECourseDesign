import type { Schema } from './api/client'
export const kindName: Record<Schema['PostSummary']['kind'], string> = {
  article: '文章', discussion: '讨论', question: '问答', external: '外链',
}
export function dateText(iso: string) {
  return new Date(iso).toLocaleString('zh-CN', { year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })
}

export function shortDate(iso: string) {
  const minutes = Math.floor((Date.now() - Date.parse(iso)) / 60000)
  if (minutes < 1) return '刚刚'
  if (minutes < 60) return minutes + ' 分钟前'
  if (minutes < 1440) return Math.floor(minutes / 60) + ' 小时前'
  if (minutes < 10080) return Math.floor(minutes / 1440) + ' 天前'
  const date = new Date(iso)
  return date.toLocaleDateString('zh-CN', { year: date.getFullYear() === new Date().getFullYear() ? undefined : 'numeric', month: 'short', day: 'numeric' })
}

export function excerpt(text: string) {
  return text.split(/\n\s*\n/)[0].replace(/^#{1,6}\s+/, '').replace(/\[([^\]]+)\]\([^)]+\)/g, '$1')
    .replace(/\*\*([^*]+)\*\*|`([^`]+)`/g, '$1$2')
}

const boardColors = ['#0284c7','#169568','#5254dd','#9356d3','#d47c15','#dd506d']
export const boardColor = (id: string) => boardColors[(Number(id) - 1) % boardColors.length]
export const qualities: Record<string, string> = {normal:'普通', candidate:'候选', featured:'精选', downranked:'降权'}
export const defaultFilters = {entry:'latest', q:'', boardId:'', tag:'', kind:'', sort:'latest', quality:'', source:'', authorId:''}
export type Filters = typeof defaultFilters

// Store only navigation metadata. Re-read every page on return to avoid stale visibility.
export const position = { url: '', pages: 1, scroll: 0, focus: '' }
