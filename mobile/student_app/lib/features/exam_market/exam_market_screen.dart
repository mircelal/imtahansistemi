import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:student_app/core/models.dart';
import 'package:student_app/core/repositories.dart';
import 'package:student_app/design/app_icons.dart';
import 'package:student_app/design/page_layout.dart';
import 'package:student_app/design/theme.dart';
import 'package:student_app/features/auth/auth_controller.dart';
import 'package:student_app/features/shell/main_shell.dart';
import 'package:student_app/features/shell/student_nav.dart';

final _marketQueryProvider = StateProvider.autoDispose<String>((ref) => '');

final marketplaceCoursesProvider =
    FutureProvider.autoDispose<List<MarketplaceCourse>>((ref) async {
  final settings = await ref.watch(publicSettingsProvider.future);
  if (!settings.courseExamB2cSalesEnabled) return const [];
  final profile = await ref.watch(profileProvider.future);
  final q = ref.watch(_marketQueryProvider).trim();
  final repo = ref.read(portalRepositoryProvider);
  if (q.isNotEmpty) {
    return repo.marketplaceCourses(q: q);
  }
  final regionId = profile.preferredRegionId;
  if (regionId == null) {
    return repo.marketplaceCourses();
  }
  final regional = await repo.marketplaceCourses(
    regionId: regionId,
    areaId: profile.preferredAreaId,
  );
  if (regional.isNotEmpty) return regional;
  return repo.marketplaceCourses();
});

class ExamMarketScreen extends ConsumerStatefulWidget {
  const ExamMarketScreen({super.key});

  @override
  ConsumerState<ExamMarketScreen> createState() => _ExamMarketScreenState();
}

class _ExamMarketScreenState extends ConsumerState<ExamMarketScreen> {
  final _search = TextEditingController();

  @override
  void dispose() {
    _search.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    final settings = ref.watch(publicSettingsProvider);
    final courses = ref.watch(marketplaceCoursesProvider);
    final profile = ref.watch(profileProvider);

    return Scaffold(
      appBar: studentAppBar(
        context,
        'Kurs imtahanları',
        actions: [
          IconButton(
            tooltip: 'Müraciətlərim',
            onPressed: () => context.push('$examMarketPath/applications'),
            icon: const Icon(AppIcons.tickets),
          ),
        ],
      ),
      body: settings.when(
        loading: () => const Center(child: CircularProgressIndicator()),
        error: (e, _) => Center(child: Text('$e')),
        data: (s) {
          if (!s.courseExamB2cSalesEnabled) {
            return const EmptyStatePanel(
              icon: Icons.lock_outline,
              title: 'Tezliklə',
              message: 'Kurs imtahan satışı hazırda aktiv deyil.',
            );
          }
          return Column(
            children: [
              Padding(
                padding: const EdgeInsets.fromLTRB(20, 4, 20, 10),
                child: TextField(
                  controller: _search,
                  textInputAction: TextInputAction.search,
                  decoration: InputDecoration(
                    hintText: 'Kurs adı ilə axtar (bütün ölkə)',
                    prefixIcon: const Icon(AppIcons.search, size: 20),
                    suffixIcon: _search.text.isEmpty
                        ? null
                        : IconButton(
                            icon: const Icon(AppIcons.close, size: 18),
                            onPressed: () {
                              _search.clear();
                              ref.read(_marketQueryProvider.notifier).state = '';
                            },
                          ),
                  ),
                  onChanged: (v) => ref.read(_marketQueryProvider.notifier).state = v,
                  onSubmitted: (v) => ref.read(_marketQueryProvider.notifier).state = v,
                ),
              ),
              Padding(
                padding: const EdgeInsets.fromLTRB(20, 0, 20, 8),
                child: Align(
                  alignment: Alignment.centerLeft,
                  child: profile.when(
                    data: (p) {
                      final q = ref.watch(_marketQueryProvider).trim();
                      if (q.isNotEmpty) {
                        return Text(
                          'Axtarış: «$q»',
                          style: TextStyle(color: c.muted, fontSize: 13),
                        );
                      }
                      if (p.preferredRegionId == null) {
                        return Text(
                          'Bütün aktiv kurslar (profilinizdə region seçsəniz, yaxın kurslar əvvəl çıxar)',
                          style: TextStyle(color: c.muted, fontSize: 13),
                        );
                      }
                      return Text(
                        'Regionunuza uyğun və aktiv kurslar',
                        style: TextStyle(color: c.muted, fontSize: 13),
                      );
                    },
                    loading: () => const SizedBox.shrink(),
                    error: (_, __) => const SizedBox.shrink(),
                  ),
                ),
              ),
              Expanded(
                child: courses.when(
                  loading: () => const Center(child: CircularProgressIndicator()),
                  error: (e, _) => Center(child: Text('$e')),
                  data: (list) {
                    if (list.isEmpty) {
                      return EmptyStatePanel(
                        icon: Icons.school_outlined,
                        title: 'Kurs tapılmadı',
                        message: ref.watch(_marketQueryProvider).trim().isEmpty
                            ? 'Bu regionda aktiv imtahan satışı olan kurs yoxdur.'
                            : 'Axtarışa uyğun kurs yoxdur.',
                      );
                    }
                    return RefreshIndicator(
                      onRefresh: () async => ref.invalidate(marketplaceCoursesProvider),
                      child: ListView.separated(
                        padding: const EdgeInsets.fromLTRB(20, 4, 20, 28),
                        itemCount: list.length,
                        separatorBuilder: (_, __) => const SizedBox(height: 8),
                        itemBuilder: (context, i) {
                          final course = list[i];
                          return Material(
                            color: c.card,
                            borderRadius: BorderRadius.circular(14),
                            child: InkWell(
                              borderRadius: BorderRadius.circular(14),
                              onTap: () => context.push(
                                '$examMarketPath/courses/${course.courseId}',
                              ),
                              child: Container(
                                padding: const EdgeInsets.fromLTRB(14, 12, 12, 12),
                                decoration: BoxDecoration(
                                  borderRadius: BorderRadius.circular(14),
                                  border: Border.all(color: c.line),
                                ),
                                child: Row(
                                  children: [
                                    Expanded(
                                      child: Column(
                                        crossAxisAlignment: CrossAxisAlignment.start,
                                        children: [
                                          Text(
                                            course.courseName,
                                            style: Theme.of(context)
                                                .textTheme
                                                .titleSmall
                                                ?.copyWith(color: c.ink),
                                          ),
                                          if (course.placeLabel.isNotEmpty) ...[
                                            const SizedBox(height: 4),
                                            Text(
                                              course.placeLabel,
                                              style: TextStyle(color: c.muted, fontSize: 13),
                                            ),
                                          ],
                                          const SizedBox(height: 4),
                                          Text(
                                            '${course.activeListingCount} aktiv imtahan',
                                            style: TextStyle(color: c.brand, fontSize: 12),
                                          ),
                                        ],
                                      ),
                                    ),
                                    Icon(AppIcons.chevronRight, color: c.muted, size: 18),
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
              ),
            ],
          );
        },
      ),
    );
  }
}
