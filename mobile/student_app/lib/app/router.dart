import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:student_app/core/models.dart';
import 'package:student_app/features/auth/auth_controller.dart';
import 'package:student_app/features/auth/login_screen.dart';
import 'package:student_app/features/auth/onboarding_screen.dart';
import 'package:student_app/features/auth/register_screen.dart';
import 'package:student_app/features/auth/splash_screen.dart';
import 'package:student_app/features/checkout/payment_return_screen.dart';
import 'package:student_app/features/exam_market/exam_market_applications_screen.dart';
import 'package:student_app/features/exam_market/exam_market_compare_screen.dart';
import 'package:student_app/features/exam_market/exam_market_course_screen.dart';
import 'package:student_app/features/exam_market/exam_market_screen.dart';
import 'package:student_app/features/exams/exam_detail_screen.dart';
import 'package:student_app/features/exams/exams_map_screen.dart';
import 'package:student_app/features/exams/exams_screen.dart';
import 'package:student_app/features/exams/online_exam_lobby_screen.dart';
import 'package:student_app/features/exams/online_exam_player_screen.dart';
import 'package:student_app/features/online/online_sessions_screen.dart';
import 'package:student_app/features/self_check/self_check_screen.dart';
import 'package:student_app/features/home/feed_detail_screen.dart';
import 'package:student_app/features/home/home_screen.dart';
import 'package:student_app/features/notifications/notifications_screen.dart';
import 'package:student_app/features/operator/operator_screens.dart';
import 'package:student_app/features/profile/profile_screen.dart';
import 'package:student_app/features/results/result_detail_screen.dart';
import 'package:student_app/features/certificates/certificates_screen.dart';
import 'package:student_app/features/results/results_screen.dart';
import 'package:student_app/features/shell/about_screen.dart';
import 'package:student_app/features/shell/main_shell.dart';
import 'package:student_app/features/tickets/admit_ticket_screen.dart';
import 'package:student_app/features/tickets/ticket_buy_screen.dart';
import 'package:student_app/features/tickets/tickets_screen.dart';

final _rootKey = GlobalKey<NavigatorState>();

bool _isStaff(String? role) =>
    role == 'operator' || role == 'admin' || role == 'manager';

/// Profile / About — nested under every tab so the bottom bar never disappears.
List<RouteBase> _tabOverlayRoutes() => [
      GoRoute(path: 'profile', builder: (context, state) => const ProfileScreen()),
      GoRoute(path: 'about', builder: (context, state) => const AboutScreen()),
      GoRoute(path: 'certificates', builder: (context, state) => const CertificatesScreen()),
      GoRoute(
        path: 'notifications',
        builder: (context, state) => const NotificationsScreen(),
      ),
    ];

/// Single GoRouter instance — do NOT recreate on auth changes (that reset nav to welcome).
final routerProvider = Provider<GoRouter>((ref) {
  final refresh = _AuthRefresh(ref);

  return GoRouter(
    navigatorKey: _rootKey,
    initialLocation: '/splash',
    refreshListenable: refresh,
    redirect: (context, state) {
      final auth = ref.read(authStateProvider);
      final loc = state.matchedLocation;
      final isSplash = loc == '/splash';
      final isPublic = loc == '/login' || loc == '/register' || loc == '/onboarding';
      final isPaymentReturn = loc == '/payments/return';
      final isOperator = loc.startsWith('/operator');

      if (auth.isLoading) {
        return isSplash ? null : (isPublic ? null : '/splash');
      }

      final user = auth.asData?.value;
      final signedIn = user != null;
      final staff = _isStaff(user?.role);

      if (isSplash) {
        if (!signedIn) return '/onboarding';
        return staff ? '/operator' : '/home';
      }

      final isOnlinePlay = loc.startsWith('/online-exam/');
      if (!signedIn && !isPublic && !isPaymentReturn && !isOnlinePlay) {
        return '/onboarding';
      }
      if (!signedIn && isOnlinePlay) {
        return '/onboarding';
      }

      if (signedIn && isPublic) {
        return staff ? '/operator' : '/home';
      }

      // Legacy top-level routes → keep bottom nav (home branch).
      if (signedIn && !staff) {
        if (loc == '/profile') return '/home/profile';
        if (loc == '/about') return '/home/about';
        final feed = RegExp(r'^/feed/(\d+)$').firstMatch(loc);
        if (feed != null) return '/home/feed/${feed.group(1)}';
      }

      if (signedIn && staff && !isOperator && !isPublic && !isOnlinePlay) {
        final isOverlay = loc.endsWith('/profile') || loc.endsWith('/about');
        if (!isOverlay &&
            (loc.startsWith('/home') ||
                loc.startsWith('/exams') ||
                loc.startsWith('/map') ||
                loc.startsWith('/tickets') ||
                loc.startsWith('/results'))) {
          return '/operator';
        }
      }

      if (signedIn && !staff && isOperator) {
        return '/home';
      }

      return null;
    },
    routes: [
      GoRoute(path: '/splash', builder: (context, state) => const SplashScreen()),
      GoRoute(path: '/onboarding', builder: (context, state) => const OnboardingScreen()),
      GoRoute(path: '/login', builder: (context, state) => const LoginScreen()),
      GoRoute(path: '/register', builder: (context, state) => const RegisterScreen()),
      GoRoute(
        path: '/payments/return',
        builder: (context, state) => PaymentReturnScreen(
          intentId: state.uri.queryParameters['intent'],
          paid: state.uri.queryParameters['paid'] == '1',
          examId: int.tryParse(state.uri.queryParameters['exam'] ?? ''),
        ),
      ),
      // Fullscreen online exam player — bottom nav gizlidir
      GoRoute(
        path: '/online-exam/:examId/play/:attemptId',
        builder: (context, state) => OnlineExamPlayerScreen(
          examId: int.parse(state.pathParameters['examId']!),
          attemptId: int.parse(state.pathParameters['attemptId']!),
        ),
      ),
      ShellRoute(
        builder: (context, state, child) => OperatorShell(child: child),
        routes: [
          GoRoute(path: '/operator', builder: (context, state) => const OperatorScanScreen()),
          GoRoute(path: '/operator/manual', builder: (context, state) => const OperatorManualScreen()),
        ],
      ),
      StatefulShellRoute.indexedStack(
        builder: (context, state, navigationShell) => MainShell(shell: navigationShell),
        branches: [
          StatefulShellBranch(routes: [
            GoRoute(
              path: '/home',
              builder: (context, state) => const HomeScreen(),
              routes: [
                ..._tabOverlayRoutes(),
                GoRoute(
                  path: 'feed/:id',
                  builder: (context, state) =>
                      FeedDetailScreen(postId: int.parse(state.pathParameters['id']!)),
                ),
              ],
            ),
          ]),
          StatefulShellBranch(routes: [
            GoRoute(
              path: '/exams',
              builder: (context, state) => const ExamsScreen(),
              routes: [
                ..._tabOverlayRoutes(),
                GoRoute(
                  path: 'exam-market',
                  builder: (context, state) => const ExamMarketScreen(),
                  routes: [
                    GoRoute(
                      path: 'applications',
                      builder: (context, state) => const ExamMarketApplicationsScreen(),
                    ),
                    GoRoute(
                      path: 'courses/:courseId',
                      builder: (context, state) => ExamMarketCourseScreen(
                        courseId: int.parse(state.pathParameters['courseId']!),
                      ),
                    ),
                    GoRoute(
                      path: 'listings/:listingId/compare',
                      builder: (context, state) => ExamMarketCompareScreen(
                        listingId: int.parse(state.pathParameters['listingId']!),
                      ),
                    ),
                  ],
                ),
                GoRoute(
                  path: ':id',
                  builder: (context, state) =>
                      ExamDetailScreen(examId: int.parse(state.pathParameters['id']!)),
                  routes: [
                    GoRoute(
                      path: 'online',
                      builder: (context, state) =>
                          OnlineExamLobbyScreen(examId: int.parse(state.pathParameters['id']!)),
                    ),
                    GoRoute(
                      path: 'buy/:ticketId',
                      builder: (context, state) => TicketBuyScreen(
                        examId: int.parse(state.pathParameters['id']!),
                        ticketId: int.parse(state.pathParameters['ticketId']!),
                        ticket: state.extra is CatalogTicket ? state.extra as CatalogTicket : null,
                      ),
                    ),
                  ],
                ),
              ],
            ),
          ]),
          StatefulShellBranch(routes: [
            GoRoute(
              path: '/online',
              builder: (context, state) => const OnlineSessionsScreen(),
              routes: [
                ..._tabOverlayRoutes(),
                GoRoute(
                  path: ':id',
                  builder: (context, state) =>
                      OnlineExamLobbyScreen(examId: int.parse(state.pathParameters['id']!)),
                ),
              ],
            ),
          ]),
          StatefulShellBranch(routes: [
            GoRoute(
              path: '/check',
              builder: (context, state) => const SelfCheckScreen(),
              routes: [
                ..._tabOverlayRoutes(),
                GoRoute(
                  path: ':examId',
                  builder: (context, state) =>
                      SelfCheckExamScreen(examId: int.parse(state.pathParameters['examId']!)),
                ),
              ],
            ),
          ]),
          StatefulShellBranch(routes: [
            GoRoute(
              path: '/map',
              builder: (context, state) => const ExamsMapScreen(),
              routes: _tabOverlayRoutes(),
            ),
          ]),
          StatefulShellBranch(routes: [
            GoRoute(
              path: '/tickets',
              builder: (context, state) => const TicketsScreen(),
              routes: [
                ..._tabOverlayRoutes(),
                GoRoute(
                  path: ':orderId',
                  builder: (context, state) =>
                      AdmitTicketScreen(orderId: int.parse(state.pathParameters['orderId']!)),
                ),
              ],
            ),
          ]),
          StatefulShellBranch(routes: [
            GoRoute(
              path: '/results',
              builder: (context, state) => const ResultsScreen(),
              routes: [
                ..._tabOverlayRoutes(),
                GoRoute(
                  path: ':examId',
                  builder: (context, state) =>
                      ResultDetailScreen(examId: int.parse(state.pathParameters['examId']!)),
                ),
              ],
            ),
          ]),
        ],
      ),
    ],
  );
});

class _AuthRefresh extends ChangeNotifier {
  _AuthRefresh(this.ref) {
    ref.listen<AsyncValue<UserMe?>>(authStateProvider, (_, __) {
      notifyListeners();
    });
  }

  final Ref ref;
}
