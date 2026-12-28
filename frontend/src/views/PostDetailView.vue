<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ApiError, apiRequest, explain, type Schema } from '../api/client'
import { useSession } from '../session'
import ReportForm from '../community/ReportForm.vue'
import PostManagement from '../community/PostManagement.vue'
import Discussion from '../community/Discussion.vue'
import MarkdownBody from '../components/MarkdownBody.vue'
import { dateText, kindName } from '../posts'
import '../reading.css'

const route = useRoute()
const router = useRouter()
const session = useSession()
const report = ref<InstanceType<typeof ReportForm>>()
const post = ref<Schema['Post']>()
const action = ref<'edit' | 'delete'>()
const saved = ref(false)
let deferredRefresh = false
const error = ref('')
const missing = ref(false)
let generation = 0

async function load(afterEdit = false) {
  const current = ++generation
  action.value = undefined
  deferredRefresh = false
  saved.value = false
  post.value = undefined
  error.value = ''
  missing.value = false
  try {
    const data = await apiRequest<Schema['Post']>('/posts/' + route.params.postId)
    if (current !== generation) return
    post.value = data
    saved.value = afterEdit
  } catch (e) {
    if (current !== generation) return
    missing.value = e instanceof ApiError && e.status === 404
    error.value = missing.value ? '帖子已不可用或无权访问。' : explain(e)
  }
}
function revisit() {
  if (document.hidden) return
  // Keep the author's input and original version together across tab switches.
  if (action.value) deferredRefresh = true
  else void load()
}
function cancel(refresh: boolean) {
  action.value = undefined
  if (refresh || deferredRefresh) void load()
}
function deleted() {
  action.value = undefined
  post.value = undefined
  session.notice = '帖子已删除。'
  if (window.history.state?.fromPosts) router.back()
  else void router.replace('/')
}
watch(() => route.params.postId, () => void load(), { immediate: true })
onMounted(() => document.addEventListener('visibilitychange', revisit))
onBeforeUnmount(() => {
  ++generation
  document.removeEventListener('visibilitychange', revisit)
})
function back() {
  if (window.history.state?.fromPosts) router.back()
  else void router.push('/')
}
function http(url: string) {
  try { return ['https:', 'http:'].includes(new URL(url).protocol) } catch { return false }
}
</script>

<template>
  <main class="detail">
    <button type="button" class="plain back" @click="back">← 返回列表</button>
    <div v-if="error" class="panel message" role="alert">{{ error }} <button @click="load()">重新加载</button></div>
    <template v-else-if="post">
      <article class="panel article">
        <div class="meta"><span class="kind">{{ kindName[post.summary.kind] }}</span>
          <RouterLink v-if="post.summary.authorId" :to="{ name: 'member', params: { memberId: post.summary.authorId } }">
            {{ post.summary.authorName || '成员 ' + post.summary.authorId }}
          </RouterLink>
          <span v-else>{{ post.summary.authorName || '社区收录' }}</span>
          · {{ dateText(post.summary.publishedAt) }}
          <span v-if="post.version > 1 && post.summary.updatedAt">编辑于 {{ dateText(post.summary.updatedAt) }}</span>
          <div v-if="session.memberId && session.memberId === post.summary.authorId" class="author-tools">
            <button class="plain" type="button" @click="action = 'edit'">编辑帖子</button>
            <button class="plain remove" type="button" @click="action = 'delete'">删除帖子</button>
            <PostManagement v-if="action" :action="action" :post="post"
              @cancel="cancel" @saved="load(true)" @deleted="deleted" />
          </div>
        </div>
        <p v-if="saved" class="notice" role="status">修改已保存。</p>
        <h1>{{ post.summary.title }}</h1>
        <div class="tags"><span v-for="tag in post.summary.tags" :key="tag">{{ tag }}</span></div>
        <aside v-if="post.summary.kind === 'external'" class="source">
          <p v-if="post.summary.source">来源　{{ post.summary.source }}</p>
          <p v-if="post.attribution && post.attribution !== post.summary.source">署名　{{ post.attribution }}</p>
          <p v-if="post.summary.recommendedBy">推荐人　{{ post.summary.recommendedBy }}</p>
          <p v-if="post.reason">推荐理由　{{ post.reason }}</p>
          <a v-if="post.originalUrl && http(post.originalUrl)" :href="post.originalUrl" target="_blank" rel="noopener noreferrer nofollow">阅读原文 ↗</a>
        </aside>
        <MarkdownBody v-if="post.bodyMarkdown" :source="post.bodyMarkdown" />
        <button v-if="session.memberId" class="plain" @click="report?.open()">举报帖子</button>
      </article>
      <ReportForm v-if="session.memberId" ref="report" :key="session.memberId + ':' + post.summary.id" :post-id="post.summary.id" />
      <Discussion :can-report="!!session.memberId" @report="id => report?.open(id)" class="panel discussion" :post-id="post.summary.id" :request="apiRequest"
        :question="post.summary.kind === 'question'" :can-write="!!session.memberId && !post.summary.locked"
        :is-author="!!session.memberId && session.memberId === post.summary.authorId && !post.summary.locked" />
    </template>
    <p v-else class="message" role="status">正在加载帖子…</p>
  </main>
</template>

<style scoped>
.author-tools { margin-left: auto; display: flex; gap: 18px; font-size: 14px }
.author-tools button { color: var(--blue) }
.author-tools .remove { color: #b02a24 }
.author-tools button:hover { text-decoration: underline }
</style>
