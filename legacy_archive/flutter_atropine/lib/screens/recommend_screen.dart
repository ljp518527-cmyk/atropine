import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../services/recommend_service.dart';
import '../services/hardware_scanner.dart';
import '../services/ollama_client.dart';

class RecommendScreen extends StatefulWidget {
  const RecommendScreen({super.key});

  @override
  State<RecommendScreen> createState() => _RecommendScreenState();
}

class _RecommendScreenState extends State<RecommendScreen> {
  final _service = RecommendService();
  String _scenario = 'balanced';
  bool _loading = false;
  String? _error;
  String? _suggestion;

  // 模拟评测数据（真实数据可后续从历史记录读取）
  List<Map<String, dynamic>> _benchmarkData = [];

  final List<Map<String, dynamic>> _scenarios = [
    {'id': 'speed', 'label': '⚡ 速度优先', 'desc': '侧重响应时间'},
    {'id': 'balanced', 'label': '⚖️ 平衡模式', 'desc': '默认选择'},
    {'id': 'quality', 'label': '🎯 质量优先', 'desc': '侧重准确率'},
    {'id': 'memory', 'label': '💾 低显存', 'desc': '优化占用'},
  ];

  Future<void> _generate() async {
    setState(() {
      _loading = true;
      _error = null;
    });

    final hardware = context.read<HardwareScanner>();

    try {
      final result = await _service.getRecommendation(
        scenario: _scenario,
        hardware: hardware,
        benchmarkData: _benchmarkData,
      );
      if (!mounted) return;
      setState(() {
        _suggestion = result['suggestion'] as String?;
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = '推荐生成失败：$e';
        _loading = false;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('💡 智能推荐')),
      body: SingleChildScrollView(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text(
              '基于您的硬件配置与评测数据，由 AI 生成推荐建议',
              style: TextStyle(color: Colors.grey),
            ),
            const SizedBox(height: 24),

            // Scenario selection
            const Text('场景偏好:', style: TextStyle(fontWeight: FontWeight.bold)),
            const SizedBox(height: 8),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: _scenarios.map((s) {
                final selected = s['id'] == _scenario;
                return ChoiceChip(
                  label: Text(s['label']!),
                  avatar: Icon(Icons.star, size: 16),
                  selected: selected,
                  onSelected: (_) => setState(() => _scenario = s['id'] as String),
                );
              }).toList(),
            ),

            // 已连接的模型提示
            Consumer<OllamaClient>(
              builder: (ctx, client, _) => Padding(
                padding: const EdgeInsets.only(top: 12),
                child: Text(
                  client.isConnected
                      ? '当前可用模型：${client.models.isEmpty ? "（无，请先 ollama pull）" : client.models.join("、")}'
                      : '⚠ Ollama 未连接，推荐将仅基于硬件配置',
                  style: const TextStyle(fontSize: 12, color: Colors.orange),
                ),
              ),
            ),
            const SizedBox(height: 24),

            // Generate button
            SizedBox(
              width: double.infinity,
              child: ElevatedButton.icon(
                onPressed: _loading ? null : _generate,
                icon: _loading
                    ? const SizedBox(
                        width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2))
                    : const Icon(Icons.auto_awesome),
                label: Text(_loading ? 'AI 分析中...' : '🔍 生成推荐建议'),
              ),
            ),
            if (_loading) ...[
              const SizedBox(height: 16),
              const LinearProgressIndicator(),
            ],
            if (_error != null) ...[
              const SizedBox(height: 16),
              Container(
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  color: const Color(0xFF7f1d1d).withOpacity(0.3),
                  borderRadius: BorderRadius.circular(8),
                ),
                child: Text(_error!, style: const TextStyle(color: Color(0xFFfca5a5))),
              ),
            ],
            const SizedBox(height: 32),

            // Recommendation result
            Card(
              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text('📝 推荐建议', style: TextStyle(fontWeight: FontWeight.bold)),
                    const Divider(),
                    if (_suggestion == null && _error == null)
                      const Text('点击上方按钮，DeepSeek AI 将基于您的硬件生成模型部署建议。')
                    else if (_suggestion != null)
                      _MarkdownText(text: _suggestion!),
                  ],
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// 简易 markdown 渲染（加粗、列表、标题）
class _MarkdownText extends StatelessWidget {
  final String text;
  const _MarkdownText({required this.text});

  @override
  Widget build(BuildContext context) {
    final lines = text.split('\n').where((l) => l.trim().isNotEmpty).toList();

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: lines.map((line) {
        final trimmed = line.trim();

        // 标题：**xxx** / ### xxx
        if (trimmed.startsWith('### ')) {
          return Padding(
            padding: const EdgeInsets.only(top: 8, bottom: 4),
            child: Text(trimmed.substring(4),
                style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 15)),
          );
        }
        if (trimmed.startsWith('**') && trimmed.endsWith('**')) {
          return Padding(
            padding: const EdgeInsets.only(top: 8, bottom: 4),
            child: Text(trimmed.substring(2, trimmed.length - 2),
                style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 14)),
          );
        }

        // 列表项
        if (trimmed.startsWith('•') || trimmed.startsWith('- ')) {
          return Padding(
            padding: const EdgeInsets.only(bottom: 6, left: 4),
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text('•  ', style: TextStyle(color: Color(0xFF38bdf8))),
                Expanded(
                  child: Text(_stripBold(trimmed),
                      style: TextStyle(color: Colors.grey[300], fontSize: 13, height: 1.5)),
                ),
              ],
            ),
          );
        }

        return Padding(
          padding: const EdgeInsets.only(bottom: 6),
          child: Text(_stripBold(trimmed),
              style: TextStyle(color: Colors.grey[300], fontSize: 13, height: 1.5)),
        );
      }).toList(),
    );
  }

  String _stripBold(String s) => s.replaceAll('**', '');
}