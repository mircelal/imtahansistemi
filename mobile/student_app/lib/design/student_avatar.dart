import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:student_app/core/api_client.dart';
import 'package:student_app/core/avatar.dart';
import 'package:student_app/design/theme.dart';
import 'package:student_app/features/auth/auth_controller.dart';

/// Shared student profile photo — optimistic local preview + cache-busted network URL.
class StudentAvatar extends ConsumerWidget {
  const StudentAvatar({
    super.key,
    required this.radius,
    this.name,
    this.backgroundColor,
    this.forceHasAvatar,
  });

  final double radius;
  final String? name;
  final Color? backgroundColor;

  /// When true, always attempt network/preview even if auth says no avatar yet.
  final bool? forceHasAvatar;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final c = AppPalette.of(context);
    final preview = ref.watch(avatarPreviewProvider);
    final revision = ref.watch(avatarRevisionProvider);
    final user = ref.watch(authStateProvider).asData?.value;
    final displayName = (name ?? user?.fullName ?? '').trim();
    final initial = displayName.isEmpty ? 'Ş' : displayName.characters.first.toUpperCase();
    final hasAvatar = preview != null ||
        forceHasAvatar == true ||
        (user?.hasAvatar ?? false);

    Widget letterFallback() => CircleAvatar(
          radius: radius,
          backgroundColor: backgroundColor ?? c.brandSoft,
          child: Text(
            initial,
            style: TextStyle(
              fontSize: radius * 0.72,
              fontWeight: FontWeight.w800,
              color: c.onSoft,
              letterSpacing: -0.5,
            ),
          ),
        );

    if (preview != null) {
      return AnimatedSwitcher(
        duration: const Duration(milliseconds: 280),
        switchInCurve: Curves.easeOutCubic,
        child: CircleAvatar(
          key: const ValueKey('avatar-preview'),
          radius: radius,
          backgroundColor: backgroundColor ?? c.brandSoft,
          backgroundImage: MemoryImage(preview),
        ),
      );
    }

    if (!hasAvatar) return letterFallback();

    return FutureBuilder<String?>(
      future: ref.read(tokenStoreProvider).getAccess(),
      builder: (context, snap) {
        final token = snap.data;
        if (token == null || token.isEmpty) return letterFallback();
        final url = studentAvatarUrl(revision: revision);
        final headers = {'Authorization': 'Bearer $token'};
        return AnimatedSwitcher(
          duration: const Duration(milliseconds: 280),
          switchInCurve: Curves.easeOutCubic,
          child: CircleAvatar(
            key: ValueKey('avatar-net-$revision'),
            radius: radius,
            backgroundColor: backgroundColor ?? c.brandSoft,
            backgroundImage: NetworkImage(url, headers: headers),
            onBackgroundImageError: (_, _) {},
          ),
        );
      },
    );
  }
}

/// Sets preview immediately, bumps revision, and syncs auth quietly.
Future<void> applyAvatarUpload(WidgetRef ref, Uint8List bytes) async {
  ref.read(avatarPreviewProvider.notifier).state = bytes;
  await onAvatarUploaded(ref);
}
