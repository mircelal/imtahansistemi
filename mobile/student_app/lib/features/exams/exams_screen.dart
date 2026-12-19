import 'package:flutter/material.dart';
import 'package:flutter_animate/flutter_animate.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:student_app/core/az_geo.dart';
import 'package:student_app/core/date_format.dart';
import 'package:student_app/design/page_layout.dart';
import 'package:student_app/design/theme.dart';
import 'package:student_app/core/repositories.dart';
import 'package:student_app/features/auth/auth_controller.dart';
import 'package:student_app/features/shell/main_shell.dart';
import 'package:student_app/features/shell/student_nav.dart';

class ExamsScreen extends ConsumerWidget {
  const ExamsScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final c = AppPalette.of(context);
    final regions = ref.watch(regionsProvider);
    final regionId = ref.watch(filterRegionProvider);
    final areaId = ref.watch(filterAreaProvider);
    final nearMe = ref.watch(useNearMeProvider);
    final exams = ref.watch(examsProvider);
    final areas = regionId == null ? null : ref.watch(areasProvider(regionId));
    final b2cOn = ref.watch(publicSettingsProvider).asData?.value.courseExamB2cSalesEnabled ?? false;

    return Scaffold(
      appBar: studentAppBar(
        context,
        'İmtahanlar',
        actions: [
          IconButton(
            tooltip: 'Xəritə',
            onPressed: () => context.go('/map'),
            icon: const Icon(Icons.map_outlined),
          ),
        ],
      ),
      body: Column(
        children: [
          if (b2cOn)
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 0, 20, 8),
              child: Material(
                color: c.brandSoft,
                borderRadius: BorderRadius.circular(12),
                child: InkWell(
                  borderRadius: BorderRadius.circular(12),
                  onTap: () => context.push(examMarketPath),
                  child: Padding(
                    padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
                    child: Row(
                      children: [
                        Expanded(
                          child: Text(
                            'Kurs imtahanları — qiymət müqayisəsi və müraciət',
                            style: TextStyle(color: c.brand, fontWeight: FontWeight.w600),
                          ),
                        ),
                        Icon(Icons.chevron_right, color: c.brand, size: 20),
                      ],
                    ),
                  ),
                ),
              ),
            ),
          Padding(
            padding: const EdgeInsets.fromLTRB(20, 4, 20, 10),
            child: Column(
              children: [
                Row(
                  children: [
                    Expanded(
                      child: FilterChip(
                        selected: nearMe,
                        avatar: Icon(
                          Icons.near_me_rounded,
                          size: 18,
                          color: nearMe ? c.onBrand : c.brand,
                        ),
                        label: const Text('Yaxınımdakılar'),
                        selectedColor: c.brand,
                        checkmarkColor: c.onBrand,
                        labelStyle: TextStyle(
                          color: nearMe ? c.onBrand : c.ink,
                          fontWeight: FontWeight.w700,
                        ),
                        onSelected: (v) async {
                          ref.read(useNearMeProvider.notifier).state = v;
                          if (v) {
                            ref.invalidate(userLocationProvider);
                            final pos = await ref.read(userLocationProvider.future);
                            if (pos == null && context.mounted) {
                              ScaffoldMessenger.of(context).showSnackBar(
                                const SnackBar(content: Text('GPS aktiv deyil — məkan icazəsini yoxlayın')),
                              );
                              ref.read(useNearMeProvider.notifier).state = false;
                            }
                          }
                        },
                      ),
                    ),
                    const SizedBox(width: 8),
                    TextButton(
                      onPressed: () {
                        ref.read(filterRegionProvider.notifier).state = null;
                        ref.read(filterAreaProvider.notifier).state = null;
                        ref.read(useNearMeProvider.notifier).state = false;
                      },
                      child: const Text('Sıfırla'),
                    ),
                  ],
                ),
                const SizedBox(height: 8),
                Row(
                  children: [
                    Expanded(
                      child: regions.when(
                        data: (list) => DropdownButtonFormField<int?>(
                          key: ValueKey('reg-$regionId'),
                          initialValue: regionId,
                          isExpanded: true,
                          style: TextStyle(color: c.ink),
                          dropdownColor: c.card,
                          decoration: const InputDecoration(labelText: 'Bölgə', isDense: true),
                          items: [
                            DropdownMenuItem(value: null, child: Text('Bütün bölgələr', style: TextStyle(color: c.ink))),
                            ...list.map((r) => DropdownMenuItem(value: r.id, child: Text(r.name, style: TextStyle(color: c.ink)))),
                          ],
                          onChanged: (v) {
                            ref.read(filterRegionProvider.notifier).state = v;
                            ref.read(filterAreaProvider.notifier).state = null;
                          },
                        ),
                        loading: () => const LinearProgressIndicator(),
                        error: (_, _) => const SizedBox.shrink(),
                      ),
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: areas == null
                          ? const SizedBox.shrink()
                          : areas.when(
                              data: (list) => DropdownButtonFormField<int?>(
                                key: ValueKey('area-$areaId-$regionId'),
                                initialValue: areaId,
                                isExpanded: true,
                                style: TextStyle(color: c.ink),
                                dropdownColor: c.card,
                                decoration: const InputDecoration(labelText: 'Ərazi', isDense: true),
                                items: [
                                  DropdownMenuItem(value: null, child: Text('Hamısı', style: TextStyle(color: c.ink))),
                                  ...list.map((a) => DropdownMenuItem(value: a.id, child: Text(a.name, style: TextStyle(color: c.ink)))),
                                ],
                                onChanged: (v) => ref.read(filterAreaProvider.notifier).state = v,
                              ),
                              loading: () => const SizedBox.shrink(),
                              error: (_, _) => const SizedBox.shrink(),
                            ),
                    ),
                  ],
                ),
              ],
            ),
          ),
          Expanded(
            child: exams.when(
              data: (list) {
                if (list.isEmpty) {
                  return EmptyStatePanel(
                    icon: Icons.menu_book_outlined,
                    title: 'Açıq imtahan yoxdur',
                    message: 'Bu filtr üzrə nəticə tapılmadı. Başqa bölgə seçin və ya xəritədən baxın.',
                    actionLabel: 'Xəritəyə keç',
                    onAction: () => context.go('/map'),
                  );
                }
                return ListView.separated(
                  padding: const EdgeInsets.fromLTRB(20, 4, 20, 28),
                  itemCount: list.length,
                  separatorBuilder: (_, _) => const SizedBox(height: 12),
                  itemBuilder: (context, i) {
                    final e = list[i];
                    final price = e.minTicketPrice ?? e.listPriceAmount;
                    final place = [e.venueName ?? e.city, e.areaName, e.regionName]
                        .whereType<String>()
                        .where((s) => s.isNotEmpty)
                        .join(' · ');
                    final myLoc = ref.watch(userLocationProvider).asData?.value;
                    final point = AzGeo.resolve(
                      latitude: e.latitude,
                      longitude: e.longitude,
                      regionName: e.regionName,
                      areaName: e.areaName,
                      city: e.city,
                    );
                    final dist = e.distanceKm ??
                        (myLoc != null && point != null ? AzGeo.distanceKm(myLoc, point) : null);

                    return Material(
                      color: c.card,
                      borderRadius: BorderRadius.circular(20),
                      child: InkWell(
                        borderRadius: BorderRadius.circular(20),
                        onTap: () => context.push(
                          e.isOnline ? '/exams/${e.id}/online' : '/exams/${e.id}',
                        ),
                        child: Container(
                          padding: const EdgeInsets.all(16),
                          decoration: BoxDecoration(
                            borderRadius: BorderRadius.circular(20),
                            border: Border.all(color: c.line),
                          ),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Row(
                                children: [
                                  Container(
                                    padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                                    decoration: BoxDecoration(
                                      color: e.lifecycleStatus == 'live'
                                          ? c.success.withValues(alpha: 0.12)
                                          : c.accentSoft,
                                      borderRadius: BorderRadius.circular(999),
                                    ),
                                    child: Text(
                                      e.lifecycleStatus == 'live' ? 'Qeydiyyat açıq' : 'Yaxınlaşır',
                                      style: TextStyle(
                                        color: e.lifecycleStatus == 'live'
                                            ? c.success
                                            : c.warning,
                                        fontWeight: FontWeight.w700,
                                        fontSize: 12,
                                      ),
                                    ),
                                  ),
                                  if (e.isOnline) ...[
                                    const SizedBox(width: 6),
                                    Container(
                                      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                                      decoration: BoxDecoration(
                                        color: c.brandSoft,
                                        borderRadius: BorderRadius.circular(999),
                                      ),
                                      child: Text(
                                        'Onlayn',
                                        style: TextStyle(
                                          color: c.brand,
                                          fontWeight: FontWeight.w800,
                                          fontSize: 11,
                                        ),
                                      ),
                                    ),
                                  ],
                                  if (e.examCategory != null) ...[
                                    const SizedBox(width: 8),
                                    Text(
                                      e.examCategory!.toUpperCase(),
                                      style: TextStyle(
                                        color: c.muted,
                                        fontSize: 11,
                                        fontWeight: FontWeight.w700,
                                        letterSpacing: 0.6,
                                      ),
                                    ),
                                  ],
                                  const Spacer(),
                                  if (price != null)
                                    Text(
                                      price <= 0
                                          ? 'Pulsuz'
                                          : '${price.toStringAsFixed(0)} ${e.listPriceCurrency}',
                                      style: TextStyle(fontWeight: FontWeight.w800, fontSize: 16, color: c.ink),
                                    ),
                                ],
                              ),
                              const SizedBox(height: 10),
                              Text(
                                e.title,
                                style: Theme.of(context).textTheme.titleMedium?.copyWith(
                                      fontWeight: FontWeight.w800,
                                      letterSpacing: -0.2,
                                    ),
                              ),
                              if (e.scheduledAt != null) ...[
                                const SizedBox(height: 6),
                                Row(
                                  children: [
                                    Icon(Icons.schedule, size: 16, color: c.muted),
                                    const SizedBox(width: 6),
                                    Expanded(
                                      child: Text(
                                        formatDateTime(e.scheduledAt),
                                        style: TextStyle(color: c.muted),
                                      ),
                                    ),
                                  ],
                                ),
                              ],
                              if (e.isOnline) ...[
                                const SizedBox(height: 4),
                                Row(
                                  children: [
                                    Icon(Icons.timer_outlined, size: 16, color: c.muted),
                                    const SizedBox(width: 6),
                                    Text(
                                      e.durationMinutes != null
                                          ? '${e.durationMinutes} dəqiqə · tətbiqdə'
                                          : 'Tətbiqdə keçirilir',
                                      style: TextStyle(color: c.muted),
                                    ),
                                    const Spacer(),
                                    Text(
                                      'Zala keç',
                                      style: TextStyle(
                                        color: c.brand,
                                        fontWeight: FontWeight.w800,
                                        fontSize: 13,
                                      ),
                                    ),
                                    Icon(Icons.chevron_right_rounded, size: 18, color: c.brand),
                                  ],
                                ),
                              ] else ...[
                                if (place.isNotEmpty) ...[
                                  const SizedBox(height: 4),
                                  Row(
                                    children: [
                                      Icon(Icons.place_outlined, size: 16, color: c.muted),
                                      const SizedBox(width: 6),
                                      Expanded(
                                        child: Text(place, style: TextStyle(color: c.muted)),
                                      ),
                                    ],
                                  ),
                                ],
                                if (dist != null) ...[
                                  const SizedBox(height: 6),
                                  Text(
                                    '≈ ${dist.toStringAsFixed(1)} km məsafədə',
                                    style: TextStyle(
                                      color: c.info,
                                      fontWeight: FontWeight.w600,
                                      fontSize: 13,
                                    ),
                                  ),
                                ],
                              ],
                            ],
                          ),
                        ),
                      ),
                    ).animate().fadeIn(duration: 280.ms, delay: (40 * i).ms).slideY(begin: 0.06, end: 0);
                  },
                );
              },
              loading: () => const Center(child: CircularProgressIndicator()),
              error: (e, _) => Center(child: Text('Xəta: $e')),
            ),
          ),
        ],
      ),
    );
  }
}
