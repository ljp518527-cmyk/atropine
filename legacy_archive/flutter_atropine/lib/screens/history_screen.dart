import 'package:flutter/material.dart';
import '../services/history_service.dart';

class HistoryScreen extends StatefulWidget {
  const HistoryScreen({super.key});

  @override
  State<HistoryScreen> createState() => _HistoryScreenState();
}

class _HistoryScreenState extends State<HistoryScreen> {
  final _service = HistoryService();
  List<HistoryRecord>? _records;
  bool _loading = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final records = await _service.fetchHistory();
      if (!mounted) return;
      setState(() {
        _records = records;
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = '加载失败：$e\n（请确认 python backend.py 已启动）';
        _loading = false;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('📊 历史记录'),
        actions: [
          IconButton(icon: const Icon(Icons.refresh), onPressed: _load),
        ],
      ),
      body: _buildBody(),
    );
  }

  Widget _buildBody() {
    if (_loading) {
      return const Center(child: CircularProgressIndicator());
    }
    if (_error != null) {
      return Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Icon(Icons.error_outline, color: Colors.red, size: 48),
              const SizedBox(height: 12),
              Text(_error!, textAlign: TextAlign.center),
              const SizedBox(height: 16),
              ElevatedButton(onPressed: _load, child: const Text('重试')),
            ],
          ),
        ),
      );
    }

    final records = _records ?? [];
    if (records.isEmpty) {
      return const Center(child: Text('暂无评测记录\n请在"快速评测"中运行一次评测', textAlign: TextAlign.center));
    }

    return RefreshIndicator(
      onRefresh: _load,
      child: ListView.builder(
        padding: const EdgeInsets.all(16),
        itemCount: records.length,
        itemBuilder: (ctx, index) {
          final item = records[index];
          return Card(
            margin: const EdgeInsets.only(bottom: 12),
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
            child: ListTile(
              leading: Container(
                width: 50,
                height: 50,
                decoration: BoxDecoration(
                  color: Theme.of(context).colorScheme.primary.withOpacity(0.2),
                  borderRadius: BorderRadius.circular(8),
                ),
                child: const Icon(Icons.bar_chart, color: Color(0xFF38bdf8)),
              ),
              title: Text(item.model),
              subtitle: Text('${item.date} · ${item.testset}\n'
                  '完成 ${item.completed}/${item.total} 题'),
              isThreeLine: true,
              trailing: Column(
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  Text(
                    '${item.score.toStringAsFixed(1)}/100',
                    style: TextStyle(
                      fontWeight: FontWeight.bold,
                      fontSize: 16,
                      color: item.score >= 60 ? Colors.green : Colors.orange,
                    ),
                  ),
                  Text(
                    '${item.speed.toStringAsFixed(1)} t/s',
                    style: TextStyle(fontSize: 11, color: Colors.grey[400]),
                  ),
                ],
              ),
              onTap: () => _showDetailDialog(context, item),
            ),
          );
        },
      ),
    );
  }

  void _showDetailDialog(BuildContext context, HistoryRecord item) {
    showDialog(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(item.model),
        content: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const SizedBox(height: 12),
              _detailRow('测试集', item.testset),
              _detailRow('得分', '${item.score.toStringAsFixed(1)}/100'),
              _detailRow('推理速度', '${item.speed.toStringAsFixed(1)} tokens/s'),
              _detailRow('首字延迟', '${item.ttft.toStringAsFixed(0)} ms'),
              _detailRow('显存峰值', '${item.vram} MB'),
              _detailRow('CPU 峰值', '${item.cpu.toStringAsFixed(1)}%'),
              _detailRow('内存峰值', '${item.ram} MB'),
              _detailRow('完成情况', '${item.completed}/${item.total} 题'),
              _detailRow('时间', item.date),
            ],
          ),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('关闭')),
        ],
      ),
    );
  }

  Widget _detailRow(String label, String value) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 6),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Text(label, style: TextStyle(color: Colors.grey[400])),
          Text(value, style: const TextStyle(fontWeight: FontWeight.w500)),
        ],
      ),
    );
  }
}