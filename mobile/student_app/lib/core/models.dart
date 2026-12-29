import 'package:student_app/core/config.dart';

String? resolveMediaUrl(String? raw) {
  final u = (raw ?? '').trim();
  if (u.isEmpty) return null;
  if (u.startsWith('http://') || u.startsWith('https://') || u.startsWith('blob:')) return u;
  if (u.startsWith('/')) return '${AppConfig.apiOrigin}$u';
  return '${AppConfig.apiOrigin}/$u';
}

class AuthTokens {
  AuthTokens({required this.accessToken, this.refreshToken, this.expiresIn});

  final String accessToken;
  final String? refreshToken;
  final int? expiresIn;

  factory AuthTokens.fromJson(Map<String, dynamic> j) => AuthTokens(
        accessToken: j['access_token'] as String,
        refreshToken: j['refresh_token'] as String?,
        expiresIn: j['expires_in'] as int?,
      );
}

class UserMe {
  UserMe({
    required this.id,
    required this.email,
    required this.fullName,
    required this.role,
    this.finCode,
    this.phone,
    this.preferredRegionId,
    this.preferredAreaId,
    this.linkedStudentId,
    this.hasAvatar = false,
    this.bio,
    this.schoolName,
    this.gradeLabel,
  });

  final int id;
  final String email;
  final String fullName;
  final String role;
  final String? finCode;
  final String? phone;
  final int? preferredRegionId;
  final int? preferredAreaId;
  final int? linkedStudentId;
  final bool hasAvatar;
  final String? bio;
  final String? schoolName;
  final String? gradeLabel;

  factory UserMe.fromJson(Map<String, dynamic> j) => UserMe(
        id: j['id'] as int,
        email: j['email'] as String,
        fullName: j['full_name'] as String,
        role: j['role'] as String,
        finCode: j['fin_code'] as String?,
        phone: j['phone'] as String?,
        preferredRegionId: j['preferred_region_id'] as int?,
        preferredAreaId: j['preferred_area_id'] as int?,
        linkedStudentId: j['linked_student_id'] as int?,
        hasAvatar: (j['has_avatar'] as bool?) ?? false,
        bio: j['bio'] as String?,
        schoolName: j['school_name'] as String?,
        gradeLabel: j['grade_label'] as String?,
      );

  UserMe copyWith({bool? hasAvatar}) => UserMe(
        id: id,
        email: email,
        fullName: fullName,
        role: role,
        finCode: finCode,
        phone: phone,
        preferredRegionId: preferredRegionId,
        preferredAreaId: preferredAreaId,
        linkedStudentId: linkedStudentId,
        hasAvatar: hasAvatar ?? this.hasAvatar,
        bio: bio,
        schoolName: schoolName,
        gradeLabel: gradeLabel,
      );
}

class Region {
  Region({required this.id, required this.name, required this.slug, this.latitude, this.longitude});
  final int id;
  final String name;
  final String slug;
  final double? latitude;
  final double? longitude;
  factory Region.fromJson(Map<String, dynamic> j) => Region(
        id: j['id'] as int,
        name: j['name'] as String,
        slug: j['slug'] as String,
        latitude: (j['latitude'] as num?)?.toDouble(),
        longitude: (j['longitude'] as num?)?.toDouble(),
      );
}

class Area {
  Area({required this.id, required this.regionId, required this.name, this.slug = ''});
  final int id;
  final int regionId;
  final String name;
  final String slug;
  factory Area.fromJson(Map<String, dynamic> j) => Area(
        id: j['id'] as int,
        regionId: j['region_id'] as int,
        name: j['name'] as String,
        slug: j['slug'] as String? ?? '',
      );
}

class CatalogExam {
  CatalogExam({
    required this.id,
    required this.title,
    this.description,
    this.scheduledAt,
    this.lifecycleStatus,
    this.regionName,
    this.areaName,
    this.venueName,
    this.city,
    this.minTicketPrice,
    this.listPriceAmount,
    this.listPriceCurrency = 'AZN',
    this.ticketsAvailable = 0,
    this.latitude,
    this.longitude,
    this.distanceKm,
    this.examCategory,
    this.deliveryMode = 'in_person',
    this.durationMinutes,
  });

  final int id;
  final String title;
  final String? description;
  final DateTime? scheduledAt;
  final String? lifecycleStatus;
  final String? regionName;
  final String? areaName;
  final String? venueName;
  final String? city;
  final double? minTicketPrice;
  final double? listPriceAmount;
  final String listPriceCurrency;
  final int ticketsAvailable;
  final double? latitude;
  final double? longitude;
  final double? distanceKm;
  final String? examCategory;
  final String deliveryMode;
  final int? durationMinutes;

  bool get isOnline => deliveryMode == 'online' || deliveryMode == 'hybrid';

  factory CatalogExam.fromJson(Map<String, dynamic> j) => CatalogExam(
        id: j['id'] as int,
        title: j['title'] as String,
        description: j['description'] as String?,
        scheduledAt: j['scheduled_at'] != null ? DateTime.tryParse(j['scheduled_at'] as String) : null,
        lifecycleStatus: j['lifecycle_status'] as String?,
        regionName: j['region_name'] as String?,
        areaName: j['area_name'] as String?,
        venueName: j['venue_name'] as String?,
        city: j['city'] as String?,
        minTicketPrice: (j['min_ticket_price'] as num?)?.toDouble(),
        listPriceAmount: (j['list_price_amount'] as num?)?.toDouble(),
        listPriceCurrency: (j['list_price_currency'] as String?) ?? 'AZN',
        ticketsAvailable: (j['tickets_available'] as num?)?.toInt() ?? 0,
        latitude: (j['latitude'] as num?)?.toDouble(),
        longitude: (j['longitude'] as num?)?.toDouble(),
        distanceKm: (j['distance_km'] as num?)?.toDouble(),
        examCategory: j['exam_category'] as String?,
        deliveryMode: (j['delivery_mode'] as String?) ?? 'in_person',
        durationMinutes: j['duration_minutes'] as int?,
      );
}

class CatalogTicket {
  CatalogTicket({
    required this.id,
    required this.title,
    required this.priceAmount,
    required this.currency,
    this.remainingQuota,
    this.saleStatus,
  });

  final int id;
  final String title;
  final double priceAmount;
  final String currency;
  final int? remainingQuota;
  final String? saleStatus;

  factory CatalogTicket.fromJson(Map<String, dynamic> j) => CatalogTicket(
        id: j['id'] as int,
        title: j['title'] as String,
        priceAmount: (j['price_amount'] as num).toDouble(),
        currency: (j['currency'] as String?) ?? 'AZN',
        remainingQuota: j['remaining_quota'] as int?,
        saleStatus: j['sale_status'] as String?,
      );
}

class ExamDetail extends CatalogExam {
  ExamDetail({
    required super.id,
    required super.title,
    super.description,
    super.scheduledAt,
    super.lifecycleStatus,
    super.regionName,
    super.areaName,
    super.venueName,
    super.city,
    super.minTicketPrice,
    super.listPriceAmount,
    super.listPriceCurrency,
    super.ticketsAvailable,
    super.latitude,
    super.longitude,
    super.distanceKm,
    super.examCategory,
    super.deliveryMode,
    super.durationMinutes,
    required this.tickets,
  });

  final List<CatalogTicket> tickets;

  factory ExamDetail.fromJson(Map<String, dynamic> j) {
    final base = CatalogExam.fromJson(j);
    final tickets = ((j['tickets'] as List?) ?? [])
        .map((e) => CatalogTicket.fromJson(e as Map<String, dynamic>))
        .toList();
    return ExamDetail(
      id: base.id,
      title: base.title,
      description: base.description,
      scheduledAt: base.scheduledAt,
      lifecycleStatus: base.lifecycleStatus,
      regionName: base.regionName,
      areaName: base.areaName,
      venueName: base.venueName,
      city: base.city,
      minTicketPrice: base.minTicketPrice,
      listPriceAmount: base.listPriceAmount,
      listPriceCurrency: base.listPriceCurrency,
      ticketsAvailable: base.ticketsAvailable,
      latitude: base.latitude,
      longitude: base.longitude,
      distanceKm: base.distanceKm,
      examCategory: base.examCategory,
      deliveryMode: base.deliveryMode,
      durationMinutes: base.durationMinutes,
      tickets: tickets,
    );
  }
}

class OnlineExamAccess {
  OnlineExamAccess({
    required this.examId,
    required this.title,
    this.description,
    required this.isFree,
    required this.priceAmount,
    this.currency = 'AZN',
    this.scheduledAt,
    this.endsAt,
    this.durationMinutes,
    this.maxLeaveCount,
    this.timingMode = 'sync',
    this.maxAttempts = 1,
    this.attemptsUsed = 0,
    this.attemptsLeft = 1,
    this.navigationMode = 'free',
    this.resultsPolicy = 'immediate',
    this.resultsAvailable = false,
    required this.serverNow,
    required this.windowPhase,
    required this.entitled,
    this.entitlementReason,
    this.attemptId,
    this.attemptStatus,
    this.attemptNo,
    this.questionCount = 0,
    this.canStart = false,
    this.canResume = false,
    this.canViewResult = false,
    this.paymentPath = 'free',
    this.hasPaidTickets = false,
    this.readyForStart = true,
    this.readyMessage,
  });

  final int examId;
  final String title;
  final String? description;
  final bool isFree;
  final double priceAmount;
  final String currency;
  final DateTime? scheduledAt;
  final DateTime? endsAt;
  final int? durationMinutes;
  final int? maxLeaveCount;
  final String timingMode;
  final int maxAttempts;
  final int attemptsUsed;
  final int attemptsLeft;
  final String navigationMode;
  final String resultsPolicy;
  final bool resultsAvailable;
  final DateTime serverNow;
  final String windowPhase;
  final bool entitled;
  final String? entitlementReason;
  final String paymentPath;
  final bool hasPaidTickets;
  final int? attemptId;
  final String? attemptStatus;
  final int? attemptNo;
  final int questionCount;
  final bool canStart;
  final bool canResume;
  final bool canViewResult;
  final bool readyForStart;
  final String? readyMessage;

  bool get isFlexibleTiming => timingMode == 'flexible';
  bool get noBackNavigation => navigationMode == 'no_back';

  factory OnlineExamAccess.fromJson(Map<String, dynamic> j) => OnlineExamAccess(
        examId: j['exam_id'] as int,
        title: j['title'] as String,
        description: j['description'] as String?,
        isFree: (j['is_free'] as bool?) ?? false,
        priceAmount: (j['price_amount'] as num?)?.toDouble() ?? 0,
        currency: (j['currency'] as String?) ?? 'AZN',
        scheduledAt: j['scheduled_at'] != null ? DateTime.tryParse(j['scheduled_at'] as String) : null,
        endsAt: j['ends_at'] != null ? DateTime.tryParse(j['ends_at'] as String) : null,
        durationMinutes: j['duration_minutes'] as int?,
        maxLeaveCount: j['max_leave_count'] as int?,
        timingMode: (j['timing_mode'] as String?) ?? 'sync',
        maxAttempts: (j['max_attempts'] as int?) ?? 1,
        attemptsUsed: (j['attempts_used'] as int?) ?? 0,
        attemptsLeft: (j['attempts_left'] as int?) ?? 1,
        navigationMode: (j['navigation_mode'] as String?) ?? 'free',
        resultsPolicy: (j['results_policy'] as String?) ?? 'immediate',
        resultsAvailable: (j['results_available'] as bool?) ?? false,
        serverNow: DateTime.tryParse(j['server_now'] as String? ?? '') ?? DateTime.now().toUtc(),
        windowPhase: (j['window_phase'] as String?) ?? 'before',
        entitled: (j['entitled'] as bool?) ?? false,
        entitlementReason: j['entitlement_reason'] as String?,
        paymentPath: (j['payment_path'] as String?) ?? 'free',
        hasPaidTickets: (j['has_paid_tickets'] as bool?) ?? false,
        attemptId: j['attempt_id'] as int?,
        attemptStatus: j['attempt_status'] as String?,
        attemptNo: j['attempt_no'] as int?,
        questionCount: (j['question_count'] as int?) ?? 0,
        canStart: (j['can_start'] as bool?) ?? false,
        canResume: (j['can_resume'] as bool?) ?? false,
        canViewResult: (j['can_view_result'] as bool?) ?? false,
        readyForStart: (j['ready_for_start'] as bool?) ?? true,
        readyMessage: j['ready_message'] as String?,
      );
}

class OnlineQuestion {
  OnlineQuestion({
    required this.id,
    required this.orderIndex,
    this.displayNo,
    required this.qtype,
    required this.stem,
    this.options,
    this.points = 1,
    this.multi = false,
  });

  final int id;
  final int orderIndex;
  final int? displayNo;
  final String qtype;
  final String stem;
  final dynamic options;
  final double points;

  /// Bir neçə düzgün variant ola bilər — hamısı seçilməlidir.
  final bool multi;

  int get number => displayNo ?? orderIndex;

  factory OnlineQuestion.fromJson(Map<String, dynamic> j) => OnlineQuestion(
        id: j['id'] as int,
        orderIndex: j['order_index'] as int,
        displayNo: j['display_no'] as int?,
        qtype: j['qtype'] as String,
        stem: j['stem'] as String,
        options: j['options'],
        points: (j['points'] as num?)?.toDouble() ?? 1,
        multi: j['multi'] == true,
      );

  List<MapEntry<String, String>> get optionEntries {
    final o = options;
    if (o is Map) {
      // Preserve server order (shuffle_options); do not alphabetically sort.
      final secret = {'correct', 'correct_key', 'correctKey', 'choices', 'answer'};
      final keys = o.keys
          .map((e) => e.toString())
          .where((k) => !secret.contains(k) && o[k] is! Map && o[k] is! List)
          .toList();
      return keys.map((k) => MapEntry(k.toUpperCase(), o[k]?.toString() ?? k)).toList();
    }
    if (o is List) {
      const letters = ['A', 'B', 'C', 'D', 'E'];
      return [
        for (var i = 0; i < o.length && i < letters.length; i++)
          MapEntry(letters[i], o[i]?.toString() ?? letters[i]),
      ];
    }
    return const [];
  }
}

class OnlineAttempt {
  OnlineAttempt({
    required this.id,
    required this.examId,
    this.attemptNo = 1,
    required this.status,
    required this.startedAt,
    required this.deadlineAt,
    this.submittedAt,
    required this.serverNow,
    required this.secondsRemaining,
    this.leaveCount = 0,
    this.leaveSecondsTotal = 0,
    this.maxLeaveCount,
    this.navigationMode = 'free',
    this.closeReason,
    required this.answers,
    required this.questions,
    this.score,
    this.maxScore,
    this.scoreBreakdown = const {},
    this.showResults = false,
  });

  final int id;
  final int examId;
  final int attemptNo;
  final String status;
  final DateTime startedAt;
  final DateTime deadlineAt;
  final DateTime? submittedAt;
  final DateTime serverNow;
  final int secondsRemaining;
  final int leaveCount;
  final int leaveSecondsTotal;
  final int? maxLeaveCount;
  final String navigationMode;
  final String? closeReason;
  final Map<String, dynamic> answers;
  final List<OnlineQuestion> questions;
  final double? score;
  final double? maxScore;
  final Map<String, dynamic> scoreBreakdown;
  final bool showResults;

  bool get noBackNavigation => navigationMode == 'no_back';

  factory OnlineAttempt.fromJson(Map<String, dynamic> j) => OnlineAttempt(
        id: j['id'] as int,
        examId: j['exam_id'] as int,
        attemptNo: (j['attempt_no'] as int?) ?? 1,
        status: j['status'] as String,
        startedAt: DateTime.tryParse(j['started_at'] as String? ?? '') ?? DateTime.now().toUtc(),
        deadlineAt: DateTime.tryParse(j['deadline_at'] as String? ?? '') ?? DateTime.now().toUtc(),
        submittedAt: j['submitted_at'] != null ? DateTime.tryParse(j['submitted_at'] as String) : null,
        serverNow: DateTime.tryParse(j['server_now'] as String? ?? '') ?? DateTime.now().toUtc(),
        secondsRemaining: (j['seconds_remaining'] as int?) ?? 0,
        leaveCount: (j['leave_count'] as int?) ?? 0,
        leaveSecondsTotal: (j['leave_seconds_total'] as int?) ?? 0,
        maxLeaveCount: j['max_leave_count'] as int?,
        navigationMode: (j['navigation_mode'] as String?) ?? 'free',
        closeReason: j['close_reason'] as String?,
        answers: Map<String, dynamic>.from((j['answers'] as Map?) ?? {}),
        questions: ((j['questions'] as List?) ?? [])
            .map((e) => OnlineQuestion.fromJson(e as Map<String, dynamic>))
            .toList(),
        score: (j['score'] as num?)?.toDouble(),
        maxScore: (j['max_score'] as num?)?.toDouble(),
        scoreBreakdown: Map<String, dynamic>.from((j['score_breakdown'] as Map?) ?? {}),
        showResults: (j['show_results'] as bool?) ?? false,
      );
}

class SellingCourse {
  SellingCourse({
    required this.courseId,
    required this.courseName,
    this.address,
    this.phone,
    this.email,
    this.mapUrl,
    required this.ticketId,
    required this.ticketTitle,
    required this.priceAmount,
    this.currency = 'AZN',
    this.remainingQuota,
    this.listPriceAmount = 0,
    this.examId,
    this.examTitle,
  });

  final int courseId;
  final String courseName;
  final String? address;
  final String? phone;
  final String? email;
  final String? mapUrl;
  final int ticketId;
  final String ticketTitle;
  final double priceAmount;
  final String currency;
  final int? remainingQuota;
  final double listPriceAmount;
  final int? examId;
  final String? examTitle;

  factory SellingCourse.fromJson(Map<String, dynamic> j) => SellingCourse(
        courseId: j['course_id'] as int,
        courseName: j['course_name'] as String,
        address: j['address'] as String?,
        phone: j['phone'] as String?,
        email: j['email'] as String?,
        mapUrl: j['map_url'] as String?,
        ticketId: j['ticket_id'] as int,
        ticketTitle: j['ticket_title'] as String,
        priceAmount: (j['price_amount'] as num).toDouble(),
        currency: (j['currency'] as String?) ?? 'AZN',
        remainingQuota: j['remaining_quota'] as int?,
        listPriceAmount: (j['list_price_amount'] as num?)?.toDouble() ?? 0,
        examId: j['exam_id'] as int?,
        examTitle: j['exam_title'] as String?,
      );
}

class CheckoutResult {
  CheckoutResult({required this.checkoutUrl, required this.publicId, required this.driver});
  final String checkoutUrl;
  final String publicId;
  final String driver;

  factory CheckoutResult.fromJson(Map<String, dynamic> j) => CheckoutResult(
        checkoutUrl: j['checkout_url'] as String,
        publicId: (j['intent'] as Map)['public_id'] as String,
        driver: j['driver'] as String,
      );
}

class ContentPost {
  ContentPost({
    required this.id,
    required this.kind,
    required this.title,
    this.summary,
    this.body = '',
    this.coverImageUrl,
    this.ctaLabel,
    this.ctaUrl,
    this.badge,
    this.isPinned = false,
    this.publishedAt,
    this.likesCount = 0,
    this.commentsCount = 0,
    this.likedByMe = false,
  });

  final int id;
  final String kind;
  final String title;
  final String? summary;
  final String body;
  final String? coverImageUrl;
  final String? ctaLabel;
  final String? ctaUrl;
  final String? badge;
  final bool isPinned;
  final DateTime? publishedAt;
  final int likesCount;
  final int commentsCount;
  final bool likedByMe;

  ContentPost copyWith({
    int? likesCount,
    int? commentsCount,
    bool? likedByMe,
  }) =>
      ContentPost(
        id: id,
        kind: kind,
        title: title,
        summary: summary,
        body: body,
        coverImageUrl: coverImageUrl,
        ctaLabel: ctaLabel,
        ctaUrl: ctaUrl,
        badge: badge,
        isPinned: isPinned,
        publishedAt: publishedAt,
        likesCount: likesCount ?? this.likesCount,
        commentsCount: commentsCount ?? this.commentsCount,
        likedByMe: likedByMe ?? this.likedByMe,
      );

  factory ContentPost.fromJson(Map<String, dynamic> j) => ContentPost(
        id: j['id'] as int,
        kind: j['kind'] as String? ?? 'blog',
        title: j['title'] as String? ?? '',
        summary: j['summary'] as String?,
        body: j['body'] as String? ?? '',
        coverImageUrl: resolveMediaUrl(j['cover_image_url'] as String?),
        ctaLabel: j['cta_label'] as String?,
        ctaUrl: j['cta_url'] as String?,
        badge: j['badge'] as String?,
        isPinned: (j['is_pinned'] as bool?) ?? false,
        publishedAt: j['published_at'] != null ? DateTime.tryParse(j['published_at'] as String) : null,
        likesCount: (j['likes_count'] as num?)?.toInt() ?? 0,
        commentsCount: (j['comments_count'] as num?)?.toInt() ?? 0,
        likedByMe: (j['liked_by_me'] as bool?) ?? false,
      );
}

class ContentComment {
  ContentComment({
    required this.id,
    required this.postId,
    required this.userId,
    required this.authorName,
    required this.body,
    required this.createdAt,
    this.isMine = false,
    this.parentId,
    this.parentAuthorName,
    this.replyCount = 0,
  });

  final int id;
  final int postId;
  final int userId;
  final String authorName;
  final String body;
  final DateTime createdAt;
  final bool isMine;
  final int? parentId;
  final String? parentAuthorName;
  final int replyCount;

  bool get isReply => parentId != null;

  factory ContentComment.fromJson(Map<String, dynamic> j) => ContentComment(
        id: j['id'] as int,
        postId: j['post_id'] as int,
        userId: j['user_id'] as int,
        authorName: j['author_name'] as String? ?? 'İstifadəçi',
        body: j['body'] as String? ?? '',
        createdAt: DateTime.tryParse(j['created_at'] as String? ?? '') ?? DateTime.now(),
        isMine: (j['is_mine'] as bool?) ?? false,
        parentId: (j['parent_id'] as num?)?.toInt(),
        parentAuthorName: j['parent_author_name'] as String?,
        replyCount: (j['reply_count'] as num?)?.toInt() ?? 0,
      );
}

class NotificationPrefs {
  NotificationPrefs({
    this.results = true,
    this.news = true,
    this.promos = false,
    this.broadcast = true,
    this.tickets = true,
  });

  final bool results;
  final bool news;
  final bool promos;
  final bool broadcast;
  final bool tickets;

  NotificationPrefs copyWith({
    bool? results,
    bool? news,
    bool? promos,
    bool? broadcast,
    bool? tickets,
  }) =>
      NotificationPrefs(
        results: results ?? this.results,
        news: news ?? this.news,
        promos: promos ?? this.promos,
        broadcast: broadcast ?? this.broadcast,
        tickets: tickets ?? this.tickets,
      );

  Map<String, dynamic> toJson() => {
        'results': results,
        'news': news,
        'promos': promos,
        'broadcast': broadcast,
        'tickets': tickets,
      };

  factory NotificationPrefs.fromJson(Map<String, dynamic> j) => NotificationPrefs(
        results: (j['results'] as bool?) ?? true,
        news: (j['news'] as bool?) ?? true,
        promos: (j['promos'] as bool?) ?? false,
        broadcast: (j['broadcast'] as bool?) ?? true,
        tickets: (j['tickets'] as bool?) ?? true,
      );
}

class AppNotification {
  AppNotification({
    required this.id,
    required this.kind,
    required this.title,
    this.body = '',
    this.data = const {},
    this.isRead = false,
    required this.createdAt,
  });

  final int id;
  final String kind;
  final String title;
  final String body;
  final Map<String, dynamic> data;
  final bool isRead;
  final DateTime createdAt;

  factory AppNotification.fromJson(Map<String, dynamic> j) => AppNotification(
        id: j['id'] as int,
        kind: j['kind'] as String? ?? 'system',
        title: j['title'] as String? ?? '',
        body: j['body'] as String? ?? '',
        data: (j['data'] as Map?)?.cast<String, dynamic>() ?? {},
        isRead: (j['is_read'] as bool?) ?? false,
        createdAt: DateTime.tryParse(j['created_at'] as String? ?? '') ?? DateTime.now(),
      );
}

class HomeFeed {
  HomeFeed({
    required this.announcements,
    required this.promos,
    required this.posts,
  });

  final List<ContentPost> announcements;
  final List<ContentPost> promos;
  final List<ContentPost> posts;

  factory HomeFeed.fromJson(Map<String, dynamic> j) => HomeFeed(
        announcements: ((j['announcements'] as List?) ?? [])
            .map((e) => ContentPost.fromJson(e as Map<String, dynamic>))
            .toList(),
        promos: ((j['promos'] as List?) ?? [])
            .map((e) => ContentPost.fromJson(e as Map<String, dynamic>))
            .toList(),
        posts: ((j['posts'] as List?) ?? [])
            .map((e) => ContentPost.fromJson(e as Map<String, dynamic>))
            .toList(),
      );
}

class PublicSettings {
  PublicSettings({
    required this.systemName,
    required this.hasLogo,
    required this.aboutText,
    this.courseExamB2cSalesEnabled = false,
  });

  final String systemName;
  final bool hasLogo;
  final String aboutText;
  final bool courseExamB2cSalesEnabled;

  factory PublicSettings.fromJson(Map<String, dynamic> j) => PublicSettings(
        systemName: j['system_name'] as String? ?? 'bilgi',
        hasLogo: (j['has_logo'] as bool?) ?? false,
        aboutText: j['about_text'] as String? ?? '',
        courseExamB2cSalesEnabled:
            (j['course_exam_b2c_sales_enabled'] as bool?) ?? false,
      );
}

class MarketplaceCourse {
  MarketplaceCourse({
    required this.courseId,
    required this.courseName,
    this.address,
    this.regionId,
    this.regionName,
    this.areaId,
    this.areaName,
    this.activeListingCount = 0,
    this.latitude,
    this.longitude,
    this.phone,
    this.description,
    this.hasLogo = false,
    this.examIds = const [],
  });

  final int courseId;
  final String courseName;
  final String? address;
  final int? regionId;
  final String? regionName;
  final int? areaId;
  final String? areaName;
  final int activeListingCount;
  final double? latitude;
  final double? longitude;
  final String? phone;
  final String? description;
  final bool hasLogo;
  final List<int> examIds;

  factory MarketplaceCourse.fromJson(Map<String, dynamic> j) => MarketplaceCourse(
        courseId: j['course_id'] as int,
        courseName: j['course_name'] as String? ?? '',
        address: j['address'] as String?,
        regionId: j['region_id'] as int?,
        regionName: j['region_name'] as String?,
        areaId: j['area_id'] as int?,
        areaName: j['area_name'] as String?,
        activeListingCount: (j['active_listing_count'] as int?) ?? 0,
        latitude: (j['latitude'] as num?)?.toDouble(),
        longitude: (j['longitude'] as num?)?.toDouble(),
        phone: j['phone'] as String?,
        description: j['description'] as String?,
        hasLogo: j['has_logo'] == true,
        examIds: [for (final id in (j['exam_ids'] as List<dynamic>? ?? const [])) id as int],
      );

  String get placeLabel {
    final parts = <String>[
      if ((regionName ?? '').trim().isNotEmpty) regionName!.trim(),
      if ((areaName ?? '').trim().isNotEmpty) areaName!.trim(),
    ];
    return parts.join(' · ');
  }
}

class MarketplaceListing {
  MarketplaceListing({
    required this.listingId,
    required this.courseId,
    required this.courseName,
    required this.examId,
    required this.examTitle,
    required this.examTypeSlug,
    required this.gradeLevel,
    required this.priceAmount,
    required this.currency,
    this.regionName,
    this.areaName,
    this.sessionTitle,
    this.scheduledAt,
    this.venue,
    this.city,
    this.applicationStatus,
    this.priceSource,
  });

  final int listingId;
  final int courseId;
  final String courseName;
  final int examId;
  final String examTitle;
  final String examTypeSlug;
  final int gradeLevel;
  final double priceAmount;
  final String currency;
  final String? regionName;
  final String? areaName;
  final String? sessionTitle;
  final DateTime? scheduledAt;
  final String? venue;
  final String? city;
  final String? applicationStatus;
  final String? priceSource;

  factory MarketplaceListing.fromJson(Map<String, dynamic> j) => MarketplaceListing(
        listingId: j['listing_id'] as int,
        courseId: j['course_id'] as int,
        courseName: j['course_name'] as String? ?? '',
        examId: j['exam_id'] as int,
        examTitle: j['exam_title'] as String? ?? '',
        examTypeSlug: j['exam_type_slug'] as String? ?? '',
        gradeLevel: j['grade_level'] as int? ?? 0,
        priceAmount: (j['price_amount'] as num?)?.toDouble() ?? 0,
        currency: j['currency'] as String? ?? 'AZN',
        regionName: j['region_name'] as String?,
        areaName: j['area_name'] as String?,
        sessionTitle: j['session_title'] as String?,
        scheduledAt: j['scheduled_at'] != null
            ? DateTime.tryParse(j['scheduled_at'] as String)
            : null,
        venue: j['venue'] as String?,
        city: j['city'] as String?,
        applicationStatus: j['application_status'] as String?,
        priceSource: j['price_source'] as String?,
      );
}

class ExamSaleApplication {
  ExamSaleApplication({
    required this.id,
    required this.listingId,
    required this.courseId,
    required this.examId,
    required this.status,
    required this.priceAmount,
    required this.currency,
    required this.studentFullName,
    required this.gradeLevel,
    this.cancelReason,
    this.rejectReason,
    this.confirmedAt,
    this.cancelledAt,
    this.checkedInAt,
  });

  final int id;
  final int listingId;
  final int courseId;
  final int examId;
  final String status;
  final double priceAmount;
  final String currency;
  final String studentFullName;
  final int gradeLevel;
  final String? cancelReason;
  final String? rejectReason;
  final DateTime? confirmedAt;
  final DateTime? cancelledAt;
  final DateTime? checkedInAt;

  factory ExamSaleApplication.fromJson(Map<String, dynamic> j) => ExamSaleApplication(
        id: j['id'] as int,
        listingId: j['listing_id'] as int,
        courseId: j['course_id'] as int,
        examId: j['exam_id'] as int,
        status: j['status'] as String? ?? '',
        priceAmount: (j['price_amount'] as num?)?.toDouble() ?? 0,
        currency: j['currency'] as String? ?? 'AZN',
        studentFullName: j['student_full_name'] as String? ?? '',
        gradeLevel: j['grade_level'] as int? ?? 0,
        cancelReason: j['cancel_reason'] as String?,
        rejectReason: j['reject_reason'] as String?,
        confirmedAt: j['confirmed_at'] != null
            ? DateTime.tryParse(j['confirmed_at'] as String)
            : null,
        cancelledAt: j['cancelled_at'] != null
            ? DateTime.tryParse(j['cancelled_at'] as String)
            : null,
        checkedInAt: j['checked_in_at'] != null
            ? DateTime.tryParse(j['checked_in_at'] as String)
            : null,
      );
}

class Registration {
  Registration({
    required this.orderId,
    required this.ticketTitle,
    required this.status,
    this.examTitle,
    this.examId,
    this.scheduledAt,
    this.venueLabel,
    this.city,
    this.admitQrPayload,
    this.hasResult = false,
    this.courseName,
    this.roomName,
    this.seatNumber,
    this.workNumber,
    this.gradeLevel,
    this.languageSection,
  });

  final String? courseName;
  final String? roomName;
  final int? seatNumber;
  final String? workNumber;
  final int? gradeLevel;
  final String? languageSection;
  final int orderId;
  final String ticketTitle;
  final String status;
  final String? examTitle;
  final int? examId;
  final DateTime? scheduledAt;
  final String? venueLabel;
  final String? city;
  final String? admitQrPayload;
  final bool hasResult;

  factory Registration.fromJson(Map<String, dynamic> j) => Registration(
        orderId: j['order_id'] as int,
        ticketTitle: j['ticket_title'] as String,
        status: j['status'] as String,
        examTitle: j['exam_title'] as String?,
        examId: j['exam_id'] as int?,
        scheduledAt: j['scheduled_at'] != null ? DateTime.tryParse(j['scheduled_at'] as String) : null,
        venueLabel: j['venue_label'] as String?,
        city: j['city'] as String?,
        admitQrPayload: j['admit_qr_payload'] as String?,
        hasResult: (j['has_result'] as bool?) ?? false,
        courseName: j['course_name'] as String?,
        roomName: j['room_name'] as String?,
        seatNumber: j['seat_number'] as int?,
        workNumber: j['work_number'] as String?,
        gradeLevel: j['grade_level'] as int?,
        languageSection: j['language_section'] as String?,
      );
}

class StudentProfile {
  StudentProfile({
    required this.fullName,
    required this.email,
    this.finCode,
    this.phone,
    this.hasAvatar = false,
    this.bio,
    this.schoolName,
    this.gradeLabel,
    this.averagePercent,
    this.bestPercent,
    this.lowestPercent,
    this.medianPercent,
    this.totalAttempts = 0,
    this.distinctExams = 0,
    this.performanceBand,
    required this.registrations,
    required this.results,
    required this.insights,
    required this.progressTrend,
    required this.subjectBreakdown,
    this.preferredRegionId,
    this.preferredAreaId,
    this.gradeLevel,
    this.languageSection,
    this.foreignLanguage,
    this.hasStudyFields = false,
    this.workNumber,
    this.passwordIsWorkNumber = false,
    this.examSummaries = const [],
  });

  final List<Map<String, dynamic>> examSummaries;
  final String? workNumber;
  final bool passwordIsWorkNumber;
  final int? gradeLevel;
  final String? languageSection;
  final String? foreignLanguage;
  final bool hasStudyFields;
  final String fullName;
  final String email;
  final String? finCode;
  final String? phone;
  final bool hasAvatar;
  final String? bio;
  final String? schoolName;
  final String? gradeLabel;
  final double? averagePercent;
  final double? bestPercent;
  final double? lowestPercent;
  final double? medianPercent;
  final int totalAttempts;
  final int distinctExams;
  final String? performanceBand;
  final List<Registration> registrations;
  final List<Map<String, dynamic>> results;
  final List<Map<String, dynamic>> insights;
  final List<Map<String, dynamic>> progressTrend;
  final List<Map<String, dynamic>> subjectBreakdown;
  final int? preferredRegionId;
  final int? preferredAreaId;

  factory StudentProfile.fromJson(Map<String, dynamic> j) {
    final account = j['account'] as Map<String, dynamic>;
    final stats = j['stats'] as Map<String, dynamic>? ?? {};
    final analytics = j['analytics'] as Map<String, dynamic>? ?? {};
    final student = j['student'] as Map<String, dynamic>? ?? {};
    return StudentProfile(
      gradeLevel: student['grade_level'] as int?,
      languageSection: student['language_section'] as String?,
      foreignLanguage: student['foreign_language'] as String?,
      hasStudyFields: student.containsKey('grade_level'),
      workNumber: student['student_number'] as String?,
      passwordIsWorkNumber: account['password_is_work_number'] == true,
      examSummaries: ((j['exam_summaries'] as List?) ?? []).cast<Map<String, dynamic>>(),
      fullName: account['full_name'] as String? ?? '',
      email: account['email'] as String? ?? '',
      finCode: account['fin_code'] as String?,
      phone: account['phone'] as String?,
      hasAvatar: (account['has_avatar'] as bool?) ?? false,
      bio: account['bio'] as String?,
      schoolName: account['school_name'] as String?,
      gradeLabel: account['grade_label'] as String?,
      preferredRegionId: account['preferred_region_id'] as int?,
      preferredAreaId: account['preferred_area_id'] as int?,
      averagePercent: (stats['average_percent'] as num?)?.toDouble(),
      bestPercent: (stats['best_percent'] as num?)?.toDouble(),
      lowestPercent: (stats['lowest_percent'] as num?)?.toDouble(),
      medianPercent: (stats['median_percent'] as num?)?.toDouble(),
      totalAttempts: (stats['total_attempts'] as int?) ?? 0,
      distinctExams: (stats['distinct_exams'] as int?) ?? 0,
      performanceBand: analytics['performance_band'] as String?,
      registrations: ((j['registrations'] as List?) ?? [])
          .map((e) => Registration.fromJson(e as Map<String, dynamic>))
          .toList(),
      results: ((j['results'] as List?) ?? []).cast<Map<String, dynamic>>(),
      insights: ((analytics['insights'] as List?) ?? []).cast<Map<String, dynamic>>(),
      progressTrend: ((analytics['progress_trend'] as List?) ?? []).cast<Map<String, dynamic>>(),
      subjectBreakdown: ((analytics['subject_breakdown'] as List?) ?? []).cast<Map<String, dynamic>>(),
    );
  }
}

class OnlineKindExam {
  OnlineKindExam({required this.examId, this.gradeLevel, this.languageSection});

  final int examId;
  final int? gradeLevel;
  final String? languageSection;

  factory OnlineKindExam.fromJson(Map<String, dynamic> j) => OnlineKindExam(
        examId: j['exam_id'] as int,
        gradeLevel: j['grade_level'] as int?,
        languageSection: j['language_section'] as String?,
      );
}

class OnlineKind {
  OnlineKind({required this.label, required this.exams});

  final String label;
  final List<OnlineKindExam> exams;

  factory OnlineKind.fromJson(Map<String, dynamic> j) => OnlineKind(
        label: j['label'] as String,
        exams: ((j['exams'] as List?) ?? [])
            .map((e) => OnlineKindExam.fromJson(e as Map<String, dynamic>))
            .toList(),
      );
}

class OnlineSession {
  OnlineSession({
    this.sessionId,
    required this.title,
    this.scheduledAt,
    this.endsAt,
    this.durationMinutes,
    required this.lifecycleStatus,
    required this.kinds,
  });

  final int? sessionId;
  final String title;
  final DateTime? scheduledAt;
  final DateTime? endsAt;
  final int? durationMinutes;
  final String lifecycleStatus;
  final List<OnlineKind> kinds;

  factory OnlineSession.fromJson(Map<String, dynamic> j) => OnlineSession(
        sessionId: j['session_id'] as int?,
        title: j['title'] as String,
        scheduledAt: j['scheduled_at'] != null ? DateTime.tryParse(j['scheduled_at'] as String) : null,
        endsAt: j['ends_at'] != null ? DateTime.tryParse(j['ends_at'] as String) : null,
        durationMinutes: j['duration_minutes'] as int?,
        lifecycleStatus: (j['lifecycle_status'] as String?) ?? 'scheduled',
        kinds: ((j['kinds'] as List?) ?? [])
            .map((e) => OnlineKind.fromJson(e as Map<String, dynamic>))
            .toList(),
      );
}

class OnlineSessions {
  OnlineSessions({this.studentGrade, this.studentLanguage, required this.sessions});

  final int? studentGrade;
  final String? studentLanguage;
  final List<OnlineSession> sessions;

  factory OnlineSessions.fromJson(Map<String, dynamic> j) => OnlineSessions(
        studentGrade: j['student_grade'] as int?,
        studentLanguage: j['student_language'] as String?,
        sessions: ((j['sessions'] as List?) ?? [])
            .map((e) => OnlineSession.fromJson(e as Map<String, dynamic>))
            .toList(),
      );
}

DateTime? _dt(Object? v) => v is String ? DateTime.tryParse(v) : null;

class SelfCheckExam {
  SelfCheckExam({
    required this.examId,
    required this.title,
    this.sittingAt,
    required this.available,
    this.availableFrom,
    required this.hasAnswerKey,
  });

  final int examId;
  final String title;
  final DateTime? sittingAt;
  final bool available;
  final DateTime? availableFrom;
  final bool hasAnswerKey;

  factory SelfCheckExam.fromJson(Map<String, dynamic> j) => SelfCheckExam(
        examId: j['exam_id'] as int,
        title: (j['title'] as String?) ?? 'İmtahan',
        sittingAt: _dt(j['sitting_at']),
        available: j['available'] == true,
        availableFrom: _dt(j['available_from']),
        hasAnswerKey: j['has_answer_key'] == true,
      );
}

class SelfCheckExams {
  SelfCheckExams({required this.exams, required this.note});

  final List<SelfCheckExam> exams;
  final String note;

  factory SelfCheckExams.fromJson(Map<String, dynamic> j) => SelfCheckExams(
        exams: ((j['exams'] as List?) ?? [])
            .map((e) => SelfCheckExam.fromJson(e as Map<String, dynamic>))
            .toList(),
        note: (j['note'] as String?) ?? '',
      );
}

class SelfCheckQuestion {
  SelfCheckQuestion({required this.n, required this.type});

  final int n;
  final String type;

  bool get isEssay => type == 'essay';
  bool get isChoice => type == 'mcq' || type == 'tf';
}

class SelfCheckForm {
  SelfCheckForm({
    required this.examId,
    required this.title,
    required this.variants,
    required this.options,
    required this.questions,
    required this.essayAiLeft,
    required this.note,
  });

  final int examId;
  final String title;
  final List<String> variants;
  final List<String> options;
  final List<SelfCheckQuestion> questions;
  final int essayAiLeft;
  final String note;

  factory SelfCheckForm.fromJson(Map<String, dynamic> j) => SelfCheckForm(
        examId: j['exam_id'] as int,
        title: (j['title'] as String?) ?? 'İmtahan',
        variants: ((j['variants'] as List?) ?? []).map((e) => '$e').toList(),
        options: ((j['options'] as List?) ?? []).map((e) => '$e').toList(),
        questions: ((j['questions'] as List?) ?? [])
            .map((e) => SelfCheckQuestion(
                  n: (e as Map<String, dynamic>)['n'] as int,
                  type: (e['type'] as String?) ?? 'mcq',
                ))
            .toList(),
        essayAiLeft: (j['essay_ai_left'] as int?) ?? 0,
        note: (j['note'] as String?) ?? '',
      );
}

class SelfCheckRead {
  SelfCheckRead({this.variant, required this.answers});

  final String? variant;
  final Map<String, String> answers;

  factory SelfCheckRead.fromJson(Map<String, dynamic> j) => SelfCheckRead(
        variant: j['variant'] as String?,
        answers: ((j['answers'] as Map?) ?? {}).map((k, v) => MapEntry('$k', '${v ?? ''}')),
      );
}

class SelfCheckQuestionResult {
  SelfCheckQuestionResult({
    required this.n,
    required this.type,
    required this.answer,
    required this.status,
    required this.earned,
    required this.max,
    this.note,
  });

  final int n;
  final String type;
  final String answer;
  final String status;
  final double earned;
  final double max;
  final String? note;

  factory SelfCheckQuestionResult.fromJson(Map<String, dynamic> j) => SelfCheckQuestionResult(
        n: j['n'] as int,
        type: (j['type'] as String?) ?? 'mcq',
        answer: (j['answer'] as String?) ?? '',
        status: (j['status'] as String?) ?? 'blank',
        earned: (j['earned'] as num?)?.toDouble() ?? 0,
        max: (j['max'] as num?)?.toDouble() ?? 0,
        note: j['note'] as String?,
      );
}

class SelfCheckSubject {
  SelfCheckSubject({required this.code, required this.earned, required this.max});

  final String code;
  final double earned;
  final double max;
}

class SelfCheckResult {
  SelfCheckResult({
    required this.score,
    required this.maxScore,
    required this.subjects,
    required this.questions,
    required this.essayAiUsed,
    required this.essayAiLeft,
    required this.note,
  });

  final double score;
  final double maxScore;
  final List<SelfCheckSubject> subjects;
  final List<SelfCheckQuestionResult> questions;
  final bool essayAiUsed;
  final int essayAiLeft;
  final String note;

  factory SelfCheckResult.fromJson(Map<String, dynamic> j) => SelfCheckResult(
        score: (j['score'] as num?)?.toDouble() ?? 0,
        maxScore: (j['max_score'] as num?)?.toDouble() ?? 0,
        subjects: ((j['subjects'] as List?) ?? []).map((e) {
          final m = e as Map<String, dynamic>;
          return SelfCheckSubject(
            code: '${m['code']}',
            earned: (m['earned'] as num?)?.toDouble() ?? 0,
            max: (m['max'] as num?)?.toDouble() ?? 0,
          );
        }).toList(),
        questions: ((j['questions'] as List?) ?? [])
            .map((e) => SelfCheckQuestionResult.fromJson(e as Map<String, dynamic>))
            .toList(),
        essayAiUsed: j['essay_ai_used'] == true,
        essayAiLeft: (j['essay_ai_left'] as int?) ?? 0,
        note: (j['note'] as String?) ?? '',
      );
}
