<script setup lang="ts">
import { nextTick, ref, watch, onBeforeUnmount } from 'vue'
import PageNav from '../components/PageNav.vue'
import { ANSWERS, ROOTS, REPLIES, useDiscussionPages } from './useDiscussionPages'
import { dateText, shortDate } from '../posts'
import DiscussionAuthor from './DiscussionAuthor.vue'
import { useDiscussionInputs } from './discussionInputs'

const props = defineProps<{
  postId: string
  question: boolean
  intent?: string
  canReport?: boolean
  locked?: boolean
  canWrite: boolean
  owner?: string
  isAuthor: boolean
  request: <T>(path: string, options?: RequestInit) => Promise<T>
}>()
const emit = defineEmits<{ report: [commentId: string]; resumed: [] }>()
const inputs = useDiscussionInputs(props.postId)
const { parent, comment, replies, answer, keys, answerPage, commentPage, expanded } = inputs
// Carry position only. Never put a draft or a member identifier into the login URL.
const intent = (props.canWrite || props.locked) && props.intent?.match(/^#write-(answer|comment|reply)-([1-9]\d{0,5})(?:-([1-9]\d{0,18})-([1-9]\d{0,5})-([1-9]\d{0,18}))?$/)
if (intent) {
  if (intent[1] === 'answer') answerPage.value = Number(intent[2])
  else commentPage.value = Number(intent[2])
  if (intent[1] === 'reply' && intent[3]) expanded.value[intent[3]] = Number(intent[4])
}
const { answers, threads, answerTotal, commentTotal, adoptedPage, fetchingAnswers, fetchingComments,
  answerFailed, commentFailed, loading, loadAnswers, loadComments, locateAnswer, loadReplies, collapse } =
  useDiscussionPages(props, inputs)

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
const feedback = ref<HTMLElement>()
const moved = ref(false)
function showDiscussion() {
  const node = document.getElementById('comments')
  node?.focus({preventScroll:true})
  node?.scrollIntoView?.({block:'start'})
}
const busy = ref(false)
const error = ref('')
let generation = 0
if (intent) {
  const stop = watch(loading, async pending => {
    if (pending) return
    stop()
    const target = intent[1] === 'reply' ? intent[5] : undefined
    if (target && document.getElementById('reply-button-' + target)) await reply(target)
    const id = target ? 'reply-text-' + target : 'write-' + intent[1]
    const editor = document.getElementById(id)
    if (!editor && !props.locked) {
      moved.value = true
      await nextTick()
    }
    if (generation !== 0) return
    const node = editor ?? feedback.value
    node?.focus({preventScroll:true})
    node?.scrollIntoView?.({block:'center'})
    emit('resumed')
  }, {flush:'post'})
}
// A retry can only belong to the latest unconfirmed adoption intent.
let pendingAdoption: { answerNo: number, key: string } | undefined

watch(() => [props.postId, props.question], () => {
  ++generation
  parent.value = undefined
  comment.value = answer.value = error.value = ''
  replies.value = {}
  keys.clear()
  pendingAdoption = undefined
  busy.value = false
})
onBeforeUnmount(() => { ++generation })

async function submit(kind: 'comments' | 'answers' | 'adoption', answerNo?: number) {
  if (busy.value || (kind === 'comments' ? fetchingComments.value : fetchingAnswers.value)) return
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
  let nextAnswer = answerPage.value, nextComment = commentPage.value
  try {
    const saved = await props.request<{answerNo?:number}>(path, {
      method: adopt ? 'PUT' : 'POST',
      headers: {'Content-Type': 'application/json', 'Idempotency-Key': key},
      body
    })
    if (version !== generation) return
    if (adopt) pendingAdoption = undefined
    else keys.delete(action)
    if (kind === 'answers') {
      answer.value = ''
      nextAnswer = Math.ceil((saved?.answerNo ?? answerTotal.value + 1) / ANSWERS)
    }
    if (kind === 'comments') {
      if (target) {
        delete replies.value[target]
        parent.value = undefined
        const group = threads.value.find(t => t.root.commentId === target ||
          (t.rows ?? t.preview).some(row => row.commentId === target))
        if (group) expanded.value[group.root.commentId] = Math.ceil(((group.root.replyCount ?? 0) + 1) / REPLIES)
      } else {
        comment.value = ''
        nextComment = Math.ceil((commentTotal.value + 1) / ROOTS)
      }
    }
  } catch {
    if (version === generation) error.value = '提交未确认，请核对最新列表后重试。'
  } finally {
    if (version === generation) {
      if (kind === 'comments') await loadComments(nextComment)
      else await loadAnswers(nextAnswer)
    }
    if (version === generation && pendingAdoption &&
        answers.value.some(a => a.adopted && a.answerNo === pendingAdoption?.answerNo)) {
      pendingAdoption = undefined
      error.value = ''
    }
    if (version === generation) busy.value = false
  }
}
</script>

<template>
  <section aria-label="讨论" :aria-busy="busy || loading">
    <p v-if="error" class="notice error" role="alert">{{ error }}</p>
    <p v-if="locked || moved" ref="feedback" class="notice" tabindex="-1" role="status">
      {{ locked ? '帖子已锁定，暂时无法参与讨论。' : '原回复已不可见或已移至其他页面，请重新选择。' }}
      <button class="plain" @click="showDiscussion">查看当前讨论</button>
    </p>
    <section v-if="question" id="answers" class="panel" tabindex="-1">
      <h2>独立答案 <span v-if="!answerFailed">{{ answerTotal }}</span>
        <button v-if="adoptedPage" class="plain locate" :disabled="busy || fetchingAnswers" @click="locateAnswer">查看已采纳答案 ↓</button>
      </h2>
      <p v-if="answerFailed" role="alert" class="error">无法读取答案。<button @click="loadAnswers(answerPage)">重试答案</button></p>
      <p v-else-if="fetchingAnswers" role="status" class="muted">正在读取答案…</p>
      <p v-else-if="!answers.length" class="muted">还没有答案。</p>
      <article v-for="row in answers" :key="row.answerNo" :id="'answer-' + row.answerNo" tabindex="-1" :class="{adopted: row.adopted}">
        <div class="meta">
          <DiscussionAuthor :id="row.authorId" :name="row.authorName" :owner="owner" />
          <span>答案 {{ row.answerNo }}</span>
          <time v-if="row.createdAt" :title="dateText(row.createdAt)" :datetime="row.createdAt">{{ shortDate(row.createdAt) }}</time>
          <mark v-if="row.adopted">已采纳</mark>
        </div>
        <p>{{ row.body }}</p>
        <button v-if="isAuthor && !row.adopted" :disabled="busy || fetchingAnswers" @click="submit('adoption', row.answerNo)">采纳此答案</button>
      </article>
      <PageNav v-if="!answerFailed" label="答案" :page="answerPage" :size="ANSWERS" :total="answerTotal"
        :busy="busy || fetchingAnswers" @go="loadAnswers($event, true)" />
      <slot v-if="!canWrite && !locked" name="guest" label="写答案" :hash="'#write-answer-' + answerPage" />
      <form v-if="canWrite" @submit.prevent="submit('answers')">
        <textarea id="write-answer" v-model="answer" aria-label="答案内容" :disabled="busy" placeholder="写下你的解决方案…" required rows="4" />
        <button class="primary" :disabled="busy || fetchingAnswers || !answer.trim()">提交答案</button>
      </form>
    </section>
    <section id="comments" class="panel" tabindex="-1">
      <h2>{{ question ? '追问与评论' : '评论' }} <span v-if="!commentFailed">{{ commentTotal }} 条主评论</span></h2>
      <p v-if="commentFailed" role="alert" class="error">无法读取评论。<button @click="loadComments(commentPage)">重试评论</button></p>
      <p v-else-if="fetchingComments" class="muted" role="status">正在读取评论…</p>
      <p v-else-if="!threads.length" class="muted">还没有评论。</p>
      <div v-for="t in threads" :key="t.root.commentId" :id="'thread-' + t.root.commentId" class="thread" tabindex="-1">
        <article v-for="(item, idx) in [t.root, ...(t.rows ?? t.preview)]"
          :key="item.commentId" :class="{child: idx > 0}">
          <div class="meta">
            <DiscussionAuthor :id="item.authorId" :name="item.authorName" :owner="owner" />
            <span :aria-label="'评论编号 ' + item.commentId">#{{ item.commentId }}</span>
            <span v-if="idx" class="to">回复 {{ item.parentName }} <span>#{{ item.parentId }}</span></span>
            <time v-if="item.createdAt" :title="dateText(item.createdAt)" :datetime="item.createdAt">{{ shortDate(item.createdAt) }}</time>
          </div>
          <p>{{ item.body }}</p>
          <div v-if="canWrite || canReport || !locked" class="comment-actions">
            <slot v-if="!canWrite && !locked" name="guest" label="回复"
              :hash="['#write-reply', commentPage, t.root.commentId, expanded[t.root.commentId] || 1, item.commentId].join('-')" />
            <button v-if="canWrite" :id="'reply-button-' + item.commentId" class="plain" :disabled="busy || fetchingComments || t.loading"
              :aria-expanded="parent === item.commentId" @click="reply(item.commentId)">回复</button>
            <button v-if="canReport" class="plain" @click="emit('report',item.commentId)">举报回复</button>
          </div>
          <form v-if="canWrite && parent === item.commentId" @submit.prevent="submit('comments')">
            <textarea :id="'reply-text-' + item.commentId" v-model="replies[item.commentId]" :aria-label="'回复 #' + item.commentId"
              rows="3" :disabled="busy" required :placeholder="'回复 ' + (item.authorName || '成员 ' + item.authorId) + ' · #' + item.commentId + '…'" />
            <button type="button" :disabled="busy" @click="cancelReply(item.commentId)">取消回复</button>
            <button class="primary" :disabled="busy || fetchingComments || t.loading || !replies[item.commentId]?.trim()">发送回复</button>
          </form>
        </article>
        <p v-if="t.failed" class="error" role="alert">无法读取楼内回复。<button @click="loadReplies(t, expanded[t.root.commentId])">重试回复</button></p>
        <template v-else-if="(t.root.replyCount ?? 0) > 2">
          <PageNav v-if="t.rows" :label="'评论 #' + t.root.commentId + ' 的回复'" :total="t.root.replyCount!" :size="REPLIES"
            :page="expanded[t.root.commentId]" :busy="busy || t.loading || fetchingComments" @go="loadReplies(t, $event, true)" />
          <button class="more plain" :disabled="busy || t.loading || fetchingComments" :aria-expanded="!!t.rows"
            @click="t.rows ? collapse(t) : loadReplies(t, 1)">
            {{ t.loading ? '正在加载…' : t.rows ? '收起回复 ↑' : '展开全部 ' + t.root.replyCount + ' 条回复 ↓' }}
          </button>
        </template>
      </div>
      <PageNav v-if="!commentFailed" label="主评论" :page="commentPage" :size="ROOTS" :total="commentTotal"
        :busy="busy || fetchingComments" @go="loadComments($event, true)" />
      <slot v-if="!canWrite && !locked" name="guest" label="发表评论" :hash="'#write-comment-' + commentPage" />
      <form v-if="canWrite" @submit.prevent="submit('comments')">
        <textarea id="write-comment" v-model="comment" aria-label="评论内容" :disabled="busy || !!parent" required rows="3"
          :placeholder="parent ? '正在回复 #' + parent + '，取消回复后可发表评论' : '分享你的想法…'" />
        <button v-if="parent" type="button" :disabled="busy" @click="cancelReply(parent)">取消回复 #{{ parent }}</button>
        <button class="primary" :disabled="busy || fetchingComments || !!parent || !comment.trim()">发表评论</button>
      </form>
    </section>
  </section>
</template>

<style scoped>
.panel { margin-top: 18px; padding: 19px clamp(16px, 3vw, 30px) }
h2 { display: flex; align-items: center; gap: 9px; margin-bottom: 12px }
h2 span { font-size: 13px; color: var(--muted); padding: 1px 8px; border-radius: 8px; background: var(--subtle) }
.pager { margin-block: 12px 18px }
.thread .pager { border-top: 1px dashed var(--line); padding-top: 12px }
.thread .more { margin-left: 34px }
h2 .locate { font-size: 13px; font-weight: 500; margin-left: auto; color: #097048 }
article { padding: 16px 0 12px; border-top: 1px solid var(--line); overflow-wrap: anywhere }
.meta { flex-wrap: wrap; gap: 6px 10px }
.to { overflow-wrap: anywhere; color: var(--text); padding: 1px 6px; border-radius: 5px; background: var(--subtle) }
.to span { color: var(--muted) }
.meta time { margin-left: auto; white-space: nowrap }
.meta mark { margin-left: 0 }
article p { white-space: pre-wrap; color: var(--text); margin: 9px 0; line-height: 1.8 }
.child { border-top: 0; border-left: 2px solid var(--line); margin: 0 0 10px 14px; padding: 6px 0 6px 18px }
.adopted { background: #effaf5; border: 1px solid #b9e7ce; border-radius: 10px; padding: 14px 17px; margin: 12px 0 }
.adopted + article { border: 0 }
mark { margin-left: auto; background: #d3f2e2; color: #086440; padding: 3px 9px; border-radius: 6px; font-weight: 600 }
.comment-actions { display: flex; align-items: center; gap: 16px; min-height: 32px }
.comment-actions button { color: var(--muted); font-size: 13px; padding-block: 6px }
.comment-actions button:hover { text-decoration: underline }
.comment-actions button:last-child:not(:first-child) { margin-left: auto }
button { font-size: 14px }
.more, .comment-actions button:first-child { color: var(--blue) }
.more { margin-bottom: 10px }
form { display: flex; flex-wrap: wrap; gap: 9px; justify-content: flex-end; margin-top: 12px }
textarea { width: 100%; line-height: 1.65 }
@media (max-width: 560px) { .child { margin-left: 6px; padding-left: 12px } .meta { gap: 5px 7px } }
</style>
