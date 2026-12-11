<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { MediaLibraryIcon, FileIcon, ChatIcon } from 'tdesign-icons-vue-next'
import { MessagePlugin } from 'tdesign-vue-next'
import { loadKbs, setCurrentKb, store } from './store'
import { getToken } from './api'
import { useAuthStore } from './stores/auth'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const navItems = [
  { path: '/knowledge', label: '知识库', icon: MediaLibraryIcon },
  { path: '/documents', label: '文档管理', icon: FileIcon },
  { path: '/chat', label: '知识问答', icon: ChatIcon },
]

// 只有登录后（且不在登录页）才渲染侧边栏外壳；未登录时全屏展示登录页
const showShell = computed(() => !!auth.token && route.path !== '/login')

async function bootstrap() {
  if (!getToken()) return
  await auth.fetchProfile()
  try {
    await loadKbs()
  } catch {
    /* 后端未启动时不阻塞页面渲染 */
  }
}

onMounted(bootstrap)

watch(
  () => auth.token,
  async (token) => {
    if (token) {
      try {
        await loadKbs()
      } catch {
        /* ignore */
      }
    }
  },
)

const kbOptions = computed(() => store.kbs.map((kb) => ({ label: kb.name, value: kb.id })))

function handleChange(value: string | number) {
  setCurrentKb(Number(value))
}

const initial = computed(() => (auth.user?.display_name || 'U').slice(0, 1).toUpperCase())

const userOptions = [
  { content: '个人资料', value: 'profile' },
  { content: '退出登录', value: 'logout' },
]

const profileVisible = ref(false)
const saving = ref(false)
const profileName = ref('')
const profilePassword = ref('')

function onUserMenu(data: { value?: string }) {
  if (data.value === 'profile') {
    profileName.value = auth.user?.display_name ?? ''
    profilePassword.value = ''
    profileVisible.value = true
  } else if (data.value === 'logout') {
    doLogout()
  }
}

async function saveProfile() {
  if (!profileName.value.trim()) {
    MessagePlugin.warning('昵称不能为空')
    return
  }
  if (profilePassword.value && profilePassword.value.length < 8) {
    MessagePlugin.warning('密码至少 8 位')
    return
  }
  saving.value = true
  try {
    const payload: { display_name?: string; password?: string } = {
      display_name: profileName.value.trim(),
    }
    if (profilePassword.value) payload.password = profilePassword.value
    await auth.updateProfile(payload)
    MessagePlugin.success('资料已更新')
    profileVisible.value = false
    profilePassword.value = ''
  } catch (err) {
    MessagePlugin.error((err as Error).message)
  } finally {
    saving.value = false
  }
}

async function doLogout() {
  await auth.logout()
  MessagePlugin.success('已退出登录')
  router.push('/login')
}
</script>

<template>
  <div v-if="showShell" class="app-shell">
    <aside class="sidebar">
      <div class="brand">
        <div class="brand-logo">W</div>
        <div class="brand-text">
          <strong>Wind RAG</strong>
          <span>知识问答库</span>
        </div>
      </div>
      <nav class="nav">
        <router-link
          v-for="item in navItems"
          :key="item.path"
          class="nav-item"
          :class="{ active: route.path === item.path }"
          :to="item.path"
        >
          <component :is="item.icon" />
          <span>{{ item.label }}</span>
        </router-link>
      </nav>
      <div class="sidebar-footer">
        FastAPI · MySQL · 阿里云百炼<br />
        纯向量检索 · 引用可溯源
      </div>
    </aside>

    <div class="main">
      <header class="topbar">
        <div class="scope">
          <span class="scope-label">当前知识库</span>
          <t-select
            :options="kbOptions"
            :value="store.currentKbId ?? undefined"
            placeholder="请选择知识库"
            style="width: 240px"
            @change="handleChange"
          />
        </div>
        <div class="topbar-right">
          <span class="muted" style="font-size: 12.5px">PDF / Word / TXT / Excel / Markdown</span>
          <t-dropdown :options="userOptions" @click="onUserMenu">
            <div class="user-chip">
              <span class="user-avatar">{{ initial }}</span>
              <span class="user-name">{{ auth.user?.display_name || '用户' }}</span>
            </div>
          </t-dropdown>
        </div>
      </header>
      <div class="content">
        <router-view />
      </div>
    </div>
  </div>

  <router-view v-else />

  <t-dialog
    v-if="showShell"
    v-model:visible="profileVisible"
    header="个人资料"
    :confirm-btn="{ content: '保存', loading: saving }"
    @confirm="saveProfile"
  >
    <t-form label-align="top">
      <t-form-item label="邮箱">
        <t-input :value="auth.user?.email ?? ''" disabled />
      </t-form-item>
      <t-form-item label="昵称">
        <t-input v-model="profileName" placeholder="你的昵称" />
      </t-form-item>
      <t-form-item label="新密码（留空则不修改）">
        <t-input v-model="profilePassword" type="password" placeholder="至少 8 位" />
      </t-form-item>
    </t-form>
  </t-dialog>
</template>
