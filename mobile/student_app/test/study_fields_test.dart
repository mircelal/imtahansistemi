import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:student_app/core/models.dart';
import 'package:student_app/core/repositories.dart';
import 'package:student_app/design/theme.dart';
import 'package:student_app/features/auth/auth_controller.dart';
import 'package:student_app/features/profile/study_fields.dart';

final _student = <String, dynamic>{};

class _Repo extends PortalRepository {
  _Repo(super.ref);

  @override
  Future<void> updateProfile({
    String? fullName,
    String? phone,
    int? preferredRegionId,
    int? preferredAreaId,
    String? bio,
    String? schoolName,
    String? gradeLabel,
    int? gradeLevel,
    String? languageSection,
    String? foreignLanguage,
  }) async {
    _student.addAll({'grade_level': gradeLevel, 'language_section': languageSection, 'foreign_language': foreignLanguage});
  }
}

StudentProfile _profile() => StudentProfile.fromJson({'account': <String, dynamic>{}, 'student': {..._student}});

void main() {
  testWidgets('Missing grade and section are asked once and saved', (tester) async {
    _student.addAll({'grade_level': null, 'language_section': null});
    final container = ProviderContainer(overrides: [
      portalRepositoryProvider.overrideWith(_Repo.new),
      profileProvider.overrideWith((ref) async => _profile()),
    ]);
    addTearDown(container.dispose);
    await tester.pumpWidget(UncontrolledProviderScope(
      container: container,
      child: MaterialApp(theme: AppTheme.light, home: const Scaffold(body: StudyPrompt(child: SizedBox()))),
    ));
    await tester.pumpAndSettle();
    expect(find.text('Sinfinizi və bölmənizi seçin'), findsOneWidget);

    for (final (label, value) in [('Sinif', '6-cı sinif'), ('Bölmə', 'Rus'), ('Xarici dil', 'İngilis')]) {
      await tester.tap(find.text(label));
      await tester.pumpAndSettle();
      await tester.tap(find.text(value).last);
      await tester.pumpAndSettle();
    }
    await tester.tap(find.text('Yadda saxla'));
    await tester.pumpAndSettle();

    expect(_student, {'grade_level': 6, 'language_section': 'rus', 'foreign_language': 'ingilis'});
    expect(container.read(studyRevisionProvider), 1);
    expect(studySummary(_profile()), '6-cı sinif · Rus · İngilis');
  });
}
