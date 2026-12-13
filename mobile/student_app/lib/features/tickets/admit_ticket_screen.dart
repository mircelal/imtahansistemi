import 'dart:io';
import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:path_provider/path_provider.dart';
import 'package:qr_flutter/qr_flutter.dart';
import 'package:share_plus/share_plus.dart';
import 'package:student_app/core/api_errors.dart';
import 'package:student_app/core/date_format.dart';
import 'package:student_app/core/models.dart';
import 'package:student_app/core/repositories.dart';
import 'package:student_app/design/theme.dart';
import 'package:student_app/features/auth/auth_controller.dart';
import 'package:student_app/features/shell/student_nav.dart';

class AdmitTicketScreen extends ConsumerStatefulWidget {
  const AdmitTicketScreen({super.key, required this.orderId});
  final int orderId;

  @override
  ConsumerState<AdmitTicketScreen> createState() => _AdmitTicketScreenState();
}

class _AdmitTicketScreenState extends ConsumerState<AdmitTicketScreen> {
  bool _sharing = false;

  Registration? _find(List<Registration> regs) {
    for (final r in regs) {
      if (r.orderId == widget.orderId) return r;
    }
    return null;
  }

  Future<void> _sharePdf(Registration reg) async {
    setState(() => _sharing = true);
    try {
      final bytes = await ref.read(portalRepositoryProvider).admitPdf(reg.orderId);
      final dir = await getTemporaryDirectory();
      final file = File('${dir.path}/bilet-${reg.orderId}.pdf');
      await file.writeAsBytes(Uint8List.fromList(bytes), flush: true);
      await SharePlus.instance.share(
        ShareParams(
          files: [XFile(file.path, mimeType: 'application/pdf')],
          subject: 'İmtahan giriş bileti',
          text: 'Çap edin və imtahana gətirin (telefonsuz giriş).',
        ),
      );
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(apiErrorMessage(e, fallback: 'PDF hazırlanmadı'))),
        );
      }
    } finally {
      if (mounted) setState(() => _sharing = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    final profile = ref.watch(profileProvider);
    return profile.when(
      data: (p) {
        final reg = _find(p.registrations);
        if (reg == null) {
          return Scaffold(
            appBar: studentDetailAppBar(context, 'Bilet'),
            body: const Center(child: Text('Bilet tapılmadı')),
          );
        }
        final confirmed = reg.status == 'confirmed' && (reg.admitQrPayload ?? '').isNotEmpty;
        return Scaffold(
          backgroundColor: c.surface,
          appBar: studentDetailAppBar(
            context,
            'Giriş bileti',
            actions: [
              if (confirmed)
                IconButton(
                  tooltip: 'PDF paylaş / çap',
                  onPressed: _sharing ? null : () => _sharePdf(reg),
                  icon: _sharing
                      ? const SizedBox(
                          width: 20,
                          height: 20,
                          child: CircularProgressIndicator(strokeWidth: 2),
                        )
                      : const Icon(Icons.picture_as_pdf_outlined),
                ),
            ],
          ),
          body: ListView(
            padding: const EdgeInsets.fromLTRB(20, 8, 20, 32),
            children: [
              Text(
                reg.examTitle ?? reg.ticketTitle,
                textAlign: TextAlign.center,
                style: Theme.of(context).textTheme.headlineSmall?.copyWith(
                      fontWeight: FontWeight.w800,
                      color: c.ink,
                    ),
              ),
              const SizedBox(height: 8),
              if (reg.scheduledAt != null)
                Text(
                  formatDateTime(reg.scheduledAt),
                  textAlign: TextAlign.center,
                  style: TextStyle(color: c.muted),
                ),
              if (reg.venueLabel != null || reg.city != null)
                Text(
                  [reg.city, reg.venueLabel].whereType<String>().join(' · '),
                  textAlign: TextAlign.center,
                  style: TextStyle(color: c.muted),
                ),
              const SizedBox(height: 24),
              if (confirmed) ...[
                Center(
                  child: Container(
                    padding: const EdgeInsets.all(16),
                    decoration: BoxDecoration(
                      color: Colors.white,
                      borderRadius: BorderRadius.circular(20),
                      border: Border.all(color: c.line),
                      boxShadow: [
                        BoxShadow(
                          color: c.ink.withValues(alpha: 0.08),
                          blurRadius: 16,
                          offset: const Offset(0, 6),
                        ),
                      ],
                    ),
                    child: QrImageView(
                      data: reg.admitQrPayload!,
                      size: MediaQuery.sizeOf(context).shortestSide * 0.62,
                      backgroundColor: Colors.white,
                      eyeStyle: const QrEyeStyle(eyeShape: QrEyeShape.square, color: Colors.black),
                      dataModuleStyle: const QrDataModuleStyle(
                        dataModuleShape: QrDataModuleShape.square,
                        color: Colors.black,
                      ),
                    ),
                  ),
                ),
                const SizedBox(height: 16),
                Text(
                  'Zalda bu QR-ı göstərin və ya PDF çap edin.\nTelefonsuz imtahan üçün çap tövsiyə olunur.',
                  textAlign: TextAlign.center,
                  style: TextStyle(color: c.muted, height: 1.4),
                ),
                const SizedBox(height: 20),
                FilledButton.icon(
                  onPressed: _sharing ? null : () => _sharePdf(reg),
                  icon: const Icon(Icons.print_outlined),
                  label: const Text('PDF paylaş / çap et'),
                ),
              ] else
                Container(
                  padding: const EdgeInsets.all(20),
                  decoration: BoxDecoration(
                    color: c.accentSoft,
                    borderRadius: BorderRadius.circular(16),
                  ),
                  child: Text(
                    'Bilet hələ təsdiqlənməyib. Ödəniş tamamlanandan sonra QR və PDF burada görünəcək.',
                    textAlign: TextAlign.center,
                    style: TextStyle(color: c.warning, height: 1.4),
                  ),
                ),
              const SizedBox(height: 16),
              Text(
                'Sifariş № ${reg.orderId}',
                textAlign: TextAlign.center,
                style: TextStyle(color: c.muted, fontSize: 13),
              ),
            ],
          ),
        );
      },
      loading: () => Scaffold(
        appBar: studentDetailAppBar(context, 'Bilet'),
        body: const Center(child: CircularProgressIndicator()),
      ),
      error: (e, _) => Scaffold(
        appBar: studentDetailAppBar(context, 'Bilet'),
        body: Center(child: Text('$e')),
      ),
    );
  }
}
