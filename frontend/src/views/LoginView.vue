<script setup lang="ts">
import { ref } from 'vue'
import { MessagePlugin } from 'tdesign-vue-next'
import { useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth'

const router = useRouter()
const auth = useAuthStore()

const tab = ref<'login' | 'register'>('login')
const loading = ref(false)

const email = ref('')
const password = ref('')
const displayName = ref('')
const rEmail = ref('')
const rPassword = ref('')
const rDisplayName = ref('')

async function onLogin() {
  if (!email.value || !password.value) {
    MessagePlugin.warning('请输入邮箱和密码')
    return
  }
  loading.value = true
  try {
    await auth.login(email.value, password.value)
    MessagePlugin.success('登录成功')
    router.push('/')
  } catch (err) {
    MessagePlugin.error((err as Error).message || '登录失败')
  } finally {
    loading.value = false
  }
}

async function onRegister() {
  if (!rEmail.value || !rPassword.value || !rDisplayName.value) {
    MessagePlugin.warning('请填写邮箱、昵称和密码')
    return
  }
  if (rPassword.value.length < 8) {
    MessagePlugin.warning('密码至少 8 位')
    return
  }
  loading.value = true
  try {
    await auth.register(rEmail.value, rPassword.value, rDisplayName.value)
    MessagePlugin.success('注册成功，已自动登录')
    router.push('/')
  } catch (err) {
    MessagePlugin.error((err as Error).message || '注册失败')
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="login-page">
    <div class="login-hero">
      <div class="hero-inner">
        <h1>Wind RAG</h1>
        <p>知识库问答 · 检索增强生成平台</p>
        <ul>
          <li>PDF / Word / TXT / Excel / Markdown 自动解析入库</li>
          <li>百炼向量检索，回答附带引用溯源</li>
          <li>SSE 流式输出，随问随答</li>
          <li>会话历史与多知识库管理</li>
        </ul>
      </div>
    </div>
    <div class="login-panel">
      <div class="login-card">
        <h2 class="login-title">{{ tab === 'login' ? '登录' : '注册账号' }}</h2>
        <template v-if="tab === 'login'">
          <div class="form">
            <t-input v-model="email" label="邮箱" placeholder="you@example.com" size="large" />
            <t-input
              v-model="password"
              type="password"
              label="密码"
              placeholder="••••••••"
              size="large"
            />
            <t-button theme="primary" size="large" block :loading="loading" @click="onLogin">
              登录
            </t-button>
            <p class="hint">还没有账号？<a @click="tab = 'register'">立即注册</a></p>
          </div>
        </template>
        <template v-else>
          <div class="form">
            <t-input v-model="rEmail" label="邮箱" placeholder="you@example.com" size="large" />
            <t-input v-model="rDisplayName" label="昵称" placeholder="你的昵称" size="large" />
            <t-input
              v-model="rPassword"
              type="password"
              label="密码"
              placeholder="至少 8 位"
              size="large"
            />
            <t-button theme="primary" size="large" block :loading="loading" @click="onRegister">
              注册并登录
            </t-button>
            <p class="hint">已有账号？<a @click="tab = 'login'">返回登录</a></p>
          </div>
        </template>
      </div>
    </div>
  </div>
</template>
