<script setup lang="ts">
import { onMounted, onUnmounted, ref, watch } from 'vue'
import { apiRequest, explain, type Schema } from '../api/client'
import { useSession } from '../session'

const session = useSession()
const queue = ref<Schema['ReportsPage']>()
const decision = ref<Schema['DecisionResult']>()
const reason = ref('')
const postId = ref('')
const prior = ref('')
const error = ref('')
const busy = ref(false)
const states = {accepted:'已受理',verifying:'核实中',escalated:'已上报',closed:'已结案'}
let queueGeneration = 0
let last = '', key = ''
async function loadQueue(cursor = '') {
  const current = ++queueGeneration
  queue.value = undefined
  try {
    const value = await apiRequest<Schema['ReportsPage']>('/reports' +
      (cursor ? '?cursor=' + encodeURIComponent(cursor) : ''))
    if (current === queueGeneration) queue.value = value
  } catch (e) { if (current === queueGeneration) error.value = explain(e) }
}
async function write(path: string, data: object) {
  if (busy.value) return
  if (!reason.value.trim()) {
    error.value = '请先填写处置或复核理由。'
    return
  }
  const body = JSON.stringify({...data, reason:reason.value.trim()})
  if (last !== path + body) key = crypto.randomUUID()
  last = path + body
  busy.value = true
  error.value = ''
  try {
    const response = await apiRequest<Schema['DecisionResult']>(path, {
      method:'POST', headers:{'Idempotency-Key':key}, body
    })
    last = ''
    if ('decisionId' in response) {
      decision.value = response
      reason.value = ''
      prior.value = response.action.startsWith('hide_') ? response.decisionId : ''
      await loadQueue()
    }
  } catch (e) { error.value = explain(e) }
  finally { busy.value = false }
}
onMounted(() => { void loadQueue() })
onUnmounted(() => { ++queueGeneration })
</script>

<template>
  <main class="center">
    <header>
      <h1>社区治理</h1>
      <RouterLink to="/inbox">返回收件箱 →</RouterLink>
    </header>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <section id="governance" class="panel">
      <RouterLink v-if="session.roles.includes('admin')" to="/admin/intake">外链管理 →</RouterLink>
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
.center { max-width: 880px; margin: 24px auto; overflow-wrap: anywhere }
header, form { display: flex; flex-wrap: wrap; align-items: center; gap: 10px }
header { justify-content: space-between }
section { padding: clamp(15px, 3vw, 24px); margin-block: 16px }
article { margin-top: 14px; padding-top: 14px; border-top: 1px solid var(--line) }
button { color: #1949ae; font-size: 14px; padding: 6px 11px }
form, section > p, #governance h2 { margin-block: 12px }
form label { flex: 1 1 155px; max-width: 350px }
form button { min-height: 40px }
label { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; font-size: 14px }
input { flex: 1; min-width: 68px }
#governance > a { float: right }
#governance article button { margin-right: 8px }
textarea { display: block; width: 100%; margin-block: .6rem }
blockquote { white-space: pre-wrap; margin: .6rem 0; padding: .8rem; background: #f3f6fa }
</style>
