-- Atropine 1.0 Initial SQLite Schema (12 Core Tables + Schema Migrations)

CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    applied_at TEXT NOT NULL
);

-- 1. devices
CREATE TABLE IF NOT EXISTS devices (
    device_id TEXT PRIMARY KEY,
    hostname TEXT NOT NULL,
    display_name TEXT NOT NULL,
    model_identifier TEXT,
    platform TEXT NOT NULL,
    os_version TEXT NOT NULL,
    arch TEXT NOT NULL,
    cpu_model TEXT NOT NULL,
    cpu_total_cores INTEGER NOT NULL DEFAULT 0,
    cpu_p_cores INTEGER NOT NULL DEFAULT 0,
    cpu_e_cores INTEGER NOT NULL DEFAULT 0,
    gpu_model TEXT NOT NULL,
    gpu_vendor TEXT NOT NULL,
    gpu_cores INTEGER,
    acceleration_backend TEXT NOT NULL,
    memory_architecture TEXT NOT NULL, -- 'unified' | 'discrete'
    total_memory_bytes INTEGER NOT NULL DEFAULT 0,
    vram_bytes INTEGER,
    metal_max_working_set_bytes INTEGER,
    cooling_type TEXT NOT NULL DEFAULT 'active', -- 'active' | 'passive'
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- 2. hardware_sensors
CREATE TABLE IF NOT EXISTS hardware_sensors (
    device_id TEXT NOT NULL,
    sensor_id TEXT NOT NULL,
    sensor_name TEXT NOT NULL,
    category TEXT NOT NULL,
    unit TEXT NOT NULL,
    sensor_source TEXT NOT NULL,
    first_seen_at TEXT NOT NULL,
    PRIMARY KEY (device_id, sensor_id),
    FOREIGN KEY (device_id) REFERENCES devices(device_id)
);

-- 3. sensor_samples
CREATE TABLE IF NOT EXISTS sensor_samples (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id TEXT NOT NULL,
    sensor_id TEXT NOT NULL,
    timestamp_ms INTEGER NOT NULL,
    value REAL,
    status TEXT NOT NULL, -- 'valid' | 'unavailable' | 'permission_denied' | 'read_error' | 'simulated'
    task_run_id TEXT,
    note TEXT
);

CREATE INDEX IF NOT EXISTS idx_sensor_samples_dev_sensor_time
    ON sensor_samples(device_id, sensor_id, timestamp_ms);
CREATE INDEX IF NOT EXISTS idx_sensor_samples_task
    ON sensor_samples(task_run_id, sensor_id, timestamp_ms);
CREATE INDEX IF NOT EXISTS idx_sensor_samples_time
    ON sensor_samples(timestamp_ms);

-- 4. models
CREATE TABLE IF NOT EXISTS models (
    model_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    tag TEXT NOT NULL,
    digest TEXT,
    source TEXT NOT NULL DEFAULT 'ollama',
    is_cloud_remote INTEGER NOT NULL DEFAULT 0,
    family TEXT,
    parameter_size TEXT,
    parameter_count_est REAL,
    quantization TEXT,
    format TEXT,
    file_size_bytes INTEGER NOT NULL DEFAULT 0,
    context_length_default INTEGER NOT NULL DEFAULT 4096,
    modelfile_raw TEXT,
    template_raw TEXT,
    license_text TEXT,
    is_available INTEGER NOT NULL DEFAULT 1,
    discovered_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- 5. datasets
CREATE TABLE IF NOT EXISTS datasets (
    dataset_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    domain TEXT NOT NULL, -- 'knowledge' | 'reasoning' | 'instruction' | 'coding' | 'chinese'
    framework TEXT NOT NULL, -- 'lm_eval' | 'official_verifier' | 'custom'
    version TEXT NOT NULL,
    release_tag TEXT NOT NULL,
    metric_name TEXT NOT NULL,
    license TEXT NOT NULL,
    sha256 TEXT,
    total_items INTEGER NOT NULL DEFAULT 0,
    quick_subset_size INTEGER NOT NULL DEFAULT 0,
    standard_subset_size INTEGER NOT NULL DEFAULT 0,
    local_path TEXT,
    is_ready INTEGER NOT NULL DEFAULT 0,
    description TEXT,
    verified_at TEXT
);

-- 6. benchmark_runs
CREATE TABLE IF NOT EXISTS benchmark_runs (
    run_id TEXT PRIMARY KEY,
    device_id TEXT NOT NULL,
    model_id TEXT NOT NULL,
    model_name TEXT NOT NULL,
    model_digest TEXT,
    mode TEXT NOT NULL, -- 'quick' | 'standard' | 'full'
    execution_mode TEXT NOT NULL DEFAULT 'native', -- 'native' | 'controlled'
    inference_backend TEXT NOT NULL DEFAULT 'ollama',
    acceleration TEXT NOT NULL,
    generation_params_json TEXT NOT NULL,
    datasets_requested_json TEXT NOT NULL,
    status TEXT NOT NULL, -- 'queued' | 'running' | 'paused' | 'completed' | 'failed' | 'cancelled'
    started_at TEXT,
    finished_at TEXT,
    completion_ratio REAL NOT NULL DEFAULT 0.0,
    is_official_comparable INTEGER NOT NULL DEFAULT 0,
    error_message TEXT,
    notes TEXT,
    FOREIGN KEY (device_id) REFERENCES devices(device_id)
);

CREATE INDEX IF NOT EXISTS idx_benchmark_runs_model_device
    ON benchmark_runs(model_id, device_id, status);

-- 7. benchmark_results
CREATE TABLE IF NOT EXISTS benchmark_results (
    result_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    dataset_id TEXT NOT NULL,
    dataset_version TEXT NOT NULL,
    domain TEXT NOT NULL,
    mode TEXT NOT NULL,
    metric_name TEXT NOT NULL,
    raw_score REAL NOT NULL,
    normalized_score REAL NOT NULL,
    ci_lower REAL,
    ci_upper REAL,
    stderr REAL,
    questions_total INTEGER NOT NULL,
    questions_completed INTEGER NOT NULL,
    avg_tps REAL,
    avg_ttft_ms REAL,
    raw_artifacts_path TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (run_id) REFERENCES benchmark_runs(run_id)
);

CREATE INDEX IF NOT EXISTS idx_benchmark_results_run
    ON benchmark_results(run_id, dataset_id);

-- 8. performance_runs
CREATE TABLE IF NOT EXISTS performance_runs (
    perf_run_id TEXT PRIMARY KEY,
    device_id TEXT NOT NULL,
    model_id TEXT NOT NULL,
    model_name TEXT NOT NULL,
    model_digest TEXT,
    quantization TEXT,
    execution_mode TEXT NOT NULL, -- 'native' | 'controlled'
    inference_backend TEXT NOT NULL DEFAULT 'ollama',
    acceleration TEXT NOT NULL,
    context_length INTEGER NOT NULL,
    prompt_text TEXT NOT NULL,
    prompt_tokens_target INTEGER NOT NULL,
    output_tokens_target INTEGER NOT NULL,
    generation_params_json TEXT NOT NULL,
    warmup_iterations INTEGER NOT NULL,
    test_iterations INTEGER NOT NULL,
    status TEXT NOT NULL,
    started_at TEXT,
    finished_at TEXT,
    load_time_ms REAL,
    ttft_median_ms REAL,
    ttft_mean_ms REAL,
    ttft_std_ms REAL,
    prompt_tps_median REAL,
    prompt_tps_mean REAL,
    output_tps_median REAL,
    output_tps_mean REAL,
    output_tps_std REAL,
    total_gen_time_median_ms REAL,
    peak_memory_bytes INTEGER,
    avg_memory_bytes INTEGER,
    peak_ollama_memory_bytes INTEGER,
    avg_cpu_util_pct REAL,
    avg_gpu_util_pct REAL,
    peak_temp_c REAL,
    avg_temp_c REAL,
    peak_power_w REAL,
    avg_power_w REAL,
    thermal_pressure_max TEXT,
    swap_used_peak_bytes INTEGER,
    energy_joules REAL,
    tps_degradation_pct REAL,
    thermal_throttle_detected INTEGER NOT NULL DEFAULT 0,
    error_message TEXT,
    FOREIGN KEY (device_id) REFERENCES devices(device_id)
);

CREATE INDEX IF NOT EXISTS idx_performance_runs_model_device
    ON performance_runs(model_id, device_id, status);

-- 9. performance_samples
CREATE TABLE IF NOT EXISTS performance_samples (
    sample_id INTEGER PRIMARY KEY AUTOINCREMENT,
    perf_run_id TEXT NOT NULL,
    iteration_index INTEGER NOT NULL,
    is_warmup INTEGER NOT NULL DEFAULT 0,
    prompt_tokens INTEGER NOT NULL,
    output_tokens INTEGER NOT NULL,
    load_duration_ms REAL NOT NULL,
    ttft_ms REAL NOT NULL,
    prompt_tps REAL NOT NULL,
    output_tps REAL NOT NULL,
    total_duration_ms REAL NOT NULL,
    ollama_memory_bytes INTEGER,
    temp_c REAL,
    power_w REAL,
    thermal_state TEXT,
    started_at TEXT NOT NULL,
    finished_at TEXT NOT NULL,
    FOREIGN KEY (perf_run_id) REFERENCES performance_runs(perf_run_id)
);

-- 10. scoring_profiles
CREATE TABLE IF NOT EXISTS scoring_profiles (
    profile_id TEXT PRIMARY KEY,
    version TEXT NOT NULL,
    name TEXT NOT NULL,
    mqs_config_json TEXT NOT NULL,
    lps_config_json TEXT NOT NULL,
    scenarios_config_json TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

-- 11. recommendations
CREATE TABLE IF NOT EXISTS recommendations (
    rec_id TEXT PRIMARY KEY,
    device_id TEXT NOT NULL,
    scoring_profile_id TEXT NOT NULL,
    scoring_version TEXT NOT NULL,
    scenario TEXT NOT NULL,
    model_id TEXT NOT NULL,
    model_name TEXT NOT NULL,
    eval_mode TEXT NOT NULL,
    benchmark_run_id TEXT,
    perf_run_id TEXT,
    mqs_score REAL,
    mqs_is_partial INTEGER NOT NULL DEFAULT 1,
    mqs_domains_completed INTEGER NOT NULL DEFAULT 0,
    mqs_domains_total INTEGER NOT NULL DEFAULT 5,
    domain_scores_json TEXT NOT NULL,
    lps_score REAL,
    lps_dimensions_json TEXT NOT NULL,
    suitability_score REAL,
    ci_margin REAL,
    trace_json TEXT NOT NULL,
    deployment_advice_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (device_id) REFERENCES devices(device_id),
    FOREIGN KEY (scoring_profile_id) REFERENCES scoring_profiles(profile_id)
);

-- 12. reports
CREATE TABLE IF NOT EXISTS reports (
    report_id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    device_id TEXT NOT NULL,
    model_id TEXT NOT NULL,
    model_name TEXT NOT NULL,
    benchmark_run_id TEXT,
    perf_run_id TEXT,
    scoring_profile_id TEXT NOT NULL,
    report_payload_json TEXT NOT NULL,
    integrity_check_json TEXT NOT NULL,
    limitations_text TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (device_id) REFERENCES devices(device_id)
);
