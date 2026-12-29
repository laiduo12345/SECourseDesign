<script setup lang="ts">
import { inject, nextTick, onMounted, onUnmounted, ref, watch, type Ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { apiRequest, type Schema } from '../api/client'
import { kindName } from '../posts'

import { articleProgress } from './articleProgress'

const props = defineProps<{ post: Schema['PostSummary']; resume?: number }>()
const route = useRoute()
const router = useRouter()
const emit = defineEmits<{ restored: [] }>()
const searchHost = inject<Ref<HTMLElement | undefined> | undefined>('searchHost', undefined)
const list = ref<HTMLElement>()
const sheet = ref<HTMLDialogElement>()
const opened = ref(false)
const progress = ref(0)
const copyLabel = ref('复制章节链接')
let frame = 0
let observer: ResizeObserver | undefined
let timer: number | undefined
let article: HTMLElement | null
function reveal() {
  const box = list.value
  const selected = box?.querySelector('[aria-current]')
  if (!box || !selected) return
  const bounds = box.getBoundingClientRect()
  const row = selected.getBoundingClientRect()
  if (row.top < bounds.top || row.bottom > bounds.bottom) {
    box.scrollTop += row.top - bounds.top - (bounds.height - row.height) / 2
  }
}
async function showSheet() {
  opened.value = true
  await nextTick()
  sheet.value?.showModal()
  reveal()
}
async function copyLink() {
  const url = new URL(location.href)
  url.hash = active.value
  try {
    await navigator.clipboard.writeText(url.href)
    copyLabel.value = '链接已复制'
  } catch {
    window.prompt('复制章节链接', url.href)
  }
  window.clearTimeout(timer)
  timer = window.setTimeout(() => copyLabel.value = '复制章节链接', 1800)
}
function schedule() {
  if (!frame) frame = requestAnimationFrame(track)
}
const links = ref<{ id: string; label: string; depth?: number }[]>([])
const active = ref('post-start')
const related = ref<Schema['PostSummary'][]>([])
let sections: HTMLElement[] = []
function track() {
  frame = 0
  const top = (document.querySelector('.site-header')?.clientHeight || 0) + 16
  const offset = top + 28
  if (article) progress.value = articleProgress(article.getBoundingClientRect(), top, window.innerHeight)
  if (opened.value && window.innerWidth > 800) sheet.value?.close()
  let current = 'post-start'
  for (const section of sections) {
    if (section.getBoundingClientRect().top <= offset) current = section.id
  }
  if (window.scrollY > 0 && window.scrollY + window.innerHeight >= document.documentElement.scrollHeight - 2) {
    current = sections.at(-1)?.id ?? current
  }
  active.value = current
  void nextTick(reveal)
}
function jump(id: string) {
  if (sheet.value?.open) sheet.value.close()
  const hash = '#' + id
  if (route.hash === hash) restorePosition()
  else void router.replace({ path:route.path, query:route.query, hash })
}
defineExpose({ jump })
let cancelRestore: (() => void) | undefined
watch(() => route.hash, () => {
  if (route.name !== 'post' || route.params.postId !== props.post.id) return
  cancelRestore?.()
  if (route.hash) restorePosition()
}, {flush:'post'})
function restorePosition() {
  const y = props.resume
  const anchor = route.hash.slice(1)
  const target = sections.find(section => section.id === anchor)
  const align = () => {
    if (y !== undefined) window.scrollTo(0, y)
    else if (target) {
      target.focus({preventScroll:true})
      target.scrollIntoView()
    }
    schedule()
  }
  if (y !== undefined) emit('restored')
  // Until the first batch of answers renders, the comment section is too high.
  const discussion = document.querySelector('.discussion[aria-busy="true"]')
  const belowArticle = y !== undefined
    ? y + window.innerHeight > (article?.getBoundingClientRect().bottom ?? 0) + window.scrollY
    : anchor === 'comments' || anchor === 'answers'
  if (!discussion || !belowArticle) return align()
  const events = new AbortController()
  const pending = new MutationObserver(() => {
    if (discussion.getAttribute('aria-busy') === 'true') return
    cancelRestore?.()
    align()
  })
  cancelRestore = () => {
    pending.disconnect()
    events.abort()
  }
  pending.observe(discussion, { attributes: true, attributeFilter: ['aria-busy'] })
  for (const event of ['pointerdown', 'keydown', 'wheel', 'touchstart']) {
    window.addEventListener(event, cancelRestore, { signal: events.signal, passive: true })
  }
}
onMounted(async () => {
  const headings = document.querySelectorAll<HTMLElement>('#post-start .markdown :is(h1,h2,h3)')
  links.value = [{ id:'post-start', label:'正文' }]
  headings.forEach((heading, i) => {
    if (!heading.textContent?.trim()) return
    heading.id = 'section-' + i
    heading.tabIndex = -1
    links.value.push({id:heading.id, label:heading.textContent.trim(), depth: Number(heading.tagName[1])})
  })
  if (props.post.kind === 'question') links.value.push({id:'answers', label:'独立答案'})
  links.value.push({id:'comments', label:props.post.kind === 'question' ? '追问与评论' : '评论'})
  sections = links.value.flatMap(link => document.getElementById(link.id) ?? [])
  article = document.getElementById('post-start')
  if (article && typeof ResizeObserver !== 'undefined') {
    observer = new ResizeObserver(schedule)
    observer.observe(article)
  }
  window.addEventListener('scroll', schedule, {passive:true})
  window.addEventListener('resize', schedule)
  frame = requestAnimationFrame(() => {
    restorePosition()
    track()
  })
  const query = new URLSearchParams({ boardId: props.post.boardId, limit: '5' })
  try {
    const page = await apiRequest<Schema['PostPage']>('/posts?' + query)
    related.value = page.items.filter(row => row.id !== props.post.id).slice(0,4)
  } catch { /* Other posts are optional. */ }
})
onUnmounted(() => {
  cancelRestore?.()
  observer?.disconnect()
  window.removeEventListener('scroll', schedule)
  window.removeEventListener('resize', schedule)
  cancelAnimationFrame(frame)
  window.clearTimeout(timer)
})
</script>

<template>
  <aside class="sidebar post-sidebar">
    <Teleport :to="searchHost || 'body'" :disabled="!searchHost">
      <button class="toc-open" aria-haspopup="dialog" @click="showSheet">
        <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true">
          <path d="M1 3h2m2 0h10M1 8h2m2 0h10M1 13h2m2 0h10"/>
        </svg>目录 <b>{{ progress }}%</b>
      </button>
    </Teleport>
    <dialog id="toc-sheet" ref="sheet" aria-label="本页目录" @close="opened = false" @click.self="sheet?.close()" />
    <Teleport v-if="sheet" :to="sheet" :disabled="!opened">
      <nav class="panel side-card contents" aria-label="本页目录">
        <h2>本页目录 <button v-if="opened" type="button" class="plain" @click="sheet?.close()">关闭</button>
          <button v-else class="plain" aria-live="polite" @click="copyLink">{{ copyLabel }}</button>
        </h2>
        <div class="meter">正文阅读进度 <strong>{{ progress }}%</strong></div>
        <progress aria-label="正文阅读进度" :value="progress" max="100" />
        <div ref="list" class="chapters">
          <a v-for="link in links" :key="link.id" :href="'#'+link.id"
            :aria-current="link.id === active ? 'location' : undefined"
            :style="{paddingLeft: (link.depth ? 12 + link.depth * 6 : 12) + 'px'}"
            @click.prevent="jump(link.id)">{{ link.label }}</a>
        </div>
        <button v-if="opened" class="plain copy" aria-live="polite" @click="copyLink">{{ copyLabel }}</button>
      </nav>
    </Teleport>
    <section v-if="related.length" class="panel side-card related">
      <h2>同板块讨论</h2>
      <RouterLink v-for="row in related" :key="row.id" :to="'/posts/' + row.id">
        <span class="kind" :class="row.kind">{{ kindName[row.kind] }}</span>{{ row.title }}
      </RouterLink>
    </section>
  </aside>
</template>

<style scoped>
.post-sidebar { position: sticky; top: calc(var(--header) + 16px) }
.toc-open { display: none }
.chapters { max-height: min(40vh, 370px); overflow: auto; overscroll-behavior: contain; scrollbar-width: thin; overflow-wrap: anywhere }
.meter { display: flex; justify-content: space-between; font-size: 13px; color: var(--muted) }
.meter strong, .toc-open b, .copy { color: var(--blue); font-variant-numeric: tabular-nums }
progress { appearance: none; display: block; width: 100%; height: 5px; margin: 7px 0 15px; border: none; border-radius: 3px; background: var(--subtle); overflow: hidden }
progress::-webkit-progress-bar { background: var(--subtle) }
progress::-webkit-progress-value { background: var(--blue) }
progress::-moz-progress-bar { background: var(--blue) }
.contents a:focus-visible { outline-offset: -2px }
#toc-sheet { width: 100%; margin: auto 0 0; padding: 0; max-width: none; border-radius: 18px 18px 0 0 }
#toc-sheet .contents { border: none; padding-bottom: max(16px, env(safe-area-inset-bottom)) }
#toc-sheet .chapters { max-height: 52dvh }
#toc-sheet a { padding-block: 10px }
.copy { margin-top: 12px; width: 100% }
.contents a { display: block; border-left: 2px solid var(--line); padding: 6px 0; color: var(--muted) }
.contents [aria-current] { border-color: var(--blue); color: var(--blue); font-weight: 600; background: linear-gradient(90deg, var(--soft), white) }
.related a { display: block; color: var(--text); padding: 10px 0 }
.related a + a { border-top: 1px solid var(--line) }
.related a:last-child { padding-bottom: 0 }
.related span { margin-right: 7px }
.post-sidebar a:hover { color: var(--blue); text-decoration: none }
@media(max-width: 800px) {
  .post-sidebar { position: static; margin-top: 16px }
  .post-sidebar > .contents { display: none }
  .toc-open { flex: none; display: flex; align-items: center; gap: 5px; height: 38px; padding: 6px 10px; font-size: 14px; border-radius: 9px; background: var(--soft); border-color: #d5e4ff; color: var(--blue) }
  .toc-open b { min-width: 35px; font-size: 13px }
  :global(.search-host:has(.toc-open)) { display: flex; gap: 8px }
  :global(.search-host:has(.toc-open) .search) { min-width: 0; flex: 1 }
}
</style>
