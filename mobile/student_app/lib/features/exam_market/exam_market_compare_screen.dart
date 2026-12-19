import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:student_app/core/api_errors.dart';
import 'package:student_app/core/models.dart';
import 'package:student_app/core/repositories.dart';
import 'package:student_app/design/theme.dart';
import 'package:student_app/features/shell/student_nav.dart';

final marketplaceCompareProvider =
    FutureProvider.autoDispose.family<List<MarketplaceListing>, int>((ref, listingId) async {
  return ref.read(portalRepositoryProvider).marketplaceCompare(listingId);
});

class ExamMarketCompareScreen extends ConsumerWidget {
  const ExamMarketCompareScreen({super.key, required this.listingId});
  final int listingId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final c = AppPalette.of(context);
    final rows = ref.watch(marketplaceCompareProvider(listingId));

    return Scaffold(
      appBar: studentDetailAppBar(context, 'Qiymət müqayisəsi'),
      body: rows.when(
        loading: () => const Center(child: CircularProgressIndicator()),
        error: (e, _) => Center(child: Text('$e')),
        data: (list) {
          if (list.isEmpty) {
            return Center(child: Text('Müqayisə üçün kurs yoxdur', style: TextStyle(color: c.muted)));
          }
          return ListView.separated(
            padding: const EdgeInsets.fromLTRB(20, 8, 20, 28),
            itemCount: list.length,
            separatorBuilder: (_, __) => const SizedBox(height: 8),
            itemBuilder: (context, i) {
              final item = list[i];
              final place = [
                if ((item.regionName ?? '').isNotEmpty) item.regionName!,
                if ((item.areaName ?? '').isNotEmpty) item.areaName!,
              ].join(' · ');
              final status = item.applicationStatus;
              final busy = status == 'pending' || status == 'confirmed';
              return Material(
                color: c.card,
                borderRadius: BorderRadius.circular(14),
                child: Container(
                  padding: const EdgeInsets.fromLTRB(14, 12, 14, 12),
                  decoration: BoxDecoration(
                    borderRadius: BorderRadius.circular(14),
                    border: Border.all(
                      color: item.listingId == listingId ? c.brand : c.line,
                      width: item.listingId == listingId ? 1.4 : 1,
                    ),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        item.courseName,
                        style: Theme.of(context).textTheme.titleSmall?.copyWith(color: c.ink),
                      ),
                      if (place.isNotEmpty) ...[
                        const SizedBox(height: 4),
                        Text(place, style: TextStyle(color: c.muted, fontSize: 12)),
                      ],
                      const SizedBox(height: 8),
                      Row(
                        children: [
                          Text(
                            '${item.priceAmount.toStringAsFixed(2)} ${item.currency}',
                            style: TextStyle(
                              color: c.brand,
                              fontWeight: FontWeight.w700,
                              fontSize: 16,
                            ),
                          ),
                          const Spacer(),
                          if (!busy)
                            FilledButton(
                              onPressed: () async {
                                try {
                                  await ref
                                      .read(portalRepositoryProvider)
                                      .createExamSaleApplication(item.listingId);
                                  ref.invalidate(marketplaceCompareProvider(listingId));
                                  if (context.mounted) {
                                    ScaffoldMessenger.of(context).showSnackBar(
                                      const SnackBar(content: Text('Müraciət göndərildi')),
                                    );
                                  }
                                } catch (e) {
                                  if (context.mounted) {
                                    ScaffoldMessenger.of(context).showSnackBar(
                                      SnackBar(content: Text(apiErrorMessage(e))),
                                    );
                                  }
                                }
                              },
                              child: const Text('Müraciət et'),
                            )
                          else
                            Text(
                              status == 'confirmed' ? 'Təsdiqlənib' : 'Gözləyir',
                              style: TextStyle(color: c.muted, fontSize: 13),
                            ),
                        ],
                      ),
                      TextButton(
                        onPressed: () => context.push(
                          '$examMarketPath/courses/${item.courseId}',
                        ),
                        child: const Text('Kursu aç'),
                      ),
                    ],
                  ),
                ),
              );
            },
          );
        },
      ),
    );
  }
}
