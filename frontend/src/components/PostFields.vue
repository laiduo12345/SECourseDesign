<script setup lang="ts">
defineProps<{ busy: boolean; requireBody?: boolean }>()
const title = defineModel<string>('title', { required: true })
const body = defineModel<string>('body', { required: true })
</script>

<template>
  <label>标题<input v-model="title" required :disabled="busy" /></label>
  <slot />
  <label>正文<textarea v-model="body" rows="10" :required="requireBody" :disabled="busy" placeholder="用 Markdown 记录思路和代码"></textarea></label>
</template>
