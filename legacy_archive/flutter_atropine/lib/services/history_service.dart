import 'dart:convert';
import 'package:http/http.dart' as http;

class HistoryRecord {
  final String runId;
  final String date;
  final String model;
  final String testset;
  final double score;
  final double speed;
  final double ttft;
  final int vram;
  final double cpu;
  final int ram;
  final int completed;
  final int total;

  HistoryRecord({
    required this.runId,
    required this.date,
    required this.model,
    required this.testset,
    required this.score,
    required this.speed,
    required this.ttft,
    required this.vram,
    required this.cpu,
    required this.ram,
    required this.completed,
    required this.total,
  });

  factory HistoryRecord.fromJson(Map<String, dynamic> json) {
    return HistoryRecord(
      runId: json['run_id']?.toString() ?? '',
      date: json['date']?.toString() ?? '',
      model: json['model']?.toString() ?? 'N/A',
      testset: json['testset']?.toString() ?? 'N/A',
      score: (json['score'] as num?)?.toDouble() ?? 0,
      speed: (json['speed'] as num?)?.toDouble() ?? 0,
      ttft: (json['ttft'] as num?)?.toDouble() ?? 0,
      vram: (json['vram'] as num?)?.toInt() ?? 0,
      cpu: (json['cpu'] as num?)?.toDouble() ?? 0,
      ram: (json['ram'] as num?)?.toInt() ?? 0,
      completed: (json['completed'] as num?)?.toInt() ?? 0,
      total: (json['total'] as num?)?.toInt() ?? 0,
    );
  }
}

class HistoryService {
  String _host = 'http://localhost:5000';

  Future<List<HistoryRecord>> fetchHistory() async {
    final response =
        await http.get(Uri.parse('$_host/api/history')).timeout(const Duration(seconds: 10));

    if (response.statusCode == 200) {
      final data = json.decode(utf8.decode(response.bodyBytes));
      if (data['success'] == true && data['records'] is List) {
        return (data['records'] as List)
            .whereType<Map>()
            .map((e) => HistoryRecord.fromJson(Map<String, dynamic>.from(e)))
            .toList();
      }
    }
    return [];
  }

  Future<void> setHost(String newHost) async {
    _host = newHost;
  }
}