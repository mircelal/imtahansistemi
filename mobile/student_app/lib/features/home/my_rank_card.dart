import 'package:flutter/material.dart';
import 'package:student_app/design/theme.dart';
import 'package:student_app/features/results/stats_widgets.dart';

/// Kabinetdə əsas (mövsümi) reytinq və altında son imtahanlardakı yer.
class MyRankCard extends StatelessWidget {
  const MyRankCard({
    super.key,
    required this.summaries,
    required this.onOpen,
    required this.onAll,
    this.season,
  });

  final Map<String, dynamic>? season;
  final List<Map<String, dynamic>> summaries;
  final ValueChanged<int> onOpen;
  final VoidCallback onAll;

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    final ranked = summaries
        .where((e) => topPercent(e['rank'], e['total_participants']) != null)
        .toList();
    return SectionCard(
      title: 'Əsas reytinq',
      trailing: ranked.isEmpty
          ? null
          : TextButton(onPressed: onAll, child: const Text('Hamısı')),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          if (season != null) _season(c, season!),
          if (season != null && ranked.isNotEmpty) ...[
            Divider(color: c.line, height: 24),
            Text(
              'Ayrı imtahanlardakı yeriniz',
              style: TextStyle(color: c.muted, fontSize: 13),
            ),
          ],
          if (season == null || ranked.isNotEmpty) _exams(c, ranked),
        ],
      ),
    );
  }

  String _num(Object? v) {
    final n = (v as num?)?.toDouble() ?? 0;
    return n.toStringAsFixed(n == n.roundToDouble() ? 0 : 1);
  }

  Widget _season(AppPalette c, Map<String, dynamic> s) {
    final muted = TextStyle(color: c.muted, height: 1.4, fontSize: 13);
    if (s['active'] != true) {
      final d = DateTime.tryParse('${s['starts_on']}');
      return Text(
        'Reytinq 10 yanvar${d != null ? ' ${d.year}' : ''} tarixində başlayır.',
        style: muted,
      );
    }
    if (s['rank'] == null) {
      return Text('Reytinqə düşmək üçün imtahanda iştirak edin.', style: muted);
    }
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Wrap(
          spacing: 12,
          crossAxisAlignment: WrapCrossAlignment.center,
          children: [
            Text(
              '#${s['rank']} / ${s['total']}',
              style: TextStyle(
                color: c.brand,
                fontWeight: FontWeight.w800,
                fontSize: 26,
              ),
            ),
            Text(
              '${_num(s['points'])} xal · ${s['exam_count']} imtahan',
              style: TextStyle(color: c.ink, fontWeight: FontWeight.w600),
            ),
          ],
        ),
        const SizedBox(height: 4),
        Text(
          [
            if (s['points_to_next'] != null)
              'Növbəti yerə ${_num(s['points_to_next'])} xal qalıb.',
            'Xal imtahan faizlərinin cəmidir. Reytinq 15 iyunda sıfırlanır.',
          ].join(' '),
          style: muted,
        ),
        if ((s['extra'] as List?)?.isNotEmpty ?? false)
          Material(
            type: MaterialType.transparency,
            child: ExpansionTile(
              shape: const Border(),
              collapsedShape: const Border(),
              tilePadding: EdgeInsets.zero,
              iconColor: c.brand,
              collapsedIconColor: c.muted,
              title: Text(
                'Digər reytinqlər',
                style: TextStyle(
                  color: c.ink,
                  fontSize: 14,
                  fontWeight: FontWeight.w700,
                ),
              ),
              children: [
                for (final e
                    in (s['extra'] as List).cast<Map<String, dynamic>>())
                  Padding(
                    padding: const EdgeInsets.symmetric(vertical: 6),
                    child: Row(
                      children: [
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                '${e['title']}',
                                style: TextStyle(
                                  color: c.ink,
                                  fontWeight: FontWeight.w600,
                                ),
                              ),
                              Text(_extraValue(e), style: muted),
                            ],
                          ),
                        ),
                        Text(
                          '#${e['rank']} / ${e['total']}',
                          style: TextStyle(
                            color: c.brand,
                            fontWeight: FontWeight.w800,
                          ),
                        ),
                      ],
                    ),
                  ),
              ],
            ),
          ),
      ],
    );
  }

  static const _kinds = {
    'region': 'Bölgə',
    'course': 'Kurs',
    'category': 'İmtahan növü',
    'subject': 'Fənn',
  };

  String _extraValue(Map<String, dynamic> e) {
    final v = (e['points'] as num?) ?? 0;
    final value = e['unit'] == 'faiz'
        ? '${v > 0 ? '+' : ''}${_num(v)} faiz bəndi'
        : '${_num(v)} ${e['unit']}';
    final kind = _kinds[e['kind']];
    return kind == null ? value : '$kind · $value';
  }

  Widget _exams(AppPalette c, List<Map<String, dynamic>> ranked) {
    return ranked.isEmpty
        ? Text(
            'İmtahan nəticəniz hazır olanda tutduğunuz yer burada görünəcək.',
            style: TextStyle(color: c.muted, height: 1.4),
          )
        : Column(
            children: [
              for (final e in ranked.take(3))
                InkWell(
                  borderRadius: BorderRadius.circular(12),
                  onTap: e['exam_id'] is int
                      ? () => onOpen(e['exam_id'] as int)
                      : null,
                  child: Padding(
                    padding: const EdgeInsets.symmetric(vertical: 8),
                    child: Row(
                      children: [
                        Container(
                          constraints: const BoxConstraints(minWidth: 48),
                          height: 48,
                          padding: const EdgeInsets.symmetric(horizontal: 8),
                          alignment: Alignment.center,
                          decoration: BoxDecoration(
                            color: c.brandSoft,
                            borderRadius: BorderRadius.circular(14),
                          ),
                          child: Text(
                            '#${e['rank']}',
                            style: TextStyle(
                              color: c.brand,
                              fontWeight: FontWeight.w800,
                              fontSize: 17,
                            ),
                          ),
                        ),
                        const SizedBox(width: 12),
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                e['exam_title'] as String? ?? 'İmtahan',
                                maxLines: 2,
                                overflow: TextOverflow.ellipsis,
                                style: TextStyle(
                                  fontWeight: FontWeight.w700,
                                  color: c.ink,
                                ),
                              ),
                              const SizedBox(height: 2),
                              Text(
                                'Yer: ${e['rank']} / ${e['total_participants']} iştirakçı',
                                style: TextStyle(
                                  color: c.muted,
                                  fontSize: 12.5,
                                ),
                              ),
                            ],
                          ),
                        ),
                        const SizedBox(width: 8),
                        Text(
                          'Top ${topPercent(e['rank'], e['total_participants'])}%',
                          style: TextStyle(
                            color: c.brand,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
            ],
          );
  }
}
