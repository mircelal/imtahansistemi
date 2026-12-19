import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:student_app/core/api_errors.dart';
import 'package:student_app/core/date_format.dart';
import 'package:student_app/core/models.dart';
import 'package:student_app/core/repositories.dart';
import 'package:student_app/design/theme.dart';
import 'package:student_app/features/shell/student_nav.dart';

final marketplaceListingsProvider =
    FutureProvider.autoDispose.family<List<MarketplaceListing>, int>((ref, courseId) async {
  return ref.read(portalRepositoryProvider).marketplaceListings(courseId);
});

class ExamMarketCourseScreen extends ConsumerWidget {
  const ExamMarketCourseScreen({super.key, required this.courseId});
  final int courseId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final c = AppPalette.of(context);
    final listings = ref.watch(marketplaceListingsProvider(courseId));

    return Scaffold(
      appBar: studentDetailAppBar(context, 'Kurs imtahanları'),
      body: listings.when(
        loading: () => const Center(child: CircularProgressIndicator()),
        error: (e, _) => Center(child: Text('$e')),
        data: (list) {
          if (list.isEmpty) {
            return Center(
              child: Text(
                'Bu kursda sinfinizə uyğun aktiv listing yoxdur.',
                style: TextStyle(color: c.muted),
                textAlign: TextAlign.center,
              ),
            );
          }
          final title = list.first.courseName;
          return RefreshIndicator(
            onRefresh: () async => ref.invalidate(marketplaceListingsProvider(courseId)),
            child: ListView.separated(
              padding: const EdgeInsets.fromLTRB(20, 8, 20, 28),
              itemCount: list.length + 1,
              separatorBuilder: (_, __) => const SizedBox(height: 8),
              itemBuilder: (context, i) {
                if (i == 0) {
                  final place = [
                    if ((list.first.regionName ?? '').isNotEmpty) list.first.regionName!,
                    if ((list.first.areaName ?? '').isNotEmpty) list.first.areaName!,
                  ].join(' · ');
                  return Padding(
                    padding: const EdgeInsets.only(bottom: 4),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(title, style: Theme.of(context).textTheme.titleMedium?.copyWith(color: c.ink)),
                        if (place.isNotEmpty) ...[
                          const SizedBox(height: 4),
                          Text(place, style: TextStyle(color: c.muted, fontSize: 13)),
                        ],
                      ],
                    ),
                  );
                }
                final item = list[i - 1];
                return _ListingCard(item: item);
              },
            ),
          );
        },
      ),
    );
  }
}

class _ListingCard extends ConsumerWidget {
  const _ListingCard({required this.item});
  final MarketplaceListing item;

  String get _statusLabel => switch (item.applicationStatus) {
        'pending' => 'Gözləyir',
        'confirmed' => 'Təsdiqlənib',
        _ => 'Müraciət et',
      };

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final c = AppPalette.of(context);
    final busy = item.applicationStatus == 'pending' || item.applicationStatus == 'confirmed';
    final meta = [
      if ((item.sessionTitle ?? '').isNotEmpty) item.sessionTitle!,
      item.examTypeSlug,
      '${item.gradeLevel}. sinif',
      if (item.scheduledAt != null) formatDateTime(item.scheduledAt),
    ].join(' · ');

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
            Text(item.examTitle, style: Theme.of(context).textTheme.titleSmall?.copyWith(color: c.ink)),
            const SizedBox(height: 4),
            Text(meta, style: TextStyle(color: c.muted, fontSize: 12)),
            if ((item.venue ?? '').isNotEmpty) ...[
              const SizedBox(height: 4),
              Text(item.venue!, style: TextStyle(color: c.muted, fontSize: 12)),
            ],
            const SizedBox(height: 10),
            Row(
              children: [
                Text(
                  '${item.priceAmount.toStringAsFixed(2)} ${item.currency}',
                  style: TextStyle(color: c.brand, fontWeight: FontWeight.w700, fontSize: 16),
                ),
                const Spacer(),
                TextButton(
                  onPressed: () => context.push(
                    '$examMarketPath/listings/${item.listingId}/compare',
                  ),
                  child: const Text('Müqayisə'),
                ),
                const SizedBox(width: 4),
                FilledButton(
                  onPressed: busy
                      ? null
                      : () async {
                          try {
                            await ref
                                .read(portalRepositoryProvider)
                                .createExamSaleApplication(item.listingId);
                            ref.invalidate(marketplaceListingsProvider(item.courseId));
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
                  child: Text(_statusLabel),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}
