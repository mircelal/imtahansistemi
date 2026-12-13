import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:url_launcher/url_launcher.dart';
import 'package:student_app/core/api_errors.dart';
import 'package:student_app/core/models.dart';
import 'package:student_app/core/repositories.dart';
import 'package:student_app/design/theme.dart';
import 'package:student_app/features/auth/auth_controller.dart';
import 'package:student_app/features/shell/student_nav.dart';

enum _BuyPath { choose, online, course }

class TicketBuyScreen extends ConsumerStatefulWidget {
  const TicketBuyScreen({
    super.key,
    required this.examId,
    required this.ticketId,
    this.ticket,
  });

  final int examId;
  final int ticketId;
  final CatalogTicket? ticket;

  @override
  ConsumerState<TicketBuyScreen> createState() => _TicketBuyScreenState();
}

class _TicketBuyScreenState extends ConsumerState<TicketBuyScreen> {
  _BuyPath _path = _BuyPath.choose;
  bool _buying = false;
  bool _loadingCourses = false;
  String? _error;
  CatalogTicket? _ticket;
  List<SellingCourse> _courses = const [];
  int? _pickedCourseId;

  @override
  void initState() {
    super.initState();
    _ticket = widget.ticket;
    if (_ticket == null) _loadTicket();
  }

  Future<void> _loadTicket() async {
    try {
      final detail = await ref.read(catalogRepositoryProvider).examDetail(widget.examId);
      if (!mounted) return;
      CatalogTicket? found;
      for (final t in detail.tickets) {
        if (t.id == widget.ticketId) {
          found = t;
          break;
        }
      }
      setState(() => _ticket = found);
    } catch (e) {
      if (!mounted) return;
      setState(() => _error = apiErrorMessage(e, fallback: 'Bilet tapılmadı'));
    }
  }

  Future<void> _loadCourses() async {
    setState(() {
      _loadingCourses = true;
      _error = null;
    });
    try {
      final list = await ref.read(catalogRepositoryProvider).sellingCourses(widget.ticketId);
      if (!mounted) return;
      setState(() {
        _courses = list;
        _loadingCourses = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _loadingCourses = false;
        _error = apiErrorMessage(e, fallback: 'Kurslar yüklənmədi');
      });
    }
  }

  Future<void> _buyOnline() async {
    setState(() {
      _buying = true;
      _error = null;
    });
    try {
      final result = await ref.read(catalogRepositoryProvider).checkout(widget.ticketId);
      final uri = Uri.parse(result.checkoutUrl);
      final host = uri.host.toLowerCase();
      if (host.isEmpty ||
          host == 'localhost' ||
          host == '127.0.0.1' ||
          host == '::1' ||
          host.endsWith('.localhost')) {
        if (mounted) {
          setState(
            () => _error =
                'Ödəniş səhifəsi yanlış ünvanadır (localhost). Serverdə PUBLIC_APP_URL təyin olunmayıb — administratorla əlaqə saxlayın.',
          );
        }
        return;
      }
      final ok = await launchUrl(uri, mode: LaunchMode.externalApplication);
      if (!ok && mounted) {
        setState(() => _error = 'Ödəniş səhifəsi açıla bilmədi');
      } else {
        ref.invalidate(profileProvider);
      }
    } catch (e) {
      setState(() => _error = apiErrorMessage(e, fallback: 'Ödəniş başladılmadı'));
    } finally {
      if (mounted) setState(() => _buying = false);
    }
  }

  Future<void> _openUri(String raw) async {
    final uri = Uri.tryParse(raw);
    if (uri == null) return;
    await launchUrl(uri, mode: LaunchMode.externalApplication);
  }

  SellingCourse? get _picked {
    for (final c in _courses) {
      if (c.courseId == _pickedCourseId) return c;
    }
    return null;
  }

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    final ticket = _ticket;
    final price = ticket == null
        ? ''
        : '${ticket.priceAmount.toStringAsFixed(2)} ${ticket.currency}';

    return Scaffold(
      appBar: studentDetailAppBar(context, 'Bilet alışı'),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(20, 8, 20, 36),
        children: [
          Text(
            ticket?.title ?? 'Bilet',
            style: Theme.of(context).textTheme.titleLarge?.copyWith(
                  fontWeight: FontWeight.w800,
                  color: c.ink,
                ),
          ),
          if (price.isNotEmpty) ...[
            const SizedBox(height: 4),
            Text(price, style: TextStyle(color: c.muted, fontSize: 16)),
          ],
          const SizedBox(height: 20),
          if (_path != _BuyPath.choose)
            TextButton(
              onPressed: () => setState(() {
                _path = _BuyPath.choose;
                _pickedCourseId = null;
                _error = null;
              }),
              child: const Align(
                alignment: Alignment.centerLeft,
                child: Text('‹ Geri'),
              ),
            ),
          if (_path == _BuyPath.choose) ...[
            Text('Necə almaq istəyirsiniz?', style: TextStyle(color: c.muted, fontSize: 15)),
            const SizedBox(height: 12),
            _PathCard(
              title: 'Onlayn al',
              subtitle: 'Kartla ödəyin, bilet dərhal təsdiqlənir.',
              icon: Icons.credit_card_rounded,
              onTap: () => setState(() => _path = _BuyPath.online),
            ),
            const SizedBox(height: 10),
            _PathCard(
              title: 'Kursdan al',
              subtitle: 'Kursa gedin — ünvan və əlaqə göstərilir. Onlayn ödəniş yoxdur.',
              icon: Icons.storefront_outlined,
              onTap: () {
                setState(() => _path = _BuyPath.course);
                if (_courses.isEmpty && !_loadingCourses) _loadCourses();
              },
            ),
          ],
          if (_path == _BuyPath.online) ...[
            Text(
              'Kartla ödəniş brauzerdə açılır. Uğurlu ödənişdən sonra bilet «Biletlər» bölməsində görünəcək.',
              style: TextStyle(color: c.muted, height: 1.4, fontSize: 14),
            ),
            const SizedBox(height: 16),
            FilledButton(
              onPressed: _buying || ticket?.saleStatus == 'sold_out' ? null : _buyOnline,
              child: Text(
                _buying
                    ? 'Yönləndirilir…'
                    : ticket?.saleStatus == 'sold_out'
                        ? 'Bitib'
                        : 'Ödənişə keç',
              ),
            ),
          ],
          if (_path == _BuyPath.course) ...[
            Text(
              'Kurs seçin, ünvanına gedin və bileti yerində alın. Bu yolda onlayn ödəniş yoxdur.',
              style: TextStyle(color: c.muted, height: 1.4, fontSize: 14),
            ),
            const SizedBox(height: 14),
            if (_loadingCourses)
              const Padding(
                padding: EdgeInsets.symmetric(vertical: 24),
                child: Center(child: CircularProgressIndicator()),
              )
            else if (_courses.isEmpty)
              Container(
                width: double.infinity,
                padding: const EdgeInsets.all(18),
                decoration: BoxDecoration(
                  color: c.card,
                  borderRadius: BorderRadius.circular(16),
                  border: Border.all(color: c.line),
                ),
                child: Text(
                  'Hazırda bu imtahanı satan aktiv kurs yoxdur.',
                  textAlign: TextAlign.center,
                  style: TextStyle(color: c.muted, height: 1.4),
                ),
              )
            else
              ..._courses.map(
                (course) => Padding(
                  padding: const EdgeInsets.only(bottom: 8),
                  child: Material(
                    color: c.card,
                    borderRadius: BorderRadius.circular(16),
                    child: InkWell(
                      borderRadius: BorderRadius.circular(16),
                      onTap: () => setState(() => _pickedCourseId = course.courseId),
                      child: Container(
                        padding: const EdgeInsets.fromLTRB(14, 12, 14, 12),
                        decoration: BoxDecoration(
                          borderRadius: BorderRadius.circular(16),
                          border: Border.all(
                            color: _pickedCourseId == course.courseId ? c.brand : c.line,
                            width: _pickedCourseId == course.courseId ? 1.6 : 1,
                          ),
                        ),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              course.courseName,
                              style: TextStyle(fontWeight: FontWeight.w700, color: c.ink),
                            ),
                            const SizedBox(height: 4),
                            Text(
                              [
                                '${course.priceAmount.toStringAsFixed(2)} ${course.currency}',
                                if ((course.address ?? '').isNotEmpty) course.address!,
                              ].join(' · '),
                              style: TextStyle(color: c.muted, fontSize: 13),
                            ),
                          ],
                        ),
                      ),
                    ),
                  ),
                ),
              ),
            if (_picked != null) ...[
              const SizedBox(height: 8),
              _CoursePickupCard(course: _picked!, onOpen: _openUri),
            ],
          ],
          if (_error != null) ...[
            const SizedBox(height: 12),
            Text(_error!, style: TextStyle(color: c.danger)),
          ],
        ],
      ),
    );
  }
}

class _PathCard extends StatelessWidget {
  const _PathCard({
    required this.title,
    required this.subtitle,
    required this.icon,
    required this.onTap,
  });

  final String title;
  final String subtitle;
  final IconData icon;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    return Material(
      color: c.card,
      borderRadius: BorderRadius.circular(16),
      child: InkWell(
        borderRadius: BorderRadius.circular(16),
        onTap: onTap,
        child: Container(
          width: double.infinity,
          padding: const EdgeInsets.fromLTRB(14, 14, 14, 14),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(16),
            border: Border.all(color: c.line),
          ),
          child: Row(
            children: [
              Container(
                width: 40,
                height: 40,
                decoration: BoxDecoration(
                  color: c.brandSoft,
                  borderRadius: BorderRadius.circular(10),
                ),
                child: Icon(icon, color: c.onSoft, size: 22),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(title, style: TextStyle(fontWeight: FontWeight.w800, color: c.ink, fontSize: 16)),
                    const SizedBox(height: 2),
                    Text(subtitle, style: TextStyle(color: c.muted, fontSize: 13, height: 1.35)),
                  ],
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

class _CoursePickupCard extends StatelessWidget {
  const _CoursePickupCard({required this.course, required this.onOpen});

  final SellingCourse course;
  final Future<void> Function(String raw) onOpen;

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: c.card,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: c.line),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            'KURSA GEDİB ALIN',
            style: TextStyle(
              color: c.muted,
              fontSize: 11,
              fontWeight: FontWeight.w800,
              letterSpacing: 0.6,
            ),
          ),
          const SizedBox(height: 6),
          Text(
            course.courseName,
            style: TextStyle(fontWeight: FontWeight.w800, fontSize: 18, color: c.ink),
          ),
          const SizedBox(height: 8),
          Text(
            (course.address ?? '').isNotEmpty
                ? course.address!
                : 'Ünvan göstərilməyib — kursla əlaqə saxlayın.',
            style: TextStyle(color: c.ink, height: 1.4, fontSize: 15),
          ),
          if ((course.phone ?? '').isNotEmpty) ...[
            const SizedBox(height: 10),
            TextButton.icon(
              onPressed: () => onOpen('tel:${course.phone}'),
              icon: const Icon(Icons.phone_outlined, size: 18),
              label: Text(course.phone!),
            ),
          ],
          if ((course.email ?? '').isNotEmpty)
            TextButton.icon(
              onPressed: () => onOpen('mailto:${course.email}'),
              icon: const Icon(Icons.mail_outline, size: 18),
              label: Text(course.email!),
            ),
          if ((course.mapUrl ?? '').isNotEmpty)
            TextButton.icon(
              onPressed: () => onOpen(course.mapUrl!),
              icon: const Icon(Icons.map_outlined, size: 18),
              label: const Text('Xəritədə aç'),
            ),
          const SizedBox(height: 8),
          Container(
            width: double.infinity,
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
            decoration: BoxDecoration(
              color: c.brandSoft,
              borderRadius: BorderRadius.circular(12),
            ),
            child: Text(
              'Bu kursa gedin və FIN kodunuzla bileti yerində alın. Tətbiqdə ödəniş etməyin.',
              style: TextStyle(color: c.onSoft, height: 1.4, fontSize: 13),
            ),
          ),
        ],
      ),
    );
  }
}
