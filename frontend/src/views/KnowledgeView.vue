<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { AddIcon } from 'tdesign-icons-vue-next'
import { MessagePlugin } from 'tdesign-vue-next'
import { api, type Kb } from '../api'
import { loadKbs, setCurrentKb, store } from '../store'

const router = useRouter()
const dialogVisible = ref(false)
const saving = ref(false)
const form = reactive({ name: '', description: '' })

onMounted(async () => {
  try {
    await loadKbs()
  } catch (err) {
    MessagePlugin.error((err as Error).message)
  }
})

function openCreate() {
  form.name = ''
  form.description = ''
  dialogVisible.value = true
}

async function create() {
  if (!form.name.trim()) {
    MessagePlugin.warning('请填写知识库名称')
    return
  }
  saving.value = true
  try {
    const kb = await api.createKb(form.name.trim(), form.description.trim() || null)
    dialogVisible.value = false
    await loadKbs()
    setCurrentKb(kb.id)
    MessagePlugin.success('知识库已创建')
  } catch (err) {
    MessagePlugin.error((err as Error).message)
  } finally {
    saving.value = false
  }
}

function open(kb: Kb) {
  setCurrentKb(kb.id)
  router.push('/documents')
}

async function remove(kb: Kb) {
  try {
    await api.deleteKb(kb.id)
    if (store.currentKbId === kb.id) setCurrentKb(null)
    await loadKbs()
    MessagePlugin.success('已删除')
  } catch (err) {
    MessagePlugin.error((err as Error).message)
  }
}
</script>

<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h2 class="page-title">知识库</h2>
        <p class="page-sub">每个知识库独立管理文档与检索，点击卡片进入文档管理</p>
      </div>
      <t-button theme="primary" @click="openCreate">
        <template #icon><AddIcon /></template>
        新建知识库
      </t-button>
    </div>

    <div v-if="store.kbs.length" class="kb-grid">
      <div
        v-for="kb in store.kbs"
        :key="kb.id"
        class="kb-card"
        :class="{ active: kb.id === store.currentKbId }"
        @click="open(kb)"
      >
        <div class="kb-name">{{ kb.name }}</div>
        <div class="kb-desc">{{ kb.description || '暂无描述' }}</div>
        <div class="kb-foot">
          <span class="pill">{{ kb.doc_count }} 个文档</span>
          <t-popconfirm content="删除后文档与对话记录将一并清除，确定？" @confirm="remove(kb)">
            <t-button size="small" variant="text" theme="danger" @click.stop>删除</t-button>
          </t-popconfirm>
        </div>
      </div>
    </div>
    <div v-else class="empty-hint">还没有知识库，点击右上角「新建知识库」开始</div>

    <t-dialog
      v-model:visible="dialogVisible"
      header="新建知识库"
      :confirm-btn="{ content: '创建', loading: saving }"
      @confirm="create"
    >
      <t-form label-align="top">
        <t-form-item label="名称">
          <t-input v-model="form.name" placeholder="例如：产品使用手册" />
        </t-form-item>
        <t-form-item label="描述">
          <t-textarea
            v-model="form.description"
            :autosize="{ minRows: 2, maxRows: 4 }"
            placeholder="可选，简单描述知识库内容"
          />
        </t-form-item>
      </t-form>
    </t-dialog>
  </div>
</template>
