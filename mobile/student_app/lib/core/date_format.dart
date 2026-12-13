import 'package:intl/intl.dart';

/// Locale-asılı ay adları (`M07` və s.) etibarsız ola bilir — sabit rəqəmli format.
/// Vaxtlar Asia/Baku (UTC+4) ilə göstərilir — cihaz TZ-dən asılı deyil.
const _baku = Duration(hours: 4);

DateTime _toBaku(DateTime at) {
  final utc = at.isUtc ? at : at.toUtc();
  return utc.add(_baku);
}

final _dt = DateFormat('dd.MM.yyyy HH:mm');
final _dtShort = DateFormat('dd.MM HH:mm');
final _date = DateFormat('dd.MM.yyyy');
final _dayMonth = DateFormat('dd.MM');

String formatDateTime(DateTime? at, {String empty = '—'}) {
  if (at == null) return empty;
  return _dt.format(_toBaku(at));
}

String formatDateTimeShort(DateTime? at, {String empty = ''}) {
  if (at == null) return empty;
  return _dtShort.format(_toBaku(at));
}

String formatDate(DateTime? at, {String empty = '—'}) {
  if (at == null) return empty;
  return _date.format(_toBaku(at));
}

String formatDayMonth(DateTime? at, {String empty = '—'}) {
  if (at == null) return empty;
  return _dayMonth.format(_toBaku(at));
}
