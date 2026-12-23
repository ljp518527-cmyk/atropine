<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type { EChartsOption } from 'echarts'
import EChartBox from '@/components/charts/EChartBox.vue'
import { apiGet, formatBytes, formatMetric } from '@/services/api'
import { useSystemStore } from '@/stores/systemStore'
import { useI18n } from '@/i18n'
import type { HardwareSnapshot, SensorReading } from '@/types/api'

const sys = useSystemStore()
const { t } = useI18n()

const activeTab = ref<'overview' | 'cpu' | 'gpu' | 'memory' | 'sensors' | 'history'>('overview')
const snap = ref<HardwareSnapshot | null>(null)
const historyRange = ref<'1m' | '5m' | '15m' | '1h'>('5m')
const boundTaskFilter = ref<string>('')
const historySeries = ref<any[]>([])
const taskRuns = ref<any[]>([])

const sensorSearch = ref('')
const sensorCat = ref('all')
const sensorStatus = ref('all')

let es: EventSource | null = null

async function fetchSnapshotAndHistory() {
  const [s, h, bm, pf] = await Promise.all([
    apiGet<HardwareSnapshot>('/hardware/snapshot'),
    apiGet<any>('/hardware/history', {
      range: historyRange.value,
      task_run_id: boundTaskFilter.value || undefined
    }),
    apiGet<any>('/benchmarks/runs'),
    apiGet<any>('/performance/runs')
  ])
  snap.value = s
  historySeries.value = h.series || []

  const allRuns: Array<{ id: string; label: string }> = []
  for (const r of pf.runs || []) {
    allRuns.push({ id: r.perf_run_id, label: `[Perf] ${r.model_name} (${r.perf_run_id})` })
  }
  for (const r of bm.runs || []) {
    allRuns.push({ id: r.run_id, label: `[Bench] ${r.model_name} (${r.run_id})` })
  }
  taskRuns.value = allRuns.slice(0, 25)
}

async function reloadHistoryOnly() {
  const h = await apiGet<any>('/hardware/history', {
    range: historyRange.value,
    task_run_id: boundTaskFilter.value || undefined
  })
  historySeries.value = h.series || []
}

function startSSE() {
  es?.close()
  if (sys.mode === 'demo') return
  es = new EventSource('/api/v1/stream/hardware')
  es.addEventListener('hardware_tick', (ev) => {
    try {
      snap.value = JSON.parse((ev as MessageEvent).data) as HardwareSnapshot
    } catch {
      // ignore
    }
  })
}

watch([historyRange, boundTaskFilter], () => reloadHistoryOnly())
watch(() => sys.mode, () => {
  fetchSnapshotAndHistory()
  startSSE()
})

onMounted(() => {
  fetchSnapshotAndHistory()
  startSSE()
})

onBeforeUnmount(() => es?.close())

function sensorVal(id: string): SensorReading | undefined {
  return snap.value?.sensors.find((s) => s.sensor_id === id)
}

function formatSensor(s: SensorReading | undefined, decimals = 2): string {
  if (!s || (s.status !== 'valid' && s.status !== 'simulated') || s.value === null) return 'N/A'
  return `${s.value.toFixed(decimals)} ${s.unit}`
}

const filteredSensors = computed(() => {
  const list = snap.value?.sensors || []
  return list.filter((s) => {
    if (sensorCat.value !== 'all' && s.category !== sensorCat.value) return false
    if (sensorStatus.value !== 'all' && s.status !== sensorStatus.value) return false
    if (sensorSearch.value) {
      const q = sensorSearch.value.toLowerCase()
      if (!s.sensor_id.toLowerCase().includes(q) && !s.sensor_name.toLowerCase().includes(q) && !s.sensor_source.toLowerCase().includes(q)) {
        return false
      }
    }
    return true
  })
})

function buildSeriesOption(sensorIds: string[], yUnit: string, colors: string[]): EChartsOption {
  const matched = historySeries.value.filter((s) => sensorIds.includes(s.sensor_id))
  const timeAxis = (matched[0]?.points || []).map((p: any) =>
    new Date(p.timestamp_ms).toLocaleTimeString('zh-CN', { hour12: false })
  )
  return {
    grid: { left: 48, right: 20, top: 30, bottom: 26 },
    tooltip: { trigger: 'axis' },
    legend: { top: 0 },
    xAxis: { type: 'category', data: timeAxis, boundaryGap: false },
    yAxis: { type: 'value', name: yUnit, splitLine: { lineStyle: { opacity: 0.15 } } },
    series: matched.map((s, idx) => ({
      name: `${s.sensor_name} (${s.unit})`,
      type: 'line',
      smooth: true,
      showSymbol: false,
      data: (s.points || []).map((p: any) => p.value),
      lineStyle: { width: 2, color: colors[idx % colors.length] },
      itemStyle: { color: colors[idx % colors.length] }
    }))
  }
}

const tempHistoryOption = computed(() =>
  buildSeriesOption(['soc_temperature_avg', 'soc_temperature_max', 'nand_ssd_temperature', 'battery_temperature'], '°C', ['#ef4444', '#f97316', '#eab308', '#10b981'])
)
const powerHistoryOption = computed(() =>
  buildSeriesOption(['system_total_power', 'gpu_package_power', 'cpu_package_power'], 'W', ['#f59e0b', '#3b82f6', '#8b5cf6'])
)
const freqHistoryOption = computed(() =>
  buildSeriesOption(['cpu_p_cluster_freq', 'cpu_e_cluster_freq', 'gpu_clock_freq'], 'MHz', ['#3b82f6', '#06b6d4', '#10b981'])
)
const utilHistoryOption = computed(() =>
  buildSeriesOption(['cpu_total_utilization', 'gpu_active_utilization', 'memory_utilization'], '%', ['#3b82f6', '#10b981', '#a855f7'])
)

const memBreakdownSegments = computed(() => {
  const m = snap.value?.memory_breakdown
  if (!m || !m.total_bytes) return []
  const tot = m.total_bytes
  const wired = m.wired_bytes || 0
  const comp = m.compressed_bytes || 0
  const appUsed = Math.max(0, m.used_bytes - wired - comp)
  const avail = Math.max(0, m.available_bytes)
  return [
    { label: t('hardware.segActive'), bytes: appUsed, pct: (appUsed / tot) * 100, color: '#3b82f6' },
    { label: t('hardware.segWired'), bytes: wired, pct: (wired / tot) * 100, color: '#f59e0b' },
    { label: t('hardware.segCompressed'), bytes: comp, pct: (comp / tot) * 100, color: '#a855f7' },
    { label: t('hardware.segAvailable'), bytes: avail, pct: (avail / tot) * 100, color: '#1e293b' }
  ]
})

function exportData(format: 'csv' | 'json') {
  const qs = new URLSearchParams({ format, range: historyRange.value })
  if (boundTaskFilter.value) qs.set('task_run_id', boundTaskFilter.value)
  window.open(`/api/v1/hardware/export?${qs.toString()}`, '_blank')
}
</script>

<template>
  <div>
    <div class="at-page-header">
      <div>
        <h1 class="at-page-title">{{ t('hardware.title') }}</h1>
        <p class="at-page-subtitle">
          {{ t('hardware.subtitle', { backend: snap?.collector_backend || '--' }) }}
        </p>
      </div>

      <div class="toolbar">
        <select v-model="historyRange" class="at-select">
          <option value="1m">{{ t('hardware.range1m') }}</option>
          <option value="5m">{{ t('hardware.range5m') }}</option>
          <option value="15m">{{ t('hardware.range15m') }}</option>
          <option value="1h">{{ t('hardware.range1h') }}</option>
        </select>

        <select v-model="boundTaskFilter" class="at-select">
          <option value="">{{ t('hardware.allTelemetry') }}</option>
          <option v-for="tk in taskRuns" :key="tk.id" :value="tk.id">{{ tk.label }}</option>
        </select>

        <button class="at-btn" @click="exportData('csv')">⬇ {{ t('common.exportCsv') }}</button>
        <button class="at-btn" @click="exportData('json')">⬇ {{ t('common.exportJson') }}</button>
      </div>
    </div>

    <div class="subtabs">
      <button v-for="tb in [
        { id: 'overview', label: t('hardware.tabOverview') },
        { id: 'cpu', label: t('hardware.tabCpu') },
        { id: 'gpu', label: t('hardware.tabGpu') },
        { id: 'memory', label: t('hardware.tabMemory') },
        { id: 'sensors', label: t('hardware.tabSensors', { n: snap?.sensors.length || 0 }) },
        { id: 'history', label: t('hardware.tabHistory') }
      ]" :key="tb.id" class="subtab-btn" :class="{ active: activeTab === tb.id }" @click="activeTab = tb.id as any">
        {{ tb.label }}
      </button>
    </div>

    <div v-if="activeTab === 'overview'">
      <div class="at-kpi-grid">
        <div class="at-kpi-card">
          <span class="at-kpi-label">{{ t('hardware.socTempCard') }}</span>
          <span class="at-kpi-value">{{ formatMetric(snap?.summary.soc_temp_c, '°C') }}</span>
          <span class="at-kpi-sub mono">{{ t('overview.hotspot') }}: {{ formatMetric(snap?.summary.cpu_temp_c, '°C') }}</span>
        </div>
        <div class="at-kpi-card">
          <span class="at-kpi-label">{{ t('hardware.sysPowerCard') }}</span>
          <span class="at-kpi-value">{{ formatMetric(snap?.summary.package_power_w, 'W', 2) }}</span>
          <span class="at-kpi-sub mono">DC: {{ formatMetric(snap?.summary.dc_in_voltage_v, 'V', 2) }} / {{ formatMetric(snap?.summary.dc_in_current_a, 'A', 3) }}</span>
        </div>
        <div class="at-kpi-card">
          <span class="at-kpi-label">{{ t('hardware.cpuClocksCard') }}</span>
          <span class="at-kpi-value">{{ formatMetric(snap?.summary.p_core_freq_mhz, 'MHz', 0) }}</span>
          <span class="at-kpi-sub mono">E: {{ formatMetric(snap?.summary.e_core_freq_mhz, 'MHz', 0) }}</span>
        </div>
        <div class="at-kpi-card">
          <span class="at-kpi-label">{{ t('hardware.gpuActiveCard') }}</span>
          <span class="at-kpi-value">{{ formatMetric(snap?.summary.gpu_utilization_pct, '%') }}</span>
          <span class="at-kpi-sub mono">{{ formatMetric(snap?.summary.gpu_freq_mhz, 'MHz', 0) }} · {{ formatMetric(snap?.summary.gpu_power_w, 'W', 2) }}</span>
        </div>
        <div class="at-kpi-card">
          <span class="at-kpi-label">{{ t('hardware.coolingFanCard') }}</span>
          <span class="at-kpi-value">{{ formatSensor(sensorVal('cooling_fan_0_rpm'), 0) }}</span>
          <span class="at-kpi-sub">{{ snap?.device.cooling_type === 'passive' ? t('hardware.passiveCooling') : t('hardware.activeFan') }}</span>
        </div>
      </div>

      <div class="chart-grid-2">
        <div class="at-panel">
          <div class="at-panel-header"><h3 class="at-panel-title">{{ t('hardware.tempChartTitle') }}</h3></div>
          <EChartBox :option="tempHistoryOption" height="230px" />
        </div>
        <div class="at-panel">
          <div class="at-panel-header"><h3 class="at-panel-title">{{ t('hardware.powerChartTitle') }}</h3></div>
          <EChartBox :option="powerHistoryOption" height="230px" />
        </div>
      </div>
    </div>

    <div v-else-if="activeTab === 'cpu'">
      <div class="at-kpi-grid">
        <div class="at-kpi-card">
          <span class="at-kpi-label">{{ t('hardware.cpuModel') }}</span>
          <span class="at-kpi-value">{{ snap?.device.cpu.model }}</span>
          <span class="at-kpi-sub">{{ t('hardware.cpuTopology', { p: snap?.device.cpu.p_cores, e: snap?.device.cpu.e_cores }) }}</span>
        </div>
        <div class="at-kpi-card">
          <span class="at-kpi-label">{{ t('hardware.totalUtil') }}</span>
          <span class="at-kpi-value">{{ formatMetric(snap?.summary.cpu_utilization_pct, '%') }}</span>
          <span class="at-kpi-sub">{{ t('hardware.thermalState') }}: {{ snap?.summary.thermal_pressure }}</span>
        </div>
        <div class="at-kpi-card">
          <span class="at-kpi-label">{{ t('hardware.pClusterCard') }}</span>
          <span class="at-kpi-value">{{ formatMetric(snap?.summary.p_core_freq_mhz, 'MHz', 0) }}</span>
          <span class="at-kpi-sub mono">DVFS: {{ formatSensor(sensorVal('cpu_p_cluster_voltage'), 3) }}</span>
        </div>
        <div class="at-kpi-card">
          <span class="at-kpi-label">{{ t('hardware.eClusterCard') }}</span>
          <span class="at-kpi-value">{{ formatMetric(snap?.summary.e_core_freq_mhz, 'MHz', 0) }}</span>
          <span class="at-kpi-sub mono">DVFS: {{ formatSensor(sensorVal('cpu_e_cluster_voltage'), 3) }}</span>
        </div>
        <div class="at-kpi-card">
          <span class="at-kpi-label">{{ t('hardware.cpuPkgPower') }}</span>
          <span class="at-kpi-value">{{ formatSensor(sensorVal('cpu_package_power'), 2) }}</span>
          <span class="at-kpi-sub mono">{{ sensorVal('cpu_package_power')?.status }}</span>
        </div>
      </div>

      <div class="at-panel" style="margin-bottom: 12px">
        <div class="at-panel-header"><h3 class="at-panel-title">{{ t('hardware.perCoreTitle', { n: snap?.per_core_cpu_pct.length || 0 }) }}</h3></div>
        <div class="cores-grid">
          <div v-for="(pct, idx) in snap?.per_core_cpu_pct || []" :key="idx" class="core-box">
            <div class="core-head">
              <span class="mono">{{ t('hardware.coreLabel', { i: idx }) }}</span>
              <span class="mono">{{ pct.toFixed(1) }}%</span>
            </div>
            <div class="bar-track">
              <div class="bar-fill" :style="{ width: `${Math.min(100, pct)}%` }"></div>
            </div>
          </div>
        </div>
      </div>

      <div class="at-panel">
        <div class="at-panel-header"><h3 class="at-panel-title">{{ t('hardware.freqChartTitle') }}</h3></div>
        <EChartBox :option="freqHistoryOption" height="250px" />
      </div>
    </div>

    <div v-else-if="activeTab === 'gpu'">
      <div class="at-kpi-grid">
        <div class="at-kpi-card">
          <span class="at-kpi-label">{{ t('hardware.gpuArch') }}</span>
          <span class="at-kpi-value">{{ snap?.device.gpu.model }}</span>
          <span class="at-kpi-sub">{{ snap?.device.gpu.cores || '--' }}C · {{ snap?.device.gpu.acceleration }}</span>
        </div>
        <div class="at-kpi-card">
          <span class="at-kpi-label">{{ t('hardware.gpuUtil') }}</span>
          <span class="at-kpi-value">{{ formatMetric(snap?.summary.gpu_utilization_pct, '%') }}</span>
        </div>
        <div class="at-kpi-card">
          <span class="at-kpi-label">{{ t('hardware.gpuClockVolt') }}</span>
          <span class="at-kpi-value">{{ formatMetric(snap?.summary.gpu_freq_mhz, 'MHz', 0) }}</span>
          <span class="at-kpi-sub mono">{{ formatSensor(sensorVal('gpu_core_voltage'), 3) }}</span>
        </div>
        <div class="at-kpi-card">
          <span class="at-kpi-label">{{ t('hardware.gpuPower') }}</span>
          <span class="at-kpi-value">{{ formatMetric(snap?.summary.gpu_power_w, 'W', 2) }}</span>
          <span class="at-kpi-sub mono">{{ formatMetric(snap?.summary.gpu_temp_c, '°C') }}</span>
        </div>
        <div class="at-kpi-card">
          <span class="at-kpi-label">{{ snap?.device.memory_architecture === 'unified' ? t('hardware.metalMaxWs') : t('hardware.dedicatedVram') }}</span>
          <span class="at-kpi-value">{{ formatBytes(snap?.device.gpu.metal_max_working_set_bytes ?? snap?.device.gpu.vram_bytes) }}</span>
          <span class="at-kpi-sub">{{ snap?.device.memory_architecture === 'unified' ? t('hardware.sharedUnified') : t('hardware.discreteGddr') }}</span>
        </div>
      </div>

      <div class="chart-grid-2">
        <div class="at-panel">
          <div class="at-panel-header"><h3 class="at-panel-title">{{ t('hardware.utilChartTitle') }}</h3></div>
          <EChartBox :option="utilHistoryOption" height="240px" />
        </div>
        <div class="at-panel">
          <div class="at-panel-header"><h3 class="at-panel-title">{{ t('hardware.powerChartTitle') }}</h3></div>
          <EChartBox :option="powerHistoryOption" height="240px" />
        </div>
      </div>
    </div>

    <div v-else-if="activeTab === 'memory'">
      <div class="at-panel" style="margin-bottom: 12px">
        <div class="at-panel-header">
          <h3 class="at-panel-title">
            {{ snap?.device.memory_architecture === 'unified' ? t('hardware.memBreakdownUnified') : t('hardware.memBreakdownDiscrete') }}
          </h3>
          <span class="at-badge neutral">{{ t('hardware.memNoFakeVram') }}</span>
        </div>

        <div class="mem-bar">
          <div
            v-for="seg in memBreakdownSegments"
            :key="seg.label"
            class="mem-seg"
            :style="{ width: `${seg.pct}%`, background: seg.color }"
            :title="`${seg.label}: ${formatBytes(seg.bytes)} (${seg.pct.toFixed(1)}%)`"
          ></div>
        </div>
        <div class="mem-legend">
          <div v-for="seg in memBreakdownSegments" :key="seg.label" class="mem-leg-item">
            <span class="dot" :style="{ background: seg.color }"></span>
            <span>{{ seg.label }}: <strong class="mono">{{ formatBytes(seg.bytes) }}</strong> ({{ seg.pct.toFixed(1) }}%)</span>
          </div>
        </div>
      </div>

      <div class="at-kpi-grid">
        <div class="at-kpi-card">
          <span class="at-kpi-label">{{ t('hardware.memTotal') }}</span>
          <span class="at-kpi-value">{{ formatBytes(snap?.memory_breakdown.total_bytes) }}</span>
        </div>
        <div class="at-kpi-card">
          <span class="at-kpi-label">{{ t('hardware.memUsed') }}</span>
          <span class="at-kpi-value">{{ formatBytes(snap?.memory_breakdown.used_bytes) }}</span>
        </div>
        <div class="at-kpi-card">
          <span class="at-kpi-label">{{ t('hardware.memAvail') }}</span>
          <span class="at-kpi-value">{{ formatBytes(snap?.memory_breakdown.available_bytes) }}</span>
        </div>
        <div class="at-kpi-card">
          <span class="at-kpi-label">{{ t('hardware.memComp') }}</span>
          <span class="at-kpi-value">{{ formatBytes(snap?.memory_breakdown.compressed_bytes) }}</span>
        </div>
        <div class="at-kpi-card">
          <span class="at-kpi-label">{{ t('hardware.swapUsage') }}</span>
          <span class="at-kpi-value">{{ formatBytes(snap?.memory_breakdown.swap_used_bytes) }}</span>
        </div>
        <div class="at-kpi-card">
          <span class="at-kpi-label">{{ t('hardware.ollamaFootprint') }}</span>
          <span class="at-kpi-value">{{ formatBytes(snap?.memory_breakdown.ollama_process_bytes) }}</span>
        </div>
      </div>
    </div>

    <div v-else-if="activeTab === 'sensors'" class="at-panel">
      <div class="at-panel-header">
        <h3 class="at-panel-title">{{ t('hardware.sensorsTitle', { n: filteredSensors.length }) }}</h3>
        <div class="toolbar">
          <input v-model="sensorSearch" class="at-input" :placeholder="t('hardware.searchSensorPlaceholder')" />
          <select v-model="sensorCat" class="at-select">
            <option value="all">{{ t('hardware.allCategories') }}</option>
            <option value="temperature">temperature</option>
            <option value="power">power</option>
            <option value="voltage">voltage</option>
            <option value="current">current</option>
            <option value="frequency">frequency</option>
            <option value="utilization">utilization</option>
            <option value="memory">memory</option>
            <option value="fan">fan</option>
            <option value="battery">battery</option>
            <option value="thermal">thermal</option>
          </select>
          <select v-model="sensorStatus" class="at-select">
            <option value="all">{{ t('hardware.allStatus') }}</option>
            <option value="valid">valid</option>
            <option value="unavailable">unavailable</option>
            <option value="permission_denied">permission_denied</option>
            <option value="simulated">simulated</option>
          </select>
        </div>
      </div>

      <table class="at-table">
        <thead>
          <tr>
            <th>{{ t('hardware.colSensorId') }}</th>
            <th>{{ t('hardware.colSensorName') }}</th>
            <th>{{ t('hardware.colCategory') }}</th>
            <th>{{ t('hardware.colValue') }}</th>
            <th>{{ t('hardware.colUnit') }}</th>
            <th>{{ t('hardware.colSource') }}</th>
            <th>{{ t('hardware.colStatus') }}</th>
            <th>{{ t('hardware.colNote') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="s in filteredSensors" :key="s.sensor_id">
            <td class="mono">{{ s.sensor_id }}</td>
            <td>{{ s.sensor_name }}</td>
            <td><span class="at-badge neutral">{{ s.category }}</span></td>
            <td class="mono"><strong>{{ s.value !== null ? s.value.toFixed(2) : 'N/A' }}</strong></td>
            <td class="mono">{{ s.unit }}</td>
            <td class="mono">{{ s.sensor_source }}</td>
            <td>
              <span
                class="at-badge"
                :class="s.status === 'valid' ? 'ok' : s.status === 'simulated' ? 'demo' : s.status === 'permission_denied' ? 'warn' : 'neutral'"
              >
                {{ s.status }}
              </span>
            </td>
            <td style="color: var(--text-muted); font-size: 11.5px">{{ s.note || '—' }}</td>
          </tr>
        </tbody>
      </table>
    </div>

    <div v-else-if="activeTab === 'history'">
      <div class="chart-grid-2" style="margin-bottom: 12px">
        <div class="at-panel">
          <div class="at-panel-header"><h3 class="at-panel-title">{{ t('hardware.tempChartTitle') }}</h3></div>
          <EChartBox :option="tempHistoryOption" height="220px" />
        </div>
        <div class="at-panel">
          <div class="at-panel-header"><h3 class="at-panel-title">{{ t('hardware.powerChartTitle') }}</h3></div>
          <EChartBox :option="powerHistoryOption" height="220px" />
        </div>
        <div class="at-panel">
          <div class="at-panel-header"><h3 class="at-panel-title">{{ t('hardware.freqChartTitle') }}</h3></div>
          <EChartBox :option="freqHistoryOption" height="220px" />
        </div>
        <div class="at-panel">
          <div class="at-panel-header"><h3 class="at-panel-title">{{ t('hardware.utilChartTitle') }}</h3></div>
          <EChartBox :option="utilHistoryOption" height="220px" />
        </div>
      </div>

      <div class="at-panel">
        <div class="at-panel-header"><h3 class="at-panel-title">{{ t('hardware.statsSummaryTitle') }}</h3></div>
        <table class="at-table">
          <thead>
            <tr>
              <th>{{ t('hardware.colSensorName') }}</th>
              <th>{{ t('hardware.colUnit') }}</th>
              <th>{{ t('hardware.colMin') }}</th>
              <th>{{ t('hardware.colAvg') }}</th>
              <th>{{ t('hardware.colMax') }}</th>
              <th>{{ t('hardware.colSamples') }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="s in historySeries" :key="s.sensor_id">
              <td>{{ s.sensor_name }} <span class="mono" style="color: var(--text-muted)">({{ s.sensor_id }})</span></td>
              <td class="mono">{{ s.unit }}</td>
              <td class="mono">{{ s.stats.min ?? 'N/A' }}</td>
              <td class="mono">{{ s.stats.avg ?? 'N/A' }}</td>
              <td class="mono"><strong>{{ s.stats.max ?? 'N/A' }}</strong></td>
              <td class="mono">{{ s.stats.sample_count }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>

<style scoped>
.toolbar { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.at-select, .at-input {
  background: var(--bg-panel-elevated);
  border: 1px solid var(--border-subtle);
  color: var(--text-primary);
  border-radius: 4px;
  padding: 5px 9px;
  font-size: 12px;
}
.at-input { min-width: 210px; }
.at-btn {
  background: var(--bg-panel-elevated);
  border: 1px solid var(--border-subtle);
  color: var(--text-primary);
  border-radius: 4px;
  padding: 5px 10px;
  font-size: 12px;
  cursor: pointer;
}
.at-btn:hover { border-color: var(--accent-primary); }
.subtabs {
  display: flex;
  gap: 6px;
  margin-bottom: 14px;
  border-bottom: 1px solid var(--border-subtle);
  padding-bottom: 8px;
  flex-wrap: wrap;
}
.subtab-btn {
  background: transparent;
  border: 1px solid transparent;
  color: var(--text-secondary);
  padding: 5px 12px;
  border-radius: 5px;
  font-size: 12.5px;
  font-weight: 500;
  cursor: pointer;
}
.subtab-btn.active {
  background: var(--accent-soft);
  color: var(--text-primary);
  border-color: rgba(59, 130, 246, 0.35);
}
.chart-grid-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
.cores-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(160px, 1fr)); gap: 10px; }
.core-box { background: var(--bg-panel-elevated); border: 1px solid var(--border-subtle); border-radius: 5px; padding: 8px 10px; }
.core-head { display: flex; justify-content: space-between; font-size: 11.5px; margin-bottom: 6px; }
.bar-track { height: 6px; background: var(--bg-canvas); border-radius: 3px; overflow: hidden; }
.bar-fill { height: 100%; background: var(--accent-primary); transition: width 0.25s ease; }
.mem-bar { height: 20px; border-radius: 5px; overflow: hidden; display: flex; background: var(--bg-canvas); border: 1px solid var(--border-subtle); margin-bottom: 10px; }
.mem-seg { height: 100%; }
.mem-legend { display: flex; flex-wrap: wrap; gap: 16px; font-size: 12px; }
.mem-leg-item { display: flex; align-items: center; gap: 6px; }
.dot { width: 10px; height: 10px; border-radius: 2px; }
@media (max-width: 1080px) { .chart-grid-2 { grid-template-columns: 1fr; } }
</style>
