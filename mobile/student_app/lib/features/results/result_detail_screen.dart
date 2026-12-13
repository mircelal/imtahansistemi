import 'package:flutter/material.dart';
import 'package:flutter_animate/flutter_animate.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:student_app/core/date_format.dart';
import 'package:student_app/core/repositories.dart';
import 'package:student_app/design/theme.dart';
import 'package:student_app/features/results/stats_widgets.dart';
import 'package:student_app/features/shell/student_nav.dart';

class ResultDetailScreen extends ConsumerWidget {
  const ResultDetailScreen({super.key, required this.examId});
  final int examId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final c = AppPalette.of(context);
    return FutureBuilder<Map<String, dynamic>>(
      future: ref.read(portalRepositoryProvider).examDetail(examId),
      builder: (context, snap) {
        if (!snap.hasData) {
          return Scaffold(
            appBar: studentDetailAppBar(context, 'Nəticə'),
            body: Center(
              child: snap.hasError
                  ? Text('Tapılmadı', style: TextStyle(color: c.muted))
                  : const CircularProgressIndicator(),
            ),
          );
        }
        final d = snap.data!;
        final attempts = ((d['attempts'] as List?) ?? []).cast<Map<String, dynamic>>();
        final best = (d['best_percent'] as num?)?.toDouble();
        final latest = (d['latest_percent'] as num?)?.toDouble();
        final first = (d['first_percent'] as num?)?.toDouble();
        final delta = (d['improvement_delta'] as num?)?.toDouble();
        final cohortAvg = (d['cohort_average_percent'] as num?)?.toDouble();
        final cohortMed = (d['cohort_median_percent'] as num?)?.toDouble();
        final rank = d['rank'];
        final total = d['total_participants'];
        final percentile = (d['percentile'] as num?)?.toDouble();
        final subjectSource = attempts.isNotEmpty ? attempts.first : <String, dynamic>{};
        final subjects = ((subjectSource['subjects'] as List?) ?? [])
            .cast<Map<String, dynamic>>()
            .map(
              (s) => (
                name: s['subject_name'] as String? ?? s['subject_code'] as String? ?? 'Fənn',
                percent: (s['percent'] as num?)?.toDouble(),
              ),
            )
            .toList();

        final trend = attempts.reversed.toList().asMap().entries.map((e) {
          final pct = (e.value['percent'] as num?)?.toDouble() ?? 0;
          return (label: '${e.key + 1}', percent: pct);
        }).toList();

        final deltaLabel = delta == null
            ? '—'
            : '${delta >= 0 ? '+' : ''}${delta.toStringAsFixed(1)}%';

        return Scaffold(
          appBar: studentDetailAppBar(
            context,
            d['exam_title'] as String? ?? 'Nəticə',
          ),
          body: ListView(
            padding: const EdgeInsets.fromLTRB(16, 8, 16, 36),
            children: [
              ResultsHeroHeader(
                percent: best,
                title: 'Ən yaxşı',
                subtitle: percentile != null ? 'Top ${percentile.toStringAsFixed(0)}%' : null,
                band: best == null
                    ? null
                    : best >= 85
                        ? 'excellent'
                        : best >= 70
                            ? 'good'
                            : best >= 50
                                ? 'developing'
                                : 'needs_support',
                metrics: [
                  (label: 'Reytinq', value: '${rank ?? '—'} / ${total ?? '—'}'),
                  (label: 'İrəliləyiş', value: deltaLabel),
                  (label: 'Cəhd', value: '${d['attempt_count'] ?? attempts.length}'),
                ],
              ).animate().fadeIn(duration: 400.ms).scale(
                    begin: const Offset(0.98, 0.98),
                    curve: Curves.easeOutCubic,
                  ),
              if ((d['exam_scope_label'] as String?)?.isNotEmpty == true) ...[
                const SizedBox(height: 10),
                Text(
                  d['exam_scope_label'] as String,
                  textAlign: TextAlign.center,
                  style: TextStyle(color: c.muted, fontSize: 13),
                ),
              ],
              const SizedBox(height: 14),
              SectionCard(
                title: 'Kohort müqayisəsi',
                child: Column(
                  children: [
                    CohortCompareRow(mine: best, avg: cohortAvg, median: cohortMed),
                    if (best != null && cohortAvg != null) ...[
                      const SizedBox(height: 12),
                      Text(
                        best >= cohortAvg
                            ? 'Orta nəticədən ${(best - cohortAvg).toStringAsFixed(1)} faiz yuxarısınız.'
                            : 'Orta nəticədən ${(cohortAvg - best).toStringAsFixed(1)} faiz geridəsiniz.',
                        style: TextStyle(color: c.muted, height: 1.35),
                      ),
                    ],
                  ],
                ),
              ).animate().fadeIn(delay: 60.ms),
              if (subjects.isNotEmpty) ...[
                const SizedBox(height: 14),
                SectionCard(
                  title: 'Fənn bölgüsü',
                  child: SubjectBars(items: subjects),
                ).animate().fadeIn(delay: 100.ms),
              ],
              if (trend.length >= 2) ...[
                const SizedBox(height: 14),
                SectionCard(
                  title: 'Cəhdlər üzrə dinamika',
                  trailing: Text(
                    first != null && latest != null
                        ? '${first.toStringAsFixed(0)} → ${latest.toStringAsFixed(0)}'
                        : '',
                    style: TextStyle(color: c.brand, fontWeight: FontWeight.w700, fontSize: 12),
                  ),
                  child: ProgressTrendChart(points: trend),
                ).animate().fadeIn(delay: 140.ms),
              ],
              const SizedBox(height: 18),
              Text(
                'Cəhdlər',
                style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w800),
              ),
              const SizedBox(height: 10),
              ...attempts.asMap().entries.map((e) {
                final i = e.key;
                final m = e.value;
                final pct = (m['percent'] as num?)?.toDouble();
                final at = m['processed_at'] != null ? DateTime.tryParse(m['processed_at'] as String) : null;
                final score = m['score'];
                final maxScore = m['max_score'];
                final attemptSubjects = ((m['subjects'] as List?) ?? [])
                    .cast<Map<String, dynamic>>()
                    .map(
                      (s) => (
                        name: s['subject_name'] as String? ?? '',
                        percent: (s['percent'] as num?)?.toDouble(),
                      ),
                    )
                    .where((s) => s.name.isNotEmpty)
                    .toList();
                final tone = scoreTone(c, pct);
                return Container(
                  margin: const EdgeInsets.only(bottom: 10),
                  padding: const EdgeInsets.all(14),
                  decoration: BoxDecoration(
                    color: c.card,
                    borderRadius: BorderRadius.circular(18),
                    border: Border.all(color: c.line),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          Container(
                            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                            decoration: BoxDecoration(
                              color: c.brandSoft,
                              borderRadius: BorderRadius.circular(999),
                            ),
                            child: Text(
                              'Cəhd ${attempts.length - i}',
                              style: TextStyle(color: c.onSoft, fontWeight: FontWeight.w700, fontSize: 12),
                            ),
                          ),
                          const Spacer(),
                          Text(
                            pct != null ? '${pct.toStringAsFixed(1)}%' : '—',
                            style: TextStyle(
                              color: tone,
                              fontWeight: FontWeight.w800,
                              fontSize: 18,
                              letterSpacing: -0.4,
                              fontFeatures: const [FontFeature.tabularFigures()],
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 8),
                      Text(
                        [
                          if (score != null && maxScore != null) '$score / $maxScore bal',
                          if (at != null) formatDateTime(at),
                          m['status'] as String? ?? '',
                        ].where((x) => x.toString().isNotEmpty).join(' · '),
                        style: TextStyle(color: c.muted, fontSize: 12.5),
                      ),
                      if (attemptSubjects.isNotEmpty) ...[
                        const SizedBox(height: 12),
                        SubjectBars(items: attemptSubjects),
                      ],
                    ],
                  ),
                ).animate().fadeIn(delay: (40 * i).ms);
              }),
            ],
          ),
        );
      },
    );
  }
}
