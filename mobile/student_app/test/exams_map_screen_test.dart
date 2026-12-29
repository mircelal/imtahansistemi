import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:latlong2/latlong.dart';
import 'package:student_app/core/models.dart';
import 'package:student_app/core/repositories.dart';
import 'package:student_app/features/auth/auth_controller.dart';
import 'package:student_app/features/exams/exams_map_screen.dart';
import 'package:student_app/features/shell/student_nav.dart';

class _FakeRepo extends PortalRepository {
  _FakeRepo(super.ref);

  @override
  Future<List<MarketplaceListing>> marketplaceListings(int courseId) async => [
        MarketplaceListing.fromJson({
          'listing_id': 1,
          'course_id': courseId,
          'exam_id': 2,
          'exam_title': 'Monitorinq',
          'price_amount': 10,
        }),
      ];
}

void main() {
  testWidgets('Map centers on student and opens course card', (tester) async {
    await tester.binding.setSurfaceSize(const Size(390, 800));
    addTearDown(() => tester.binding.setSurfaceSize(null));
    const me = LatLng(40.45, 49.75);

    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          portalRepositoryProvider.overrideWith(_FakeRepo.new),
          userLocationProvider.overrideWith(
            (ref) => Future.delayed(const Duration(milliseconds: 200), () => me),
          ),
          mapCoursesProvider.overrideWith((ref) async => [
                MarketplaceCourse(courseId: 1, courseName: 'Uzaq kurs', latitude: 40.68, longitude: 46.36),
                MarketplaceCourse.fromJson({
                  'course_id': 2,
                  'course_name': 'Yaxın kurs',
                  'latitude': 40.46,
                  'longitude': 49.76,
                }),
                MarketplaceCourse(courseId: 3, courseName: 'Yersiz kurs'),
              ]),
        ],
        child: MaterialApp.router(
          routerConfig: GoRouter(
            routes: [
              GoRoute(path: '/', builder: (_, __) => const ExamsMapScreen()),
              GoRoute(path: '$examMarketPath/courses/:id', builder: (_, s) => Text('kurs ${s.pathParameters['id']}')),
            ],
          ),
        ),
      ),
    );
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 300));
    await tester.pump(const Duration(milliseconds: 300));

    expect(find.textContaining('2 kurs'), findsOneWidget);
    expect(find.textContaining('1 kurs yalnız siyahıda'), findsOneWidget);

    final camera = tester.widget<FlutterMap>(find.byType(FlutterMap)).mapController!.camera;
    expect(camera.zoom, greaterThan(11));
    expect(camera.visibleBounds.contains(me), isTrue);

    await tester.tap(find.byIcon(Icons.school_rounded).last);
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 300));

    expect(find.text('Yaxın kurs'), findsOneWidget);
    expect(find.text('Sizdən ~1.4 km'), findsOneWidget);
    expect(find.text('Monitorinq · 10 AZN'), findsOneWidget);
    expect(find.text('Müraciət et'), findsOneWidget);
    expect(find.text('Yol göstər'), findsOneWidget);

    await tester.tap(find.text('Müraciət et'));
    await tester.pumpAndSettle();
    expect(find.text('kurs 2'), findsOneWidget);
  });
}
