import 'dart:async';
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../services/hardware_scanner.dart';

class HardwareScreen extends StatefulWidget {
  const HardwareScreen({super.key});

  @override
  State<HardwareScreen> createState() => _HardwareScreenState();
}

class _HardwareScreenState extends State<HardwareScreen> with SingleTickerProviderStateMixin {
  late TabController _tabController;
  Timer? _autoRefreshTimer;

  @override
  void initState() {
    super.initState();
    _tabController = TabController(length: 2, vsync: this);
    _tabController.addListener(_onTabChanged);

    // 初始化时先扫描一次
    Future.delayed(Duration.zero, () {
      if (mounted) {
        context.read<HardwareScanner>().scan();
      }
    });
  }

  @override
  void dispose() {
    _autoRefreshTimer?.cancel();
    _tabController.removeListener(_onTabChanged);
    _tabController.dispose();
    super.dispose();
  }

  void _onTabChanged() {
    if (_tabController.index == 1) {
      // 切到实时监控：立即扫描一次，随后每 2 秒轮询
      if (mounted) {
        context.read<HardwareScanner>().scan();
      }
      _startAutoRefresh();
    } else {
      _stopAutoRefresh();
    }
  }

  void _startAutoRefresh() {
    _autoRefreshTimer?.cancel();
    _autoRefreshTimer = Timer.periodic(const Duration(seconds: 2), (_) {
      if (mounted) {
        final scanner = context.read<HardwareScanner>();
        scanner.scan();
      }
    });
  }

  void _stopAutoRefresh() {
    _autoRefreshTimer?.cancel();
    _autoRefreshTimer = null;
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('🖥️ 硬件信息'),
        actions: [
          IconButton(
            icon: Icon(
              _tabController.index == 1 ? Icons.stop : Icons.refresh,
              color: _tabController.index == 1 ? Colors.red : Theme.of(context).colorScheme.primary,
            ),
            onPressed: () {
              if (_tabController.index == 0) {
                context.read<HardwareScanner>().scan();
              } else {
                _stopAutoRefresh();
                _tabController.animateTo(0);
              }
            },
          ),
        ],
        bottom: TabBar(
          controller: _tabController,
          tabs: const [
            Tab(icon: Icon(Icons.info_outline), text: '概览'),
            Tab(icon: Icon(Icons.speed), text: '实时监控'),
          ],
        ),
      ),
      body: TabBarView(
        controller: _tabController,
        children: [
          _buildOverviewTab(),
          _buildRealtimeTab(),
        ],
      ),
    );
  }

  Widget _buildOverviewTab() {
    return Consumer<HardwareScanner>(
      builder: (ctx, scanner, _) {
        final hw = scanner.hardwareInfo;

        // 仅当无数据且正在扫描时才显示加载圈（避免轮询闪烁）
        if (hw == null && scanner.isScanning) {
          return const Center(child: CircularProgressIndicator());
        }

        if (hw == null || !hw.containsKey('success')) {
          return Center(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                const Icon(Icons.error_outline, size: 64, color: Colors.red),
                const SizedBox(height: 16),
                const Text('无法获取硬件信息'),
                const SizedBox(height: 8),
                ElevatedButton(
                  onPressed: () => scanner.scan(),
                  child: const Text('重新扫描'),
                ),
              ],
            ),
          );
        }

        final data = hw['data'] as Map<String, dynamic>;

        return SingleChildScrollView(
          padding: const EdgeInsets.all(16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              if (scanner.isMock) ...[
                Container(
                  width: double.infinity,
                  padding: const EdgeInsets.all(12),
                  margin: const EdgeInsets.only(bottom: 16),
                  decoration: BoxDecoration(
                    color: const Color(0xFF78350f).withOpacity(0.3),
                    borderRadius: BorderRadius.circular(8),
                  ),
                  child: const Row(
                    children: [
                      Icon(Icons.warning_amber, color: Color(0xFFfbbf24), size: 20),
                      SizedBox(width: 8),
                      Expanded(
                        child: Text(
                          '⚠ 后端未连接，以下为模拟数据。请启动 python backend.py 后点击刷新获取真实硬件信息',
                          style: TextStyle(color: Color(0xFFfbbf24), fontSize: 12),
                        ),
                      ),
                    ],
                  ),
                ),
              ],
              _buildCard(context, '💻 处理器', [
                InfoRow(label: '型号', value: data['cpu']['model'] ?? 'N/A'),
                InfoRow(label: '核心 / 线程', value: '${data['cpu']['cores']} / ${data['cpu']['threads']}'),
                InfoRow(label: '当前频率', value: '${(data['cpu']['frequency_mhz'] ?? 0).toStringAsFixed(0)} MHz'),
              ]),
              const SizedBox(height: 16),
              _buildCard(context, '🧠 内存', [
                InfoRow(label: '总容量', value: '${data['memory']['total_gb']} GB'),
                InfoRow(label: '可用', value: '${data['memory']['available_gb']} GB'),
                InfoRow(
                  label: '已用',
                  value: '${data['memory']['used_percent']}%',
                  barValue: data['memory']['used_percent'],
                  barMax: 100,
                  barColor: data['memory']['used_percent'] > 80 ? const Color(0xFFF87171) : null,
                ),
              ]),
              const SizedBox(height: 16),
              _buildCard(context, '🎮 显卡 (GPU)', [
                InfoRow(label: '型号', value: data['gpu']['model'] ?? 'N/A'),
                if (data['gpu']['accelerated'] == true || data['gpu']['total_memory_mb'] != 0) ...[
                  InfoRow(label: '显存总量', value: '${data['gpu']['total_memory_mb']} MB'),
                  InfoRow(
                    label: '显存使用',
                    value: '${(data['gpu']['current_memory_mb'] ?? 0)} / ${(data['gpu']['total_memory_mb'] ?? 0)} MB',
                    barValue: data['gpu']['memory_used_percent'],
                    barMax: 100,
                  ),
                  InfoRow(label: 'GPU 负载', value: '${(data['gpu']['gpu_load_percent'] ?? 0).toStringAsFixed(1)}%'),
                  InfoRow(label: '温度', value: '${(data['gpu']['temperature_c'] ?? 0).toStringAsFixed(0)}°C'),
                ] else ...[
                  InfoRow(label: '型号', value: '未检测到 NVIDIA GPU'),
                  // 展示诊断信息（如果有）
                  if ((data['gpu']['detect_note'] ?? '') != '')
                    InfoRow(label: '诊断', value: data['gpu']['detect_note']),
                  InfoRow(label: '说明', value: '请确认已安装 NVIDIA 驱动 (nvidia-smi 可用)'),
                ],
                InfoRow(label: '驱动版本', value: data['gpu']['driver_version'] ?? 'N/A'),
                InfoRow(label: 'CUDA', value: data['gpu']['cuda'] ?? 'N/A'),
                InfoRow(
                  label: '加速就绪',
                  value: (data['gpu']['accelerated'] == true || data['gpu']['is_accelerated'] == true) ? '✅' : '❌',
                ),
              ]),
              const SizedBox(height: 16),
              _buildCard(context, '🪟 操作系统', [
                InfoRow(label: '名称', value: data['os']['name'] ?? 'Unknown'),
                InfoRow(label: '版本', value: data['os']['version'] ?? 'Unknown'),
                InfoRow(label: '架构', value: data['os']['architecture'] ?? 'Unknown'),
                InfoRow(label: '位宽', value: data['os']['is_64bit'] ? '64 位' : '32 位'),
              ]),
            ],
          ),
        );
      },
    );
  }

  Widget _buildRealtimeTab() {
    return Consumer<HardwareScanner>(
      builder: (ctx, scanner, _) {
        final hw = scanner.hardwareInfo;

        // 首次扫描中且尚无数据时显示加载圈
        if (scanner.isScanning && hw == null) {
          return const Center(child: CircularProgressIndicator());
        }

        if (hw == null || !hw.containsKey('success') || !hw['success']) {
          return Center(
            child: Column(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                const Icon(Icons.info_outline, size: 64, color: Colors.grey),
                const SizedBox(height: 16),
                Text(
                  hw != null && hw.containsKey('error')
                      ? '采集失败：${hw['error']}'
                      : '等待数据...\n点击下方"开始监控"按钮',
                  style: const TextStyle(color: Colors.grey),
                  textAlign: TextAlign.center,
                ),
                const SizedBox(height: 24),
                ElevatedButton.icon(
                  onPressed: () {
                    scanner.scan();
                    _startAutoRefresh();
                  },
                  icon: const Icon(Icons.play_arrow),
                  label: const Text('开始监控'),
                ),
              ],
            ),
          );
        }

        final data = hw['data'] as Map<String, dynamic>;
        final gpu = data['gpu'] as Map<String, dynamic>;

        return SingleChildScrollView(
          padding: const EdgeInsets.all(16),
          child: Column(
            children: [
              _buildGaugeCard(
                context,
                'GPU 温度',
                '${(gpu['temperature_c'] ?? 0).toStringAsFixed(0)}°C',
                Icons.thermostat,
                (gpu['temperature_c'] ?? 0).toDouble(),
                min: 30,
                max: 100,
                color: (gpu['temperature_c'] ?? 0) > 80 ? const Color(0xFFf87171) : const Color(0xFF38bdf8),
              ),
              const SizedBox(height: 16),
              _buildProgressCard(
                context,
                '显存使用',
                '${(gpu['current_memory_mb'] ?? 0).toStringAsFixed(0)} / ${(gpu['total_memory_mb'] ?? 0).toStringAsFixed(0)} MB',
                (gpu['memory_used_percent'] ?? 0).toDouble(),
                icon: Icons.memory,
                color: const Color(0xFF38bdf8),
              ),
              const SizedBox(height: 16),
              _buildProgressCard(
                context,
                'GPU 负载',
                '${(gpu['gpu_load_percent'] ?? 0).toStringAsFixed(0)}%',
                (gpu['gpu_load_percent'] ?? 0).toDouble(),
                icon: Icons.trending_up,
                color: const Color(0xFF38bdf8),
              ),
              const SizedBox(height: 16),
              if (data['cpu']['frequency_mhz'] != null && data['cpu']['frequency_mhz']! > 0) ...[
                _buildSimpleCard(
                  context,
                  'CPU 当前频率',
                  '${(data['cpu']['frequency_mhz'] ?? 0).toStringAsFixed(0)} MHz',
                  Icons.power_input,
                ),
              ],
              const SizedBox(height: 16),
              _buildProgressCard(
                context,
                '内存使用',
                '${(data['memory']['used_percent'] ?? 0).toStringAsFixed(0)}%',
                (data['memory']['used_percent'] ?? 0).toDouble(),
                icon: Icons.dns,
                color: const Color(0xFF38bdf8),
              ),
              const SizedBox(height: 24),
              Center(
                child: Text(
                  '数据每 2 秒自动刷新 • 点击右上角可停止监控',
                  style: TextStyle(fontSize: 12, color: Colors.grey[500]),
                ),
              ),
            ],
          ),
        );
      },
    );
  }

  Widget _buildGaugeCard(
    BuildContext context,
    String title,
    String value,
    IconData icon,
    double currentValue, {
    required double min,
    required double max,
    required Color color,
  }) {
    final percentage = ((currentValue - min) / (max - min)).clamp(0.0, 1.0);
    final arcAngle = 0.5 + (0.5 * percentage);

    return Card(
      elevation: 2,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          children: [
            Row(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                Icon(icon, color: color, size: 28),
                const SizedBox(width: 8),
                Text(title, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.bold)),
              ],
            ),
            const SizedBox(height: 20),
            Stack(
              alignment: Alignment.center,
              children: [
                Transform.rotate(
                  angle: -0.5 * 3.14159,
                  child: CustomPaint(
                    painter: SemiCircularArcPainter(
                      color: Colors.grey[700]!,
                      startAngle: -0.5 * 3.14159,
                      endAngle: 1.5 * 3.14159,
                      strokeWidth: 12,
                    ),
                    size: const Size(120, 60),
                  ),
                ),
                Transform.rotate(
                  angle: -0.5 * 3.14159,
                  child: CustomPaint(
                    painter: SemiCircularArcPainter(
                      color: color,
                      startAngle: -0.5 * 3.14159,
                      endAngle: arcAngle * 3.14159,
                      strokeWidth: 12,
                    ),
                    size: const Size(120, 60),
                  ),
                ),
                Positioned(
                  left: 0, right: 0, top: 30,
                  child: Column(
                    children: [
                      Text(value, style: const TextStyle(fontSize: 32, fontWeight: FontWeight.bold, color: Color(0xFFe2e8f0))),
                      const SizedBox(height: 4),
                      Text('℃', style: TextStyle(fontSize: 14, color: Colors.grey[400])),
                    ],
                  ),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildProgressCard(
    BuildContext context,
    String title,
    String value,
    double percentage, {
    required IconData icon,
    required Color color,
  }) {
    return Card(
      elevation: 2,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Icon(icon, color: color, size: 20),
                const SizedBox(width: 8),
                Text(title, style: const TextStyle(fontWeight: FontWeight.bold)),
                const Spacer(),
                Text(value, style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w500)),
              ],
            ),
            const SizedBox(height: 12),
            ClipRRect(
              borderRadius: BorderRadius.circular(6),
              child: LinearProgressIndicator(
                value: percentage / 100,
                backgroundColor: Colors.grey[800],
                valueColor: AlwaysStoppedAnimation<Color>(color),
                minHeight: 8,
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildSimpleCard(BuildContext context, String title, String value, IconData icon) {
    return Card(
      elevation: 2,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Row(
          children: [
            Icon(icon, color: Theme.of(context).colorScheme.primary, size: 24),
            const SizedBox(width: 16),
            Expanded(child: Text(title)),
            Text(value, style: const TextStyle(fontWeight: FontWeight.bold)),
          ],
        ),
      ),
    );
  }

  Widget _buildCard(BuildContext context, String title, List<Widget> children) {
    return Card(
      elevation: 2,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(title, style: Theme.of(context).textTheme.titleLarge),
          const Divider(),
          ...children,
        ]),
      ),
    );
  }
}

// 自定义半圆弧绘制器
class SemiCircularArcPainter extends CustomPainter {
  final Color color;
  final double startAngle;
  final double endAngle;
  final double strokeWidth;

  SemiCircularArcPainter({
    required this.color,
    required this.startAngle,
    required this.endAngle,
    required this.strokeWidth,
  });

  @override
  void paint(Canvas canvas, Size size) {
    final paint = Paint()
      ..color = color
      ..strokeWidth = strokeWidth
      ..style = PaintingStyle.stroke
      ..strokeCap = StrokeCap.round;

    final rect = Rect.fromLTWH(0, 0, size.width, size.height);
    canvas.drawArc(rect, startAngle, endAngle - startAngle, false, paint);
  }

  @override
  bool shouldRepaint(SemiCircularArcPainter oldDelegate) {
    return oldDelegate.color != color ||
           oldDelegate.startAngle != startAngle ||
           oldDelegate.endAngle != endAngle;
  }
}

class InfoRow extends StatelessWidget {
  final String label;
  final String value;
  final double? barValue;
  final double? barMax;
  final Color? barColor;

  const InfoRow({
    super.key,
    required this.label,
    required this.value,
    this.barValue,
    this.barMax,
    this.barColor,
  });

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            Text(label, style: TextStyle(color: Colors.grey[400])),
            Text(value, style: const TextStyle(fontWeight: FontWeight.w500)),
          ],
        ),
        if (barValue != null && barMax != null) ...[
          const SizedBox(height: 6),
          ClipRRect(
            borderRadius: BorderRadius.circular(4),
            child: LinearProgressIndicator(
              value: barValue! / barMax!,
              backgroundColor: Colors.grey[800],
              valueColor: AlwaysStoppedAnimation<Color>(barColor ?? Theme.of(context).colorScheme.primary),
              minHeight: 4,
            ),
          ),
        ],
      ],
    );
  }
}
