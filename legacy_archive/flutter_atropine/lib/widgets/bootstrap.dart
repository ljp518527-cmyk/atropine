import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../services/ollama_client.dart';
import '../services/hardware_scanner.dart';

/// 全局 ScaffoldMessenger Key（AppBootstrap 位于 MaterialApp 外层，
/// 无法通过 context 查找 messenger，故使用全局 Key 弹提示）
final GlobalKey<ScaffoldMessengerState> rootScaffoldMessengerKey =
    GlobalKey<ScaffoldMessengerState>();

/// 应用启动引导：
/// 1. App 启动后立即自动连接 Ollama（核心修复）
/// 2. 自动扫描硬件信息
/// 3. 连接失败时给出界面提示并在 5 秒后自动重试（最多 3 次）
class AppBootstrap extends StatefulWidget {
  final Widget child;

  const AppBootstrap({super.key, required this.child});

  @override
  State<AppBootstrap> createState() => _AppBootstrapState();
}

class _AppBootstrapState extends State<AppBootstrap> {
  int _retryCount = 0;
  static const int _maxRetry = 3;
  bool _notified = false;

  @override
  void initState() {
    super.initState();
    // 等首帧渲染完成后再连接，避免阻塞界面
    WidgetsBinding.instance.addPostFrameCallback((_) => _bootstrap());
  }

  Future<void> _bootstrap() async {
    final ollama = context.read<OllamaClient>();
    final hardware = context.read<HardwareScanner>();

    // 并行发起连接与硬件扫描
    await Future.wait([ollama.connect(), hardware.scan()]);

    if (!mounted) return;

    if (ollama.isConnected) {
      _retryCount = 0;
      _notified = false;
      return;
    }

    // 未连上：如果超过最大重试次数，弹提示；否则延时重试
    if (_retryCount >= _maxRetry) {
      if (!_notified) {
        _notified = true;
        _showDisconnectedNotice();
      }
      return;
    }

    _retryCount++;
    // 后端或 Ollama 可能刚启动，5 秒后自动重试
    Future.delayed(const Duration(seconds: 5), () {
      if (mounted) _bootstrap();
    });
  }

  void _showDisconnectedNotice() {
    final messenger = rootScaffoldMessengerKey.currentState;
    if (messenger == null) return;

    messenger.showSnackBar(
      SnackBar(
        content: const Text(
          '无法连接 Ollama（已尝试 3 次）\n'
          '请确认：1) 已运行 ollama serve  2) 已启动后端 python backend.py\n'
          '可在左侧菜单点击"重试连接"',
          style: TextStyle(fontSize: 13),
        ),
        backgroundColor: const Color(0xFF7f1d1d),
        duration: const Duration(seconds: 6),
        action: SnackBarAction(
          label: '重试',
          onPressed: () {
            context.read<OllamaClient>().connect();
          },
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return widget.child;
  }
}