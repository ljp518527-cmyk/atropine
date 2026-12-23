# Atropine 1.0 — macOS Apple Silicon (M4) 原生硬件采集调研与技术方案 (`MACOS_M4_HARDWARE_COLLECTOR.md`)

**目标平台：** Apple M4 (`Mac16,12` / `J713AP` / MacBook Air 13-inch M4, 24 GB Unified Memory, macOS 27.4 `arm64`)  
**编译器环境：** Apple Swift 6.4.4 (`/usr/bin/swiftc`) — 已在本机实测可用

---

## 1. 开源硬件监控方案技术调研（Stats / MacMonitor / Netdata）

按照任务书附录 A 第 7 项要求，我们对三款主流开源 macOS 硬件采集方案的底层机制进行了对比调研：

### 1.1 `exelban/stats`（Swift 原生菜单栏监控工具）

- **核心采集架构**：纯 Swift + Objective-C C-Bridge，模块化分层（CPU、GPU、RAM、Sensors、Battery）。
- **传感器实现路径**：
  1. **AppleSMC (`IOServiceMatching("AppleSMC")`)**：通过 `IOServiceOpen` 打开内核 `AppleSMC` UserClient（selector `2` / `kSMCHandleYPCEvent`），枚举四字符 FourCC Key（如 `Tp*` / `Te*` 温度键、`F*Ac` 风扇转速键、`P*` 功率键、`V*` 电压键、`I*` 电流键），按数据类型（`flt `, `sp78`, `fpe2`, `ui16`）解码字节流。
  2. **IOHID (`IOHIDEventSystemClientCreate`)**：针对 Apple Silicon 部分转移到 HID Sensor Hub 的温度探针，设置 `PrimaryUsagePage = 0xFF00`、`PrimaryUsage = 5`（温度）或 `2/3`（电压/电流），调用 `IOHIDServiceClientCopyEvent` 读取 `kIOHIDEventTypeTemperature`（`0x000F`）。
  3. **IOReport (`libIOReport.dylib`)**：订阅 `GPU Stats` 与 `Energy Model` 通道，计算 GPU 利用率与各子系统功耗。
- **M4 适配经验与局限**：
  - Apple 每代 SoC（M1 → M2 → M3 → M4 `Mac16,x`）都会调整 SMC FourCC 键名映射。若硬编码旧代键名，M4 上会出现漏读；因此必须支持**动态枚举 SMC Key 表 (`#KEY`) + IOHID 服务名自动发现**，再结合 M4 键名映射表归类。

### 1.2 `macmon` / `MacMonitor`（无 Root 权限 Apple Silicon 性能与功耗监控）

- **核心设计亮点**：**无需 `sudo`（Sudoless）** 即可达到接近 `sudo powermetrics` 的 CPU/GPU/ANE 功耗、频率与温度监控精度。
- **底层实现机制**：
  1. **动态链接私有库 `/usr/lib/libIOReport.dylib`**：
     - 调用 `IOReportCopyChannelsInCategories` 获取 `"Energy Model"`、`"CPU Stats"`（含 `"CPU Complex Performance States"` / `"CPU Core Performance States"`）、`"GPU Stats"`（`"GPU Performance States"`）。
     - 使用 `IOReportCreateSubscription` 创建订阅，间隔 $\Delta t$（如 500ms–1000ms）采集两次 `IOReportCreateSamples`，通过 `IOReportCreateSamplesDelta` 计算差值：
       - **功率（W）**：从 `"Energy Model"` 读取各通道（CPU Energy、GPU Energy、ANE Energy、DRAM/Package Energy）在 $\Delta t$ 内的能耗增量（单位 mJ / $\mu$J / nJ，依 `IOReportChannelGetUnitLabel` 自动换算），除以 $\Delta t$ 得到实时功率 $P = \Delta E / \Delta t$。
       - **核心频率与利用率**：从 `"CPU Core Performance States"` 与 `"GPU Performance States"` 读取各 P-State（DVFS 频点表，从 `pmgr` 设备树节点读取名义频率 MHz）驻留时间占比，加权计算 E-Cluster、P-Cluster 与 GPU 实时等效运行频率及活跃利用率（剔除 `IDLE` / `OFF` 状态）。
  2. **温度与系统供电**：结合 `IOHIDEventSystemClient` 与 `AppleSMC` 获取 CPU/GPU 簇平均温度与整机输入功率。
- **对 Atropine 1.0 的借鉴价值**：完美契合规范第 3.2 条与第 10.2 条“最小权限、不强制用户每次输入管理员密码”的产品体验要求。

### 1.3 `netdata`（`macos.plugin` / `mach_smi` 守护进程采集器）

- **核心实现机制**：C 语言长驻守护插件，直接调用 Mach 内核接口，零外部子进程开销：
  1. **CPU 核心负载**：`host_processor_info(mach_host_self(), PROCESSOR_CPU_LOAD_INFO, ...)` 获取每个逻辑核心的 `user / system / idle / nice` ticks 增量，精度远高于 CLI 调用。
  2. **精细虚拟内存**：`host_statistics64(mach_host_self(), HOST_VM_INFO64, ...)` 精确获取 `active`、`inactive`、`wired`、`free`、`compressor`（压缩内存占用页 `compressor_page_count`）、`pageins/pageouts`、`swapins/swapouts`，配合 `sysctlbyname("vm.swapusage")` 获取 Swap 总量与已用量。
  3. **电源与电池**：`IOPSCopyPowerSourcesInfo` + `AppleSmartBattery` IORegistry 属性读取实时充放电状态、电压、电流。
  4. **进程级资源追踪**：使用 Darwin `libproc` (`proc_pid_rusage` / `rusage_info_v4`) 读取指定进程（如 `ollama` 及其 runner 子进程）的 `ri_phys_footprint`（真实物理内存足迹，比 RSS 更准确反映 macOS 统一内存压力）。

---

## 2. 本机（Apple M4 `Mac16,12`, macOS 27.4）接口实测可用性验证

在 Phase 0 调研中，我们在本机用户态（**无 `sudo`**）编译执行了只读探测脚本，实测结果如下表：

| 接口 / 子系统 | 本机探测状态（无 `sudo`） | 实测返回值摘要 | 采集可靠性评估 |
| :--- | :--- | :--- | :--- |
| `IOPlatformExpertDevice` | **可用 (`valid`)** | `model = "Mac16,12"`, `target-sub-type = "J713AP"` (`A3240`, MacBook Air M4 13") | 100% 稳定；可据此精确识别**无风扇被动散热机型**。 |
| `sysctl` 核心拓扑与内存 | **可用 (`valid`)** | `Apple M4`, `hw.memsize = 24 GB`, `perflevel0 = 4 (Performance)`, `perflevel1 = 6 (Efficiency)` | 100% 稳定（公开内核接口）。 |
| `host_statistics64` / `vm_stat` | **可用 (`valid`)** | 页大小 `16384 B`，可精确读取 `wired`、`active`、`Pages occupied by compressor`、`vm.swapusage` | 100% 稳定（公开 Mach 接口）。 |
| `ProcessInfo.thermalState` | **可用 (`valid`)** | `thermalState = 0` (`nominal`，对应 `nominal / fair / serious / critical` 四级热压力) | 100% 稳定（Foundation 公开 API）。 |
| `AppleSMC` (`IOServiceOpen`) | **可用 (`valid`)** | `AppleSMC service found: true`, `IOServiceOpen kr = 0 (KERN_SUCCESS)` | 高；用户态可直接打开读取公开/半公开 SMC 键值，主动风扇数 `FNum = 0` 时风扇转速标记为 `unavailable`。 |
| `libIOReport.dylib` 动态符号 | **可用 (`valid`)** | `dlopen` 成功，`IOReportCopyChannelsInCategories` 符号存在 | 高（私有框架，需做好动态加载容错与 macOS 版本记录；若未来系统移除符号则优雅降级为 `unavailable`）。 |
| `IOHIDEventSystemClientCreate` | **可用 (`valid`)** | `IOKit` 动态符号解析成功 | 高；可直接枚举 PMU/SoC 温度、电压、电流传感器。 |
| `AppleSmartBattery` `PowerTelemetryData` | **可用 (`valid`)** | 实测读出 `SystemVoltageIn = 20197 mV` (20.20 V), `SystemCurrentIn = 422 mA`, `SystemPowerIn = 8525 mW` (8.53 W), `Voltage = 12532 mV`, `70W USB-C Power Adapter` | 100% 稳定；无需 root 即可获取真实整机输入电压、电流、整机功耗与电池包电压！ |
| `powermetrics` CLI | **受限 (`permission_denied`)** | `/usr/bin/powermetrics` 存在，但非 root 执行会拒绝访问 | 仅作为用户显式授权管理员辅助采集模式下的可选校验源，**不作为默认运行依赖**。 |

---

## 3. Atropine 1.0 macOS M4 原生硬件采集器架构方案

### 3.1 总体架构：`atropine-macos-collector`（Swift 原生守护采集器）

为兼顾采集性能（避免每秒拉起子进程）、无 `sudo` 开箱即用体验以及进程隔离安全，设计独立的 Swift 原生二进制程序 `backend/native_collectors/macos/`：

```text
[Swift Native Binary: atropine-macos-collector]
  ├── MachCollector        (host_processor_info, host_statistics64, sysctl, libproc for Ollama)
  ├── IOReportCollector    (dlopen libIOReport.dylib -> CPU/GPU/ANE Power W, P-State Freq MHz, GPU Residency %)
  ├── IOHIDAndSMCCollector (IOHID 温度/电压/电流 + AppleSMC FourCC 传感器 & 风扇数量 FNum 校验)
  └── PowerSourceCollector (AppleSmartBattery PowerTelemetryData -> DC-In V/A/W, 电池 V/A/SOC, ThermalState)
          │
          ▼  本地受限 IPC：Unix Domain Socket (~/Library/Application Support/Atropine/run/collector.sock, 权限 0600)
             或由 Python 后端作为受管长驻子进程通过 JSON-Lines (stdout pipe) 持续流式推送
          │
[Python Flask Backend: HardwareMonitorService]
  ├── 内存环形缓冲区 (Ring Buffer: 最近 3600 秒秒级序列，供前端 SSE 实时推送与秒开查询)
  ├── SQLite 批量异步写入器 (每 5–10 秒事务批量写入 sensor_samples，避免高频单条写库锁争用)
  └── 任务关联器 (评测运行期间绑定 benchmark_run_id / performance_run_id)
```

### 3.2 M4 统一内存与无风扇机型特殊规范（严格落实规范 §3.2 & §3.4）

1. **统一内存（Unified Memory）专项展示，绝不伪造“独立显存”**：
   - `memory.architecture = "unified"`
   - 分别输出真实指标：
     - `unified_total_bytes`（24.0 GB = `25,769,803,776` B）
     - `memory_used_bytes`（App Memory + Wired + Compressed）
     - `memory_available_bytes`
     - `memory_wired_bytes`
     - `memory_compressed_bytes`（`compressor_page_count * page_size`）
     - `swap_total_bytes` / `swap_used_bytes`
     - `ollama_process_footprint_bytes`（汇总 `ollama serve` 与 `ollama_llama_server` / runner 进程的 `phys_footprint`）
     - `metal_recommended_max_working_set_bytes`（通过 Metal `MTLCreateSystemDefaultDevice()?.recommendedMaxWorkingSetSize` 读取 macOS 内核允许 GPU 分配的最大工作集上限，明确标注为 **Metal 工作集上限** 而非独立物理显存！）。
2. **被动散热无风扇机型（MacBook Air M4 `Mac16,12`）处理**：
   - 先查询 SMC `FNum`（风扇数量）。当 `FNum == 0` 或机型属于 MacBook Air 系列时：
   - `fan_speed_rpm` 传感器记录必须返回：
     ```json
     {
       "sensor_id": "cooling_fan_0_rpm",
       "sensor_name": "System Fan",
       "sensor_source": "apple_smc",
       "value": null,
       "unit": "RPM",
       "status": "unavailable",
       "note": "Passive cooling device (Mac16,12 has no active fan)"
     }
     ```
   - 前端显示为 `N/A (Passive Cooling)`，**严禁返回 `0 RPM`**。
3. **传感器状态严格分级**：
   - 所有传感器统一携带 `status`：`valid` | `unavailable` | `permission_denied` | `read_error` | `simulated`。
   - 当 `status != "valid"` 时，`value` 固定为 `null`，数据库与统计聚合自动跳过 `null`，绝不把不可用数据折算为 `0`。

### 3.3 采样频率与性能预算

| 采集类别 | 默认采样周期 | 可配置范围 | 采集开销控制 |
| :--- | :--- | :--- | :--- |
| CPU / GPU 利用率与核心频率 (Mach + IOReport) | `1000 ms`（性能测试期间可提至 `500 ms`） | `500 ms – 5000 ms` | 常驻进程内共享 `IOReportSubscriptionRef`，单次采样 CPU 占用 < 0.3% |
| SoC / CPU / GPU 温度 (IOHID + SMC) | `1000 ms` | `1000 ms – 5000 ms` | 复用已打开的 `io_connect_t` 与 `IOHIDEventSystemClient` |
| CPU / GPU / ANE / 整机功率、电压、电流 | `1000 ms` | `1000 ms – 5000 ms` | `IOReport` 能量差分 + `AppleSmartBattery` 字典读取 |
| 统一内存、压缩内存、Swap、Ollama 进程内存 | `1000 ms` | `1000 ms – 5000 ms` | `host_statistics64` + `proc_pid_rusage` |
| 电池容量、电源适配器信息 | `5000 ms` | `5000 ms – 30000 ms` | 低频轮询，降低 IORegistry 访问次数 |
