<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import type { EChartsOption } from 'echarts'
import EChartBox from '@/components/charts/EChartBox.vue'
import { apiGet, formatBytes, formatMetric } from '@/services/api'
import { useI18n } from '@/i18n'

const { t } = useI18n()
const reports = ref<any[]>([])
const selectedReport = ref<any | null>(null)

async function loadReports() {
  const res = await apiGet<any>('/reports')
  reports.value = res.reports || []
  if (reports.value.length > 0 && !selectedReport.value) {
    await selectReport(reports.value[0].report_id)
  }
}

async function selectReport(reportId: string) {
  selectedReport.value = await apiGet<any>(`/reports/${reportId}`)
}

onMounted(() => loadReports())

function downloadExport(fmt: 'html' | 'pdf') {
  if (!selectedReport.value) return
  window.open(`/api/v1/reports/${selectedReport.value.report_id}/export?format=${fmt}`, '_blank')
}

const reportTelemetryOption = computed<EChartsOption>(() => {
  const series = selectedReport.value?.sensor_curves?.series || []
  const tempS = series.find((s: any) => s.sensor_id === 'soc_temperature_avg')
  const pwrS = series.find((s: any) => s.sensor_id === 'system_total_power')
  const pts = tempS?.points || pwrS?.points || []
  const times = pts.map((p: any) => new Date(p.timestamp_ms).toLocaleTimeString('zh-CN', { hour12: false }))

  return {
    grid: { left: 48, right: 50, top: 28, bottom: 24 },
    tooltip: { trigger: 'axis' },
    legend: { top: 0 },
    xAxis: { type: 'category', data: times, boundaryGap: false },
    yAxis: [
      { type: 'value', name: t('overview.axisPower'), position: 'left', splitLine: { lineStyle: { opacity: 0.15 } } },
      { type: 'value', name: t('overview.axisTemp'), position: 'right', splitLine: { show: false } }
    ],
    series: [
      { name: t('overview.chartPower'), type: 'line', yAxisIndex: 0, smooth: true, showSymbol: false, data: (pwrS?.points || []).map((p: any) => p.value), lineStyle: { color: '#f59e0b', width: 2 }, itemStyle: { color: '#f59e0b' } },
      { name: t('overview.chartTemp'), type: 'line', yAxisIndex: 1, smooth: true, showSymbol: false, data: (tempS?.points || []).map((p: any) => p.value), lineStyle: { color: '#ef4444', width: 2 }, itemStyle: { color: '#ef4444' } }
    ]
  }
})
</script>

<template>
  <div>
    <div class="at-page-header">
      <div>
        <h1 class="at-page-title">{{ t('reports.title') }}</h1>
        <p class="at-page-subtitle">{{ t('reports.subtitle') }}</p>
      </div>
      <div v-if="selectedReport" style="display: flex; gap: 8px">
        <button class="sec-btn" @click="downloadExport('html')">⬇ {{ t('common.exportHtml') }}</button>
        <button class="primary-btn" @click="downloadExport('pdf')">⬇ {{ t('common.exportPdf') }}</button>
      </div>
    </div>

    <div v-if="reports.length === 0" class="at-panel" style="padding: 40px; text-align: center; color: var(--text-muted)">
      {{ t('reports.empty') }}
    </div>

    <div v-else class="rpt-layout">
      <div class="at-panel rpt-list">
        <h3 class="at-panel-title" style="margin-bottom: 10px">{{ t('reports.archiveTitle', { n: reports.length }) }}</h3>
        <div
          v-for="r in reports"
          :key="r.report_id"
          class="rpt-item"
          :class="{ active: selectedReport?.report_id === r.report_id }"
          @click="selectReport(r.report_id)"
        >
          <div style="font-weight: 600">{{ r.title }}</div>
          <div class="mono" style="font-size: 11px; color: var(--text-muted)">
            {{ r.report_id }} · {{ new Date(r.created_at).toLocaleString() }}
          </div>
        </div>
      </div>

      <div v-if="selectedReport" class="rpt-doc">
        <div class="at-panel">
          <div class="at-panel-header">
            <div>
              <h2 style="margin: 0; font-size: 17px">{{ selectedReport.title }}</h2>
              <span class="mono" style="font-size: 11.5px; color: var(--text-muted)">
                {{ selectedReport.report_id }} · {{ selectedReport.payload.scoring_profile?.profile_id }} (v{{ selectedReport.payload.scoring_profile?.version }})
              </span>
            </div>
            <span class="at-badge" :class="selectedReport.integrity.mqs_is_official_complete ? 'ok' : 'warn'">
              {{ selectedReport.integrity.mqs_is_official_complete ? t('reports.completeOfficial') : t('reports.partialQuick') }}
            </span>
          </div>

          <div class="at-kpi-grid" style="margin-top: 12px">
            <div class="at-kpi-card">
              <span class="at-kpi-label">{{ t('comparison.rowMqs') }}</span>
              <span class="at-kpi-value">{{ selectedReport.payload.mqs?.mqs_display ?? 'N/A' }}</span>
              <span class="at-kpi-sub">{{ selectedReport.payload.mqs?.domains_completed }}/5 · ±{{ selectedReport.payload.mqs?.ci_margin_95 ?? '--' }} CI</span>
            </div>
            <div class="at-kpi-card">
              <span class="at-kpi-label">{{ t('comparison.rowLps') }}</span>
              <span class="at-kpi-value">{{ selectedReport.payload.lps?.lps_score ?? 'N/A' }}</span>
              <span class="at-kpi-sub">{{ formatMetric(selectedReport.payload.performance_run?.output_tps_median, 'tok/s') }} · TTFT {{ formatMetric(selectedReport.payload.performance_run?.ttft_median_ms, 'ms', 0) }}</span>
            </div>
            <div class="at-kpi-card">
              <span class="at-kpi-label">{{ t('comparison.rowSuit') }}</span>
              <span class="at-kpi-value">{{ selectedReport.payload.scenarios?.balanced?.suitability_score ?? 'N/A' }}</span>
              <span class="at-kpi-sub">α=0.65 MQS + β=0.35 LPS</span>
            </div>
          </div>
        </div>

        <div class="at-panel">
          <h3 class="at-panel-title" style="margin-bottom: 10px">{{ t('reports.sec1') }}</h3>
          <table class="at-table">
            <thead>
              <tr>
                <th>{{ t('lab.colDataset') }}</th>
                <th>{{ t('lab.colVersion') }}</th>
                <th>{{ t('common.mode') }}</th>
                <th>{{ t('reports.colMetric') }}</th>
                <th>{{ t('reports.colScore') }}</th>
                <th>{{ t('reports.colCi') }}</th>
                <th>{{ t('reports.colItems') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="b in selectedReport.payload.benchmark_results || []" :key="b.result_id">
                <td class="mono"><strong>{{ b.dataset_id }}</strong></td>
                <td class="mono">{{ b.dataset_version }}</td>
                <td><span class="at-badge neutral">{{ b.mode }}</span></td>
                <td class="mono">{{ b.metric_name }}</td>
                <td class="mono"><strong>{{ b.normalized_score }}</strong></td>
                <td class="mono">[{{ b.ci_lower ?? '--' }}, {{ b.ci_upper ?? '--' }}]</td>
                <td class="mono">{{ b.questions_completed }}/{{ b.questions_total }}</td>
              </tr>
            </tbody>
          </table>
        </div>

        <div class="at-panel">
          <h3 class="at-panel-title" style="margin-bottom: 10px">{{ t('reports.sec2') }}</h3>
          <div v-if="(selectedReport.sensor_curves?.series || []).length === 0" style="color: var(--text-muted); font-size: 12px">{{ t('reports.noCurves') }}</div>
          <EChartBox v-else :option="reportTelemetryOption" height="220px" />
          <div v-if="selectedReport.payload.performance_run" class="mono" style="margin-top: 8px; font-size: 12px; color: var(--text-secondary)">
            Load: {{ selectedReport.payload.performance_run.load_time_ms }} ms ·
            Peak Mem: {{ formatBytes(selectedReport.payload.performance_run.peak_ollama_memory_bytes) }} ·
            Peak Temp: {{ formatMetric(selectedReport.payload.performance_run.peak_temp_c, '°C') }} ·
            Avg Power: {{ formatMetric(selectedReport.payload.performance_run.avg_power_w, 'W', 2) }} ·
            Energy: {{ formatMetric(selectedReport.payload.performance_run.energy_joules, 'J', 1) }}
          </div>
        </div>

        <div class="at-panel">
          <h3 class="at-panel-title" style="margin-bottom: 8px">{{ t('reports.sec3') }}</h3>
          <ul style="margin: 0 0 10px; padding-left: 18px; font-size: 12.5px">
            <li v-for="(adv, i) in selectedReport.payload.deployment_advice?.bullets || []" :key="i">{{ adv }}</li>
          </ul>
          <div style="border-top: 1px solid var(--border-subtle); padding-top: 8px; color: var(--status-warn); font-size: 12px">
            <strong>{{ t('reports.limitationsTitle') }}</strong>
            <ul style="margin: 4px 0 0; padding-left: 18px">
              <li v-for="(lim, j) in selectedReport.limitations || []" :key="j">{{ lim }}</li>
            </ul>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.rpt-layout { display: grid; grid-template-columns: 300px 1fr; gap: 14px; }
.rpt-list { display: flex; flex-direction: column; gap: 6px; max-height: calc(100vh - 140px); overflow-y: auto; }
.rpt-item { padding: 9px 10px; border-radius: 5px; border: 1px solid var(--border-subtle); background: var(--bg-panel-elevated); cursor: pointer; }
.rpt-item.active { background: var(--accent-soft); border-color: var(--accent-primary); }
.rpt-doc { display: flex; flex-direction: column; gap: 12px; }
.primary-btn { background: var(--accent-primary); color: #fff; border: 1px solid var(--accent-primary); border-radius: 5px; padding: 6px 12px; font-size: 12px; cursor: pointer; }
.sec-btn { background: var(--bg-panel-elevated); color: var(--text-primary); border: 1px solid var(--border-subtle); border-radius: 5px; padding: 6px 12px; font-size: 12px; cursor: pointer; }
@media (max-width: 1024px) { .rpt-layout { grid-template-columns: 1fr; } }
</style>
