import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:student_app/core/models.dart';
import 'package:student_app/features/auth/auth_controller.dart';
import 'package:student_app/features/auth/register_screen.dart';

int? _sentGrade;
String? _sentSection;

class _FakeAuth extends AuthController {
  @override
  Future<UserMe?> build() async => null;

  @override
  Future<UserMe> register({
    required String finCode,
    required String fullName,
    String? email,
    int? preferredRegionId,
    int? preferredAreaId,
    int? gradeLevel,
    String? languageSection,
    Future<void> Function(String workNumber)? onWorkNumber,
  }) async {
    await onWorkNumber?.call('1234566');
    _sentGrade = gradeLevel;
    _sentSection = languageSection;
    final user = UserMe(
      id: 1,
      email: '$finCode@fin.local',
      fullName: fullName,
      role: 'student',
      finCode: finCode,
      preferredRegionId: preferredRegionId,
      preferredAreaId: preferredAreaId,
      linkedStudentId: 9,
    );
    state = AsyncData(user);
    return user;
  }
}

void main() {
  testWidgets('Register form validates FIN and submits', (tester) async {
    await tester.binding.setSurfaceSize(const Size(390, 1200));
    addTearDown(() => tester.binding.setSurfaceSize(null));

    final router = GoRouter(
      initialLocation: '/register',
      routes: [
        GoRoute(path: '/register', builder: (_, __) => const RegisterScreen()),
        GoRoute(path: '/home', builder: (_, __) => const Scaffold(body: Text('HOME_OK'))),
        GoRoute(path: '/onboarding', builder: (_, __) => const SizedBox.shrink()),
        GoRoute(path: '/login', builder: (_, __) => const SizedBox.shrink()),
      ],
    );

    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          authStateProvider.overrideWith(_FakeAuth.new),
          regionsProvider.overrideWith((ref) async => [
                Region(id: 1, name: 'Bakı', slug: 'baki'),
              ]),
        ],
        child: MaterialApp.router(routerConfig: router),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Hesab yaradın'), findsOneWidget);

    await tester.enterText(find.byType(TextFormField).at(0), 'ABC');
    final submit = find.text('Hesab yarat və davam et');
    await tester.ensureVisible(submit);
    await tester.pumpAndSettle();
    await tester.tap(submit);
    await tester.pumpAndSettle();
    expect(find.textContaining('FIN 7'), findsOneWidget);

    await tester.enterText(find.byType(TextFormField).at(0), 'F123456');
    await tester.enterText(find.byType(TextFormField).at(1), 'Test Şagird');
    expect(find.text('Şifrə'), findsNothing);
    await tester.ensureVisible(submit);
    await tester.pumpAndSettle();
    await tester.tap(submit);
    await tester.pumpAndSettle();
    expect(find.text('Sinfi seçin'), findsOneWidget);
    expect(find.text('Bölməni seçin'), findsOneWidget);
    expect(find.text('HOME_OK'), findsNothing);

    await tester.tap(find.byType(DropdownButtonFormField<int>).first);
    await tester.pumpAndSettle();
    await tester.tap(find.text('3-ci sinif').last);
    await tester.pumpAndSettle();
    await tester.tap(find.byType(DropdownButtonFormField<String>));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Rus').last);
    await tester.pumpAndSettle();

    await tester.ensureVisible(submit);
    await tester.pumpAndSettle();
    await tester.tap(submit);
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 400));
    expect(find.text('1234566'), findsOneWidget);
    expect(find.text('HOME_OK'), findsNothing);
    await tester.tap(find.text('Davam et'));
    await tester.pumpAndSettle();

    expect(_sentGrade, 3);
    expect(_sentSection, 'rus');
    expect(find.text('HOME_OK'), findsOneWidget);
  });
}
