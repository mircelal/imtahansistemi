import 'package:flutter/material.dart';
import 'package:flutter_animate/flutter_animate.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:student_app/core/date_format.dart';
import 'package:student_app/design/page_layout.dart';
import 'package:student_app/design/theme.dart';
import 'package:student_app/features/auth/auth_controller.dart';
import 'package:student_app/features/results/stats_widgets.dart';
import 'package:student_app/features/shell/main_shell.dart';

class ResultsScreen extends ConsumerWidget {
  const ResultsScreen({super.key});

  String _pct(double? v) => v == null ? '—' : '${v.toStringAsFixed(v == v.roundToDouble() ? 0 : 1)}%';

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final c = AppPalette.of(context);
    final profile = ref.watch(profileProvider);
    return Scaffold(
      appBar: studentAppBar(context, 'Nəticələr'),
      body: profile.when(
        data: (p) {
          if (p.results.isEmpty) {
            return EmptyStatePanel(
              icon: Icons.insights_outlined,
              title: 'Nəticə hələ yoxdur',
              message: 'İmtahan bitəndən sonra analitika və inkişaf trendi burada görünəcək.',
              actionLabel: 'İmtahanlara bax',
              onAction: () => context.go('/exams'),
            );
          }

          final trend = p.progressTrend
              .asMap()
              .entries
              .map((e) {
                final pct = (e.value['percent'] as num?)?.toDouble() ?? 0;
                final at = e.value['processed_at'] != null
                    ? DateTime.tryParse(e.value['processed_at'] as String)
                    : null;
                final label = at != null ? formatDayMonth(at) : '#${e.key + 1}';
                return (label: label, percent: pct);
              })
              .toList();

          final subjects = p.subjectBreakdown
              .map(
                (s) => (
                  name: s['subject_name'] as String? ?? s['subject_code'] as String? ?? 'Fənn',
                  percent: (s['percent'] as num?)?.toDouble(),
                ),
              )
              .toList();

          return RefreshIndicator(
            onRefresh: () async => ref.invalidate(profileProvider),
            child: ListView(
              padding: const EdgeInsets.fromLTRB(20, 8, 20, 32),
              children: [
                ResultsHeroHeader(
                  percent: p.averagePercent,
                  title: 'Ortalama',
                  band: p.performanceBand,
                  metrics: [
                    (label: 'Ən yaxşı', value: _pct(p.bestPercent)),
                    (label: 'Median', value: _pct(p.medianPercent)),
                    (label: 'İmtahan', value: '${p.distinctExams}'),
                  ],
                ).animate().fadeIn(duration: 400.ms).slideY(begin: 0.04, end: 0, curve: Curves.easeOutCubic),
                const SizedBox(height: 14),
                Row(
                  children: [
                    Expanded(child: StatChip(label: 'Cəhdlər', value: '${p.totalAttempts}')),
                    const SizedBox(width: 8),
                    Expanded(
                      child: StatChip(
                        label: 'Ən aşağı',
                        value: _pct(p.lowestPercent),
                        color: c.warning,
                      ),
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: StatChip(
                        label: 'Nəticə',
                        value: '${p.results.length}',
                        color: c.info,
                      ),
                    ),
                  ],
                ),
                if (trend.length >= 2) ...[
                  const SizedBox(height: 14),
                  SectionCard(
                    title: 'İnkişaf trendi',
                    child: ProgressTrendChart(points: trend),
                  ).animate().fadeIn(delay: 80.ms),
                ],
                if (subjects.isNotEmpty) ...[
                  const SizedBox(height: 14),
                  SectionCard(
                    title: 'Fənn üzrə performans',
                    child: SubjectBars(items: subjects),
                  ).animate().fadeIn(delay: 120.ms),
                ],
                if (p.insights.isNotEmpty) ...[
                  const SizedBox(height: 14),
                  SectionCard(
                    title: p.insights.first['title'] as String? ?? 'Məsləhət',
                    child: Text(
                      p.insights.first['message'] as String? ?? '',
                      style: TextStyle(color: c.ink, height: 1.45),
                    ),
                  ),
                ],
                const SizedBox(height: 18),
                Text(
                  'İmtahan nəticələri',
                  style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w800),
                ),
                const SizedBox(height: 10),
                ...p.results.asMap().entries.map((e) {
                  final i = e.key;
                  final r = e.value;
                  final pct = (r['percent'] as num?)?.toDouble();
                  final examId = r['exam_id'] as int?;
                  final vs = (r['vs_exam_average'] as num?)?.toDouble();
                  final rank = r['rank_in_exam'];
                  final subjectsRow = ((r['subjects'] as List?) ?? [])
                      .cast<Map<String, dynamic>>()
                      .take(3)
                      .map((s) => s['subject_name'] as String? ?? '')
                      .where((s) => s.isNotEmpty)
                      .join(' · ');
                  return Padding(
                    padding: const EdgeInsets.only(bottom: 10),
                    child: Material(
                      color: c.card,
                      borderRadius: BorderRadius.circular(18),
                      child: InkWell(
                        borderRadius: BorderRadius.circular(18),
                        onTap: examId == null ? null : () => context.push('/results/$examId'),
                        child: Container(
                          padding: const EdgeInsets.all(14),
                          decoration: BoxDecoration(
                            borderRadius: BorderRadius.circular(18),
                            border: Border.all(color: c.line),
                          ),
                          child: Row(
                            children: [
                              ScoreRing(percent: pct, size: 64, label: '', compact: true),
                              const SizedBox(width: 12),
                              Expanded(
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Text(
                                      r['exam_title'] as String? ?? 'İmtahan',
                                      maxLines: 2,
                                      overflow: TextOverflow.ellipsis,
                                      style: TextStyle(fontWeight: FontWeight.w800, color: c.ink),
                                    ),
                                    const SizedBox(height: 4),
                                    Text(
                                      [
                                        if (rank != null) 'Reytinq $rank',
                                        if (vs != null) '${vs >= 0 ? '+' : ''}${vs.toStringAsFixed(1)} orta',
                                        if (subjectsRow.isNotEmpty) subjectsRow,
                                      ].join(' · '),
                                      maxLines: 2,
                                      overflow: TextOverflow.ellipsis,
                                      style: TextStyle(color: c.muted, fontSize: 12.5),
                                    ),
                                  ],
                                ),
                              ),
                              Icon(Icons.chevron_right, color: c.muted),
                            ],
                          ),
                        ),
                      ),
                    ).animate().fadeIn(delay: (40 * i).ms),
                  );
                }),
              ],
            ),
          );
        },
        loading: () => const Center(child: CircularProgressIndicator()),
        error: (e, _) => Center(child: Text('$e')),
      ),
    );
  }
}
