import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:student_app/core/az_geo.dart';
import 'package:student_app/core/date_format.dart';
import 'package:student_app/core/repositories.dart';
import 'package:student_app/design/theme.dart';
import 'package:student_app/features/shell/student_nav.dart';

class ExamDetailScreen extends ConsumerStatefulWidget {
  const ExamDetailScreen({super.key, required this.examId});
  final int examId;

  @override
  ConsumerState<ExamDetailScreen> createState() => _ExamDetailScreenState();
}

class _ExamDetailScreenState extends ConsumerState<ExamDetailScreen> {
  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    return FutureBuilder(
      future: ref.read(catalogRepositoryProvider).examDetail(widget.examId),
      builder: (context, snap) {
        if (!snap.hasData) {
          return Scaffold(
            appBar: studentDetailAppBar(context, 'İmtahan'),
            body: Center(
              child: snap.hasError ? const Text('Tapılmadı') : const CircularProgressIndicator(),
            ),
          );
        }
        final e = snap.data!;
        final place = [e.venueName ?? e.city, e.areaName, e.regionName]
            .whereType<String>()
            .where((s) => s.isNotEmpty)
            .join(' · ');
        final hasMap = AzGeo.resolve(
              latitude: e.latitude,
              longitude: e.longitude,
              regionName: e.regionName,
              areaName: e.areaName,
              city: e.city,
              venueName: e.venueName,
            ) !=
            null;

        return Scaffold(
          appBar: studentDetailAppBar(context, e.title),
          body: ListView(
            padding: const EdgeInsets.fromLTRB(20, 8, 20, 36),
            children: [
              Wrap(
                spacing: 8,
                runSpacing: 8,
                children: [
                  if (e.lifecycleStatus != null)
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                      decoration: BoxDecoration(
                        color: e.lifecycleStatus == 'live'
                            ? c.success.withValues(alpha: 0.12)
                            : c.accentSoft,
                        borderRadius: BorderRadius.circular(999),
                      ),
                      child: Text(
                        e.lifecycleStatus == 'live' ? 'Qeydiyyat açıq' : 'Planlaşdırılıb',
                        style: TextStyle(
                          color: e.lifecycleStatus == 'live' ? c.success : c.warning,
                          fontWeight: FontWeight.w700,
                          fontSize: 12,
                        ),
                      ),
                    ),
                  if (e.isOnline)
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                      decoration: BoxDecoration(
                        color: c.brandSoft,
                        borderRadius: BorderRadius.circular(999),
                      ),
                      child: Text(
                        'Onlayn',
                        style: TextStyle(color: c.brand, fontWeight: FontWeight.w800, fontSize: 12),
                      ),
                    ),
                ],
              ),
              if (e.isOnline) ...[
                const SizedBox(height: 16),
                Container(
                  padding: const EdgeInsets.all(16),
                  decoration: BoxDecoration(
                    gradient: LinearGradient(colors: c.heroGradient),
                    borderRadius: BorderRadius.circular(18),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        'Onlayn imtahan zalı',
                        style: TextStyle(
                          color: c.onBrand,
                          fontWeight: FontWeight.w800,
                          fontSize: 18,
                          letterSpacing: -0.2,
                        ),
                      ),
                      const SizedBox(height: 6),
                      Text(
                        'Geri sayım, qeydiyyat və imtahana giriş bir yerdə.',
                        style: TextStyle(color: c.onBrand.withValues(alpha: 0.9), height: 1.4, fontSize: 13),
                      ),
                      const SizedBox(height: 14),
                      SizedBox(
                        width: double.infinity,
                        child: FilledButton(
                          style: FilledButton.styleFrom(
                            backgroundColor: c.onBrand,
                            foregroundColor: c.brandDark,
                          ),
                          onPressed: () => context.go('/exams/${e.id}/online'),
                          child: const Text('Zala keç'),
                        ),
                      ),
                    ],
                  ),
                ),
              ],
              if ((e.description ?? '').isNotEmpty) ...[
                const SizedBox(height: 16),
                Text(e.description!, style: TextStyle(height: 1.45, fontSize: 15, color: c.ink)),
              ],
              const SizedBox(height: 16),
              if (e.scheduledAt != null)
                _MetaRow(Icons.schedule, formatDateTime(e.scheduledAt)),
              if (e.isOnline && e.durationMinutes != null)
                _MetaRow(Icons.timer_outlined, 'Müddət: ${e.durationMinutes} dəqiqə'),
              if (place.isNotEmpty && !e.isOnline) _MetaRow(Icons.place_outlined, place),
              if (hasMap && !e.isOnline) ...[
                const SizedBox(height: 8),
                OutlinedButton.icon(
                  onPressed: () => context.go('/map'),
                  icon: const Icon(Icons.map_outlined),
                  label: const Text('Xəritədə göstər'),
                ),
              ],
              if (!e.isOnline || e.tickets.isNotEmpty) ...[
                const SizedBox(height: 24),
                Text(
                  e.isOnline ? 'Bilet / ödəniş' : 'Bilet seçin',
                  style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w800),
                ),
                const SizedBox(height: 10),
                if (e.tickets.isEmpty)
                  Text('Hazırda satışda bilet yoxdur', style: TextStyle(color: c.muted, height: 1.4))
                else
                  ...e.tickets.map(
                    (t) => Container(
                      margin: const EdgeInsets.only(bottom: 10),
                      padding: const EdgeInsets.fromLTRB(14, 12, 10, 12),
                      decoration: BoxDecoration(
                        color: c.card,
                        borderRadius: BorderRadius.circular(16),
                        border: Border.all(color: c.line),
                      ),
                      child: Row(
                        children: [
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(t.title, style: TextStyle(fontWeight: FontWeight.w700, color: c.ink)),
                                const SizedBox(height: 4),
                                Text(
                                  [
                                    '${t.priceAmount.toStringAsFixed(2)} ${t.currency}',
                                    if (t.remainingQuota != null) 'Qalıq: ${t.remainingQuota}',
                                  ].join(' · '),
                                  style: TextStyle(color: c.muted, fontSize: 13),
                                ),
                              ],
                            ),
                          ),
                          FilledButton(
                            onPressed: t.saleStatus == 'sold_out'
                                ? null
                                : () => context.push('/exams/${e.id}/buy/${t.id}', extra: t),
                            child: Text(t.saleStatus == 'sold_out' ? 'Bitib' : 'Bilet al'),
                          ),
                        ],
                      ),
                    ),
                  ),
                if (!e.isOnline) ...[
                  const SizedBox(height: 16),
                  Text(
                    'Onlayn və ya kursdan ala bilərsiniz. Kurs yolunda ünvan göstərilir; yerində FIN ilə satılır.',
                    style: TextStyle(color: c.muted, height: 1.4, fontSize: 13),
                  ),
                ],
              ],
            ],
          ),
        );
      },
    );
  }
}

class _MetaRow extends StatelessWidget {
  const _MetaRow(this.icon, this.text);
  final IconData icon;
  final String text;

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    return Padding(
      padding: const EdgeInsets.only(bottom: 8),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(icon, size: 18, color: c.muted),
          const SizedBox(width: 8),
          Expanded(child: Text(text, style: TextStyle(height: 1.35, color: c.ink))),
        ],
      ),
    );
  }
}
