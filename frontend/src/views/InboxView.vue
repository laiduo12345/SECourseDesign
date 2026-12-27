<script setup lang="ts">
import { onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { apiRequest, explain, type Schema } from '../api/client'
import { useSession } from '../session'

const session = useSession()
const route = useRoute()
const inbox = ref<Schema['Inbox']>()
const queue = ref<Schema['ReportsPage']>()
const archived = ref(false)
const number = ref(String(route.query.report || ''))
const result = ref<Schema['ReportResult']>()
const decision = ref<Schema['DecisionResult']>()
const reason = ref('')
const postId = ref('')
const prior = ref('')
const error = ref('')
const offline = ref(false)
const busy = ref(false)
const states = {accepted:'已受理',verifying:'核实中',escalated:'已上报',closed:'已结案'}
let timer: ReturnType<typeof setInterval>
let generation = 0
let refreshing = false
let lookupGeneration = 0
let queueGeneration = 0
const page = ref('')
let last = '', key = ''

async function refresh(cursor = page.value) {
  page.value = cursor
  const current = ++generation
  refreshing = true
  try {
    const value = await apiRequest<Schema['Inbox']>('/inbox?archived=' + archived.value +
      (cursor ? '&cursor=' + encodeURIComponent(cursor) : ''))
    if (generation === current) {
      inbox.value = value
      offline.value = false
    }
  } catch { if (generation === current) offline.value = true }
  finally { if (generation === current) refreshing = false }
}
function toggleArchive() {
  archived.value = !archived.value
  inbox.value = undefined
  void refresh('')
}
async function loadQueue(cursor = '') {
  const current = ++queueGeneration
  queue.value = undefined
  try {
    const value = await apiRequest<Schema['ReportsPage']>('/reports' +
      (cursor ? '?cursor=' + encodeURIComponent(cursor) : ''))
    if (current === queueGeneration) queue.value = value
  } catch (e) { if (current === queueGeneration) error.value = explain(e) }
}
watch(number, () => {
  ++lookupGeneration
  result.value = undefined
}, {flush:'sync'})
async function lookup() {
  const current = ++lookupGeneration
  result.value = undefined
  error.value = ''
  if (!/^[1-9]\d*$/.test(number.value)) return
  try {
    const value = await apiRequest<Schema['ReportResult']>('/reports/' + number.value)
    if (current === lookupGeneration) result.value = value
  } catch (e) { if (current === lookupGeneration) error.value = explain(e) }
}
async function write(path: string, data: object) {
  if (busy.value) return
  const notice = path === '/inbox/actions'
  if (!notice && !reason.value.trim()) {
    error.value = '请先填写处置或复核理由。'
    return
  }
  const body = JSON.stringify(notice ? data : {...data, reason:reason.value.trim()})
  if (last !== path + body) key = crypto.randomUUID()
  last = path + body
  busy.value = true
  error.value = ''
  try {
    const response = await apiRequest<Schema['DecisionResult'] | Schema['Unread']>(path, {
      method:'POST', headers:{'Idempotency-Key':key}, body
    })
    last = ''
    if ('decisionId' in response) {
      decision.value = response
      reason.value = ''
      prior.value = response.action.startsWith('hide_') ? response.decisionId : ''
      await loadQueue()
    }
    await refresh('')
  } catch (e) { error.value = explain(e) }
  finally { busy.value = false }
}
onMounted(() => {
  void refresh()
  if (session.staff) void loadQueue()
  if (number.value) void lookup()
  // A slow poll must be allowed to finish. Explicit navigation and writes
  // still supersede older requests via the generation check in refresh().
  timer = setInterval(() => {
    if (!document.hidden && !refreshing) void refresh()
  }, 4000)
})
onUnmounted(() => clearInterval(timer))
</script>

<template>
  <main class="center">
    <h1>消息与举报</h1>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <section class="panel">
      <h2>收件箱 · {{ inbox?.unread ?? '…' }} 未读</h2>
      <button @click="toggleArchive">{{ archived ? '返回收件箱' : '查看归档' }}</button>
      <button :disabled="busy" @click="write('/inbox/actions',{action:'read_all'})">全部已读</button>
      <p v-if="offline" role="alert">同步失败，正在重试。</p>
      <p v-else-if="inbox && !inbox.items.length">暂无消息</p>
      <article v-for="item in inbox?.items" :key="item.eventKey">
        <strong v-if="!item.read">未读 · </strong>{{ item.message }}
        <small>{{ new Date(item.deliveredAt).toLocaleString() }}</small>
        <button v-if="!item.read" :disabled="busy" @click="write('/inbox/actions',{action:'read',eventKey:item.eventKey})">已读</button>
        <button :disabled="busy" @click="write('/inbox/actions',{action:archived?'unarchive':'archive',eventKey:item.eventKey})">{{ archived?'移回':'归档' }}</button>
      </article>
      <button v-if="page" @click="refresh('')">最新消息</button>
      <button v-if="inbox?.nextCursor" @click="refresh(inbox.nextCursor)">下一页</button>
    </section>
    <section class="panel">
      <h2>举报进度</h2>
      <form @submit.prevent="lookup">
        <label>案件编号 <input v-model="number" required pattern="[1-9][0-9]*" /></label>
        <button>查询</button>
      </form>
      <p v-if="result" role="status">#{{ result.reportId }} · {{ states[result.status] }} {{ result.resolution }}</p>
    </section>
    <section v-if="session.staff" class="panel">
      <h2>板块处置</h2>
      <label>处置或复核理由<textarea v-model="reason" rows="3" /></label>
      <form @submit.prevent="write('/moderation-decisions',{postId,action:'hide_post'})">
        <label>帖子编号 <input v-model="postId" pattern="[1-9][0-9]*" required /></label>
        <button :disabled="busy">隐藏帖子</button>
      </form>
      <form @submit.prevent="write('/moderation-decisions/'+prior+'/restoration',{})">
        <label>隐藏决定编号 <input v-model="prior" required pattern="[1-9][0-9]*" /></label>
        <button :disabled="busy">恢复内容</button>
      </form>
      <p v-if="decision" role="status">已记录决定 #{{ decision.decisionId }} · {{ decision.reason }}</p>
      <h2>举报队列</h2>
      <button @click="loadQueue()">刷新队列</button>
      <article v-for="{report,target,evidence} in queue?.items" :key="report.reportId">
        <strong>案件 #{{ report.reportId }} · {{ states[report.status] }} · {{ target.category }}</strong>
        <p>{{ 'commentId' in target ? '回复 #' + target.commentId : '帖子 #' + target.postId }} · {{ target.description }}</p>
        <blockquote>{{ evidence }}</blockquote>
        <template v-if="report.status !== 'closed'">
          <button :disabled="busy" @click="write('/reports/'+report.reportId+'/closure',{action:'commentId' in target?'hide_comment':'hide_post'})">隐藏并结案</button>
          <button :disabled="busy" @click="write('/reports/'+report.reportId+'/closure',{action:'dismiss'})">驳回举报</button>
        </template>
        <p v-else>{{ report.resolution }} · 决定 #{{ report.decision?.decisionId }} · {{ report.decision?.reason }}</p>
      </article>
      <button v-if="queue?.nextCursor" @click="loadQueue(queue.nextCursor)">下一页</button>
    </section>
  </main>
</template>

<style scoped>
.center { max-width: 48rem; margin: 2rem auto; overflow-wrap: anywhere }
section { padding: 1.4rem; margin-block: 1rem }
article { margin-top: 1rem; padding-top: 1rem; border-top: 1px solid #dde3ee }
button, input { margin: .35rem; padding: .45rem .7rem; border-radius: .45rem }
button { color: #1646b0; background: #eef3ff; border: none; cursor: pointer }
textarea { display: block; width: 100%; margin-block: .6rem }
small { display: block; color: #596983 }
blockquote { white-space: pre-wrap; margin: .6rem 0; padding: .8rem; background: #f3f6fa }
</style>
