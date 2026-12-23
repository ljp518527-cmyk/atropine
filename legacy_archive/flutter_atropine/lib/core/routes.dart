import 'package:flutter/material.dart';
import '../screens/benchmark_screen.dart';
import '../screens/hardware_screen.dart';
import '../screens/history_screen.dart';
import '../screens/recommend_screen.dart';
import '../screens/settings_screen.dart';

class AppRoutes {
  static const String benchmark = '/';
  static const String hardware = '/hardware';
  static const String history = '/history';
  static const String recommend = '/recommend';
  static const String settings = '/settings';

  static Route<dynamic> generateRoute(RouteSettings settings) {
    switch (settings.name) {
      case '/':
        return MaterialPageRoute(builder: (_) => const BenchmarkScreen());
      case hardware:
        return MaterialPageRoute(builder: (_) => const HardwareScreen());
      case history:
        return MaterialPageRoute(builder: (_) => const HistoryScreen());
      case recommend:
        return MaterialPageRoute(builder: (_) => const RecommendScreen());
      case AppRoutes.settings:
        return MaterialPageRoute(builder: (_) => const SettingsScreen());
      default:
        return MaterialPageRoute(
          builder: (_) => Scaffold(
            body: Center(
              child: Text('No route defined for ${settings.name}'),
            ),
          ),
        );
    }
  }
}
