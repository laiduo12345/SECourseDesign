<script setup lang="ts">
import { computed, ref, watch } from 'vue'

type Comment = {commentId: string, parentId?: string, body: string, authorId: string}
type Answer = {answerNo: number, body: string, authorId: string, adopted: boolean}
type Page<T> = {items: T[], nextCursor?: string}
const props = defineProps<{
  postId: string
  question: boolean
  canReport?: boolean
  canWrite: boolean
  isAuthor: boolean
  request: <T>(path: string, options?: RequestInit) => Promise<T>
}>()
const emit = defineEmits<{ report: [commentId: string] }>()
const comments = ref<Comment[]>([])
const answers = ref<Answer[]>([])
const parent = ref<string>()
const comment = ref('')
const answer = ref('')
const busy = ref(false)
const error = ref('')
let generation = 0
const keys = new Map<string,string>()
// A retry can only belong to the latest unconfirmed adoption intent.
let pendingAdoption: { answerNo: number, key: string } | undefined

const tree = computed(() => {
  const groups = new Map<string, Comment[]>()
  const ids = new Set(comments.value.map(c => c.commentId))
  for (const item of comments.value) {
    const id = item.parentId && ids.has(item.parentId) ? item.parentId : ''
    if (!groups.has(id)) groups.set(id, [])
    groups.get(id)!.push(item)
  }
  const result: {item: Comment, depth: number}[] = []
  function visit(id: string, depth: number) {
    for (const item of groups.get(id) || []) {
      result.push({item, depth})
      visit(item.commentId, depth + 1)
    }
  }
  visit('', 0)
  return result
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
  }
}

watch(() => [props.postId, props.question], () => {
  comments.value = []
  answers.value = []
  parent.value = undefined
  comment.value = answer.value = error.value = ''
  keys.clear()
  pendingAdoption = undefined
  busy.value = false
  void refresh(++generation)
}, {immediate: true})

async function submit(kind: 'comments' | 'answers' | 'adoption', answerNo?: number) {
  if (busy.value) return
  const version = ++generation
  const adopt = kind === 'adoption'
  const path = adopt ? '/questions/' + props.postId + '/adoption' : '/posts/' + props.postId + '/' + kind
  const body = JSON.stringify(adopt ? {answerNo} : kind === 'answers'
    ? {body: answer.value} : {body: comment.value, parentId: parent.value})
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
    if (kind === 'answers') answer.value = ''
    if (kind === 'comments') {
      parent.value = undefined
      comment.value = ''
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
  <section aria-label="讨论" :aria-busy="busy">
    <p v-if="error" role="alert">{{ error }}</p>
    <h3>{{ question ? '追问与评论' : '评论' }}</h3>
    <article v-for="{item, depth} in tree" :key="item.commentId"
             :style="{marginInlineStart: Math.min(depth, 4) + 'rem'}">
      <strong>成员 {{ item.authorId }} · #{{ item.commentId }}</strong>
      <p>{{ item.body }}</p>
      <button v-if="canWrite" :disabled="busy" @click="parent = item.commentId">回复</button>
      <button v-if="canReport" class="plain" @click="emit('report',item.commentId)">举报回复</button>
    </article>
    <form v-if="canWrite" @submit.prevent="submit('comments')">
      <button v-if="parent" type="button" :disabled="busy" @click="parent = undefined">取消回复 #{{ parent }}</button>
      <textarea v-model="comment" aria-label="评论内容" :disabled="busy" required />
      <button :disabled="busy || !comment.trim()">发表评论</button>
    </form>
    <template v-if="question">
      <h3>独立答案</h3>
      <article v-for="row in answers" :key="row.answerNo">
        <strong>答案 {{ row.answerNo }} · 成员 {{ row.authorId }}</strong>
        <mark v-if="row.adopted">已采纳</mark>
        <p>{{ row.body }}</p>
        <button v-if="isAuthor && !row.adopted" :disabled="busy"
                @click="submit('adoption', row.answerNo)">采纳此答案</button>
      </article>
      <form v-if="canWrite" @submit.prevent="submit('answers')">
        <textarea v-model="answer" aria-label="答案内容" :disabled="busy" required />
        <button :disabled="busy || !answer.trim()">提交答案</button>
      </form>
    </template>
  </section>
</template>

<style scoped>
article { padding: 1rem 0; border-top: 1px solid #ddd; overflow-wrap: anywhere }
p { white-space: pre-wrap }
textarea { display: block; width: 100%; box-sizing: border-box; margin-block: .6rem }
mark { margin-left: 1rem; background: #d6f5df; color: #195531 }
</style>
