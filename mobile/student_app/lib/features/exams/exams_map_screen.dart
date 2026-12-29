import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:latlong2/latlong.dart';
import 'package:student_app/core/az_geo.dart';
import 'package:student_app/core/models.dart';
import 'package:student_app/core/repositories.dart';
import 'package:student_app/design/theme.dart';
import 'package:student_app/features/auth/auth_controller.dart';
import 'package:student_app/features/shell/main_shell.dart';
import 'package:student_app/features/shell/student_nav.dart';
import 'package:url_launcher/url_launcher.dart';

final mapCoursesProvider = FutureProvider.autoDispose<List<MarketplaceCourse>>((ref) async {
  ref.watch(studyRevisionProvider);
  final settings = await ref.watch(publicSettingsProvider.future);
  if (!settings.courseExamB2cSalesEnabled) return const [];
  return ref.read(portalRepositoryProvider).marketplaceCourses();
});

final _mapListingsProvider =
    FutureProvider.autoDispose.family<List<MarketplaceListing>, int>((ref, courseId) {
  ref.watch(studyRevisionProvider);
  return ref.read(portalRepositoryProvider).marketplaceListings(courseId);
});

LatLng? _pointOf(MarketplaceCourse c) =>
    c.latitude == null || c.longitude == null ? null : LatLng(c.latitude!, c.longitude!);

double _meters(LatLng a, LatLng b) => const Distance().as(LengthUnit.Meter, a, b);

String _distanceLabel(double m) =>
    m < 1000 ? '${m.round()} m' : '${(m / 1000).toStringAsFixed(1)} km';

class ExamsMapScreen extends ConsumerStatefulWidget {
  const ExamsMapScreen({super.key});

  @override
  ConsumerState<ExamsMapScreen> createState() => _ExamsMapScreenState();
}

class _ExamsMapScreenState extends ConsumerState<ExamsMapScreen> {
  final _mapController = MapController();
  MarketplaceCourse? _selected;
  bool _locating = false;
  bool _mapReady = false;
  bool _centered = false;

  @override
  void dispose() {
    _mapController.dispose();
    super.dispose();
  }

  /// Şagirdi və ən yaxın kursu birlikdə göstərir.
  void _focusOn(LatLng me) {
    final courses = ref.read(mapCoursesProvider).asData?.value ?? const [];
    LatLng? nearest;
    var best = 30000.0;
    for (final course in courses) {
      final p = _pointOf(course);
      if (p == null) continue;
      final d = _meters(me, p);
      if (d < best) {
        best = d;
        nearest = p;
      }
    }
    if (nearest == null || best < 300) {
      _mapController.move(me, 14);
      return;
    }
    _mapController.fitCamera(
      CameraFit.coordinates(
        coordinates: [me, nearest],
        padding: const EdgeInsets.fromLTRB(70, 110, 70, 110),
        maxZoom: 15,
      ),
    );
  }

  Future<void> _autoCenter() async {
    if (_centered || !_mapReady) return;
    final loc = ref.read(userLocationProvider);
    if (loc.isLoading) return;
    _centered = true;
    final me = loc.asData?.value;
    if (me != null) {
      _focusOn(me);
      return;
    }
    try {
      final profile = await ref.read(profileProvider.future);
      final regionId = profile.preferredRegionId;
      if (regionId == null) return;
      final regions = await ref.read(regionsProvider.future);
      final region = regions.where((r) => r.id == regionId).firstOrNull;
      final areas = profile.preferredAreaId == null
          ? const <Area>[]
          : await ref.read(areasProvider(regionId).future);
      final area = areas.where((a) => a.id == profile.preferredAreaId).firstOrNull;
      final p = AzGeo.resolve(regionName: region?.name, areaName: area?.name);
      if (p != null && mounted && _mapReady) _mapController.move(p, 12);
    } catch (_) {
      // Profil yüklənməsə ümumi görünüş qalır.
    }
  }

  Future<void> _goToMe() async {
    setState(() => _locating = true);
    ref.invalidate(userLocationProvider);
    final pos = await ref.read(userLocationProvider.future);
    if (!mounted) return;
    setState(() => _locating = false);
    if (pos == null) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('GPS icazəsi və ya siqnal yoxdur. Parametrlərdən məkanı açın.')),
      );
      return;
    }
    if (_mapReady) _focusOn(pos);
  }

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    final courses = ref.watch(mapCoursesProvider);
    final me = ref.watch(userLocationProvider).asData?.value;
    ref.listen(userLocationProvider, (_, __) => _autoCenter());
    return Scaffold(
      appBar: studentAppBar(context, 'Xəritə'),
      body: courses.when(
        skipLoadingOnRefresh: false,
        loading: () {
          _mapReady = false;
          _centered = false;
          return const Center(child: CircularProgressIndicator());
        },
        error: (e, _) {
          _mapReady = false;
          _centered = false;
          return Center(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                const Text('Xəritə yüklənmədi'),
                TextButton(
                  onPressed: () => ref.invalidate(mapCoursesProvider),
                  child: const Text('Yenidən yoxla'),
                ),
              ],
            ),
          );
        },
        data: (all) {
          final pinned = all.where((x) => _pointOf(x) != null).toList();
          final unpinned = all.length - pinned.length;
          final points = pinned.map((x) => _pointOf(x)!).toList();
          final markers = <Marker>[
            if (me != null)
              Marker(
                point: me,
                width: 36,
                height: 36,
                child: Container(
                  decoration: BoxDecoration(
                    color: c.info,
                    shape: BoxShape.circle,
                    border: Border.all(color: c.card, width: 3),
                  ),
                  child: Icon(Icons.person, color: c.onBrand, size: 18),
                ),
              ),
            ...pinned.map((course) {
              final selected = _selected?.courseId == course.courseId;
              return Marker(
                point: _pointOf(course)!,
                width: selected ? 56 : 44,
                height: selected ? 56 : 44,
                child: GestureDetector(
                  onTap: () => setState(() => _selected = course),
                  child: AnimatedContainer(
                    duration: const Duration(milliseconds: 220),
                    decoration: BoxDecoration(
                      color: selected ? c.brand : c.mapPin,
                      shape: BoxShape.circle,
                      border: Border.all(color: c.card, width: 2.5),
                      boxShadow: [
                        BoxShadow(
                          color: c.ink.withValues(alpha: 0.2),
                          blurRadius: 8,
                          offset: const Offset(0, 3),
                        ),
                      ],
                    ),
                    child: Icon(Icons.school_rounded, color: c.onBrand, size: selected ? 24 : 18),
                  ),
                ),
              );
            }),
          ];

          final headline = pinned.isEmpty
              ? 'Xəritədə hələ kurs yoxdur'
              : '${pinned.length} kurs · işarəyə toxunun';

          return Stack(
            children: [
              FlutterMap(
                mapController: _mapController,
                options: MapOptions(
                  initialCenter: me ?? (points.isNotEmpty ? points.first : AzGeo.mapCenter),
                  initialZoom: me != null || points.isNotEmpty ? 13 : 7.2,
                  initialCameraFit: me == null && points.length > 1
                      ? CameraFit.coordinates(
                          coordinates: points,
                          padding: const EdgeInsets.all(80),
                          maxZoom: 14,
                        )
                      : null,
                  minZoom: 5.5,
                  maxZoom: 18,
                  onMapReady: () {
                    _mapReady = true;
                    _autoCenter();
                  },
                  onTap: (_, __) => setState(() => _selected = null),
                ),
                children: [
                  TileLayer(
                    urlTemplate: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
                    userAgentPackageName: 'az.imtahansistemi.student_app',
                  ),
                  MarkerLayer(markers: markers),
                ],
              ),
              Positioned(
                top: 12,
                left: 12,
                right: 12,
                child: Material(
                  color: c.card.withValues(alpha: 0.95),
                  elevation: 2,
                  borderRadius: BorderRadius.circular(16),
                  child: Padding(
                    padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
                    child: Row(
                      children: [
                        Icon(Icons.map_outlined, color: c.brand),
                        const SizedBox(width: 10),
                        Expanded(
                          child: Text(
                            unpinned > 0 ? '$headline · $unpinned kurs yalnız siyahıda' : headline,
                            style: TextStyle(fontWeight: FontWeight.w600, color: c.ink),
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
              Positioned(
                left: 12,
                right: 12,
                bottom: 16,
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.end,
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    FloatingActionButton.small(
                      heroTag: 'gps',
                      backgroundColor: c.card,
                      foregroundColor: c.brand,
                      onPressed: _locating ? null : _goToMe,
                      child: _locating
                          ? const SizedBox(
                              width: 18,
                              height: 18,
                              child: CircularProgressIndicator(strokeWidth: 2),
                            )
                          : const Icon(Icons.my_location),
                    ),
                    const SizedBox(height: 8),
                    FloatingActionButton.small(
                      heroTag: 'list',
                      backgroundColor: c.brand,
                      foregroundColor: c.onBrand,
                      onPressed: () => context.go(examMarketPath),
                      child: const Icon(Icons.view_list_rounded),
                    ),
                    if (_selected != null) ...[
                      const SizedBox(height: 10),
                      _CourseMapCard(
                        course: _selected!,
                        meters: me == null ? null : _meters(me, _pointOf(_selected!)!),
                        onClose: () => setState(() => _selected = null),
                      ),
                    ],
                  ],
                ),
              ),
            ],
          );
        },
      ),
    );
  }
}

class _CourseMapCard extends ConsumerWidget {
  const _CourseMapCard({required this.course, required this.meters, required this.onClose});

  final MarketplaceCourse course;
  final double? meters;
  final VoidCallback onClose;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final c = AppPalette.of(context);
    final listings = ref.watch(_mapListingsProvider(course.courseId));
    final place = [course.address, course.placeLabel]
        .whereType<String>()
        .where((e) => e.trim().isNotEmpty)
        .join(' · ');
    final items = listings.asData?.value;

    String info;
    if (listings.isLoading) {
      info = 'Qiymət yüklənir…';
    } else if (items == null) {
      info = 'İmtahanlara kurs səhifəsində baxın';
    } else if (items.isEmpty) {
      info = 'Sinfinizə uyğun imtahan yoxdur';
    } else {
      final cheapest = items.reduce((a, b) => a.priceAmount <= b.priceAmount ? a : b);
      final price = cheapest.priceAmount.toStringAsFixed(0);
      info = items.length == 1
          ? '${cheapest.examTitle} · $price ${cheapest.currency}'
          : '${items.length} imtahan · $price ${cheapest.currency}-dən';
    }

    return Material(
      color: c.card,
      elevation: 8,
      shadowColor: c.ink.withValues(alpha: 0.15),
      borderRadius: BorderRadius.circular(22),
      child: Padding(
        padding: const EdgeInsets.fromLTRB(16, 8, 12, 14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisSize: MainAxisSize.min,
          children: [
            Row(
              children: [
                Expanded(
                  child: Text(
                    course.courseName,
                    style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w800),
                  ),
                ),
                IconButton(onPressed: onClose, icon: Icon(Icons.close, size: 20, color: c.ink)),
              ],
            ),
            if (place.isNotEmpty) Text(place, style: TextStyle(color: c.muted, fontSize: 13)),
            if (meters != null)
              Text(
                'Sizdən ~${_distanceLabel(meters!)}',
                style: TextStyle(color: c.info, fontWeight: FontWeight.w600, fontSize: 13),
              ),
            const SizedBox(height: 6),
            Text(info, style: TextStyle(fontWeight: FontWeight.w700, color: c.ink)),
            const SizedBox(height: 12),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                FilledButton(
                  onPressed: () => context.go('$examMarketPath/courses/${course.courseId}'),
                  child: const Text('Müraciət et'),
                ),
                OutlinedButton.icon(
                  onPressed: () => launchUrl(
                    Uri.parse(
                      'https://www.google.com/maps/dir/?api=1&destination=${course.latitude},${course.longitude}',
                    ),
                    mode: LaunchMode.externalApplication,
                  ),
                  icon: const Icon(Icons.directions_outlined, size: 18),
                  label: const Text('Yol göstər'),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}
