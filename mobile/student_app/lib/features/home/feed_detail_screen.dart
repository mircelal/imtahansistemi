import 'package:cached_network_image/cached_network_image.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:share_plus/share_plus.dart';
import 'package:student_app/core/api_errors.dart';
import 'package:student_app/core/date_format.dart';
import 'package:student_app/core/models.dart';
import 'package:student_app/core/repositories.dart';
import 'package:student_app/design/theme.dart';
import 'package:student_app/features/home/feed_format.dart';
import 'package:student_app/features/home/feed_html.dart';
import 'package:student_app/features/shell/student_nav.dart';
import 'package:url_launcher/url_launcher.dart';

final _feedDetailProvider = FutureProvider.autoDispose.family<ContentPost, int>((ref, id) {
  return ref.read(portalRepositoryProvider).feedDetail(id);
});

final _feedCommentsProvider =
    FutureProvider.autoDispose.family<List<ContentComment>, int>((ref, id) {
  return ref.read(portalRepositoryProvider).feedComments(id);
});

class FeedDetailScreen extends ConsumerStatefulWidget {
  const FeedDetailScreen({super.key, required this.postId});
  final int postId;

  @override
  ConsumerState<FeedDetailScreen> createState() => _FeedDetailScreenState();
}

class _FeedDetailScreenState extends ConsumerState<FeedDetailScreen> {
  final _commentCtrl = TextEditingController();
  final _commentFocus = FocusNode();
  final _scrollCtrl = ScrollController();
  final _commentsKey = GlobalKey();
  bool _sending = false;
  bool _liking = false;
  ContentPost? _localPost;
  ContentComment? _replyTo;

  @override
  void dispose() {
    _commentCtrl.dispose();
    _commentFocus.dispose();
    _scrollCtrl.dispose();
    super.dispose();
  }

  Future<void> _toggleLike(ContentPost post) async {
    if (_liking) return;
    setState(() => _liking = true);
    HapticFeedback.selectionClick();
    try {
      final r = await ref.read(portalRepositoryProvider).toggleFeedLike(post.id);
      setState(() {
        _localPost = (_localPost ?? post).copyWith(
          likesCount: r.likesCount,
          likedByMe: r.likedByMe,
        );
      });
      ref.invalidate(homeFeedProvider);
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(apiErrorMessage(e))),
        );
      }
    } finally {
      if (mounted) setState(() => _liking = false);
    }
  }

  void _startReply(ContentComment comment) {
    setState(() => _replyTo = comment);
    _commentFocus.requestFocus();
    HapticFeedback.selectionClick();
  }

  void _cancelReply() {
    setState(() => _replyTo = null);
  }

  Future<void> _sendComment() async {
    final text = _commentCtrl.text.trim();
    if (text.isEmpty || _sending) return;
    setState(() => _sending = true);
    final parentId = _replyTo?.id;
    try {
      await ref.read(portalRepositoryProvider).postFeedComment(
            widget.postId,
            text,
            parentId: parentId,
          );
      _commentCtrl.clear();
      _commentFocus.unfocus();
      setState(() => _replyTo = null);
      ref.invalidate(_feedCommentsProvider(widget.postId));
      final cur = _localPost;
      if (cur != null) {
        setState(() => _localPost = cur.copyWith(commentsCount: cur.commentsCount + 1));
      }
      ref.invalidate(homeFeedProvider);
      HapticFeedback.lightImpact();
      WidgetsBinding.instance.addPostFrameCallback((_) => _scrollToComments());
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(apiErrorMessage(e))),
        );
      }
    } finally {
      if (mounted) setState(() => _sending = false);
    }
  }

  Future<void> _deleteComment(ContentComment c) async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Şərhi sil'),
        content: const Text('Bu şərh silinsin?'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Ləğv')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Sil')),
        ],
      ),
    );
    if (ok != true) return;
    try {
      await ref.read(portalRepositoryProvider).deleteFeedComment(c.id);
      ref.invalidate(_feedCommentsProvider(widget.postId));
      ref.invalidate(_feedDetailProvider(widget.postId));
      setState(() => _localPost = null);
      ref.invalidate(homeFeedProvider);
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(apiErrorMessage(e))),
        );
      }
    }
  }

  void _scrollToComments() {
    final ctx = _commentsKey.currentContext;
    if (ctx != null) {
      Scrollable.ensureVisible(
        ctx,
        duration: const Duration(milliseconds: 320),
        curve: Curves.easeOutCubic,
        alignment: 0.08,
      );
    }
    _commentFocus.requestFocus();
  }

  Future<void> _share(ContentPost post) async {
    final buf = StringBuffer(post.title);
    if ((post.summary ?? '').trim().isNotEmpty) {
      buf.write('\n\n${post.summary!.trim()}');
    }
    await SharePlus.instance.share(ShareParams(text: buf.toString()));
  }

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final asyncPost = ref.watch(_feedDetailProvider(widget.postId));
    final asyncComments = ref.watch(_feedCommentsProvider(widget.postId));
    return asyncPost.when(
      loading: () => Scaffold(
        backgroundColor: c.surface,
        appBar: studentDetailAppBar(context, 'Xəbər'),
        body: const Center(child: CircularProgressIndicator()),
      ),
      error: (_, __) => Scaffold(
        backgroundColor: c.surface,
        appBar: studentDetailAppBar(context, 'Xəbər'),
        body: Center(child: Text('Xəbər tapılmadı', style: TextStyle(color: c.muted))),
      ),
      data: (remote) {
        if (_localPost == null || _localPost!.id != remote.id) {
          WidgetsBinding.instance.addPostFrameCallback((_) {
            if (mounted && (_localPost == null || _localPost!.id != remote.id)) {
              setState(() => _localPost = remote);
            }
          });
        }
        final post = _localPost ?? remote;
        final cover = (post.coverImageUrl ?? '').trim();
        final heroColors = _heroColors(post.id, c, isDark);
        final rel = feedRelativeTime(post.publishedAt);
        final dateLine = post.publishedAt == null
            ? ''
            : [
                if (rel.isNotEmpty) rel,
                formatDateTime(post.publishedAt),
              ].join(' · ');

        return Scaffold(
          backgroundColor: c.surface,
          body: Column(
            children: [
              Expanded(
                child: CustomScrollView(
                  controller: _scrollCtrl,
                  physics: const BouncingScrollPhysics(),
                  slivers: [
                    SliverAppBar(
                      pinned: true,
                      stretch: true,
                      expandedHeight: cover.isNotEmpty ? 248 : 168,
                      backgroundColor: c.surface,
                      foregroundColor: c.ink,
                      automaticallyImplyLeading: false,
                      leading: IconButton(
                        tooltip: 'Geri',
                        icon: Icon(Icons.arrow_back_ios_new_rounded, size: 18, color: c.ink),
                        onPressed: () {
                          if (context.canPop()) {
                            context.pop();
                          } else {
                            context.go('/home');
                          }
                        },
                      ),
                      actions: [
                        IconButton(
                          tooltip: 'Paylaş',
                          onPressed: () => _share(post),
                          icon: Icon(Icons.ios_share_rounded, color: c.ink, size: 20),
                        ),
                      ],
                      title: Text(
                        post.badge ?? 'Xəbər',
                        style: TextStyle(
                          fontSize: 15,
                          fontWeight: FontWeight.w700,
                          color: c.ink,
                          letterSpacing: -0.2,
                        ),
                      ),
                      flexibleSpace: FlexibleSpaceBar(
                        stretchModes: const [StretchMode.zoomBackground],
                        background: cover.isNotEmpty
                            ? Stack(
                                fit: StackFit.expand,
                                children: [
                                  CachedNetworkImage(
                                    imageUrl: cover,
                                    fit: BoxFit.cover,
                                    placeholder: (_, __) => _HeroGradient(colors: heroColors),
                                    errorWidget: (_, __, ___) => _HeroGradient(colors: heroColors),
                                  ),
                                  DecoratedBox(
                                    decoration: BoxDecoration(
                                      gradient: LinearGradient(
                                        begin: Alignment.topCenter,
                                        end: Alignment.bottomCenter,
                                        colors: [
                                          Colors.black.withValues(alpha: 0.18),
                                          Colors.black.withValues(alpha: 0.52),
                                        ],
                                      ),
                                    ),
                                  ),
                                ],
                              )
                            : _HeroGradient(colors: heroColors),
                      ),
                    ),
                    SliverToBoxAdapter(
                      child: Padding(
                        padding: const EdgeInsets.fromLTRB(22, 22, 22, 0),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Row(
                              children: [
                                if ((post.badge ?? '').isNotEmpty)
                                  Container(
                                    padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
                                    decoration: BoxDecoration(
                                      color: c.brandSoft,
                                      borderRadius: BorderRadius.circular(8),
                                    ),
                                    child: Text(
                                      post.badge!.toUpperCase(),
                                      style: TextStyle(
                                        fontSize: 11,
                                        fontWeight: FontWeight.w800,
                                        letterSpacing: 0.85,
                                        color: c.brand,
                                      ),
                                    ),
                                  ),
                                if (post.isPinned) ...[
                                  const SizedBox(width: 8),
                                  Container(
                                    padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                                    decoration: BoxDecoration(
                                      color: c.accentSoft,
                                      borderRadius: BorderRadius.circular(8),
                                    ),
                                    child: Row(
                                      mainAxisSize: MainAxisSize.min,
                                      children: [
                                        Icon(Icons.push_pin_rounded, size: 12, color: c.warning),
                                        const SizedBox(width: 4),
                                        Text(
                                          'Sabit',
                                          style: TextStyle(
                                            fontSize: 11,
                                            fontWeight: FontWeight.w700,
                                            color: c.warning,
                                          ),
                                        ),
                                      ],
                                    ),
                                  ),
                                ],
                              ],
                            ),
                            const SizedBox(height: 14),
                            Text(
                              post.title,
                              style: Theme.of(context).textTheme.headlineMedium?.copyWith(
                                    fontWeight: FontWeight.w800,
                                    letterSpacing: -0.85,
                                    height: 1.18,
                                    color: c.ink,
                                    fontSize: 28,
                                  ),
                            ),
                            if (dateLine.isNotEmpty) ...[
                              const SizedBox(height: 10),
                              Text(
                                dateLine,
                                style: TextStyle(
                                  color: c.muted,
                                  fontSize: 13,
                                  fontWeight: FontWeight.w500,
                                  letterSpacing: -0.1,
                                ),
                              ),
                            ],
                            if ((post.summary ?? '').isNotEmpty) ...[
                              const SizedBox(height: 16),
                              Text(
                                post.summary!,
                                style: TextStyle(
                                  color: c.ink.withValues(alpha: 0.78),
                                  fontSize: 17.5,
                                  height: 1.45,
                                  fontWeight: FontWeight.w500,
                                  letterSpacing: -0.2,
                                ),
                              ),
                            ],
                            const SizedBox(height: 22),
                            _EngageBar(
                              likes: post.likesCount,
                              comments: post.commentsCount,
                              liked: post.likedByMe,
                              busy: _liking,
                              onLike: () => _toggleLike(post),
                              onComment: _scrollToComments,
                              onShare: () => _share(post),
                            ),
                            const SizedBox(height: 24),
                            Divider(color: c.line, height: 1),
                            const SizedBox(height: 22),
                            FeedHtmlBody(
                              html: post.body,
                              plainFallback: post.summary,
                            ),
                            if ((post.ctaLabel ?? '').isNotEmpty) ...[
                              const SizedBox(height: 28),
                              SizedBox(
                                width: double.infinity,
                                child: FilledButton(
                                  onPressed: () => _openCta(context, post),
                                  child: Text(post.ctaLabel!),
                                ),
                              ),
                            ],
                            const SizedBox(height: 36),
                            KeyedSubtree(
                              key: _commentsKey,
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Row(
                                    children: [
                                      Text(
                                        'Şərhlər',
                                        style: TextStyle(
                                          fontSize: 20,
                                          fontWeight: FontWeight.w800,
                                          letterSpacing: -0.4,
                                          color: c.ink,
                                        ),
                                      ),
                                      const SizedBox(width: 8),
                                      Container(
                                        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                                        decoration: BoxDecoration(
                                          color: c.brandSoft,
                                          borderRadius: BorderRadius.circular(999),
                                        ),
                                        child: Text(
                                          '${post.commentsCount}',
                                          style: TextStyle(
                                            fontSize: 12,
                                            fontWeight: FontWeight.w800,
                                            color: c.onSoft,
                                          ),
                                        ),
                                      ),
                                    ],
                                  ),
                                  const SizedBox(height: 4),
                                  Text(
                                    post.commentsCount == 0
                                        ? 'İlk fikri siz yazın'
                                        : feedCountLabel(
                                            post.commentsCount,
                                            singular: 'şərh',
                                            plural: 'şərh',
                                          ),
                                    style: TextStyle(color: c.muted, fontSize: 13),
                                  ),
                                ],
                              ),
                            ),
                            const SizedBox(height: 16),
                          ],
                        ),
                      ),
                    ),
                    asyncComments.when(
                      loading: () => const SliverToBoxAdapter(
                        child: Padding(
                          padding: EdgeInsets.all(32),
                          child: Center(child: CircularProgressIndicator()),
                        ),
                      ),
                      error: (_, __) => SliverToBoxAdapter(
                        child: Padding(
                          padding: const EdgeInsets.all(22),
                          child: Text('Şərhlər yüklənmədi', style: TextStyle(color: c.muted)),
                        ),
                      ),
                      data: (comments) {
                        if (comments.isEmpty) {
                          return _EmptyComments(c: c);
                        }
                        return _CommentList(
                          comments: comments,
                          onDelete: _deleteComment,
                          onReply: _startReply,
                        );
                      },
                    ),
                    const SliverToBoxAdapter(child: SizedBox(height: 24)),
                  ],
                ),
              ),
              _CommentComposer(
                controller: _commentCtrl,
                focusNode: _commentFocus,
                sending: _sending,
                onSend: _sendComment,
                replyTo: _replyTo,
                onCancelReply: _cancelReply,
              ),
            ],
          ),
        );
      },
    );
  }

  List<Color> _heroColors(int id, AppPalette c, bool isDark) {
    final palettes = isDark
        ? [
            [const Color(0xFF1A3F3C), const Color(0xFF0E1211)],
            [const Color(0xFF2A2F45), const Color(0xFF12141C)],
            [const Color(0xFF3A2A18), const Color(0xFF141210)],
          ]
        : [
            [c.brandDark, c.brand],
            [const Color(0xFF1E3A5F), const Color(0xFF2E5A8F)],
            [const Color(0xFF5C3D1E), const Color(0xFF8A5A28)],
          ];
    return palettes[id % palettes.length];
  }

  Future<void> _openCta(BuildContext context, ContentPost post) async {
    final url = (post.ctaUrl ?? '').trim();
    if (url.startsWith('/')) {
      if (context.mounted) context.go(url == '/' ? '/home' : url);
      return;
    }
    final uri = Uri.tryParse(url);
    if (uri != null) {
      await launchUrl(uri, mode: LaunchMode.externalApplication);
    }
  }
}

class _EmptyComments extends StatelessWidget {
  const _EmptyComments({required this.c});
  final AppPalette c;

  @override
  Widget build(BuildContext context) {
    return SliverToBoxAdapter(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(22, 0, 22, 24),
        child: Container(
          padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 22),
          decoration: BoxDecoration(
            color: c.card,
            borderRadius: BorderRadius.circular(18),
            border: Border.all(color: c.line),
          ),
          child: Column(
            children: [
              Icon(Icons.forum_outlined, size: 28, color: c.brand.withValues(alpha: 0.7)),
              const SizedBox(height: 10),
              Text(
                'Hələ şərh yoxdur',
                style: TextStyle(fontWeight: FontWeight.w800, color: c.ink, fontSize: 15),
              ),
              const SizedBox(height: 4),
              Text(
                'Fikrinizi yazın və bir-birinizə cavab verərək müzakirə edin.',
                textAlign: TextAlign.center,
                style: TextStyle(color: c.muted, height: 1.4, fontSize: 13.5),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _CommentThread {
  _CommentThread({required this.root, required this.replies});
  final ContentComment root;
  final List<ContentComment> replies;
}

List<_CommentThread> _buildCommentThreads(List<ContentComment> flat) {
  final roots = <ContentComment>[];
  final byParent = <int, List<ContentComment>>{};
  for (final c in flat) {
    if (c.parentId == null) {
      roots.add(c);
    } else {
      byParent.putIfAbsent(c.parentId!, () => []).add(c);
    }
  }
  // Newest roots first; replies chronological
  roots.sort((a, b) => b.createdAt.compareTo(a.createdAt));
  return roots.map((r) {
    final replies = List<ContentComment>.from(byParent[r.id] ?? const []);
    replies.sort((a, b) => a.createdAt.compareTo(b.createdAt));
    return _CommentThread(root: r, replies: replies);
  }).toList();
}

class _CommentList extends StatelessWidget {
  const _CommentList({
    required this.comments,
    required this.onDelete,
    required this.onReply,
  });
  final List<ContentComment> comments;
  final Future<void> Function(ContentComment) onDelete;
  final void Function(ContentComment) onReply;

  @override
  Widget build(BuildContext context) {
    final threads = _buildCommentThreads(comments);
    return SliverPadding(
      padding: const EdgeInsets.fromLTRB(22, 0, 22, 12),
      sliver: SliverList.separated(
        itemCount: threads.length,
        separatorBuilder: (_, __) => const SizedBox(height: 12),
        itemBuilder: (context, i) {
          final t = threads[i];
          return _CommentThreadCard(
            thread: t,
            onDelete: onDelete,
            onReply: onReply,
          );
        },
      ),
    );
  }
}

class _CommentThreadCard extends StatelessWidget {
  const _CommentThreadCard({
    required this.thread,
    required this.onDelete,
    required this.onReply,
  });

  final _CommentThread thread;
  final Future<void> Function(ContentComment) onDelete;
  final void Function(ContentComment) onReply;

  String _time(DateTime at) {
    final rel = feedRelativeTime(at);
    if (rel.isNotEmpty) return rel;
    return formatDayMonth(at);
  }

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    return Container(
      decoration: BoxDecoration(
        color: c.card,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: c.line),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          _CommentTile(
            comment: thread.root,
            timeLabel: _time(thread.root.createdAt),
            depth: 0,
            onDelete: thread.root.isMine ? () => onDelete(thread.root) : null,
            onReply: () => onReply(thread.root),
          ),
          if (thread.replies.isNotEmpty)
            Container(
              margin: const EdgeInsets.fromLTRB(14, 0, 14, 12),
              padding: const EdgeInsets.only(left: 12),
              decoration: BoxDecoration(
                border: Border(left: BorderSide(color: c.brand.withValues(alpha: 0.28), width: 2.5)),
              ),
              child: Column(
                children: [
                  for (var i = 0; i < thread.replies.length; i++) ...[
                    if (i > 0) Divider(height: 1, color: c.line.withValues(alpha: 0.7)),
                    _CommentTile(
                      comment: thread.replies[i],
                      timeLabel: _time(thread.replies[i].createdAt),
                      depth: 1,
                      onDelete: thread.replies[i].isMine
                          ? () => onDelete(thread.replies[i])
                          : null,
                      onReply: () => onReply(thread.replies[i]),
                    ),
                  ],
                ],
              ),
            ),
        ],
      ),
    );
  }
}

class _HeroGradient extends StatelessWidget {
  const _HeroGradient({required this.colors});
  final List<Color> colors;

  @override
  Widget build(BuildContext context) {
    return DecoratedBox(
      decoration: BoxDecoration(
        gradient: LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: colors,
        ),
      ),
      child: Center(
        child: Icon(
          Icons.newspaper_rounded,
          size: 64,
          color: Colors.white.withValues(alpha: 0.22),
        ),
      ),
    );
  }
}

class _EngageBar extends StatelessWidget {
  const _EngageBar({
    required this.likes,
    required this.comments,
    required this.liked,
    required this.busy,
    required this.onLike,
    required this.onComment,
    required this.onShare,
  });

  final int likes;
  final int comments;
  final bool liked;
  final bool busy;
  final VoidCallback onLike;
  final VoidCallback onComment;
  final VoidCallback onShare;

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    return Container(
      padding: const EdgeInsets.all(6),
      decoration: BoxDecoration(
        color: c.card,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: c.line),
      ),
      child: Row(
        children: [
          Expanded(
            child: _EngageChip(
              icon: liked ? Icons.favorite_rounded : Icons.favorite_border_rounded,
              label: likes > 0 ? '$likes' : 'Bəyən',
              active: liked,
              color: liked ? const Color(0xFFE11D48) : c.ink,
              onTap: busy ? null : onLike,
            ),
          ),
          Expanded(
            child: _EngageChip(
              icon: Icons.chat_bubble_outline_rounded,
              label: comments > 0 ? '$comments' : 'Şərh',
              active: false,
              color: c.ink,
              onTap: onComment,
            ),
          ),
          Expanded(
            child: _EngageChip(
              icon: Icons.ios_share_rounded,
              label: 'Paylaş',
              active: false,
              color: c.ink,
              onTap: onShare,
            ),
          ),
        ],
      ),
    );
  }
}

class _EngageChip extends StatelessWidget {
  const _EngageChip({
    required this.icon,
    required this.label,
    required this.active,
    required this.color,
    required this.onTap,
  });

  final IconData icon;
  final String label;
  final bool active;
  final Color color;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    return Material(
      color: active ? color.withValues(alpha: 0.1) : Colors.transparent,
      borderRadius: BorderRadius.circular(12),
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(12),
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 11),
          child: Row(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Icon(icon, size: 20, color: color),
              const SizedBox(width: 6),
              Flexible(
                child: Text(
                  label,
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(
                    fontWeight: FontWeight.w700,
                    fontSize: 13.5,
                    color: color,
                    letterSpacing: -0.1,
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _CommentTile extends StatelessWidget {
  const _CommentTile({
    required this.comment,
    required this.timeLabel,
    required this.depth,
    this.onDelete,
    this.onReply,
  });

  final ContentComment comment;
  final String timeLabel;
  final int depth;
  final VoidCallback? onDelete;
  final VoidCallback? onReply;

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    final initial = comment.authorName.trim().isNotEmpty
        ? comment.authorName.trim()[0].toUpperCase()
        : '?';
    final avatarR = depth == 0 ? 18.0 : 15.0;
    return Padding(
      padding: EdgeInsets.fromLTRB(depth == 0 ? 14 : 4, 12, 10, depth == 0 && comment.replyCount == 0 ? 12 : 10),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          CircleAvatar(
            radius: avatarR,
            backgroundColor: c.brandSoft,
            child: Text(
              initial,
              style: TextStyle(
                color: c.brand,
                fontWeight: FontWeight.w800,
                fontSize: depth == 0 ? 14 : 12,
              ),
            ),
          ),
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Expanded(
                      child: Row(
                        children: [
                          Flexible(
                            child: Text(
                              comment.authorName,
                              overflow: TextOverflow.ellipsis,
                              style: TextStyle(
                                fontWeight: FontWeight.w700,
                                color: c.ink,
                                fontSize: depth == 0 ? 14 : 13.5,
                                letterSpacing: -0.1,
                              ),
                            ),
                          ),
                          if (comment.isMine) ...[
                            const SizedBox(width: 6),
                            Container(
                              padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 1),
                              decoration: BoxDecoration(
                                color: c.brandSoft,
                                borderRadius: BorderRadius.circular(999),
                              ),
                              child: Text(
                                'Sən',
                                style: TextStyle(
                                  fontSize: 10,
                                  fontWeight: FontWeight.w800,
                                  color: c.onSoft,
                                ),
                              ),
                            ),
                          ],
                        ],
                      ),
                    ),
                    Text(timeLabel, style: TextStyle(color: c.muted, fontSize: 11.5, fontWeight: FontWeight.w500)),
                  ],
                ),
                if (comment.parentAuthorName != null && comment.parentAuthorName!.trim().isNotEmpty) ...[
                  const SizedBox(height: 3),
                  Text(
                    '↳ ${comment.parentAuthorName}',
                    style: TextStyle(
                      color: c.brand,
                      fontSize: 12,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                ],
                const SizedBox(height: 5),
                Text(
                  comment.body,
                  style: TextStyle(
                    color: c.ink,
                    fontSize: depth == 0 ? 15 : 14.5,
                    height: 1.48,
                    letterSpacing: -0.1,
                  ),
                ),
                const SizedBox(height: 6),
                Row(
                  children: [
                    if (onReply != null)
                      TextButton(
                        onPressed: onReply,
                        style: TextButton.styleFrom(
                          visualDensity: VisualDensity.compact,
                          padding: const EdgeInsets.symmetric(horizontal: 4),
                          minimumSize: Size.zero,
                          tapTargetSize: MaterialTapTargetSize.shrinkWrap,
                        ),
                        child: Text(
                          'Cavab yaz',
                          style: TextStyle(
                            fontWeight: FontWeight.w800,
                            fontSize: 12.5,
                            color: c.brand,
                          ),
                        ),
                      ),
                    if (depth == 0 && comment.replyCount > 0) ...[
                      const SizedBox(width: 8),
                      Text(
                        '${comment.replyCount} cavab',
                        style: TextStyle(color: c.muted, fontSize: 12, fontWeight: FontWeight.w600),
                      ),
                    ],
                    const Spacer(),
                    if (onDelete != null)
                      IconButton(
                        tooltip: 'Sil',
                        visualDensity: VisualDensity.compact,
                        padding: EdgeInsets.zero,
                        constraints: const BoxConstraints(minWidth: 32, minHeight: 32),
                        icon: Icon(Icons.delete_outline_rounded, size: 18, color: c.muted),
                        onPressed: onDelete,
                      ),
                  ],
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _CommentComposer extends StatelessWidget {
  const _CommentComposer({
    required this.controller,
    required this.focusNode,
    required this.sending,
    required this.onSend,
    this.replyTo,
    this.onCancelReply,
  });

  final TextEditingController controller;
  final FocusNode focusNode;
  final bool sending;
  final VoidCallback onSend;
  final ContentComment? replyTo;
  final VoidCallback? onCancelReply;

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    final bottomInset = MediaQuery.viewInsetsOf(context).bottom;
    final safeBottom = MediaQuery.paddingOf(context).bottom;
    final replying = replyTo != null;
    return Material(
      color: c.card,
      elevation: 10,
      shadowColor: Colors.black.withValues(alpha: 0.1),
      child: AnimatedPadding(
        duration: const Duration(milliseconds: 120),
        curve: Curves.easeOut,
        padding: EdgeInsets.fromLTRB(14, 8, 10, 10 + (bottomInset > 0 ? bottomInset : safeBottom)),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            if (replying)
              Container(
                margin: const EdgeInsets.only(bottom: 8),
                padding: const EdgeInsets.fromLTRB(12, 8, 6, 8),
                decoration: BoxDecoration(
                  color: c.brandSoft.withValues(alpha: 0.55),
                  borderRadius: BorderRadius.circular(14),
                  border: Border.all(color: c.brand.withValues(alpha: 0.2)),
                ),
                child: Row(
                  children: [
                    Icon(Icons.reply_rounded, size: 18, color: c.brand),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Text(
                        '${replyTo!.authorName} istifadəçisinə cavab',
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: TextStyle(
                          fontWeight: FontWeight.w700,
                          fontSize: 13,
                          color: c.onSoft,
                        ),
                      ),
                    ),
                    IconButton(
                      tooltip: 'Ləğv',
                      visualDensity: VisualDensity.compact,
                      onPressed: onCancelReply,
                      icon: Icon(Icons.close_rounded, size: 18, color: c.muted),
                    ),
                  ],
                ),
              ),
            Row(
              crossAxisAlignment: CrossAxisAlignment.end,
              children: [
                Expanded(
                  child: TextField(
                    controller: controller,
                    focusNode: focusNode,
                    minLines: 1,
                    maxLines: 4,
                    textCapitalization: TextCapitalization.sentences,
                    textInputAction: TextInputAction.send,
                    onSubmitted: (_) => onSend(),
                    style: TextStyle(fontSize: 15, color: c.ink, height: 1.35),
                    decoration: InputDecoration(
                      hintText: replying ? 'Cavabınızı yazın…' : 'Şərh yazın…',
                      hintStyle: TextStyle(color: c.muted, fontWeight: FontWeight.w500),
                      filled: true,
                      fillColor: c.surface,
                      contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
                      border: OutlineInputBorder(
                        borderRadius: BorderRadius.circular(22),
                        borderSide: BorderSide(color: c.line),
                      ),
                      enabledBorder: OutlineInputBorder(
                        borderRadius: BorderRadius.circular(22),
                        borderSide: BorderSide(color: c.line),
                      ),
                      focusedBorder: OutlineInputBorder(
                        borderRadius: BorderRadius.circular(22),
                        borderSide: BorderSide(color: c.brand, width: 1.4),
                      ),
                    ),
                  ),
                ),
                const SizedBox(width: 8),
                IconButton.filled(
                  onPressed: sending ? null : onSend,
                  style: IconButton.styleFrom(
                    backgroundColor: c.brand,
                    foregroundColor: c.onBrand,
                    disabledBackgroundColor: c.brand.withValues(alpha: 0.4),
                    minimumSize: const Size(46, 46),
                  ),
                  icon: sending
                      ? const SizedBox(
                          width: 18,
                          height: 18,
                          child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
                        )
                      : const Icon(Icons.arrow_upward_rounded),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}
