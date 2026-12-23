# 🧪 Atropine 阿托品
## AI 模型效能评测与自适应选型推荐系统

Flutter Web + Flask 后端驱动的本地 AI 模型测评平台，支持实时硬件监控、多维度性能评测与智能推荐。

---

## 🚀 快速启动

### 前提条件

- **Ollama** ≥ v0.1.16（[下载地址](https://ollama.com)）
  ```powershell
  # 验证安装
  ollama --version
  
  # 拉取测试模型（可选）
  ollama pull llama3.2:3b
  ```

- **Python** ≥ 3.8 + NVIDIA 驱动（含 `nvidia-smi`）
  ```powershell
  # 验证 NVIDIA 驱动
  nvidia-smi
  
  # Python 环境检查
  python --version
  ```

### 一键启动

```powershell
cd C:\Users\12259.DESKTOP-OE8OOTC\AppData\Local\Claude-3p\local-agent-mode-sessions\d120e72b\00000000\fe4125ce\outputs

# Windows：同时启动后端与 Flutter
.\start_all.bat
```

或使用分离方式：

```powershell
# 1. 后台启动 Ollama（如未运行）
Start-Process "ollama" -ArgumentList "serve"

# 2. 启动后端服务器
cd backend
python backend.py

# 3. 在另一个终端启动 Flutter Web
cd flutter_atropine
flutter run -d chrome
```

访问浏览器：http://localhost:5000 或 http://localhost:5000/hot

---

## 🔧 核心功能

| 模块 | 描述 |
|------|------|
| **🖥️ 硬件信息** | 实时检测 CPU/内存/GPU/OS，温度与负载每 2 秒刷新 |
| **📊 模型评测** | 基于 IFEval / MMLU-Pro 的真实推理测试 |
| **💾 历史记录** | 保存所有评测结果，支持按时间排序查看 |
| **🤖 AI 推荐** | DeepSeek API 生成的定制化部署建议 |
| **🔌 Ollama 集成** | 自动发现已下载模型并显示参数量/量化信息 |

---

## 📝 项目架构

```
outputs/
├── flutter_atropine/          # Flutter Web 客户端
│   ├── lib/
│   │   ├── screens/           # UI 界面组件
│   │   │   ├── hardware_screen.dart  # 硬件监控页
│   │   │   └── ...
│   │   ├── services/          # 业务逻辑层
│   │   │   ├── hardware_scanner.dart # 硬件扫描器
│   │   │   └── benchmark_runner.dart # 评测引擎
│   │   └── main.dart          # 应用入口
│   └── pubspec.yaml
│
├── backend/                   # Flask RESTful 后端
│   ├── backend.py             # 主 API 服务
│   ├── hardware_scanner.py    # 硬件扫描器（GPU/CPU/内存）
│   ├── model_manager/         # Ollama 客户端
│   └── benchmark/             # 评测子系统
│       ├── testset_loader.py
│       ├── evaluation_runner.py
│       └── scorers/
│
├── data/                      # 数据持久化目录
│   ├── results/               # 评测记录（JSON）
│   └── benchmark/datasets/    # 测试题库
│
├── gpu_diag.bat               # GPU 诊断辅助脚本
├── start_all.bat              # 一键启动脚本
└── README.md                  # 本文档
```

---

## 🐛 疑难杂症解决指南

本章节汇总了开发过程中遇到的核心问题及其解决方案，供后续维护与部署参考。

### 问题 1：GPU 无法检测到（nvidia-smi 子进程调用失败）

**症状**  
- 前端显示“显卡未能检测到”
- 功率计/温度/显存均为 0
- 后端日志出现 `nvidia-smi 执行失败 (code=2): `

**根本原因**  
Windows 下 **WOW64 重定向**问题导致 32 位 Python 进程访问 `C:\Windows\System32\nvidia-smi.exe` 时自动被重定向到 `C:\Windows\SysWOW64`（该目录不存在此可执行文件），subprocess 报 code=2 错误。

即使 `shutil.which('nvidia-smi')` 能正确找到路径，实际执行时仍会因重定向而失败。

**解决方案**  

#### 方案 A：双重通道检测（推荐）

在 `hardware_scanner.py` 中采用双通道策略：

1. **主通道**：优先使用 `pynvml` 库直接读取 NVML 驱动内存接口
   - 绕过 `nvidia-smi` 子进程调用
   - 完全避免路径重定向问题
   - 提供温度/负载/显存的实时高精度数据
   
   ```python
   def _try_pynvml():
       from pynvml import nvmlInit, nvmlDeviceGetHandleByIndex, ...
       
       nvmlInit()
       handle = nvmlDeviceGetHandleByIndex(0)
       
       name = nvmlDeviceGetName(handle).decode('utf-8')
       temp = float(nvmlDeviceGetTemperature(handle, NVML_TEMPERATURE_GPU))
       mem = nvmlDeviceGetMemoryInfo(handle)
       util = nvmlDeviceGetUtilizationRates(handle)
       
       return {
           'model': name,
           'temperature_c': temp,
           'gpu_load_percent': float(util.gpu),
           'total_memory_mb': round(mem.total / (1024 ** 2)),
           'current_memory_mb': round(mem.used / (1024 ** 2)),
           'detect_note': 'via pynvml',  # 明确来源
       }
   ```

2. **回退通道**：如果 `pynvml` 不可用，则尝试多种路径探测 `nvidia-smi`
   - Sysnative 通道（针对 32 位 Python）
   - PATH 环境变量查找
   - System32 / DriverStore 递归扫描
   - 注册表定位

   ```python
   def _find_nvidia_smi():
       if platform.system() == 'Windows':
           sysnative = r"C:\Windows\Sysnative\nvidia-smi.exe"
           if os.path.isfile(sysnative):
               return sysnative  # 绕过 WOW64 重定向
       
       return shutil.which("nvidia-smi") or ...
   ```

#### 方案 B：安装 pynvml 依赖

```powershell
pip install nvidia-ml-py
```

重启后端后，GPU 检测将自动切换为 `via pynvml` 模式。

**验证方法**

```powershell
# curl 验证后端 API
(Invoke-WebRequest -UseBasicParsing http://localhost:5000/api/hardware).Content

# 应返回类似结果：
{
  "data": {
    "gpu": {
      "model": "NVIDIA GeForce RTX 4060 Laptop GPU",
      "temperature_c": 50.0,
      "gpu_load_percent": 2.0,
      "total_memory_mb": 8188,
      "current_memory_mb": 2835,
      "detect_note": "via pynvml"
    }
  }
}
```

---

### 问题 2：Tab 切换无效（实时监控与概览显示相同内容）

**症状**  
- 点击 TabBar 的“概览”/“实时监控”标签无变化
- 两页内容始终一致

**根本原因**  
使用 `IndexedStack` 而非 `TabBarView` 实现页面管理。`IndexedStack` 会缓存所有子 Widget，不会根据 TabController 索引自动重建，因此需要手动触发 rebuild。

**解决方案**  

改用 `TabBarView` 配合 `SingleTickerProviderStateMixin`：

```dart
class _HardwareScreenState extends State<HardwareScreen> 
    with SingleTickerProviderStateMixin {
  
  late TabController _tabController;
  
  @override
  void initState() {
    super.initState();
    _tabController = TabController(length: 2, vsync: this);
    _tabController.addListener(_onTabChanged);
  }
  
  void _onTabChanged() {
    if (_tabController.index == 1) {
      // 切到实时监控页：立即触发一次扫描 + 启动轮询
      context.read<HardwareScanner>().scan();
      _startAutoRefresh();
    } else {
      _stopAutoRefresh();
    }
  }
  
  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        bottom: TabBar(
          controller: _tabController,
          tabs: [
            Tab(text: '概览'),
            Tab(text: '实时监控'),
          ],
        ),
      ),
      body: TabBarView(
        controller: _tabController,
        children: [_buildOverviewTab(), _buildRealtimeTab()],
      ),
    );
  }
}
```

**关键改进点**：
- `TabController` 原生支持监听索引变化
- `TabBarView` 自动跟随 `_tabController.index` 渲染对应 child
- 切换事件中加入 `scanner.scan()` 立即刷新数据
- 实时监控页启动 2 秒轮询定时器

---

### 问题 3：前后端数据契约断裂（API 返回全空）

**症状**  
- 后端 `/api/hardware` 成功返回
- 前端显示的所有硬件字段为空

**根本原因**  
数据结构不一致：

- **后端** (`backend.py`) 返回格式：
  ```json
  {
    "success": true,
    "is_mock": false,
    "data": {
      "cpu": {...},
      "memory": {...},
      "gpu": {...},
      "os": {...}
    }
  }
  ```

- **前端旧代码**（从根节点取值）：
  ```dart
  final info = scanner.hardwareInfo;
  final cpu = info?.get('cpu');  // ❌ 错！应该在 info['data']['cpu']
  ```

**解决方案**  

统一数据提取路径：

**后端修复** (`backend.py` line 65-102)：
```python
result = scanner.scan()
data = result.get('data', {}) if isinstance(result, dict) else {}

return jsonify({
    'success': True,
    'data': {
        'cpu': {'model': data.get('cpu', {}).get('model', 'N/A'), ...},
        'memory': {'total_gb': data.get('memory', {}).get('total_gb', 0.0), ...},
        'gpu': {
            'model': data.get('gpu', {}).get('model', 'N/A'),
            'accelerated': data.get('gpu', {}).get('accelerated', False),
            'detect_note': data.get('gpu', {}).get('detect_note', ''),  # 新增诊断字段
        },
        ...
    }
})
```

**前端修复** (`hardware_screen.dart` line 133)：
```dart
final hw = scanner.hardwareInfo;
if (hw is Map<String, dynamic>) {
  final nested = hw['data'];  // 先取 data 层
  final data = nested is Map ? nested : hw;
  
  // 然后正常取值
  final model = data['cpu']['model'] ?? 'N/A';
}
```

**扩展规则**：  
任何新增的 API 响应必须遵循嵌套契约 `{ success, data: { cpu, memory, gpu, os } }`，避免扁平化结构导致兼容性问题。

---

### 问题 4：Ollama 连接超时（模型列表空白）

**症状**  
- 前端偶尔显示 Ollama 未连接
- `/api/models` 返回空列表

**根本原因**  
默认 `timeout=300s`（5 分钟），当 Ollama 刚启动或加载模型时响应慢，HTTP 请求会卡住整个后端线程，导致超时。

**解决方案**  

**后端优化** (`backend.py` line 115)：
```python
client = OllamaClient(host='http://localhost:11434', timeout=5)  # 缩短至 5 秒
```

**前端健壮性**：增加自动重试机制（最多 3 次，间隔 2 秒），失败时显示“重新连接”按钮。

---

### 问题 5：32 位 Python 路径重定向（Sysnative 通道）

**症状**  
- PowerShell 中能正常执行 `nvidia-smi`
- Python  subprocess 却找不到文件

**根本原因**  
WOW64 重定向表：
- `System32` → 64 位系统文件（真实位置）
- `SysWOW64` → 32 位兼容文件（通常不存在 GPU 工具）
- `Sysnative` → 特殊虚拟路径，允许 32 位进程访问 64 位文件

当 32 位 Python 访问 `C:\Windows\System32` 时，Windows 自动转发到 `SysWOW64`，导致找不到 `nvidia-smi.exe`。

**解决方案**  

在 `_find_nvidia_smi()` 中加入 Sysnative 通道优先探测：

```python
if platform.system() == 'Windows':
    sysnative = r"C:\Windows\Sysnative\nvidia-smi.exe"
    if os.path.isfile(sysnative):
        return sysnative  # ✅ 32 位也能访问 64 位 exe
```

**注意**：  
- Sysnative 只在 32 位进程中可见
- 64 位 Python 不需要此通道（已直接访问 System32）
- 可通过 `print(struct.calcsize('P')*8, 'bit')` 检查 Python 位数

---

### 问题 6：GPU 诊断辅助脚本

提供批处理脚本 `gpu_diag.bat` 用于快速排查 GPU 环境：

```powershell
# 运行诊断
.\gpu_diag.bat

# 输出包含：
# [1] PATH 中的 nvidia-smi 位置
# [2] 常见固定路径检查结果
# [3] nvidia-smi 查询命令实际输出
# [4] 完整信息保存到 gpu_diag.txt
```

---

## 📦 依赖清单

### Python 依赖

```text
Flask>=2.0.0
flask-cors>=3.0.0
psutil>=5.9.0
nvidia-ml-py>=11.474.00
requests>=2.28.0
```

安装命令：
```powershell
pip install flask flask-cors psutil nvidia-ml-py requests
```

### Flutter 依赖

```yaml
dependencies:
  flutter: sdk:flutter
  provider: ^6.0.0
  http: ^1.0.0
```

检查与更新：
```powershell
cd flutter_atropine
flutter pub get
```

---

## 🧩 版本控制计划

### 当前版本锁定

本次稳定版功能包括：

- ✅ 真实 GPU 硬件监控（pynvml 双通道）
- ✅ Tab 切换实时更新机制
- ✅ 前后端数据契约统一
- ✅ IFEval/MMLU-Pro 评测引擎
- ✅ DeepSeek AI 推荐
- ✅ 历史评测记录管理

### GitHub 上传步骤

```powershell
# 1. 创建 git 仓库（GitHub/Gitee）
git init

# 2. 添加远程仓库
git remote add origin https://github.com/YOUR_USER/atropine.git

# 3. 初始化 .gitignore（排除构建产物）
echo "build/" > .gitignore
echo ".dart_tool/" >> .gitignore
echo "web/assets/.*" >> .gitignore
echo "__pycache__/" >> .gitignore
echo "*.pyc" >> .gitignore
echo "venv/" >> .gitignore
echo ".env" >> .gitignore
echo "data/results/*.json" >> .gitignore

# 4. 提交代码
git add .
git commit -m "Initial stable release: v0.4.0 with GPU monitoring & benchmark engine"

# 5. 推送到远程仓库
git branch -M main
git push -u origin main
```

### 标签标记

```powershell
git tag -a v0.4.0 -m "Stable release with pynvml GPU support"
git push origin v0.4.0
```

---

## 📞 技术支持

如遇以下问题，请查阅本文档“疑难杂症解决指南”部分：

- GPU 未能检测 / 显存为 0 / 温度不跳动
- Tab 切换无反应
- Ollama 连接失败
- 前端字段全空
- `/api/models` 超时

若仍未解决，请使用 `gpu_diag.bat` 收集诊断信息后联系开发者。

---

## 📄 许可证

本项目仅供学习与研究使用，禁止商业用途。

---

## 🏷️ 术语表

| 术语 | 说明 |
|------|------|
| **pynvml** | NVIDIA Management Library 的 Python 绑定，直读驱动内存接口 |
| **NVML** | NVIDIA Visual Memory Layer，GPU 底层监控 API |
| **IFEval** | Instruction Following Evaluation，指令遵循能力评测集 |
| **MMLU-Pro** | Massive Multitask Language Understanding Pro，专业领域知识评测 |
| **Sysnative** | Windows WOW64 虚拟化路径，允许 32 位进程访问 64 位系统文件 |
| **WOW64** | Windows on Windows 64-bit，32 位兼容性层 |

---

**最后更新日期**: 2026-09-01  
**版本号**: v0.4.0 (Stable)  
**状态**: ✅ 生产就绪
