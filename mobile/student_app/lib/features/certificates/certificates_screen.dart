import 'dart:io';
import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:path_provider/path_provider.dart';
import 'package:share_plus/share_plus.dart';
import 'package:student_app/core/api_errors.dart';
import 'package:student_app/core/date_format.dart';
import 'package:student_app/core/repositories.dart';
import 'package:student_app/design/page_layout.dart';
import 'package:student_app/design/theme.dart';
import 'package:student_app/features/shell/student_nav.dart';

class StudentCertificate {
  StudentCertificate.fromJson(Map<String, dynamic> j)
      : id = j['id'] as int,
        code = j['code'] as String? ?? '',
        courseId = j['course_id'] as int?,
        programName = j['program_name'] as String? ?? 'Sertifikat',
        issuerName = j['issuer_name'] as String? ?? '',
        examTitle = j['exam_title'] as String? ?? '',
        score = (j['score'] as num?)?.toDouble(),
        maxScore = (j['max_score'] as num?)?.toDouble(),
        percent = (j['percent'] as num?)?.toDouble(),
        rank = j['rank'] as int?,
        participants = j['participants'] as int?,
        tier = j['tier'] as String?,
        issuedAt = DateTime.tryParse(j['issued_at'] as String? ?? '');

  final int id;
  final String code;
  final int? courseId;
  final String programName;
  final String issuerName;
  final String examTitle;
  final double? score;
  final double? maxScore;
  final double? percent;
  final int? rank;
  final int? participants;
  final String? tier;
  final DateTime? issuedAt;

  String get result {
    String n(double v) => v == v.roundToDouble() ? v.toInt().toString() : v.toStringAsFixed(1);
    return [
      if (score != null && maxScore != null) '${n(score!)} / ${n(maxScore!)} bal',
      if (percent != null) '${n(percent!)}%',
      if (rank != null) participants != null ? '$rank-ci yer ($participants nəfər)' : '$rank-ci yer',
    ].join(' · ');
  }
}

const _tierLabels = {'gold': 'I yer', 'silver': 'II yer', 'bronze': 'III yer'};

final myCertificatesProvider = FutureProvider.autoDispose<List<StudentCertificate>>((ref) async {
  final rows = await ref.read(portalRepositoryProvider).certificates();
  return rows.map(StudentCertificate.fromJson).toList();
});

class CertificatesScreen extends ConsumerWidget {
  const CertificatesScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final data = ref.watch(myCertificatesProvider);
    return Scaffold(
      appBar: studentDetailAppBar(context, 'Sertifikatlarım'),
      body: data.when(
        loading: () => const Center(child: CircularProgressIndicator()),
        error: (e, _) => Center(child: Text(apiErrorMessage(e, fallback: 'Sertifikatlar yüklənmədi'))),
        data: (items) {
          if (items.isEmpty) {
            return const EmptyStatePanel(
              icon: Icons.workspace_premium_outlined,
              title: 'Hələ sertifikat yoxdur',
              message: 'İmtahan nəticələrinizə görə qazandığınız sertifikatlar burada görünəcək.',
            );
          }
          final system = items.where((c) => c.courseId == null).toList();
          final course = items.where((c) => c.courseId != null).toList();
          return RefreshIndicator(
            onRefresh: () async => ref.invalidate(myCertificatesProvider),
            child: ListView(
              padding: const EdgeInsets.fromLTRB(20, 8, 20, 28),
              children: [
                if (system.isNotEmpty) ...[
                  const _Section('Sistem sertifikatları'),
                  for (final c in system) _CertificateRow(cert: c),
                ],
                if (course.isNotEmpty) ...[
                  const _Section('Kurs sertifikatları'),
                  for (final c in course) _CertificateRow(cert: c),
                ],
              ],
            ),
          );
        },
      ),
    );
  }
}

class _Section extends StatelessWidget {
  const _Section(this.label);
  final String label;

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    return Padding(
      padding: const EdgeInsets.fromLTRB(4, 14, 4, 8),
      child: Text(
        label.toUpperCase(),
        style: TextStyle(color: c.muted, fontSize: 12, fontWeight: FontWeight.w700, letterSpacing: 0.6),
      ),
    );
  }
}

class _CertificateRow extends ConsumerStatefulWidget {
  const _CertificateRow({required this.cert});
  final StudentCertificate cert;

  @override
  ConsumerState<_CertificateRow> createState() => _CertificateRowState();
}

class _CertificateRowState extends ConsumerState<_CertificateRow> {
  bool _busy = false;

  Future<void> _sharePdf() async {
    final cert = widget.cert;
    setState(() => _busy = true);
    try {
      final bytes = await ref.read(portalRepositoryProvider).certificatePdf(cert.id);
      final dir = await getTemporaryDirectory();
      final file = File('${dir.path}/sertifikat-${cert.code}.pdf');
      await file.writeAsBytes(Uint8List.fromList(bytes), flush: true);
      await SharePlus.instance.share(
        ShareParams(
          files: [XFile(file.path, mimeType: 'application/pdf')],
          subject: cert.programName,
        ),
      );
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(apiErrorMessage(e, fallback: 'PDF hazırlanmadı'))),
        );
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    final cert = widget.cert;
    final tier = _tierLabels[cert.tier];
    final meta = [
      if (cert.issuedAt != null) formatDate(cert.issuedAt),
      '№ ${cert.code}',
    ].join(' · ');
    return Padding(
      padding: const EdgeInsets.only(bottom: 8),
      child: Material(
        color: c.card,
        borderRadius: BorderRadius.circular(14),
        child: InkWell(
          borderRadius: BorderRadius.circular(14),
          onTap: _busy ? null : _sharePdf,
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
                  decoration: BoxDecoration(color: c.brandSoft, borderRadius: BorderRadius.circular(10)),
                  child: Icon(Icons.workspace_premium_rounded, color: c.onSoft, size: 22),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        tier == null ? cert.programName : '${cert.programName} · $tier',
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: TextStyle(fontWeight: FontWeight.w700, color: c.ink),
                      ),
                      Text(
                        [cert.issuerName, cert.examTitle].where((s) => s.isNotEmpty).join(' · '),
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: TextStyle(color: c.muted, fontSize: 12.5),
                      ),
                      if (cert.result.isNotEmpty)
                        Text(cert.result, style: TextStyle(color: c.ink, fontSize: 12.5)),
                      Text(meta, style: TextStyle(color: c.muted, fontSize: 12)),
                    ],
                  ),
                ),
                const SizedBox(width: 8),
                _busy
                    ? const SizedBox(width: 20, height: 20, child: CircularProgressIndicator(strokeWidth: 2))
                    : Icon(Icons.picture_as_pdf_outlined, color: c.onSoft),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
