<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import type { Schema } from '../api/client'
import { dateText } from '../posts'
import Avatar from '../components/Avatar.vue'
import { useDiscussionInputs } from './discussionInputs'

type Comment = Schema['Comment']
type Answer = Schema['Answer']
type Page<T> = {items: T[], nextCursor?: string}
const props = defineProps<{
  postId: string
  question: boolean
  canReport?: boolean
  locked?: boolean
  canWrite: boolean
  isAuthor: boolean
  request: <T>(path: string, options?: RequestInit) => Promise<T>
}>()
const emit = defineEmits<{ report: [commentId: string] }>()
const comments = ref<Comment[]>([])
const answers = ref<Answer[]>([])
const { parent, comment, replies, answer, keys } = useDiscussionInputs(props.postId)
const expanded = ref(new Set<string>())
const loading = ref(false)
const answerLimit = ref(5)
const threadLimit = ref(8)
const accepted = computed(() => answers.value.find(row => row.adopted))
function jumpToAccepted() {
  document.getElementById('answer-' + accepted.value?.answerNo)?.scrollIntoView()
}
const displayedAnswers = computed(() => {
  const rows = answers.value.slice(0, answerLimit.value)
  if (accepted.value && !rows.includes(accepted.value)) rows.unshift(accepted.value)
  return rows
})
async function reply(id: string) {
  parent.value = id
  await nextTick()
  document.getElementById('reply-text-' + id)?.focus()
}
async function cancelReply(id: string) {
  parent.value = undefined
  await nextTick()
  document.getElementById('reply-button-' + id)?.focus()
}
const busy = ref(false)
const error = ref('')
let generation = 0
// A retry can only belong to the latest unconfirmed adoption intent.
let pendingAdoption: { answerNo: number, key: string } | undefined

// Comments arrive in id order, so all visible ancestors precede their replies.
// Missing (e.g. hidden) parents start new threads. Keep deeper replies at one indent.
const threads = computed(() => {
  const groups = new Map<string, Comment[]>()
  const roots: Comment[][] = []
  for (const item of comments.value) {
    let group = item.parentId && groups.get(item.parentId)
    if (!group) {
      group = []
      roots.push(group)
    }
    group.push(item)
    groups.set(item.commentId, group)
  }
  return roots
})

async function readAll<T>(path: string, restartOnChange = false): Promise<T[]> {
  const rows: T[] = []
  let cursor = ''
  do {
    let page: Page<T>
    try {
      page = await props.request<Page<T>>(path + cursor)
    } catch (cause) {
      // Answer cursors expire if another window changes the accepted answer.
      // Some clients only throw a generic error. Restart at most once, on a continuation.
      if (cursor && restartOnChange) return readAll<T>(path)
      throw cause
    }
    rows.push(...page.items)
    cursor = page.nextCursor ? '?cursor=' + encodeURIComponent(page.nextCursor) : ''
  } while (cursor)
  return rows
}

async function refresh(version: number) {
  loading.value = true
  const path = '/posts/' + props.postId
  try {
    const [discussion, solutions] = await Promise.all([
      readAll<Comment>(path + '/comments'),
      props.question ? readAll<Answer>(path + '/answers', true) : []
    ])
    if (version !== generation) return
    comments.value = discussion
    answers.value = solutions
    if (pendingAdoption && solutions.some(a => a.adopted && a.answerNo === pendingAdoption?.answerNo)) {
      pendingAdoption = undefined
      error.value = ''
    }
  } catch {
    if (version !== generation) return
    comments.value = []
    answers.value = []
    error.value = '无法读取讨论，请刷新重试。'
  } finally {
    if (version === generation) loading.value = false
  }
}

watch(() => [props.postId, props.question], (_, previous) => {
  comments.value = []
  answers.value = []
  if (previous) {
    parent.value = undefined
    comment.value = answer.value = ''
    replies.value = {}
    keys.clear()
  }
  error.value = ''
  expanded.value.clear()
  answerLimit.value = 5
  threadLimit.value = 8
  pendingAdoption = undefined
  busy.value = false
  void refresh(++generation)
}, {immediate: true})

watch(comments, () => {
  if (!parent.value) return
  const thread = threads.value.findIndex(group => group.some(c => c.commentId === parent.value))
  if (thread < 0) {
    if (!error.value) parent.value = undefined
    return
  }
  threadLimit.value = Math.max(threadLimit.value, thread + 1)
  expanded.value.add(threads.value[thread][0].commentId)
})

function retryRead() {
  error.value = ''
  void refresh(++generation)
}

async function submit(kind: 'comments' | 'answers' | 'adoption', answerNo?: number) {
  if (busy.value) return
  const version = ++generation
  const adopt = kind === 'adoption'
  const path = adopt ? '/questions/' + props.postId + '/adoption' : '/posts/' + props.postId + '/' + kind
  const target = kind === 'comments' ? parent.value : undefined
  const body = JSON.stringify(adopt ? {answerNo} : kind === 'answers'
    ? {body: answer.value} : {body: target ? replies.value[target] : comment.value, parentId: target})
  const action = path + body
  let key: string
  if (adopt) {
    if (answerNo === undefined) return
    if (pendingAdoption?.answerNo !== answerNo) {
      pendingAdoption = { answerNo, key: crypto.randomUUID() }
    }
    key = pendingAdoption.key
  } else {
    key = keys.get(action) ?? crypto.randomUUID()
    keys.set(action, key)
  }
  busy.value = true
  error.value = ''
  try {
    await props.request(path, {
      method: adopt ? 'PUT' : 'POST',
      headers: {'Content-Type': 'application/json', 'Idempotency-Key': key},
      body
    })
    if (version !== generation) return
    if (adopt) pendingAdoption = undefined
    else keys.delete(action)
    if (kind === 'answers') {
      answer.value = ''
      answerLimit.value = Math.max(answerLimit.value, answers.value.length + 1)
    }
    if (kind === 'comments') {
      if (target) {
        delete replies.value[target]
        parent.value = undefined
        const group = threads.value.find(g => g.some(row => row.commentId === target))
        if (group) expanded.value.add(group[0].commentId)
      } else {
        comment.value = ''
        threadLimit.value = Math.max(threadLimit.value, threads.value.length + 1)
      }
    }
  } catch {
    if (version === generation) error.value = '提交未确认，请核对最新列表后重试。'
  } finally {
    if (version === generation) await refresh(version)
    if (version === generation) busy.value = false
  }
}
</script>

<template>
  <section aria-label="讨论" :aria-busy="busy || loading">
    <p v-if="error" class="notice error" role="alert">{{ error }} <button :disabled="busy || loading" @click="retryRead">重新读取</button></p>
    <p v-if="locked" class="notice">帖子已锁定，暂时无法参与讨论。</p>
    <section v-if="question" id="answers" class="panel" tabindex="-1">
      <h2>独立答案 <span>{{ answers.length }}</span>
        <a v-if="accepted" :href="'#answer-' + accepted.answerNo" @click.prevent="jumpToAccepted">查看已采纳答案 ↓</a>
      </h2>
      <p v-if="!loading && !error && !answers.length" class="muted">还没有答案。</p>
      <article v-for="row in displayedAnswers" :key="row.answerNo" :id="'answer-' + row.answerNo" :class="{adopted: row.adopted}">
        <div class="meta">
          <Avatar :seed="row.authorId" :size="28" />
          <strong>答案 {{ row.answerNo }}</strong>
          <a :href="'/members/' + row.authorId">成员 {{ row.authorId }}</a>
          <time v-if="row.createdAt" :datetime="row.createdAt">{{ dateText(row.createdAt) }}</time>
          <mark v-if="row.adopted">已采纳</mark>
        </div>
        <p>{{ row.body }}</p>
        <button v-if="isAuthor && !row.adopted" :disabled="busy" @click="submit('adoption', row.answerNo)">采纳此答案</button>
      </article>
      <button v-if="displayedAnswers.length < answers.length" class="more plain" @click="answerLimit += 5">显示更多答案</button>
      <slot v-if="!canWrite && !locked" name="guest" />
      <form v-if="canWrite" @submit.prevent="submit('answers')">
        <textarea v-model="answer" aria-label="答案内容" :disabled="busy" placeholder="写下你的解决方案…" required rows="4" />
        <button class="primary" :disabled="busy || !answer.trim()">提交答案</button>
      </form>
    </section>
    <section id="comments" class="panel" tabindex="-1">
      <h2>{{ question ? '追问与评论' : '评论' }} <span>{{ comments.length }}</span></h2>
      <p v-if="!loading && !error && !comments.length" class="muted">还没有评论。</p>
      <div v-for="group in threads.slice(0, threadLimit)" :key="group[0].commentId" class="thread">
        <article v-for="(item, idx) in expanded.has(group[0].commentId) ? group : group.slice(0,3)"
          :key="item.commentId" :class="{child: idx > 0}">
          <div class="meta">
            <Avatar :seed="item.authorId" :size="26" />
            <a :href="'/members/' + item.authorId">成员 {{ item.authorId }}</a>
            <span>#{{ item.commentId }}</span>
            <span v-if="idx">回复 #{{ item.parentId }}</span>
            <time v-if="item.createdAt" :datetime="item.createdAt">{{ dateText(item.createdAt) }}</time>
          </div>
          <p>{{ item.body }}</p>
          <div v-if="canWrite || canReport" class="comment-actions">
            <button v-if="canWrite" :id="'reply-button-' + item.commentId" class="plain" :disabled="busy"
              :aria-expanded="parent === item.commentId" @click="reply(item.commentId)">回复</button>
            <button v-if="canReport" class="plain" @click="emit('report',item.commentId)">举报回复</button>
          </div>
          <form v-if="canWrite && parent === item.commentId" @submit.prevent="submit('comments')">
            <textarea :id="'reply-text-' + item.commentId" v-model="replies[item.commentId]" :aria-label="'回复 #' + item.commentId"
              rows="3" :disabled="busy" required :placeholder="'回复成员 ' + item.authorId + '…'" />
            <button type="button" :disabled="busy" @click="cancelReply(item.commentId)">取消回复</button>
            <button class="primary" :disabled="busy || !replies[item.commentId]?.trim()">发送回复</button>
          </form>
        </article>
        <button v-if="group.length > 3" class="more plain" :disabled="busy"
          :aria-expanded="expanded.has(group[0].commentId)"
          @click="expanded.has(group[0].commentId) ? expanded.delete(group[0].commentId) : expanded.add(group[0].commentId)">
          {{ expanded.has(group[0].commentId) ? '收起回复' : '展开另外 ' + (group.length - 3) + ' 条回复' }}
        </button>
      </div>
      <button v-if="threads.length > threadLimit" class="more plain" @click="threadLimit += 8">显示更多评论</button>
      <slot v-if="!canWrite && !locked && !question" name="guest" />
      <form v-if="canWrite" @submit.prevent="submit('comments')">
        <textarea v-model="comment" aria-label="评论内容" :disabled="busy || !!parent" required rows="3"
          :placeholder="parent ? '正在回复 #' + parent + '，取消回复后可发表评论' : '分享你的想法…'" />
        <button v-if="parent" type="button" :disabled="busy" @click="cancelReply(parent)">取消回复 #{{ parent }}</button>
        <button class="primary" :disabled="busy || !!parent || !comment.trim()">发表评论</button>
      </form>
    </section>
  </section>
</template>

<style scoped>
.panel { margin-top: 18px; padding: 19px clamp(16px, 3vw, 30px) }
h2 { display: flex; align-items: center; gap: 9px; margin-bottom: 12px }
h2 span { font-size: 13px; color: var(--muted); padding: 1px 8px; border-radius: 8px; background: var(--subtle) }
h2 a { font-size: 13px; font-weight: 500; margin-left: auto; color: #097048 }
article { padding: 16px 0 12px; border-top: 1px solid var(--line); overflow-wrap: anywhere }
.meta strong { color: var(--ink) }
article p { white-space: pre-wrap; color: var(--text); margin: 9px 0; line-height: 1.8 }
.child { border-top: 0; border-left: 2px solid var(--line); margin: 0 0 10px 14px; padding: 6px 0 6px 18px }
.adopted { background: #effaf5; border: 1px solid #b9e7ce; border-radius: 10px; padding: 14px 17px; margin: 12px 0 }
.adopted + article { border: 0 }
mark { margin-left: auto; background: #d3f2e2; color: #086440; padding: 3px 9px; border-radius: 6px; font-weight: 600 }
.comment-actions { display: flex; gap: 16px }
button { font-size: 14px }
.more, .comment-actions button:first-child { color: var(--blue) }
.more { margin-bottom: 10px }
form { display: flex; flex-wrap: wrap; gap: 9px; justify-content: flex-end; margin-top: 12px }
textarea { width: 100%; line-height: 1.65 }
@media (max-width: 560px) { .child { margin-left: 6px; padding-left: 12px } .meta { gap: 5px 7px } }
</style>
