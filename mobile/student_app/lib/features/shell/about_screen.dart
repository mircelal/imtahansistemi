import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:student_app/core/repositories.dart';
import 'package:student_app/design/theme.dart';
import 'package:student_app/features/shell/main_shell.dart';
import 'package:student_app/features/shell/powered_by_mirtech.dart';

class AboutScreen extends ConsumerWidget {
  const AboutScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final c = AppPalette.of(context);
    final settings = ref.watch(publicSettingsProvider);
    final isDark = Theme.of(context).brightness == Brightness.dark;

    return Scaffold(
      appBar: studentAppBar(context, 'Haqqında'),
      body: settings.when(
        data: (s) => ListView(
          padding: const EdgeInsets.fromLTRB(20, 12, 20, 40),
          children: [
            Container(
              padding: const EdgeInsets.all(22),
              decoration: BoxDecoration(
                borderRadius: BorderRadius.circular(24),
                border: Border.all(color: c.line),
                gradient: LinearGradient(
                  begin: Alignment.topLeft,
                  end: Alignment.bottomRight,
                  colors: [
                    c.card,
                    Color.lerp(c.card, c.brandSoft, isDark ? 0.35 : 0.6)!,
                  ],
                ),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    'HAQQINDA',
                    style: TextStyle(
                      fontSize: 11,
                      fontWeight: FontWeight.w700,
                      letterSpacing: 1.3,
                      color: c.muted,
                    ),
                  ),
                  const SizedBox(height: 8),
                  Text(
                    s.systemName,
                    style: Theme.of(context).textTheme.headlineSmall?.copyWith(
                          fontWeight: FontWeight.w800,
                          letterSpacing: -0.5,
                          color: c.ink,
                        ),
                  ),
                  const SizedBox(height: 16),
                  Text(
                    s.aboutText,
                    style: TextStyle(
                      color: c.ink,
                      fontSize: 15.5,
                      height: 1.55,
                      fontWeight: FontWeight.w400,
                    ),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 28),
            const PoweredByMirTech(compact: false),
          ],
        ),
        loading: () => const Center(child: CircularProgressIndicator()),
        error: (e, _) => Center(child: Text('$e', style: TextStyle(color: c.muted))),
      ),
    );
  }
}
