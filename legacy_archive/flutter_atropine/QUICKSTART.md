# 🚀 Atropine Flutter - Windows 安装与运行指南

## ✅ 配置步骤（使用 E:\flutter）

### 1. 添加 Flutter 到环境变量

**方法 A：临时生效（当前终端）**
```powershell
# PowerShell 命令
$env:Path += ";E:\flutter\bin"

# 验证安装
flutter --version
```

**方法 B：永久生效（推荐）**

1. 右键"此电脑" → "属性" → "高级系统设置"
2. 点击"环境变量"
3. 在"系统变量"中找到 `Path` → 编辑
4. 新建 → 添加：`E:\flutter\bin`
5. 确定保存

重启所有终端窗口以应用设置。

---

### 2. 验证安装

```powershell
# 检查版本
flutter --version

# 运行诊断（确保环境正确）
flutter doctor

# 预期输出应显示：
# ✓ Flutter (_channel: stable, ...)
# ✓ Dart - Install standalone (dart)
# • Tooling - IDEs are not detected
# ! Web Server (not enabled yet)
# ✓ Android Studio (not found)
# ⚠ Chrome - for web
# ✗ Connected device (available)
```

如果 `flutter doctor` 显示问题，按提示修复即可（主要关注 SDK 本身）。

---

### 3. 运行 Atropine 项目

```powershell
cd E:\flutter_atropine

# 获取依赖（首次运行必须）
flutter pub get

# 在浏览器中运行（推荐，最方便）
flutter run -d chrome

# 或者打包桌面版（无需浏览器）
flutter build windows
# 生成的 exe 在：build/windows/x64/runner/Release/atropine.exe
```

---

## 📝 详细运行说明

### 方式 1：Chrome 预览（最快）
```powershell
flutter run -d chrome
```
会打开本地 Chrome 浏览器，访问类似 `http://localhost:xxxx/flutter_atropine/`

### 方式 2：Edge 浏览器
```powershell
flutter run -d Edge
flutter run -d MicrosoftEdge
```

### 方式 3：打包成独立程序

#### Windows Desktop
```powershell
flutter build windows --release

# 生成的文件位置：
# E:\flutter_atropine\build\windows\x64\runner\Release\atropine.exe
```

双击运行 `atropine.exe` 即可，无需任何额外环境！

---

## 🔧 常见问题

### Q1: `flutter: command not found`
**解决方案**：确认已添加到环境变量并重启终端

### Q2: `Unable to locate a valid flutter sdk`
**解决方案**：确认路径是否正确，应为 `E:\flutter\bin\flutter.bat`

### Q3: `No supported devices connected`
**解决方案**：使用 `flutter devices` 查看可用设备，然后指定：
```powershell
flutter run -d chrome
```

### Q4: 网络下载慢或失败
**解决方案**：Flutter 官方镜像源可能较慢，可以考虑：
- 使用科学上网工具
- 等待下载完成（首次下载约 1GB+）

---

## 🎯 运行后的界面

打开浏览器后会看到 Atropine 的现代化界面：

```
┌──────────────────────────────────────────┐
│  ⚡ Atropine                    [H][S]   │
├───────────────────┬──────────────────────┤
│                   │                      │
│  ◼️ 快速评测      │   快速评测中心       │
│   硬件信息        │                       │
│   历史记录        │   ┌────────────────┐ │
│   智能推荐        │   │ 步骤 1:选择模型 │ │
│   设置           │   ├────────────────┤ │
│                   │   │                │ │
│                  ● Ollama              │   │ llama3.2:3b ▼ │
│                  连接                   │   └────────────────┘ │
└───────────────────┴─▶ IFEval ✓ 5题   │   ...
                            MMLU-Pro □   │   ┌────────────────┐
                                          │   │ ▶ 开始评测     │
                                          │   └────────────────┘
```

---

## 💡 下一步建议

1. **测试所有功能**：进入各个页面体验
2. **查看源代码**：学习 Flutter 实现细节
3. **定制主题**：修改 `lib/core/theme.dart`
4. **集成 Python Backend**：将现有的 Python 评测引擎通过 HTTP API 调用

祝你运行顺利！有任何问题随时问我~ 🚀
