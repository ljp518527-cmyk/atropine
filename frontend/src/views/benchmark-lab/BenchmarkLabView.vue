<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import { apiGet, apiPost, formatBytes, formatMetric } from '@/services/api'
import { useSystemStore } from '@/stores/systemStore'
import { useI18n } from '@/i18n'
import type { HardwareSnapshot } from '@/types/api'

const route = useRoute()
const sys = useSystemStore()
const { t } = useI18n()

const labTab = ref<'capability' | 'performance' | 'datasets'>('capability')
const models = ref<any[]>([])
const datasets = ref<any[]>([])
const benchmarkRuns = ref<any[]>([])
const perfRuns = ref<any[]>([])
const liveHw = ref<HardwareSnapshot | null>(null)

const selectedModels = ref<string[]>([])
const selectedDatasets = ref<string[]>(['ifeval', 'mmlu_pro', 'math_500'])
const evalMode = ref<'quick' | 'standard' | 'full'>('quick')
const execMode = ref<'native' | 'controlled'>('native')
const temperature = ref(0.0)
const numCtx = ref(4096)
const numPredict = ref(512)
const estimateInfo = ref<any | null>(null)

const perfModel = ref('')
const perfExecMode = ref<'native' | 'controlled'>('controlled')
const perfPreset = ref<'short_128' | 'medium_512'>('medium_512')
const perfCtx = ref(4096)
const perfOutTokens = ref(128)
const perfWarmups = ref(1)
const perfIterations = ref(3)
const perfColdLoad = ref(true)

const importOpen = ref(false)
const customId = ref('')
const customName = ref('')
const customDomain = ref('instruction')
const customJsonText = ref('[\n  {"question": "2 + 2 = ?", "answer": "4"}\n]')

const inspectOpen = ref(false)
const inspectedRun = ref<any | null>(null)

let taskEs: EventSource | null = null
let hwEs: EventSource | null = null

async function loadAll() {
  const [mRes, dsRes, bmRes, pfRes, hwRes] = await Promise.all([
    apiGet<any>('/models'),
    apiGet<any>('/datasets'),
    apiGet<any>('/benchmarks/runs'),
    apiGet<any>('/performance/runs'),
    apiGet<HardwareSnapshot>('/hardware/snapshot')
  ])
  models.value = (mRes.models || []).filter((m: any) => !m.is_cloud_remote)
  datasets.value = dsRes.datasets || []
  benchmarkRuns.value = bmRes.runs || []
  perfRuns.value = pfRes.runs || []
  liveHw.value = hwRes

  if (route.query.models) {
    selectedModels.value = String(route.query.models).split(',').filter(Boolean)
  } else if (selectedModels.value.length === 0 && models.value.length > 0) {
    selectedModels.value = [models.value[models.value.length - 1].name]
  }
  if (!perfModel.value && models.value.length > 0) {
    perfModel.value = models.value[models.value.length - 1].name
  }
  await refreshEstimate()
}

async function refreshEstimate() {
  if (selectedModels.value.length === 0 || selectedDatasets.value.length === 0) {
    estimateInfo.value = null
    return
  }
  estimateInfo.value = await apiPost<any>('/benchmarks/estimate', {
    model_names: selectedModels.value,
    dataset_ids: selectedDatasets.value,
    mode: evalMode.value
  })
}

watch([selectedModels, selectedDatasets, evalMode], () => refreshEstimate(), { deep: true })

function subscribeStreams() {
  taskEs?.close()
  hwEs?.close()
  if (sys.mode === 'demo') return

  taskEs = new EventSource('/api/v1/stream/tasks')
  taskEs.addEventListener('task_update', (ev) => {
    try {
      const data = JSON.parse((ev as MessageEvent).data)
      sys.activeTask = ['running', 'paused', 'queued'].includes(data.status) ? data : null
      if (['completed', 'failed', 'cancelled'].includes(data.status)) loadAll()
    } catch {
      // ignore
    }
  })

  hwEs = new EventSource('/api/v1/stream/hardware')
  hwEs.addEventListener('hardware_tick', (ev) => {
    try {
      liveHw.value = JSON.parse((ev as MessageEvent).data) as HardwareSnapshot
    } catch {
      // ignore
    }
  })
}

onMounted(() => {
  loadAll()
  subscribeStreams()
})

onBeforeUnmount(() => {
  taskEs?.close()
  hwEs?.close()
})

async function startBenchmark() {
  try {
    await apiPost('/benchmarks/runs', {
      model_names: selectedModels.value,
      dataset_ids: selectedDatasets.value,
      mode: evalMode.value,
      execution_mode: execMode.value,
      generation_params: { temperature: temperature.value, num_ctx: numCtx.value, num_predict: numPredict.value }
    })
    ElMessage.success(t('lab.launchCap'))
    await loadAll()
  } catch (e: any) {
    ElMessage.error(e.message)
  }
}

async function startPerfTest() {
  try {
    await apiPost('/performance/runs', {
      model_name: perfModel.value,
      execution_mode: perfExecMode.value,
      prompt_preset: perfPreset.value,
      context_length: perfCtx.value,
      output_tokens_target: perfOutTokens.value,
      warmup_iterations: perfWarmups.value,
      test_iterations: perfIterations.value,
      measure_cold_load: perfColdLoad.value
    })
    ElMessage.success(t('lab.launchPerf'))
    await loadAll()
  } catch (e: any) {
    ElMessage.error(e.message)
  }
}

async function controlActiveTask(action: 'pause' | 'resume' | 'cancel') {
  if (!sys.activeTask) return
  try {
    await apiPost(`/benchmarks/runs/${sys.activeTask.task_id}/${action}`)
  } catch (e: any) {
    ElMessage.error(e.message)
  }
}

async function downloadDataset(dsId: string) {
  try {
    ElMessage.info(`${dsId}...`)
    await apiPost('/datasets/download', { dataset_id: dsId })
    ElMessage.success(`${dsId} ✓`)
    await loadAll()
  } catch (e: any) {
    ElMessage.error(e.message)
  }
}

async function submitCustomDataset() {
  try {
    const items = JSON.parse(customJsonText.value)
    await apiPost('/datasets/import', {
      dataset_id: customId.value,
      name: customName.value || customId.value,
      domain: customDomain.value,
      items
    })
    ElMessage.success('OK')
    importOpen.value = false
    await loadAll()
  } catch (e: any) {
    ElMessage.error(e.message)
  }
}

async function inspectBenchmarkRun(runId: string) {
  inspectedRun.value = await apiGet<any>(`/benchmarks/runs/${runId}`)
  inspectOpen.value = true
}

const activeTask = computed(() => sys.activeTask)
</script>

<template>
  <div>
    <div class="at-page-header">
      <div>
        <h1 class="at-page-title">{{ t('lab.title') }}</h1>
        <p class="at-page-subtitle">{{ t('lab.subtitle') }}</p>
      </div>
      <div class="subtabs" style="margin: 0; border: none; padding: 0">
        <button class="subtab-btn" :class="{ active: labTab === 'capability' }" @click="labTab = 'capability'">{{ t('lab.tabCapability') }}</button>
        <button class="subtab-btn" :class="{ active: labTab === 'performance' }" @click="labTab = 'performance'">{{ t('lab.tabPerformance') }}</button>
        <button class="subtab-btn" :class="{ active: labTab === 'datasets' }" @click="labTab = 'datasets'">{{ t('lab.tabDatasets', { n: datasets.length }) }}</button>
      </div>
    </div>

    <div v-if="activeTask" class="at-panel live-console">
      <div class="at-panel-header">
        <div>
          <span class="at-badge warn mono">{{ activeTask.status.toUpperCase() }}</span>
          <strong style="margin-left: 8px; font-size: 14px">{{ activeTask.title }}</strong>
          <span style="margin-left: 10px; color: var(--text-secondary)" class="mono">{{ activeTask.current_step_label }}</span>
        </div>
        <div style="display: flex; gap: 6px">
          <button v-if="activeTask.status === 'running'" class="sec-btn" @click="controlActiveTask('pause')">⏸ {{ t('lab.pause') }}</button>
          <button v-if="activeTask.status === 'paused'" class="primary-btn" @click="controlActiveTask('resume')">▶ {{ t('lab.resume') }}</button>
          <button class="danger-btn" @click="controlActiveTask('cancel')">✕ {{ t('common.cancel') }}</button>
        </div>
      </div>

      <div class="prog-track"><div class="prog-fill" :style="{ width: `${activeTask.progress_percent}%` }"></div></div>

      <div class="live-metrics mono">
        <span>{{ t('lab.progress') }}: <strong>{{ activeTask.completed_steps }} / {{ activeTask.total_steps }}</strong> ({{ activeTask.progress_percent }}%)</span>
        <span>{{ t('lab.currentTps') }}: <strong>{{ formatMetric(activeTask.current_tps, 'tok/s') }}</strong></span>
        <span>TTFT: <strong>{{ formatMetric(activeTask.current_ttft_ms, 'ms', 0) }}</strong></span>
        <span>SoC: <strong>{{ formatMetric(liveHw?.summary.soc_temp_c, '°C') }}</strong></span>
        <span>Power: <strong>{{ formatMetric(liveHw?.summary.package_power_w, 'W', 2) }}</strong></span>
        <span>
          {{ t('lab.remaining') }}: <strong>{{ activeTask.estimated_remaining_seconds !== null ? `${activeTask.estimated_remaining_seconds}s` : '--' }}</strong>
          <em style="color: var(--status-warn)"> [{{ t('common.estimated') }}]</em>
        </span>
      </div>
    </div>

    <div v-if="labTab === 'capability'" class="lab-grid">
      <div class="at-panel">
        <h3 class="at-panel-title" style="margin-bottom: 12px">{{ t('lab.capConfigTitle') }}</h3>

        <div class="step-block">
          <div class="step-lbl">{{ t('lab.step1') }}</div>
          <div class="chip-wrap">
            <label v-for="m in models" :key="m.model_id" class="chip" :class="{ on: selectedModels.includes(m.name) }">
              <input type="checkbox" :value="m.name" v-model="selectedModels" hidden />
              <span class="mono">{{ m.name }}</span>
              <span class="muted">({{ m.parameter_size }})</span>
            </label>
          </div>
        </div>

        <div class="step-block">
          <div class="step-lbl">{{ t('lab.step2') }}</div>
          <div class="chip-wrap">
            <label v-for="ds in datasets" :key="ds.dataset_id" class="chip" :class="{ on: selectedDatasets.includes(ds.dataset_id) }">
              <input type="checkbox" :value="ds.dataset_id" v-model="selectedDatasets" hidden />
              <span>{{ ds.dataset_id }}</span>
              <span class="at-badge neutral">{{ ds.domain }}</span>
              <span v-if="ds.is_ready" style="color: var(--status-ok)">✓</span>
            </label>
          </div>
        </div>

        <div class="step-block">
          <div class="step-lbl">{{ t('lab.step3') }}</div>
          <div class="mode-cards">
            <div class="mode-card" :class="{ on: evalMode === 'quick' }" @click="evalMode = 'quick'">
              <strong>{{ t('lab.modeQuick') }}</strong>
              <span>{{ t('lab.modeQuickDesc') }}</span>
            </div>
            <div class="mode-card" :class="{ on: evalMode === 'standard' }" @click="evalMode = 'standard'">
              <strong>{{ t('lab.modeStd') }}</strong>
              <span>{{ t('lab.modeStdDesc') }}</span>
            </div>
            <div class="mode-card" :class="{ on: evalMode === 'full' }" @click="evalMode = 'full'">
              <strong>{{ t('lab.modeFull') }}</strong>
              <span>{{ t('lab.modeFullDesc') }}</span>
            </div>
          </div>
        </div>

        <div class="step-block">
          <div class="step-lbl">{{ t('lab.step4') }}</div>
          <div class="form-row">
            <label>{{ t('lab.execMode') }}
              <select v-model="execMode" class="at-select">
                <option value="native">{{ t('lab.execNative') }}</option>
                <option value="controlled">{{ t('lab.execControlled') }}</option>
              </select>
            </label>
            <label>{{ t('lab.temperature') }}
              <input type="number" step="0.1" min="0" max="1" v-model.number="temperature" class="at-input mono" />
            </label>
            <label>{{ t('lab.ctxWindow') }}
              <select v-model.number="numCtx" class="at-select mono">
                <option :value="2048">2048</option>
                <option :value="4096">4096</option>
                <option :value="8192">8192</option>
              </select>
            </label>
            <label>{{ t('lab.maxTokens') }}
              <input type="number" step="128" min="128" max="4096" v-model.number="numPredict" class="at-input mono" />
            </label>
          </div>
        </div>

        <div class="step-block est-box" v-if="estimateInfo">
          <div class="step-lbl">{{ t('lab.step5') }} <span class="at-badge warn">[{{ t('common.estimated') }}]</span></div>
          <div class="mono" style="font-size: 12px">
            {{ estimateInfo.models_count }} × {{ estimateInfo.total_questions_per_model }} = <strong>{{ estimateInfo.total_inferences }}</strong>
            · ~<strong>{{ Math.ceil(estimateInfo.estimated_duration_seconds / 60) }} min ({{ estimateInfo.estimated_duration_seconds }}s)</strong>
          </div>
          <div style="font-size: 11.5px; color: var(--status-warn); margin-top: 4px">{{ estimateInfo.notice }}</div>
        </div>

        <button
          class="primary-btn"
          style="width: 100%; padding: 10px; font-weight: 600"
          :disabled="selectedModels.length === 0 || selectedDatasets.length === 0"
          @click="startBenchmark"
        >
          ▶ {{ t('lab.launchCap') }}
        </button>
      </div>

      <div class="at-panel">
        <div class="at-panel-header">
          <h3 class="at-panel-title">{{ t('lab.capHistoryTitle') }}</h3>
          <button class="sec-btn" @click="loadAll">↻</button>
        </div>
        <div v-if="benchmarkRuns.length === 0" style="padding: 32px; text-align: center; color: var(--text-muted)">{{ t('lab.capEmpty') }}</div>
        <table v-else class="at-table">
          <thead>
            <tr>
              <th>{{ t('common.model') }}</th>
              <th>{{ t('common.mode') }}</th>
              <th>{{ t('common.status') }}</th>
              <th>{{ t('lab.colScores') }}</th>
              <th>{{ t('common.actions') }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in benchmarkRuns" :key="r.run_id">
              <td class="mono"><strong>{{ r.model_name }}</strong></td>
              <td><span class="at-badge" :class="r.mode === 'quick' ? 'warn' : 'ok'">{{ r.mode.toUpperCase() }}</span></td>
              <td><span class="at-badge" :class="r.status === 'completed' ? 'ok' : r.status === 'failed' ? 'danger' : 'warn'">{{ r.status }}</span></td>
              <td class="mono">
                <div v-for="res in r.results || []" :key="res.result_id">
                  {{ res.dataset_id }}: <strong>{{ res.normalized_score }}</strong>
                  <span style="color: var(--text-muted)">(±{{ res.stderr ?? '--' }}, {{ res.questions_completed }}/{{ res.questions_total }})</span>
                </div>
              </td>
              <td><button class="sec-btn" @click="inspectBenchmarkRun(r.run_id)">{{ t('lab.rawTrace') }}</button></td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <div v-else-if="labTab === 'performance'" class="lab-grid">
      <div class="at-panel">
        <h3 class="at-panel-title" style="margin-bottom: 12px">{{ t('lab.perfTitle') }}</h3>
        <div class="form-col">
          <label>{{ t('lab.targetModel') }}
            <select v-model="perfModel" class="at-select mono">
              <option v-for="m in models" :key="m.name" :value="m.name">{{ m.name }} ({{ m.parameter_size }} · {{ m.quantization }})</option>
            </select>
          </label>
          <label>{{ t('lab.protocolMode') }}
            <select v-model="perfExecMode" class="at-select">
              <option value="controlled">{{ t('lab.execControlled') }}</option>
              <option value="native">{{ t('lab.execNative') }}</option>
            </select>
          </label>
          <div class="form-row">
            <label>{{ t('lab.warmups') }}
              <input type="number" min="1" max="5" v-model.number="perfWarmups" class="at-input mono" />
            </label>
            <label>{{ t('lab.formalRuns') }}
              <input type="number" min="2" max="10" v-model.number="perfIterations" class="at-input mono" />
            </label>
          </div>
          <div class="form-row" v-if="perfExecMode === 'native'">
            <label>{{ t('lab.ctxWindow') }}
              <select v-model.number="perfCtx" class="at-select mono">
                <option :value="2048">2048</option>
                <option :value="4096">4096</option>
                <option :value="8192">8192</option>
                <option :value="16384">16384</option>
              </select>
            </label>
            <label>{{ t('lab.targetOutTokens') }}
              <input type="number" min="64" max="1024" step="64" v-model.number="perfOutTokens" class="at-input mono" />
            </label>
          </div>
          <label style="display: flex; align-items: center; gap: 8px; cursor: pointer">
            <input type="checkbox" v-model="perfColdLoad" />
            {{ t('lab.coldLoadLabel') }}
          </label>
          <button class="primary-btn" style="padding: 10px; font-weight: 600" @click="startPerfTest">
            ⚡ {{ t('lab.launchPerf') }}
          </button>
        </div>
      </div>

      <div class="at-panel">
        <div class="at-panel-header">
          <h3 class="at-panel-title">{{ t('lab.perfHistoryTitle') }}</h3>
          <button class="sec-btn" @click="loadAll">↻</button>
        </div>
        <table class="at-table">
          <thead>
            <tr>
              <th>{{ t('common.model') }}</th>
              <th>{{ t('common.mode') }}</th>
              <th>{{ t('lab.colLoad') }}</th>
              <th>{{ t('lab.colTtft') }}</th>
              <th>{{ t('lab.colTpsMed') }}</th>
              <th>{{ t('lab.colPeakMem') }}</th>
              <th>{{ t('lab.colThermal') }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="p in perfRuns" :key="p.perf_run_id">
              <td class="mono"><strong>{{ p.model_name }}</strong></td>
              <td><span class="at-badge neutral">{{ p.execution_mode }}</span></td>
              <td class="mono">{{ formatMetric(p.load_time_ms, 'ms', 0) }}</td>
              <td class="mono">{{ formatMetric(p.ttft_median_ms, 'ms', 1) }}</td>
              <td class="mono">
                <strong>{{ formatMetric(p.output_tps_median, 't/s', 2) }}</strong>
                <span style="color: var(--text-muted)"> ±{{ formatMetric(p.output_tps_std, '', 2) }}</span>
              </td>
              <td class="mono">{{ formatBytes(p.peak_ollama_memory_bytes || p.peak_memory_bytes) }}</td>
              <td class="mono">
                {{ formatMetric(p.peak_temp_c, '°C', 1) }} · {{ formatMetric(p.avg_power_w, 'W', 2) }} ·
                <span :style="{ color: (p.tps_degradation_pct || 0) >= 15 ? 'var(--status-danger)' : 'var(--status-ok)' }">
                  -{{ formatMetric(p.tps_degradation_pct, '%', 1) }}
                </span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <div v-else-if="labTab === 'datasets'" class="at-panel">
      <div class="at-panel-header">
        <h3 class="at-panel-title">{{ t('lab.dsTitle') }}</h3>
        <button class="sec-btn" @click="importOpen = true">+ {{ t('lab.importCustom') }}</button>
      </div>
      <table class="at-table">
        <thead>
          <tr>
            <th>{{ t('lab.colDataset') }}</th>
            <th>{{ t('lab.colDomain') }}</th>
            <th>{{ t('lab.colVersion') }}</th>
            <th>{{ t('lab.colLicense') }}</th>
            <th>{{ t('lab.colSubsets') }}</th>
            <th>{{ t('lab.colSha') }}</th>
            <th>{{ t('common.actions') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="d in datasets" :key="d.dataset_id">
            <td>
              <strong>{{ d.name }}</strong>
              <div style="font-size: 11px; color: var(--text-muted)">{{ d.description }}</div>
            </td>
            <td><span class="at-badge neutral">{{ d.domain }}</span></td>
            <td class="mono">{{ d.version }} ({{ d.release_tag }})</td>
            <td style="font-size: 11.5px">{{ d.license }}</td>
            <td class="mono">{{ d.quick_subset_size }} / {{ d.standard_subset_size }} / {{ d.total_items }}</td>
            <td class="mono" style="font-size: 11px">
              <span v-if="d.is_ready && d.sha256" class="at-badge ok" :title="d.sha256">✓ {{ d.sha256.slice(0, 12) }}...</span>
              <span v-else class="at-badge warn">{{ t('lab.notCached') }}</span>
            </td>
            <td>
              <button v-if="!d.is_ready" class="sec-btn" @click="downloadDataset(d.dataset_id)">{{ t('lab.download') }}</button>
              <span v-else class="mono" style="color: var(--status-ok)">{{ t('lab.ready') }}</span>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <el-drawer v-model="inspectOpen" :title="t('lab.drawerTitle')" size="640px">
      <div v-if="inspectedRun">
        <p class="mono" style="margin-top: 0">
          {{ inspectedRun.run_id }} · <strong>{{ inspectedRun.model_name }}</strong> · {{ inspectedRun.mode }}
        </p>
        <div v-for="res in inspectedRun.results || []" :key="res.result_id" class="at-panel" style="margin-bottom: 12px">
          <h4 style="margin: 0 0 8px">{{ res.dataset_id }} (v{{ res.dataset_version }}) — {{ res.normalized_score }} ±{{ res.stderr }}</h4>
          <div v-for="item in (res.sample_items || []).slice(0, 10)" :key="item.item_id" class="raw-item">
            <div class="mono" style="display: flex; justify-content: space-between; font-size: 11px">
              <strong>{{ item.item_id }}</strong>
              <span :style="{ color: item.grade?.is_correct ? 'var(--status-ok)' : 'var(--status-danger)' }">
                {{ item.grade?.is_correct ? '✓ PASS' : '✕ FAIL' }} ({{ item.telemetry?.output_tps }} tok/s)
              </span>
            </div>
            <div class="raw-q">Q: {{ item.prompt.slice(0, 180) }}...</div>
            <div class="raw-a mono">A: {{ item.response.slice(0, 220) }}</div>
          </div>
        </div>
      </div>
    </el-drawer>

    <el-dialog v-model="importOpen" :title="t('lab.importDialogTitle')" width="520px">
      <div class="form-col">
        <label>{{ t('lab.dsSlug') }} <input v-model="customId" class="at-input" placeholder="media_summary_zh" /></label>
        <label>{{ t('lab.dsDisplayName') }} <input v-model="customName" class="at-input" /></label>
        <label>{{ t('lab.colDomain') }}
          <select v-model="customDomain" class="at-select">
            <option value="instruction">instruction</option>
            <option value="knowledge">knowledge</option>
            <option value="chinese">chinese</option>
          </select>
        </label>
        <label>{{ t('lab.dsItemsJson') }}
          <textarea v-model="customJsonText" rows="6" class="at-input mono" style="width: 100%"></textarea>
        </label>
      </div>
      <template #footer>
        <button class="sec-btn" @click="importOpen = false">{{ t('common.cancel') }}</button>
        <button class="primary-btn" style="margin-left: 8px" @click="submitCustomDataset">{{ t('lab.importBtn') }}</button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.subtabs { display: flex; gap: 6px; }
.subtab-btn { background: var(--bg-panel); border: 1px solid var(--border-subtle); color: var(--text-secondary); padding: 6px 12px; border-radius: 5px; font-size: 12px; cursor: pointer; }
.subtab-btn.active { background: var(--accent-soft); color: var(--text-primary); border-color: var(--accent-primary); }
.live-console { margin-bottom: 14px; border-color: var(--status-warn); }
.prog-track { height: 8px; background: var(--bg-canvas); border-radius: 4px; overflow: hidden; margin-bottom: 8px; }
.prog-fill { height: 100%; background: var(--accent-primary); transition: width 0.3s ease; }
.live-metrics { display: flex; flex-wrap: wrap; gap: 16px; font-size: 12px; color: var(--text-secondary); }
.lab-grid { display: grid; grid-template-columns: 1.05fr 1fr; gap: 14px; }
.step-block { margin-bottom: 14px; }
.step-lbl { font-size: 12px; font-weight: 600; color: var(--text-secondary); margin-bottom: 6px; }
.chip-wrap { display: flex; flex-wrap: wrap; gap: 6px; }
.chip { display: inline-flex; align-items: center; gap: 6px; padding: 5px 10px; border-radius: 5px; background: var(--bg-panel-elevated); border: 1px solid var(--border-subtle); font-size: 12px; cursor: pointer; }
.chip.on { background: var(--accent-soft); border-color: var(--accent-primary); }
.muted { color: var(--text-muted); font-size: 11px; }
.mode-cards { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; }
.mode-card { background: var(--bg-panel-elevated); border: 1px solid var(--border-subtle); border-radius: 5px; padding: 8px 10px; cursor: pointer; display: flex; flex-direction: column; gap: 4px; font-size: 11.5px; }
.mode-card.on { background: var(--accent-soft); border-color: var(--accent-primary); }
.mode-card span { color: var(--text-muted); }
.form-row { display: grid; grid-template-columns: repeat(auto-fit, minmax(130px, 1fr)); gap: 8px; }
.form-col { display: flex; flex-direction: column; gap: 10px; }
.form-row label, .form-col label { display: flex; flex-direction: column; gap: 4px; font-size: 11.5px; color: var(--text-secondary); }
.at-input, .at-select { background: var(--bg-panel-elevated); border: 1px solid var(--border-subtle); color: var(--text-primary); border-radius: 4px; padding: 6px 8px; font-size: 12px; }
.est-box { background: var(--bg-panel-elevated); border: 1px solid var(--border-subtle); border-radius: 5px; padding: 10px 12px; }
.primary-btn { background: var(--accent-primary); color: #fff; border: 1px solid var(--accent-primary); border-radius: 5px; padding: 6px 12px; font-size: 12px; cursor: pointer; }
.primary-btn:disabled { opacity: 0.45; cursor: not-allowed; }
.sec-btn { background: var(--bg-panel-elevated); color: var(--text-primary); border: 1px solid var(--border-subtle); border-radius: 4px; padding: 5px 10px; font-size: 12px; cursor: pointer; }
.danger-btn { background: var(--status-danger-bg); color: var(--status-danger); border: 1px solid var(--status-danger); border-radius: 4px; padding: 5px 10px; font-size: 12px; cursor: pointer; }
.raw-item { border-top: 1px solid var(--border-subtle); padding: 8px 0; font-size: 12px; }
.raw-q { color: var(--text-secondary); margin: 4px 0; }
.raw-a { background: var(--bg-panel-elevated); padding: 6px 8px; border-radius: 4px; font-size: 11px; white-space: pre-wrap; }
@media (max-width: 1120px) { .lab-grid { grid-template-columns: 1fr; } }
</style>
