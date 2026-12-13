import 'package:cached_network_image/cached_network_image.dart';
import 'package:flutter/material.dart';
import 'package:student_app/core/date_format.dart';
import 'package:student_app/core/models.dart';
import 'package:student_app/design/theme.dart';
import 'package:student_app/features/home/feed_format.dart';

/// Compact like / comment meta used on home cards.
class FeedEngageMeta extends StatelessWidget {
  const FeedEngageMeta({
    super.key,
    required this.post,
    this.light = false,
    this.compact = false,
  });

  final ContentPost post;
  final bool light;
  final bool compact;

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    final color = light ? Colors.white.withValues(alpha: 0.92) : c.muted;
    final active = light
        ? const Color(0xFFFF8A9A)
        : (post.likedByMe ? const Color(0xFFE11D48) : c.muted);
    final size = compact ? 13.0 : 14.5;
    final textSize = compact ? 12.0 : 12.5;

    return Row(
      children: [
        Icon(
          post.likedByMe ? Icons.favorite_rounded : Icons.favorite_border_rounded,
          size: size,
          color: active,
        ),
        const SizedBox(width: 4),
        Text(
          '${post.likesCount}',
          style: TextStyle(
            color: color,
            fontSize: textSize,
            fontWeight: FontWeight.w700,
            letterSpacing: -0.1,
          ),
        ),
        SizedBox(width: compact ? 10 : 14),
        Icon(Icons.chat_bubble_outline_rounded, size: size - 1, color: color),
        const SizedBox(width: 4),
        Text(
          '${post.commentsCount}',
          style: TextStyle(
            color: color,
            fontSize: textSize,
            fontWeight: FontWeight.w700,
            letterSpacing: -0.1,
          ),
        ),
      ],
    );
  }
}

class FeedMetaLine extends StatelessWidget {
  const FeedMetaLine({
    super.key,
    required this.post,
    this.light = false,
    this.showEngage = true,
  });

  final ContentPost post;
  final bool light;
  final bool showEngage;

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    final color = light ? Colors.white.withValues(alpha: 0.85) : c.muted;
    final brand = light ? Colors.white.withValues(alpha: 0.95) : c.brand;
    final rel = feedRelativeTime(post.publishedAt);
    final date = post.publishedAt != null ? formatDayMonth(post.publishedAt) : null;
    final timeLabel = rel.isNotEmpty ? rel : (date ?? '');

    return Row(
      children: [
        if ((post.badge ?? '').isNotEmpty) ...[
          Text(
            post.badge!.toUpperCase(),
            style: TextStyle(
              fontSize: 10.5,
              fontWeight: FontWeight.w800,
              letterSpacing: 0.7,
              color: brand,
            ),
          ),
          if (timeLabel.isNotEmpty)
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 6),
              child: Text('·', style: TextStyle(color: color, fontSize: 12)),
            ),
        ],
        if (timeLabel.isNotEmpty)
          Text(
            timeLabel,
            style: TextStyle(
              fontSize: 12,
              fontWeight: FontWeight.w600,
              color: color,
            ),
          ),
        if (post.isPinned) ...[
          const SizedBox(width: 6),
          Icon(Icons.push_pin_rounded, size: 12, color: color),
        ],
        if (showEngage) ...[
          const Spacer(),
          FeedEngageMeta(post: post, light: light, compact: true),
        ],
      ],
    );
  }
}

class FeedCoverThumb extends StatelessWidget {
  const FeedCoverThumb({
    super.key,
    required this.post,
    required this.width,
    required this.height,
    this.radius = 14,
  });

  final ContentPost post;
  final double width;
  final double height;
  final double radius;

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final cover = (post.coverImageUrl ?? '').trim();
    return ClipRRect(
      borderRadius: BorderRadius.circular(radius),
      child: SizedBox(
        width: width,
        height: height,
        child: cover.isNotEmpty
            ? CachedNetworkImage(
                imageUrl: cover,
                fit: BoxFit.cover,
                placeholder: (_, __) => feedHeroPaint(post.id, c, isDark),
                errorWidget: (_, __, ___) => feedHeroPaint(post.id, c, isDark),
              )
            : feedHeroPaint(post.id, c, isDark),
      ),
    );
  }
}

Widget feedHeroPaint(int id, AppPalette c, bool isDark) {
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
  final colors = palettes[id % palettes.length];
  return DecoratedBox(
    decoration: BoxDecoration(
      gradient: LinearGradient(
        begin: Alignment.topLeft,
        end: Alignment.bottomRight,
        colors: colors,
      ),
    ),
    child: Center(
      child: Icon(Icons.newspaper_rounded, size: 40, color: Colors.white.withValues(alpha: 0.22)),
    ),
  );
}

String feedCardExcerpt(ContentPost post, {int max = 96}) {
  final s = (post.summary ?? '').trim();
  if (s.isNotEmpty) {
    return s.length <= max ? s : '${s.substring(0, max).trimRight()}…';
  }
  final body = feedStripHtml(post.body);
  if (body.isEmpty) return '';
  return body.length <= max ? body : '${body.substring(0, max).trimRight()}…';
}
