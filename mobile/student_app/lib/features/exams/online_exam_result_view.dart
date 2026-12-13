import 'package:flutter/material.dart';
import 'package:student_app/core/models.dart';
import 'package:student_app/design/theme.dart';
import 'package:student_app/features/results/stats_widgets.dart';

/// Onlayn imtahan bitəndən sonra DİM üslublu detallı hesabat.
class OnlineExamResultView extends StatelessWidget {
  const OnlineExamResultView({
    super.key,
    required this.attempt,
    required this.leaveCount,
    this.leaveLimit,
    this.closeReason,
    required this.answered,
    required this.onClose,
    required this.onLobby,
  });

  final OnlineAttempt attempt;
  final int leaveCount;
  final int? leaveLimit;
  final String? closeReason;
  final int answered;
  final VoidCallback onClose;
  final VoidCallback onLobby;

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    final bd = attempt.scoreBreakdown;
    final summary = Map<String, dynamic>.from((bd['summary'] as Map?) ?? {});
    final subjects = ((bd['subjects'] as List?) ?? []).cast<Map>().map((e) => Map<String, dynamic>.from(e)).toList();
    final cohort = Map<String, dynamic>.from((bd['cohort'] as Map?) ?? {});
    final byQuestion = Map<String, dynamic>.from((bd['by_question'] as Map?) ?? {});
    final pending = (summary['pending'] as num?)?.toInt() ??
        (bd['essay_pending'] as num?)?.toInt() ??
        0;
    final showScore = attempt.showResults;
    final hasScore = showScore && attempt.score != null;
    final disqualified = closeReason == 'leave_limit';
    final timedOut = closeReason == 'timeout';
    final percent = (summary['percent'] as num?)?.toDouble() ??
        (hasScore && (attempt.maxScore ?? 0) > 0
            ? 100.0 * attempt.score! / attempt.maxScore!
            : null);
    final band = summary['band'] as String?;
    final correct = (summary['correct'] as num?)?.toInt();
    final wrong = (summary['wrong'] as num?)?.toInt();
    final blank = (summary['blank'] as num?)?.toInt();
    final accuracy = (summary['accuracy_percent'] as num?)?.toDouble();
    final scoringMode = summary['scoring_mode'] as String?;
    final totalQs = (summary['total'] as num?)?.toInt() ?? attempt.questions.length;

    final subjectBars = subjects
        .where((s) => s['code'] != '__default__' || subjects.length == 1)
        .map(
          (s) => (
            name: (s['name'] as String?) ?? (s['code'] as String?) ?? 'Fənn',
            percent: (s['relative_percent'] as num?)?.toDouble() ?? (s['percent'] as num?)?.toDouble(),
          ),
        )
        .toList();

    final reviewRows = byQuestion.entries.map((e) {
      final m = Map<String, dynamic>.from(e.value as Map? ?? {});
      return (
        id: e.key,
        displayNo: (m['display_no'] as num?)?.toInt() ?? 0,
        verdict: (m['verdict'] as String?) ?? 'blank',
        student: (m['student_answer'] as String?) ?? '',
        correct: m['correct_answer'] as String?,
        awarded: (m['awarded'] as num?)?.toDouble(),
        max: (m['max'] as num?)?.toDouble(),
        subject: (m['subject_name'] as String?) ?? '',
        qtype: (m['qtype'] as String?) ?? 'mcq',
      );
    }).toList()
      ..sort((a, b) => a.displayNo.compareTo(b.displayNo));

    return ListView(
      padding: const EdgeInsets.fromLTRB(16, 20, 16, 40),
      children: [
        Center(
          child: Icon(
            disqualified ? Icons.gpp_bad_rounded : Icons.workspace_premium_rounded,
            size: 56,
            color: disqualified ? c.danger : c.success,
          ),
        ),
        const SizedBox(height: 12),
        Text(
          disqualified ? 'İmtahan bağlandı' : 'İmtahan tamamlandı',
          textAlign: TextAlign.center,
          style: Theme.of(context).textTheme.headlineSmall?.copyWith(
                fontWeight: FontWeight.w800,
                letterSpacing: -0.35,
                height: 1.25,
              ),
        ),
        const SizedBox(height: 6),
        Text(
          disqualified
              ? 'Tərk limiti aşıldığı üçün imtahan avtomatik bağlandı'
              : timedOut
                  ? 'Vaxt bitdi — cavablar avtomatik təhvil verildi'
                  : (!showScore
                      ? 'Nəticə sonra elan olunacaq'
                      : (hasScore ? 'Detallı hesabatınız hazırdır' : 'Bal hesablanır — bir az gözləyin')),
          textAlign: TextAlign.center,
          style: TextStyle(
            color: disqualified ? c.danger : c.muted,
            fontWeight: FontWeight.w600,
            height: 1.35,
          ),
        ),
        const SizedBox(height: 18),
        if (showScore && hasScore)
          ResultsHeroHeader(
            percent: percent,
            title: 'Ümumi bal',
            subtitle: scoringMode == 'dim_weighted' ? 'DİM nisbi bal' : null,
            band: band,
            metrics: [
              (
                label: 'Bal',
                value: _fmtScore(attempt.score, attempt.maxScore),
              ),
              (
                label: 'Reytinq',
                value: cohort['rank'] != null
                    ? '${cohort['rank']} / ${cohort['total_participants'] ?? '—'}'
                    : '—',
              ),
              (
                label: 'Düzgünlük',
                value: accuracy != null ? '${accuracy.toStringAsFixed(0)}%' : '—',
              ),
            ],
          )
        else
          _PendingScoreCard(
            showScore: showScore,
            answered: answered,
            total: totalQs,
          ),
        if (!showScore) ...[
          const SizedBox(height: 12),
          _InfoBanner(
            color: c.info,
            text: 'Bal və detallı nəticə hələ açıqlanmayıb. Daha sonra zaldan yoxlaya bilərsiniz.',
          ),
        ],
        if (showScore && pending > 0) ...[
          const SizedBox(height: 12),
          _InfoBanner(
            color: c.warning,
            text: '$pending açıq sual yoxlanır — yekun bal dəyişə bilər.',
          ),
        ],
        if (showScore && hasScore && correct != null) ...[
          const SizedBox(height: 14),
          SectionCard(
            title: 'Cavab statistikası',
            child: Column(
              children: [
                Row(
                  children: [
                    Expanded(child: StatChip(label: 'Doğru', value: '$correct', color: c.success)),
                    const SizedBox(width: 8),
                    Expanded(child: StatChip(label: 'Səhv', value: '${wrong ?? 0}', color: c.danger)),
                    const SizedBox(width: 8),
                    Expanded(child: StatChip(label: 'Boş', value: '${blank ?? 0}', color: c.muted)),
                  ],
                ),
                const SizedBox(height: 12),
                Text(
                  'Cəmi $totalQs sual · cavablanıb ${summary['answered'] ?? answered}'
                  '${accuracy != null ? ' · düzgünlük ${accuracy.toStringAsFixed(0)}%' : ''}',
                  style: TextStyle(color: c.muted, height: 1.35, fontWeight: FontWeight.w600),
                ),
                if (summary['negative_marking'] == true) ...[
                  const SizedBox(height: 8),
                  Text(
                    'Bu imtahanda səhv cavaba mənfi bal tətbiq olunur.',
                    style: TextStyle(color: c.warning, fontWeight: FontWeight.w700, fontSize: 12),
                  ),
                ],
              ],
            ),
          ),
        ],
        if (showScore && subjectBars.isNotEmpty && subjects.any((s) => s['code'] != '__default__')) ...[
          const SizedBox(height: 14),
          SectionCard(
            title: 'Fənn üzrə nəticə',
            trailing: Text(
              scoringMode == 'dim_weighted' ? 'nisbi bal' : 'faiz',
              style: TextStyle(color: c.brand, fontWeight: FontWeight.w700, fontSize: 12),
            ),
            child: Column(
              children: [
                SubjectBars(items: subjectBars),
                const SizedBox(height: 4),
                ...subjects.where((s) => s['code'] != '__default__').map((s) {
                  final name = s['name'] ?? s['code'] ?? 'Fənn';
                  final d = s['correct'] ?? 0;
                  final w = s['wrong'] ?? 0;
                  final b = s['blank'] ?? 0;
                  final rel = s['relative_score'];
                  final relMax = s['relative_max'];
                  final weight = (s['weight'] as num?)?.toDouble();
                  return Padding(
                    padding: const EdgeInsets.only(bottom: 8),
                    child: Row(
                      children: [
                        Expanded(
                          child: Text(
                            '$name · D:$d  S:$w  B:$b'
                            '${rel != null && scoringMode == 'dim_weighted' ? ' · ${_fmtNum(rel)}/${_fmtNum(relMax)}' : ''}'
                            '${weight != null && weight != 1.0 ? ' · çəki ${weight.toStringAsFixed(1)}' : ''}',
                            style: TextStyle(color: c.muted, fontSize: 12, fontWeight: FontWeight.w600),
                          ),
                        ),
                      ],
                    ),
                  );
                }),
              ],
            ),
          ),
        ],
        if (showScore && cohort.isNotEmpty) ...[
          const SizedBox(height: 14),
          SectionCard(
            title: 'İştirakçılarla müqayisə',
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                CohortCompareRow(
                  mine: (cohort['mine_percent'] as num?)?.toDouble() ?? percent,
                  avg: (cohort['average_percent'] as num?)?.toDouble(),
                  median: (cohort['median_percent'] as num?)?.toDouble(),
                ),
                if (cohort['percentile'] != null) ...[
                  const SizedBox(height: 12),
                  Text(
                    'Siz iştirakçıların top ${(_asDouble(cohort['percentile']) ?? 0).toStringAsFixed(0)}%-indəsiniz'
                    '${cohort['rank'] != null ? ' (yer: ${cohort['rank']}/${cohort['total_participants']})' : ''}.',
                    style: TextStyle(color: c.muted, height: 1.35),
                  ),
                ],
              ],
            ),
          ),
        ],
        if (showScore && reviewRows.isNotEmpty) ...[
          const SizedBox(height: 14),
          SectionCard(
            title: 'Sual üzrə baxış',
            trailing: Text(
              '${reviewRows.where((r) => r.verdict == 'correct').length}/${reviewRows.length}',
              style: TextStyle(color: c.brand, fontWeight: FontWeight.w700, fontSize: 12),
            ),
            child: Column(
              children: [
                Wrap(
                  spacing: 6,
                  runSpacing: 6,
                  children: [
                    for (final r in reviewRows)
                      _QChip(
                        no: r.displayNo,
                        color: _verdictColor(c, r.verdict),
                      ),
                  ],
                ),
                const SizedBox(height: 14),
                ...reviewRows.map((r) => _QuestionReviewTile(row: r)),
              ],
            ),
          ),
        ],
        const SizedBox(height: 12),
        Container(
          padding: const EdgeInsets.all(14),
          decoration: BoxDecoration(
            color: leaveCount > 0 ? c.danger.withValues(alpha: 0.1) : c.accentSoft,
            borderRadius: BorderRadius.circular(14),
          ),
          child: Text(
            leaveCount > 0
                ? (leaveLimit != null && leaveLimit! > 0
                    ? 'Tətbiqdən çıxış: $leaveCount/$leaveLimit · ${attempt.leaveSecondsTotal} saniyə qeydə alınıb.'
                    : 'Tətbiqdən çıxış: $leaveCount dəfə · ${attempt.leaveSecondsTotal} saniyə qeydə alınıb.')
                : 'İmtahan ərzində tətbiqdən çıxış olmayıb.',
            style: TextStyle(height: 1.45, fontWeight: FontWeight.w600, color: leaveCount > 0 ? c.danger : c.ink),
          ),
        ),
        const SizedBox(height: 24),
        FilledButton(
          style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(50)),
          onPressed: onClose,
          child: const Text('İmtahanlara qayıt'),
        ),
        const SizedBox(height: 8),
        TextButton(onPressed: onLobby, child: const Text('Zala qayıt')),
      ],
    );
  }

  static String _fmtScore(double? score, double? max) {
    if (score == null) return '—';
    final s = _fmtNum(score);
    if (max == null) return s;
    return '$s / ${_fmtNum(max)}';
  }

  static String _fmtNum(Object? v) {
    final n = _asDouble(v);
    if (n == null) return '—';
    if (n == n.roundToDouble()) return n.toStringAsFixed(0);
    return n.toStringAsFixed(1);
  }

  static double? _asDouble(Object? v) {
    if (v is num) return v.toDouble();
    return null;
  }

  static Color _verdictColor(AppPalette c, String verdict) => switch (verdict) {
        'correct' || 'graded' => c.success,
        'wrong' => c.danger,
        'pending' => c.warning,
        _ => c.muted,
      };
}

class _PendingScoreCard extends StatelessWidget {
  const _PendingScoreCard({required this.showScore, required this.answered, required this.total});
  final bool showScore;
  final int answered;
  final int total;

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.fromLTRB(20, 22, 20, 20),
      decoration: BoxDecoration(
        gradient: LinearGradient(colors: c.heroGradient),
        borderRadius: BorderRadius.circular(20),
      ),
      child: Column(
        children: [
          Text(
            showScore ? '—' : '• • •',
            style: TextStyle(fontSize: 44, fontWeight: FontWeight.w800, letterSpacing: -1, color: c.onBrand),
          ),
          Text(
            showScore ? 'bal gözlənilir' : 'nəticə gözlənilir',
            style: TextStyle(color: c.onBrand.withValues(alpha: 0.85), fontWeight: FontWeight.w600),
          ),
          const SizedBox(height: 14),
          Text(
            'Cavablanıb: $answered / $total',
            style: TextStyle(color: c.onBrand, fontWeight: FontWeight.w700),
          ),
        ],
      ),
    );
  }
}

class _InfoBanner extends StatelessWidget {
  const _InfoBanner({required this.color, required this.text});
  final Color color;
  final String text;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.12),
        borderRadius: BorderRadius.circular(14),
      ),
      child: Text(text, style: TextStyle(color: color, height: 1.4, fontWeight: FontWeight.w700)),
    );
  }
}

class _QChip extends StatelessWidget {
  const _QChip({required this.no, required this.color});
  final int no;
  final Color color;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: 34,
      height: 34,
      alignment: Alignment.center,
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.15),
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: color.withValues(alpha: 0.45)),
      ),
      child: Text(
        '$no',
        style: TextStyle(color: color, fontWeight: FontWeight.w800, fontSize: 12),
      ),
    );
  }
}

class _QuestionReviewTile extends StatelessWidget {
  const _QuestionReviewTile({required this.row});
  final ({
    String id,
    int displayNo,
    String verdict,
    String student,
    String? correct,
    double? awarded,
    double? max,
    String subject,
    String qtype,
  }) row;

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    final color = OnlineExamResultView._verdictColor(c, row.verdict);
    final label = switch (row.verdict) {
      'correct' => 'Doğru',
      'wrong' => 'Səhv',
      'blank' => 'Boş',
      'pending' => 'Yoxlanır',
      'graded' => 'Qiymətləndirilib',
      _ => row.verdict,
    };
    return Container(
      margin: const EdgeInsets.only(bottom: 8),
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
      decoration: BoxDecoration(
        color: c.card,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: c.line),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Container(
            width: 28,
            height: 28,
            alignment: Alignment.center,
            decoration: BoxDecoration(
              color: color.withValues(alpha: 0.14),
              borderRadius: BorderRadius.circular(8),
            ),
            child: Text('${row.displayNo}', style: TextStyle(color: color, fontWeight: FontWeight.w800, fontSize: 12)),
          ),
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Text(label, style: TextStyle(color: color, fontWeight: FontWeight.w800, fontSize: 13)),
                    if (row.subject.isNotEmpty) ...[
                      Text(' · ', style: TextStyle(color: c.muted)),
                      Flexible(
                        child: Text(
                          row.subject,
                          overflow: TextOverflow.ellipsis,
                          style: TextStyle(color: c.muted, fontWeight: FontWeight.w600, fontSize: 12),
                        ),
                      ),
                    ],
                    const Spacer(),
                    if (row.awarded != null)
                      Text(
                        '${OnlineExamResultView._fmtNum(row.awarded)}/${OnlineExamResultView._fmtNum(row.max)}',
                        style: TextStyle(color: c.ink, fontWeight: FontWeight.w700, fontSize: 12),
                      ),
                  ],
                ),
                const SizedBox(height: 4),
                Text(
                  row.verdict == 'blank'
                      ? 'Cavab verilməyib'
                      : row.qtype == 'essay'
                          ? 'Açıq cavab təhvil verilib'
                          : 'Sizin: ${row.student.isEmpty ? '—' : row.student}'
                              '${row.correct != null && row.correct!.isNotEmpty ? '  ·  Doğru: ${row.correct}' : ''}',
                  style: TextStyle(color: c.muted, fontSize: 12, height: 1.35),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
