import 'package:flutter/material.dart';
import 'package:flutter_html/flutter_html.dart';
import 'package:flutter_math_fork/flutter_math.dart';
import 'package:student_app/design/theme.dart';

/// Renders question stem / MCQ choice HTML with KaTeX-compatible `data-tex` nodes.
class RichQuestionHtml extends StatelessWidget {
  const RichQuestionHtml({
    super.key,
    required this.html,
    this.fontSize = 16,
    this.fontWeight = FontWeight.w400,
    this.color,
    this.baseUrl,
  });

  final String html;
  final double fontSize;
  final FontWeight fontWeight;
  final Color? color;
  final String? baseUrl;

  static String prepare(String raw, {String? baseUrl}) {
    var s = raw.trim();
    if (s.isEmpty) return '';

    s = s.replaceAllMapped(
      RegExp(
        r'''<span\s+([^>]*\s)?data-tex-display\s*=\s*["']([^"']*)["'][^>]*>[\s\S]*?</span>''',
        caseSensitive: false,
      ),
      (m) => '<tex-display>${_escapeXml(m.group(2)!)}</tex-display>',
    );
    s = s.replaceAllMapped(
      RegExp(
        r'''<span\s+([^>]*\s)?data-tex\s*=\s*["']([^"']*)["'][^>]*>[\s\S]*?</span>''',
        caseSensitive: false,
      ),
      (m) => '<tex>${_escapeXml(m.group(2)!)}</tex>',
    );

    if (baseUrl != null && baseUrl.isNotEmpty) {
      final origin = baseUrl.replaceAll(RegExp(r'/+$'), '');
      s = s.replaceAllMapped(
        RegExp(r'''src=(["'])(/api/[^"']+)\1''', caseSensitive: false),
        (m) => 'src=${m.group(1)}$origin${m.group(2)}${m.group(1)}',
      );
    }

    if (!RegExp(r'<[a-zA-Z]').hasMatch(s)) {
      return '<p>${_escapeXml(s)}</p>';
    }
    return s;
  }

  static String _escapeXml(String v) => v
      .replaceAll('&', '&amp;')
      .replaceAll('<', '&lt;')
      .replaceAll('>', '&gt;')
      .replaceAll('"', '&quot;');

  static String _unescapeXml(String v) => v
      .replaceAll('&quot;', '"')
      .replaceAll('&gt;', '>')
      .replaceAll('&lt;', '<')
      .replaceAll('&amp;', '&');

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    final ink = color ?? c.ink;
    final data = prepare(html, baseUrl: baseUrl);
    if (data.isEmpty) {
      return const SizedBox.shrink();
    }

    return Html(
      data: data,
      style: {
        'body': Style(
          margin: Margins.zero,
          padding: HtmlPaddings.zero,
          fontSize: FontSize(fontSize),
          fontWeight: fontWeight,
          lineHeight: const LineHeight(1.45),
          color: ink,
        ),
        'p': Style(
          margin: Margins.only(bottom: 6),
          fontSize: FontSize(fontSize),
          fontWeight: fontWeight,
          color: ink,
        ),
        'img': Style(
          margin: Margins.symmetric(vertical: 8),
          width: Width(100, Unit.percent),
        ),
        'table': Style(margin: Margins.symmetric(vertical: 8)),
        'td': Style(padding: HtmlPaddings.all(4), border: Border.all(color: c.line)),
        'th': Style(
          padding: HtmlPaddings.all(4),
          border: Border.all(color: c.line),
          fontWeight: FontWeight.w700,
        ),
      },
      extensions: [
        TagExtension(
          tagsToExtend: {'tex'},
          builder: (ctx) {
            final tex = _unescapeXml(ctx.innerHtml);
            return Math.tex(
              tex,
              textStyle: TextStyle(fontSize: fontSize, color: ink),
              onErrorFallback: (_) => Text(
                tex,
                style: TextStyle(fontSize: fontSize * 0.9, color: c.danger, fontFamily: 'monospace'),
              ),
            );
          },
        ),
        TagExtension(
          tagsToExtend: {'tex-display'},
          builder: (ctx) {
            final tex = _unescapeXml(ctx.innerHtml);
            return Padding(
              padding: const EdgeInsets.symmetric(vertical: 8),
              child: SingleChildScrollView(
                scrollDirection: Axis.horizontal,
                child: Math.tex(
                  tex,
                  mathStyle: MathStyle.display,
                  textStyle: TextStyle(fontSize: fontSize + 2, color: ink),
                  onErrorFallback: (_) => Text(
                    tex,
                    style: TextStyle(fontSize: fontSize * 0.9, color: c.danger, fontFamily: 'monospace'),
                  ),
                ),
              ),
            );
          },
        ),
      ],
    );
  }
}
