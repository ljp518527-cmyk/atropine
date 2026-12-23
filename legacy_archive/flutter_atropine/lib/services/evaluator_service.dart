import 'dart:convert';
import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;
import '../models/benchmark_result.dart';

class EvaluatorService extends ChangeNotifier {
  String _host = 'http://localhost:5000';
  bool _isRunning = false;

  bool get isRunning => _isRunning;

  Future<BenchmarkResult?> runBenchmark({
    required String modelName,
    required int ifevalCount,
    required int mmluCount,
    required Function(int progress) onProgress,
  }) async {
    _isRunning = true;
    notifyListeners();

    try {
      onProgress(10);

      final response = await http
          .post(
            Uri.parse('$_host/api/benchmark/run'),
            headers: {'Content-Type': 'application/json'},
            body: json.encode({
              'model_name': modelName,
              'testset_config': {
                'ifeval_count': ifevalCount,
                'mmlu_count': mmluCount,
              },
            }),
          )
          // 真实评测可能耗时较长（含推理），给足超时
          .timeout(const Duration(minutes: 10));

      if (response.statusCode == 200) {
        final data = json.decode(utf8.decode(response.bodyBytes));
        if (data['success'] == true) {
          onProgress(100);
          final results = data['results'] as Map<String, dynamic>? ?? {};
          return BenchmarkResult(
            model: data['model']?.toString() ?? modelName,
            score: (results['normalized_score'] as num?)?.toDouble() ?? 0,
            speed: (results['avg_tokens_per_second'] as num?)?.toDouble() ?? 0,
            ttft: (results['avg_ttft_ms'] as num?)?.toDouble() ?? 0,
            vram: (results['peak_gpu_memory_mb'] as num?)?.toInt() ?? 0,
            cpu: (results['peak_cpu_percent'] as num?)?.toDouble() ?? 0,
            ram: (results['peak_ram_mb'] as num?)?.toInt() ?? 0,
            completed: (results['questions_completed'] as num?)?.toInt() ?? 0,
            total: (results['total_questions'] as num?)?.toInt() ?? 0,
            timestamp: DateTime.now(),
          );
        }
        debugPrint('Benchmark failed: ${data['error']}');
      } else {
        debugPrint('Benchmark HTTP ${response.statusCode}: ${response.body}');
      }

      return null;
    } catch (e) {
      debugPrint('Benchmark error: $e');
      rethrow; // 让界面展示真实错误，而非静默返回 mock
    } finally {
      _isRunning = false;
      notifyListeners();
    }
  }

  Future<void> setHost(String newHost) async {
    _host = newHost;
  }
}