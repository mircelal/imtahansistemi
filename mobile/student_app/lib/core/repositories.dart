import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:http_parser/http_parser.dart';
import 'package:student_app/core/api_client.dart';
import 'package:student_app/core/models.dart';
import 'package:student_app/core/token_store.dart';

final authRepositoryProvider = Provider((ref) => AuthRepository(ref));

class AuthRepository {
  AuthRepository(this._ref);
  final Ref _ref;

  Dio get _dio => _ref.read(dioProvider);
  TokenStore get _store => _ref.read(tokenStoreProvider);

  Future<AuthTokens> login({String? email, String? finCode, required String password}) async {
    final data = <String, dynamic>{'password': password};
    if (finCode != null && finCode.isNotEmpty) {
      data['fin_code'] = finCode;
    } else {
      data['email'] = email;
    }
    final res = await _dio.post('/api/auth/login', data: data);
    final tokens = AuthTokens.fromJson(res.data as Map<String, dynamic>);
    await _store.save(access: tokens.accessToken, refresh: tokens.refreshToken);
    return tokens;
  }

  /// Qaytarır: avtomatik yaranan iş nömrəsi (həm də giriş şifrəsi).
  Future<String?> register({
    required String finCode,
    required String fullName,
    String? email,
    String? phone,
    int? preferredRegionId,
    int? preferredAreaId,
    int? gradeLevel,
    String? languageSection,
  }) async {
    final res = await _dio.post('/api/auth/register-student', data: {
      if (gradeLevel != null) 'grade_level': gradeLevel,
      if (languageSection != null) 'language_section': languageSection,
      'fin_code': finCode,
      'full_name': fullName,
      if (email != null && email.isNotEmpty) 'email': email,
      if (phone != null) 'phone': phone,
      if (preferredRegionId != null) 'preferred_region_id': preferredRegionId,
      if (preferredAreaId != null) 'preferred_area_id': preferredAreaId,
    });
    final data = res.data as Map<String, dynamic>;
    final tokens = AuthTokens.fromJson(data);
    await _store.save(access: tokens.accessToken, refresh: tokens.refreshToken);
    return data['student_number'] as String?;
  }

  Future<UserMe> me() async {
    final res = await _dio.get('/api/auth/me');
    return UserMe.fromJson(res.data as Map<String, dynamic>);
  }

  Future<void> logout() async {
    final refresh = await _store.getRefresh();
    try {
      await _dio.post(
        '/api/auth/logout',
        data: refresh != null ? {'refresh_token': refresh} : null,
        options: Options(headers: {if (refresh != null) 'X-Refresh-Token': refresh}),
      );
    } catch (_) {}
    await _store.clear();
  }

  Future<void> deleteAccount() async {
    await _dio.delete('/api/auth/me');
    await _store.clear();
  }

  Future<bool> hasSession() async {
    final t = await _store.getAccess();
    return t != null && t.isNotEmpty;
  }
}

final catalogRepositoryProvider = Provider((ref) => CatalogRepository(ref));

class CatalogRepository {
  CatalogRepository(this._ref);
  final Ref _ref;
  Dio get _dio => _ref.read(dioProvider);

  Future<List<Region>> regions() async {
    final res = await _dio.get('/api/regions');
    return (res.data as List).map((e) => Region.fromJson(e as Map<String, dynamic>)).toList();
  }

  Future<List<Area>> areas(int regionId) async {
    final res = await _dio.get('/api/regions/$regionId/areas');
    return (res.data as List).map((e) => Area.fromJson(e as Map<String, dynamic>)).toList();
  }

  Future<List<CatalogExam>> exams({
    int? regionId,
    int? areaId,
    double? nearLat,
    double? nearLng,
    double? radiusKm,
  }) async {
    final res = await _dio.get('/api/student/exams', queryParameters: {
      if (regionId != null) 'region_id': regionId,
      if (areaId != null) 'area_id': areaId,
      if (nearLat != null) 'near_lat': nearLat,
      if (nearLng != null) 'near_lng': nearLng,
      if (radiusKm != null) 'radius_km': radiusKm,
    });
    return (res.data as List).map((e) => CatalogExam.fromJson(e as Map<String, dynamic>)).toList();
  }

  Future<ExamDetail> examDetail(int id) async {
    final res = await _dio.get('/api/student/exams/$id');
    return ExamDetail.fromJson(res.data as Map<String, dynamic>);
  }

  Future<CheckoutResult> checkout(int ticketId, {int quantity = 1}) async {
    // Ödəniş saytda — IAP / Apple-Google faizi yoxdur
    final res = await _dio.get('/api/student/tickets/$ticketId/pay-link');
    final data = res.data as Map<String, dynamic>;
    return CheckoutResult(
      checkoutUrl: data['checkout_url'] as String,
      publicId: 'web',
      driver: (data['channel'] as String?) ?? 'web',
    );
  }

  Future<List<SellingCourse>> sellingCourses(int ticketId) async {
    final res = await _dio.get('/api/public/tickets/$ticketId/selling-courses');
    return (res.data as List)
        .map((e) => SellingCourse.fromJson(e as Map<String, dynamic>))
        .toList();
  }
}

final portalRepositoryProvider = Provider((ref) => PortalRepository(ref));

class PortalRepository {
  PortalRepository(this._ref);
  final Ref _ref;
  Dio get _dio => _ref.read(dioProvider);

  Future<Map<String, dynamic>> seasonRating() async {
    final res = await _dio.get('/api/me/student/rating');
    return res.data as Map<String, dynamic>;
  }

  Future<StudentProfile> profile() async {
    final res = await _dio.get('/api/me/student');
    return StudentProfile.fromJson(res.data as Map<String, dynamic>);
  }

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
    await _dio.patch('/api/me/student', data: {
      if (fullName != null) 'full_name': fullName,
      if (phone != null) 'phone': phone,
      if (preferredRegionId != null) 'preferred_region_id': preferredRegionId,
      if (preferredAreaId != null) 'preferred_area_id': preferredAreaId,
      if (bio != null) 'bio': bio,
      if (schoolName != null) 'school_name': schoolName,
      if (gradeLabel != null) 'grade_label': gradeLabel,
      if (gradeLevel != null) 'grade_level': gradeLevel,
      if (languageSection != null) 'language_section': languageSection,
      if (foreignLanguage != null) 'foreign_language': foreignLanguage,
    });
  }

  Future<void> uploadAvatar(List<int> bytes, {String filename = 'avatar.jpg', String contentType = 'image/jpeg'}) async {
    final parts = contentType.split('/');
    final form = FormData.fromMap({
      'file': MultipartFile.fromBytes(
        bytes,
        filename: filename,
        contentType: MediaType(parts.first, parts.length > 1 ? parts[1] : 'jpeg'),
      ),
    });
    await _dio.post('/api/me/student/avatar', data: form);
  }

  String avatarUrl() => '${_dio.options.baseUrl}/api/me/student/avatar';

  Future<void> registerDevice({
    required String platform,
    required String pushToken,
    String? appVersion,
  }) async {
    await _dio.post('/api/me/student/devices', data: {
      'platform': platform,
      'push_token': pushToken,
      if (appVersion != null) 'app_version': appVersion,
    });
  }

  Future<void> unregisterDevice({required String pushToken}) async {
    await _dio.delete('/api/me/student/devices', data: {
      'push_token': pushToken,
    });
  }

  Future<NotificationPrefs> notificationPrefs() async {
    final res = await _dio.get('/api/me/student/notification-prefs');
    return NotificationPrefs.fromJson(res.data as Map<String, dynamic>);
  }

  Future<NotificationPrefs> updateNotificationPrefs(NotificationPrefs prefs) async {
    final res = await _dio.put('/api/me/student/notification-prefs', data: prefs.toJson());
    return NotificationPrefs.fromJson(res.data as Map<String, dynamic>);
  }

  Future<List<AppNotification>> notifications({int limit = 50}) async {
    final res = await _dio.get('/api/me/student/notifications', queryParameters: {'limit': limit});
    final list = res.data as List? ?? [];
    return list.map((e) => AppNotification.fromJson(e as Map<String, dynamic>)).toList();
  }

  Future<int> unreadNotificationCount() async {
    final res = await _dio.get('/api/me/student/notifications/unread-count');
    return (res.data as Map<String, dynamic>)['unread_count'] as int? ?? 0;
  }

  Future<void> markNotificationRead(int id) async {
    await _dio.post('/api/me/student/notifications/$id/read');
  }

  Future<void> markAllNotificationsRead() async {
    await _dio.post('/api/me/student/notifications/read-all');
  }

  Future<Map<String, dynamic>> examDetail(int examId) async {
    final res = await _dio.get('/api/me/student/exams/$examId');
    return res.data as Map<String, dynamic>;
  }

  Future<List<int>> admitPdf(int orderId, {String format = 'pdf'}) async {
    final res = await _dio.get<List<int>>(
      '/api/me/student/orders/$orderId/admit-pdf',
      queryParameters: {'format': format},
      options: Options(responseType: ResponseType.bytes),
    );
    return res.data ?? <int>[];
  }

  Future<List<Map<String, dynamic>>> certificates() async {
    final res = await _dio.get('/api/me/student/certificates');
    final list = res.data as List? ?? [];
    return list.cast<Map<String, dynamic>>();
  }

  Future<List<int>> certificatePdf(int id) async {
    final res = await _dio.get<List<int>>(
      '/api/me/student/certificates/$id/pdf',
      options: Options(responseType: ResponseType.bytes),
    );
    return res.data ?? <int>[];
  }

  Future<HomeFeed> homeFeed() async {
    final res = await _dio.get('/api/public/feed');
    return HomeFeed.fromJson(res.data as Map<String, dynamic>);
  }

  Future<ContentPost> feedDetail(int id) async {
    final res = await _dio.get('/api/public/feed/$id');
    return ContentPost.fromJson(res.data as Map<String, dynamic>);
  }

  Future<List<ContentComment>> feedComments(int id) async {
    final res = await _dio.get('/api/public/feed/$id/comments');
    final list = res.data as List? ?? [];
    return list.map((e) => ContentComment.fromJson(e as Map<String, dynamic>)).toList();
  }

  Future<({int likesCount, bool likedByMe})> toggleFeedLike(int id) async {
    final res = await _dio.post('/api/student/feed/$id/like');
    final j = res.data as Map<String, dynamic>;
    return (
      likesCount: (j['likes_count'] as num?)?.toInt() ?? 0,
      likedByMe: (j['liked_by_me'] as bool?) ?? false,
    );
  }

  Future<ContentComment> postFeedComment(int id, String body, {int? parentId}) async {
    final res = await _dio.post('/api/student/feed/$id/comments', data: {
      'body': body,
      if (parentId != null) 'parent_id': parentId,
    });
    return ContentComment.fromJson(res.data as Map<String, dynamic>);
  }

  Future<void> deleteFeedComment(int commentId) async {
    await _dio.delete('/api/student/feed/comments/$commentId');
  }

  Future<PublicSettings> publicSettings() async {
    final res = await _dio.get('/api/settings/public');
    return PublicSettings.fromJson(res.data as Map<String, dynamic>);
  }

  Future<List<MarketplaceCourse>> marketplaceCourses({
    String? q,
    int? regionId,
    int? areaId,
  }) async {
    final res = await _dio.get('/api/course-exam-sales/marketplace/courses', queryParameters: {
      if (q != null && q.trim().isNotEmpty) 'q': q.trim(),
      if (regionId != null) 'region_id': regionId,
      if (areaId != null) 'area_id': areaId,
    });
    final list = res.data as List<dynamic>? ?? const [];
    return list
        .map((e) => MarketplaceCourse.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  Future<MarketplaceCourse> marketplaceCourse(int courseId) async {
    final res = await _dio.get('/api/course-exam-sales/marketplace/courses/$courseId');
    return MarketplaceCourse.fromJson(res.data as Map<String, dynamic>);
  }

  Future<List<int>> marketplaceCourseLogo(int courseId) async {
    final res = await _dio.get<List<int>>(
      '/api/course-exam-sales/marketplace/courses/$courseId/logo',
      options: Options(responseType: ResponseType.bytes),
    );
    return res.data ?? <int>[];
  }

  Future<List<MarketplaceListing>> marketplaceListings(int courseId) async {
    final res = await _dio.get('/api/course-exam-sales/marketplace/courses/$courseId/listings');
    final list = res.data as List<dynamic>? ?? const [];
    return list
        .map((e) => MarketplaceListing.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  Future<List<MarketplaceListing>> marketplaceCompare(int listingId) async {
    final res = await _dio.get('/api/course-exam-sales/marketplace/listings/$listingId/compare');
    final list = res.data as List<dynamic>? ?? const [];
    return list.map((e) {
      final m = e as Map<String, dynamic>;
      return MarketplaceListing(
        listingId: m['listing_id'] as int,
        courseId: m['course_id'] as int,
        courseName: m['course_name'] as String? ?? '',
        examId: m['exam_id'] as int,
        examTitle: '',
        examTypeSlug: '',
        gradeLevel: 0,
        priceAmount: (m['price_amount'] as num?)?.toDouble() ?? 0,
        currency: m['currency'] as String? ?? 'AZN',
        regionName: m['region_name'] as String?,
        areaName: m['area_name'] as String?,
        applicationStatus: m['application_status'] as String?,
        priceSource: m['price_source'] as String?,
      );
    }).toList();
  }

  Future<ExamSaleApplication> createExamSaleApplication(int listingId) async {
    final res = await _dio.post('/api/course-exam-sales/applications', data: {
      'listing_id': listingId,
    });
    return ExamSaleApplication.fromJson(res.data as Map<String, dynamic>);
  }

  Future<List<ExamSaleApplication>> myExamSaleApplications() async {
    final res = await _dio.get('/api/course-exam-sales/applications/mine');
    final list = res.data as List<dynamic>? ?? const [];
    return list
        .map((e) => ExamSaleApplication.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  Future<ExamSaleApplication> cancelExamSaleApplication(int id, {String? reason}) async {
    final res = await _dio.post(
      '/api/course-exam-sales/applications/$id/cancel',
      data: {if (reason != null && reason.isNotEmpty) 'reason': reason},
    );
    return ExamSaleApplication.fromJson(res.data as Map<String, dynamic>);
  }
}

final homeFeedProvider = FutureProvider.autoDispose<HomeFeed>((ref) async {
  return ref.read(portalRepositoryProvider).homeFeed();
});

final publicSettingsProvider = FutureProvider.autoDispose<PublicSettings>((ref) async {
  return ref.read(portalRepositoryProvider).publicSettings();
});

final operatorRepositoryProvider = Provider((ref) => OperatorRepository(ref));

class OperatorRepository {
  OperatorRepository(this._ref);
  final Ref _ref;
  Dio get _dio => _ref.read(dioProvider);

  Future<Map<String, dynamic>> verify({String? qrPayload, int? orderId}) async {
    final res = await _dio.post('/api/operator/tickets/verify', data: {
      if (qrPayload != null) 'qr_payload': qrPayload,
      if (orderId != null) 'order_id': orderId,
    });
    return res.data as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> checkIn({String? qrPayload, int? orderId, bool force = false}) async {
    final res = await _dio.post('/api/operator/tickets/check-in', data: {
      if (qrPayload != null) 'qr_payload': qrPayload,
      if (orderId != null) 'order_id': orderId,
      'force': force,
    });
    return res.data as Map<String, dynamic>;
  }
}

final onlineExamRepositoryProvider = Provider((ref) => OnlineExamRepository(ref));

class OnlineExamRepository {
  OnlineExamRepository(this._ref);
  final Ref _ref;
  Dio get _dio => _ref.read(dioProvider);

  Future<OnlineSessions> sessions() async {
    final res = await _dio.get('/api/student/online-sessions');
    return OnlineSessions.fromJson(res.data as Map<String, dynamic>);
  }

  Future<SelfCheckExams> selfCheckExams() async {
    final res = await _dio.get('/api/student/self-check/exams');
    return SelfCheckExams.fromJson(res.data as Map<String, dynamic>);
  }

  Future<SelfCheckForm> selfCheckForm(int examId) async {
    final res = await _dio.get('/api/student/self-check/exams/$examId');
    return SelfCheckForm.fromJson(res.data as Map<String, dynamic>);
  }

  Future<SelfCheckRead> selfCheckRead(int examId, List<(List<int>, String)> images) async {
    final form = FormData();
    for (final (i, (bytes, name)) in images.indexed) {
      final png = name.toLowerCase().endsWith('.png');
      form.files.add(MapEntry(
        'files',
        MultipartFile.fromBytes(bytes,
            filename: 'sehife-${i + 1}.${png ? 'png' : 'jpg'}',
            contentType: MediaType('image', png ? 'png' : 'jpeg')),
      ));
    }
    final res = await _dio.post(
      '/api/student/self-check/exams/$examId/read',
      data: form,
      options: Options(receiveTimeout: const Duration(minutes: 3), sendTimeout: const Duration(minutes: 2)),
    );
    return SelfCheckRead.fromJson(res.data as Map<String, dynamic>);
  }

  Future<SelfCheckResult> selfCheck(int examId, {String? variant, required Map<String, String> answers}) async {
    final res = await _dio.post(
      '/api/student/self-check/exams/$examId/check',
      data: {'variant': variant, 'answers': answers},
      options: Options(receiveTimeout: const Duration(minutes: 3)),
    );
    return SelfCheckResult.fromJson(res.data as Map<String, dynamic>);
  }

  Future<OnlineExamAccess> access(int examId) async {
    final res = await _dio.get('/api/student/online-exams/$examId/access');
    return OnlineExamAccess.fromJson(res.data as Map<String, dynamic>);
  }

  Future<Map<String, dynamic>> enroll(int examId) async {
    final res = await _dio.post('/api/student/online-exams/$examId/enroll');
    return res.data as Map<String, dynamic>;
  }

  Future<OnlineAttempt> start(int examId) async {
    final res = await _dio.post('/api/student/online-exams/$examId/start');
    return OnlineAttempt.fromJson(res.data as Map<String, dynamic>);
  }

  Future<OnlineAttempt> getAttempt(int attemptId) async {
    final res = await _dio.get('/api/student/online-exams/attempts/$attemptId');
    return OnlineAttempt.fromJson(res.data as Map<String, dynamic>);
  }

  Future<void> saveAnswers(int attemptId, Map<String, String> answers) async {
    await _dio.put('/api/student/online-exams/attempts/$attemptId/answers', data: {
      'answers': answers,
    });
  }

  Future<Map<String, dynamic>> heartbeat(
    int attemptId, {
    List<Map<String, dynamic>> events = const [],
  }) async {
    final res = await _dio.post('/api/student/online-exams/attempts/$attemptId/heartbeat', data: {
      'events': events,
    });
    return res.data as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> submit(int attemptId) async {
    final res = await _dio.post('/api/student/online-exams/attempts/$attemptId/submit');
    return res.data as Map<String, dynamic>;
  }
}
