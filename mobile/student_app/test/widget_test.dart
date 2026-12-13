import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:student_app/features/auth/onboarding_screen.dart';

void main() {
  testWidgets('Onboarding shows brand and CTAs', (tester) async {
    await tester.binding.setSurfaceSize(const Size(390, 844));
    addTearDown(() => tester.binding.setSurfaceSize(null));

    await tester.pumpWidget(
      const ProviderScope(
        child: MaterialApp(home: OnboardingScreen()),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('bilgi'), findsOneWidget);
    expect(find.text('Davam et'), findsOneWidget);
    expect(find.textContaining('hesabım var'), findsOneWidget);

    // Keç → son slayd → qeydiyyat CTA
    await tester.tap(find.text('Keç'));
    await tester.pumpAndSettle();
    expect(find.textContaining('Qeydiyyat'), findsOneWidget);
  });
}
