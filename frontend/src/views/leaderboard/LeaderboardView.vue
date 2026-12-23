<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { apiGet, formatBytes, formatMetric } from '@/services/api'
import { useSystemStore } from '@/stores/systemStore'
import { useI18n } from '@/i18n'

const router = useRouter()
const sys = useSystemStore()
const { t } = useI18n()

const scenario = ref<'balanced' | 'quality' | 'speed' | 'low_resource'>('balanced')
const evalModeFilter = ref('all')
const search = ref('')
const quantFilter = ref('')
const sortBy = ref('suitability_score')
const entries = ref<any[]>([])
const selectedForCompare = ref<string[]>([])
const traceTarget = ref<any | null>(null)

const scenarios = computed(() => [
  { id: 'balanced', label: t('leaderboard.scBalanced') },
  { id: 'quality', label: t('leaderboard.scQuality') },
  { id: 'speed', label: t('leaderboard.scSpeed') },
  { id: 'low_resource', label: t('leaderboard.scLowResource') }
])

async function fetchLeaderboard() {
  const res = await apiGet<any>('/leaderboard', {
    scenario: scenario.value,
    eval_mode: evalModeFilter.value,
    search: search.value || undefined,
    quantization: quantFilter.value || undefined,
    sort_by: sortBy.value
  })
  entries.value = res.entries || []
}

watch([scenario, evalModeFilter, sortBy, () => sys.mode], () => fetchLeaderboard())
onMounted(() => fetchLeaderboard())

function setSort(col: string) {
  sortBy.value = col
}

function toggleCompare(modelId: string) {
  const idx = selectedForCompare.value.indexOf(modelId)
  if (idx >= 0) selectedForCompare.value.splice(idx, 1)
  else if (selectedForCompare.value.length < 4) selectedForCompare.value.push(modelId)
}

function goCompare() {
  router.push({ path: '/comparison', query: { models: selectedForCompare.value.join(','), scenario: scenario.value } })
}

function exportCsv() {
  window.open(`/api/v1/leaderboard?scenario=${scenario.value}&export=csv`, '_blank')
}
</script>

<template>
  <div>
    <div class="at-page-header">
      <div>
        <h1 class="at-page-title">{{ t('leaderboard.title') }}</h1>
        <p class="at-page-subtitle">{{ t('leaderboard.subtitle') }}</p>
      </div>
      <div style="display: flex; gap: 8px">
        <button v-if="selectedForCompare.length >= 2" class="primary-btn" @click="goCompare">
          ⚖ {{ t('leaderboard.compareSelected', { n: selectedForCompare.length }) }}
        </button>
        <button class="sec-btn" @click="exportCsv">⬇ {{ t('common.exportCsv') }}</button>
      </div>
    </div>

    <div class="at-panel" style="margin-bottom: 12px">
      <div class="scenario-bar">
        <button v-for="sc in scenarios" :key="sc.id" class="sc-btn" :class="{ active: scenario === sc.id }" @click="scenario = sc.id as any">
          {{ sc.label }}
        </button>
      </div>

      <div class="filter-row">
        <input v-model="search" class="at-input" :placeholder="t('leaderboard.filterModel')" @input="fetchLeaderboard" />
        <input v-model="quantFilter" class="at-input" :placeholder="t('leaderboard.filterQuant')" @input="fetchLeaderboard" />
        <select v-model="evalModeFilter" class="at-select">
          <option value="all">{{ t('leaderboard.allModes') }}</option>
          <option value="full">{{ t('leaderboard.fullOnly') }}</option>
          <option value="standard">{{ t('leaderboard.stdOnly') }}</option>
          <option value="quick">{{ t('leaderboard.quickOnly') }}</option>
        </select>
        <span style="margin-left: auto; font-size: 11.5px; color: var(--text-muted)">{{ t('leaderboard.sortHint') }}</span>
      </div>
    </div>

    <div class="at-panel" style="overflow-x: auto">
      <div v-if="entries.length === 0" style="padding: 40px; text-align: center; color: var(--text-muted)">{{ t('leaderboard.empty') }}</div>
      <table v-else class="at-table">
        <thead>
          <tr>
            <th>{{ t('leaderboard.colCmp') }}</th>
            <th>{{ t('leaderboard.colRank') }}</th>
            <th>{{ t('common.model') }}</th>
            <th class="sortable" @click="setSort('suitability_score')">{{ t('leaderboard.colSuit') }} ▼</th>
            <th class="sortable" @click="setSort('mqs_score')">MQS</th>
            <th class="sortable" @click="setSort('lps_score')">LPS</th>
            <th class="sortable" @click="setSort('knowledge')">{{ t('leaderboard.colKnow') }}</th>
            <th class="sortable" @click="setSort('reasoning')">{{ t('leaderboard.colReas') }}</th>
            <th class="sortable" @click="setSort('instruction')">{{ t('leaderboard.colInst') }}</th>
            <th class="sortable" @click="setSort('coding')">{{ t('leaderboard.colCode') }}</th>
            <th class="sortable" @click="setSort('chinese')">{{ t('leaderboard.colZho') }}</th>
            <th class="sortable" @click="setSort('tps')">{{ t('leaderboard.colTps') }}</th>
            <th>{{ t('leaderboard.colMem') }}</th>
            <th>{{ t('leaderboard.colHw') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="e in entries" :key="e.model_id + e.eval_mode">
            <td><input type="checkbox" :checked="selectedForCompare.includes(e.model_id)" @change="toggleCompare(e.model_id)" /></td>
            <td class="mono"><strong>#{{ e.rank }}</strong></td>
            <td>
              <div style="font-weight: 600">{{ e.model_name }}</div>
              <div style="display: flex; gap: 4px; margin-top: 2px">
                <span class="at-badge neutral mono">{{ e.parameter_size }}</span>
                <span class="at-badge neutral mono">{{ e.quantization }}</span>
                <span class="at-badge" :class="e.eval_mode === 'quick' ? 'warn' : 'ok'">{{ e.eval_mode.toUpperCase() }}</span>
                <span v-if="e.mqs_is_partial" class="at-badge warn">Partial ({{ e.mqs_domains_completed }}/{{ e.mqs_domains_total || 5 }})</span>
              </div>
            </td>
            <td class="mono score-cell" @click="traceTarget = e">
              <span class="suit-pill">{{ e.suitability_score !== null ? e.suitability_score.toFixed(1) : 'N/A' }}</span>
            </td>
            <td class="mono score-cell" @click="traceTarget = e">
              <strong>{{ e.mqs_score !== null ? e.mqs_score.toFixed(1) : 'N/A' }}</strong>
              <span v-if="e.ci_margin" style="color: var(--text-muted); font-size: 11px"> ±{{ e.ci_margin }}</span>
            </td>
            <td class="mono score-cell" @click="traceTarget = e"><strong>{{ e.lps_score !== null ? e.lps_score.toFixed(1) : 'N/A' }}</strong></td>
            <td class="mono">{{ e.domains?.knowledge ?? 'N/A' }}</td>
            <td class="mono">{{ e.domains?.reasoning ?? 'N/A' }}</td>
            <td class="mono">{{ e.domains?.instruction ?? 'N/A' }}</td>
            <td class="mono">{{ e.domains?.coding ?? 'N/A' }}</td>
            <td class="mono">{{ e.domains?.chinese ?? 'N/A' }}</td>
            <td class="mono">{{ formatMetric(e.tps, 't/s', 1) }}</td>
            <td class="mono">{{ formatBytes(e.memory_bytes) }}</td>
            <td style="font-size: 11.5px; color: var(--text-secondary)">{{ e.hardware }}</td>
          </tr>
        </tbody>
      </table>
    </div>

    <el-dialog v-model="traceTarget" :title="`${t('leaderboard.traceTitle')} — ${traceTarget?.model_name}`" width="620px">
      <div v-if="traceTarget" style="font-size: 12.5px">
        <p class="mono" style="margin-top: 0; color: var(--accent-primary)">
          v{{ traceTarget.scoring_version }} · {{ traceTarget.hardware }}
        </p>
        <div class="at-panel" style="margin-bottom: 10px">
          <strong>{{ t('leaderboard.scenarioExp') }}</strong>
          <p style="margin: 6px 0 0">{{ traceTarget.trace?.suitability_trace?.explanation || '--' }}</p>
        </div>
        <div class="at-panel" style="margin-bottom: 10px">
          <strong>{{ t('leaderboard.lpsSubTitle') }}</strong>
          <div class="mono" style="margin-top: 6px">
            TTFT (25%): {{ traceTarget.lps_dimensions?.ttft_latency ?? 'N/A' }} ·
            TPS (35%): {{ traceTarget.lps_dimensions?.generation_speed ?? 'N/A' }} ·
            Resource (20%): {{ traceTarget.lps_dimensions?.resource_efficiency ?? 'N/A' }} ·
            Thermal (20%): {{ traceTarget.lps_dimensions?.thermal_stability ?? 'N/A' }}
          </div>
        </div>
        <div class="at-panel" v-if="traceTarget.deployment_advice?.bullets">
          <strong>{{ t('leaderboard.adviceTitle') }}</strong>
          <ul style="margin: 6px 0 0; padding-left: 18px">
            <li v-for="(b, idx) in traceTarget.deployment_advice.bullets" :key="idx">{{ b }}</li>
          </ul>
        </div>
      </div>
    </el-dialog>
  </div>
</template>

<style scoped>
.scenario-bar { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 10px; }
.sc-btn { background: var(--bg-panel-elevated); border: 1px solid var(--border-subtle); color: var(--text-secondary); border-radius: 5px; padding: 6px 12px; font-size: 12px; cursor: pointer; }
.sc-btn.active { background: var(--accent-soft); color: var(--text-primary); border-color: var(--accent-primary); font-weight: 600; }
.filter-row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.at-input, .at-select { background: var(--bg-panel-elevated); border: 1px solid var(--border-subtle); color: var(--text-primary); border-radius: 4px; padding: 5px 9px; font-size: 12px; }
.sortable { cursor: pointer; }
.sortable:hover { color: var(--accent-primary); }
.score-cell { cursor: pointer; }
.suit-pill { background: var(--accent-soft); color: var(--accent-primary); font-weight: 700; padding: 2px 8px; border-radius: 4px; }
.primary-btn { background: var(--accent-primary); color: #fff; border: 1px solid var(--accent-primary); border-radius: 5px; padding: 6px 12px; font-size: 12px; cursor: pointer; }
.sec-btn { background: var(--bg-panel-elevated); color: var(--text-primary); border: 1px solid var(--border-subtle); border-radius: 4px; padding: 6px 12px; font-size: 12px; cursor: pointer; }
</style>
