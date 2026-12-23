import 'dart:convert';
import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;

/// 连接模式
enum OllamaConnMode { backend, direct, none }

class OllamaClient extends ChangeNotifier {
  /// Flask 后端（浏览器 CORS 需要走这个代理）
  String _backendHost = 'http://localhost:5000';

  /// Ollama 直连地址（后端不可用时回退；仅桌面端可直连）
  String _directHost = 'http://localhost:11434';

  bool _isConnected = false;
  List<String> _models = [];
  bool _isConnecting = false;

  /// 当前生效的连接模式
  OllamaConnMode _mode = OllamaConnMode.none;

  bool get isConnected => _isConnected;
  bool get isConnecting => _isConnecting;
  List<String> get models => _models;
  String get backendHost => _backendHost;
  String get directHost => _directHost;
  OllamaConnMode get mode => _mode;

  /// 连接状态文案（用于界面展示）
  String get statusText {
    if (_isConnected) {
      return _mode == OllamaConnMode.backend
          ? 'Ollama 已连接（经后端）'
          : 'Ollama 已连接（直连）';
    }
    return 'Ollama 未连接';
  }

  Future<void> connect() async {
    _isConnecting = true;
    notifyListeners();

    // 1) 优先尝试 Flask 后端（Web 端唯一合法路径）
    final viaBackend = await _tryBackend();
    if (viaBackend) {
      _isConnecting = false;
      notifyListeners();
      return;
    }

    // 2) 后端不可用时，回退直连 Ollama（桌面端可用，Web 端会因 CORS 失败）
    final viaDirect = await _tryDirect();
    if (viaDirect) {
      _isConnecting = false;
      notifyListeners();
      return;
    }

    _isConnected = false;
    _models = [];
    _mode = OllamaConnMode.none;
    _isConnecting = false;
    notifyListeners();
  }

  /// 尝试通过 Flask 后端连接
  Future<bool> _tryBackend() async {
    try {
      final health = await http
          .get(Uri.parse('$_backendHost/api/health'))
          .timeout(const Duration(seconds: 5));
      if (health.statusCode != 200) return false;

      // health 里带 ollama 探测结果；未探测到也继续尝试 models
      dynamic healthData;
      try {
        healthData = json.decode(health.body);
      } catch (_) {}

      // 后端自报 Ollama 不可用时，仍然尝试一下（某些版本未实现探测）
      final fetched = await _fetchModelsFrom('$_backendHost/api/models');
      if (fetched) {
        _mode = OllamaConnMode.backend;
        _isConnected = true;
        return true;
      }

      // 后端可达但 Ollama 未通
      if (healthData is Map &&
          healthData['ollama_connected'] == false) {
        _isConnected = false;
        return false;
      }

      return false;
    } catch (e) {
      debugPrint('[OllamaClient] 后端不可达: $e');
      return false;
    }
  }

  /// 尝试直连 Ollama
  Future<bool> _tryDirect() async {
    try {
      final fetched = await _fetchModelsFrom('$_directHost/api/tags');
      if (fetched) {
        _mode = OllamaConnMode.direct;
        _isConnected = true;
        return true;
      }
      return false;
    } catch (e) {
      debugPrint('[OllamaClient] 直连失败: $e');
      return false;
    }
  }

  /// 从指定地址拉取模型列表，返回是否成功
  Future<bool> _fetchModelsFrom(String url) async {
    try {
      final response = await http
          .get(Uri.parse(url))
          .timeout(const Duration(seconds: 8));
      if (response.statusCode != 200) return false;

      final Map<String, dynamic> data = json.decode(response.body);
      if (url.contains('api/models')) {
        // 后端包装格式：{success, connected, models: [...]}
        if (data['success'] == true && data['connected'] == true) {
          final raw = data['models'];
          if (raw is List) {
            _models = raw
                .map((e) => e is Map ? (e['name'] ?? e.toString()).toString() : e.toString())
                .cast<String>()
                .toList();
          } else {
            _models = [];
          }
          _checkBackendSuccess = true;
          return true;
        }
        return false;
      } else {
        // Ollama 原生格式：{models: [{name, ...}]}
        final raw = data['models'];
        if (raw is List) {
          _models = raw
              .map((e) => e is Map ? (e['name']?.toString() ?? '') : e.toString())
              .where((s) => s.isNotEmpty)
              .cast<String>()
              .toList();
          return true;
        }
        return false;
      }
    } catch (e) {
      debugPrint('[OllamaClient] 拉取模型失败 $url: $e');
      return false;
    }
  }

  Future<void> setHost(String newHost) async {
    _backendHost = newHost;
    await connect();
  }

  void updateModels(List<String> newModels) {
    _models = newModels;
    notifyListeners();
  }

  // 兼容旧代码的字段（_fetchModels 原逻辑保留引用）
  bool _checkBackendSuccess = false;
  bool get checkBackendSuccess => _checkBackendSuccess;
}