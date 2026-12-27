<script setup lang="ts">
import { ref } from 'vue'
import { apiRequest, explain, type Schema } from '../api/client'

const props = defineProps<{ postId: string }>()
const dialog = ref<HTMLDialogElement>()
const category = ref('广告')
const description = ref('')
const commentId = ref<string>()
const receipt = ref('')
const error = ref('')
const busy = ref(false)
let previous = '', key = ''

function open(id?: string) {
  if (busy.value) return
  commentId.value = id
  description.value = receipt.value = error.value = ''
  dialog.value?.showModal()
}
defineExpose({ open })

async function submit() {
  if (busy.value || !description.value.trim()) return
  const target = commentId.value ? {commentId: commentId.value} : {postId: props.postId}
  const body = JSON.stringify({...target, category: category.value, description: description.value.trim()})
  if (previous !== body) key = crypto.randomUUID()
  previous = body
  busy.value = true
  error.value = ''
  try {
    const result = await apiRequest<Schema['ReportResult']>('/reports', {
      method: 'POST', body, headers: {'Idempotency-Key': key}
    })
    receipt.value = result.reportId
    previous = ''
  } catch (e) { error.value = explain(e) }
  finally { busy.value = false }
}
</script>

<template>
  <dialog ref="dialog" aria-label="提交举报" @cancel="busy && $event.preventDefault()">
    <h2>举报{{ commentId ? '回复 #' + commentId : '帖子 #' + postId }}</h2>
    <p v-if="receipt" role="status">已受理，请保留案件编号 #{{ receipt }}。
      <RouterLink :to="{path:'/inbox',query:{report:receipt}}">查看案件状态</RouterLink>
    </p>
    <form v-else @submit.prevent="submit">
      <label>类别 <select v-model="category"><option>广告</option><option>侵权</option><option>其他</option></select></label>
      <label>说明<textarea v-model="description" rows="4" required /></label>
      <p v-if="error" role="alert">{{ error }}</p>
      <button class="primary" :disabled="busy || !description.trim()">提交举报</button>
    </form>
    <button class="plain" :disabled="busy" @click="dialog?.close()">关闭</button>
  </dialog>
</template>

<style scoped>
dialog { width: min(92vw, 26rem); padding: 1.5rem; border: 0; border-radius: 1rem }
dialog::backdrop { background: #12243b66 }
label, textarea { display:block; width:100%; margin-block:1rem }
</style>
