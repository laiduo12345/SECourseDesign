<script setup lang="ts">
import { onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useSession } from '../session'
import Avatar from './Avatar.vue'

defineProps<{ leaving: boolean }>()
defineEmits<{ logout: [] }>()
const session = useSession()
const route = useRoute()
const open = ref(false)
const root = ref<HTMLElement>()
const trigger = ref<HTMLButtonElement>()
function outside(event: Event) {
  if (!root.value?.contains(event.target as Node)) open.value = false
}
function escape() {
  open.value = false
  trigger.value?.focus()
}
onMounted(() => {
  document.addEventListener('pointerdown', outside)
  document.addEventListener('focusin', outside)
})
onUnmounted(() => {
  document.removeEventListener('pointerdown', outside)
  document.removeEventListener('focusin', outside)
})
watch(() => [route.fullPath, session.memberId], () => { open.value = false })
</script>

<template>
  <div class="account-menu" ref="root" @keydown.esc="escape">
    <button ref="trigger" class="account-trigger" aria-label="账号菜单" title="账号菜单" aria-controls="account-links"
      :aria-expanded="open" @click="open = !open">
      <Avatar :seed="session.memberId!" :size="32" />
    </button>
    <div id="account-links" v-show="open" class="panel" @click="open = false">
      <RouterLink :to="'/members/' + session.memberId">我的主页</RouterLink>
      <RouterLink to="/drafts">草稿箱</RouterLink>
      <RouterLink to="/receipts">我的推荐回执</RouterLink>
      <RouterLink to="/sources">内容源</RouterLink>
      <RouterLink to="/inbox">消息与举报</RouterLink>
      <RouterLink v-if="session.staff" to="/inbox#governance">举报管理</RouterLink>
      <RouterLink v-if="session.roles.includes('admin')" to="/admin/intake">外链管理</RouterLink>
      <RouterLink v-if="session.roles.includes('admin')" to="/admin/harvest">采集历史</RouterLink>
      <button :disabled="leaving" @click="$emit('logout')">退出</button>
    </div>
  </div>
</template>

<style scoped>
.account-menu { position: relative }
.account-trigger { padding: 3px; display: block; border-color: transparent }
.account-trigger:hover, .account-trigger[aria-expanded=true] { background: var(--subtle) }
#account-links { position: absolute; top: calc(100% + 9px); right: 0; padding: 6px; min-width: 174px; box-shadow: 0 12px 32px #0f172a20 }
#account-links > * { display: block; width: 100%; padding: 9px 13px; color: var(--ink); border: 0; text-align: left; border-radius: 7px }
#account-links > :hover { background: var(--soft); text-decoration: none; color: var(--blue) }
#account-links button { color: var(--danger); border-top: 1px solid var(--line) }
</style>
