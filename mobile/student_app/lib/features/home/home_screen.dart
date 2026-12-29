import 'package:flutter/material.dart';
import 'package:flutter_animate/flutter_animate.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:student_app/features/home/login_info.dart';
import 'package:student_app/features/home/my_rank_card.dart';
import 'package:go_router/go_router.dart';
import 'package:student_app/core/date_format.dart';
import 'package:student_app/core/models.dart';
import 'package:student_app/core/repositories.dart';
import 'package:cached_network_image/cached_network_image.dart';
import 'package:student_app/design/app_icons.dart';
import 'package:student_app/design/page_layout.dart';
import 'package:student_app/design/student_avatar.dart';
import 'package:student_app/design/theme.dart';
import 'package:student_app/features/home/feed_widgets.dart';
import 'package:student_app/features/notifications/notifications_screen.dart';
import 'package:student_app/features/shell/student_nav.dart';
import 'package:student_app/features/auth/auth_controller.dart';
import 'package:student_app/features/results/stats_widgets.dart';
import 'package:url_launcher/url_launcher.dart';

class HomeScreen extends ConsumerWidget {
  const HomeScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final c = AppPalette.of(context);
    final profile = ref.watch(profileProvider);
    final feed = ref.watch(homeFeedProvider);
    final user = ref.watch(authStateProvider).asData?.value;

    return RefreshIndicator(
      onRefresh: () async {
        ref.invalidate(profileProvider);
        ref.invalidate(homeFeedProvider);
      },
      child: CustomScrollView(
        physics: const AlwaysScrollableScrollPhysics(parent: BouncingScrollPhysics()),
        slivers: [
          SliverAppBar(
            pinned: true,
            title: const Text('Kabinet'),
            leading: IconButton(
              tooltip: 'Menyu',
              icon: Icon(AppIcons.menu, color: c.ink, size: 22),
              onPressed: () => studentShellScaffoldKey.currentState?.openDrawer(),
            ),
            actions: [
              Builder(
                builder: (context) {
                  final unread = ref.watch(unreadNotificationsProvider).asData?.value ?? 0;
                  return IconButton(
                    tooltip: 'Bildirişlər',
                    onPressed: () => context.push('/home/notifications'),
                    icon: Badge(
                      isLabelVisible: unread > 0,
                      label: Text(unread > 99 ? '99+' : '$unread'),
                      child: Icon(AppIcons.notifications, color: c.ink, size: 22),
                    ),
                  );
                },
              ),
              IconButton(
                onPressed: () => pushStudentProfile(context),
                icon: StudentAvatar(
                  radius: 16,
                  name: user?.fullName,
                  backgroundColor: c.brandSoft,
                ),
              ),
              const SizedBox(width: 8),
            ],
          ),
          SliverLayoutBuilder(
            builder: (context, constraints) {
              final hPad = (constraints.crossAxisExtent * 0.04).clamp(16.0, 28.0);
              return SliverPadding(
                padding: EdgeInsets.fromLTRB(hPad, 8, hPad, 40),
                sliver: SliverToBoxAdapter(
                  child: Align(
                    alignment: Alignment.topCenter,
                    child: ConstrainedBox(
                      constraints: const BoxConstraints(maxWidth: 720),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: [
                BrandHeroCard(
                  title: _greeting(user?.fullName),
                  subtitle: 'İmtahanları kəşf edin, bilet alın və nəticələrinizi izləyin.',
                  footer: (profile.asData?.value.workNumber ?? '').isEmpty
                      ? null
                      : LoginInfo(
                          fin: profile.asData!.value.finCode ?? user?.finCode,
                          workNumber: profile.asData!.value.workNumber!,
                          isPassword: profile.asData!.value.passwordIsWorkNumber,
                        ),
                ).animate().fadeIn().slideY(begin: 0.06, end: 0, curve: Curves.easeOutCubic),
                const SizedBox(height: 20),

                // Quick actions
                Row(
                  children: [
                    Expanded(
                      child: _QuickAction(
                        icon: AppIcons.mapFill,
                        label: 'Xəritə',
                        color: c.brand,
                        onTap: () => context.go('/map'),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: _QuickAction(
                        icon: AppIcons.place,
                        label: 'Yaxınımda',
                        color: c.info,
                        onTap: () {
                          ref.read(useNearMeProvider.notifier).state = true;
                          ref.read(nearMeEntryProvider.notifier).state = true;
                          context.go('/exams');
                        },
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: _QuickAction(
                        icon: AppIcons.ticketsFill,
                        label: 'Biletlər',
                        color: c.accent,
                        onTap: () => context.go('/tickets'),
                      ),
                    ),
                  ],
                ).animate().fadeIn(delay: 40.ms),

                if (profile.asData?.value case final p?)
                  Padding(
                    padding: const EdgeInsets.only(top: 20),
                    child: MyRankCard(
                      summaries: p.examSummaries,
                      season: ref.watch(seasonRatingProvider).asData?.value,
                      onOpen: (id) => context.go('/results/$id'),
                      onAll: () => context.go('/results'),
                    ),
                  ),

                // Personal snapshot
                profile.when(
                  data: (p) {
                    if (p.averagePercent == null && p.results.isEmpty) {
                      return const SizedBox(height: 8);
                    }
                    return Padding(
                      padding: const EdgeInsets.only(top: 20),
                      child: ResultsHeroHeader(
                        percent: p.averagePercent,
                        title: 'Ortalama',
                        band: p.performanceBand,
                        metrics: [
                          (label: 'Nəticə', value: '${p.results.length}'),
                          (label: 'Bilet', value: '${p.registrations.length}'),
                          (label: 'Cəhd', value: '${p.totalAttempts}'),
                        ],
                      ).animate().fadeIn(delay: 80.ms),
                    );
                  },
                  loading: () => const SizedBox.shrink(),
                  error: (_, _) => const SizedBox.shrink(),
                ),

                // Feed
                feed.when(
                  data: (f) => _FeedSections(feed: f),
                  loading: () => const Padding(
                    padding: EdgeInsets.symmetric(vertical: 40),
                    child: Center(child: CircularProgressIndicator()),
                  ),
                  error: (e, _) => Padding(
                    padding: const EdgeInsets.only(top: 24),
                    child: Text('Xəbərlər yüklənmədi', style: TextStyle(color: c.muted)),
                  ),
                ),

                // Next exams
                profile.when(
                  data: (p) {
                    final next = p.registrations
                        .where((r) => r.status == 'confirmed' && !r.hasResult)
                        .toList();
                    return Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        const SizedBox(height: 28),
                        _SectionHeader(
                          title: next.isEmpty ? 'Növbəti addım' : 'Növbəti imtahan',
                          action: 'Hamısı',
                          onAction: () => context.go(next.isEmpty ? '/exams' : '/tickets'),
                        ),
                        const SizedBox(height: 10),
                        if (next.isEmpty)
                          _SoftCard(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text('Hələ bilet yoxdur',
                                    style: TextStyle(fontWeight: FontWeight.w800, color: c.ink)),
                                const SizedBox(height: 6),
                                Text(
                                  'Açıq imtahanları xəritədən və ya siyahıdan seçin.',
                                  style: TextStyle(color: c.muted, height: 1.4),
                                ),
                                const SizedBox(height: 12),
                                FilledButton(
                                  onPressed: () => context.go('/exams'),
                                  child: const Text('İmtahanlara bax'),
                                ),
                              ],
                            ),
                          )
                        else
                          ...next.take(2).map(
                                (r) => Padding(
                                  padding: const EdgeInsets.only(bottom: 10),
                                  child: _NextExamTile(
                                    title: r.examTitle ?? r.ticketTitle,
                                    subtitle: [
                                      if (r.scheduledAt != null) formatDateTimeShort(r.scheduledAt),
                                      if (r.venueLabel != null) r.venueLabel!,
                                    ].join(' · '),
                                    onTap: () => context.go('/tickets'),
                                  ),
                                ),
                              ),
                      ],
                    );
                  },
                  loading: () => const SizedBox.shrink(),
                  error: (_, _) => const SizedBox.shrink(),
                ),
                        ],
                      ),
                    ),
                  ),
                ),
              );
            },
          ),
        ],
      ),
    );
  }

  String _greeting(String? fullName) {
    final hour = DateTime.now().hour;
    final part = hour < 12 ? 'Sabahınız xeyir' : (hour < 18 ? 'Günortanız xeyir' : 'Axşamınız xeyir');
    final first = (fullName ?? '').trim().split(' ').first;
    return first.isEmpty ? part : '$part, $first';
  }
}

class _FeedSections extends StatelessWidget {
  const _FeedSections({required this.feed});
  final HomeFeed feed;

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (feed.announcements.isNotEmpty) ...[
          const SizedBox(height: 28),
          _SectionHeader(title: 'Elanlar', trailing: '${feed.announcements.length}'),
          const SizedBox(height: 12),
          SizedBox(
            height: 178,
            child: ListView.separated(
              scrollDirection: Axis.horizontal,
              clipBehavior: Clip.none,
              itemCount: feed.announcements.length,
              separatorBuilder: (_, _) => const SizedBox(width: 12),
              itemBuilder: (context, i) {
                final post = feed.announcements[i];
                return _AnnouncementCard(
                  post: post,
                  onTap: () => pushStudentFeed(context, post.id),
                ).animate().fadeIn(delay: (40 * i).ms);
              },
            ),
          ),
        ],
        if (feed.promos.isNotEmpty) ...[
          const SizedBox(height: 28),
          _SectionHeader(title: 'Kampaniyalar', trailing: '${feed.promos.length}'),
          const SizedBox(height: 12),
          ...feed.promos.map(
            (p) => Padding(
              padding: const EdgeInsets.only(bottom: 10),
              child: _PromoBanner(
                post: p,
                onOpen: () => pushStudentFeed(context, p.id),
                onCta: () => _openCta(context, p),
              ),
            ),
          ),
        ],
        if (feed.posts.isNotEmpty) ...[
          const SizedBox(height: 28),
          _SectionHeader(title: 'Xəbərlər', trailing: '${feed.posts.length}'),
          const SizedBox(height: 14),
          _FeaturedNewsCard(
            post: feed.posts.first,
            onTap: () => pushStudentFeed(context, feed.posts.first.id),
          ).animate().fadeIn(duration: 280.ms),
          if (feed.posts.length > 1) ...[
            const SizedBox(height: 12),
            ...feed.posts.skip(1).toList().asMap().entries.map((e) {
              final post = e.value;
              return Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: _NewsRow(
                  post: post,
                  onTap: () => pushStudentFeed(context, post.id),
                ).animate().fadeIn(delay: (40 * e.key).ms),
              );
            }),
          ],
        ],
        if (feed.announcements.isEmpty && feed.promos.isEmpty && feed.posts.isEmpty)
          Padding(
            padding: const EdgeInsets.only(top: 28),
            child: Container(
              padding: const EdgeInsets.all(22),
              decoration: BoxDecoration(
                color: c.card,
                borderRadius: BorderRadius.circular(20),
                border: Border.all(color: c.line),
              ),
              child: Column(
                children: [
                  Icon(Icons.auto_stories_outlined, size: 36, color: c.brand.withValues(alpha: 0.7)),
                  const SizedBox(height: 12),
                  Text(
                    'Hələ xəbər yoxdur',
                    style: TextStyle(fontWeight: FontWeight.w800, fontSize: 16, color: c.ink),
                  ),
                  const SizedBox(height: 6),
                  Text(
                    'Yeni elan və xəbərlər burda görünəcək.',
                    textAlign: TextAlign.center,
                    style: TextStyle(color: c.muted, height: 1.4, fontSize: 13.5),
                  ),
                ],
              ),
            ),
          ),
      ],
    );
  }

  Future<void> _openCta(BuildContext context, ContentPost post) async {
    final url = post.ctaUrl?.trim() ?? '';
    if (url.isEmpty) {
      pushStudentFeed(context, post.id);
      return;
    }
    if (url.startsWith('/')) {
      context.go(url == '/' ? '/home' : url);
      return;
    }
    final uri = Uri.tryParse(url);
    if (uri != null) {
      await launchUrl(uri, mode: LaunchMode.externalApplication);
    }
  }
}

class _AnnouncementCard extends StatelessWidget {
  const _AnnouncementCard({required this.post, required this.onTap});
  final ContentPost post;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final excerpt = feedCardExcerpt(post, max: 72);
    return Material(
      color: Colors.transparent,
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(22),
        child: Ink(
          width: 268,
          padding: const EdgeInsets.fromLTRB(18, 16, 18, 14),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(22),
            gradient: LinearGradient(
              begin: Alignment.topLeft,
              end: Alignment.bottomRight,
              colors: isDark
                  ? [const Color(0xFF1A3F3C), const Color(0xFF0E1211)]
                  : [c.brandDark, c.brand],
            ),
            boxShadow: isDark
                ? null
                : [
                    BoxShadow(
                      color: c.brand.withValues(alpha: 0.2),
                      blurRadius: 20,
                      offset: const Offset(0, 10),
                    ),
                  ],
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Container(
                    padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 4),
                    decoration: BoxDecoration(
                      color: Colors.white.withValues(alpha: 0.16),
                      borderRadius: BorderRadius.circular(999),
                    ),
                    child: Text(
                      (post.badge ?? 'Elan').toUpperCase(),
                      style: TextStyle(
                        color: Colors.white.withValues(alpha: 0.95),
                        fontSize: 10.5,
                        fontWeight: FontWeight.w800,
                        letterSpacing: 0.6,
                      ),
                    ),
                  ),
                  const Spacer(),
                  Icon(Icons.arrow_outward_rounded, size: 16, color: Colors.white.withValues(alpha: 0.7)),
                ],
              ),
              const Spacer(),
              Text(
                post.title,
                maxLines: 3,
                overflow: TextOverflow.ellipsis,
                style: const TextStyle(
                  color: Colors.white,
                  fontWeight: FontWeight.w800,
                  fontSize: 17.5,
                  height: 1.22,
                  letterSpacing: -0.35,
                ),
              ),
              if (excerpt.isNotEmpty) ...[
                const SizedBox(height: 6),
                Text(
                  excerpt,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(
                    color: Colors.white.withValues(alpha: 0.78),
                    fontSize: 12.5,
                    height: 1.35,
                  ),
                ),
              ],
              const SizedBox(height: 10),
              FeedEngageMeta(post: post, light: true, compact: true),
            ],
          ),
        ),
      ),
    );
  }
}

class _PromoBanner extends StatelessWidget {
  const _PromoBanner({required this.post, required this.onOpen, required this.onCta});
  final ContentPost post;
  final VoidCallback onOpen;
  final VoidCallback onCta;

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    final hasCta = (post.ctaUrl ?? '').trim().isNotEmpty || (post.ctaLabel ?? '').trim().isNotEmpty;
    return Material(
      color: c.card,
      borderRadius: BorderRadius.circular(18),
      child: InkWell(
        onTap: onOpen,
        borderRadius: BorderRadius.circular(18),
        child: Ink(
          padding: const EdgeInsets.fromLTRB(14, 14, 12, 14),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(18),
            border: Border.all(color: c.line),
            gradient: LinearGradient(
              begin: Alignment.centerLeft,
              end: Alignment.centerRight,
              colors: [
                c.accentSoft.withValues(alpha: 0.65),
                c.card,
              ],
            ),
          ),
          child: Row(
            children: [
              Container(
                width: 46,
                height: 46,
                decoration: BoxDecoration(
                  color: c.accent.withValues(alpha: 0.18),
                  borderRadius: BorderRadius.circular(13),
                ),
                child: Icon(Icons.local_offer_rounded, color: c.warning, size: 22),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      (post.badge ?? 'Kampaniya').toUpperCase(),
                      style: TextStyle(
                        fontSize: 10,
                        fontWeight: FontWeight.w800,
                        letterSpacing: 0.75,
                        color: c.warning,
                      ),
                    ),
                    const SizedBox(height: 3),
                    Text(
                      post.title,
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(
                        fontWeight: FontWeight.w800,
                        color: c.ink,
                        fontSize: 15,
                        height: 1.25,
                        letterSpacing: -0.2,
                      ),
                    ),
                    if ((post.summary ?? '').isNotEmpty) ...[
                      const SizedBox(height: 3),
                      Text(
                        post.summary!,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: TextStyle(color: c.muted, fontSize: 12.5, height: 1.3),
                      ),
                    ],
                  ],
                ),
              ),
              const SizedBox(width: 8),
              if (hasCta)
                FilledButton(
                  onPressed: onCta,
                  style: FilledButton.styleFrom(
                    minimumSize: const Size(0, 36),
                    padding: const EdgeInsets.symmetric(horizontal: 12),
                    backgroundColor: c.brand,
                    foregroundColor: c.onBrand,
                    textStyle: const TextStyle(fontWeight: FontWeight.w800, fontSize: 12.5),
                  ),
                  child: Text(post.ctaLabel?.trim().isNotEmpty == true ? post.ctaLabel! : 'Keç'),
                )
              else
                Icon(Icons.chevron_right_rounded, color: c.muted),
            ],
          ),
        ),
      ),
    );
  }
}

class _FeaturedNewsCard extends StatelessWidget {
  const _FeaturedNewsCard({required this.post, required this.onTap});
  final ContentPost post;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final cover = (post.coverImageUrl ?? '').trim();
    final excerpt = feedCardExcerpt(post, max: 110);
    return Material(
      color: Colors.transparent,
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(24),
        child: Ink(
          height: 300,
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(24),
            boxShadow: isDark
                ? null
                : [
                    BoxShadow(
                      color: Colors.black.withValues(alpha: 0.1),
                      blurRadius: 26,
                      offset: const Offset(0, 12),
                    ),
                  ],
          ),
          child: ClipRRect(
            borderRadius: BorderRadius.circular(24),
            child: Stack(
              fit: StackFit.expand,
              children: [
                if (cover.isNotEmpty)
                  CachedNetworkImage(
                    imageUrl: cover,
                    fit: BoxFit.cover,
                    placeholder: (_, _) => feedHeroPaint(post.id, c, isDark),
                    errorWidget: (_, _, _) => feedHeroPaint(post.id, c, isDark),
                  )
                else
                  feedHeroPaint(post.id, c, isDark),
                DecoratedBox(
                  decoration: BoxDecoration(
                    gradient: LinearGradient(
                      begin: Alignment.topCenter,
                      end: Alignment.bottomCenter,
                      stops: const [0.0, 0.35, 1.0],
                      colors: [
                        Colors.black.withValues(alpha: 0.12),
                        Colors.black.withValues(alpha: 0.2),
                        Colors.black.withValues(alpha: 0.78),
                      ],
                    ),
                  ),
                ),
                Padding(
                  padding: const EdgeInsets.fromLTRB(18, 16, 18, 16),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      FeedMetaLine(post: post, light: true, showEngage: false),
                      const Spacer(),
                      Text(
                        post.title,
                        maxLines: 3,
                        overflow: TextOverflow.ellipsis,
                        style: const TextStyle(
                          color: Colors.white,
                          fontWeight: FontWeight.w800,
                          fontSize: 25,
                          height: 1.14,
                          letterSpacing: -0.65,
                        ),
                      ),
                      if (excerpt.isNotEmpty) ...[
                        const SizedBox(height: 8),
                        Text(
                          excerpt,
                          maxLines: 2,
                          overflow: TextOverflow.ellipsis,
                          style: TextStyle(
                            color: Colors.white.withValues(alpha: 0.84),
                            fontSize: 14,
                            height: 1.38,
                            fontWeight: FontWeight.w400,
                          ),
                        ),
                      ],
                      const SizedBox(height: 14),
                      Row(
                        children: [
                          FeedEngageMeta(post: post, light: true),
                          const Spacer(),
                          Container(
                            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 7),
                            decoration: BoxDecoration(
                              color: Colors.white.withValues(alpha: 0.16),
                              borderRadius: BorderRadius.circular(999),
                              border: Border.all(color: Colors.white.withValues(alpha: 0.22)),
                            ),
                            child: const Row(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                Text(
                                  'Oxu',
                                  style: TextStyle(
                                    color: Colors.white,
                                    fontWeight: FontWeight.w800,
                                    fontSize: 12.5,
                                  ),
                                ),
                                SizedBox(width: 4),
                                Icon(Icons.arrow_forward_rounded, size: 14, color: Colors.white),
                              ],
                            ),
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _NewsRow extends StatelessWidget {
  const _NewsRow({required this.post, required this.onTap});
  final ContentPost post;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    final excerpt = feedCardExcerpt(post, max: 88);
    return Material(
      color: c.card,
      borderRadius: BorderRadius.circular(18),
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(18),
        child: Ink(
          padding: const EdgeInsets.all(12),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(18),
            border: Border.all(color: c.line),
          ),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(
                child: Padding(
                  padding: const EdgeInsets.fromLTRB(4, 2, 0, 2),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      FeedMetaLine(post: post, showEngage: false),
                      const SizedBox(height: 7),
                      Text(
                        post.title,
                        maxLines: 3,
                        overflow: TextOverflow.ellipsis,
                        style: TextStyle(
                          fontWeight: FontWeight.w800,
                          color: c.ink,
                          fontSize: 16.5,
                          height: 1.28,
                          letterSpacing: -0.35,
                        ),
                      ),
                      if (excerpt.isNotEmpty) ...[
                        const SizedBox(height: 5),
                        Text(
                          excerpt,
                          maxLines: 2,
                          overflow: TextOverflow.ellipsis,
                          style: TextStyle(
                            color: c.muted,
                            fontSize: 13,
                            height: 1.35,
                          ),
                        ),
                      ],
                      const SizedBox(height: 10),
                      FeedEngageMeta(post: post, compact: true),
                    ],
                  ),
                ),
              ),
              const SizedBox(width: 12),
              FeedCoverThumb(post: post, width: 96, height: 96, radius: 14),
            ],
          ),
        ),
      ),
    );
  }
}

class _SectionHeader extends StatelessWidget {
  const _SectionHeader({required this.title, this.action, this.onAction, this.trailing});
  final String title;
  final String? action;
  final VoidCallback? onAction;
  final String? trailing;

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    return Row(
      children: [
        Text(
          title,
          style: Theme.of(context).textTheme.titleMedium?.copyWith(
                fontWeight: FontWeight.w800,
                letterSpacing: -0.35,
                fontSize: 19,
              ),
        ),
        if (trailing != null) ...[
          const SizedBox(width: 8),
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 2),
            decoration: BoxDecoration(
              color: c.brandSoft,
              borderRadius: BorderRadius.circular(999),
            ),
            child: Text(
              trailing!,
              style: TextStyle(
                fontSize: 11.5,
                fontWeight: FontWeight.w800,
                color: c.onSoft,
              ),
            ),
          ),
        ],
        const Spacer(),
        if (action != null)
          TextButton(
            onPressed: onAction,
            child: Text(action!, style: TextStyle(fontWeight: FontWeight.w700, color: c.brand)),
          ),
      ],
    );
  }
}

class _SoftCard extends StatelessWidget {
  const _SoftCard({required this.child});
  final Widget child;

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    return Container(
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(
        color: c.card,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: c.line),
      ),
      child: child,
    );
  }
}

class _QuickAction extends StatelessWidget {
  const _QuickAction({required this.icon, required this.label, required this.color, required this.onTap});
  final IconData icon;
  final String label;
  final Color color;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return Material(
      color: color.withValues(alpha: 0.1),
      borderRadius: BorderRadius.circular(16),
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(16),
        child: Padding(
          padding: const EdgeInsets.symmetric(vertical: 14, horizontal: 8),
          child: Column(
            children: [
              Icon(icon, color: color),
              const SizedBox(height: 6),
              Text(
                label,
                textAlign: TextAlign.center,
                style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: color),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _NextExamTile extends StatelessWidget {
  const _NextExamTile({required this.title, required this.subtitle, required this.onTap});
  final String title;
  final String subtitle;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    return ListTile(
      onTap: onTap,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(16),
        side: BorderSide(color: c.line),
      ),
      tileColor: c.card,
      leading: CircleAvatar(
        backgroundColor: c.brandSoft,
        child: Icon(Icons.event_available, color: c.brand),
      ),
      title: Text(title, style: TextStyle(fontWeight: FontWeight.w700, color: c.ink)),
      subtitle: Text(subtitle, style: TextStyle(color: c.muted)),
      trailing: Icon(Icons.chevron_right, color: c.muted),
    );
  }
}
