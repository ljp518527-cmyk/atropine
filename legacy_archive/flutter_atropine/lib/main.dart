import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'core/theme.dart';
import 'core/routes.dart';
import 'services/ollama_client.dart';
import 'services/hardware_scanner.dart';
import 'widgets/bootstrap.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(const AtropineApp());
}

class AtropineApp extends StatelessWidget {
  const AtropineApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MultiProvider(
      providers: [
        ChangeNotifierProvider(create: (_) => OllamaClient()),
        ChangeNotifierProvider(create: (_) => HardwareScanner()),
      ],
      child: AppBootstrap(
        child: MaterialApp(
          title: 'Atropine',
          debugShowCheckedModeBanner: false,
          scaffoldMessengerKey: rootScaffoldMessengerKey,
          theme: AppTheme.lightTheme,
          darkTheme: AppTheme.darkTheme,
          themeMode: ThemeMode.dark, // 始终使用深色模式
          initialRoute: '/',
          onGenerateRoute: AppRoutes.generateRoute,
        ),
      ),
    );
  }
}
