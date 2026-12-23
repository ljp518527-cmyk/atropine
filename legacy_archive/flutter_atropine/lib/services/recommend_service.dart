import 'dart:convert';
import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;
import 'hardware_scanner.dart';

class RecommendService {
  String _host = 'http://localhost:5000';

  Future<Map<String, dynamic>> getRecommendation({
    required String scenario,
    HardwareScanner? hardware,
    List<Map<String, dynamic>> benchmarkData = const [],
  }) async {
    Map<String, dynamic> hardwareInfo = {};
    final raw = hardware?.hardwareInfo;
    if (raw is Map<String, dynamic>) {
      // hardwareInfo 存的是整个响应 {success,data:{cpu,memory,gpu,os}}
      // 后端 /api/recommend 需要的是 data 层以下的内容
      final nested = raw['data'];
      if (nested is Map<String, dynamic>) {
        hardwareInfo = nested;
      } else {
        hardwareInfo = raw;
      }
    }

    final response = await http
        .post(
          Uri.parse('$_host/api/recommend'),
          headers: {'Content-Type': 'application/json'},
          body: json.encode({
            'scenario': scenario,
            'hardware': hardwareInfo,
            'benchmark_data': benchmarkData,
          }),
        )
        .timeout(const Duration(seconds: 90));

    if (response.statusCode == 200) {
      final data = json.decode(utf8.decode(response.bodyBytes));
      if (data['success'] == true) {
        return data;
      }
      throw Exception(data['error'] ?? '推荐服务失败');
    }
    throw Exception('后端返回 HTTP ${response.statusCode}');
  }

  Future<void> setHost(String newHost) async {
    _host = newHost;
  }
}