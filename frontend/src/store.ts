import { reactive } from 'vue'
import { api, type Kb } from './api'

const STORAGE_KEY = 'wind_current_kb'

function readStoredKb(): number | null {
  const raw = localStorage.getItem(STORAGE_KEY)
  const parsed = Number(raw)
  return raw && !Number.isNaN(parsed) ? parsed : null
}

export const store = reactive({
  kbs: [] as Kb[],
  currentKbId: readStoredKb() as number | null,
  loading: false,
})

export function setCurrentKb(id: number | null): void {
  store.currentKbId = id
  if (id === null) localStorage.removeItem(STORAGE_KEY)
  else localStorage.setItem(STORAGE_KEY, String(id))
}

export function currentKb(): Kb | null {
  return store.kbs.find((kb) => kb.id === store.currentKbId) ?? null
}

export async function loadKbs(): Promise<void> {
  store.loading = true
  try {
    store.kbs = await api.listKbs()
    if (store.currentKbId !== null && !store.kbs.some((kb) => kb.id === store.currentKbId)) {
      setCurrentKb(null)
    }
    if (store.currentKbId === null && store.kbs.length > 0) {
      setCurrentKb(store.kbs[0].id)
    }
  } finally {
    store.loading = false
  }
}
