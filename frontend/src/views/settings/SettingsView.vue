<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { apiGet, apiPost, apiPut } from '@/services/api'
import { useSystemStore } from '@/stores/systemStore'
import { useI18n } from '@/i18n'

const sys = useSystemStore()
const { t, locale, setLocale } = useI18n()

const ollamaHost = ref('http://127.0.0.1:11434')
const sampleIntervalMs = ref(1000)
const retentionHours = ref(24)
const dataDir = ref('')
const dbPath = ref('')

const profileVersion = ref('1.0-custom')
const wKnowledge = ref(0.20)
const wReasoning = ref(0.20)
const wInstruction = ref(0.20)
const wCoding = ref(0.20)
const wChinese = ref(0.20)

const wTtft = ref(0.25)
const wTps = ref(0.35)
const wResource = ref(0.20)
const wThermal = ref(0.20)

const activeProfile = ref<any | null>(null)

async function loadSettings() {
  const [cfg, prof] = await Promise.all([
    apiGet<any>('/system/settings'),
    apiGet<any>('/scoring/profiles')
  ])
  ollamaHost.value = cfg.ollama?.host || 'http://127.0.0.1:11434'
  sampleIntervalMs.value = cfg.hardware_monitor?.sample_interval_ms || 1000
  retentionHours.value = cfg.hardware_monitor?.raw_retention_hours || 24
  dataDir.value = cfg.data_dir || ''
  dbPath.value = cfg.db_path || ''

  activeProfile.value = prof.active
  if (prof.active?.mqs?.domains) {
    const d = prof.active.mqs.domains
    wKnowledge.value = d.knowledge?.weight ?? 0.20
    wReasoning.value = d.reasoning?.weight ?? 0.20
    wInstruction.value = d.instruction?.weight ?? 0.20
    wCoding.value = d.coding?.weight ?? 0.20
    wChinese.value = d.chinese?.weight ?? 0.20
  }
  if (prof.active?.lps?.dimensions) {
    const l = prof.active.lps.dimensions
    wTtft.value = l.ttft_latency ?? 0.25
    wTps.value = l.generation_speed ?? 0.35
    wResource.value = l.resource_efficiency ?? 0.20
    wThermal.value = l.thermal_stability ?? 0.20
  }
}

onMounted(() => loadSettings())

async function saveRuntimeSettings() {
  try {
    await apiPut('/system/settings', {
      ollama: { host: ollamaHost.value },
      hardware_monitor: {
        sample_interval_ms: sampleIntervalMs.value,
        raw_retention_hours: retentionHours.value
      }
    })
    ElMessage.success(t('common.save'))
    await sys.fetchStatus()
  } catch (e: any) {
    ElMessage.error(e.message)
  }
}

async function createNewScoringProfile() {
  const mqsSum = wKnowledge.value + wReasoning.value + wInstruction.value + wCoding.value + wChinese.value
  const lpsSum = wTtft.value + wTps.value + wResource.value + wThermal.value
  if (Math.abs(mqsSum - 1.0) > 0.02 || Math.abs(lpsSum - 1.0) > 0.02) {
    ElMessage.warning(`MQS (${mqsSum.toFixed(2)}) & LPS (${lpsSum.toFixed(2)}) != 1.00`)
    return
  }

  try {
    const base = activeProfile.value
    await apiPost('/scoring/profiles', {
      version: profileVersion.value,
      name: `User Profile (${profileVersion.value})`,
      mqs: {
        domains: {
          knowledge: { ...base.mqs.domains.knowledge, weight: wKnowledge.value },
          reasoning: { ...base.mqs.domains.reasoning, weight: wReasoning.value },
          instruction: { ...base.mqs.domains.instruction, weight: wInstruction.value },
          coding: { ...base.mqs.domains.coding, weight: wCoding.value },
          chinese: { ...base.mqs.domains.chinese, weight: wChinese.value }
        }
      },
      lps: {
        ...base.lps,
        dimensions: {
          ttft_latency: wTtft.value,
          generation_speed: wTps.value,
          resource_efficiency: wResource.value,
          thermal_stability: wThermal.value
        }
      },
      scenarios: base.scenarios
    })
    ElMessage.success(`v${profileVersion.value}`)
    await loadSettings()
    await sys.fetchStatus()
  } catch (e: any) {
    ElMessage.error(e.message)
  }
}
</script>

<template>
  <div>
    <div class="at-page-header">
      <div>
        <h1 class="at-page-title">{{ t('settings.title') }}</h1>
        <p class="at-page-subtitle">{{ t('settings.subtitle') }}</p>
      </div>
    </div>

    <div class="set-grid">
      <!-- 0. Language & Theme -->
      <div class="at-panel">
        <h3 class="at-panel-title" style="margin-bottom: 12px">{{ t('settings.secLang') }}</h3>
        <div class="form-col">
          <div class="row-between">
            <span>{{ t('settings.langLabel') }}</span>
            <div class="seg-group">
              <button class="seg-btn" :class="{ active: locale === 'zh' }" @click="setLocale('zh')">简体中文</button>
              <button class="seg-btn" :class="{ active: locale === 'en' }" @click="setLocale('en')">English</button>
            </div>
          </div>
          <div class="row-between">
            <span>{{ t('settings.themeLabel') }}</span>
            <div class="seg-group">
              <button class="seg-btn" :class="{ active: sys.theme === 'dark' }" @click="sys.applyTheme('dark')">☾ {{ t('topbar.darkTheme') }}</button>
              <button class="seg-btn" :class="{ active: sys.theme === 'light' }" @click="sys.applyTheme('light')">☀ {{ t('topbar.lightTheme') }}</button>
            </div>
          </div>
        </div>
      </div>

      <!-- 3. Isolated Demo Mode -->
      <div class="at-panel">
        <div class="at-panel-header">
          <h3 class="at-panel-title">{{ t('settings.secDemo') }}</h3>
          <button class="sec-btn" @click="sys.setDemoMode(sys.mode !== 'demo')">
            {{ sys.mode === 'demo' ? t('settings.exitDemo') : t('settings.enterDemo') }}
          </button>
        </div>
        <p style="margin: 0; color: var(--text-secondary); font-size: 12px">{{ t('settings.demoDesc') }}</p>
      </div>

      <!-- 1. Telemetry & Inference -->
      <div class="at-panel">
        <h3 class="at-panel-title" style="margin-bottom: 12px">{{ t('settings.secTelemetry') }}</h3>
        <div class="form-col">
          <label>{{ t('settings.ollamaEndpoint') }}
            <input v-model="ollamaHost" class="at-input mono" />
          </label>
          <label>{{ t('settings.sampleInterval') }}
            <select v-model.number="sampleIntervalMs" class="at-select mono">
              <option :value="500">500 ms (2 Hz)</option>
              <option :value="1000">1000 ms (1 Hz)</option>
              <option :value="2000">2000 ms (0.5 Hz)</option>
            </select>
          </label>
          <label>{{ t('settings.retentionHours') }}
            <input type="number" min="1" max="720" v-model.number="retentionHours" class="at-input mono" />
          </label>
          <div class="info-strip mono">
            <div>Data Dir: {{ dataDir }}</div>
            <div>SQLite  : {{ dbPath }}</div>
          </div>
          <button class="primary-btn" @click="saveRuntimeSettings">{{ t('settings.saveSettings') }}</button>
        </div>
      </div>

      <!-- 2. Versioned Scoring Weights -->
      <div class="at-panel">
        <h3 class="at-panel-title" style="margin-bottom: 12px">
          {{ t('settings.secScoring', { ver: activeProfile?.version || '1.0.0' }) }}
        </h3>
        <div class="form-col">
          <label>{{ t('settings.newVerTag') }}
            <input v-model="profileVersion" class="at-input mono" />
          </label>

          <div class="w-title">{{ t('settings.mqsWeights') }}</div>
          <div class="w-grid">
            <label>{{ t('leaderboard.colKnow') }} <input type="number" step="0.05" v-model.number="wKnowledge" class="at-input mono" /></label>
            <label>{{ t('leaderboard.colReas') }} <input type="number" step="0.05" v-model.number="wReasoning" class="at-input mono" /></label>
            <label>{{ t('leaderboard.colInst') }} <input type="number" step="0.05" v-model.number="wInstruction" class="at-input mono" /></label>
            <label>{{ t('leaderboard.colCode') }} <input type="number" step="0.05" v-model.number="wCoding" class="at-input mono" /></label>
            <label>{{ t('leaderboard.colZho') }} <input type="number" step="0.05" v-model.number="wChinese" class="at-input mono" /></label>
          </div>

          <div class="w-title">{{ t('settings.lpsWeights') }}</div>
          <div class="w-grid">
            <label>TTFT <input type="number" step="0.05" v-model.number="wTtft" class="at-input mono" /></label>
            <label>TPS <input type="number" step="0.05" v-model.number="wTps" class="at-input mono" /></label>
            <label>Resource <input type="number" step="0.05" v-model.number="wResource" class="at-input mono" /></label>
            <label>Thermal <input type="number" step="0.05" v-model.number="wThermal" class="at-input mono" /></label>
          </div>

          <button class="primary-btn" @click="createNewScoringProfile">{{ t('settings.publishProfile') }}</button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.set-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }
.form-col { display: flex; flex-direction: column; gap: 10px; }
.form-col label, .w-grid label { display: flex; flex-direction: column; gap: 4px; font-size: 11.5px; color: var(--text-secondary); }
.row-between { display: flex; align-items: center; justify-content: space-between; font-size: 12.5px; }
.seg-group { display: inline-flex; background: var(--bg-panel-elevated); border: 1px solid var(--border-subtle); border-radius: 5px; overflow: hidden; }
.seg-btn { background: transparent; border: none; color: var(--text-secondary); padding: 5px 12px; font-size: 12px; cursor: pointer; }
.seg-btn.active { background: var(--accent-primary); color: #fff; font-weight: 600; }
.at-input, .at-select { background: var(--bg-panel-elevated); border: 1px solid var(--border-subtle); color: var(--text-primary); border-radius: 4px; padding: 6px 8px; font-size: 12px; }
.info-strip { background: var(--bg-panel-elevated); border: 1px solid var(--border-subtle); border-radius: 4px; padding: 8px 10px; font-size: 11px; color: var(--text-muted); }
.w-title { font-size: 12px; font-weight: 600; color: var(--text-primary); margin-top: 4px; }
.w-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(95px, 1fr)); gap: 8px; }
.primary-btn { background: var(--accent-primary); color: #fff; border: 1px solid var(--accent-primary); border-radius: 5px; padding: 8px 12px; font-size: 12px; cursor: pointer; }
.sec-btn { background: var(--bg-panel-elevated); color: var(--text-primary); border: 1px solid var(--border-subtle); border-radius: 5px; padding: 6px 12px; font-size: 12px; cursor: pointer; }
@media (max-width: 1024px) { .set-grid { grid-template-columns: 1fr; } }
</style>
