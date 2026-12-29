import { computed, nextTick, onBeforeUnmount, ref, watch, type Ref } from 'vue'
import { ApiError, type ApiRequest, type Schema } from '../api/client'

type Comment = Schema['Comment']
type Thread = { root: Comment; preview: Comment[]; rows?: Comment[]; loading?: boolean; failed?: boolean }
export const ANSWERS = 5, ROOTS = 8, REPLIES = 8

function clamp(page: number, total: number, size: number) {
  return Math.min(page, Math.max(1, Math.ceil(total / size)))
}

function focus(id: string) {
  const target = document.getElementById(id)
  target?.focus({ preventScroll: true })
  target?.scrollIntoView?.({block:'start'})
}

export function useDiscussionPages(
  props: { postId: string; question: boolean; request: ApiRequest },
  inputs: { answerPage: Ref<number>; commentPage: Ref<number>; expanded: Ref<Record<string,number>>; parent: Ref<string | undefined> },
) {
  const { answerPage, commentPage, expanded, parent } = inputs
  const answers = ref<Schema['Answer'][]>([])
  const threads = ref<Thread[]>([])
  const answerTotal = ref(0), commentTotal = ref(0)
  const adoptedPage = ref<number>()
  const fetchingAnswers = ref(false), fetchingComments = ref(false)
  const answerFailed = ref(false), commentFailed = ref(false)
  const loading = computed(() => fetchingAnswers.value || fetchingComments.value)
  let answerToken = 0, commentToken = 0

  function read<T>(kind: string, page: number, limit: number, threadId?: string) {
    const params = new URLSearchParams({ page:String(page), limit:String(limit) })
    if (threadId) params.set('threadId', threadId)
    return props.request<T>('/posts/' + props.postId + '/' + kind + '?' + params)
  }

  async function loadAnswers(n: number, move = false, locate = false) {
    const token = ++answerToken
    fetchingAnswers.value = true
    answerFailed.value = false
    answerPage.value = n
    try {
      let page = await read<Schema['AnswersPage']>('answers', n, ANSWERS)
      if (token !== answerToken) return
      // Another member may have changed the accepted answer since the first read.
      // Follow the new position once, without looping on concurrent changes.
      if (locate && page.adoptedPage && page.adoptedPage !== n && !page.items.some(item => item.adopted)) {
        n = page.adoptedPage
        answerPage.value = n
        page = await read<Schema['AnswersPage']>('answers', n, ANSWERS)
        if (token !== answerToken) return
      }
      answers.value = page.items
      answerTotal.value = page.total ?? page.items.length
      answerPage.value = clamp(n, answerTotal.value, ANSWERS)
      const chosen = page.items.find(item => item.adopted)
      adoptedPage.value = page.adoptedPage ?? (chosen ? answerPage.value : undefined)
      if (move) {
        await nextTick()
        if (token === answerToken) focus(locate && chosen ? 'answer-' + chosen.answerNo : 'answers')
      }
    } catch {
      if (token !== answerToken) return
      answers.value = []
      adoptedPage.value = undefined
      answerFailed.value = true
    } finally {
      if (token === answerToken) fetchingAnswers.value = false
    }
  }

  async function locateAnswer() {
    if (adoptedPage.value) await loadAnswers(adoptedPage.value, true, true)
  }

  function checkTarget() {
    if (!parent.value || threads.value.some(t => t.loading)) return
    const found = threads.value.some(t => t.root.commentId === parent.value ||
      (t.rows ?? t.preview).some(row => row.commentId === parent.value))
    if (!found) parent.value = undefined
  }

  async function loadReplies(t: Thread, n: number, move = false) {
    if (t.loading) return
    const token = commentToken
    const id = t.root.commentId
    t.loading = true
    t.failed = false
    expanded.value[id] = n
    try {
      const page = await read<Schema['CommentsPage']>('comments', n, REPLIES, id)
      if (token !== commentToken) return
      const [root, ...rows] = page.items
      if (root?.commentId !== id) throw new Error('Invalid thread')
      expanded.value[id] = clamp(n, page.total ?? rows.length, REPLIES)
      if (expanded.value[id] === 1) t.preview = rows.slice(0, 2)
      else if (root.replyCount !== t.root.replyCount) t.preview = []
      t.root = root
      t.rows = rows
      if (move) {
        await nextTick()
        if (token === commentToken) focus('thread-' + id)
      }
    } catch (cause) {
      if (token !== commentToken) return
      if (cause instanceof ApiError && [403, 404].includes(cause.status)) {
        // A hidden root can also change the grouping of its visible children.
        // Drop stale targets before re-reading just this page, with no auto-expansion.
        threads.value = []
        expanded.value = {}
        parent.value = undefined
        await loadComments(commentPage.value)
        return
      }
      t.failed = true
      t.rows = undefined
    } finally {
      if (token === commentToken) {
        t.loading = false
        checkTarget()
      }
    }
  }

  function collapse(t: Thread) {
    delete expanded.value[t.root.commentId]
    t.rows = undefined
    checkTarget()
  }

  async function loadComments(n: number, move = false) {
    const token = ++commentToken
    if (n !== commentPage.value) expanded.value = {}
    commentPage.value = n
    fetchingComments.value = true
    commentFailed.value = false
    try {
      const page = await read<Schema['CommentsPage']>('comments', n, ROOTS)
      if (token !== commentToken) return
      // The API returns each root immediately followed by at most two descendants.
      const groups: Thread[] = []
      for (const item of page.items) {
        const last = groups.at(-1)
        if (item.replyCount !== undefined || !item.parentId || !last) groups.push({root:item, preview:[]})
        else last.preview.push(item)
      }
      threads.value = groups
      commentTotal.value = page.total ?? groups.length
      commentPage.value = clamp(n, commentTotal.value, ROOTS)
      const restore = threads.value.filter(t => expanded.value[t.root.commentId] && (t.root.replyCount ?? 0) > 2)
      await Promise.all(restore.map(t => loadReplies(t, expanded.value[t.root.commentId])))
      if (token !== commentToken) return
      checkTarget()
      if (move) {
        await nextTick()
        if (token === commentToken) focus('comments')
      }
    } catch {
      if (token !== commentToken) return
      threads.value = []
      commentFailed.value = true
    } finally {
      if (token === commentToken) fetchingComments.value = false
    }
  }

  function invalidate() {
    ++answerToken
    ++commentToken
  }
  onBeforeUnmount(invalidate)
  watch(() => [props.postId, props.question], (_, previous) => {
    invalidate()
    if (previous) {
      answerPage.value = commentPage.value = 1
      expanded.value = {}
    }
    answers.value = []
    threads.value = []
    answerTotal.value = commentTotal.value = 0
    adoptedPage.value = undefined
    fetchingAnswers.value = answerFailed.value = false
    if (props.question) void loadAnswers(answerPage.value)
    void loadComments(commentPage.value)
  }, { immediate: true })

  return { answers, threads, answerTotal, commentTotal, adoptedPage, fetchingAnswers, fetchingComments,
    answerFailed, commentFailed, loading, loadAnswers, loadComments, locateAnswer, loadReplies, collapse }
}
