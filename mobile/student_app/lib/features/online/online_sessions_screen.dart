import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:student_app/core/date_format.dart';
import 'package:student_app/core/models.dart';
import 'package:student_app/core/repositories.dart';
import 'package:student_app/design/theme.dart';
import 'package:student_app/features/auth/auth_controller.dart';
import 'package:student_app/features/shell/main_shell.dart';

final onlineSessionsProvider = FutureProvider.autoDispose<OnlineSessions>((ref) {
  ref.watch(studyRevisionProvider);
  return ref.read(onlineExamRepositoryProvider).sessions();
});

String _langLabel(String? lang) => switch (lang) {
      'az' => 'Azərbaycan',
      'rus' => 'Rus',
      _ => lang ?? '',
    };

String _examLabel(OnlineKindExam e) {
  final parts = [
    if (e.gradeLevel != null) '${e.gradeLevel}-ci sinif',
    if (e.languageSection != null) _langLabel(e.languageSection),
  ];
  return parts.isEmpty ? 'İmtahan' : parts.join(' · ');
}

/// Profildəki sinif və dilə uyğun imtahanlar; profil boşdursa hamısı.
List<OnlineKindExam> matchingExams(OnlineKind kind, int? grade, String? lang) {
  return kind.exams
      .where((e) => grade == null || e.gradeLevel == null || e.gradeLevel == grade)
      .where((e) => lang == null || e.languageSection == null || e.languageSection == lang)
      .toList();
}

class OnlineSessionsScreen extends ConsumerWidget {
  const OnlineSessionsScreen({super.key});

  Future<void> _openKind(BuildContext context, OnlineKind kind, OnlineSessions data) async {
    final matches = matchingExams(kind, data.studentGrade, data.studentLanguage);
    if (matches.length == 1) {
      context.push('/online/${matches.first.examId}');
      return;
    }
    final options = matches.isEmpty ? kind.exams : matches;
    final picked = await showModalBottomSheet<OnlineKindExam>(
      context: context,
      showDragHandle: true,
      builder: (ctx) => SafeArea(
        child: ListView(
          shrinkWrap: true,
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 0, 20, 8),
              child: Text(
                '${kind.label} — sinif və dili seçin',
                style: Theme.of(ctx).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w800),
              ),
            ),
            for (final e in options)
              ListTile(
                title: Text(_examLabel(e)),
                trailing: const Icon(Icons.chevron_right_rounded),
                onTap: () => Navigator.of(ctx).pop(e),
              ),
          ],
        ),
      ),
    );
    if (picked != null && context.mounted) {
      context.push('/online/${picked.examId}');
    }
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final c = AppPalette.of(context);
    final async = ref.watch(onlineSessionsProvider);
    return Scaffold(
      appBar: studentAppBar(context, 'Onlayn imtahan'),
      body: RefreshIndicator(
        onRefresh: () => ref.refresh(onlineSessionsProvider.future),
        child: async.when(
          loading: () => const Center(child: CircularProgressIndicator()),
          error: (e, _) => ListView(children: [
            Padding(padding: const EdgeInsets.all(24), child: Text('Xəta: $e')),
          ]),
          data: (data) {
            if (data.sessions.isEmpty) {
              return ListView(children: [
                Padding(
                  padding: const EdgeInsets.all(32),
                  child: Text(
                    'Hazırda onlayn imtahan yoxdur.',
                    textAlign: TextAlign.center,
                    style: TextStyle(color: c.muted),
                  ),
                ),
              ]);
            }
            return ListView.separated(
              padding: const EdgeInsets.fromLTRB(20, 8, 20, 28),
              itemCount: data.sessions.length,
              separatorBuilder: (_, _) => const SizedBox(height: 12),
              itemBuilder: (context, i) {
                final s = data.sessions[i];
                final live = s.lifecycleStatus == 'live';
                return Container(
                  padding: const EdgeInsets.all(16),
                  decoration: BoxDecoration(
                    color: c.card,
                    borderRadius: BorderRadius.circular(20),
                    border: Border.all(color: c.line),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Container(
                        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                        decoration: BoxDecoration(
                          color: live ? c.success.withValues(alpha: 0.12) : c.accentSoft,
                          borderRadius: BorderRadius.circular(999),
                        ),
                        child: Text(
                          live ? 'Davam edir' : 'Yaxınlaşır',
                          style: TextStyle(
                            color: live ? c.success : c.warning,
                            fontWeight: FontWeight.w700,
                            fontSize: 12,
                          ),
                        ),
                      ),
                      const SizedBox(height: 10),
                      Text(
                        s.title,
                        style: Theme.of(context).textTheme.titleMedium?.copyWith(
                              fontWeight: FontWeight.w800,
                              letterSpacing: -0.2,
                            ),
                      ),
                      if (s.scheduledAt != null) ...[
                        const SizedBox(height: 6),
                        Row(children: [
                          Icon(Icons.schedule, size: 16, color: c.muted),
                          const SizedBox(width: 6),
                          Expanded(
                            child: Text(
                              s.endsAt != null
                                  ? '${formatDateTime(s.scheduledAt)} – ${formatDateTime(s.endsAt)}'
                                  : formatDateTime(s.scheduledAt),
                              style: TextStyle(color: c.muted),
                            ),
                          ),
                        ]),
                      ],
                      if (s.durationMinutes != null) ...[
                        const SizedBox(height: 4),
                        Row(children: [
                          Icon(Icons.timer_outlined, size: 16, color: c.muted),
                          const SizedBox(width: 6),
                          Text('${s.durationMinutes} dəqiqə', style: TextStyle(color: c.muted)),
                        ]),
                      ],
                      const SizedBox(height: 12),
                      Text(
                        'İmtahan növünü seçin',
                        style: TextStyle(color: c.muted, fontSize: 12, fontWeight: FontWeight.w700),
                      ),
                      const SizedBox(height: 8),
                      Wrap(
                        spacing: 8,
                        runSpacing: 8,
                        children: [
                          for (final k in s.kinds)
                            ActionChip(
                              label: Text(k.label),
                              labelStyle: TextStyle(color: c.brand, fontWeight: FontWeight.w700),
                              backgroundColor: c.brandSoft,
                              side: BorderSide.none,
                              onPressed: () => _openKind(context, k, data),
                            ),
                        ],
                      ),
                    ],
                  ),
                );
              },
            );
          },
        ),
      ),
    );
  }
}
