import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:intl/date_symbol_data_local.dart';
import 'package:student_app/app/app.dart';
import 'package:student_app/core/push_service.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await initializeDateFormatting('az');
  await PushService.init();
  runApp(const ProviderScope(child: StudentApp()));
}
