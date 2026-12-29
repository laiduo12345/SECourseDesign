<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'
import { apiRequest, type Schema } from '../api/client'
import { kindName } from '../posts'

const props = defineProps<{ post: Schema['PostSummary'] }>()
const links = ref<{ id: string; label: string; depth?: number }[]>([])
const active = ref('post-start')
const related = ref<Schema['PostSummary'][]>([])
let sections: HTMLElement[] = []
function track() {
  const offset = (document.querySelector('.site-header')?.clientHeight || 0) + 45
  let current = 'post-start'
  for (const section of sections) {
    if (section.getBoundingClientRect().top <= offset) current = section.id
  }
  if (window.scrollY > 0 && window.scrollY + window.innerHeight >= document.documentElement.scrollHeight - 2) {
    current = sections.at(-1)?.id ?? current
  }
  active.value = current
}
function jump(id: string) {
  const target = document.getElementById(id)
  target?.focus({preventScroll:true})
  target?.scrollIntoView()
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
  track()
  window.addEventListener('scroll', track, {passive:true})
  const query = new URLSearchParams({ boardId: props.post.boardId, limit: '5' })
  try {
    const page = await apiRequest<Schema['PostPage']>('/posts?' + query)
    related.value = page.items.filter(row => row.id !== props.post.id).slice(0,4)
  } catch { /* Other posts are optional. */ }
})
onUnmounted(() => window.removeEventListener('scroll', track))
</script>

<template>
  <aside class="sidebar post-sidebar">
    <nav class="panel side-card contents" aria-label="本页目录">
      <h2>本页目录</h2>
      <a v-for="link in links" :key="link.id" :href="'#'+link.id"
        :aria-current="link.id === active ? 'location' : undefined"
        :style="{paddingLeft: (link.depth ? 16 + link.depth * 6 : 12) + 'px'}"
        @click.prevent="jump(link.id)">{{ link.label }}</a>
    </nav>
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
.contents { max-height: min(45vh, 440px); overflow: auto }
.contents a { display: block; border-left: 2px solid var(--line); padding: 6px 0; color: var(--muted) }
.contents [aria-current] { border-color: var(--blue); color: var(--blue); font-weight: 600; background: linear-gradient(90deg, var(--soft), white) }
.related a { display: block; color: var(--text); padding: 10px 0 }
.related a + a { border-top: 1px solid var(--line) }
.related a:last-child { padding-bottom: 0 }
.related span { margin-right: 7px }
.post-sidebar a:hover { color: var(--blue); text-decoration: none }
@media(max-width: 800px) {
  .post-sidebar { position: static; margin-top: 16px }
  .contents { display: none }
}
</style>
