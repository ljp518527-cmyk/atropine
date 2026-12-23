import 'dart:convert';
import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;

class HardwareScanner extends ChangeNotifier {
  Map<String, dynamic>? _hardwareInfo;
  bool _isScanning = false;
  bool _isMock = false;

  Map<String, dynamic>? get hardwareInfo => _hardwareInfo;
  bool get isScanning => _isScanning;
  bool get isMock => _isMock;

  /// 单次扫描硬件信息
  Future<void> scan() async {
    _isScanning = true;
    _isMock = false;
    notifyListeners();

    try {
      final response = await http
          .get(Uri.parse('http://localhost:5000/api/hardware'))
          .timeout(const Duration(seconds: 10));

      if (response.statusCode == 200) {
        final data = json.decode(utf8.decode(response.bodyBytes));
        if (data is Map<String, dynamic> && data['success'] == true) {
          _hardwareInfo = data;
        } else {
          throw Exception('后端返回失败: ${data['error']}');
        }
      } else {
        throw Exception('HTTP ${response.statusCode}');
      }
    } catch (e) {
      debugPrint('Hardware scan error: $e');
      _isMock = true;
      _hardwareInfo = _mockData(e.toString());
    } finally {
      _isScanning = false;
      notifyListeners();
    }
  }

  Map<String, dynamic> _mockData(String errorMsg) {
    return {
      'success': false,
      'is_mock': true,
      'error': errorMsg,
      'timestamp': DateTime.now().toIso8601String(),
      'data': {
        'cpu': {
          'model': 'AMD Ryzen 9 7945HX',
          'cores': 16,
          'threads': 32,
          'frequency_mhz': 2501,
        },
        'memory': {
          'total_gb': 32.0,
          'available_gb': 16.2,
          'used_percent': 49.0,
        },
        'gpu': {
          'model': 'NVIDIA GeForce RTX 4060 Laptop GPU',
          'vendor': 'NVIDIA',
          'total_memory_mb': 8192,
          'current_memory_mb': 0,
          'memory_used_percent': 0.0,
          'temperature_c': 0.0,
          'gpu_load_percent': 0.0,
          'driver_version': '572.xx',
          'cuda': 'detected',
          'accelerated': true,
        },
        'os': {
          'name': 'Windows',
          'version': '11',
          'architecture': 'AMD64',
          'is_64bit': true,
        }
      }
    };
  }

  @override
  void dispose() {
    super.dispose();
  }
}