class BenchmarkResult {
  final String model;
  final double score;
  final double speed;
  final double ttft;
  final int vram;
  final double cpu;
  final int ram;
  final int completed;
  final int total;
  final DateTime timestamp;

  BenchmarkResult({
    required this.model,
    required this.score,
    required this.speed,
    required this.ttft,
    required this.vram,
    required this.cpu,
    required this.ram,
    required this.completed,
    required this.total,
    required this.timestamp,
  });

  factory BenchmarkResult.fromJson(Map<String, dynamic> json) {
    return BenchmarkResult(
      model: json['model'] as String? ?? 'N/A',
      score: (json['score'] as num?)?.toDouble() ?? 0,
      speed: (json['speed'] as num?)?.toDouble() ?? 0,
      ttft: (json['ttft'] as num?)?.toDouble() ?? 0,
      vram: (json['vram'] as num?)?.toInt() ?? 0,
      cpu: (json['cpu'] as num?)?.toDouble() ?? 0,
      ram: (json['ram'] as num?)?.toInt() ?? 0,
      completed: (json['completed'] as num?)?.toInt() ?? 0,
      total: (json['total'] as num?)?.toInt() ?? 0,
      timestamp: DateTime.parse(json['timestamp'] as String? ?? DateTime.now().toIso8601String()),
    );
  }
}