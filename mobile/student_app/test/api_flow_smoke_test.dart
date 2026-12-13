/// Canlı API + model parse smoke — qeydiyyatdan imtahan siyahısınadək.
///
/// `flutter test test/api_flow_smoke_test.dart`
import 'dart:math';

import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:student_app/core/config.dart';
import 'package:student_app/core/models.dart';

void main() {
  final dio = Dio(
    BaseOptions(
      baseUrl: AppConfig.apiOrigin,
      headers: {
        'Accept': 'application/json',
        'Content-Type': 'application/json',
        'X-Client': 'student-app/flutter-test',
      },
      validateStatus: (s) => s != null && s >= 200 && s < 300,
    ),
  );

  test('regions → register → me → profile → exams → detail → feed → login', () async {
    final regionsRes = await dio.get('/api/regions');
    final regions = (regionsRes.data as List)
        .map((e) => Region.fromJson(e as Map<String, dynamic>))
        .toList();
    expect(regions, isNotEmpty);

    final fin =
        'T${Random().nextInt(999999).toString().padLeft(6, '0')}'.substring(0, 7);
    final password = 'test1234';
    final reg = await dio.post('/api/auth/register-student', data: {
      'fin_code': fin,
      'full_name': 'Flutter Smoke $fin',
      'password': password,
      'preferred_region_id': regions.first.id,
    });
    final tokens = AuthTokens.fromJson(reg.data as Map<String, dynamic>);
    expect(tokens.accessToken, isNotEmpty);

    dio.options.headers['Authorization'] = 'Bearer ${tokens.accessToken}';

    final me = UserMe.fromJson((await dio.get('/api/auth/me')).data as Map<String, dynamic>);
    expect(me.role, 'student');
    expect(me.finCode, fin);
    expect(me.linkedStudentId, isNotNull);

    final profile = StudentProfile.fromJson(
      (await dio.get('/api/me/student')).data as Map<String, dynamic>,
    );
    expect(profile.finCode, fin);
    expect(profile.fullName, contains(fin));

    final exams = ((await dio.get('/api/student/exams')).data as List)
        .map((e) => CatalogExam.fromJson(e as Map<String, dynamic>))
        .toList();
    expect(exams, isNotEmpty);

    final detail = ExamDetail.fromJson(
      (await dio.get('/api/student/exams/${exams.first.id}')).data as Map<String, dynamic>,
    );
    expect(detail.id, exams.first.id);

    final feed = HomeFeed.fromJson(
      (await dio.get('/api/public/feed')).data as Map<String, dynamic>,
    );
    expect(feed, isNotNull);

    final settings = PublicSettings.fromJson(
      (await dio.get('/api/settings/public')).data as Map<String, dynamic>,
    );
    expect(settings, isNotNull);

    final login = await Dio(
      BaseOptions(
        baseUrl: AppConfig.apiOrigin,
        headers: {'Accept': 'application/json', 'Content-Type': 'application/json'},
      ),
    ).post('/api/auth/login', data: {'fin_code': fin, 'password': password});
    expect(AuthTokens.fromJson(login.data as Map<String, dynamic>).accessToken, isNotEmpty);
  });
}
