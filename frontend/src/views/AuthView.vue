<script setup lang="ts">
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useSession } from '../session'
import { explain } from '../api/client'

const props = defineProps<{ register: boolean }>()
const session = useSession()
const router = useRouter()
const route = useRoute()
const login = ref('')
const password = ref('')
const busy = ref(false)
const error = ref('')

async function submit() {
  if (busy.value) return
  session.notice = ''
  if (!login.value.trim() || !password.value) {
    error.value = '请填写登录名和密码。'
    return
  }
  busy.value = true
  error.value = ''
  try {
    await session.authenticate(props.register, { login: login.value, password: password.value })
    // App handles successful sign-in, including resuming a protected receipt.
    if (props.register) await router.replace({ path: '/login', query: route.query })
  } catch (e) {
    error.value = explain(e)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <main class="auth panel">
    <span class="eyebrow">DEVFORUM</span>
    <h1>{{ register ? '创建账号' : '欢迎回来' }}</h1>
    <form @submit.prevent="submit">
      <label>登录名<input v-model="login" autocomplete="username" required placeholder="输入登录名" /></label>
      <label>密码<input v-model="password" type="password" :autocomplete="register ? 'new-password' : 'current-password'" required placeholder="输入密码" /></label>
      <p v-if="error" class="error" role="alert">{{ error }}</p>
      <button class="primary" :disabled="busy">{{ busy ? '正在提交…' : register ? '注册' : '登录' }}</button>
    </form>
    <p class="muted">{{ register ? '已有账号？' : '没有账号？' }}
      <RouterLink :to="{ path: register ? '/login' : '/register', query: route.query }">{{ register ? '去登录' : '注册账号' }}</RouterLink>
    </p>
  </main>
</template>
