import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:student_app/core/repositories.dart';
import 'package:student_app/design/app_icons.dart';
import 'package:student_app/design/student_avatar.dart';
import 'package:student_app/design/theme.dart';
import 'package:student_app/features/auth/auth_controller.dart';
import 'package:student_app/features/shell/powered_by_mirtech.dart';
import 'package:student_app/features/shell/student_nav.dart';

class StudentDrawer extends ConsumerWidget {
  const StudentDrawer({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final c = AppPalette.of(context);
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final user = ref.watch(authStateProvider).asData?.value;
    final settings = ref.watch(publicSettingsProvider).asData?.value;
    final loc = GoRouterState.of(context).matchedLocation;

    final onProfile = loc.endsWith('/profile');
    final onAbout = loc.endsWith('/about');
    final name = (user?.fullName ?? '').trim().isEmpty ? 'Şagird' : user!.fullName.trim();
    final subtitle = (user?.email ?? user?.finCode ?? '').trim();

    Future<void> closeThen(VoidCallback action) async {
      HapticFeedback.selectionClick();
      Navigator.of(context).pop();
      await Future<void>.delayed(const Duration(milliseconds: 160));
      if (context.mounted) action();
    }

    return Drawer(
      width: MediaQuery.sizeOf(context).width * 0.86,
      backgroundColor: isDark ? c.surface : const Color(0xFFF2F2F7),
      child: SafeArea(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 12, 16, 8),
              child: Row(
                children: [
                  Expanded(
                    child: Text(
                      settings?.systemName ?? 'bilgi',
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(
                        fontSize: 13,
                        fontWeight: FontWeight.w600,
                        letterSpacing: -0.1,
                        color: c.muted,
                      ),
                    ),
                  ),
                  IconButton(
                    tooltip: 'Bağla',
                    visualDensity: VisualDensity.compact,
                    onPressed: () => Navigator.of(context).pop(),
                    icon: Icon(AppIcons.close, color: c.muted, size: 20),
                  ),
                ],
              ),
            ),

            // Identity — Apple Settings profile row
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 4, 16, 18),
              child: Material(
                color: c.card,
                borderRadius: BorderRadius.circular(16),
                clipBehavior: Clip.antiAlias,
                child: InkWell(
                  onTap: () => closeThen(() => pushStudentProfile(context)),
                  child: Padding(
                    padding: const EdgeInsets.fromLTRB(14, 14, 12, 14),
                    child: Row(
                      children: [
                        StudentAvatar(
                          radius: 28,
                          name: name,
                        ),
                        const SizedBox(width: 14),
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                name,
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                                style: Theme.of(context).textTheme.titleMedium?.copyWith(color: c.ink),
                              ),
                              if (subtitle.isNotEmpty) ...[
                                const SizedBox(height: 2),
                                Text(
                                  subtitle,
                                  maxLines: 1,
                                  overflow: TextOverflow.ellipsis,
                                  style: Theme.of(context).textTheme.bodySmall,
                                ),
                              ],
                              const SizedBox(height: 4),
                              Text(
                                'Profilə bax',
                                style: Theme.of(context).textTheme.bodySmall?.copyWith(
                                      fontWeight: FontWeight.w600,
                                      color: c.brand,
                                    ),
                              ),
                            ],
                          ),
                        ),
                        Icon(AppIcons.chevronRight, color: c.muted.withValues(alpha: 0.7), size: 18),
                      ],
                    ),
                  ),
                ),
              ),
            ),

            Expanded(
              child: ListView(
                padding: const EdgeInsets.fromLTRB(16, 0, 16, 12),
                children: [
                  _DrawerSection(
                    label: 'Naviqasiya',
                    children: [
                      _DrawerRow(
                        icon: AppIcons.homeFill,
                        iconBg: const Color(0xFF0B5F5C),
                        label: 'Kabinet',
                        selected: loc == '/home' || loc.startsWith('/home/feed'),
                        onTap: () => closeThen(() => context.go('/home')),
                      ),
                      _DrawerRow(
                        icon: AppIcons.examsFill,
                        iconBg: const Color(0xFF007AFF),
                        label: 'İmtahanlar',
                        selected: loc == '/exams' || (loc.startsWith('/exams/') && !onProfile && !onAbout && !loc.contains('exam-market')),
                        onTap: () => closeThen(() => context.go('/exams')),
                      ),
                      if (settings?.courseExamB2cSalesEnabled == true)
                        _DrawerRow(
                          icon: AppIcons.place,
                          iconBg: const Color(0xFF0B5F5C),
                          label: 'Kurs imtahanları',
                          selected: loc.contains('/exam-market'),
                          onTap: () => closeThen(() => context.go(examMarketPath)),
                        ),
                      _DrawerRow(
                        icon: AppIcons.mapFill,
                        iconBg: const Color(0xFF34C759),
                        label: 'Xəritə',
                        selected: loc == '/map' || (loc.startsWith('/map/') && !onProfile && !onAbout),
                        onTap: () => closeThen(() => context.go('/map')),
                      ),
                      _DrawerRow(
                        icon: AppIcons.ticketsFill,
                        iconBg: const Color(0xFFFF9500),
                        label: 'Biletlər',
                        selected: loc == '/tickets' || (loc.startsWith('/tickets/') && !onProfile && !onAbout),
                        onTap: () => closeThen(() => context.go('/tickets')),
                      ),
                      _DrawerRow(
                        icon: AppIcons.resultsFill,
                        iconBg: const Color(0xFFAF52DE),
                        label: 'Nəticələr',
                        selected: loc == '/results' || (loc.startsWith('/results/') && !onProfile && !onAbout),
                        onTap: () => closeThen(() => context.go('/results')),
                      ),
                      _DrawerRow(
                        icon: Icons.workspace_premium_rounded,
                        iconBg: const Color(0xFF34C759),
                        label: 'Sertifikatlar',
                        selected: loc.endsWith('/certificates'),
                        onTap: () => closeThen(() => context.push('${studentTabRoot(context)}/certificates')),
                        showDivider: false,
                      ),
                    ],
                  ),
                  const SizedBox(height: 22),
                  _DrawerSection(
                    label: 'Hesab',
                    children: [
                      _DrawerRow(
                        icon: AppIcons.profileFill,
                        iconBg: const Color(0xFF8E8E93),
                        label: 'Profil',
                        selected: onProfile,
                        onTap: () => closeThen(() => pushStudentProfile(context)),
                      ),
                      _DrawerRow(
                        icon: AppIcons.notificationsFill,
                        iconBg: const Color(0xFFFF9500),
                        label: 'Bildirişlər',
                        selected: loc.endsWith('/notifications'),
                        onTap: () => closeThen(() => context.push('${studentTabRoot(context)}/notifications')),
                      ),
                      _DrawerRow(
                        icon: AppIcons.info,
                        iconBg: const Color(0xFF5856D6),
                        label: 'Haqqında',
                        selected: onAbout,
                        onTap: () => closeThen(() => pushStudentAbout(context)),
                        showDivider: false,
                      ),
                    ],
                  ),
                ],
              ),
            ),

            Padding(
              padding: const EdgeInsets.fromLTRB(20, 4, 20, 16),
              child: Column(
                children: [
                  const PoweredByMirTech(compact: true),
                  const SizedBox(height: 2),
                  Text(
                    '© ${DateTime.now().year}',
                    style: TextStyle(
                      fontSize: 11,
                      color: c.muted.withValues(alpha: 0.75),
                    ),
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

class _DrawerSection extends StatelessWidget {
  const _DrawerSection({required this.label, required this.children});

  final String label;
  final List<Widget> children;

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(12, 0, 12, 8),
          child: Text(
            label.toUpperCase(),
            style: TextStyle(
              fontSize: 12,
              fontWeight: FontWeight.w600,
              letterSpacing: 0.4,
              color: c.muted,
            ),
          ),
        ),
        DecoratedBox(
          decoration: BoxDecoration(
            color: c.card,
            borderRadius: BorderRadius.circular(16),
          ),
          child: Column(children: children),
        ),
      ],
    );
  }
}

class _DrawerRow extends StatelessWidget {
  const _DrawerRow({
    required this.icon,
    required this.iconBg,
    required this.label,
    required this.onTap,
    this.selected = false,
    this.showDivider = true,
  });

  final IconData icon;
  final Color iconBg;
  final String label;
  final VoidCallback onTap;
  final bool selected;
  final bool showDivider;

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    final isDark = Theme.of(context).brightness == Brightness.dark;

    return Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        Material(
          color: selected
              ? (isDark ? c.brandSoft.withValues(alpha: 0.35) : c.brandSoft.withValues(alpha: 0.55))
              : Colors.transparent,
          child: InkWell(
            onTap: onTap,
            child: Padding(
              padding: const EdgeInsets.fromLTRB(12, 10, 10, 10),
              child: Row(
                children: [
                  Container(
                    width: 30,
                    height: 30,
                    decoration: BoxDecoration(
                      color: iconBg,
                      borderRadius: BorderRadius.circular(8),
                    ),
                    child: Icon(icon, size: 17, color: Colors.white),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Text(
                      label,
                      style: TextStyle(
                        fontSize: 16,
                        fontWeight: selected ? FontWeight.w600 : FontWeight.w500,
                        letterSpacing: -0.25,
                        color: c.ink,
                      ),
                    ),
                  ),
                  if (selected)
                    Icon(AppIcons.check, size: 18, color: c.brand)
                  else
                    Icon(
                      AppIcons.chevronRight,
                      size: 18,
                      color: c.muted.withValues(alpha: 0.55),
                    ),
                ],
              ),
            ),
          ),
        ),
        if (showDivider)
          Padding(
            padding: const EdgeInsets.only(left: 54),
            child: Divider(height: 1, thickness: 0.5, color: c.line.withValues(alpha: 0.9)),
          ),
      ],
    );
  }
}
