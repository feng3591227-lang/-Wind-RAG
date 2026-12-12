<script setup lang="ts">
import { computed, nextTick, onMounted, reactive, ref, watch } from 'vue'
import { AddIcon } from 'tdesign-icons-vue-next'
import { MessagePlugin } from 'tdesign-vue-next'
import { marked } from 'marked'
import DOMPurify from 'dompurify'
import { api, type Citation, type Session } from '../api'
import { currentKb, loadKbs, store } from '../store'

interface UiMessage {
  role: 'user' | 'assistant'
  content: string
  citations?: Citation[]
  streaming?: boolean
}

marked.setOptions({ breaks: true, gfm: true })

const sessions = ref<Session[]>([])
const currentSessionId = ref<number | null>(null)
const messages = ref<UiMessage[]>([])
const input = ref('')
const sending = ref(false)
const threadRef = ref<HTMLElement | null>(null)

const kbName = computed(() => currentKb()?.name ?? '')

async function loadSessions() {
  if (!store.currentKbId) {
    sessions.value = []
    return
  }
  try {
    sessions.value = await api.listSessions(store.currentKbId)
  } catch {
    /* ignore */
  }
}

function resetChat() {
  currentSessionId.value = null
  messages.value = []
}

async function scrollToBottom() {
  await nextTick()
  const el = threadRef.value
  if (el) el.scrollTop = el.scrollHeight
}

function renderMd(content: string) {
  return DOMPurify.sanitize(marked.parse(content) as string)
}

watch(
  () => store.currentKbId,
  async () => {
    resetChat()
    sessions.value = []
    await loadSessions()
  },
)

onMounted(async () => {
  try {
    await loadKbs()
  } catch {
    /* ignore */
  }
  await loadSessions()
})

async function openSession(session: Session) {
  currentSessionId.value = session.id
  try {
    const history = await api.listMessages(session.id)
    messages.value = history.map((m) => ({
      role: m.role,
      content: m.content,
      citations: m.citations ?? [],
    }))
    await scrollToBottom()
  } catch (err) {
    MessagePlugin.error((err as Error).message)
  }
}

async function send() {
  const question = input.value.trim()
  if (!question || sending.value) return
  if (!store.currentKbId) {
    MessagePlugin.warning('请先选择知识库')
    return
  }

  input.value = ''
  sending.value = true
  messages.value.push({ role: 'user', content: question })
  const assistant = reactive<UiMessage>({ role: 'assistant', content: '', streaming: true })
  messages.value.push(assistant)
  scrollToBottom()

  try {
    await api.chat(store.currentKbId, question, currentSessionId.value, {
      onSession: (id) => {
        if (currentSessionId.value === null) {
          currentSessionId.value = id
          loadSessions()
        }
      },
      onToken: (token) => {
        assistant.content += token
        scrollToBottom()
      },
      onDone: (citations) => {
        assistant.citations = citations
        assistant.streaming = false
      },
      onError: (message) => {
        if (!assistant.content) assistant.content = `出错了：${message}`
        assistant.streaming = false
        MessagePlugin.error(message)
      },
    })
  } catch (err) {
    if (!assistant.content) assistant.content = `请求失败：${(err as Error).message}`
    assistant.streaming = false
    MessagePlugin.error((err as Error).message)
  } finally {
    assistant.streaming = false
    sending.value = false
    loadSessions()
    await scrollToBottom()
  }
}
</script>

<template>
  <div v-if="!store.currentKbId" class="empty-hint" style="height: 100%">
    请先在顶部选择知识库，再开始提问
  </div>

  <div v-else class="chat-shell">
    <aside class="chat-sessions">
      <t-button block theme="primary" variant="outline" @click="resetChat">
        <template #icon><AddIcon /></template>
        新对话
      </t-button>
      <div class="session-list">
        <div
          v-for="session in sessions"
          :key="session.id"
          class="session-item"
          :class="{ active: session.id === currentSessionId }"
          @click="openSession(session)"
        >
          {{ session.title }}
        </div>
        <div v-if="!sessions.length" class="muted" style="padding: 8px; font-size: 12.5px">
          暂无历史对话
        </div>
      </div>
    </aside>

    <div class="chat-main">
      <div ref="threadRef" class="chat-thread">
        <div v-if="!messages.length" class="empty-hint">
          基于「{{ kbName }}」提问，回答会自动附带引用来源
        </div>
        <div v-for="(message, index) in messages" :key="index" class="msg" :class="message.role">
          <div class="avatar" :class="message.role === 'user' ? 'user' : 'bot'">
            {{ message.role === 'user' ? '我' : 'AI' }}
          </div>
          <div class="bubble">
            <template v-if="message.role === 'user'">{{ message.content }}</template>
            <template v-else>
              <div class="md" v-html="renderMd(message.content || '思考中…')"></div>
              <span v-if="message.streaming" class="cursor"></span>
              <div v-if="message.citations?.length" class="citations">
                <div v-for="cite in message.citations" :key="cite.index" class="citation">
                  <div class="cite-head">
                    <span>来源 [{{ cite.index }}]</span>
                    <span class="muted">
                      {{ cite.filename }} · 片段 {{ cite.seq + 1 }} · 相关度 {{ cite.score.toFixed(3) }}
                    </span>
                  </div>
                  <div class="cite-snippet">{{ cite.snippet }}</div>
                </div>
              </div>
            </template>
          </div>
        </div>
      </div>

      <div class="chat-input">
        <div class="chat-input-inner">
          <textarea
            v-model="input"
            class="chat-textarea"
            placeholder="输入问题，Enter 发送，Shift + Enter 换行"
            @keydown.enter.exact.prevent="send"
          ></textarea>
          <t-button theme="primary" :loading="sending" @click="send">发送</t-button>
        </div>
      </div>
    </div>
  </div>
</template>
