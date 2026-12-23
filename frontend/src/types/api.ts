export type AppMode = 'live' | 'demo'
export type SensorStatus = 'valid' | 'unavailable' | 'permission_denied' | 'read_error' | 'simulated'

export interface ApiEnvelope<T> {
  success: boolean
  request_id: string
  timestamp: string
  mode: AppMode
  data: T
  error: {
    code: string
    message: string
    recoverable: boolean
    remediation?: string
    details?: Record<string, unknown>
  } | null
}

export interface DeviceInfo {
  device_id: string
  hostname: string
  display_name: string
  model_identifier: string | null
  platform: string
  os_version: string
  architecture: string
  cpu: {
    model: string
    total_cores: number
    p_cores: number
    e_cores: number
  }
  gpu: {
    model: string
    vendor: string
    cores: number | null
    acceleration: string
    vram_bytes: number | null
    metal_max_working_set_bytes: number | null
  }
  memory_architecture: 'unified' | 'discrete'
  total_memory_bytes: number
  cooling_type: 'active' | 'passive'
}

export interface SensorReading {
  sensor_id: string
  sensor_name: string
  category: string
  sensor_source: string
  value: number | null
  unit: string
  timestamp: string
  status: SensorStatus
  note?: string | null
}

export interface HardwareSnapshot {
  device: DeviceInfo
  timestamp: string
  timestamp_ms: number
  collector_backend: string
  memory_breakdown: {
    total_bytes: number
    used_bytes: number
    available_bytes: number
    wired_bytes: number | null
    compressed_bytes: number | null
    swap_total_bytes: number | null
    swap_used_bytes: number | null
    ollama_process_bytes: number | null
    metal_max_working_set_bytes: number | null
  }
  summary: {
    cpu_utilization_pct: number | null
    gpu_utilization_pct: number | null
    memory_used_bytes: number
    memory_total_bytes: number
    memory_used_pct: number
    soc_temp_c: number | null
    cpu_temp_c: number | null
    gpu_temp_c: number | null
    package_power_w: number | null
    cpu_power_w: number | null
    gpu_power_w: number | null
    ane_power_w?: number | null
    dc_in_voltage_v?: number | null
    dc_in_current_a?: number | null
    p_core_freq_mhz?: number | null
    e_core_freq_mhz?: number | null
    gpu_freq_mhz?: number | null
    thermal_pressure: string
  }
  per_core_cpu_pct: number[]
  sensors: SensorReading[]
}

export interface ActiveTaskSummary {
  task_id: string
  task_type: string
  title: string
  model_name: string
  status: string
  completed_steps: number
  total_steps: number
  progress_percent: number
  current_step_label: string
  current_tps: number | null
  current_ttft_ms: number | null
  estimated_remaining_seconds: number | null
  is_eta_estimated: boolean
  error_message?: string | null
}

export interface SystemStatusPayload {
  app_version: string
  mode: AppMode
  device: DeviceInfo
  ollama: {
    connected: boolean
    host: string
    version: string | null
    total_models: number
    local_models: number
    error?: string
  }
  collector: {
    active: boolean
    backend: string
    native_binary_ready: boolean
    sample_interval_ms?: number
  }
  active_task: ActiveTaskSummary | null
  counts: {
    completed_benchmarks: number
    completed_performance_runs: number
  }
  scoring_profile: {
    profile_id: string
    version: string
    name: string
  } | null
}
