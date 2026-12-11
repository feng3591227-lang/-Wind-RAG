import { defineStore } from 'pinia'
import { ref } from 'vue'
import { api, clearToken, getToken, setToken, type User } from '../api'

export const useAuthStore = defineStore('auth', () => {
  const user = ref<User | null>(null)
  const token = ref<string | null>(getToken())

  async function login(email: string, password: string) {
    const res = await api.login(email, password)
    setToken(res.token)
    token.value = res.token
    user.value = res.user
  }

  async function register(email: string, password: string, displayName: string) {
    const res = await api.register(email, password, displayName)
    setToken(res.token)
    token.value = res.token
    user.value = res.user
  }

  async function fetchProfile() {
    if (!token.value) return
    try {
      user.value = await api.getProfile()
    } catch {
      clearToken()
      token.value = null
      user.value = null
    }
  }

  async function updateProfile(payload: { display_name?: string; password?: string }) {
    user.value = await api.updateProfile(payload)
  }

  async function logout() {
    try {
      await api.logout()
    } catch {
      /* ignore */
    }
    clearToken()
    token.value = null
    user.value = null
  }

  return { user, token, login, register, fetchProfile, updateProfile, logout }
})
