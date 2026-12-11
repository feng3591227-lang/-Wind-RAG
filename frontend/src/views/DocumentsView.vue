<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { RefreshIcon, UploadIcon } from 'tdesign-icons-vue-next'
import { MessagePlugin } from 'tdesign-vue-next'
import { api, type Doc } from '../api'
import { currentKb, loadKbs, store } from '../store'

const router = useRouter()
const docs = ref<Doc[]>([])
const loading = ref(false)
const uploading = ref(false)
const dragging = ref(false)
const fileInput = ref<HTMLInputElement | null>(null)
let timer: number | undefined

const kb = computed(() => currentKb())

const STATUS_TEXT: Record<Doc['status'], string> = {
  PENDING: '排队中',
  PROCESSING: '解析中',
  READY: '已就绪',
  FAILED: '失败',
}

async function loadDocs() {
  if (!store.currentKbId) {
    docs.value = []
    return
  }
  loading.value = true
  try {
    docs.value = await api.listDocs(store.currentKbId)
  } catch (err) {
    MessagePlugin.error((err as Error).message)
  } finally {
    loading.value = false
  }
}

function syncPolling() {
  const active = docs.value.some((d) => d.status === 'PENDING' || d.status === 'PROCESSING')
  if (active && timer === undefined) {
    timer = window.setInterval(loadDocs, 2500)
  } else if (!active && timer !== undefined) {
    window.clearInterval(timer)
    timer = undefined
  }
}

watch(docs, syncPolling)
watch(
  () => store.currentKbId,
  () => loadDocs(),
)

onMounted(async () => {
  try {
    await loadKbs()
  } catch {
    /* ignore */
  }
  await loadDocs()
})

onUnmounted(() => {
  if (timer !== undefined) window.clearInterval(timer)
})

async function uploadFiles(files: FileList | File[]) {
  if (!store.currentKbId) {
    MessagePlugin.warning('请先创建或选择知识库')
    return
  }
  uploading.value = true
  try {
    for (const file of Array.from(files)) {
      try {
        await api.uploadDoc(store.currentKbId, file)
        MessagePlugin.success(`${file.name} 已提交，正在后台解析`)
      } catch (err) {
        MessagePlugin.error(`${file.name}：${(err as Error).message}`)
      }
    }
    await loadDocs()
  } finally {
    uploading.value = false
  }
}

function openFilePicker() {
  fileInput.value?.click()
}

function onFileChange(event: Event) {
  const input = event.target as HTMLInputElement
  if (input.files?.length) uploadFiles(input.files)
  input.value = ''
}

function onDrop(event: DragEvent) {
  dragging.value = false
  if (event.dataTransfer?.files?.length) uploadFiles(event.dataTransfer.files)
}

async function remove(doc: Doc) {
  try {
    await api.deleteDoc(doc.id)
    MessagePlugin.success('文档已删除')
    await loadDocs()
  } catch (err) {
    MessagePlugin.error((err as Error).message)
  }
}

function formatDate(value: string) {
  return value?.replace('T', ' ').slice(0, 19) ?? ''
}
</script>

<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h2 class="page-title">文档管理</h2>
        <p class="page-sub">
          <template v-if="kb">当前知识库：{{ kb.name }} · 上传后自动解析、分块并生成向量</template>
          <template v-else>尚未选择知识库</template>
        </p>
      </div>
      <div style="display: flex; gap: 10px">
        <t-button variant="outline" :loading="loading" @click="loadDocs">
          <template #icon><RefreshIcon /></template>
          刷新
        </t-button>
        <t-button theme="primary" :loading="uploading" :disabled="!store.currentKbId" @click="openFilePicker">
          <template #icon><UploadIcon /></template>
          上传文档
        </t-button>
      </div>
    </div>

    <div v-if="!store.currentKbId" class="empty-hint">
      请先在顶部选择知识库，或
      <a @click="router.push('/knowledge')">去创建一个</a>
    </div>

    <template v-else>
      <input
        ref="fileInput"
        type="file"
        multiple
        accept=".pdf,.docx,.txt,.md,.markdown,.xlsx,.xls"
        style="display: none"
        @change="onFileChange"
      />
      <div
        class="dropzone"
        :class="{ drag: dragging }"
        @click="openFilePicker"
        @dragover.prevent="dragging = true"
        @dragleave.prevent="dragging = false"
        @drop.prevent="onDrop"
      >
        拖拽文件到这里，或 <strong>点击选择</strong> 上传<br />
        支持 PDF / Word(.docx) / TXT / Excel(.xlsx, .xls) / Markdown
      </div>

      <div class="card" style="overflow: hidden">
        <table class="data-table">
          <thead>
            <tr>
              <th>文件名</th>
              <th>状态</th>
              <th>分块数</th>
              <th>上传时间</th>
              <th style="width: 90px">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="doc in docs" :key="doc.id">
              <td>{{ doc.filename }}</td>
              <td>
                <span class="status" :class="`status-${doc.status}`">{{ STATUS_TEXT[doc.status] }}</span>
                <div v-if="doc.status === 'FAILED' && doc.error" class="muted" style="font-size: 12px; margin-top: 4px">
                  {{ doc.error }}
                </div>
              </td>
              <td>{{ doc.chunk_count }}</td>
              <td class="muted">{{ formatDate(doc.created_at) }}</td>
              <td>
                <t-popconfirm content="确定删除该文档及其向量？" @confirm="remove(doc)">
                  <t-button size="small" variant="text" theme="danger">删除</t-button>
                </t-popconfirm>
              </td>
            </tr>
            <tr v-if="!docs.length">
              <td colspan="5" class="muted" style="text-align: center; padding: 30px">
                还没有文档，上传第一个文件吧
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </template>
  </div>
</template>
