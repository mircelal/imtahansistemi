import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:intl/intl.dart';
import 'package:student_app/core/api_errors.dart';
import 'package:student_app/core/models.dart';
import 'package:student_app/core/repositories.dart';
import 'package:student_app/design/theme.dart';
import 'package:student_app/features/home/feed_format.dart';
import 'package:student_app/features/shell/student_nav.dart';

final notificationsProvider = FutureProvider.autoDispose<List<AppNotification>>((ref) {
  return ref.read(portalRepositoryProvider).notifications();
});

final unreadNotificationsProvider = FutureProvider.autoDispose<int>((ref) {
  return ref.read(portalRepositoryProvider).unreadNotificationCount();
});

class NotificationsScreen extends ConsumerWidget {
  const NotificationsScreen({super.key});

  String _routeFor(AppNotification n) {
    final route = n.data['route']?.toString();
    if (route != null && route.startsWith('/')) return route;
    switch (n.kind) {
      case 'result':
        final examId = n.data['exam_id']?.toString();
        return examId != null ? '/results/$examId' : '/results';
      case 'exam':
        final examId = n.data['exam_id']?.toString();
        return examId != null ? '/exams/$examId/online' : '/exams';
      case 'news':
      case 'promo':
        final postId = n.data['post_id']?.toString();
        return postId != null ? '/home/feed/$postId' : '/home';
      case 'ticket':
        return '/tickets';
      default:
        return '/home';
    }
  }

  IconData _iconFor(String kind) {
    return switch (kind) {
      'result' => Icons.insights_rounded,
      'exam' => Icons.quiz_rounded,
      'news' => Icons.newspaper_rounded,
      'promo' => Icons.local_offer_rounded,
      'ticket' => Icons.confirmation_number_rounded,
      'broadcast' => Icons.campaign_rounded,
      _ => Icons.notifications_rounded,
    };
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final c = AppPalette.of(context);
    final async = ref.watch(notificationsProvider);
    final shortFmt = DateFormat('d MMM', 'az');

    return Scaffold(
      backgroundColor: c.surface,
      appBar: studentDetailAppBar(
        context,
        'Bildirişlər',
        actions: [
          TextButton(
            onPressed: () async {
              try {
                await ref.read(portalRepositoryProvider).markAllNotificationsRead();
                ref.invalidate(notificationsProvider);
                ref.invalidate(unreadNotificationsProvider);
              } catch (e) {
                if (context.mounted) {
                  ScaffoldMessenger.of(context).showSnackBar(
                    SnackBar(content: Text(apiErrorMessage(e))),
                  );
                }
              }
            },
            child: const Text('Hamısını oxu'),
          ),
        ],
      ),
      body: async.when(
        loading: () => const Center(child: CircularProgressIndicator()),
        error: (e, _) => Center(
          child: Text(apiErrorMessage(e), style: TextStyle(color: c.muted)),
        ),
        data: (items) {
          if (items.isEmpty) {
            return Center(
              child: Padding(
                padding: const EdgeInsets.all(32),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Icon(Icons.notifications_none_rounded, size: 40, color: c.brand.withValues(alpha: 0.7)),
                    const SizedBox(height: 12),
                    Text(
                      'Bildiriş yoxdur',
                      style: TextStyle(fontWeight: FontWeight.w800, fontSize: 17, color: c.ink),
                    ),
                    const SizedBox(height: 6),
                    Text(
                      'Nəticə, xəbər və elanlar burada görünəcək.',
                      textAlign: TextAlign.center,
                      style: TextStyle(color: c.muted, height: 1.4),
                    ),
                  ],
                ),
              ),
            );
          }
          return RefreshIndicator(
            onRefresh: () async {
              ref.invalidate(notificationsProvider);
              ref.invalidate(unreadNotificationsProvider);
              await ref.read(notificationsProvider.future);
            },
            child: ListView.separated(
              padding: const EdgeInsets.fromLTRB(16, 12, 16, 32),
              itemCount: items.length,
              separatorBuilder: (_, __) => const SizedBox(height: 8),
              itemBuilder: (context, i) {
                final n = items[i];
                final rel = feedRelativeTime(n.createdAt);
                final time = rel.isNotEmpty ? rel : shortFmt.format(n.createdAt.toLocal());
                return Material(
                  color: n.isRead ? c.card : c.brandSoft.withValues(alpha: 0.35),
                  borderRadius: BorderRadius.circular(16),
                  child: InkWell(
                    borderRadius: BorderRadius.circular(16),
                    onTap: () async {
                      try {
                        if (!n.isRead) {
                          await ref.read(portalRepositoryProvider).markNotificationRead(n.id);
                          ref.invalidate(notificationsProvider);
                          ref.invalidate(unreadNotificationsProvider);
                        }
                      } catch (_) {}
                      if (context.mounted) context.go(_routeFor(n));
                    },
                    child: Container(
                      padding: const EdgeInsets.all(14),
                      decoration: BoxDecoration(
                        borderRadius: BorderRadius.circular(16),
                        border: Border.all(color: c.line),
                      ),
                      child: Row(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          CircleAvatar(
                            radius: 20,
                            backgroundColor: c.brandSoft,
                            child: Icon(_iconFor(n.kind), color: c.brand, size: 20),
                          ),
                          const SizedBox(width: 12),
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Row(
                                  children: [
                                    Expanded(
                                      child: Text(
                                        n.title,
                                        style: TextStyle(
                                          fontWeight: FontWeight.w800,
                                          fontSize: 15,
                                          color: c.ink,
                                          letterSpacing: -0.2,
                                        ),
                                      ),
                                    ),
                                    if (!n.isRead)
                                      Container(
                                        width: 8,
                                        height: 8,
                                        decoration: BoxDecoration(
                                          color: c.brand,
                                          shape: BoxShape.circle,
                                        ),
                                      ),
                                  ],
                                ),
                                if (n.body.isNotEmpty) ...[
                                  const SizedBox(height: 4),
                                  Text(
                                    n.body,
                                    maxLines: 3,
                                    overflow: TextOverflow.ellipsis,
                                    style: TextStyle(color: c.muted, fontSize: 13.5, height: 1.35),
                                  ),
                                ],
                                const SizedBox(height: 6),
                                Text(time, style: TextStyle(color: c.muted, fontSize: 12, fontWeight: FontWeight.w600)),
                              ],
                            ),
                          ),
                        ],
                      ),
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
