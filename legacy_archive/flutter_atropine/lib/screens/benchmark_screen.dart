import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../widgets/nav_drawer.dart';
import '../core/routes.dart';
import '../services/ollama_client.dart';
import '../services/hardware_scanner.dart';
import '../services/evaluator_service.dart';
import '../models/benchmark_result.dart';

class BenchmarkScreen extends StatefulWidget {
  const BenchmarkScreen({super.key});

  @override
  State<BenchmarkScreen> createState() => _BenchmarkScreenState();
}

class _BenchmarkScreenState extends State<BenchmarkScreen> {
  final _evaluator = EvaluatorService();

  bool useIfEval = true;
  int ifevalCount = 5;
  bool useMMLU = false;
  int mmluCount = 3;

  String? _selectedModel;
  bool _isRunning = false;
  int _progress = 0;
  String? _error;
  BenchmarkResult? _lastResult;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      final client = context.read<OllamaClient>();
      final hardware = context.read<HardwareScanner>();
      if (!client.isConnected) client.connect();
      hardware.scan();
    });
  }

  Future<void> _startBenchmark() async {
    final client = context.read<OllamaClient>();
    final model = _selectedModel ?? (client.models.isNotEmpty ? client.models.first : null);

    if (model == null) {
      _showSnack('⚠ 请先连接 Ollama 并选择一个模型（已连接时可在下方选择）');
      return;
    }
    if (!useIfEval && !useMMLU) {
      _showSnack('⚠ 请至少选择一个测试集');
      return;
    }

    setState(() {
      _isRunning = true;
      _progress = 0;
      _error = null;
      _lastResult = null;
    });

    try {
      final result = await _evaluator.runBenchmark(
        modelName: model,
        ifevalCount: useIfEval ? ifevalCount : 0,
        mmluCount: useMMLU ? mmluCount : 0,
        onProgress: (p) {
          if (mounted) setState(() => _progress = p);
        },
      );

      if (!mounted) return;

      if (result == null) {
        setState(() {
          _isRunning = false;
          _error = '评测失败：后端返回失败，请查看后端窗口日志';
        });
        return;
      }

      setState(() {
        _isRunning = false;
        _lastResult = result;
      });
      _showResultDialog(result);
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _isRunning = false;
        _error = '评测失败：$e\n（请确认 python backend.py 与 ollama serve 均已启动）';
      });
    }
  }

  void _showSnack(String msg) {
    ScaffoldMessenger.of(context)
        .showSnackBar(SnackBar(content: Text(msg), duration: const Duration(seconds: 3)));
  }

  void _showResultDialog(BenchmarkResult result) {
    showDialog(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('✅ 评测完成'),
        content: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const SizedBox(height: 12),
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceAround,
                children: [
                  _metricCard('平均得分', '${result.score.toStringAsFixed(1)}/100', Icons.score),
                  _metricCard('推理速度', '${result.speed.toStringAsFixed(1)} t/s', Icons.speed),
                  _metricCard('首字延迟', '${(result.ttft / 1000).toStringAsFixed(1)}s', Icons.timer),
                ],
              ),
              const SizedBox(height: 16),
              Container(
                decoration: BoxDecoration(
                  color: Theme.of(context).cardTheme.color,
                  borderRadius: BorderRadius.circular(12),
                ),
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text('资源占用:', style: TextStyle(fontWeight: FontWeight.bold)),
                    const Divider(),
                    Text('GPU 显存峰值：${result.vram} MB'),
                    Text('CPU 使用率峰值：${result.cpu.toStringAsFixed(1)}%'),
                    Text('内存峰值：${result.ram} MB'),
                    const Divider(),
                    Text('模型：${result.model}'),
                    Text('完成：${result.completed}/${result.total} 题'),
                  ],
                ),
              ),
            ],
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx),
            child: const Text('关闭'),
          ),
        ],
      ),
    );
  }

  Widget _metricCard(String label, String value, IconData icon) {
    return Column(
      children: [
        Icon(icon, color: Theme.of(context).colorScheme.primary, size: 28),
        const SizedBox(height: 8),
        Text(value, style: const TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
        Text(label, style: const TextStyle(color: Colors.grey, fontSize: 12)),
      ],
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Atropine'),
        actions: [
          IconButton(
            icon: const Icon(Icons.history),
            onPressed: () => Navigator.pushNamed(context, AppRoutes.history),
          ),
          IconButton(
            icon: const Icon(Icons.settings),
            onPressed: () => Navigator.pushNamed(context, AppRoutes.settings),
          ),
        ],
      ),
      drawer: const NavDrawer(),
      body: SingleChildScrollView(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text(
              '快速评测中心',
              style: TextStyle(fontSize: 24, fontWeight: FontWeight.bold),
            ),
            const SizedBox(height: 8),
            const Text(
              '选择一个模型与测试集，评估其性能表现',
              style: TextStyle(color: Colors.grey),
            ),
            const SizedBox(height: 24),

            // 步骤 1：选择模型
            _buildSection(context, '步骤 1 · 选择模型', [
              Consumer<OllamaClient>(
                builder: (ctx, client, _) {
                  if (!client.isConnected) {
                    return const Text('⚠ Ollama 未连接，请在左侧抽屉点击"重试连接"',
                        style: TextStyle(color: Colors.orange, fontSize: 13));
                  }
                  if (client.models.isEmpty) {
                    return const Text('Ollama 已连接但无模型\n请运行：ollama pull llama3.2',
                        style: TextStyle(color: Colors.orange, fontSize: 13));
                  }
                  // 同步默认选中（仅当当前选择无效时）
                  final current = _selectedModel != null &&
                          client.models.contains(_selectedModel)
                      ? _selectedModel
                      : client.models.first;
                  return DropdownButtonFormField<String>(
                    value: current,
                    items: client.models.map((m) => DropdownMenuItem(value: m, child: Text(m))).toList(),
                    onChanged: (v) => setState(() => _selectedModel = v),
                    decoration: const InputDecoration(labelText: '模型名称'),
                  );
                },
              ),
            ]),
            const SizedBox(height: 16),

            // 步骤 2：选择测试集
            _buildSection(context, '步骤 2 · 选择测试集', [
              CheckboxListTile(
                title: const Text('IFEval（指令遵循）'),
                value: useIfEval,
                onChanged: (v) => setState(() => useIfEval = v ?? false),
                contentPadding: EdgeInsets.zero,
              ),
              if (useIfEval)
                Padding(
                  padding: const EdgeInsets.only(left: 56),
                  child: Slider(
                    value: ifevalCount.toDouble(),
                    min: 1,
                    max: 20,
                    divisions: 19,
                    label: ifevalCount.toString(),
                    onChanged: (v) => setState(() => ifevalCount = v.toInt()),
                  ),
                ),
              CheckboxListTile(
                title: const Text('MMLU-Pro（STEM 推理）'),
                value: useMMLU,
                onChanged: (v) => setState(() => useMMLU = v ?? false),
                contentPadding: EdgeInsets.zero,
              ),
              if (useMMLU)
                Padding(
                  padding: const EdgeInsets.only(left: 56),
                  child: Slider(
                    value: mmluCount.toDouble(),
                    min: 1,
                    max: 20,
                    divisions: 19,
                    label: mmluCount.toString(),
                    onChanged: (v) => setState(() => mmluCount = v.toInt()),
                  ),
                ),
            ]),
            const SizedBox(height: 16),

            // 步骤 3：执行评测
            _buildSection(context, '步骤 3 · 执行评测', [
              SizedBox(
                width: double.infinity,
                child: ElevatedButton.icon(
                  icon: _isRunning ? const Icon(Icons.pending) : const Icon(Icons.play_arrow),
                  label: Text(_isRunning ? '⏳ 评测中（可能需要数分钟）...' : '▶ 开始评测'),
                  onPressed: _isRunning ? null : _startBenchmark,
                ),
              ),
              if (_isRunning) ...[
                const SizedBox(height: 16),
                LinearProgressIndicator(value: _progress / 100),
                const SizedBox(height: 8),
                Center(child: Text('进度：$_progress%')),
              ],
              if (_error != null) ...[
                const SizedBox(height: 12),
                Container(
                  width: double.infinity,
                  padding: const EdgeInsets.all(12),
                  decoration: BoxDecoration(
                    color: const Color(0xFF7f1d1d).withOpacity(0.3),
                    borderRadius: BorderRadius.circular(8),
                  ),
                  child: Text(_error!, style: const TextStyle(color: Color(0xFFfca5a5), fontSize: 13)),
                ),
              ],
              if (_lastResult != null) ...[
                const SizedBox(height: 12),
                Row(
                  children: [
                    const Icon(Icons.check_circle, color: Colors.green, size: 16),
                    const SizedBox(width: 6),
                    Text('最近评测：${_lastResult!.model}',
                        style: const TextStyle(color: Colors.green, fontSize: 13)),
                    const SizedBox(width: 8),
                    Text('${_lastResult!.score.toStringAsFixed(1)}/100',
                        style: const TextStyle(color: Colors.green, fontSize: 13, fontWeight: FontWeight.bold)),
                  ],
                ),
              ],
            ]),
            const SizedBox(height: 24),
          ],
        ),
      ),
      bottomNavigationBar: Consumer<OllamaClient>(
        builder: (ctx, client, _) => Text(
          client.isConnected ? '● ${client.statusText}' : '● Ollama 未连接',
          style: TextStyle(
            fontSize: 12,
            color: client.isConnected ? Colors.green : Colors.red,
          ),
          textAlign: TextAlign.center,
        ),
      ),
    );
  }

  Widget _buildSection(BuildContext context, String title, List<Widget> children) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          title,
          style: const TextStyle(fontSize: 16, fontWeight: FontWeight.bold, color: Color(0xFF38bdf8)),
        ),
        const SizedBox(height: 12),
        Card(
          elevation: 2,
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(children: children),
          ),
        ),
        const SizedBox(height: 16),
      ],
    );
  }
}