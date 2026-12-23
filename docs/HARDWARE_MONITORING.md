# Atropine 1.0 — 硬件监控体系与本机 Apple M4 实测传感器可用性报告 (`HARDWARE_MONITORING.md`)

**交付阶段：** Phase 2  
**实测设备：** Apple M4 (`Mac16,12`, MacBook Air 13-inch M4, 10-Core CPU [4P+6E], 10-Core GPU, 24 GB Unified Memory, macOS 27.4 `arm64`)  
**原生采集程序：** `backend/native_collectors/macos/bin/atropine-macos-collector`（Swift 6.4.4 `-O` 编译）

---

## 1. 采集链路与批量存储架构

1. **无 `sudo` 原生守护进程**：Python 后端通过 `MacOSHardwareAdapter` 自动校验并编译 `collector.swift`，拉起长驻进程 `--stream --interval-ms 1000`，经本地受限 `stdout` JSON-Lines 管道实时接收传感器帧，绝不开放任何公网端口。
2. **高频防抖与 SQLite 5 秒批量事务写入**：
   - `HardwareMonitorService` 在内存维护 `3600` 秒环形缓冲区并通过 SSE `/api/v1/stream/hardware` 实时广播；
   - 数据库写入采用 **每 5 秒（或满 400 条记录）合并为单次 SQLite WAL 事务 `executemany`** 写入 `sensor_samples` 表，避免每秒数十次磁盘同步刷写；
   - 评测与压测任务启动时调用 `monitor.bind_task(run_id)`，将实验期每一条传感器样本与 `task_run_id` 精确绑定并永久保留。

---

## 2. 本机 Apple M4 (`Mac16,12`, macOS 27.4) 传感器实测可用性清单

以下全部数据均由 `atropine-macos-collector` 在**普通用户权限（无 `sudo`）**下实测采集：

| `sensor_id` | 类别 | 单位 | 底层数据源 | 实测 `status` | 实测典型值 / 说明 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `cpu_total_utilization` | utilization | `%` | `mach_host_processor_info` | **`valid`** | `8.5 – 35.0 %`（同时输出 10 核逐核利用率数组） |
| `gpu_active_utilization` | utilization | `%` | `ioreport` (`GPUPH`) | **`valid`** | `2.1 – 98.5 %`（剔除 `OFF` 态后的活跃驻留占比） |
| `memory_utilization` | memory | `%` | `mach_vm_info64` | **`valid`** | `64.7 %` |
| `unified_memory_used_gb` | memory | `GB` | `mach_vm_info64` | **`valid`** | `15.52 GB` / `24.00 GB`（区分 Wired、Active、Inactive） |
| `unified_memory_compressed_gb` | memory | `GB` | `mach_vm_info64` | **`valid`** | `3.21 GB`（内核内存压缩器占用页） |
| `swap_memory_used_gb` | memory | `GB` | `sysctl_vm` (`vm.swapusage`) | **`valid`** | `0.00 GB` |
| `ollama_process_memory_gb` | memory | `GB` | `libproc_rusage` (`phys_footprint`) | **`valid`** | 汇总 `ollama` 与 `llama-server` 真实物理内存足迹（无进程时为 `unavailable`） |
| `cpu_p_cluster_freq` | frequency | `MHz` | `ioreport_pmgr` (`voltage-states5-sram`) | **`valid`** | `912 – 4464 MHz`（实测日常 `~3361 MHz`） |
| `cpu_e_cluster_freq` | frequency | `MHz` | `ioreport_pmgr` (`voltage-states1-sram`) | **`valid`** | `900 – 2892 MHz`（实测日常 `~2885 MHz`） |
| `gpu_clock_freq` | frequency | `MHz` | `ioreport_pmgr` (`voltage-states9`) | **`valid`** | `0 / 338 – 1470 MHz` |
| `soc_temperature_avg` | temperature | `C` | `iohid` (`PMU/PMU2 tdie*`) | **`valid`** | `37.9 °C`（聚合 16+ 颗 SoC 核心硅片温度探针均值） |
| `soc_temperature_max` | temperature | `C` | `iohid` (`PMU/PMU2 tdie*`) | **`valid`** | `41.2 °C`（SoC 热点峰值温度，同时单列各 `temp_pmu_tdie*`） |
| `nand_ssd_temperature` | temperature | `C` | `iohid` (`NAND CH0 temp`) | **`valid`** | `33.0 °C` |
| `battery_temperature` | temperature | `C` | `iohid` (`gas gauge battery`) | **`valid`** | `22.4 °C` |
| `system_total_power` | power | `W` | `smart_battery_telemetry` (`SystemLoad`) | **`valid`** | `8.53 – 12.48 W`（整机实时有功功耗） |
| `gpu_package_power` | power | `W` | `ioreport` (`GPU Energy` nJ 差分) | **`valid`** | `0.09 W`（空闲）至 `>10 W`（Metal 推理满载） |
| `cpu_package_power` | power | `W` | `ioreport` (`CPU Energy`) | **`permission_denied`** | `value: null` — macOS 27.4 在 M4 用户态屏蔽了 `CPU Energy` 计数器，按规范严禁伪造为 `0 W` |
| `ane_package_power` | power | `W` | `ioreport` (`ANE`) | **`unavailable` / `valid`** | ANE 未被调用时能量增量为 0 返回 `unavailable (null)`，有负载时返回真实瓦数 |
| `dc_in_voltage` | voltage | `V` | `smart_battery_telemetry` | **`valid`** | `20.16 V`（USB-C PD 输入电压） |
| `dc_in_current` | current | `A` | `smart_battery_telemetry` | **`valid`** | `0.42 – 0.62 A`（USB-C PD 输入电流，$V \times I \approx P_{\text{sys}}$） |
| `cpu_p_cluster_voltage` | voltage | `V` | `ioreport_pmgr` | **`valid`** | `0.79 – 1.13 V`（基于 P-State 驻留加权的 DVFS 核心电压） |
| `cpu_e_cluster_voltage` | voltage | `V` | `ioreport_pmgr` | **`valid`** | `0.79 – 1.01 V` |
| `gpu_core_voltage` | voltage | `V` | `ioreport_pmgr` | **`valid`** | `0.63 – 1.00 V` |
| `battery_pack_voltage` | voltage | `V` | `smart_battery` | **`valid`** | `12.53 V` |
| `battery_charge_pct` | battery | `%` | `smart_battery` | **`valid`** | `80.0 %` |
| `thermal_pressure_level` | thermal | `level` | `foundation_processinfo` | **`valid`** | `0` (`nominal`, 范围 `0..3`) |
| `cooling_fan_0_rpm` | fan | `RPM` | `apple_smc` | **`unavailable`** | `value: null` — `Mac16,12` 为被动散热无风扇设计，严格展示 `N/A` |
