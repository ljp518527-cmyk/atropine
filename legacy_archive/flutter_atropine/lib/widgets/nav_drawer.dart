import 'package:flutter/material.dart';
import '../core/routes.dart';
import '../services/ollama_client.dart';
import '../services/hardware_scanner.dart';
import 'package:provider/provider.dart';

const Color BG_NAV = Color(0xFF1e293b);
const Color CARD_ACTIVE = Color(0xFF1d2d50);
const Color FG_TEXT = Color(0xFFe2e8f0);
const Color ACCENT = Color(0xFF38bdf8);

class NavDrawer extends StatelessWidget {
  const NavDrawer({super.key});

  @override
  Widget build(BuildContext context) {
    return Drawer(
      backgroundColor: Theme.of(context).drawerTheme.backgroundColor ?? BG_NAV,
      child: SafeArea(
        child: Column(
          children: [
            // App header
            Container(
              height: 120,
              padding: const EdgeInsets.all(16),
              decoration: BoxDecoration(
                gradient: LinearGradient(
                  colors: [
                    Theme.of(context).colorScheme.primary ?? ACCENT,
                    Theme.of(context).colorScheme.secondary ?? ACCENT,
                  ],
                  begin: Alignment.topLeft,
                  end: Alignment.bottomRight,
                ),
              ),
              child: Row(
                children: [
                  Text('⚡ Atropine', style: Theme.of(context).textTheme.headlineSmall),
                ],
              ),
            ),

            // Navigation items
            Expanded(
              child: ListView(
                padding: EdgeInsets.zero,
                children: [
                  NavButton(
                    label: '快速评测',
                    icon: Icons.speed,
                    onTap: () => Navigator.pushNamedAndRemoveUntil(context, '/', (r) => false),
                    isSelected: true,
                  ),
                  NavButton(
                    label: '硬件信息',
                    icon: Icons.memory,
                    onTap: () => Navigator.pushNamed(context, AppRoutes.hardware),
                  ),
                  NavButton(
                    label: '历史记录',
                    icon: Icons.bar_chart,
                    onTap: () => Navigator.pushNamed(context, AppRoutes.history),
                  ),
                  NavButton(
                    label: '智能推荐',
                    icon: Icons.lightbulb_outline,
                    onTap: () => Navigator.pushNamed(context, AppRoutes.recommend),
                  ),
                  NavButton(
                    label: '设置',
                    icon: Icons.settings,
                    onTap: () => Navigator.pushNamed(context, AppRoutes.settings),
                  ),

                  // Status section
                  Container(
                    margin: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
                    padding: const EdgeInsets.all(12),
                    decoration: BoxDecoration(
                      color: Theme.of(context).cardTheme?.color ?? CARD_ACTIVE,
                      borderRadius: BorderRadius.circular(8),
                    ),
                    child: Consumer2<OllamaClient, HardwareScanner>(
                      builder: (ctx, client, scanner, _) => Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(
                            children: [
                              Icon(
                                client.isConnected ? Icons.check_circle : Icons.error,
                                color: client.isConnected ? const Color(0xFF4ade80) : const Color(0xFFf87171),
                                size: 18,
                              ),
                              const SizedBox(width: 8),
                              Expanded(
                                child: Text(
                                  client.isConnecting ? '正在连接 Ollama...' : (client.isConnected ? 'Ollama 已连接' : 'Ollama 未连接'),
                                  style: const TextStyle(fontSize: 12),
                                ),
                              ),
                              // 重试连接按钮（未连接时显示）
                              if (!client.isConnected)
                                IconButton(
                                  icon: const Icon(Icons.refresh, size: 18, color: ACCENT),
                                  visualDensity: VisualDensity.compact,
                                  tooltip: '重试连接',
                                  onPressed: () {
                                    client.connect();
                                    scanner.scan();
                                  },
                                ),
                            ],
                          ),
                          const SizedBox(height: 4),
                          Row(
                            children: [
                              Text(
                                '模型数：${client.models.length}',
                                style: TextStyle(color: Colors.grey[400], fontSize: 11),
                              ),
                              if (client.isConnected && client.mode == OllamaConnMode.direct) ...[
                                const SizedBox(width: 8),
                                Text(
                                  '(直连)',
                                  style: TextStyle(color: Colors.grey[500], fontSize: 10),
                                ),
                              ],
                            ],
                          ),
                          const SizedBox(height: 4),
                          // 未连接时给出引导提示
                          if (!client.isConnected)
                            Text(
                              '请先启动: ollama serve 与 python backend.py',
                              style: TextStyle(color: Colors.grey[500], fontSize: 10),
                            ),
                        ],
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class NavButton extends StatelessWidget {
  final String label;
  final IconData icon;
  final VoidCallback onTap;
  final bool isSelected;

  const NavButton({
    required this.label,
    required this.icon,
    required this.onTap,
    this.isSelected = false,
  });

  @override
  Widget build(BuildContext context) {
    return ListTile(
      leading: Icon(icon, color: isSelected ? ACCENT : Colors.grey),
      title: Text(label, style: TextStyle(color: isSelected ? ACCENT : FG_TEXT)),
      selected: isSelected,
      selectedTileColor: CARD_ACTIVE,
      tileColor: isSelected ? CARD_ACTIVE : null,
      onTap: onTap,
    );
  }
}
