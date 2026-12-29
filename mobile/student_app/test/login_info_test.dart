import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:student_app/core/models.dart';
import 'package:student_app/design/page_layout.dart';
import 'package:student_app/features/home/login_info.dart';

void main() {
  Future<void> show(WidgetTester tester, bool isPassword) async {
    final p = StudentProfile.fromJson({
      'account': <String, dynamic>{'fin_code': 'AB12CDE', 'password_is_work_number': isPassword},
      'student': <String, dynamic>{'student_number': '1234566'},
    });
    await tester.pumpWidget(MaterialApp(
      home: Scaffold(
        body: SizedBox(
          width: 320,
          child: BrandHeroCard(
            title: 'Salam',
            subtitle: 'Test',
            footer: LoginInfo(fin: p.finCode, workNumber: p.workNumber!, isPassword: p.passwordIsWorkNumber),
          ),
        ),
      ),
    ));
  }

  testWidgets('shows FIN and work number as password', (tester) async {
    await show(tester, true);
    expect(find.text('AB12CDE'), findsOneWidget);
    expect(find.text('Şifrə'), findsOneWidget);
    expect(find.text('1234566'), findsOneWidget);
    expect(find.textContaining('iş nömrənizdir'), findsOneWidget);
  });

  testWidgets('custom password is not shown as work number', (tester) async {
    await show(tester, false);
    expect(find.text('Şifrə'), findsNothing);
    expect(find.text('İş nömrəsi'), findsOneWidget);
  });
}
