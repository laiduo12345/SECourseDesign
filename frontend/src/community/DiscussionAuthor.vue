<script setup lang="ts">
import Avatar from '../components/Avatar.vue'

defineProps<{ id:string; name?:string; owner?:string }>()
</script>

<template>
  <a class="author" :href="'/members/' + id" :title="(name ? name + ' · ' : '') + '成员 ' + id"
    :aria-label="(name ? name + '，' : '') + '成员 ' + id">
    <Avatar :seed="id" :size="28" />
    <span>{{ name || '成员 ' + id }}</span>
  </a>
  <span v-if="owner===id" class="owner">楼主</span>
</template>

<style scoped>
.author { display: inline-flex; align-items: center; gap: 9px; max-width: 100%; min-width: 0; font-size: 14px; color: var(--ink); font-weight: 600 }
.author span { min-width: 0; overflow-wrap: anywhere }
.author:hover { color: var(--blue) }
.owner { font-size: 12px; padding: 1px 6px; border-radius: 5px; background: var(--soft); color: #1949ae; font-weight: 600 }
</style>
