import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../services/ollama_client.dart';

class SettingsScreen extends StatefulWidget {
  const SettingsScreen({super.key});

  @override
  State<SettingsScreen> createState() => _SettingsScreenState();
}

class _SettingsScreenState extends State<SettingsScreen> {
  bool _testing = false;
  String? _testResult;

  Future<void> _testConnection() async {
    final client = context.read<OllamaClient>();
    setState(() {
      _testing = true;
      _testResult = null;
    });
    await client.connect();
    if (!mounted) return;
    setState(() {
      _testing = false;
      _testResult = client.isConnected
          ? '✅ 已连接（${client.models.length} 个模型）\n${client.models.join("\n")}'
          : '❌ 未连接\n请确认：\n1) ollama serve 已运行\n2) python backend.py 已启动';
    });
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('⚙️ 设置')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          _buildSection(context, 'Ollama 配置', [
            ListTile(
              title: const Text('后端地址'),
              subtitle: const Text('http://localhost:5000 (Flask 代理)'),
            ),
            ListTile(
              title: const Text('直连地址'),
              subtitle: const Text('http://localhost:11434 (Ollama)'),
            ),
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  SizedBox(
                    width: double.infinity,
                    child: ElevatedButton.icon(
                      onPressed: _testing ? null : _testConnection,
                      icon: _testing
                          ? const SizedBox(
                              width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2))
                          : const Icon(Icons.wifi_tethering),
                      label: Text(_testing ? '正在测试...' : '测试连接'),
                    ),
                  ),
                  if (_testResult != null) ...[
                    const SizedBox(height: 12),
                    Text(_testResult!, style: const TextStyle(fontSize: 12, height: 1.5)),
                  ],
                ],
              ),
            ),
          ]),
          _buildSection(context, '关于 Atropine', [
            const ListTile(
              title: Text('版本'),
              subtitle: Text('v0.4.0'),
            ),
            const ListTile(
              title: Text('更新日期'),
              subtitle: Text('2026-09-01'),
            ),
          ]),
          Container(
            margin: const EdgeInsets.only(top: 24),
            padding: const EdgeInsets.all(16),
            decoration: BoxDecoration(
              color: Theme.of(context).cardTheme.color,
              borderRadius: BorderRadius.circular(12),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: const [
                Text('📘 功能模块', style: TextStyle(fontWeight: FontWeight.bold)),
                SizedBox(height: 8),
                Text('• Phase 1 - 硬件采集 / Ollama 集成', style: TextStyle(fontSize: 12)),
                Text('• Phase 2 - 评测引擎 / 资源监控', style: TextStyle(fontSize: 12)),
                Text('• Phase 3 - 推荐引擎 / GUI 界面', style: TextStyle(fontSize: 12)),
                Text('• Phase 4 - Flutter 跨平台客户端', style: TextStyle(fontSize: 12)),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildSection(BuildContext context, String title, List<Widget> children) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Padding(
          padding: const EdgeInsets.symmetric(vertical: 8),
          child: Text(title, style: const TextStyle(fontSize: 14, fontWeight: FontWeight.bold)),
        ),
        Card(
          elevation: 1,
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
          child: Column(children: children),
        ),
        const SizedBox(height: 24),
      ],
    );
  }
}