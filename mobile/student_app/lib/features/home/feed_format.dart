// Feed / news formatting helpers (dates, HTML sniff, plain excerpt).

bool feedLooksLikeHtml(String raw) {
  final s = raw.trim();
  if (s.isEmpty) return false;
  return RegExp(r'<[a-zA-Z][^>]*>').hasMatch(s);
}

String feedStripHtml(String raw) {
  return raw
      .replaceAll(RegExp(r'<br\s*/?>', caseSensitive: false), ' ')
      .replaceAll(RegExp(r'</p\s*>', caseSensitive: false), ' ')
      .replaceAll(RegExp(r'<[^>]+>'), ' ')
      .replaceAll(RegExp(r'&nbsp;', caseSensitive: false), ' ')
      .replaceAll(RegExp(r'&amp;', caseSensitive: false), '&')
      .replaceAll(RegExp(r'&lt;', caseSensitive: false), '<')
      .replaceAll(RegExp(r'&gt;', caseSensitive: false), '>')
      .replaceAll(RegExp(r'&quot;', caseSensitive: false), '"')
      .replaceAll(RegExp(r'\s+'), ' ')
      .trim();
}

/// Relative AZ time for feed meta: «indi», «5 dəq», «2 saat», «dünən», «3 gün».
String feedRelativeTime(DateTime? at, {DateTime? now}) {
  if (at == null) return '';
  final n = now ?? DateTime.now();
  final local = at.toLocal();
  var diff = n.difference(local);
  if (diff.isNegative) diff = Duration.zero;

  if (diff.inSeconds < 45) return 'indi';
  if (diff.inMinutes < 60) return '${diff.inMinutes} dəq';
  if (diff.inHours < 24) return '${diff.inHours} saat';
  if (diff.inDays == 1) return 'dünən';
  if (diff.inDays < 7) return '${diff.inDays} gün';
  if (diff.inDays < 30) {
    final w = (diff.inDays / 7).floor();
    return w <= 1 ? '1 həftə' : '$w həftə';
  }
  return '';
}

String feedCountLabel(int n, {required String singular, required String plural}) {
  if (n <= 0) return singular;
  if (n == 1) return '1 $singular';
  return '$n $plural';
}
