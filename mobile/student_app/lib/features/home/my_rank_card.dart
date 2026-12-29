import 'package:flutter/material.dart';
import 'package:student_app/design/theme.dart';
import 'package:student_app/features/results/stats_widgets.dart';

/// Kabinetdə şagirdin son imtahanlardakı yeri.
class MyRankCard extends StatelessWidget {
  const MyRankCard({super.key, required this.summaries, required this.onOpen, required this.onAll});

  final List<Map<String, dynamic>> summaries;
  final ValueChanged<int> onOpen;
  final VoidCallback onAll;

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    final ranked = summaries.where((e) => topPercent(e['rank'], e['total_participants']) != null).toList();
    return SectionCard(
      title: 'Reytinqim',
      trailing: ranked.isEmpty ? null : TextButton(onPressed: onAll, child: const Text('Hamısı')),
      child: ranked.isEmpty
          ? Text(
              'İmtahan nəticəniz hazır olanda tutduğunuz yer burada görünəcək.',
              style: TextStyle(color: c.muted, height: 1.4),
            )
          : Column(
              children: [
                for (final e in ranked.take(3))
                  InkWell(
                    borderRadius: BorderRadius.circular(12),
                    onTap: e['exam_id'] is int ? () => onOpen(e['exam_id'] as int) : null,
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
                              style: TextStyle(color: c.brand, fontWeight: FontWeight.w800, fontSize: 17),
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
                                  style: TextStyle(fontWeight: FontWeight.w700, color: c.ink),
                                ),
                                const SizedBox(height: 2),
                                Text(
                                  'Yer: ${e['rank']} / ${e['total_participants']} iştirakçı',
                                  style: TextStyle(color: c.muted, fontSize: 12.5),
                                ),
                              ],
                            ),
                          ),
                          const SizedBox(width: 8),
                          Text(
                            'Top ${topPercent(e['rank'], e['total_participants'])}%',
                            style: TextStyle(color: c.brand, fontWeight: FontWeight.w700),
                          ),
                        ],
                      ),
                    ),
                  ),
              ],
            ),
    );
  }
}
