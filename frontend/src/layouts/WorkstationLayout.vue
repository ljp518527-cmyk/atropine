<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useSystemStore } from '@/stores/systemStore'
import { useI18n } from '@/i18n'
import { formatBytes } from '@/services/api'

const route = useRoute()
const router = useRouter()
const sys = useSystemStore()
const { t, locale, setLocale } = useI18n()
const collapsed = ref(false)
let pollTimer: number | null = null

const navItems = computed(() => [
  { path: '/overview', label: t('nav.overview'), short: 'OV', desc: t('nav.overviewDesc') },
  { path: '/hardware', label: t('nav.hardware'), short: 'HW', desc: t('nav.hardwareDesc') },
  { path: '/models', label: t('nav.models'), short: 'MD', desc: t('nav.modelsDesc') },
  { path: '/benchmark-lab', label: t('nav.benchmarkLab'), short: 'BM', desc: t('nav.benchmarkLabDesc') },
  { path: '/leaderboard', label: t('nav.leaderboard'), short: 'LB', desc: t('nav.leaderboardDesc') },
  { path: '/comparison', label: t('nav.comparison'), short: 'CP', desc: t('nav.comparisonDesc') },
  { path: '/reports', label: t('nav.reports'), short: 'RP', desc: t('nav.reportsDesc') },
  { path: '/settings', label: t('nav.settings'), short: 'ST', desc: t('nav.settingsDesc') }
])

const deviceSummary = computed(() => {
  const d = sys.status?.device
  if (!d) return t('topbar.detectingDevice')
  const mem = formatBytes(d.total_memory_bytes, 0)
  const memTag = d.memory_architecture === 'unified' ? `${mem} ${t('topbar.unified')}` : mem
  return `${d.display_name} · ${memTag}`
})

const platformSummary = computed(() => {
  const d = sys.status?.device
  if (!d) return '--'
  return `${d.platform} ${d.os_version} (${d.architecture})`
})

onMounted(async () => {
  sys.applyTheme(sys.theme)
  sys.setLocale(sys.locale)
  await sys.fetchStatus()
  sys.subscribeTasksStream()
  pollTimer = window.setInterval(() => {
    sys.fetchStatus()
  }, 8000)
})

onUnmounted(() => {
  if (pollTimer) window.clearInterval(pollTimer)
})
</script>

<template>
  <div class="ws-root">
    <!-- Mandatory Demo Mode Isolation Banner -->
    <div v-if="sys.mode === 'demo'" class="demo-banner">
      <span>
        <strong>{{ t('topbar.demoBannerTitle') }}</strong> — {{ t('topbar.demoBannerDesc') }}
      </span>
      <button class="demo-exit-btn" @click="sys.setDemoMode(false)">{{ t('topbar.exitDemo') }}</button>
    </div>

    <!-- Top Status Bar -->
    <header class="ws-topbar">
      <div class="topbar-left">
        <button class="collapse-btn" @click="collapsed = !collapsed">☰</button>
        <div class="brand" @click="router.push('/overview')">
          <span class="brand-dot"></span>
          <span class="brand-name">ATROPINE</span>
          <span class="brand-ver mono">1.0</span>
        </div>
        <span class="divider"></span>
        <span class="device-pill" :title="platformSummary">
          <strong>{{ deviceSummary }}</strong>
          <span class="muted">· {{ platformSummary }}</span>
        </span>
      </div>

      <div class="topbar-right">
        <div
          v-if="sys.activeTask"
          class="at-badge warn clickable"
          @click="router.push('/benchmark-lab')"
        >
          <span>▶ {{ sys.activeTask.model_name }}</span>
          <span class="mono">{{ sys.activeTask.completed_steps }}/{{ sys.activeTask.total_steps }}</span>
          <span v-if="sys.activeTask.current_tps" class="mono">({{ sys.activeTask.current_tps.toFixed(1) }} tok/s)</span>
        </div>

        <span class="at-badge" :class="sys.status?.ollama.connected ? 'ok' : 'danger'">
          ● Ollama:
          <template v-if="sys.status?.ollama.connected">
            {{ t('topbar.ollamaOnline') }} ({{ t('topbar.localCount', { n: sys.status.ollama.local_models }) }})
          </template>
          <template v-else>{{ t('topbar.ollamaOffline') }}</template>
        </span>

        <span class="at-badge" :class="sys.status?.device.gpu.acceleration !== 'CPU' ? 'ok' : 'neutral'">
          ⚡ {{ sys.status?.device.gpu.acceleration || t('topbar.probing') }}
        </span>

        <span class="at-badge" :class="sys.status?.collector.active ? 'ok' : 'warn'">
          ◉ {{ sys.status?.collector.native_binary_ready ? t('topbar.nativeCollector') : (sys.status?.collector.backend || '--') }}
        </span>

        <!-- Bilingual Language Switcher -->
        <div class="lang-switch" role="group" aria-label="Language">
          <button class="lang-opt" :class="{ active: locale === 'zh' }" @click="setLocale('zh')">中文</button>
          <button class="lang-opt" :class="{ active: locale === 'en' }" @click="setLocale('en')">EN</button>
        </div>

        <button class="theme-btn" @click="sys.toggleTheme">
          {{ sys.theme === 'dark' ? `☀ ${t('topbar.lightTheme')}` : `☾ ${t('topbar.darkTheme')}` }}
        </button>
      </div>
    </header>

    <div class="ws-body">
      <aside class="ws-sidebar" :class="{ collapsed }">
        <nav class="nav-list">
          <router-link
            v-for="item in navItems"
            :key="item.path"
            :to="item.path"
            class="nav-item"
            :class="{ active: route.path.startsWith(item.path) }"
          >
            <span class="nav-short mono">{{ item.short }}</span>
            <div v-if="!collapsed" class="nav-text">
              <span class="nav-label">{{ item.label }}</span>
              <span class="nav-desc">{{ item.desc }}</span>
            </div>
          </router-link>
        </nav>

        <div v-if="!collapsed" class="sidebar-footer">
          <div class="footer-row">
            <span class="muted">{{ t('topbar.scoringProfile') }}</span>
            <span class="mono">v{{ sys.status?.scoring_profile?.version || '1.0.0' }}</span>
          </div>
          <div class="footer-row">
            <span class="muted">{{ t('topbar.bindPolicy') }}</span>
            <span class="mono">127.0.0.1</span>
          </div>
        </div>
      </aside>

      <main class="ws-main">
        <div v-if="!sys.backendReachable" class="at-panel" style="margin-bottom: 14px; border-color: var(--status-danger)">
          <strong style="color: var(--status-danger)">{{ t('topbar.backendDisconnected') }}</strong>
          <span style="margin-left: 8px; color: var(--text-secondary)">
            {{ t('topbar.backendDisconnectedDesc') }}
          </span>
        </div>
        <router-view />
      </main>
    </div>
  </div>
</template>

<style scoped>
.ws-root {
  display: flex;
  flex-direction: column;
  height: 100vh;
  width: 100vw;
  overflow: hidden;
}
.demo-banner {
  background: var(--status-demo-bg);
  border-bottom: 1px solid var(--status-demo);
  color: var(--text-primary);
  padding: 6px 16px;
  font-size: 12px;
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.demo-exit-btn {
  background: var(--status-demo);
  color: #fff;
  border: none;
  border-radius: 4px;
  padding: 2px 10px;
  font-size: 11px;
  cursor: pointer;
}
.ws-topbar {
  height: 46px;
  min-height: 46px;
  background: var(--bg-sidebar);
  border-bottom: 1px solid var(--border-subtle);
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 14px;
  gap: 12px;
}
.topbar-left,
.topbar-right {
  display: flex;
  align-items: center;
  gap: 8px;
}
.topbar-right {
  flex-wrap: wrap;
}
.collapse-btn,
.theme-btn {
  background: var(--bg-panel-elevated);
  border: 1px solid var(--border-subtle);
  color: var(--text-primary);
  border-radius: 4px;
  padding: 4px 8px;
  font-size: 11.5px;
  cursor: pointer;
}
.lang-switch {
  display: inline-flex;
  background: var(--bg-panel-elevated);
  border: 1px solid var(--border-subtle);
  border-radius: 4px;
  overflow: hidden;
}
.lang-opt {
  background: transparent;
  border: none;
  color: var(--text-secondary);
  padding: 4px 8px;
  font-size: 11.5px;
  cursor: pointer;
}
.lang-opt.active {
  background: var(--accent-primary);
  color: #fff;
  font-weight: 600;
}
.brand {
  display: flex;
  align-items: center;
  gap: 6px;
  cursor: pointer;
  user-select: none;
}
.brand-dot {
  width: 8px;
  height: 8px;
  border-radius: 2px;
  background: var(--accent-primary);
}
.brand-name {
  font-weight: 700;
  letter-spacing: 0.08em;
  font-size: 13px;
}
.brand-ver {
  font-size: 11px;
  color: var(--accent-primary);
  background: var(--accent-soft);
  padding: 0 5px;
  border-radius: 3px;
}
.divider {
  width: 1px;
  height: 16px;
  background: var(--border-subtle);
  margin: 0 4px;
}
.device-pill {
  font-size: 12px;
  color: var(--text-primary);
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
.muted {
  color: var(--text-muted);
}
.clickable {
  cursor: pointer;
}
.ws-body {
  display: flex;
  flex: 1;
  min-height: 0;
}
.ws-sidebar {
  width: 216px;
  min-width: 216px;
  background: var(--bg-sidebar);
  border-right: 1px solid var(--border-subtle);
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  padding: 10px 8px;
  transition: width 0.16s ease, min-width 0.16s ease;
}
.ws-sidebar.collapsed {
  width: 60px;
  min-width: 60px;
}
.nav-list {
  display: flex;
  flex-direction: column;
  gap: 3px;
}
.nav-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 10px;
  border-radius: 5px;
  text-decoration: none;
  color: var(--text-secondary);
  border: 1px solid transparent;
}
.nav-item:hover {
  background: var(--bg-hover);
  color: var(--text-primary);
}
.nav-item.active {
  background: var(--accent-soft);
  color: var(--text-primary);
  border-color: rgba(59, 130, 246, 0.3);
}
.nav-short {
  width: 26px;
  height: 22px;
  border-radius: 4px;
  background: var(--bg-panel-elevated);
  border: 1px solid var(--border-subtle);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 10.5px;
  font-weight: 600;
  color: var(--accent-primary);
  flex-shrink: 0;
}
.nav-text {
  display: flex;
  flex-direction: column;
  min-width: 0;
}
.nav-label {
  font-size: 12.5px;
  font-weight: 500;
  line-height: 1.25;
}
.nav-desc {
  font-size: 10.5px;
  color: var(--text-muted);
  line-height: 1.2;
}
.sidebar-footer {
  border-top: 1px solid var(--border-subtle);
  padding: 10px 8px 4px;
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 11px;
}
.footer-row {
  display: flex;
  justify-content: space-between;
}
.ws-main {
  flex: 1;
  overflow-y: auto;
  padding: 16px 20px 28px;
}
@media (max-width: 960px) {
  .ws-sidebar {
    width: 60px;
    min-width: 60px;
  }
  .nav-text,
  .sidebar-footer,
  .device-pill .muted {
    display: none;
  }
}
</style>
