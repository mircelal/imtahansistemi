import 'package:flutter/material.dart';

/// Ana səhifə kartında giriş məlumatları və iş nömrəsi.
class LoginInfo extends StatelessWidget {
  const LoginInfo({super.key, required this.fin, required this.workNumber, required this.isPassword});

  final String? fin;
  final String workNumber;
  final bool isPassword;

  Widget _item(String label, String value) => Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(label, style: const TextStyle(color: Colors.white70, fontSize: 12)),
          const SizedBox(height: 2),
          SelectableText(
            value,
            style: const TextStyle(
              color: Colors.white,
              fontSize: 18,
              fontWeight: FontWeight.w700,
              letterSpacing: 1,
            ),
          ),
        ],
      );

  @override
  Widget build(BuildContext context) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: Colors.white.withValues(alpha: 0.12),
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: Colors.white24),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Wrap(
            spacing: 28,
            runSpacing: 10,
            children: [
              if ((fin ?? '').isNotEmpty) _item('Giriş üçün FIN', fin!),
              _item(isPassword ? 'Şifrə' : 'İş nömrəsi', workNumber),
            ],
          ),
          const SizedBox(height: 10),
          Text(
            isPassword
                ? 'Bu şifrə həm də imtahan cavablarına baxmaq üçün iş nömrənizdir.'
                : 'Bu, imtahan cavablarına baxmaq üçün iş nömrənizdir. Giriş üçün öz şifrənizi yazın.',
            style: TextStyle(color: Colors.white.withValues(alpha: 0.88), fontSize: 13, height: 1.4),
          ),
        ],
      ),
    );
  }
}
