import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:student_app/core/api_errors.dart';
import 'package:student_app/core/models.dart';
import 'package:student_app/core/repositories.dart';
import 'package:student_app/design/theme.dart';
import 'package:student_app/features/exam_market/open_ticket_button.dart';
import 'package:student_app/features/shell/student_nav.dart';

final myExamSaleApplicationsProvider =
    FutureProvider.autoDispose<List<ExamSaleApplication>>((ref) async {
  return ref.read(portalRepositoryProvider).myExamSaleApplications();
});

class ExamMarketApplicationsScreen extends ConsumerWidget {
  const ExamMarketApplicationsScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final c = AppPalette.of(context);
    final apps = ref.watch(myExamSaleApplicationsProvider);

    return Scaffold(
      appBar: studentDetailAppBar(context, 'Müraciətlərim'),
      body: apps.when(
        loading: () => const Center(child: CircularProgressIndicator()),
        error: (e, _) => Center(child: Text('$e')),
        data: (list) {
          if (list.isEmpty) {
            return Center(
              child: Text('Hələ müraciət yoxdur', style: TextStyle(color: c.muted)),
            );
          }
          return RefreshIndicator(
            onRefresh: () async => ref.invalidate(myExamSaleApplicationsProvider),
            child: ListView.separated(
              padding: const EdgeInsets.fromLTRB(20, 8, 20, 28),
              itemCount: list.length,
              separatorBuilder: (_, __) => const SizedBox(height: 8),
              itemBuilder: (context, i) {
                final a = list[i];
                final statusLabel = switch (a.status) {
                  'pending' => 'Gözləyir',
                  'confirmed' => 'Təsdiqlənib',
                  'rejected' => 'Rədd',
                  'cancelled' => 'Ləğv',
                  _ => a.status,
                };
                final reason = a.cancelReason ?? a.rejectReason;
                return Material(
                  color: c.card,
                  borderRadius: BorderRadius.circular(14),
                  child: Container(
                    padding: const EdgeInsets.fromLTRB(14, 12, 14, 12),
                    decoration: BoxDecoration(
                      borderRadius: BorderRadius.circular(14),
                      border: Border.all(color: c.line),
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          '${a.gradeLevel}. sinif · ${a.priceAmount.toStringAsFixed(2)} ${a.currency}',
                          style: Theme.of(context).textTheme.titleSmall?.copyWith(color: c.ink),
                        ),
                        const SizedBox(height: 4),
                        Text(statusLabel, style: TextStyle(color: c.brand, fontSize: 13)),
                        if ((reason ?? '').isNotEmpty) ...[
                          const SizedBox(height: 4),
                          Text(reason!, style: TextStyle(color: c.muted, fontSize: 12)),
                        ],
                        if (a.status == 'pending') ...[
                          const SizedBox(height: 8),
                          Align(
                            alignment: Alignment.centerRight,
                            child: TextButton(
                              onPressed: () async {
                                try {
                                  await ref
                                      .read(portalRepositoryProvider)
                                      .cancelExamSaleApplication(a.id);
                                  ref.invalidate(myExamSaleApplicationsProvider);
                                } catch (e) {
                                  if (context.mounted) {
                                    ScaffoldMessenger.of(context).showSnackBar(
                                      SnackBar(content: Text(apiErrorMessage(e))),
                                    );
                                  }
                                }
                              },
                              child: const Text('Ləğv et'),
                            ),
                          ),
                        ],
                        if (a.status == 'confirmed')
                          Padding(
                            padding: const EdgeInsets.only(top: 8),
                            child: OpenTicketButton(examId: a.examId),
                          ),
                        if (a.status == 'confirmed')
                          Padding(
                            padding: const EdgeInsets.only(top: 6),
                            child: Text(
                              'Təsdiqlənmiş müraciəti yalnız kurs ləğv edə bilər.',
                              style: TextStyle(color: c.muted, fontSize: 12),
                            ),
                          ),
                      ],
                    ),
                  ),
                );
              },
            ),
          );
        },
      ),
    );
  }
}
