import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:latlong2/latlong.dart';
import 'package:student_app/core/models.dart';
import 'package:student_app/core/repositories.dart';
import 'package:student_app/design/theme.dart';
import 'package:student_app/features/auth/auth_controller.dart';
import 'package:student_app/features/exam_market/exam_market_course_screen.dart';
import 'package:student_app/features/exams/exams_screen.dart';
import 'package:student_app/features/shell/student_nav.dart';
import 'package:student_app/features/tickets/admit_ticket_screen.dart';

final _far = MarketplaceCourse(courseId: 1, courseName: 'A uzaq', latitude: 40.68, longitude: 46.36, examIds: [10], activeListingCount: 1);
final _near = MarketplaceCourse.fromJson({
  'course_id': 2,
  'course_name': 'Yaxın kurs',
  'address': 'Heydər Əliyev 5',
  'phone': '+994 50 000 00 00',
  'description': 'Kurs haqqında',
  'latitude': 40.46,
  'longitude': 49.76,
  'exam_ids': [10],
  'active_listing_count': 1,
});

String? _status;

class _FakeRepo extends PortalRepository {
  _FakeRepo(super.ref);

  @override
  Future<List<MarketplaceCourse>> marketplaceCourses({String? q, int? regionId, int? areaId}) async => [_far, _near];

  @override
  Future<MarketplaceCourse> marketplaceCourse(int courseId) async => _near;

  @override
  Future<List<MarketplaceListing>> marketplaceListings(int courseId) async => [
        MarketplaceListing.fromJson({'listing_id': 1, 'course_id': courseId, 'exam_id': 10, 'exam_title': 'Monitorinq', 'price_amount': 10, 'application_status': _status}),
      ];
}

void main() {
  tearDown(() => _status = null);

  testWidgets('Confirmed application opens the freshly issued ticket', (tester) async {
    await tester.binding.setSurfaceSize(const Size(390, 900));
    addTearDown(() => tester.binding.setSurfaceSize(null));
    _status = 'confirmed';
    var loads = 0;
    await tester.pumpWidget(ProviderScope(
      overrides: [
        portalRepositoryProvider.overrideWith(_FakeRepo.new),
        userLocationProvider.overrideWith((ref) async => null),
        profileProvider.overrideWith((ref) async => StudentProfile.fromJson({
              'account': <String, dynamic>{'full_name': 'Aysel'},
              'registrations': [
                if (loads++ > 0)
                  <String, dynamic>{
                    'order_id': 7, 'ticket_title': 'B', 'status': 'confirmed', 'exam_id': 10,
                    'course_name': 'Yaxın kurs', 'admit_qr_payload': 'IMT|7',
                    'room_name': '3', 'seat_number': 12,
                  },
              ],
            })),
      ],
      child: MaterialApp.router(
        theme: AppTheme.light,
        routerConfig: GoRouter(routes: [
          GoRoute(path: '/', builder: (_, _) => const ExamMarketCourseScreen(courseId: 2)),
          GoRoute(path: '/tickets/:id', builder: (_, s) => AdmitTicketScreen(orderId: int.parse(s.pathParameters['id']!))),
        ]),
      ),
    ));
    await tester.pumpAndSettle();
    // Köhnə (boş) siyahı yaddaşda olsun.
    await ProviderScope.containerOf(tester.element(find.byType(ExamMarketCourseScreen))).read(profileProvider.future);

    await tester.tap(find.text('Biletə bax'));
    await tester.pumpAndSettle();
    expect(find.text('Giriş bileti'), findsOneWidget);
    expect(find.text('Aysel'), findsOneWidget);
    expect(find.text('Yaxın kurs'), findsOneWidget);
    expect(find.text('12'), findsOneWidget);
    expect(find.text('PDF endir'), findsOneWidget);
    expect(find.text('JPG endir'), findsOneWidget);
  });

  for (final gps in [true, false]) {
    testWidgets('Exams filter follows location on entry and reset (gps: $gps)', (tester) async {
      final container = ProviderContainer(overrides: [
        portalRepositoryProvider.overrideWith(_FakeRepo.new),
        publicSettingsProvider.overrideWith((ref) async =>
            PublicSettings(systemName: 'B', hasLogo: false, aboutText: '', courseExamB2cSalesEnabled: true)),
        profileProvider.overrideWith((ref) async => StudentProfile.fromJson({
              'account': <String, dynamic>{'email': 'a@b.c', 'preferred_region_id': 1, 'preferred_area_id': 9},
            })),
        userLocationProvider.overrideWith((ref) async => gps ? const LatLng(40.45, 49.75) : null),
        regionsProvider.overrideWith((ref) async => [
              Region(id: 1, name: 'Bakı', slug: 'baki', latitude: 40.4093, longitude: 49.8671),
              Region(id: 2, name: 'Abşeron-Xızı', slug: 'absheron-xizi', latitude: 40.5897, longitude: 49.6686),
            ]),
        areasProvider.overrideWith((ref, id) async => id == 1
            ? [Area(id: 9, regionId: 1, name: 'Nəsimi', slug: 'nasimi')]
            : [Area(id: 11, regionId: 2, name: 'Xırdalan', slug: 'xirdalan')]),
        examsProvider.overrideWith((ref) async => <CatalogExam>[]),
      ]);
      addTearDown(container.dispose);
      final router = GoRouter(initialLocation: '/exams', routes: [
        StatefulShellRoute.indexedStack(
          builder: (_, _, shell) => shell,
          branches: [
            StatefulShellBranch(routes: [GoRoute(path: '/home', builder: (_, _) => const Text('home'))]),
            StatefulShellBranch(routes: [
              GoRoute(path: '/exams', builder: (_, _) => const ExamsScreen(), routes: [
                GoRoute(path: 'x', builder: (_, _) => const Text('child')),
              ]),
            ]),
          ],
        ),
      ]);
      await tester.pumpWidget(UncontrolledProviderScope(
        container: container,
        child: MaterialApp.router(theme: AppTheme.light, routerConfig: router),
      ));
      await tester.pumpAndSettle();
      (int?, int?) now() => (container.read(filterRegionProvider), container.read(filterAreaProvider));
      void clear() {
        container.read(filterRegionProvider.notifier).state = null;
        container.read(filterAreaProvider.notifier).state = null;
      }

      final want = gps ? (2, 11) : (1, 9);
      expect(now(), want);

      clear();
      await tester.tap(find.text('Sıfırla'));
      await tester.pumpAndSettle();
      expect(now(), want);

      clear();
      router.push('/exams/x');
      await tester.pumpAndSettle();
      router.pop();
      await tester.pumpAndSettle();
      expect(now(), (null, null));

      router.go('/home');
      await tester.pumpAndSettle();
      router.go('/exams');
      await tester.pumpAndSettle();
      expect(now(), want);
    });
  }

  testWidgets('Exams tab shows nearest course first and opens its profile', (tester) async {
    await tester.binding.setSurfaceSize(const Size(390, 900));
    addTearDown(() => tester.binding.setSurfaceSize(null));

    await tester.pumpWidget(ProviderScope(
      overrides: [
        portalRepositoryProvider.overrideWith(_FakeRepo.new),
        publicSettingsProvider.overrideWith((ref) async =>
            PublicSettings(systemName: 'B', hasLogo: false, aboutText: '', courseExamB2cSalesEnabled: true)),
        profileProvider.overrideWith((ref) async => StudentProfile.fromJson({'account': <String, dynamic>{'email': 'a@b.c'}})),
        userLocationProvider.overrideWith((ref) async => const LatLng(40.45, 49.75)),
        regionsProvider.overrideWith((ref) async => <Region>[]),
        examsProvider.overrideWith((ref) async => [
              CatalogExam(id: 10, title: 'Monitorinq'),
              CatalogExam(id: 11, title: 'Sərbəst imtahan'),
            ]),
      ],
      child: MaterialApp.router(
        theme: AppTheme.light,
        routerConfig: GoRouter(routes: [
          GoRoute(path: '/', builder: (_, _) => const ExamsScreen()),
          GoRoute(
            path: '$examMarketPath/courses/:id',
            builder: (_, s) => ExamMarketCourseScreen(courseId: int.parse(s.pathParameters['id']!)),
          ),
        ]),
      ),
    ));
    await tester.pumpAndSettle();

    expect(tester.getTopLeft(find.text('Yaxın kurs')).dy, lessThan(tester.getTopLeft(find.text('A uzaq')).dy));
    expect(find.text('Monitorinq'), findsNothing);
    expect(find.text('Digər imtahanlar'), findsOneWidget);
    expect(find.text('Sərbəst imtahan'), findsOneWidget);

    await tester.tap(find.text('Yaxın kurs'));
    await tester.pumpAndSettle();

    for (final t in ['Kurs haqqında', 'Heydər Əliyev 5', 'Zəng et', 'Yol göstər', 'Monitorinq', 'Müraciət et']) {
      expect(find.text(t), findsOneWidget);
    }
  });
}
