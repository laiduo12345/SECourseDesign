<template>
  <main>
    <h1>登录 DevForum</h1>
    <form @submit.prevent="submit">
      <input v-model="login" placeholder="登录名" autocomplete="username" />
      <input v-model="password" type="password" placeholder="密码" autocomplete="current-password" />
      <button type="submit" :disabled="busy">登录</button>
    </form>
    <p v-if="error" class="error">{{ error }}</p>
    <RouterLink to="/register">注册账号</RouterLink>
  </main>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { apiRequest, setCsrfToken } from '../api/client'

const login = ref('')
const password = ref('')
const busy = ref(false)
const error = ref('')
const router = useRouter()

async function submit() {
  busy.value = true
  error.value = ''
  try {
    // POST /session 返回 Session，其中 csrfToken 供后续写请求使用。
    const session = await apiRequest<{ csrfToken: string }>('/session', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ login: login.value, password: password.value }),
    })
    setCsrfToken(session.csrfToken)
    // TODO(I1-10): 登录成功后跳转到最新列表页。
    await router.push('/')
  } catch (e) {
    error.value = e instanceof Error ? e.message : '登录失败'
  } finally {
    busy.value = false
  }
}
</script>
