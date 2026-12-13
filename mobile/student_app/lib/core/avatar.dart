import 'dart:typed_data';

import 'package:flutter/painting.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:student_app/core/api_client.dart';
import 'package:student_app/core/config.dart';
import 'package:student_app/features/auth/auth_controller.dart';

/// Bumps after each successful avatar upload — cache-busts network URLs.
final avatarRevisionProvider = StateProvider<int>((ref) => 0);

/// Local bytes shown immediately after the user picks a photo (before/during upload).
final avatarPreviewProvider = StateProvider<Uint8List?>((ref) => null);

String studentAvatarUrl({required int revision}) =>
    '${AppConfig.apiOrigin}/api/me/student/avatar?v=$revision';

Future<void> evictStudentAvatarCache(int revision, Map<String, String> headers) async {
  if (revision < 0) return;
  await NetworkImage(studentAvatarUrl(revision: revision), headers: headers).evict();
}

/// Call after a successful upload: bump revision, evict stale cache entries.
Future<void> onAvatarUploaded(WidgetRef ref) async {
  final next = ref.read(avatarRevisionProvider) + 1;
  ref.read(avatarRevisionProvider.notifier).state = next;
  ref.read(authStateProvider.notifier).markAvatarUploaded();

  final token = await ref.read(tokenStoreProvider).getAccess();
  if (token != null && token.isNotEmpty) {
    final headers = {'Authorization': 'Bearer $token'};
    await evictStudentAvatarCache(next - 1, headers);
    await evictStudentAvatarCache(next - 2, headers);
  }

  // Sync server state quietly — no loading flash.
  // ignore: unawaited_futures
  ref.read(authStateProvider.notifier).refreshUserQuietly();
}
