import 'package:flutter_test/flutter_test.dart';
import 'package:student_app/core/models.dart';
import 'package:student_app/features/online/online_sessions_screen.dart';

void main() {
  final kind = OnlineKind(label: '6-monitorinq', exams: [
    OnlineKindExam(examId: 1, gradeLevel: 6, languageSection: 'az'),
    OnlineKindExam(examId: 2, gradeLevel: 6, languageSection: 'rus'),
    OnlineKindExam(examId: 3, gradeLevel: 9, languageSection: 'az'),
  ]);

  test('profil sinif və dilinə uyğun imtahan seçilir', () {
    expect(matchingExams(kind, 6, 'rus').map((e) => e.examId), [2]);
  });

  test('profil boşdursa bütün imtahanlar qalır', () {
    expect(matchingExams(kind, null, null).length, 3);
    expect(matchingExams(kind, 6, null).map((e) => e.examId), [1, 2]);
  });
}
