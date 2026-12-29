import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:student_app/core/api_errors.dart';
import 'package:student_app/core/date_format.dart';
import 'package:student_app/core/models.dart';
import 'package:student_app/core/repositories.dart';
import 'package:student_app/design/theme.dart';
import 'package:student_app/features/auth/auth_controller.dart';
import 'package:student_app/features/exam_market/course_widgets.dart';
import 'package:student_app/features/exam_market/open_ticket_button.dart';
import 'package:student_app/features/shell/student_nav.dart';
import 'package:url_launcher/url_launcher.dart';

final marketplaceListingsProvider = FutureProvider.autoDispose.family<List<MarketplaceListing>, int>((
  ref,
  courseId,
) async {
  ref.watch(studyRevisionProvider);
  return ref.read(portalRepositoryProvider).marketplaceListings(courseId);
});

final _courseProfileProvider = FutureProvider.autoDispose.family<MarketplaceCourse, int>((ref, courseId) {
  return ref.read(portalRepositoryProvider).marketplaceCourse(courseId);
});

class ExamMarketCourseScreen extends ConsumerWidget {
  const ExamMarketCourseScreen({super.key, required this.courseId});
  final int courseId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final c = AppPalette.of(context);
    final course = ref.watch(_courseProfileProvider(courseId));
    final listings = ref.watch(marketplaceListingsProvider(courseId));

    return Scaffold(
      appBar: studentDetailAppBar(context, 'Kurs profili'),
      body: course.when(
        loading: () => const Center(child: CircularProgressIndicator()),
        error: (e, _) => Center(child: Text(apiErrorMessage(e))),
        data: (data) => RefreshIndicator(
          onRefresh: () async {
            ref.invalidate(_courseProfileProvider(courseId));
            ref.invalidate(marketplaceListingsProvider(courseId));
          },
          child: ListView(
            padding: const EdgeInsets.fromLTRB(20, 8, 20, 28),
            children: [
              _CourseProfile(course: data),
              const SizedBox(height: 22),
              Text(
                'İmtahanlar',
                style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w800, color: c.ink),
              ),
              const SizedBox(height: 10),
              ...listings.when(
                loading: () => const [Center(child: CircularProgressIndicator())],
                error: (e, _) => [Text(apiErrorMessage(e), style: TextStyle(color: c.muted))],
                data: (list) => list.isEmpty
                    ? [Text('Bu kursda sinfinizə uyğun imtahan yoxdur.', style: TextStyle(color: c.muted))]
                    : [
                        for (final item in list)
                          Padding(
                            padding: const EdgeInsets.only(bottom: 10),
                            child: _ListingCard(item: item),
                          ),
                      ],
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _CourseProfile extends ConsumerWidget {
  const _CourseProfile({required this.course});
  final MarketplaceCourse course;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final c = AppPalette.of(context);
    final address = courseAddress(course);
    final about = (course.description ?? '').trim();
    final phone = (course.phone ?? '').replaceAll(RegExp(r'[^\d+]'), '');
    final meters = courseMeters(course, ref.watch(userLocationProvider).asData?.value);
    final destination = coursePoint(course) != null
        ? '${course.latitude},${course.longitude}'
        : (course.address ?? '').trim();

    Future<void> open(Uri uri) async {
      var ok = false;
      try {
        ok = await launchUrl(uri, mode: LaunchMode.externalApplication);
      } catch (_) {}
      if (!ok && context.mounted) {
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Açmaq mümkün olmadı')));
      }
    }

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
          Row(
            children: [
              CourseLogo(course: course, size: 72),
              const SizedBox(width: 14),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      course.courseName,
                      style: Theme.of(
                        context,
                      ).textTheme.titleLarge?.copyWith(fontWeight: FontWeight.w800, color: c.ink),
                    ),
                    if (meters != null)
                      Text(
                        'Sizdən ≈ ${distanceLabel(meters)}',
                        style: TextStyle(color: c.info, fontWeight: FontWeight.w600, fontSize: 13),
                      ),
                  ],
                ),
              ),
            ],
          ),
          if (about.isNotEmpty) ...[
            const SizedBox(height: 14),
            Text(about, style: TextStyle(color: c.ink, height: 1.4)),
          ],
          if (address.isNotEmpty) ...[
            const SizedBox(height: 12),
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Icon(Icons.place_outlined, size: 18, color: c.muted),
                const SizedBox(width: 6),
                Expanded(
                  child: Text(address, style: TextStyle(color: c.muted)),
                ),
              ],
            ),
          ],
          if (phone.isNotEmpty) ...[
            const SizedBox(height: 6),
            Row(
              children: [
                Icon(Icons.phone_outlined, size: 18, color: c.muted),
                const SizedBox(width: 6),
                Expanded(
                  child: Text(course.phone!.trim(), style: TextStyle(color: c.muted)),
                ),
              ],
            ),
          ],
          if (phone.isNotEmpty || destination.isNotEmpty) ...[
            const SizedBox(height: 14),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                if (phone.isNotEmpty)
                  OutlinedButton.icon(
                    onPressed: () => open(Uri(scheme: 'tel', path: phone)),
                    icon: const Icon(Icons.call_outlined, size: 18),
                    label: const Text('Zəng et'),
                  ),
                if (destination.isNotEmpty)
                  OutlinedButton.icon(
                    onPressed: () =>
                        open(Uri.https('www.google.com', '/maps/dir/', {'api': '1', 'destination': destination})),
                    icon: const Icon(Icons.directions_outlined, size: 18),
                    label: const Text('Yol göstər'),
                  ),
              ],
            ),
          ],
        ],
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
            if (item.applicationStatus == 'confirmed') ...[
              const SizedBox(height: 6),
              Text(
                '✓ Təsdiqlənib',
                style: TextStyle(color: c.success, fontWeight: FontWeight.w700, fontSize: 13),
              ),
            ],
            const SizedBox(height: 10),
            SizedBox(
              width: double.infinity,
              child: Wrap(
                alignment: WrapAlignment.spaceBetween,
                crossAxisAlignment: WrapCrossAlignment.center,
                runSpacing: 6,
                children: [
                  Text(
                    '${item.priceAmount.toStringAsFixed(2)} ${item.currency}',
                    style: TextStyle(color: c.brand, fontWeight: FontWeight.w700, fontSize: 16),
                  ),
                  Wrap(
                    spacing: 4,
                    crossAxisAlignment: WrapCrossAlignment.center,
                    children: [
                      TextButton(
                        onPressed: () => context.push('$examMarketPath/listings/${item.listingId}/compare'),
                        child: const Text('Müqayisə'),
                      ),
                      if (item.applicationStatus == 'confirmed')
                        OpenTicketButton(examId: item.examId)
                      else
                        FilledButton(
                          onPressed: busy
                              ? null
                              : () async {
                                  try {
                                    await ref.read(portalRepositoryProvider).createExamSaleApplication(item.listingId);
                                    ref.invalidate(marketplaceListingsProvider(item.courseId));
                                    if (context.mounted) {
                                      ScaffoldMessenger.of(
                                        context,
                                      ).showSnackBar(const SnackBar(content: Text('Müraciət göndərildi')));
                                    }
                                  } catch (e) {
                                    if (context.mounted) {
                                      ScaffoldMessenger.of(
                                        context,
                                      ).showSnackBar(SnackBar(content: Text(apiErrorMessage(e))));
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
          ],
        ),
      ),
    );
  }
}
