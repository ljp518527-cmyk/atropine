<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { apiGet, apiPost, formatBytes } from '@/services/api'
import { useSystemStore } from '@/stores/systemStore'
import { useI18n } from '@/i18n'

const router = useRouter()
const sys = useSystemStore()
const { t } = useI18n()

const loading = ref(false)
const ollamaOnline = ref(true)
const models = ref<any[]>([])
const search = ref('')
const quantFilter = ref('all')
const hideCloud = ref(false)
const selectedIds = ref<string[]>([])

const detailOpen = ref(false)
const activeDetail = ref<any | null>(null)
const simContextLen = ref(4096)
const simCompatibility = ref<any | null>(null)

const pullModalOpen = ref(false)
const pullModelName = ref('')
const deleteTarget = ref<any | null>(null)
const deleteConfirmInput = ref('')

async function loadModels() {
  loading.value = true
  try {
    const res = await apiGet<any>('/models')
    ollamaOnline.value = res.ollama_online
    models.value = res.models || []
  } finally {
    loading.value = false
  }
}

watch(() => sys.mode, () => loadModels())
onMounted(() => loadModels())

const quantOptions = computed(() => {
  const s = new Set<string>()
  for (const m of models.value) {
    if (m.quantization) s.add(m.quantization)
  }
  return Array.from(s)
})

const filteredModels = computed(() => {
  return models.value.filter((m) => {
    if (hideCloud.value && m.is_cloud_remote) return false
    if (quantFilter.value !== 'all' && m.quantization !== quantFilter.value) return false
    if (search.value) {
      const q = search.value.toLowerCase()
      if (!m.name.toLowerCase().includes(q) && !(m.family || '').toLowerCase().includes(q)) return false
    }
    return true
  })
})

function toggleSelect(id: string) {
  const idx = selectedIds.value.indexOf(id)
  if (idx >= 0) selectedIds.value.splice(idx, 1)
  else selectedIds.value.push(id)
}

async function openDetail(m: any) {
  const full = await apiGet<any>('/models/detail', { model_id: m.model_id })
  activeDetail.value = full
  simContextLen.value = full.context_length_default || 4096
  simCompatibility.value = full.compatibility
  detailOpen.value = true
}

async function runContextSimulation() {
  if (!activeDetail.value) return
  simCompatibility.value = await apiPost<any>('/models/compatibility', {
    model_id: activeDetail.value.model_id,
    context_length: simContextLen.value
  })
}

async function controlRuntime(modelId: string, action: 'load' | 'unload') {
  try {
    await apiPost('/models/runtime', { model_id: modelId, action })
    ElMessage.success(`${modelId}: ${action === 'load' ? t('models.loaded') : t('models.unload')}`)
    await loadModels()
  } catch (e: any) {
    ElMessage.error(e.message)
  }
}

async function submitPull() {
  if (!pullModelName.value.trim()) return
  try {
    await apiPost('/models/pull', { model_name: pullModelName.value.trim() })
    ElMessage.success(pullModelName.value)
    pullModalOpen.value = false
    pullModelName.value = ''
    await sys.fetchStatus()
  } catch (e: any) {
    ElMessage.error(e.message)
  }
}

async function confirmDelete() {
  if (!deleteTarget.value) return
  try {
    await apiPost('/models/delete', {
      model_id: deleteTarget.value.model_id,
      confirm_name: deleteConfirmInput.value
    })
    ElMessage.success(deleteTarget.value.name)
    deleteTarget.value = null
    deleteConfirmInput.value = ''
    detailOpen.value = false
    await loadModels()
  } catch (e: any) {
    ElMessage.error(e.message)
  }
}

function sendSelectedToLab() {
  router.push({ path: '/benchmark-lab', query: { models: selectedIds.value.join(',') } })
}

function fitBadgeClass(status: string): string {
  if (status === 'optimal') return 'ok'
  if (status === 'tight' || status === 'partial_offload') return 'warn'
  if (status === 'incompatible') return 'danger'
  return 'neutral'
}
</script>

<template>
  <div>
    <div class="at-page-header">
      <div>
        <h1 class="at-page-title">{{ t('models.title') }}</h1>
        <p class="at-page-subtitle">{{ t('models.subtitle') }}</p>
      </div>
      <div class="toolbar">
        <button v-if="selectedIds.length > 0" class="primary-btn" @click="sendSelectedToLab">
          ▶ {{ t('models.benchmarkSelected', { n: selectedIds.length }) }}
        </button>
        <button class="sec-btn" @click="pullModalOpen = true">+ {{ t('models.pullModel') }}</button>
        <button class="sec-btn" @click="loadModels">↻ {{ t('common.sync') }}</button>
      </div>
    </div>

    <div class="at-panel" style="margin-bottom: 12px">
      <div class="toolbar">
        <input v-model="search" class="at-input" :placeholder="t('models.searchPlaceholder')" />
        <select v-model="quantFilter" class="at-select">
          <option value="all">{{ t('models.allQuants') }}</option>
          <option v-for="q in quantOptions" :key="q" :value="q">{{ q }}</option>
        </select>
        <label class="chk-label">
          <input type="checkbox" v-model="hideCloud" />
          {{ t('models.hideCloud') }}
        </label>
        <span style="margin-left: auto; color: var(--text-muted)" class="mono">
          {{ t('models.showingCount', { n: filteredModels.length }) }}
        </span>
      </div>
    </div>

    <div v-if="!loading && filteredModels.length === 0" class="at-panel empty-state">
      <p>{{ t('models.emptyTip') }}</p>
    </div>

    <div v-else class="at-panel">
      <table class="at-table">
        <thead>
          <tr>
            <th style="width: 34px"></th>
            <th>{{ t('models.colName') }}</th>
            <th>{{ t('models.colScale') }}</th>
            <th>{{ t('models.colQuant') }}</th>
            <th>{{ t('models.colDisk') }}</th>
            <th>{{ t('models.colRuntime') }}</th>
            <th>{{ t('models.colFit') }}</th>
            <th>{{ t('models.colScores') }}</th>
            <th>{{ t('common.actions') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="m in filteredModels" :key="m.model_id">
            <td>
              <input type="checkbox" :disabled="m.is_cloud_remote" :checked="selectedIds.includes(m.model_id)" @change="toggleSelect(m.model_id)" />
            </td>
            <td>
              <div style="font-weight: 600; cursor: pointer; color: var(--accent-primary)" @click="openDetail(m)">
                {{ m.name }}
              </div>
              <div style="font-size: 11px; color: var(--text-muted)" class="mono">
                {{ m.family }} · ctx {{ m.context_length_default }} (max {{ m.context_length_max || m.context_length_default }})
              </div>
            </td>
            <td class="mono">{{ m.parameter_size }}</td>
            <td><span class="at-badge neutral mono">{{ m.quantization }}</span></td>
            <td class="mono">{{ m.is_cloud_remote ? t('models.remote') : formatBytes(m.file_size_bytes) }}</td>
            <td>
              <span v-if="m.runtime_status?.is_loaded" class="at-badge ok">
                ● {{ t('models.loaded') }} ({{ formatBytes(m.runtime_status.size_in_memory_bytes) }})
              </span>
              <span v-else-if="m.is_cloud_remote" class="at-badge neutral">{{ t('models.cloudProxy') }}</span>
              <span v-else class="at-badge neutral">{{ t('models.onDisk') }}</span>
            </td>
            <td>
              <div style="display: flex; align-items: center; gap: 6px">
                <span class="at-badge" :class="fitBadgeClass(m.compatibility?.status)">{{ m.compatibility?.status }}</span>
                <span v-if="m.compatibility?.theoretical_estimate" class="mono" style="font-size: 11px; color: var(--text-secondary)">
                  {{ formatBytes(m.compatibility.theoretical_estimate.total_estimated_bytes) }}
                </span>
                <span v-if="m.compatibility?.observed_telemetry?.has_observed_data" class="mono" style="font-size: 11px; color: var(--status-ok)">
                  · {{ formatBytes(m.compatibility.observed_telemetry.peak_ollama_process_bytes) }}
                </span>
              </div>
            </td>
            <td class="mono">
              <template v-if="m.latest_scores">
                MQS {{ m.latest_scores.mqs_score ?? '--' }}<span v-if="m.latest_scores.mqs_is_partial">*</span>
                / LPS {{ m.latest_scores.lps_score ?? '--' }}
              </template>
              <span v-else style="color: var(--text-muted)">{{ t('models.unevaluated') }}</span>
            </td>
            <td>
              <div style="display: flex; gap: 6px">
                <button class="mini-btn" @click="openDetail(m)">{{ t('common.details') }}</button>
                <button v-if="!m.is_cloud_remote && !m.runtime_status?.is_loaded" class="mini-btn" @click="controlRuntime(m.model_id, 'load')">{{ t('models.load') }}</button>
                <button v-if="m.runtime_status?.is_loaded" class="mini-btn" @click="controlRuntime(m.model_id, 'unload')">{{ t('models.unload') }}</button>
              </div>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <el-drawer v-model="detailOpen" :title="activeDetail?.name || t('common.details')" size="600px">
      <div v-if="activeDetail" class="detail-body">
        <div class="at-panel">
          <h4 class="sec-h">{{ t('models.secBasic') }}</h4>
          <div class="kv-grid mono">
            <div><span>Family:</span> <strong>{{ activeDetail.family }}</strong></div>
            <div><span>{{ t('models.colScale') }}:</span> <strong>{{ activeDetail.parameter_size }}</strong></div>
            <div><span>{{ t('models.colQuant') }}:</span> <strong>{{ activeDetail.quantization }}</strong></div>
            <div><span>{{ t('models.colDisk') }}:</span> <strong>{{ formatBytes(activeDetail.file_size_bytes) }}</strong></div>
            <div><span>Digest:</span> <strong>{{ activeDetail.digest || 'N/A' }}</strong></div>
            <div><span>Backend:</span> <strong>{{ activeDetail.runtime_status?.backend }}</strong></div>
          </div>
        </div>

        <div class="at-panel" v-if="!activeDetail.is_cloud_remote">
          <div class="at-panel-header">
            <h4 class="sec-h" style="margin: 0">{{ t('models.secCompat') }}</h4>
            <select v-model.number="simContextLen" class="at-select" @change="runContextSimulation">
              <option :value="2048">2,048 ctx</option>
              <option :value="4096">4,096 ctx</option>
              <option :value="8192">8,192 ctx</option>
              <option :value="16384">16,384 ctx</option>
              <option :value="32768">32,768 ctx</option>
              <option :value="65536">65,536 ctx</option>
              <option :value="131072">131,072 ctx</option>
            </select>
          </div>

          <div v-if="simCompatibility" style="font-size: 12px">
            <p style="margin: 6px 0 10px">
              <span class="at-badge" :class="fitBadgeClass(simCompatibility.status)">{{ simCompatibility.status.toUpperCase() }}</span>
              <span style="margin-left: 8px">{{ simCompatibility.summary }}</span>
            </p>
            <div class="comp-split">
              <div class="comp-box">
                <div class="comp-title">{{ t('models.theoTitle', { ctx: simContextLen }) }}</div>
                <div class="mono">{{ t('models.weights') }}: {{ formatBytes(simCompatibility.theoretical_estimate?.weights_bytes) }}</div>
                <div class="mono">{{ t('models.kvCache') }}: {{ formatBytes(simCompatibility.theoretical_estimate?.kv_cache_bytes) }}</div>
                <div class="mono">{{ t('models.overhead') }}: {{ formatBytes(simCompatibility.theoretical_estimate?.runtime_overhead_bytes) }}</div>
                <div class="mono" style="margin-top: 4px; color: var(--accent-primary)">
                  <strong>{{ t('models.totalEst') }}: {{ formatBytes(simCompatibility.theoretical_estimate?.total_estimated_bytes) }}</strong>
                  ({{ t('models.ofCeiling', { pct: simCompatibility.theoretical_estimate?.utilization_of_ceiling_pct }) }})
                </div>
              </div>

              <div class="comp-box">
                <div class="comp-title">{{ t('models.obsTitle') }}</div>
                <template v-if="simCompatibility.observed_telemetry?.has_observed_data">
                  <div class="mono">{{ t('models.obsPeak') }}: <strong>{{ formatBytes(simCompatibility.observed_telemetry.peak_ollama_process_bytes) }}</strong></div>
                  <div class="mono">{{ t('models.obsTps') }}: <strong>{{ simCompatibility.observed_telemetry.median_output_tps }} tok/s</strong></div>
                  <div class="mono">{{ t('models.obsTtft') }}: <strong>{{ simCompatibility.observed_telemetry.median_ttft_ms }} ms</strong></div>
                </template>
                <div v-else style="color: var(--text-muted)">{{ simCompatibility.observed_telemetry?.note }}</div>
              </div>
            </div>
          </div>
        </div>

        <div class="at-panel">
          <h4 class="sec-h">{{ t('models.secHistory') }}</h4>
          <div v-if="(activeDetail.score_history || []).length === 0" style="color: var(--text-muted); font-size: 12px">
            {{ t('models.noScoreHistory') }}
          </div>
          <table v-else class="at-table">
            <thead><tr><th>Scenario</th><th>{{ t('common.mode') }}</th><th>MQS</th><th>LPS</th><th>Suitability</th></tr></thead>
            <tbody>
              <tr v-for="s in activeDetail.score_history.slice(0, 6)" :key="s.rec_id">
                <td>{{ s.scenario }}</td>
                <td class="mono">{{ s.eval_mode }}</td>
                <td class="mono">{{ s.mqs_score ?? 'N/A' }}<span v-if="s.mqs_is_partial">*</span></td>
                <td class="mono">{{ s.lps_score ?? 'N/A' }}</td>
                <td class="mono"><strong>{{ s.suitability_score ?? 'N/A' }}</strong></td>
              </tr>
            </tbody>
          </table>
        </div>

        <div class="at-panel" style="border-color: rgba(239,68,68,0.4)">
          <h4 class="sec-h" style="color: var(--status-danger)">{{ t('models.secDanger') }}</h4>
          <button class="danger-btn" @click="deleteTarget = activeDetail; deleteConfirmInput = ''">
            {{ t('models.deleteBtn') }}
          </button>
        </div>
      </div>
    </el-drawer>

    <el-dialog v-model="pullModalOpen" :title="t('models.pullDialogTitle')" width="440px">
      <p style="margin-top: 0; color: var(--text-secondary)">{{ t('models.pullDialogTip') }}</p>
      <input v-model="pullModelName" class="at-input" style="width: 100%" placeholder="qwen3:1.7b" />
      <template #footer>
        <button class="sec-btn" @click="pullModalOpen = false">{{ t('common.cancel') }}</button>
        <button class="primary-btn" style="margin-left: 8px" @click="submitPull">{{ t('models.startPull') }}</button>
      </template>
    </el-dialog>

    <el-dialog v-model="deleteTarget" :title="t('models.deleteDialogTitle')" width="460px">
      <div v-if="deleteTarget">
        <p style="color: var(--status-danger); margin-top: 0">
          {{ t('models.deleteDialogWarn', { name: deleteTarget.name }) }}
        </p>
        <input v-model="deleteConfirmInput" class="at-input mono" style="width: 100%" :placeholder="deleteTarget.name" />
      </div>
      <template #footer>
        <button class="sec-btn" @click="deleteTarget = null">{{ t('common.cancel') }}</button>
        <button
          class="danger-btn"
          style="margin-left: 8px"
          :disabled="!deleteTarget || deleteConfirmInput.trim() !== deleteTarget.name"
          @click="confirmDelete"
        >
          {{ t('models.permanentlyDelete') }}
        </button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.toolbar { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.at-input, .at-select {
  background: var(--bg-panel-elevated);
  border: 1px solid var(--border-subtle);
  color: var(--text-primary);
  border-radius: 4px;
  padding: 6px 10px;
  font-size: 12px;
}
.at-input { min-width: 240px; }
.chk-label { display: inline-flex; align-items: center; gap: 6px; font-size: 12px; color: var(--text-secondary); cursor: pointer; }
.primary-btn { background: var(--accent-primary); color: #fff; border: 1px solid var(--accent-primary); border-radius: 4px; padding: 6px 12px; font-size: 12px; cursor: pointer; }
.sec-btn, .mini-btn { background: var(--bg-panel-elevated); color: var(--text-primary); border: 1px solid var(--border-subtle); border-radius: 4px; padding: 6px 10px; font-size: 12px; cursor: pointer; }
.mini-btn { padding: 3px 8px; font-size: 11px; }
.danger-btn { background: var(--status-danger-bg); color: var(--status-danger); border: 1px solid var(--status-danger); border-radius: 4px; padding: 6px 12px; font-size: 12px; cursor: pointer; }
.danger-btn:disabled { opacity: 0.4; cursor: not-allowed; }
.empty-state { padding: 40px; text-align: center; color: var(--text-muted); }
.detail-body { display: flex; flex-direction: column; gap: 12px; }
.sec-h { margin: 0 0 10px; font-size: 13px; font-weight: 600; }
.kv-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 6px 12px; font-size: 12px; }
.kv-grid span { color: var(--text-muted); }
.comp-split { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
.comp-box { background: var(--bg-panel-elevated); border: 1px solid var(--border-subtle); border-radius: 5px; padding: 10px; display: flex; flex-direction: column; gap: 4px; }
.comp-title { font-weight: 600; margin-bottom: 4px; color: var(--text-secondary); }
</style>
