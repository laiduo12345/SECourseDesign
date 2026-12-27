<template>
  <main>
    <h1>注册 DevForum</h1>
    <form @submit.prevent="submit">
      <input v-model="login" placeholder="登录名" autocomplete="username" />
      <input v-model="password" type="password" placeholder="密码" autocomplete="new-password" />
      <button type="submit" :disabled="busy">注册</button>
    </form>
    <p v-if="error" class="error">{{ error }}</p>
    <RouterLink to="/login">已有账号，去登录</RouterLink>
  </main>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { apiRequest } from '../api/client'

const login = ref('')
const password = ref('')
const busy = ref(false)
const error = ref('')
const router = useRouter()

async function submit() {
  busy.value = true
  error.value = ''
  try {
    // POST /members 注册（201），成功后引导登录。
    await apiRequest('/members', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ login: login.value, password: password.value }),
    })
    await router.push('/login')
  } catch (e) {
    error.value = e instanceof Error ? e.message : '注册失败'
  } finally {
    busy.value = false
  }
}
</script>
