<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ApiError, apiRequest, explain, type Schema } from '../api/client'
import { useSession } from '../session'
import ReportForm from '../community/ReportForm.vue'
import PostManagement from '../community/PostManagement.vue'
import Discussion from '../community/Discussion.vue'
import { provideDiscussionInputs } from '../community/discussionInputs'
import MarkdownBody from '../components/MarkdownBody.vue'
import { dateText, kindName, shortDate } from '../posts'
import Avatar from '../components/Avatar.vue'
import PostStatus from '../components/PostStatus.vue'
import PostSidebar from '../components/PostSidebar.vue'
import '../reading.css'

const route = useRoute()
const router = useRouter()
const session = useSession()
const clearInputs = provideDiscussionInputs()
const report = ref<InstanceType<typeof ReportForm>>()
const boards = ref<Record<string,string>>({})
onMounted(async () => {
  try {
    const data = await apiRequest<Schema['Catalog']>('/catalog')
    boards.value = Object.fromEntries(data.boards.map(b => [b.id,b.name]))
  } catch { /* A missing board label should not block reading. */ }
})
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
    if (data.summary.locked) clearInputs()
    post.value = data
    saved.value = afterEdit
  } catch (e) {
    if (current !== generation) return
    missing.value = e instanceof ApiError && e.status === 404
    if (missing.value || (e instanceof ApiError && e.status === 403)) clearInputs()
    error.value = missing.value ? '帖子已不可用或无权访问。' : explain(e)
  }
}
let resume: { id: string; top: number } | undefined
function rememberPosition() {
  if (post.value) resume = { id: post.value.summary.id, top: window.scrollY }
}
function refreshDetail() {
  // Keep the author's input and original version together across tab switches.
  if (action.value) deferredRefresh = true
  else void load()
}
async function revisit() {
  if (document.hidden || session.suspended) return
  rememberPosition()
  if (session.ready && session.memberId) {
    // Join the shell's session check. Reloading underneath the recovery dialog
    // would consume the saved scroll position while the document is hidden.
    const current = generation, member = session.memberId
    await session.restore()
    if (generation !== current || !session.ready || session.memberId !== member) return
  }
  refreshDetail()
}
watch(() => session.suspended, (paused, previous) => {
  if (paused && !resume) rememberPosition()
  if (previous && !paused && session.ready && session.memberId) refreshDetail()
})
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
watch(() => route.params.postId, () => {
  clearInputs()
  resume = undefined
  void load()
}, { immediate: true })
onMounted(() => document.addEventListener('visibilitychange', revisit))
onBeforeUnmount(() => {
  ++generation
  document.removeEventListener('visibilitychange', revisit)
})
function back() {
  if (window.history.state?.fromPosts) router.back()
  else void router.push('/')
}
const sidebar = ref<InstanceType<typeof PostSidebar>>()
function http(url: string) {
  try { return ['https:', 'http:'].includes(new URL(url).protocol) } catch { return false }
}
</script>

<template>
  <main class="detail">
    <div class="detail-nav">
      <button type="button" class="plain back" @click="back">← 返回列表</button>
      <template v-if="post">
        <RouterLink v-if="boards[post.summary.boardId]" :to="{path:'/',query:{boardId:post.summary.boardId}}">
          {{ boards[post.summary.boardId] }}
        </RouterLink>
        <a class="jump" :href="post.summary.kind === 'question' ? '#answers' : '#comments'"
          @click.prevent="sidebar?.jump(post.summary.kind === 'question' ? 'answers' : 'comments')">
          {{ post.summary.kind === 'question' ? '查看答案' : '查看评论' }} ↓
        </a>
      </template>
    </div>
    <div v-if="error" class="panel message" role="alert">{{ error }} <button @click="load()">重新加载</button></div>
    <div v-else-if="post" class="detail-grid">
      <div>
        <article class="panel article" id="post-start" tabindex="-1">
          <div class="meta">
            <span class="kind" :class="post.summary.kind">{{ kindName[post.summary.kind] }}</span>
            <PostStatus :item="post.summary" />
          </div>
          <h1>{{ post.summary.title }}</h1>
          <div class="meta byline">
            <Avatar :seed="post.summary.authorId || post.summary.source || post.summary.id" :size="32" />
            <RouterLink v-if="post.summary.authorId" :to="{ name:'member',params:{memberId:post.summary.authorId} }">
              {{ post.summary.authorName || '成员 ' + post.summary.authorId }}
            </RouterLink>
            <span v-else>{{ post.summary.authorName || '社区收录' }}</span>
            <time :title="dateText(post.summary.publishedAt)" :datetime="post.summary.publishedAt">{{ shortDate(post.summary.publishedAt) }}</time>
            <time v-if="post.version > 1 && post.summary.updatedAt" :title="dateText(post.summary.updatedAt)" :datetime="post.summary.updatedAt">编辑于 {{ shortDate(post.summary.updatedAt) }}</time>
          </div>
          <div v-if="post.summary.tags.length" class="tags">
            <RouterLink v-for="tag in post.summary.tags" :key="tag" :to="{path:'/',query:{tag}}"># {{ tag }}</RouterLink>
          </div>
          <p v-if="saved" class="notice" role="status">修改已保存。</p>
          <aside v-if="post.summary.kind === 'external'" class="source">
            <p v-if="post.summary.source">来源　{{ post.summary.source }}</p>
            <p v-if="post.attribution && post.attribution !== post.summary.source">署名　{{ post.attribution }}</p>
            <p v-if="post.summary.recommendedBy">推荐人　{{ post.summary.recommendedBy }}</p>
            <p v-if="post.reason">推荐理由　{{ post.reason }}</p>
            <a v-if="post.originalUrl && http(post.originalUrl)" :href="post.originalUrl" target="_blank" rel="noopener noreferrer nofollow">阅读原文 ↗</a>
          </aside>
          <MarkdownBody v-if="post.bodyMarkdown" :source="post.bodyMarkdown" />
          <div v-if="session.memberId" class="post-tools">
            <button class="plain" @click="report?.open()">举报帖子</button>
            <div v-if="session.memberId === post.summary.authorId" class="author-tools">
              <button class="plain" type="button" @click="action = 'edit'">编辑帖子</button>
              <button class="plain remove" type="button" @click="action = 'delete'">删除帖子</button>
              <PostManagement v-if="action" :action="action" :post="post"
                @cancel="cancel" @saved="load(true)" @deleted="deleted" />
            </div>
          </div>
        </article>
        <ReportForm v-if="session.memberId" ref="report" :key="session.memberId + ':' + post.summary.id" :post-id="post.summary.id" />
        <Discussion :owner="post.summary.authorId" :can-report="!!session.memberId" @report="id => report?.open(id)" class="discussion"
          :post-id="post.summary.id" :request="apiRequest" :locked="post.summary.locked"
          :intent="route.hash" @resumed="router.replace({path:route.path, query:route.query})"
          :question="post.summary.kind === 'question'" :can-write="!!session.memberId && !post.summary.locked"
          :is-author="!!session.memberId && session.memberId === post.summary.authorId && !post.summary.locked">
          <template #guest="{ hash, label }">
            <RouterLink class="participate" :class="{ inline: label === '回复' }"
              :to="{path:'/login',query:{resume:route.fullPath.split('#')[0] + hash}}">登录后{{ label }}</RouterLink>
          </template>
        </Discussion>
      </div>
      <PostSidebar ref="sidebar" :post="post.summary" :resume="resume?.id === post.summary.id ? resume.top : undefined" @restored="resume = undefined" />
    </div>
    <p v-else class="message" role="status">正在加载帖子…</p>
  </main>
</template>

<style scoped>
.participate { display: block; text-align: center; color: var(--blue); background: var(--soft); border-radius: 9px; padding: 12px; font-weight: 600 }
.participate.inline { font-size: 14px; background: none; font-weight: 500; padding: 4px 0 }
.detail-nav, .post-tools, .author-tools { display: flex; align-items: center; gap: 16px; font-size: 14px }
.detail-nav { margin-bottom: 14px }
.detail-nav a:not(.jump) { padding-left: 16px; border-left: 1px solid var(--line); color: var(--muted) }
.jump { margin-left: auto; display: none; flex-shrink: 0 }
.article { padding: clamp(18px, 3vw, 32px) }
.article h1 { font-size: clamp(21px, 3vw, 28px); line-height: 1.4; margin: 10px 0 14px }
.byline a { font-weight: 600 }
.article .tags { margin-top: 14px }
.source { margin-top: 18px; background: #f4f5ff; padding: 16px; border-radius: 10px; display: grid; gap: 5px; color: var(--text) }
.post-tools { border-top: 1px solid var(--line); margin-top: 20px; padding-top: 12px }
.author-tools { margin-left: auto }
.author-tools button { color: var(--blue) }
.author-tools .remove { color: var(--danger) }
.author-tools button:hover { text-decoration: underline }
@media(max-width: 800px) { .jump { display: block } .detail-nav { gap: 10px } }
.article :deep(.markdown :is(h1, h2, h3):focus-visible) { outline: none; color: var(--blue); box-shadow: -3px 0 var(--blue); padding-left: 10px }
</style>
