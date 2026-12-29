<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ApiError, apiRequest, explain, writeOptions, type Schema } from '../api/client'
import PostFields from '../components/PostFields.vue'
import { useSession } from '../session'

const props = defineProps<{ action: 'edit' | 'delete'; post: Schema['Post'] }>()
const session = useSession()
const emit = defineEmits<{ cancel: [refresh: boolean]; saved: []; deleted: [] }>()
const { summary, version } = props.post
const editing = props.action === 'edit'
const external = summary.kind === 'external'
const dialog = ref<HTMLDialogElement>()
const title = ref(summary.title)
const board = ref(summary.boardId)
const boards = ref<Schema['Catalog']['boards']>([])
const boardError = ref(false)
const body = ref(props.post.bodyMarkdown ?? '')
const tags = ref([...summary.tags])
const newTags = ref('')
const busy = ref(false)
const error = ref('')
const stale = ref(false)
const targets = computed(() => boards.value.filter(b => b.id === summary.boardId ||
  (session.canModerate(summary.boardId) && session.canModerate(b.id))))
const validation = computed(() => {
  if (!title.value.trim()) return '请填写标题。'
  if (!body.value.trim() && (!external || body.value)) return '正文需要包含非空白字符。'
  if (board.value !== summary.boardId && !targets.value.some(b => b.id === board.value)) {
    return '板块权限已变化，请重新选择板块。'
  }
  return ''
})
let previous = '', key = ''

async function loadBoards() {
  boardError.value = false
  try {
    boards.value = (await apiRequest<Schema['Catalog']>('/catalog')).boards
  } catch {
    boardError.value = true
  }
}
onMounted(() => {
  dialog.value?.showModal()
  if (editing) void loadBoards()
})

function addTags() {
  const names = newTags.value.split(/[,，]/).map(t => t.trim()).filter(Boolean)
  tags.value = [...new Set([...tags.value, ...names])]
  newTags.value = ''
}
function enterTag(event: KeyboardEvent) {
  if (event.isComposing) return
  event.preventDefault()
  addTags()
}
function cancel() {
  if (busy.value) return
  dialog.value?.close()
  // An interrupted request may already have committed.
  emit('cancel', !!key)
}
async function submit() {
  if (busy.value || stale.value || (editing && validation.value)) return
  if (editing) addTags()
  const data: Schema['EditPost'] | undefined = editing ? {
    title: title.value.trim(), bodyMarkdown: body.value || undefined, tags: tags.value,
    boardId: board.value,
  } : undefined
  const payload = JSON.stringify(data)
  if (!key || previous !== payload) key = crypto.randomUUID()
  previous = payload
  const options = writeOptions(editing ? 'PUT' : 'DELETE', data, key)
  options.headers = { ...options.headers, 'X-Post-Version': String(version) }
  busy.value = true
  error.value = ''
  try {
    await apiRequest('/posts/' + summary.id, options)
    dialog.value?.close()
    if (editing) emit('saved')
    else emit('deleted')
  } catch (e) {
    stale.value = e instanceof ApiError && (e.status === 409 || e.status === 404)
    error.value = explain(e)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <dialog ref="dialog" :class="{ compact: !editing }" aria-labelledby="manage-title" @cancel.prevent="cancel">
    <form @submit.prevent="submit">
      <h2 id="manage-title">{{ editing ? '编辑帖子' : '删除帖子' }}</h2>
      <template v-if="editing">
        <PostFields v-model:title="title" v-model:body="body" :busy="busy" :require-body="!external">
          <label>所属板块
            <select v-model="board" :disabled="busy || (board === summary.boardId && targets.length < 2)">
              <option v-if="!boards.some(b => b.id === summary.boardId)" :value="summary.boardId">当前板块 #{{ summary.boardId }}</option>
              <option v-for="item in targets" :key="item.id" :value="item.id">{{ item.name }}</option>
            </select>
          </label>
          <p v-if="boardError" class="muted">板块名称加载失败，仍可在原板块保存。
            <button type="button" class="plain" @click="loadBoards">重试</button>
          </p>
          <div>
            <label>标签
              <input v-model="newTags" :disabled="busy" placeholder="回车添加，多个用逗号分隔"
                @keydown.enter="enterTag" />
            </label>
            <div v-if="tags.length" class="tags">
              <button v-for="(tag, index) in tags" :key="tag" type="button" :disabled="busy"
                :aria-label="'移除标签 ' + tag" @click="tags.splice(index, 1)">{{ tag }} ×</button>
            </div>
          </div>
        </PostFields>
        <p v-if="external" class="muted">正文留空将保留原内容。原文链接、来源和推荐理由不可更改。</p>
        <p v-if="validation" class="error" role="status">{{ validation }}</p>
      </template>
      <p v-else>确定删除《{{ summary.title }}》吗？删除后帖子和相关讨论将不再公开，此操作无法撤销。</p>
      <p v-if="error" role="alert" class="error">{{ error }}
        <template v-if="stale && editing">请先复制需要保留的修改，再放弃修改并刷新。</template>
      </p>
      <div class="controls">
        <button type="button" :disabled="busy" :autofocus="!editing" @click="cancel">
          {{ stale ? (editing ? '放弃修改并刷新' : '返回并刷新') : '取消' }}
        </button>
        <button v-if="!stale" type="submit" class="primary" :class="{ danger: !editing }"
          :disabled="busy || (editing && !!validation)">
          {{ editing ? (busy ? '正在保存…' : '保存修改') : (busy ? '正在删除…' : '确认删除') }}
        </button>
      </div>
    </form>
  </dialog>
</template>

<style scoped>
dialog { width: min(680px, 94vw); max-height: 92dvh; padding: 0; border: 0; border-radius: 16px; color: var(--ink); font-size: 15px }
dialog.compact { width: min(440px, 94vw) }
dialog::backdrop { background: rgb(18 32 58 / 45%) }
form { display: grid; gap: 14px; padding: clamp(18px, 4vw, 30px); grid-template-columns: minmax(0, 1fr) }
h2 { font-size: 21px }
form :deep(label) { display: grid; gap: 5px; font-weight: 600; min-width: 0 }
form :deep(input), form :deep(textarea), select { width: 100%; font-weight: 400 }
form :deep(textarea) { height: clamp(140px, 26dvh, 320px); font-family: Consolas, monospace }
select:disabled { opacity: 1; color: var(--muted); background: #f5f7fb; cursor: default }
.controls { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 12px }
.danger { background: #b02a24 }
.danger:hover { background: #90221c }
</style>
