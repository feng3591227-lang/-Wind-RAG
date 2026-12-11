export interface Kb {
  id: number
  name: string
  description: string | null
  created_at: string
  doc_count: number
}

export interface Doc {
  id: number
  kb_id: number
  filename: string
  status: 'PENDING' | 'PROCESSING' | 'READY' | 'FAILED'
  error: string | null
  chunk_count: number
  created_at: string
}

export interface Session {
  id: number
  kb_id: number
  title: string
  created_at: string
}

export interface Citation {
  index: number
  doc_id: number
  filename: string
  seq: number
  score: number
  snippet: string
}

export interface Message {
  id: number
  session_id: number
  role: 'user' | 'assistant'
  content: string
  citations: Citation[] | null
  created_at: string
}

const BASE = '/api'

const TOKEN_KEY = 'wind_token'

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY)
}

export function setToken(token: string): void {
  localStorage.setItem(TOKEN_KEY, token)
}

export function clearToken(): void {
  localStorage.removeItem(TOKEN_KEY)
}

export interface User {
  id: number
  email: string
  display_name: string
  created_at: string
}

export interface AuthResponse {
  token: string
  user: User
}

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const headers = new Headers(options?.headers)
  if (!headers.has('Content-Type') && options?.body && !(options.body instanceof FormData)) {
    headers.set('Content-Type', 'application/json')
  }
  const token = getToken()
  if (token) headers.set('Authorization', `Bearer ${token}`)

  const res = await fetch(`${BASE}${path}`, { ...options, headers })
  if (res.status === 401) {
    clearToken()
    if (!window.location.pathname.startsWith('/login')) window.location.assign('/login')
  }
  if (!res.ok) {
    let detail = `请求失败 (${res.status})`
    try {
      const body = await res.json()
      if (body?.detail) detail = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail)
    } catch {
      /* ignore */
    }
    throw new Error(detail)
  }
  return res.json() as Promise<T>
}

export interface ChatHandlers {
  onSession?: (sessionId: number) => void
  onToken?: (token: string) => void
  onDone?: (citations: Citation[]) => void
  onError?: (message: string) => void
}

async function chat(
  kbId: number,
  question: string,
  sessionId: number | null,
  handlers: ChatHandlers,
): Promise<void> {
  const res = await fetch(`${BASE}/chat`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(getToken() ? { Authorization: `Bearer ${getToken()}` } : {}),
    },
    body: JSON.stringify({ kb_id: kbId, question, session_id: sessionId }),
  })
  if (!res.ok || !res.body) {
    throw new Error(`问答请求失败 (${res.status})`)
  }
  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  for (;;) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const parts = buffer.split('\n\n')
    buffer = parts.pop() ?? ''
    for (const part of parts) {
      const line = part.trim()
      if (!line.startsWith('data:')) continue
      const data = line.slice(5).trim()
      if (!data) continue
      try {
        const event = JSON.parse(data)
        if (event.type === 'session') handlers.onSession?.(event.session_id)
        else if (event.type === 'token') handlers.onToken?.(event.content)
        else if (event.type === 'done') handlers.onDone?.(event.citations ?? [])
        else if (event.type === 'error') handlers.onError?.(event.message)
      } catch {
        /* 忽略无法解析的行 */
      }
    }
  }
}

export const api = {
  register: (email: string, password: string, displayName: string) =>
    request<AuthResponse>('/auth/register', {
      method: 'POST',
      body: JSON.stringify({ email, password, display_name: displayName }),
    }),
  login: (email: string, password: string) =>
    request<AuthResponse>('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    }),
  logout: () => request<{ ok: boolean }>('/auth/logout', { method: 'POST' }),
  getProfile: () => request<User>('/auth/profile'),
  updateProfile: (payload: { display_name?: string; password?: string }) =>
    request<User>('/auth/profile', { method: 'PUT', body: JSON.stringify(payload) }),
  listKbs: () => request<Kb[]>('/kb'),
  createKb: (name: string, description: string | null) =>
    request<Kb>('/kb', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name, description }),
    }),
  deleteKb: (id: number) => request<{ ok: boolean }>(`/kb/${id}`, { method: 'DELETE' }),
  listDocs: (kbId: number) => request<Doc[]>(`/kb/${kbId}/documents`),
  uploadDoc: (kbId: number, file: File) => {
    const form = new FormData()
    form.append('file', file)
    return request<Doc>(`/kb/${kbId}/documents`, { method: 'POST', body: form })
  },
  deleteDoc: (id: number) => request<{ ok: boolean }>(`/documents/${id}`, { method: 'DELETE' }),
  listSessions: (kbId: number) => request<Session[]>(`/chat/sessions?kb_id=${kbId}`),
  listMessages: (sessionId: number) => request<Message[]>(`/chat/sessions/${sessionId}/messages`),
  deleteSession: (id: number) =>
    request<{ ok: boolean }>(`/chat/sessions/${id}`, { method: 'DELETE' }),
  chat,
}
