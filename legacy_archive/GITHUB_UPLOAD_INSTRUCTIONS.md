# Atropine v0.4.0 - GitHub Upload Instructions

## ✅ 已完成准备的文件

以下文件已准备好上传：

- **README.md** - 完整项目文档（含疑难杂症解决指南）
- **.gitignore** - Git 排除配置（UTF-8 编码）
- **backend.py** - Flask RESTful 后端
- **hardware_scanner.py** - GPU/CPU/内存扫描器（pynvml 双通道）
- **model_manager/** - Ollama API 客户端封装
- **flutter_atropine/** - Flutter Web 客户端
- **data/** - 评测数据目录
- **benchmark/** - 评测子系统
- **gpu_diag.bat** - GPU 诊断辅助脚本（ASCII 无乱码）
- **start_all.bat** - 一键启动脚本（ASCII 无乱码）
- **upload_to_github.bat** - 上传助手脚本（英文版本，无中文乱码）
- **upload_to_github.ps1** - PowerShell 自动化脚本

---

## 🚀 在 Windows 上执行 Git 初始化

### 方法 A：使用 PowerShell（推荐）

```powershell
# 打开 PowerShell 并切换到 outputs 目录
cd "C:\Users\12259.DESKTOP-OE8OOTC\AppData\Local\Claude-3p\local-agent-mode-sessions\d120e72b\00000000\fe4125ce\outputs"

# 运行自动化工具
.\upload_to_github.ps1
```

### 方法 B：手动命令行

```powershell
# 1. 进入 outputs 目录
cd "C:\Users\12259.DESKTOP-OE8OOTC\AppData\Local\Claude-3p\local-agent-mode-sessions\d120e72b\00000000\fe4125ce\outputs"

# 2. 初始化 Git 仓库（如已有则跳过）
if (-not (Test-Path ".git")) {
    git init --initial-branch=main
}

# 3. 设置提交者信息
git config user.name "Atropine Dev"
git config user.email "dev@example.com"

# 4. 添加所有核心文件
git add README.md .gitignore backend.py hardware_scanner.py model_manager flutter_atropine data benchmark gpu_diag.bat start_all.bat upload_to_github.bat upload_to_github.ps1

# 5. 创建首次提交
git commit -m "feat: Atropine v0.4.0 stable release with pynvml GPU monitoring"
```

---

## 🌐 推送到 GitHub

### 步骤 1：在 GitHub 创建新仓库

1. 访问 https://github.com/new
2. 仓库名称：**atropine**（或你喜欢的名称）
3. 设为私有（可选）
4. 勾选 "Don't initialize with README"（不要添加初始文件）
5. 点击 **Create repository**

### 步骤 2：连接远程仓库并推送

在 PowerShell 中执行（替换 YOUR_USERNAME 为你的 GitHub 用户名）：

```powershell
git remote add origin https://github.com/YOUR_USERNAME/atropine.git
git branch -M main
git push -u origin main
```

### 步骤 3：打标签标记稳定版

```powershell
git tag -a v0.4.0 -m "Stable release with pynvml GPU support"
git push origin v0.4.0
```

---

## 🔧 如果遇到问题

### 问题：权限被拒绝删除 .git/index.lock

**原因**: Git 进程可能卡住

**解决方案**:
1. 关闭所有终端窗口
2. 重启电脑（如有需要）
3. 重新打开 PowerShell 后重试

### 问题：Git 未找到

**解决方案**:
1. 访问 https://git-scm.com/download/win 下载安装
2. 安装时确保勾选 "Add Git to PATH"
3. 重启 PowerShell 后重试

### 问题：GitHub 推送失败

**原因**: 可能是认证问题

**解决方案**:
```powershell
# 检查远程仓库 URL
git remote -v

# 如需更换凭证，使用 HTTPS + Token（GitHub Personal Access Token）
git remote set-url origin https://YOUR_TOKEN@github.com/YOUR_USERNAME/atropine.git
```

---

## 📦 上传后的验证

推送成功后，访问你的 GitHub 仓库页面：

- 确认 README.md 正常显示
- 查看提交历史是否包含 "feat: Atropine v0.4.0..."
- 检查 Tags 列表中有 v0.4.0 标签
- 浏览源码目录结构

---

## 📝 版本说明

**版本**: v0.4.0 (Stable)  
**发布日期**: 2026-09-01  
**核心特性**:
- ✅ pynvml 双通道 GPU 监控（绕开 WOW64 重定向问题）
- ✅ TabBarView 实时切换机制
- ✅ 前后端数据契约统一
- ✅ IFEval/MMLU-Pro 评测引擎
- ✅ DeepSeek AI 推荐服务
- ✅ 历史评测记录管理