import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:latlong2/latlong.dart';
import 'package:student_app/core/models.dart';
import 'package:student_app/core/repositories.dart';
import 'package:student_app/design/theme.dart';
import 'package:student_app/features/auth/auth_controller.dart';
import 'package:student_app/features/shell/student_nav.dart';

/// Şagirdə uyğun imtahanı olan bütün kurslar.
final studentCoursesProvider = FutureProvider.autoDispose<List<MarketplaceCourse>>((ref) async {
  ref.watch(studyRevisionProvider);
  ref.watch(profileProvider.select((p) => p.asData?.value.email));
  final settings = await ref.watch(publicSettingsProvider.future);
  if (!settings.courseExamB2cSalesEnabled) return const [];
  final all = await ref.read(portalRepositoryProvider).marketplaceCourses();
  return all.where((c) => c.examIds.isNotEmpty).toList();
});

final _courseLogoProvider = FutureProvider.family<Uint8List, int>((ref, id) async {
  return Uint8List.fromList(await ref.read(portalRepositoryProvider).marketplaceCourseLogo(id));
});

LatLng? coursePoint(MarketplaceCourse c) =>
    c.latitude == null || c.longitude == null ? null : LatLng(c.latitude!, c.longitude!);

double? courseMeters(MarketplaceCourse c, LatLng? me) {
  final p = coursePoint(c);
  return me == null || p == null ? null : const Distance().as(LengthUnit.Meter, me, p);
}

String distanceLabel(double m) => m < 1000 ? '${m.round()} m' : '${(m / 1000).toStringAsFixed(1)} km';

String courseAddress(MarketplaceCourse c) =>
    [c.address, c.placeLabel].whereType<String>().map((e) => e.trim()).where((e) => e.isNotEmpty).join(' · ');

/// Ən yaxın kurs öndə; GPS olmayanda profil ərazisi və bölgəsi öndə.
List<MarketplaceCourse> sortCourses(List<MarketplaceCourse> courses, LatLng? me, StudentProfile? profile) {
  int rank(MarketplaceCourse c) {
    if (profile?.preferredAreaId != null && c.areaId == profile!.preferredAreaId) return 0;
    if (profile?.preferredRegionId != null && c.regionId == profile!.preferredRegionId) return 1;
    return 2;
  }

  return [...courses]..sort((a, b) {
    final d = (courseMeters(a, me) ?? double.infinity).compareTo(courseMeters(b, me) ?? double.infinity);
    if (d != 0) return d;
    final r = rank(a).compareTo(rank(b));
    return r != 0 ? r : a.courseName.compareTo(b.courseName);
  });
}

class CourseLogo extends ConsumerWidget {
  const CourseLogo({super.key, required this.course, this.size = 56});
  final MarketplaceCourse course;
  final double size;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final c = AppPalette.of(context);
    final bytes = course.hasLogo ? ref.watch(_courseLogoProvider(course.courseId)).asData?.value : null;
    final name = course.courseName.trim();
    final fallback = Container(
      color: c.brandSoft,
      alignment: Alignment.center,
      child: Text(
        name.isEmpty ? '?' : name.characters.first.toUpperCase(),
        style: TextStyle(color: c.brand, fontWeight: FontWeight.w800, fontSize: size * 0.4),
      ),
    );
    return ClipRRect(
      borderRadius: BorderRadius.circular(size * 0.25),
      child: SizedBox(
        width: size,
        height: size,
        child: bytes == null || bytes.isEmpty
            ? fallback
            : Image.memory(bytes, fit: BoxFit.cover, gaplessPlayback: true, errorBuilder: (_, _, _) => fallback),
      ),
    );
  }
}

class CourseCard extends StatelessWidget {
  const CourseCard({super.key, required this.course, this.meters});
  final MarketplaceCourse course;
  final double? meters;

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    final address = courseAddress(course);
    return Material(
      color: c.card,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(20),
        side: BorderSide(color: c.line),
      ),
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: () => context.push('$examMarketPath/courses/${course.courseId}'),
        child: Padding(
          padding: const EdgeInsets.all(14),
          child: Row(
            children: [
              CourseLogo(course: course),
              const SizedBox(width: 14),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      course.courseName,
                      style: Theme.of(
                        context,
                      ).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w800, color: c.ink),
                    ),
                    if (address.isNotEmpty) ...[
                      const SizedBox(height: 3),
                      Text(
                        address,
                        maxLines: 2,
                        overflow: TextOverflow.ellipsis,
                        style: TextStyle(color: c.muted, fontSize: 13),
                      ),
                    ],
                    const SizedBox(height: 6),
                    Wrap(
                      spacing: 10,
                      children: [
                        Text(
                          '${course.activeListingCount} imtahan',
                          style: TextStyle(color: c.brand, fontWeight: FontWeight.w700, fontSize: 13),
                        ),
                        if (meters != null)
                          Text(
                            '≈ ${distanceLabel(meters!)}',
                            style: TextStyle(color: c.info, fontWeight: FontWeight.w600, fontSize: 13),
                          ),
                      ],
                    ),
                  ],
                ),
              ),
              Icon(Icons.chevron_right_rounded, color: c.muted),
            ],
          ),
        ),
      ),
    );
  }
}
