# Atropine - Flutter 跨平台客户端 v0.4.0

##  快速开始

### 前置要求
```bash
# 确保已安装 Flutter SDK (>=3.0)
flutter --version

# 进入项目目录
cd flutter_atropine
```

### 运行项目
```bash
# 获取依赖
flutter pub get

# 启动模拟器/真机或 Web
flutter run

# 或在浏览器中预览
flutter run -d chrome
```

---

## 📁 项目结构

```
flutter_atropine/
├── lib/
│   ├── main.dart                   # 应用入口
│   ├── core/
│   │   ├── theme.dart              # 主题配置（深色模式）
│   │   └── routes.dart             # 路由定义
│   ├── screens/                    # 页面组件
│   │   ├── benchmark_screen.dart   # 快速评测
│   │   ├── hardware_screen.dart    # 硬件信息
│   │   ├── history_screen.dart     # 历史记录
│   │   ├── recommend_screen.dart   # 智能推荐
│   │   └── settings_screen.dart    # 设置
│   ├── widgets/                    # 通用组件
│   │   ├── nav_drawer.dart         # 导航侧边栏
│   │   └── info_card.dart          # 信息卡片
│   ├── services/                   # 服务层
│   │   ├── ollama_client.dart      # Ollama 连接管理
│   │   └── hardware_scanner.dart   # 硬件扫描逻辑
│   └── models/                     # 数据模型（待实现）
├── assets/                         # 资源文件
└── pubspec.yaml                    # 依赖配置
```

---

## 🎨 设计特点

### Windows 11 风格界面
- **深色主题**：深蓝黑 (#0f172a) + 天蓝强调色 (#38bdf8)
- **圆角卡片**：12px 圆角，Material Design 3
- **左侧抽屉导航**：类似 Windows 设置样式
- **现代化动画**：流畅的页面过渡效果

### 响应式布局
- 适配桌面、平板、手机屏幕
- Material Widget 自动处理不同设备

---

## 🔧 后续开发方向

### 1. Python Backend 集成
Flutter 需要通过以下方式调用 Python 后端 API：

```dart
// 方案 A: HTTP REST API (推荐)
import 'package:http/http.dart' as http;

Future<Map<String, dynamic>> scanHardware() async {
  final response = await http.get(Uri.parse('http://localhost:5000/api/hardware'));
  return json.decode(response.body);
}

// 方案 B: Dart Native Plugin
// 使用 ffigen 包装 C++/Python bindings
```

### 2. DeepSeek AI 集成
```dart
Future<String> getRecommendation({
  required String scenario,
  required List<BenchmarkResult> results,
}) async {
  final response = await http.post(
    Uri.parse('https://api.deepseek.com/v1/chat/completions'),
    headers: {
      'Authorization': 'Bearer sk-YOUR_API_KEY',
      'Content-Type': 'application/json',
    },
    body: json.encode({
      'model': 'deepseek-chat',
      'messages': [{'role': 'user', 'content': prompt}],
      'temperature': 0.6,
      'max_tokens': 800,
    }),
  );
  
  return json.decode(response.body)['choices'][0]['message']['content'];
}
```

### 3. 打包发布

#### Desktop
```bash
# Windows
flutter build windows

# macOS
flutter build macos

# Linux
flutter build linux
```

#### Mobile
```bash
# Android
flutter build apk --release

# iOS
flutter build ios --release
```

---

## 📊 核心功能说明

| 页面 | 功能 | 状态 |
|------|------|------|
| **快速评测** | 模型选择、测试集配置、实时进度显示 | ✅ 框架完成 |
| **硬件信息** | CPU/内存/GPU/OS 详情展示 | ✅ 框架完成 |
| **历史记录** | 评测结果卡片列表 | ✅ 框架完成 |
| **智能推荐** | DeepSeek AI 集成（需后端支持） | ⚠️ UI 完成 |
| **设置** | Ollama 连接配置 | ✅ 完成 |

---

## 🤝 团队协作建议

1. **服务层分离**：将 Python backend 作为独立进程运行
2. **API 文档**：使用 OpenAPI/Swagger 定义接口契约
3. **状态管理**：当前使用 Provider，可升级为 Riverpod/BLoC
4. **代码生成**：使用 build_runner 自动生成 JSON 序列化代码

---

*Atropine Flutter 版由 Claude 于 2026-09-01 创建*
