import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';
import 'package:student_app/design/theme.dart';

const mirTechUrl = 'https://mirtech.az';

class PoweredByMirTech extends StatelessWidget {
  const PoweredByMirTech({super.key, this.compact = true});

  final bool compact;

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    return GestureDetector(
      onTap: () => launchUrl(Uri.parse(mirTechUrl), mode: LaunchMode.externalApplication),
      behavior: HitTestBehavior.opaque,
      child: Padding(
        padding: EdgeInsets.symmetric(vertical: compact ? 4 : 8),
        child: Text.rich(
          TextSpan(
            style: TextStyle(
              fontSize: compact ? 11.5 : 13,
              color: c.muted,
              height: 1.3,
            ),
            children: [
              const TextSpan(text: 'Powered by '),
              TextSpan(
                text: 'MirTech',
                style: TextStyle(
                  fontWeight: FontWeight.w700,
                  color: c.brand,
                  decoration: TextDecoration.underline,
                  decorationColor: c.brand.withValues(alpha: 0.35),
                ),
              ),
            ],
          ),
          textAlign: TextAlign.center,
        ),
      ),
    );
  }
}
