# Atropine 1.0 — 异构硬件平台兼容性与适配报告 (`HARDWARE_COMPATIBILITY_REPORT.md`)

---

## 1. 首要开发与实测验证平台：macOS Apple Silicon M4

- **实测机型**：MacBook Air (13-inch, M4), `Mac16,12` (`J713AP` / `A3240`)
- **处理器与 GPU**：Apple M4（4 Performance + 6 Efficiency CPU 核心，10-Core Metal GPU）
- **内存架构**：`24.0 GB` Unified Memory（Metal 推荐最大工作集 `19,069,665,280 Bytes ≈ 17.76 GB`）
- **操作系统**：macOS `27.4` (`arm64`)
- **验证状态**：**100% 实测通过（Live Verified）**
  - Swift 6 原生采集器 `atropine-macos-collector` 在普通用户权限下稳定采集 28+ 项底层指标；
  - 推理压测期间实测捕获到整机输入功耗从空闲 `~8.5 W` 跃升至 Metal 满载 `32–36 W`，SoC 热点温度由 `38°C` 升至 `71–84°C`，Ollama 进程物理内存足迹精确到字节；
  - 被动散热无风扇特性被准确识别，风扇转速传感器返回 `status: "unavailable", value: null`。

---

## 2. 兼容目标平台：Windows x64 + NVIDIA RTX 4060 Laptop

- **目标硬件规格**：AMD Ryzen 9 7945HX + NVIDIA GeForce RTX 4060 Laptop GPU (8GB GDDR6) + 32GB DDR5 RAM
- **采集适配器**：`backend/hardware/adapters/windows.py` + `backend/native_collectors/windows/lhm_collector.ps1`
- **双层传感器架构与兼容性保障**：
  1. **NVIDIA GPU 层（零外部管理员服务依赖）**：优先通过官方 `pynvml` (`nvidia-ml-py`) 直接访问 NVML 驱动内存接口，采集 GPU 温度、板卡功耗 (`W`)、功耗墙上限 (`W`)、核心利用率 (`%`)、独立显存占用 (`VRAM Used / Total`)、核心频率 (`MHz`)、显存频率 (`MHz`)、风扇百分比与硬件热降频标志位；若 `pynvml` 未就绪，自动通过支持 32/64 位重定向穿透的 `C:\Windows\Sysnative\nvidia-smi.exe` 回退采集。
  2. **AMD Ryzen CPU 与主板层**：通过 PowerShell CIM/WMI 读取 `root\LibreHardwareMonitor`（或 `OpenHardwareMonitor`）公开的 Ryzen `Tctl/Tdie` 温度、CPU Package Power、SVI2 核心电压与主板风扇转速。当用户未以管理员身份启动 LibreHardwareMonitor 时，相关 CPU 物理传感器严格遵循规范返回 `status: "unavailable"` 与开启指引，绝不伪造 `0°C / 0W` 或引发后端异常。
  3. **内存模型差异适配**：自动切换为 `memory_architecture: "discrete"`，模型兼容性分析器以 `8 GB` 独立 VRAM 作为 GPU 全量加速上限，将 `8 GB ~ 28 GB` 区间准确判定为 `partial_offload`（PCIe CPU+GPU 混合卸载）。

---

## 3. 跨平台后端对比注意事项

在对比 macOS (`Ollama + Apple Metal`) 与 Windows (`Ollama + NVIDIA CUDA`) 的测试报告时，系统在报告与排行榜 `Hardware Context` 列强制保留平台与加速后端标签（如 `Apple M4 (Mac16,12) · Metal` vs `RTX 4060 Laptop · CUDA`），遵循规范第 6.4 条原则——不将底层推理算子库差异简单等同于纯硬件算力差异。
