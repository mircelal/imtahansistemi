import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:student_app/core/api_errors.dart';
import 'package:student_app/features/auth/auth_controller.dart';

/// Təsdiqlənmiş müraciətin giriş biletini açır.
class OpenTicketButton extends ConsumerStatefulWidget {
  const OpenTicketButton({super.key, required this.examId});
  final int examId;

  @override
  ConsumerState<OpenTicketButton> createState() => _OpenTicketButtonState();
}

class _OpenTicketButtonState extends ConsumerState<OpenTicketButton> {
  bool _busy = false;

  Future<void> _open() async {
    setState(() => _busy = true);
    String? error;
    try {
      // Bilet kurs təsdiqindən sonra yaranır, ona görə siyahı təzələnir.
      final profile = await ref.refresh(profileProvider.future);
      final reg = profile.registrations
          .where((r) => r.examId == widget.examId && r.status == 'confirmed')
          .firstOrNull;
      if (!mounted) return;
      if (reg != null) {
        context.go('/tickets/${reg.orderId}');
      } else {
        error = 'Bilet tapılmadı';
      }
    } catch (e) {
      error = apiErrorMessage(e, fallback: 'Bilet açılmadı');
    }
    if (!mounted) return;
    setState(() => _busy = false);
    if (error != null) {
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(error)));
    }
  }

  @override
  Widget build(BuildContext context) {
    return FilledButton.icon(
      onPressed: _busy ? null : _open,
      icon: const Icon(Icons.qr_code_2_rounded, size: 20),
      label: const Text('Biletə bax'),
    );
  }
}
