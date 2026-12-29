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
import 'package:url_launcher/url_launcher.dart';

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

  Future<void> _download(Registration reg, String format) async {
    setState(() => _sharing = true);
    try {
      final bytes = await ref.read(portalRepositoryProvider).admitPdf(reg.orderId, format: format);
      final name = 'bilet-${reg.orderId}.$format';
      final downloads = Platform.isWindows || Platform.isMacOS || Platform.isLinux
          ? await getDownloadsDirectory()
          : null;
      final dir = downloads ?? await getTemporaryDirectory();
      final file = File('${dir.path}${Platform.pathSeparator}$name');
      await file.writeAsBytes(Uint8List.fromList(bytes), flush: true);
      if (downloads != null) {
        if (mounted) {
          ScaffoldMessenger.of(context).showSnackBar(
            SnackBar(
              content: Text('Yükləmələr qovluğuna endirildi: $name'),
              action: SnackBarAction(
                label: 'Aç',
                onPressed: () => launchUrl(Uri.file(file.path)),
              ),
            ),
          );
        }
        return;
      }
      await SharePlus.instance.share(
        ShareParams(
          files: [XFile(file.path, mimeType: format == 'jpg' ? 'image/jpeg' : 'application/pdf')],
          subject: 'İmtahan giriş bileti',
          text: 'Çap edin və imtahana gətirin (telefonsuz giriş).',
        ),
      );
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(apiErrorMessage(e, fallback: 'Bilet hazırlanmadı'))),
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
        final details = [
          if (reg.gradeLevel != null) '${reg.gradeLevel} sinif',
          if (reg.languageSection == 'az') 'Azərbaycan bölməsi',
          if (reg.languageSection == 'rus') 'Rus bölməsi',
          if ((reg.workNumber ?? '').isNotEmpty) 'İş № ${reg.workNumber}',
        ].join(' · ');
        Widget seatBox(String label, String value) => Expanded(
              child: Container(
                padding: const EdgeInsets.symmetric(vertical: 12, horizontal: 8),
                decoration: BoxDecoration(color: c.brandSoft, borderRadius: BorderRadius.circular(16)),
                child: Column(children: [
                  Text(label, style: TextStyle(color: c.onSoft, fontWeight: FontWeight.w700, fontSize: 12)),
                  FittedBox(
                    fit: BoxFit.scaleDown,
                    child: Text(value, style: TextStyle(color: c.onSoft, fontWeight: FontWeight.w800, fontSize: 30)),
                  ),
                ]),
              ),
            );
        return Scaffold(
          backgroundColor: c.surface,
          appBar: studentDetailAppBar(context, 'Giriş bileti'),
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
              if (p.fullName.isNotEmpty)
                Text(p.fullName, textAlign: TextAlign.center, style: TextStyle(color: c.ink, fontWeight: FontWeight.w700)),
              if (details.isNotEmpty)
                Text(details, textAlign: TextAlign.center, style: TextStyle(color: c.muted)),
              if ((reg.courseName ?? '').isNotEmpty)
                Text(reg.courseName!, textAlign: TextAlign.center, style: TextStyle(color: c.muted)),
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
                if (reg.roomName != null)
                  Center(
                    child: Container(
                      constraints: const BoxConstraints(maxWidth: 420),
                      margin: const EdgeInsets.only(bottom: 20),
                      child: Row(children: [
                        seatBox('OTAQ', reg.roomName!),
                        const SizedBox(width: 12),
                        seatBox('YER', '${reg.seatNumber}'),
                      ]),
                    ),
                  ),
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
                      size: (MediaQuery.sizeOf(context).shortestSide * 0.62).clamp(160.0, 320.0),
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
                  'İmtahana 15 dəqiqə əvvəl gəlin və bu bileti göstərin.',
                  textAlign: TextAlign.center,
                  style: TextStyle(color: c.muted, height: 1.4),
                ),
                const SizedBox(height: 20),
                Wrap(
                  alignment: WrapAlignment.center,
                  spacing: 10,
                  runSpacing: 10,
                  children: [
                    FilledButton.icon(
                      onPressed: _sharing ? null : () => _download(reg, 'pdf'),
                      icon: const Icon(Icons.picture_as_pdf_outlined),
                      label: const Text('PDF endir'),
                    ),
                    OutlinedButton.icon(
                      onPressed: _sharing ? null : () => _download(reg, 'jpg'),
                      icon: const Icon(Icons.image_outlined),
                      label: const Text('JPG endir'),
                    ),
                  ],
                ),
                if (_sharing)
                  const Padding(
                    padding: EdgeInsets.only(top: 12),
                    child: Center(child: CircularProgressIndicator()),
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
