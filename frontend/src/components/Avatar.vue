<script setup lang="ts">
import { computed } from 'vue'

const props = withDefaults(defineProps<{ seed: string; size?: number }>(), { size: 36 })
const colors = ['#0e7490', '#4f46e5', '#168259', '#ad570e', '#7c3aed', '#2563eb', '#bc4164']
const pattern = computed(() => {
  let hash = 5381
  for (const ch of 'member/' + props.seed) hash = Math.imul(hash, 33) ^ ch.charCodeAt(0)
  hash = Math.imul(hash ^ (hash >>> 16), 0x45d9f3b) >>> 0
  const pixels = []
  for (let i = 0; i < 25; i++) {
    const x = i % 5, y = Math.floor(i / 5)
    if (hash & (1 << (y * 3 + Math.min(x, 4 - x)))) pixels.push({ x, y })
  }
  return { pixels, color: colors[hash % colors.length] }
})
</script>

<template>
  <svg :width="size" :height="size" viewBox="-1 -1 7 7" class="avatar" aria-hidden="true"
    :style="{ color: pattern.color }" fill="currentColor">
    <rect x="-1" y="-1" width="7" height="7" opacity=".1" />
    <rect v-for="p in pattern.pixels" :key="p.x + 5*p.y" :x="p.x" :y="p.y" width="1" height="1" />
  </svg>
</template>

<style scoped>
.avatar { display: block; flex: none; border-radius: 9px; outline: 1px solid #0f172a0d; outline-offset: -1px }
</style>
