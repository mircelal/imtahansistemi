import 'package:dio/dio.dart';

/// User-facing Azerbaijani message for API / network failures.
String apiErrorMessage(Object error, {String fallback = 'Əməliyyat alınmadı'}) {
  if (error is DioException) {
    final fromBody = _messageFromResponseData(error.response?.data);
    if (fromBody != null) {
      return _localizeUserMessage(fromBody);
    }

    switch (error.type) {
      case DioExceptionType.connectionTimeout:
      case DioExceptionType.sendTimeout:
      case DioExceptionType.receiveTimeout:
        return 'Serverə qoşulma vaxtı bitdi. Bir az sonra yenidən cəhd edin.';
      case DioExceptionType.connectionError:
      case DioExceptionType.unknown:
        final raw = [
          error.message,
          error.error?.toString(),
        ].whereType<String>().join(' ');
        return _localizeUserMessage(raw, fallback: _offlineMessage);
      default:
        break;
    }

    final code = error.response?.statusCode;
    if (code == 401) return 'FIN/e-poçt və ya şifrə yanlışdır';
    if (code == 403) return 'Bu əməliyyat üçün icazəniz yoxdur';
    if (code == 404) return 'Axtardığınız məlumat tapılmadı';
    if (code == 409) return 'Bu məlumat artıq mövcuddur';
    if (code == 422) return 'Göndərilən məlumatlar düzgün deyil';
    if (code == 429) return 'Çox cəhd etdiniz. Bir az sonra yenidən yoxlayın.';
    if (code != null && code >= 500) {
      return 'Server müvəqqəti əlçatan deyil. Bir az sonra yenidən cəhd edin.';
    }

    if (error.message != null && error.message!.trim().isNotEmpty) {
      return _localizeUserMessage(error.message!, fallback: fallback);
    }
  }

  final text = error.toString().replaceFirst(RegExp(r'^Exception:\s*'), '').trim();
  if (text.isEmpty) return fallback;
  return _localizeUserMessage(text, fallback: fallback);
}

const _offlineMessage =
    'İnternet bağlantısı yoxdur və ya serverə çatmaq mümkün deyil. Bağlantınızı yoxlayıb yenidən cəhd edin.';

const _serverDownMessage =
    'Xidmət hazırda əlçatan deyil. Bir az sonra yenidən cəhd edin.';

String? _messageFromResponseData(dynamic data) {
  if (data is Map) {
    final detail = data['detail'] ?? data['message'] ?? data['error'] ?? data['msg'];
    if (detail is String && detail.trim().isNotEmpty) return detail.trim();
    if (detail is List && detail.isNotEmpty) {
      final first = detail.first;
      if (first is Map) {
        final msg = first['msg'] ?? first['message'] ?? first['detail'];
        if (msg != null) return msg.toString();
      }
      return first.toString();
    }
  }
  if (data is String && data.trim().isNotEmpty) {
    // HTML/Cloudflare pages — extract a short signal, don't show markup.
    final plain = data
        .replaceAll(RegExp(r'<[^>]+>'), ' ')
        .replaceAll(RegExp(r'\s+'), ' ')
        .trim();
    if (plain.length > 280) return plain.substring(0, 280);
    return plain;
  }
  return null;
}

/// Maps technical / English server copy to short Azerbaijani UX copy.
String _localizeUserMessage(String raw, {String fallback = 'Əməliyyat alınmadı'}) {
  final t = raw.trim();
  if (t.isEmpty) return fallback;

  final lower = t.toLowerCase();

  // Already Azerbaijani-looking short messages from our API — keep as-is.
  if (_looksAzerbaijani(t) && !_looksTechnicalEnglish(lower)) {
    return t;
  }

  if (_matchesAny(lower, const [
    'cloudflare tunnel',
    'unable to reach',
    'error 1033',
    'error 502',
    'error 503',
    'error 504',
    'error 530',
    'bad gateway',
    'gateway timeout',
    'service unavailable',
    'origin is unreachable',
    'web server is down',
    'host is configured',
    'tunnel',
  ])) {
    return _serverDownMessage;
  }

  if (_matchesAny(lower, const [
    'failed host lookup',
    'socketexception',
    'network is unreachable',
    'connection refused',
    'connection reset',
    'no address associated',
    'clientexception',
    'xmlhttprequest error',
    'handshakeexception',
    'certificate',
  ])) {
    return _offlineMessage;
  }

  if (_matchesAny(lower, const [
    'timeout',
    'timed out',
  ])) {
    return 'Serverə qoşulma vaxtı bitdi. Bir az sonra yenidən cəhd edin.';
  }

  if (_matchesAny(lower, const [
    'invalid credentials',
    'incorrect password',
    'wrong password',
    'unauthorized',
    'authentication failed',
  ])) {
    return 'FIN/e-poçt və ya şifrə yanlışdır';
  }

  if (_matchesAny(lower, const [
    'already registered',
    'already exists',
    'duplicate',
  ])) {
    return 'Bu FIN və ya e-poçt ilə hesab artıq mövcuddur';
  }

  if (_looksTechnicalEnglish(lower)) {
    return fallback;
  }

  // Keep short API messages that are already human-readable (incl. AZ).
  if (t.length <= 160) return t;
  return fallback;
}

bool _looksAzerbaijani(String t) {
  return RegExp(r'[əğıöüşçƏĞİÖÜŞÇ]', unicode: true).hasMatch(t);
}

bool _looksTechnicalEnglish(String lower) {
  return _matchesAny(lower, const [
    'exception',
    'stack',
    'traceback',
    'cloudflare',
    'dioexception',
    'http',
    'status code',
    'null check',
    'socket',
    'handshake',
    'ssl',
    'tunnel',
    'origin',
    'gateway',
  ]);
}

bool _matchesAny(String haystack, List<String> needles) {
  for (final n in needles) {
    if (haystack.contains(n)) return true;
  }
  return false;
}
