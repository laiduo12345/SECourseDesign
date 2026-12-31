<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ApiError, apiRequest, explain, writeOptions, type Schema } from '../api/client'
import { useSession } from '../session'

type Step = Schema['ReportStep']['action']
const props = defineProps<{
  report: Schema['ReportResult'] & {handlerId?: string; allowedActions?: Step[]}
  boardId?: string
  subject: string
  evidence: string
  disabled: boolean
}>()
const emit = defineEmits<{busy:[value:boolean]; refresh:[message:string]}>()
const session = useSession()
const labels = {verify:'开始核实', escalate:'移交管理员', take_over:'管理员接手'}
const admin = computed(() => session.roles.includes('admin'))
const available = computed(() => {
  const r = props.report
  if (!session.staff || r.status === 'closed') return []
  // The legacy queue lacks handling metadata and its API has no PUT route.
  if (!props.boardId && !r.allowedActions) return []
  const local = admin.value || (!!props.boardId && session.canModerate(props.boardId))
  const mine = !r.handlerId || r.handlerId === session.memberId
  const steps: Step[] = []
  if (r.status === 'escalated') {
    if (admin.value && r.handlerId !== session.memberId) steps.push('take_over')
  } else if (mine) {
    if (r.status === 'accepted' && local) steps.push('verify')
    if (!admin.value && (local || r.allowedActions?.includes('escalate'))) steps.push('escalate')
  }
  return steps.filter(step => !r.allowedActions || r.allowedActions.includes(step))
})
const pending = ref<Step>()
const sending = ref(false)
const error = ref('')
const attempts = new Map<Step,string>()
watch(() => props.report, () => { pending.value = undefined; error.value = ''; attempts.clear() })
async function confirm() {
  const action = pending.value
  if (!action || sending.value || props.disabled || !available.value.includes(action)) return
  const key = attempts.get(action) ?? crypto.randomUUID()
  attempts.set(action,key)
  const id = props.report.reportId
  sending.value = true
  emit('busy',true)
  error.value = ''
  let message = ''
  try {
    await apiRequest('/reports/'+id+'/handling', writeOptions('PUT',{action},key))
    message = '案件 #'+id+' 已提交「'+labels[action]+'」，请核对最新队列。'
  } catch (e) {
    if (e instanceof ApiError && [403,404,409].includes(e.status)) {
      message = '案件 #'+id+' 权限或状态已变化，已请求最新队列。'
    } else error.value = explain(e)
  } finally {
    sending.value = false
    emit('busy',false)
    if (message) {
      pending.value = undefined
      emit('refresh',message)
    }
  }
}
</script>

<template>
  <div v-if="available.length" class="handling">
    <template v-if="!pending">
      <button v-for="step in available" :key="step" :disabled="disabled" @click="pending=step">{{ labels[step] }}</button>
    </template>
    <section v-else aria-label="确认案件操作">
      <strong>确认{{ labels[pending] }}？案件 #{{ report.reportId }} · {{ subject }}</strong>
      <p>{{ evidence }}</p>
      <p v-if="error" role="alert">{{ error }}</p>
      <button :disabled="sending" @click="pending=undefined; error=''">取消</button>
      <button class="primary" :disabled="disabled || sending" @click="confirm">确认提交</button>
    </section>
  </div>
</template>

<style scoped>
.handling { margin-block: 1rem; padding: 1rem; background: #f3f6ff; border-radius: .7rem; overflow-wrap: anywhere }
button { margin-right: .6rem; padding: .45rem .8rem }
</style>
