import { defineStore } from 'pinia'
import { ref } from 'vue'
import { apiGet, apiPost } from '@/services/api'
import type { ActiveTaskSummary, AppMode, SystemStatusPayload } from '@/types/api'

export const useSystemStore = defineStore('system', () => {
  const status = ref<SystemStatusPayload | null>(null)
  const loading = ref(false)
  const backendReachable = ref(true)
  const theme = ref<'dark' | 'light'>((localStorage.getItem('atropine_theme') as 'dark' | 'light') || 'dark')
  const locale = ref<'zh' | 'en'>((localStorage.getItem('atropine_locale') as 'zh' | 'en') || 'zh')
  const mode = ref<AppMode>('live')
  const activeTask = ref<ActiveTaskSummary | null>(null)
  let taskEventSource: EventSource | null = null

  function setLocale(next: 'zh' | 'en') {
    locale.value = next
    localStorage.setItem('atropine_locale', next)
    document.documentElement.lang = next === 'zh' ? 'zh-CN' : 'en-US'
  }

  function toggleLocale() {
    setLocale(locale.value === 'zh' ? 'en' : 'zh')
  }

  function applyTheme(next: 'dark' | 'light') {
    theme.value = next
    localStorage.setItem('atropine_theme', next)
    const html = document.documentElement
    html.classList.remove('dark', 'light')
    html.classList.add(next)
  }

  function toggleTheme() {
    applyTheme(theme.value === 'dark' ? 'light' : 'dark')
  }

  async function fetchStatus() {
    loading.value = true
    try {
      const res = await apiGet<SystemStatusPayload>('/system/status')
      status.value = res
      mode.value = res.mode
      activeTask.value = res.active_task
      backendReachable.value = true
    } catch {
      backendReachable.value = false
    } finally {
      loading.value = false
    }
  }

  async function setDemoMode(enabled: boolean) {
    const res = await apiPost<{ demo_mode: boolean }>('/system/demo-mode', { enabled })
    mode.value = res.demo_mode ? 'demo' : 'live'
    await fetchStatus()
  }

  function subscribeTasksStream() {
    if (taskEventSource) return
    try {
      taskEventSource = new EventSource('/api/v1/stream/tasks')
      taskEventSource.addEventListener('task_update', (ev) => {
        try {
          const data = JSON.parse((ev as MessageEvent).data) as ActiveTaskSummary
          if (['running', 'paused', 'queued'].includes(data.status)) {
            activeTask.value = data
          } else if (activeTask.value?.task_id === data.task_id) {
            activeTask.value = null
            fetchStatus()
          }
        } catch {
          // ignore malformed chunk
        }
      })
      taskEventSource.onerror = () => {
        taskEventSource?.close()
        taskEventSource = null
      }
    } catch {
      // SSE optional until benchmarks endpoint registers
    }
  }

  return {
    status,
    loading,
    backendReachable,
    theme,
    locale,
    mode,
    activeTask,
    applyTheme,
    toggleTheme,
    setLocale,
    toggleLocale,
    fetchStatus,
    setDemoMode,
    subscribeTasksStream
  }
})
