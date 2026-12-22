import 'package:flutter/cupertino.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_animate/flutter_animate.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:image_picker/image_picker.dart';
import 'package:student_app/core/api_errors.dart';
import 'package:student_app/core/avatar.dart';
import 'package:student_app/core/models.dart';
import 'package:student_app/core/repositories.dart';
import 'package:student_app/design/student_avatar.dart';
import 'package:student_app/design/theme.dart';
import 'package:student_app/features/auth/auth_controller.dart';
import 'package:student_app/features/results/stats_widgets.dart';
import 'package:student_app/features/shell/student_nav.dart';

class ProfileScreen extends ConsumerStatefulWidget {
  const ProfileScreen({super.key});

  @override
  ConsumerState<ProfileScreen> createState() => _ProfileScreenState();
}

class _ProfileScreenState extends ConsumerState<ProfileScreen> {
  bool _saving = false;
  bool _uploading = false;

  Future<void> _pickAvatar() async {
    HapticFeedback.selectionClick();
    final source = await showCupertinoModalPopup<ImageSource>(
      context: context,
      builder: (ctx) => CupertinoActionSheet(
        title: const Text('Profil fotosu'),
        actions: [
          CupertinoActionSheetAction(
            onPressed: () => Navigator.pop(ctx, ImageSource.camera),
            child: const Text('Kamera'),
          ),
          CupertinoActionSheetAction(
            onPressed: () => Navigator.pop(ctx, ImageSource.gallery),
            child: const Text('Qalereya'),
          ),
        ],
        cancelButton: CupertinoActionSheetAction(
          isDefaultAction: true,
          onPressed: () => Navigator.pop(ctx),
          child: const Text('Ləğv et'),
        ),
      ),
    );
    if (source == null) return;

    final file = await ImagePicker().pickImage(
      source: source,
      maxWidth: 1200,
      maxHeight: 1200,
      imageQuality: 85,
    );
    if (file == null) return;

    final bytes = await file.readAsBytes();
    ref.read(avatarPreviewProvider.notifier).state = bytes;

    setState(() => _uploading = true);
    try {
      final name = file.name.toLowerCase();
      final ct = name.endsWith('.png')
          ? 'image/png'
          : name.endsWith('.webp')
              ? 'image/webp'
              : 'image/jpeg';
      await ref.read(portalRepositoryProvider).uploadAvatar(
            bytes,
            filename: file.name.isEmpty ? 'avatar.jpg' : file.name,
            contentType: ct,
          );
      await applyAvatarUpload(ref, bytes);
      if (mounted) {
        HapticFeedback.lightImpact();
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Profil fotosu yeniləndi')),
        );
      }
    } catch (e) {
      ref.read(avatarPreviewProvider.notifier).state = null;
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(apiErrorMessage(e, fallback: 'Foto yüklənmədi'))),
        );
      }
    } finally {
      if (mounted) setState(() => _uploading = false);
    }
  }

  Future<void> _editProfile(StudentProfile p) async {
    final nameCtrl = TextEditingController(text: p.fullName);
    final phoneCtrl = TextEditingController(text: p.phone ?? '');
    final schoolCtrl = TextEditingController(text: p.schoolName ?? '');
    final gradeCtrl = TextEditingController(text: p.gradeLabel ?? '');
    final bioCtrl = TextEditingController(text: p.bio ?? '');
    int? regionId = p.preferredRegionId;
    int? areaId = p.preferredAreaId;

    final saved = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      backgroundColor: AppPalette.of(context).surface,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
      ),
      builder: (ctx) {
        final sheetC = AppPalette.of(ctx);
        return StatefulBuilder(
          builder: (ctx, setModal) {
            final regions = ref.watch(regionsProvider);
            final areas = regionId == null ? null : ref.watch(areasProvider(regionId!));
            return Padding(
              padding: EdgeInsets.fromLTRB(
                20,
                4,
                20,
                MediaQuery.of(ctx).viewInsets.bottom + 28,
              ),
              child: SingleChildScrollView(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Text(
                      'Profili redaktə et',
                      style: Theme.of(ctx).textTheme.titleLarge?.copyWith(
                            fontWeight: FontWeight.w800,
                            letterSpacing: -0.4,
                          ),
                    ),
                    const SizedBox(height: 4),
                    Text(
                      'Məlumatlar imtahan və bilet axınında görünəcək.',
                      style: TextStyle(color: sheetC.muted, fontSize: 13.5),
                    ),
                    const SizedBox(height: 20),
                    TextField(
                      controller: nameCtrl,
                      decoration: const InputDecoration(labelText: 'Ad, soyad'),
                      textCapitalization: TextCapitalization.words,
                      textInputAction: TextInputAction.next,
                    ),
                    const SizedBox(height: 12),
                    TextField(
                      controller: phoneCtrl,
                      decoration: const InputDecoration(labelText: 'Telefon'),
                      keyboardType: TextInputType.phone,
                      textInputAction: TextInputAction.next,
                    ),
                    const SizedBox(height: 12),
                    TextField(
                      controller: schoolCtrl,
                      decoration: const InputDecoration(labelText: 'Məktəb / kurs'),
                      textInputAction: TextInputAction.next,
                    ),
                    const SizedBox(height: 12),
                    TextField(
                      controller: gradeCtrl,
                      decoration: const InputDecoration(labelText: 'Sinif / səviyyə'),
                      textInputAction: TextInputAction.next,
                    ),
                    const SizedBox(height: 12),
                    TextField(
                      controller: bioCtrl,
                      decoration: const InputDecoration(
                        labelText: 'Qısa bio',
                        alignLabelWithHint: true,
                      ),
                      maxLines: 3,
                      maxLength: 280,
                    ),
                    const SizedBox(height: 8),
                    regions.when(
                      data: (list) => DropdownButtonFormField<int?>(
                        key: ValueKey('edit-reg-$regionId'),
                        initialValue: regionId,
                        isExpanded: true,
                        decoration: const InputDecoration(labelText: 'Üstünlük verdiyi bölgə'),
                        items: [
                          const DropdownMenuItem(value: null, child: Text('Seçilməyib')),
                          ...list.map((r) => DropdownMenuItem(value: r.id, child: Text(r.name))),
                        ],
                        onChanged: (v) => setModal(() {
                          regionId = v;
                          areaId = null;
                        }),
                      ),
                      loading: () => const LinearProgressIndicator(),
                      error: (_, __) => const SizedBox.shrink(),
                    ),
                    if (areas != null) ...[
                      const SizedBox(height: 12),
                      areas.when(
                        data: (list) => DropdownButtonFormField<int?>(
                          key: ValueKey('edit-area-$areaId-$regionId'),
                          initialValue: areaId,
                          isExpanded: true,
                          decoration: const InputDecoration(labelText: 'Ərazi'),
                          items: [
                            const DropdownMenuItem(value: null, child: Text('Seçilməyib')),
                            ...list.map((a) => DropdownMenuItem(value: a.id, child: Text(a.name))),
                          ],
                          onChanged: (v) => setModal(() => areaId = v),
                        ),
                        loading: () => const SizedBox.shrink(),
                        error: (_, __) => const SizedBox.shrink(),
                      ),
                    ],
                    const SizedBox(height: 24),
                    FilledButton(
                      onPressed: () => Navigator.pop(ctx, true),
                      child: const Text('Yadda saxla'),
                    ),
                  ],
                ),
              ),
            );
          },
        );
      },
    );

    if (saved != true) return;
    setState(() => _saving = true);
    try {
      await ref.read(portalRepositoryProvider).updateProfile(
            fullName: nameCtrl.text.trim(),
            phone: phoneCtrl.text.trim(),
            schoolName: schoolCtrl.text.trim(),
            gradeLabel: gradeCtrl.text.trim(),
            bio: bioCtrl.text.trim(),
            preferredRegionId: regionId,
            preferredAreaId: areaId,
          );
      ref.invalidate(authStateProvider);
      ref.invalidate(profileProvider);
      if (mounted) {
        HapticFeedback.lightImpact();
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Profil yeniləndi')),
        );
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(apiErrorMessage(e, fallback: 'Saxlanılmadı'))),
        );
      }
    } finally {
      nameCtrl.dispose();
      phoneCtrl.dispose();
      schoolCtrl.dispose();
      gradeCtrl.dispose();
      bioCtrl.dispose();
      if (mounted) setState(() => _saving = false);
    }
  }

  Future<void> _confirmLogout() async {
    final ok = await showCupertinoDialog<bool>(
      context: context,
      builder: (ctx) => CupertinoAlertDialog(
        title: const Text('Çıxış'),
        content: const Text('Hesabdan çıxmaq istəyirsiniz?'),
        actions: [
          CupertinoDialogAction(
            onPressed: () => Navigator.pop(ctx, false),
            child: const Text('Ləğv et'),
          ),
          CupertinoDialogAction(
            isDestructiveAction: true,
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('Çıxış'),
          ),
        ],
      ),
    );
    if (ok == true && mounted) {
      await ref.read(authStateProvider.notifier).logout();
      if (mounted) context.go('/onboarding');
    }
  }

  Future<void> _confirmDelete() async {
    final ok = await showCupertinoDialog<bool>(
      context: context,
      builder: (ctx) => CupertinoAlertDialog(
        title: const Text('Hesabı sil'),
        content: const Text(
          'Bütün biletlər, nəticələr və profil məlumatları silinəcək. Bu əməliyyat geri qaytarılmır.',
        ),
        actions: [
          CupertinoDialogAction(
            onPressed: () => Navigator.pop(ctx, false),
            child: const Text('Ləğv et'),
          ),
          CupertinoDialogAction(
            isDestructiveAction: true,
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('Sil'),
          ),
        ],
      ),
    );
    if (ok == true && mounted) {
      await ref.read(authStateProvider.notifier).deleteAccount();
      if (mounted) context.go('/onboarding');
    }
  }

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    final themeMode = ref.watch(themeModeProvider);
    final user = ref.watch(authStateProvider).asData?.value;
    final profileAsync = ref.watch(profileProvider);
    final profile = profileAsync.asData?.value;
    final name = user?.fullName ?? profile?.fullName ?? '';
    final email = user?.email ?? profile?.email ?? '';
    final fin = user?.finCode ?? profile?.finCode;

    return Scaffold(
      body: RefreshIndicator(
        onRefresh: () async {
          ref.invalidate(profileProvider);
          ref.invalidate(authStateProvider);
        },
        child: CustomScrollView(
          physics: const AlwaysScrollableScrollPhysics(
            parent: BouncingScrollPhysics(),
          ),
          slivers: [
            SliverAppBar(
              pinned: true,
              stretch: true,
              expandedHeight: 0,
              title: const Text('Profil'),
              automaticallyImplyLeading: false,
              leading: studentBackOrMenuLeading(context),
              actions: [
                if (profile != null)
                  TextButton(
                    onPressed: _saving ? null : () => _editProfile(profile),
                    child: Text(
                      'Redaktə',
                      style: TextStyle(
                        fontWeight: FontWeight.w700,
                        color: c.brand,
                      ),
                    ),
                  ),
              ],
            ),
            SliverPadding(
              padding: const EdgeInsets.fromLTRB(16, 4, 16, 48),
              sliver: SliverList(
                delegate: SliverChildListDelegate([
                  // ── Identity hero ──────────────────────────────────────
                  _IdentityHero(
                    name: name,
                    email: email,
                    fin: fin,
                    bio: profile?.bio,
                    uploading: _uploading,
                    onAvatarTap: _pickAvatar,
                  ).animate().fadeIn(duration: 380.ms).slideY(
                        begin: 0.04,
                        end: 0,
                        curve: Curves.easeOutCubic,
                      ),

                  const SizedBox(height: 22),

                  // ── Performance snapshot ───────────────────────────────
                  profileAsync.when(
                    data: (p) => Column(
                      children: [
                        _PerformanceCard(profile: p).animate().fadeIn(delay: 60.ms),
                        const SizedBox(height: 22),
                        _SectionLabel('Tez keçidlər'),
                        _GroupedList(
                          children: [
                            _SettingsTile(
                              icon: Icons.insights_rounded,
                              iconBg: c.brand,
                              title: 'Nəticələr və analitika',
                              subtitle: p.results.isEmpty
                                  ? 'Hələ nəticə yoxdur'
                                  : '${p.results.length} imtahan · ${_pct(p.averagePercent)} orta',
                              onTap: () => context.go('/results'),
                            ),
                            _SettingsTile(
                              icon: Icons.confirmation_number_rounded,
                              iconBg: c.info,
                              title: 'Biletlərim',
                              subtitle: '${p.registrations.length} qeydiyyat',
                              onTap: () => context.go('/tickets'),
                              showDivider: true,
                            ),
                            _SettingsTile(
                              icon: Icons.workspace_premium_rounded,
                              iconBg: const Color(0xFF34C759),
                              title: 'Sertifikatlarım',
                              subtitle: 'Sistem və kurs sertifikatları',
                              onTap: () => context.push('${studentTabRoot(context)}/certificates'),
                              showDivider: true,
                            ),
                            _SettingsTile(
                              icon: Icons.menu_book_rounded,
                              iconBg: c.accent,
                              title: 'İmtahan kataloqu',
                              subtitle: 'Yeni imtahan tap və al',
                              onTap: () => context.go('/exams'),
                              showDivider: true,
                            ),
                          ],
                        ).animate().fadeIn(delay: 100.ms),
                        const SizedBox(height: 22),
                        _SectionLabel('Şəxsi məlumat'),
                        _GroupedList(
                          children: [
                            _DetailTile(
                              label: 'Telefon',
                              value: (p.phone ?? '').isEmpty ? 'Əlavə edilməyib' : p.phone!,
                              muted: (p.phone ?? '').isEmpty,
                            ),
                            _DetailTile(
                              label: 'Məktəb / kurs',
                              value: (p.schoolName ?? '').isEmpty ? 'Əlavə edilməyib' : p.schoolName!,
                              muted: (p.schoolName ?? '').isEmpty,
                              showDivider: true,
                            ),
                            _DetailTile(
                              label: 'Sinif',
                              value: (p.gradeLabel ?? '').isEmpty ? 'Əlavə edilməyib' : p.gradeLabel!,
                              muted: (p.gradeLabel ?? '').isEmpty,
                              showDivider: true,
                            ),
                            _SettingsTile(
                              icon: Icons.edit_rounded,
                              iconBg: c.muted,
                              title: 'Məlumatları tamamla',
                              subtitle: 'Ad, bio, bölgə və digər',
                              onTap: () => _editProfile(p),
                              showDivider: true,
                            ),
                          ],
                        ).animate().fadeIn(delay: 140.ms),
                      ],
                    ),
                    loading: () => const Padding(
                      padding: EdgeInsets.symmetric(vertical: 40),
                      child: Center(child: CircularProgressIndicator()),
                    ),
                    error: (e, _) => _GroupedList(
                      children: [
                        Padding(
                          padding: const EdgeInsets.all(16),
                          child: Text(
                            'Profil yüklənmədi. Aşağı çəkib yeniləyin.',
                            style: TextStyle(color: c.danger),
                          ),
                        ),
                      ],
                    ),
                  ),

                  const SizedBox(height: 22),
                  _SectionLabel('Görünüş'),
                  _GroupedList(
                    children: [
                      Padding(
                        padding: const EdgeInsets.fromLTRB(14, 14, 14, 16),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              'Tema',
                              style: TextStyle(
                                fontWeight: FontWeight.w700,
                                fontSize: 15,
                                color: c.ink,
                              ),
                            ),
                            const SizedBox(height: 12),
                            _ThemePicker(
                              value: themeMode,
                              onChanged: (mode) {
                                HapticFeedback.selectionClick();
                                ref.read(themeModeProvider.notifier).setMode(mode);
                              },
                            ),
                          ],
                        ),
                      ),
                    ],
                  ).animate().fadeIn(delay: 180.ms),

                  const SizedBox(height: 22),
                  _SectionLabel('Bildirişlər'),
                  _NotificationPrefsCard(),
                  const SizedBox(height: 22),
                  _SectionLabel('Təhlükəsizlik'),
                  _GroupedList(
                    children: [
                      Padding(
                        padding: const EdgeInsets.fromLTRB(16, 14, 16, 14),
                        child: Text(
                          'FIN və ödəniş məlumatları şifrələnmiş kanallarla ötürülür. '
                          'Sessiya refresh token ilə idarə olunur.',
                          style: TextStyle(color: c.muted, height: 1.45, fontSize: 13.5),
                        ),
                      ),
                    ],
                  ),

                  const SizedBox(height: 22),
                  _GroupedList(
                    children: [
                      _ActionTile(
                        title: 'Çıxış',
                        color: c.ink,
                        onTap: _confirmLogout,
                      ),
                      _ActionTile(
                        title: 'Hesabı sil',
                        color: c.danger,
                        onTap: _confirmDelete,
                        showDivider: true,
                      ),
                    ],
                  ).animate().fadeIn(delay: 220.ms),
                ]),
              ),
            ),
          ],
        ),
      ),
    );
  }

  String _pct(double? v) {
    if (v == null) return '—';
    return '${v.toStringAsFixed(v == v.roundToDouble() ? 0 : 1)}%';
  }
}

// ─── Identity ────────────────────────────────────────────────────────────────

class _IdentityHero extends ConsumerWidget {
  const _IdentityHero({
    required this.name,
    required this.email,
    required this.fin,
    required this.bio,
    required this.uploading,
    required this.onAvatarTap,
  });

  final String name;
  final String email;
  final String? fin;
  final String? bio;
  final bool uploading;
  final VoidCallback onAvatarTap;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final c = AppPalette.of(context);
    final isDark = Theme.of(context).brightness == Brightness.dark;

    return Column(
      children: [
        const SizedBox(height: 8),
        GestureDetector(
          onTap: uploading ? null : onAvatarTap,
          child: Stack(
            clipBehavior: Clip.none,
            children: [
              Container(
                padding: const EdgeInsets.all(3),
                decoration: BoxDecoration(
                  shape: BoxShape.circle,
                  gradient: LinearGradient(
                    colors: [
                      c.brand.withValues(alpha: 0.35),
                      c.accent.withValues(alpha: 0.45),
                      c.brand,
                    ],
                    begin: Alignment.topLeft,
                    end: Alignment.bottomRight,
                  ),
                ),
                child: StudentAvatar(
                  radius: 53,
                  name: name,
                  backgroundColor: c.card,
                ),
              ),
              Positioned(
                right: 2,
                bottom: 2,
                child: Container(
                  width: 34,
                  height: 34,
                  decoration: BoxDecoration(
                    color: c.brand,
                    shape: BoxShape.circle,
                    border: Border.all(color: c.surface, width: 3),
                    boxShadow: [
                      BoxShadow(
                        color: Colors.black.withValues(alpha: isDark ? 0.35 : 0.12),
                        blurRadius: 8,
                        offset: const Offset(0, 2),
                      ),
                    ],
                  ),
                  child: uploading
                      ? Padding(
                          padding: const EdgeInsets.all(8),
                          child: CircularProgressIndicator(strokeWidth: 2, color: c.onBrand),
                        )
                      : Icon(Icons.camera_alt_rounded, size: 16, color: c.onBrand),
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: 16),
        Text(
          name.isEmpty ? 'Şagird' : name,
          textAlign: TextAlign.center,
          style: Theme.of(context).textTheme.headlineSmall?.copyWith(
                fontWeight: FontWeight.w800,
                letterSpacing: -0.6,
                color: c.ink,
              ),
        ),
        const SizedBox(height: 4),
        Text(
          email,
          textAlign: TextAlign.center,
          style: TextStyle(color: c.muted, fontSize: 14.5),
        ),
        if (fin != null && fin!.isNotEmpty) ...[
          const SizedBox(height: 10),
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
            decoration: BoxDecoration(
              color: c.brandSoft,
              borderRadius: BorderRadius.circular(999),
            ),
            child: Text(
              'FIN  $fin',
              style: TextStyle(
                color: c.onSoft,
                fontWeight: FontWeight.w700,
                fontSize: 12.5,
                letterSpacing: 0.6,
                fontFeatures: const [FontFeature.tabularFigures()],
              ),
            ),
          ),
        ],
        if ((bio ?? '').isNotEmpty) ...[
          const SizedBox(height: 14),
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 12),
            child: Text(
              bio!,
              textAlign: TextAlign.center,
              style: TextStyle(color: c.muted, height: 1.4, fontSize: 14),
            ),
          ),
        ],
      ],
    );
  }
}

// ─── Performance ─────────────────────────────────────────────────────────────

class _PerformanceCard extends StatelessWidget {
  const _PerformanceCard({required this.profile});
  final StudentProfile profile;

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final tone = scoreTone(c, profile.averagePercent);

    return Container(
      width: double.infinity,
      padding: const EdgeInsets.fromLTRB(16, 18, 16, 16),
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(24),
        border: Border.all(color: c.line),
        gradient: LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: [
            c.card,
            Color.lerp(c.card, c.brandSoft, isDark ? 0.4 : 0.65)!,
          ],
        ),
        boxShadow: isDark
            ? null
            : [
                BoxShadow(
                  color: c.brand.withValues(alpha: 0.05),
                  blurRadius: 24,
                  offset: const Offset(0, 10),
                ),
              ],
      ),
      child: Row(
        children: [
          ScoreRing(
            percent: profile.averagePercent,
            size: 96,
            label: 'Orta',
            compact: true,
          ),
          const SizedBox(width: 14),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'Təhsil icmalı',
                  style: TextStyle(
                    fontSize: 11,
                    fontWeight: FontWeight.w700,
                    letterSpacing: 1.1,
                    color: c.muted,
                  ),
                ),
                const SizedBox(height: 6),
                Text(
                  scoreBandLabel(profile.performanceBand),
                  style: TextStyle(
                    fontSize: 18,
                    fontWeight: FontWeight.w800,
                    letterSpacing: -0.3,
                    color: tone,
                  ),
                ),
                const SizedBox(height: 10),
                Row(
                  children: [
                    _MiniStat(label: 'Ən yaxşı', value: _fmt(profile.bestPercent)),
                    _vline(c),
                    _MiniStat(label: 'İmtahan', value: '${profile.distinctExams}'),
                    _vline(c),
                    _MiniStat(label: 'Cəhd', value: '${profile.totalAttempts}'),
                  ],
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _vline(AppPalette c) => Container(
        width: 1,
        height: 28,
        margin: const EdgeInsets.symmetric(horizontal: 8),
        color: c.line,
      );

  String _fmt(double? v) {
    if (v == null) return '—';
    return '${v.toStringAsFixed(0)}%';
  }
}

class _MiniStat extends StatelessWidget {
  const _MiniStat({required this.label, required this.value});
  final String label;
  final String value;

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    return Expanded(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(label, style: TextStyle(fontSize: 10.5, color: c.muted, fontWeight: FontWeight.w600)),
          const SizedBox(height: 2),
          Text(
            value,
            style: TextStyle(
              fontSize: 14,
              fontWeight: FontWeight.w800,
              color: c.ink,
              fontFeatures: const [FontFeature.tabularFigures()],
            ),
          ),
        ],
      ),
    );
  }
}

// ─── iOS-style groups ────────────────────────────────────────────────────────

class _SectionLabel extends StatelessWidget {
  const _SectionLabel(this.text);
  final String text;

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    return Padding(
      padding: const EdgeInsets.fromLTRB(12, 0, 12, 8),
      child: Text(
        text.toUpperCase(),
        style: TextStyle(
          fontSize: 12,
          fontWeight: FontWeight.w700,
          letterSpacing: 0.8,
          color: c.muted,
        ),
      ),
    );
  }
}

class _GroupedList extends StatelessWidget {
  const _GroupedList({required this.children});
  final List<Widget> children;

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    return Container(
      decoration: BoxDecoration(
        color: c.card,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: c.line),
      ),
      clipBehavior: Clip.antiAlias,
      child: Column(children: children),
    );
  }
}

class _SettingsTile extends StatelessWidget {
  const _SettingsTile({
    required this.icon,
    required this.iconBg,
    required this.title,
    this.subtitle,
    required this.onTap,
    this.showDivider = false,
  });

  final IconData icon;
  final Color iconBg;
  final String title;
  final String? subtitle;
  final VoidCallback onTap;
  final bool showDivider;

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    return Column(
      children: [
        if (showDivider)
          Divider(height: 1, indent: 62, color: c.line.withValues(alpha: 0.9)),
        Material(
          color: Colors.transparent,
          child: InkWell(
            onTap: () {
              HapticFeedback.selectionClick();
              onTap();
            },
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
              child: Row(
                children: [
                  Container(
                    width: 34,
                    height: 34,
                    decoration: BoxDecoration(
                      color: iconBg,
                      borderRadius: BorderRadius.circular(9),
                    ),
                    child: Icon(icon, size: 18, color: Colors.white),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          title,
                          style: TextStyle(
                            fontWeight: FontWeight.w600,
                            fontSize: 15.5,
                            color: c.ink,
                            letterSpacing: -0.2,
                          ),
                        ),
                        if (subtitle != null) ...[
                          const SizedBox(height: 2),
                          Text(
                            subtitle!,
                            style: TextStyle(color: c.muted, fontSize: 12.5),
                          ),
                        ],
                      ],
                    ),
                  ),
                  Icon(Icons.chevron_right_rounded, color: c.muted.withValues(alpha: 0.7)),
                ],
              ),
            ),
          ),
        ),
      ],
    );
  }
}

class _DetailTile extends StatelessWidget {
  const _DetailTile({
    required this.label,
    required this.value,
    this.muted = false,
    this.showDivider = false,
  });

  final String label;
  final String value;
  final bool muted;
  final bool showDivider;

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    return Column(
      children: [
        if (showDivider)
          Divider(height: 1, indent: 16, color: c.line.withValues(alpha: 0.9)),
        Padding(
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 13),
          child: Row(
            children: [
              Text(label, style: TextStyle(color: c.ink, fontSize: 15, fontWeight: FontWeight.w500)),
              const SizedBox(width: 16),
              Expanded(
                child: Text(
                  value,
                  textAlign: TextAlign.right,
                  style: TextStyle(
                    color: muted ? c.muted : c.ink,
                    fontSize: 15,
                    fontWeight: muted ? FontWeight.w500 : FontWeight.w600,
                  ),
                ),
              ),
            ],
          ),
        ),
      ],
    );
  }
}

class _ActionTile extends StatelessWidget {
  const _ActionTile({
    required this.title,
    required this.color,
    required this.onTap,
    this.showDivider = false,
  });

  final String title;
  final Color color;
  final VoidCallback onTap;
  final bool showDivider;

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    return Column(
      children: [
        if (showDivider) Divider(height: 1, color: c.line.withValues(alpha: 0.9)),
        Material(
          color: Colors.transparent,
          child: InkWell(
            onTap: onTap,
            child: SizedBox(
              width: double.infinity,
              child: Padding(
                padding: const EdgeInsets.symmetric(vertical: 15),
                child: Text(
                  title,
                  textAlign: TextAlign.center,
                  style: TextStyle(
                    color: color,
                    fontWeight: FontWeight.w600,
                    fontSize: 16,
                  ),
                ),
              ),
            ),
          ),
        ),
      ],
    );
  }
}

class _NotificationPrefsCard extends ConsumerStatefulWidget {
  @override
  ConsumerState<_NotificationPrefsCard> createState() => _NotificationPrefsCardState();
}

class _NotificationPrefsCardState extends ConsumerState<_NotificationPrefsCard> {
  NotificationPrefs? _prefs;
  bool _loading = true;
  bool _saving = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final p = await ref.read(portalRepositoryProvider).notificationPrefs();
      if (mounted) setState(() {
        _prefs = p;
        _loading = false;
      });
    } catch (_) {
      if (mounted) setState(() {
        _prefs = NotificationPrefs();
        _loading = false;
      });
    }
  }

  Future<void> _set(NotificationPrefs next) async {
    setState(() {
      _prefs = next;
      _saving = true;
    });
    try {
      final saved = await ref.read(portalRepositoryProvider).updateNotificationPrefs(next);
      if (mounted) setState(() => _prefs = saved);
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(apiErrorMessage(e, fallback: 'Saxlanılmadı'))),
        );
      }
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    if (_loading || _prefs == null) {
      return _GroupedList(
        children: [
          Padding(
            padding: const EdgeInsets.all(20),
            child: Center(child: CircularProgressIndicator(color: c.brand)),
          ),
        ],
      );
    }
    final p = _prefs!;
    Widget row(String title, String subtitle, bool value, ValueChanged<bool> onChanged) {
      return SwitchListTile.adaptive(
        contentPadding: const EdgeInsets.symmetric(horizontal: 14),
        title: Text(title, style: TextStyle(fontWeight: FontWeight.w700, fontSize: 15, color: c.ink)),
        subtitle: Text(subtitle, style: TextStyle(color: c.muted, fontSize: 12.5)),
        value: value,
        activeThumbColor: c.brand,
        onChanged: _saving ? null : onChanged,
      );
    }

    return _GroupedList(
      children: [
        row('Nəticələr', 'İmtahan nəticəsi hazır olanda', p.results, (v) => _set(p.copyWith(results: v))),
        row('Xəbərlər və elanlar', 'Yeni məzmun yayımlananda', p.news, (v) => _set(p.copyWith(news: v))),
        row('Kampaniyalar', 'Reklam və endirimlər', p.promos, (v) => _set(p.copyWith(promos: v))),
        row('Admin elanları', 'Ümumi push bildirişlər', p.broadcast, (v) => _set(p.copyWith(broadcast: v))),
        row('Biletlər', 'Bilet təsdiqi bildirişi', p.tickets, (v) => _set(p.copyWith(tickets: v))),
      ],
    );
  }
}

class _ThemePicker extends StatelessWidget {
  const _ThemePicker({required this.value, required this.onChanged});
  final ThemeMode value;
  final ValueChanged<ThemeMode> onChanged;

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    final items = [
      (ThemeMode.system, Icons.brightness_auto_rounded, 'Avto'),
      (ThemeMode.light, Icons.light_mode_rounded, 'Açıq'),
      (ThemeMode.dark, Icons.dark_mode_rounded, 'Qaranlıq'),
    ];

    return Row(
      children: [
        for (final item in items) ...[
          Expanded(
            child: GestureDetector(
              onTap: () => onChanged(item.$1),
              child: AnimatedContainer(
                duration: const Duration(milliseconds: 220),
                curve: Curves.easeOutCubic,
                padding: const EdgeInsets.symmetric(vertical: 12),
                decoration: BoxDecoration(
                  color: value == item.$1 ? c.brand : c.surface,
                  borderRadius: BorderRadius.circular(12),
                  border: Border.all(
                    color: value == item.$1 ? c.brand : c.line,
                  ),
                ),
                child: Column(
                  children: [
                    Icon(
                      item.$2,
                      size: 20,
                      color: value == item.$1 ? c.onBrand : c.muted,
                    ),
                    const SizedBox(height: 6),
                    Text(
                      item.$3,
                      style: TextStyle(
                        fontSize: 12,
                        fontWeight: FontWeight.w700,
                        color: value == item.$1 ? c.onBrand : c.ink,
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ),
          if (item != items.last) const SizedBox(width: 8),
        ],
      ],
    );
  }
}
