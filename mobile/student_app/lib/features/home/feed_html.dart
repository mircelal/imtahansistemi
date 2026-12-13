import 'package:flutter/material.dart';
import 'package:flutter_html/flutter_html.dart';
import 'package:student_app/design/theme.dart';
import 'package:student_app/features/home/feed_format.dart';
import 'package:url_launcher/url_launcher.dart';

/// Renders CMS HTML body with editorial typography; falls back to plain text.
class FeedHtmlBody extends StatelessWidget {
  const FeedHtmlBody({super.key, required this.html, this.plainFallback});

  final String html;
  final String? plainFallback;

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    final raw = html.trim();
    final fallback = (plainFallback ?? '').trim();

    if (raw.isEmpty && fallback.isEmpty) {
      return Text(
        'Mətn yoxdur.',
        style: TextStyle(color: c.muted, fontSize: 16, height: 1.5),
      );
    }

    if (!feedLooksLikeHtml(raw)) {
      final text = raw.isNotEmpty ? raw : fallback;
      return Text(
        text,
        style: TextStyle(
          color: c.ink,
          fontSize: 17.5,
          height: 1.68,
          fontWeight: FontWeight.w400,
          letterSpacing: -0.15,
        ),
      );
    }

    return Html(
      data: raw,
      style: {
        'body': Style(
          margin: Margins.zero,
          padding: HtmlPaddings.zero,
          fontSize: FontSize(17.5),
          lineHeight: const LineHeight(1.68),
          color: c.ink,
          letterSpacing: -0.15,
        ),
        'p': Style(
          margin: Margins.only(bottom: 14),
          fontSize: FontSize(17.5),
          lineHeight: const LineHeight(1.68),
        ),
        'h2': Style(
          margin: Margins.only(top: 8, bottom: 10),
          fontSize: FontSize(22),
          fontWeight: FontWeight.w800,
          letterSpacing: -0.4,
          color: c.ink,
          lineHeight: const LineHeight(1.25),
        ),
        'h3': Style(
          margin: Margins.only(top: 6, bottom: 8),
          fontSize: FontSize(18.5),
          fontWeight: FontWeight.w800,
          letterSpacing: -0.3,
          color: c.ink,
          lineHeight: const LineHeight(1.3),
        ),
        'ul': Style(margin: Margins.only(bottom: 14, left: 4)),
        'ol': Style(margin: Margins.only(bottom: 14, left: 4)),
        'li': Style(
          margin: Margins.only(bottom: 6),
          fontSize: FontSize(17),
          lineHeight: const LineHeight(1.55),
        ),
        'a': Style(
          color: c.brand,
          textDecoration: TextDecoration.underline,
          textDecorationColor: c.brand.withValues(alpha: 0.35),
        ),
        'strong': Style(fontWeight: FontWeight.w700),
        'b': Style(fontWeight: FontWeight.w700),
        'em': Style(fontStyle: FontStyle.italic),
        'blockquote': Style(
          margin: Margins.symmetric(vertical: 12),
          padding: HtmlPaddings.only(left: 14),
          border: Border(left: BorderSide(color: c.brand.withValues(alpha: 0.45), width: 3)),
          fontStyle: FontStyle.italic,
          color: c.muted,
        ),
        'table': Style(margin: Margins.symmetric(vertical: 12)),
        'td': Style(
          padding: HtmlPaddings.all(8),
          border: Border.all(color: c.line),
          fontSize: FontSize(15),
        ),
        'th': Style(
          padding: HtmlPaddings.all(8),
          border: Border.all(color: c.line),
          fontWeight: FontWeight.w700,
          backgroundColor: c.brandSoft.withValues(alpha: 0.45),
          fontSize: FontSize(15),
        ),
        'img': Style(
          margin: Margins.symmetric(vertical: 12),
          width: Width(100, Unit.percent),
        ),
      },
      onLinkTap: (url, _, __) async {
        if (url == null || url.isEmpty) return;
        final uri = Uri.tryParse(url);
        if (uri != null) {
          await launchUrl(uri, mode: LaunchMode.externalApplication);
        }
      },
    );
  }
}
