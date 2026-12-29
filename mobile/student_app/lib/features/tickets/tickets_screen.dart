import 'package:flutter/material.dart';
import 'package:flutter_animate/flutter_animate.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:student_app/core/date_format.dart';
import 'package:student_app/core/models.dart';
import 'package:student_app/design/page_layout.dart';
import 'package:student_app/design/theme.dart';
import 'package:student_app/features/auth/auth_controller.dart';
import 'package:student_app/features/shell/main_shell.dart';

class TicketsScreen extends ConsumerWidget {
  const TicketsScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final profile = ref.watch(profileProvider);
    return profile.when(
      data: (p) {
        final regs = p.registrations;
        return Scaffold(
          appBar: studentAppBar(context, 'Biletlərim'),
          body: regs.isEmpty
              ? EmptyStatePanel(
                  icon: Icons.confirmation_number_outlined,
                  title: 'Hələ bilet yoxdur',
                  message:
                      'İmtahan seçib bilet alın. Çap PDF ilə telefonsuz da daxil ola bilərsiniz.',
                  actionLabel: 'İmtahanlara bax',
                  onAction: () => context.go('/exams'),
                )
              : RefreshIndicator(
                  onRefresh: () async => ref.invalidate(profileProvider),
                  child: ListView.separated(
                    padding: const EdgeInsets.fromLTRB(20, 8, 20, 28),
                    itemCount: regs.length,
                    separatorBuilder: (_, _) => const SizedBox(height: 8),
                    itemBuilder: (context, i) => _TicketRow(reg: regs[i])
                        .animate()
                        .fadeIn(delay: (30 * i).ms),
                  ),
                ),
        );
      },
      loading: () => Scaffold(
        appBar: studentAppBar(context, 'Biletlərim'),
        body: const Center(child: CircularProgressIndicator()),
      ),
      error: (e, _) => Scaffold(
        appBar: studentAppBar(context, 'Biletlərim'),
        body: Center(child: Text('$e')),
      ),
    );
  }
}

class _TicketRow extends StatelessWidget {
  const _TicketRow({required this.reg});
  final Registration reg;

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    final confirmed = reg.status == 'confirmed';
    final statusLabel = switch (reg.status) {
      'confirmed' => 'Təsdiq',
      'pending' => 'Gözləyir',
      'cancelled' => 'Ləğv',
      _ => reg.status,
    };
    final subtitle = [
      if (confirmed && reg.roomName != null) 'Otaq ${reg.roomName}, yer ${reg.seatNumber}',
      if ((reg.courseName ?? '').isNotEmpty) reg.courseName!,
      if (reg.scheduledAt != null) formatDateTime(reg.scheduledAt),
      if (reg.city != null) reg.city!,
    ].join(' · ');

    return Material(
      color: c.card,
      borderRadius: BorderRadius.circular(14),
      child: InkWell(
        borderRadius: BorderRadius.circular(14),
        onTap: () => context.push('/tickets/${reg.orderId}'),
        child: Container(
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(14),
            border: Border.all(color: c.line),
          ),
          child: Row(
            children: [
              Container(
                width: 40,
                height: 40,
                decoration: BoxDecoration(
                  color: confirmed ? c.brandSoft : c.accentSoft,
                  borderRadius: BorderRadius.circular(10),
                ),
                child: Icon(
                  confirmed ? Icons.qr_code_2_rounded : Icons.hourglass_empty,
                  color: confirmed ? c.onSoft : c.warning,
                  size: 22,
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      reg.examTitle ?? reg.ticketTitle,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(fontWeight: FontWeight.w700, color: c.ink),
                    ),
                    if (subtitle.isNotEmpty)
                      Text(subtitle, maxLines: 1, overflow: TextOverflow.ellipsis, style: TextStyle(color: c.muted, fontSize: 12.5)),
                  ],
                ),
              ),
              const SizedBox(width: 8),
              Text(
                statusLabel,
                style: TextStyle(
                  color: confirmed ? c.onSoft : c.warning,
                  fontWeight: FontWeight.w700,
                  fontSize: 12,
                ),
              ),
              Icon(Icons.chevron_right, color: c.muted),
            ],
          ),
        ),
      ),
    );
  }
}
