<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ApiError, apiRequest, explain, writeOptions, type Schema } from '../api/client'
import { useSession } from '../session'

type Step = Schema['ReportStep']['action']
const props = defineProps<{
  report?: Schema['ReportResult']
  subject?: string
  evidence?: string
  disabled: boolean
}>()
const emit = defineEmits<{busy:[value:boolean]; refresh:[message:string]}>()
const session = useSession()
const labels = {verify:'开始核实', escalate:'移交管理员', take_over:'管理员接手'}
const admin = computed(() => session.roles.includes('admin'))
const number = ref('')
const reportId = computed(() => props.report?.reportId ?? number.value)
const valid = computed(() => /^[1-9]\d{0,18}$/.test(reportId.value))
const available = computed<Step[]>(() => {
  if (!session.staff) return []
  const r = props.report
  // GET /reports already scopes every row to the reviewer's boards.
  // A known ID outside that queue permits only a blind transfer, never a read.
  if (!r) return admin.value ? [] : ['escalate']
  if (r.status === 'accepted' && !r.handlerId) return admin.value ? ['verify'] : ['verify','escalate']
  if (r.status === 'escalated' && !r.handlerId && admin.value) return ['take_over']
  if (r.status === 'verifying' && r.handlerId && r.handlerId === session.memberId && !admin.value) {
    return ['escalate']
  }
  return []
})
const pending = ref<Step>()
const sending = ref(false)
const error = ref('')
const attempts = new Map<string,string>()
function cancel() {
  pending.value = undefined
  error.value = ''
}
watch(() => props.report, cancel)
async function confirm() {
  const action = pending.value
  if (!action || !valid.value || sending.value || props.disabled || !available.value.includes(action)) return
  const id = reportId.value
  const intent = id + '/' + action
  const key = attempts.get(intent) ?? crypto.randomUUID()
  attempts.set(intent,key)
  sending.value = true
  emit('busy',true)
  error.value = ''
  let message = ''
  try {
    await apiRequest('/reports/'+id+'/handling', writeOptions('PUT',{action},key))
    message = '案件 #'+id+' 已提交「'+labels[action]+'」，请核对最新队列。'
    number.value = ''
  } catch (e) {
    if (e instanceof ApiError && [403,404,409].includes(e.status)) {
      message = '案件 #'+id+' 未能处理，请核对案号、权限和最新状态。'
    } else error.value = explain(e)
  } finally {
    sending.value = false
    emit('busy',false)
    if (message) {
      attempts.delete(intent)
      cancel()
      emit('refresh',message)
    }
  }
}
</script>

<template>
  <div v-if="available.length" class="handling">
    <section v-if="pending" aria-label="确认案件操作">
      <strong>确认{{ labels[pending] }}？案件 #{{ reportId }}<template v-if="subject"> · {{ subject }}</template></strong>
      <p>{{ report ? evidence : '仅将该案交给管理员，不读取案件内容。请核对案号。' }}</p>
      <p v-if="error" role="alert" class="error">{{ error }}</p>
      <button :disabled="sending" @click="cancel">取消</button>
      <button class="primary" :disabled="disabled || sending" @click="confirm">确认提交</button>
    </section>
    <form v-else-if="!report" @submit.prevent="valid && !disabled && (pending='escalate')">
      <label>已知案号 <input v-model.trim="number" inputmode="numeric" required pattern="[1-9][0-9]{0,18}" :disabled="disabled" /></label>
      <button :disabled="!valid || disabled">移交管理员</button>
    </form>
    <template v-else>
      <button v-for="step in available" :key="step" :disabled="disabled" @click="pending=step">{{ labels[step] }}</button>
    </template>
  </div>
</template>

<style scoped>
.handling { margin-block: 1rem; padding: 1rem; background: var(--soft); border-radius: .7rem; overflow-wrap: anywhere }
form { display: flex; align-items: center; flex-wrap: wrap; gap: .6rem }
input { max-width: 13rem }
p { white-space: pre-wrap; max-height: 25dvh; overflow: auto }
button { margin-right: .6rem; padding: .45rem .8rem }
</style>
