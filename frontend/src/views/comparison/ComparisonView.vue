<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import type { EChartsOption } from 'echarts'
import EChartBox from '@/components/charts/EChartBox.vue'
import { apiGet, apiPost, formatBytes, formatMetric } from '@/services/api'
import { useSystemStore } from '@/stores/systemStore'
import { useI18n } from '@/i18n'

const route = useRoute()
const sys = useSystemStore()
const { t } = useI18n()

const scenario = ref<'balanced' | 'quality' | 'speed' | 'low_resource'>('balanced')
const availableModels = ref<any[]>([])
const selectedIds = ref<string[]>([])
const compared = ref<any[]>([])
const palette = ['#3b82f6', '#10b981', '#f59e0b', '#a855f7']

async function initComparison() {
  const lb = await apiGet<any>('/leaderboard', { scenario: scenario.value })
  availableModels.value = lb.entries || []

  if (route.query.scenario) scenario.value = String(route.query.scenario) as any
  if (route.query.models) {
    selectedIds.value = String(route.query.models).split(',').filter(Boolean).slice(0, 4)
  } else if (selectedIds.value.length < 2 && availableModels.value.length >= 2) {
    selectedIds.value = availableModels.value.slice(0, Math.min(4, availableModels.value.length)).map((x: any) => x.model_id)
  }
  if (selectedIds.value.length >= 2 || sys.mode === 'demo') await runComparison()
}

async function runComparison() {
  if (sys.mode !== 'demo' && (selectedIds.value.length < 2 || selectedIds.value.length > 4)) {
    ElMessage.warning(t('comparison.needTwo'))
    return
  }
  try {
    const res = await apiPost<any>('/comparison', { model_ids: selectedIds.value, scenario: scenario.value })
    compared.value = res.models || []
  } catch (e: any) {
    ElMessage.error(e.message)
  }
}

watch([scenario, () => sys.mode], () => initComparison())
onMounted(() => initComparison())

function toggleModel(id: string) {
  const idx = selectedIds.value.indexOf(id)
  if (idx >= 0) selectedIds.value.splice(idx, 1)
  else if (selectedIds.value.length < 4) selectedIds.value.push(id)
  if (selectedIds.value.length >= 2) runComparison()
}

const radarOption = computed<EChartsOption>(() => {
  const domains = [
    { key: 'knowledge', name: t('leaderboard.colKnow') },
    { key: 'reasoning', name: t('leaderboard.colReas') },
    { key: 'instruction', name: t('leaderboard.colInst') },
    { key: 'coding', name: t('leaderboard.colCode') },
    { key: 'chinese', name: t('leaderboard.colZho') }
  ]
  return {
    tooltip: { trigger: 'item' },
    legend: { bottom: 0 },
    radar: { indicator: domains.map((d) => ({ name: d.name, max: 100 })), radius: '62%' },
    series: [
      {
        type: 'radar',
        data: compared.value.map((m, idx) => {
          const doms = m.recommendation?.domains || m.domains || {}
          return {
            name: m.model_id || m.model_name,
            value: domains.map((d) => doms[d.key] ?? 0),
            lineStyle: { color: palette[idx % palette.length], width: 2 },
            itemStyle: { color: palette[idx % palette.length] },
            areaStyle: { opacity: 0.12 }
          }
        })
      }
    ]
  }
})

const scoreBarOption = computed<EChartsOption>(() => {
  const names = compared.value.map((m) => m.model_id || m.model_name)
  return {
    grid: { left: 44, right: 20, top: 32, bottom: 32 },
    tooltip: { trigger: 'axis' },
    legend: { top: 0 },
    xAxis: { type: 'category', data: names },
    yAxis: { type: 'value', min: 0, max: 100, name: '0-100', splitLine: { lineStyle: { opacity: 0.15 } } },
    series: [
      { name: t('leaderboard.colSuit'), type: 'bar', data: compared.value.map((m) => m.recommendation?.suitability_score ?? m.suitability_score ?? 0), itemStyle: { color: '#3b82f6' } },
      { name: 'MQS', type: 'bar', data: compared.value.map((m) => m.recommendation?.mqs_score ?? m.mqs_score ?? 0), itemStyle: { color: '#10b981' } },
      { name: 'LPS', type: 'bar', data: compared.value.map((m) => m.recommendation?.lps_score ?? m.lps_score ?? 0), itemStyle: { color: '#f59e0b' } }
    ]
  }
})

const thermalIterOption = computed<EChartsOption>(() => {
  let maxIter = 0
  for (const m of compared.value) {
    const formal = (m.performance_samples || []).filter((s: any) => !s.is_warmup)
    if (formal.length > maxIter) maxIter = formal.length
  }
  const xLabels = Array.from({ length: Math.max(3, maxIter) }, (_, i) => `#${i + 1}`)
  return {
    grid: { left: 48, right: 20, top: 32, bottom: 28 },
    tooltip: { trigger: 'axis' },
    legend: { top: 0 },
    xAxis: { type: 'category', data: xLabels },
    yAxis: { type: 'value', name: 'tok/s', splitLine: { lineStyle: { opacity: 0.15 } } },
    series: compared.value.map((m, idx) => {
      const formal = (m.performance_samples || []).filter((s: any) => !s.is_warmup)
      const data = formal.length > 0 ? formal.map((s: any) => s.output_tps) : [m.tps ?? m.performance?.output_tps_median ?? null]
      return {
        name: `${m.model_id || m.model_name}`,
        type: 'line',
        smooth: true,
        data,
        lineStyle: { width: 2, color: palette[idx % palette.length] },
        itemStyle: { color: palette[idx % palette.length] }
      }
    })
  }
})
</script>

<template>
  <div>
    <div class="at-page-header">
      <div>
        <h1 class="at-page-title">{{ t('comparison.title') }}</h1>
        <p class="at-page-subtitle">{{ t('comparison.subtitle') }}</p>
      </div>
      <select v-model="scenario" class="at-select">
        <option value="balanced">{{ t('leaderboard.scBalanced') }}</option>
        <option value="quality">{{ t('leaderboard.scQuality') }}</option>
        <option value="speed">{{ t('leaderboard.scSpeed') }}</option>
        <option value="low_resource">{{ t('leaderboard.scLowResource') }}</option>
      </select>
    </div>

    <div class="at-panel" style="margin-bottom: 12px">
      <div style="display: flex; align-items: center; gap: 8px; flex-wrap: wrap">
        <span style="font-size: 12px; color: var(--text-secondary)">{{ t('comparison.selectPrompt') }}</span>
        <button
          v-for="m in availableModels"
          :key="m.model_id"
          class="pick-chip mono"
          :class="{ on: selectedIds.includes(m.model_id) }"
          @click="toggleModel(m.model_id)"
        >
          {{ m.model_name }}
        </button>
      </div>
    </div>

    <div v-if="compared.length < 2" class="at-panel" style="padding: 40px; text-align: center; color: var(--text-muted)">
      {{ t('comparison.needTwo') }}
    </div>

    <template v-else>
      <div class="cmp-charts">
        <div class="at-panel">
          <div class="at-panel-header"><h3 class="at-panel-title">{{ t('comparison.radarTitle') }}</h3></div>
          <EChartBox :option="radarOption" height="280px" />
        </div>
        <div class="at-panel">
          <div class="at-panel-header"><h3 class="at-panel-title">{{ t('comparison.barTitle') }}</h3></div>
          <EChartBox :option="scoreBarOption" height="280px" />
        </div>
        <div class="at-panel">
          <div class="at-panel-header"><h3 class="at-panel-title">{{ t('comparison.stabilityTitle') }}</h3></div>
          <EChartBox :option="thermalIterOption" height="280px" />
        </div>
      </div>

      <div class="at-panel" style="margin-top: 12px; overflow-x: auto">
        <div class="at-panel-header"><h3 class="at-panel-title">{{ t('comparison.matrixTitle') }}</h3></div>
        <table class="at-table">
          <thead>
            <tr>
              <th>{{ t('comparison.colMetric') }}</th>
              <th v-for="m in compared" :key="m.model_id" class="mono">{{ m.model_id || m.model_name }}</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>{{ t('comparison.rowSuit') }}</td>
              <td v-for="m in compared" :key="m.model_id" class="mono"><strong style="color: var(--accent-primary)">{{ m.recommendation?.suitability_score ?? m.suitability_score ?? 'N/A' }}</strong></td>
            </tr>
            <tr>
              <td>{{ t('comparison.rowMqs') }}</td>
              <td v-for="m in compared" :key="m.model_id" class="mono">{{ m.recommendation?.mqs_score ?? m.mqs_score ?? 'N/A' }} <span v-if="m.recommendation?.mqs_is_partial" class="at-badge warn">Partial</span></td>
            </tr>
            <tr>
              <td>{{ t('comparison.rowLps') }}</td>
              <td v-for="m in compared" :key="m.model_id" class="mono">{{ m.recommendation?.lps_score ?? m.lps_score ?? 'N/A' }}</td>
            </tr>
            <tr>
              <td>{{ t('comparison.rowTps') }}</td>
              <td v-for="m in compared" :key="m.model_id" class="mono">{{ formatMetric(m.performance?.output_tps_median ?? m.tps, 'tok/s', 2) }}</td>
            </tr>
            <tr>
              <td>{{ t('comparison.rowTtft') }}</td>
              <td v-for="m in compared" :key="m.model_id" class="mono">{{ formatMetric(m.performance?.ttft_median_ms ?? m.ttft_ms, 'ms', 1) }}</td>
            </tr>
            <tr>
              <td>{{ t('comparison.rowMem') }}</td>
              <td v-for="m in compared" :key="m.model_id" class="mono">{{ formatBytes(m.performance?.peak_ollama_memory_bytes ?? m.memory_bytes) }}</td>
            </tr>
            <tr>
              <td>{{ t('comparison.rowTemp') }}</td>
              <td v-for="m in compared" :key="m.model_id" class="mono">{{ formatMetric(m.performance?.peak_temp_c, '°C', 1) }}</td>
            </tr>
            <tr>
              <td>{{ t('comparison.rowPower') }}</td>
              <td v-for="m in compared" :key="m.model_id" class="mono">{{ formatMetric(m.performance?.avg_power_w, 'W', 2) }}</td>
            </tr>
            <tr>
              <td>{{ t('comparison.rowDegrad') }}</td>
              <td v-for="m in compared" :key="m.model_id" class="mono">{{ formatMetric(m.performance?.tps_degradation_pct, '%', 1) }}</td>
            </tr>
            <tr>
              <td>{{ t('comparison.rowCtx') }}</td>
              <td v-for="m in compared" :key="m.model_id" class="mono">{{ m.recommendation?.deployment_advice?.recommended_num_ctx || 4096 }} tokens</td>
            </tr>
          </tbody>
        </table>
      </div>
    </template>
  </div>
</template>

<style scoped>
.at-select { background: var(--bg-panel-elevated); border: 1px solid var(--border-subtle); color: var(--text-primary); border-radius: 5px; padding: 6px 10px; font-size: 12px; }
.pick-chip { background: var(--bg-panel-elevated); border: 1px solid var(--border-subtle); color: var(--text-secondary); border-radius: 5px; padding: 5px 10px; font-size: 12px; cursor: pointer; }
.pick-chip.on { background: var(--accent-soft); border-color: var(--accent-primary); color: var(--text-primary); font-weight: 600; }
.cmp-charts { display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; }
@media (max-width: 1220px) { .cmp-charts { grid-template-columns: 1fr; } }
</style>
