<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'

const keyword = defineModel<string>({ default: '' })
defineEmits<{ search: [query: string] }>()
const input = ref<HTMLInputElement>()
function shortcut(event: KeyboardEvent) {
  if (event.key !== '/' || event.ctrlKey || event.altKey || event.metaKey || event.isComposing ||
      event.defaultPrevented || document.querySelector('dialog[open]') ||
      (event.target instanceof Element && event.target.closest('input, textarea, select, [contenteditable]'))) return
  event.preventDefault()
  input.value?.focus()
  input.value?.select()
}
onMounted(() => document.addEventListener('keydown', shortcut))
onUnmounted(() => document.removeEventListener('keydown', shortcut))
</script>

<template>
  <form class="search" role="search" @submit.prevent="$emit('search', keyword.trim())">
    <button type="submit" aria-label="搜索" title="搜索">
      <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
        <circle cx="10.5" cy="10.5" r="7.5"/><path d="m16 16 5 5"/>
      </svg>
    </button>
    <input ref="input" v-model="keyword" type="search" aria-label="搜索关键词" aria-keyshortcuts="/"
      placeholder="搜索标题、正文或标签" />
    <kbd aria-hidden="true">/</kbd>
  </form>
</template>

<style scoped>
.search { display: flex; align-items: center; background: var(--subtle); border: 1px solid var(--line); border-radius: 9px; padding-right: 10px; color: var(--muted) }
.search:focus-within { border-color: var(--blue); background: white; box-shadow: 0 0 0 3px #2563eb18 }
.search button { display: grid; place-items: center; padding: 0; width: 38px; height: 36px; border: 0; background: none }
.search input { flex: 1; font-size: 14px; padding: 5px 0; border: 0; background: none; color: var(--ink); outline: none }
.search input::placeholder { color: var(--muted) }
kbd { padding: 0 6px; font: 12px/18px Consolas,monospace; border: 1px solid #cbd5e1; background: white; border-radius: 4px }
@media (max-width: 760px) { kbd { display: none } .search input { font-size: 16px } }
</style>
