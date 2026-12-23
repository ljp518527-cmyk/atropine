<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import type { EChartsOption } from 'echarts'
import EChartBox from '@/components/charts/EChartBox.vue'
import { apiGet, formatBytes, formatMetric } from '@/services/api'
import { useSystemStore } from '@/stores/systemStore'
import { useI18n } from '@/i18n'
import type { HardwareSnapshot } from '@/types/api'

const router = useRouter()
const sys = useSystemStore()
const { t } = useI18n()

const latestHw = ref<HardwareSnapshot | null>(null)
const tickBuffer = ref<Array<{ time: string; cpu: number | null; gpu: number | null; temp: number | null; power: number | null }>>([])
const leaderboard = ref<any[]>([])
const recentRuns = ref<any[]>([])
const loading = ref(false)
let es: EventSource | null = null

function pushTick(snap: HardwareSnapshot) {
  latestHw.value = snap
  const tm = new Date(snap.timestamp_ms).toLocaleTimeString('zh-CN', { hour12: false })
  tickBuffer.value.push({
    time: tm,
    cpu: snap.summary.cpu_utilization_pct,
    gpu: snap.summary.gpu_utilization_pct,
    temp: snap.summary.soc_temp_c ?? snap.summary.cpu_temp_c,
    power: snap.summary.package_power_w ?? snap.summary.gpu_power_w
  })
  if (tickBuffer.value.length > 90) {
    tickBuffer.value.shift()
  }
}

async function loadOverviewData() {
  loading.value = true
  try {
    await sys.fetchStatus()
    const [snap, hist, lb, bm] = await Promise.all([
      apiGet<HardwareSnapshot>('/hardware/snapshot'),
      apiGet<any>('/hardware/history', { range: '5m', sensor_ids: 'cpu_total_utilization,gpu_active_utilization,soc_temperature_avg,system_total_power' }),
      apiGet<any>('/leaderboard', { scenario: 'balanced' }),
      apiGet<any>('/benchmarks/runs')
    ])

    const seriesMap: Record<string, Record<number, number | null>> = {}
    const tsSet = new Set<number>()
    for (const s of hist.series || []) {
      seriesMap[s.sensor_id] = {}
      for (const p of s.points || []) {
        seriesMap[s.sensor_id][p.timestamp_ms] = p.value
        tsSet.add(p.timestamp_ms)
      }
    }
    const sortedTs = Array.from(tsSet).sort((a, b) => a - b).slice(-60)
    if (sortedTs.length > 1) {
      tickBuffer.value = sortedTs.map((ts) => ({
        time: new Date(ts).toLocaleTimeString('zh-CN', { hour12: false }),
        cpu: seriesMap['cpu_total_utilization']?.[ts] ?? null,
        gpu: seriesMap['gpu_active_utilization']?.[ts] ?? null,
        temp: seriesMap['soc_temperature_avg']?.[ts] ?? null,
        power: seriesMap['system_total_power']?.[ts] ?? null
      }))
    }
    pushTick(snap)
    leaderboard.value = lb.entries || []
    recentRuns.value = (bm.runs || []).slice(0, 6)
  } finally {
    loading.value = false
  }
}

function connectHardwareSSE() {
  if (es) es.close()
  if (sys.mode === 'demo') return
  es = new EventSource('/api/v1/stream/hardware')
  es.addEventListener('hardware_tick', (ev) => {
    try {
      pushTick(JSON.parse((ev as MessageEvent).data) as HardwareSnapshot)
    } catch {
      // ignore
    }
  })
}

watch(() => sys.mode, () => {
  loadOverviewData()
  connectHardwareSSE()
})

onMounted(() => {
  loadOverviewData()
  connectHardwareSSE()
})

onBeforeUnmount(() => {
  es?.close()
})

const utilChartOption = computed<EChartsOption>(() => ({
  grid: { left: 42, right: 18, top: 28, bottom: 24 },
  tooltip: { trigger: 'axis' },
  legend: { top: 0, data: [t('overview.chartCpu'), t('overview.chartGpu')] },
  xAxis: { type: 'category', data: tickBuffer.value.map((d) => d.time), boundaryGap: false },
  yAxis: { type: 'value', min: 0, max: 100, name: '%', splitLine: { lineStyle: { opacity: 0.15 } } },
  series: [
    {
      name: t('overview.chartCpu'),
      type: 'line',
      smooth: true,
      showSymbol: false,
      data: tickBuffer.value.map((d) => d.cpu),
      lineStyle: { width: 2, color: '#3b82f6' },
      itemStyle: { color: '#3b82f6' },
      areaStyle: { color: 'rgba(59,130,246,0.12)' }
    },
    {
      name: t('overview.chartGpu'),
      type: 'line',
      smooth: true,
      showSymbol: false,
      data: tickBuffer.value.map((d) => d.gpu),
      lineStyle: { width: 2, color: '#10b981' },
      itemStyle: { color: '#10b981' },
      areaStyle: { color: 'rgba(16,185,129,0.10)' }
    }
  ]
}))

const powerTempChartOption = computed<EChartsOption>(() => ({
  grid: { left: 48, right: 50, top: 28, bottom: 24 },
  tooltip: { trigger: 'axis' },
  legend: { top: 0, data: [t('overview.chartPower'), t('overview.chartTemp')] },
  xAxis: { type: 'category', data: tickBuffer.value.map((d) => d.time), boundaryGap: false },
  yAxis: [
    { type: 'value', name: t('overview.axisPower'), position: 'left', splitLine: { lineStyle: { opacity: 0.15 } } },
    { type: 'value', name: t('overview.axisTemp'), position: 'right', splitLine: { show: false } }
  ],
  series: [
    {
      name: t('overview.chartPower'),
      type: 'line',
      yAxisIndex: 0,
      smooth: true,
      showSymbol: false,
      data: tickBuffer.value.map((d) => d.power),
      lineStyle: { width: 2, color: '#f59e0b' },
      itemStyle: { color: '#f59e0b' }
    },
    {
      name: t('overview.chartTemp'),
      type: 'line',
      yAxisIndex: 1,
      smooth: true,
      showSymbol: false,
      data: tickBuffer.value.map((d) => d.temp),
      lineStyle: { width: 2, color: '#ef4444' },
      itemStyle: { color: '#ef4444' }
    }
  ]
}))

const quadrantOption = computed<EChartsOption>(() => {
  const pts = leaderboard.value
    .filter((e) => e.lps_score !== null && e.mqs_score !== null)
    .map((e) => ({
      name: e.model_name,
      value: [e.lps_score, e.mqs_score, e.suitability_score || 0, e.tps || 0]
    }))

  return {
    grid: { left: 48, right: 24, top: 28, bottom: 36 },
    tooltip: {
      trigger: 'item',
      formatter: (p: any) => {
        const [lps, mqs, suit, tps] = p.data.value
        return `<strong>${p.data.name}</strong><br/>MQS: ${mqs}<br/>LPS: ${lps}<br/>Suitability: ${suit}<br/>TPS: ${tps} tok/s`
      }
    },
    xAxis: { type: 'value', name: t('overview.axisLps'), nameLocation: 'middle', nameGap: 24, min: 0, max: 100, splitLine: { lineStyle: { opacity: 0.15 } } },
    yAxis: { type: 'value', name: t('overview.axisMqs'), min: 0, max: 100, splitLine: { lineStyle: { opacity: 0.15 } } },
    series: [
      {
        type: 'scatter',
        symbolSize: 16,
        data: pts,
        itemStyle: { color: '#3b82f6' },
        label: { show: true, position: 'top', formatter: (p: any) => p.data.name, fontSize: 11, color: '#94a3b8' }
      }
    ]
  }
})

const systemAlerts = computed(() => {
  const list: Array<{ level: 'ok' | 'warn' | 'danger' | 'neutral'; text: string }> = []
  const dev = sys.status?.device
  if (dev?.cooling_type === 'passive') {
    list.push({ level: 'neutral', text: t('overview.alertPassive', { id: dev.model_identifier || '' }) })
  }
  if (!sys.status?.ollama.connected) {
    list.push({ level: 'danger', text: t('overview.alertOllamaOff') })
  } else {
    list.push({
      level: 'ok',
      text: t('overview.alertOllamaOn', { ver: sys.status.ollama.version || 'active', n: sys.status.ollama.local_models })
    })
  }
  const memPct = latestHw.value?.summary.memory_used_pct ?? 0
  if (memPct > 85) {
    list.push({ level: 'warn', text: t('overview.alertMemHigh', { pct: memPct.toFixed(1) }) })
  }
  const th = latestHw.value?.summary.thermal_pressure || 'nominal'
  if (th !== 'nominal') {
    list.push({ level: 'warn', text: t('overview.alertThermalWarn', { state: th.toUpperCase() }) })
  } else {
    list.push({ level: 'ok', text: t('overview.alertThermalOk') })
  }
  return list
})
</script>

<template>
  <div>
    <div class="at-page-header">
      <div>
        <h1 class="at-page-title">{{ t('overview.title') }}</h1>
        <p class="at-page-subtitle" v-if="sys.status">
          {{
            t('overview.subtitle', {
              device: sys.status.device.display_name,
              platform: `${sys.status.device.platform} ${sys.status.device.os_version} (${sys.status.device.architecture})`,
              accel: sys.status.device.gpu.acceleration,
              thermal: (latestHw?.summary.thermal_pressure || 'nominal').toUpperCase()
            })
          }}
        </p>
      </div>
      <div style="display: flex; gap: 8px">
        <button class="act-btn" @click="router.push('/benchmark-lab')">▶ {{ t('overview.newBenchmark') }}</button>
        <button class="act-btn secondary" @click="loadOverviewData">↻ {{ t('common.refresh') }}</button>
      </div>
    </div>

    <div class="at-kpi-grid">
      <div class="at-kpi-card">
        <span class="at-kpi-label">{{ t('overview.cpuLoad') }}</span>
        <span class="at-kpi-value">{{ formatMetric(latestHw?.summary.cpu_utilization_pct, '%') }}</span>
        <span class="at-kpi-sub mono">
          P: {{ formatMetric(latestHw?.summary.p_core_freq_mhz, 'MHz', 0) }} · E: {{ formatMetric(latestHw?.summary.e_core_freq_mhz, 'MHz', 0) }}
        </span>
      </div>

      <div class="at-kpi-card">
        <span class="at-kpi-label">{{ t('overview.gpuActive') }}</span>
        <span class="at-kpi-value">{{ formatMetric(latestHw?.summary.gpu_utilization_pct, '%') }}</span>
        <span class="at-kpi-sub mono">
          {{ formatMetric(latestHw?.summary.gpu_freq_mhz, 'MHz', 0) }} · {{ sys.status?.device.gpu.cores || '--' }}C
        </span>
      </div>

      <div class="at-kpi-card">
        <span class="at-kpi-label">{{ sys.status?.device.memory_architecture === 'unified' ? t('overview.unifiedMem') : t('overview.systemMem') }}</span>
        <span class="at-kpi-value">{{ formatBytes(latestHw?.memory_breakdown.used_bytes) }}</span>
        <span class="at-kpi-sub mono">
          / {{ formatBytes(latestHw?.memory_breakdown.total_bytes) }}
        </span>
      </div>

      <div class="at-kpi-card">
        <span class="at-kpi-label">{{ t('overview.socTemp') }}</span>
        <span class="at-kpi-value">{{ formatMetric(latestHw?.summary.soc_temp_c, '°C') }}</span>
        <span class="at-kpi-sub mono">
          {{ t('overview.hotspot') }}: {{ formatMetric(latestHw?.summary.cpu_temp_c, '°C') }}
        </span>
      </div>

      <div class="at-kpi-card">
        <span class="at-kpi-label">{{ t('overview.systemPower') }}</span>
        <span class="at-kpi-value">{{ formatMetric(latestHw?.summary.package_power_w, 'W', 2) }}</span>
        <span class="at-kpi-sub mono">
          GPU: {{ formatMetric(latestHw?.summary.gpu_power_w, 'W', 2) }} · DC: {{ formatMetric(latestHw?.summary.dc_in_voltage_v, 'V', 1) }}
        </span>
      </div>

      <div class="at-kpi-card clickable" @click="router.push('/models')">
        <span class="at-kpi-label">{{ t('overview.localModels') }}</span>
        <span class="at-kpi-value">{{ sys.status?.ollama.local_models ?? 0 }}</span>
        <span class="at-kpi-sub">
          {{ sys.status?.ollama.connected ? t('overview.ollamaConnected') : t('overview.ollamaOffline') }}
        </span>
      </div>

      <div class="at-kpi-card clickable" @click="router.push('/reports')">
        <span class="at-kpi-label">{{ t('overview.completedRuns') }}</span>
        <span class="at-kpi-value">
          {{ (sys.status?.counts.completed_benchmarks ?? 0) + (sys.status?.counts.completed_performance_runs ?? 0) }}
        </span>
        <span class="at-kpi-sub">
          {{ t('overview.runsBreakdown', { bm: sys.status?.counts.completed_benchmarks ?? 0, pf: sys.status?.counts.completed_performance_runs ?? 0 }) }}
        </span>
      </div>
    </div>

    <div class="mid-grid">
      <div class="at-panel">
        <div class="at-panel-header">
          <h3 class="at-panel-title">{{ t('overview.realtimeTelemetry') }}</h3>
          <span class="at-badge ok mono">{{ t('overview.sseLive') }}</span>
        </div>
        <EChartBox :option="utilChartOption" height="165px" />
        <EChartBox :option="powerTempChartOption" height="175px" />
      </div>

      <div class="at-panel">
        <div class="at-panel-header">
          <h3 class="at-panel-title">{{ t('overview.quadrantTitle') }}</h3>
          <button class="link-btn" @click="router.push('/leaderboard')">{{ t('overview.fullLeaderboard') }}</button>
        </div>
        <div v-if="leaderboard.length === 0" class="empty-box">{{ t('overview.quadrantEmpty') }}</div>
        <EChartBox v-else :option="quadrantOption" height="340px" />
      </div>
    </div>

    <div class="bot-grid">
      <div class="at-panel">
        <div class="at-panel-header">
          <h3 class="at-panel-title">{{ t('overview.recentTasks') }}</h3>
          <button class="link-btn" @click="router.push('/benchmark-lab')">{{ t('overview.openLab') }}</button>
        </div>
        <div v-if="recentRuns.length === 0" class="empty-box">{{ t('overview.recentEmpty') }}</div>
        <table v-else class="at-table">
          <thead>
            <tr>
              <th>{{ t('common.model') }}</th>
              <th>{{ t('common.mode') }}</th>
              <th>{{ t('common.status') }}</th>
              <th>{{ t('overview.colDatasets') }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in recentRuns" :key="r.run_id">
              <td class="mono">{{ r.model_name }}</td>
              <td><span class="at-badge neutral">{{ r.mode.toUpperCase() }}</span></td>
              <td>
                <span class="at-badge" :class="r.status === 'completed' ? 'ok' : r.status === 'failed' ? 'danger' : 'warn'">
                  {{ r.status }}
                </span>
              </td>
              <td class="mono">{{ (r.results || []).map((x: any) => `${x.dataset_id}:${x.normalized_score}`).join(', ') || '--' }}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <div class="at-panel">
        <div class="at-panel-header">
          <h3 class="at-panel-title">{{ t('overview.recommendedTitle') }}</h3>
          <button class="link-btn" @click="router.push('/comparison')">{{ t('overview.compareLink') }}</button>
        </div>
        <div v-if="leaderboard.length === 0" class="empty-box">{{ t('overview.recEmpty') }}</div>
        <div v-else class="rec-list">
          <div v-for="item in leaderboard.slice(0, 4)" :key="item.model_id" class="rec-row">
            <div>
              <div class="rec-title">
                <span class="rank-num mono">#{{ item.rank }}</span>
                <strong>{{ item.model_name }}</strong>
                <span v-if="item.mqs_is_partial" class="at-badge warn">Partial / {{ item.eval_mode }}</span>
              </div>
              <div class="rec-sub mono">
                MQS {{ item.mqs_score ?? 'N/A' }} · LPS {{ item.lps_score ?? 'N/A' }} · {{ formatMetric(item.tps, 'tok/s') }}
              </div>
            </div>
            <div class="rec-score mono">{{ item.suitability_score ?? '--' }}</div>
          </div>
        </div>
      </div>

      <div class="at-panel">
        <div class="at-panel-header">
          <h3 class="at-panel-title">{{ t('overview.alertsTitle') }}</h3>
        </div>
        <div class="alert-list">
          <div v-for="(al, idx) in systemAlerts" :key="idx" class="alert-item">
            <span class="at-badge" :class="al.level">{{ al.level.toUpperCase() }}</span>
            <span>{{ al.text }}</span>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.act-btn {
  background: var(--accent-primary);
  color: #fff;
  border: 1px solid var(--accent-primary);
  border-radius: 5px;
  padding: 6px 12px;
  font-size: 12px;
  font-weight: 500;
  cursor: pointer;
}
.act-btn.secondary {
  background: var(--bg-panel-elevated);
  color: var(--text-primary);
  border-color: var(--border-subtle);
}
.link-btn {
  background: transparent;
  border: none;
  color: var(--accent-primary);
  font-size: 12px;
  cursor: pointer;
}
.clickable { cursor: pointer; }
.mid-grid {
  display: grid;
  grid-template-columns: 1.35fr 1fr;
  gap: 12px;
  margin-bottom: 12px;
}
.bot-grid {
  display: grid;
  grid-template-columns: 1.15fr 1.05fr 0.9fr;
  gap: 12px;
}
.empty-box {
  padding: 36px 16px;
  text-align: center;
  color: var(--text-muted);
  font-size: 12.5px;
}
.rec-list { display: flex; flex-direction: column; gap: 8px; }
.rec-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 10px;
  background: var(--bg-panel-elevated);
  border: 1px solid var(--border-subtle);
  border-radius: 5px;
}
.rec-title { display: flex; align-items: center; gap: 6px; }
.rank-num { color: var(--accent-primary); font-weight: 700; }
.rec-sub { font-size: 11px; color: var(--text-secondary); margin-top: 2px; }
.rec-score { font-size: 18px; font-weight: 700; color: var(--accent-primary); }
.alert-list { display: flex; flex-direction: column; gap: 8px; }
.alert-item { display: flex; align-items: flex-start; gap: 8px; font-size: 12px; color: var(--text-secondary); line-height: 1.45; }
@media (max-width: 1180px) {
  .mid-grid, .bot-grid { grid-template-columns: 1fr; }
}
</style>
