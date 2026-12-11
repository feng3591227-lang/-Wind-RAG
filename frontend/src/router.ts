import { createRouter, createWebHistory } from 'vue-router'
import { getToken } from './api'
import KnowledgeView from './views/KnowledgeView.vue'
import DocumentsView from './views/DocumentsView.vue'
import ChatView from './views/ChatView.vue'
import LoginView from './views/LoginView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/login', name: 'login', component: LoginView, meta: { public: true } },
    { path: '/', redirect: '/knowledge' },
    { path: '/knowledge', name: 'knowledge', component: KnowledgeView },
    { path: '/documents', name: 'documents', component: DocumentsView },
    { path: '/chat', name: 'chat', component: ChatView },
  ],
})

router.beforeEach((to) => {
  const authed = !!getToken()
  if (!to.meta.public && !authed) return { name: 'login' }
  if (to.name === 'login' && authed) return { path: '/' }
  return true
})

export default router
