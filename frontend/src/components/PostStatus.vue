<script setup lang="ts">
import type { Schema } from '../api/client'
defineProps<{ item: Schema['PostSummary'] }>()
</script>

<template>
  <span v-if="item.pinned" class="kind pinned">置顶</span>
  <span v-if="item.quality === 'featured'" class="kind">精选</span>
  <span v-if="item.outdated" class="kind discussion">已过时</span>
  <span v-if="item.locked" class="kind locked">已锁定</span>
</template>
