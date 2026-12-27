<template>
  <main class="auth panel">
    <span class="eyebrow">DEVFORUM</span>
    <h1>技术讨论</h1>
    <p>分享开发经验，记录解决问题的过程。</p>
    <RouterLink v-if="session.memberId" to="/submit">开始投稿 →</RouterLink>
    <RouterLink v-else to="/login">登录参与讨论 →</RouterLink>
  </main>
</template>
<script setup lang="ts">
import { useSession } from '../session'
const session = useSession()
</script>
