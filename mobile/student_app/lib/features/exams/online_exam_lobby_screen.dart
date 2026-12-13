import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:url_launcher/url_launcher.dart';
import 'package:student_app/core/api_errors.dart';
import 'package:student_app/core/date_format.dart';
import 'package:student_app/core/models.dart';
import 'package:student_app/core/repositories.dart';
import 'package:student_app/design/theme.dart';
import 'package:student_app/features/shell/student_nav.dart';

class OnlineExamLobbyScreen extends ConsumerStatefulWidget {
  const OnlineExamLobbyScreen({super.key, required this.examId});
  final int examId;

  @override
  ConsumerState<OnlineExamLobbyScreen> createState() => _OnlineExamLobbyScreenState();
}

class _OnlineExamLobbyScreenState extends ConsumerState<OnlineExamLobbyScreen> {
  OnlineExamAccess? _access;
  String? _error;
  bool _loading = true;
  bool _busy = false;
  Timer? _poll;
  Timer? _countdownTick;
  Duration? _untilStart;
  bool _notifiedOpen = false;
  /// Server vs device clock skew (serverNow - deviceNow at last access load).
  Duration _clockSkew = Duration.zero;

  @override
  void initState() {
    super.initState();
    _load();
    _poll = Timer.periodic(const Duration(seconds: 4), (_) => _load(silent: true));
    _countdownTick = Timer.periodic(const Duration(seconds: 1), (_) => _tickCountdown());
  }

  @override
  void dispose() {
    _poll?.cancel();
    _countdownTick?.cancel();
    super.dispose();
  }

  DateTime get _approxServerNow => DateTime.now().toUtc().add(_clockSkew);

  void _tickCountdown() {
    final a = _access;
    // Geri sayım yalnız qeydiyyatdan sonra
    if (a == null || !a.entitled || a.scheduledAt == null || a.windowPhase != 'before') {
      if (_untilStart != null) setState(() => _untilStart = null);
      return;
    }
    final start = a.scheduledAt!.toUtc();
    final left = start.difference(_approxServerNow);
    setState(() => _untilStart = left.isNegative ? Duration.zero : left);
  }

  Future<void> _load({bool silent = false}) async {
    if (!silent) setState(() => _loading = true);
    try {
      final a = await ref.read(onlineExamRepositoryProvider).access(widget.examId);
      if (!mounted) return;
      final wasBefore = _access?.windowPhase == 'before';
      final deviceUtc = DateTime.now().toUtc();
      final serverUtc = a.serverNow.toUtc();
      setState(() {
        _access = a;
        _error = null;
        _loading = false;
        _clockSkew = serverUtc.difference(deviceUtc);
      });
      _tickCountdown();
      if (wasBefore && a.windowPhase == 'open' && a.canStart && !_notifiedOpen) {
        _notifiedOpen = true;
        HapticFeedback.mediumImpact();
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('İmtahan açıldı — başlaya bilərsiniz')),
        );
      }
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = apiErrorMessage(e, fallback: 'Yüklənə bilmədi');
        _loading = false;
      });
    }
  }

  Future<void> _enrollAndMaybePay() async {
    setState(() => _busy = true);
    try {
      final res = await ref.read(onlineExamRepositoryProvider).enroll(widget.examId);
      final url = res['checkout_url'] as String?;
      if (url != null && url.isNotEmpty) {
        await launchUrl(Uri.parse(url), mode: LaunchMode.externalApplication);
      } else if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text('Qeydiyyat tamamlandı — başlamağa qalan vaxt göstərilir'),
          ),
        );
      }
      await _load();
    } catch (e) {
      setState(() => _error = apiErrorMessage(e, fallback: 'Qeydiyyat mümkün olmadı'));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _start() async {
    setState(() => _busy = true);
    try {
      final attempt = await ref.read(onlineExamRepositoryProvider).start(widget.examId);
      if (!mounted) return;
      HapticFeedback.lightImpact();
      context.go('/online-exam/${widget.examId}/play/${attempt.id}');
    } catch (e) {
      setState(() => _error = apiErrorMessage(e, fallback: 'Başlamaq mümkün olmadı'));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  String _fmtCountdown(Duration d) {
    final h = d.inHours;
    final m = d.inMinutes.remainder(60);
    final s = d.inSeconds.remainder(60);
    if (h > 0) {
      return '${h.toString().padLeft(2, '0')}:${m.toString().padLeft(2, '0')}:${s.toString().padLeft(2, '0')}';
    }
    return '${m.toString().padLeft(2, '0')}:${s.toString().padLeft(2, '0')}';
  }

  int _stepIndex(OnlineExamAccess a) {
    if (a.canResume || a.canViewResult) return 2;
    if (!a.entitled) return 0;
    if (a.windowPhase == 'before') return 1;
    if (a.canStart || a.windowPhase == 'open') return 2;
    return a.entitled ? 1 : 0;
  }

  Widget? _primaryAction(OnlineExamAccess a) {
    final tall = FilledButton.styleFrom(
      minimumSize: const Size.fromHeight(52),
      textStyle: const TextStyle(fontWeight: FontWeight.w800, fontSize: 16),
    );

    if (a.canResume && a.attemptId != null) {
      return FilledButton.icon(
        style: tall,
        onPressed: _busy ? null : () => context.go('/online-exam/${widget.examId}/play/${a.attemptId}'),
        icon: const Icon(Icons.play_arrow_rounded),
        label: const Text('İmtahana davam et'),
      );
    }
    if (a.canStart) {
      final retake = a.attemptsUsed > 0;
      return FilledButton.icon(
        style: tall,
        onPressed: _busy ? null : _start,
        icon: Icon(retake ? Icons.replay_rounded : Icons.rocket_launch_outlined),
        label: Text(
          _busy
              ? 'Başlayır…'
              : retake
                  ? 'Yenidən cəhd et (${a.attemptsUsed + 1}/${a.maxAttempts})'
                  : 'İmtahana başla',
        ),
      );
    }
    if (a.canViewResult && a.attemptId != null) {
      return FilledButton.icon(
        style: tall,
        onPressed: () => context.go('/online-exam/${widget.examId}/play/${a.attemptId}'),
        icon: const Icon(Icons.insights_outlined),
        label: const Text('Nəticəyə bax'),
      );
    }
    if (!a.entitled && a.paymentPath == 'ticket') {
      return FilledButton.icon(
        style: tall,
        onPressed: () => context.go('/exams/${widget.examId}'),
        icon: const Icon(Icons.confirmation_number_outlined),
        label: const Text('Bilet al'),
      );
    }
    if (!a.entitled && a.paymentPath == 'list_price') {
      return FilledButton.icon(
        style: tall,
        onPressed: _busy ? null : _enrollAndMaybePay,
        icon: const Icon(Icons.payment_outlined),
        label: Text(_busy ? 'Gözləyin…' : 'Ödəniş et və qeydiyyat'),
      );
    }
    if (!a.entitled && a.isFree) {
      return FilledButton.icon(
        style: tall,
        onPressed: _busy ? null : _enrollAndMaybePay,
        icon: const Icon(Icons.how_to_reg_outlined),
        label: Text(_busy ? 'Gözləyin…' : 'Qeydiyyatdan keç'),
      );
    }
    if (a.windowPhase == 'before' && a.entitled) {
      return FilledButton.tonal(
        style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(52)),
        onPressed: null,
        child: Text(
          _untilStart != null ? 'Başlamağı gözləyin · ${_fmtCountdown(_untilStart!)}' : 'Başlamağı gözləyin',
        ),
      );
    }
    if (a.windowPhase == 'after' && !a.canViewResult) {
      return FilledButton.tonal(
        style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(52)),
        onPressed: null,
        child: const Text('İmtahan bitib'),
      );
    }
    return null;
  }

  String _nextHint(OnlineExamAccess a) {
    if (a.canResume) return 'Yarımçıq cəhdiniz var — davam edin.';
    if (a.canViewResult) return 'İmtahan tamamlanıb. Nəticəyə baxa bilərsiniz.';
    if (!a.entitled) {
      if (a.paymentPath == 'ticket') return 'Əvvəlcə bilet alın, sonra zala qayıdın.';
      if (a.paymentPath == 'list_price') return 'Ödənişdən sonra avtomatik qeydiyyat olunacaqsınız.';
      return 'Pulsuz imtahan — bir toxunuşla qeydiyyat.';
    }
    if (a.windowPhase == 'before') {
      return a.isFlexibleTiming
          ? 'Qeydiyyat hazırdır. Pəncərə açılınca istədiyiniz vaxt başlaya bilərsiniz. Vaxt yaxınlaşanda bildiriş gələcək.'
          : 'Qeydiyyat hazırdır. Başlamağa qalan vaxt aşağıdadır — vaxt yaxınlaşanda bildiriş göndəriləcək.';
    }
    if (a.scheduledAt == null && a.isFlexibleTiming && a.entitled) {
      return 'Vaxtsız imtahan — istədiyiniz anda başlaya bilərsiniz. Taymer start anından işləyir.';
    }
    if (!a.readyForStart && (a.readyMessage ?? '').isNotEmpty) return a.readyMessage!;
    if (a.canStart) {
      if (a.isFlexibleTiming && a.durationMinutes != null) {
        return 'Hazırsınızsa başlayın — ${a.durationMinutes} dəqiqən olacaq.';
      }
      return 'Hazırsınızsa başlayın. Vaxt düyməyə basandan sonra işləyir.';
    }
    if (a.windowPhase == 'after' && !a.canViewResult) {
      if (a.resultsPolicy == 'manual') return 'Nəticələr hələ elan olunmayıb.';
      if (a.resultsPolicy == 'after_close') return 'Nəticələr imtahan bitəndən sonra açılacaq.';
      return 'İmtahan vaxtı bitib.';
    }
    if (a.windowPhase == 'after') return 'İmtahan vaxtı bitib.';
    return a.entitlementReason ?? 'Status yenilənir…';
  }

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    final theme = Theme.of(context);
    final a = _access;
    final action = a != null ? _primaryAction(a) : null;
    final step = a != null ? _stepIndex(a) : 0;

    return Scaffold(
      appBar: studentDetailAppBar(context, 'Onlayn zal'),
      body: _loading && a == null
          ? const Center(child: CircularProgressIndicator())
          : RefreshIndicator(
              onRefresh: () => _load(),
              child: ListView(
                physics: const AlwaysScrollableScrollPhysics(),
                padding: EdgeInsets.fromLTRB(20, 12, 20, action != null ? 120 : 40),
                children: [
                  if (_error != null)
                    Padding(
                      padding: const EdgeInsets.only(bottom: 14),
                      child: Material(
                        color: c.danger.withValues(alpha: 0.1),
                        borderRadius: BorderRadius.circular(12),
                        child: Padding(
                          padding: const EdgeInsets.all(12),
                          child: Text(
                            _error!,
                            style: theme.textTheme.bodyMedium?.copyWith(color: c.danger, height: 1.4),
                          ),
                        ),
                      ),
                    ),
                  if (a != null) ...[
                    _StepRail(current: step),
                    const SizedBox(height: 18),
                    Text(
                      a.title,
                      style: theme.textTheme.headlineSmall?.copyWith(
                        fontWeight: FontWeight.w800,
                        letterSpacing: -0.4,
                        height: 1.2,
                        color: c.ink,
                      ),
                    ),
                    const SizedBox(height: 10),
                    Container(
                      width: double.infinity,
                      padding: const EdgeInsets.fromLTRB(14, 12, 14, 12),
                      decoration: BoxDecoration(
                        color: c.accentSoft,
                        borderRadius: BorderRadius.circular(14),
                      ),
                      child: Text(
                        _nextHint(a),
                        style: theme.textTheme.bodyMedium?.copyWith(
                          fontWeight: FontWeight.w600,
                          color: c.ink,
                          height: 1.4,
                        ),
                      ),
                    ),
                    if (a.entitled && a.windowPhase == 'before' && _untilStart != null) ...[
                      const SizedBox(height: 16),
                      Container(
                        width: double.infinity,
                        padding: const EdgeInsets.symmetric(vertical: 22, horizontal: 16),
                        decoration: BoxDecoration(
                          gradient: LinearGradient(colors: c.heroGradient),
                          borderRadius: BorderRadius.circular(20),
                        ),
                        child: Column(
                          children: [
                            Text(
                              'Başlamaya qalıb',
                              style: TextStyle(
                                color: c.onBrand.withValues(alpha: 0.88),
                                fontWeight: FontWeight.w600,
                                fontSize: 14,
                              ),
                            ),
                            const SizedBox(height: 8),
                            Text(
                              _fmtCountdown(_untilStart!),
                              style: TextStyle(
                                color: c.onBrand,
                                fontSize: 40,
                                fontWeight: FontWeight.w800,
                                letterSpacing: 1.4,
                                fontFeatures: const [FontFeature.tabularFigures()],
                              ),
                            ),
                            if (a.scheduledAt != null) ...[
                              const SizedBox(height: 6),
                              Text(
                                formatDateTime(a.scheduledAt),
                                style: TextStyle(color: c.onBrand.withValues(alpha: 0.8), fontSize: 13),
                              ),
                            ],
                          ],
                        ),
                      ),
                    ],
                    const SizedBox(height: 16),
                    Wrap(
                      spacing: 8,
                      runSpacing: 8,
                      children: [
                        _InfoChip(
                          label: a.isFree ? 'Ödənişsiz' : '${a.priceAmount.toStringAsFixed(2)} ${a.currency}',
                          color: a.isFree ? c.success : c.warning,
                        ),
                        _InfoChip(
                          label: a.scheduledAt == null && a.isFlexibleTiming
                              ? 'Vaxtsız'
                              : _phaseChip(a),
                          color: a.windowPhase == 'open'
                              ? c.success
                              : (a.windowPhase == 'before' ? c.warning : c.muted),
                        ),
                        if (a.entitled) _InfoChip(label: 'Qeydiyyatlı', color: c.brand),
                        if (a.durationMinutes != null)
                          _InfoChip(label: '${a.durationMinutes} dəq', color: c.info),
                        _InfoChip(label: '${a.questionCount} sual', color: c.ink),
                      ],
                    ),
                    if ((a.description ?? '').trim().isNotEmpty) ...[
                      const SizedBox(height: 16),
                      Text(
                        a.description!,
                        style: theme.textTheme.bodyMedium?.copyWith(
                          height: 1.5,
                          color: c.ink.withValues(alpha: 0.88),
                        ),
                      ),
                    ],
                    if (a.maxAttempts > 1) ...[
                      const SizedBox(height: 12),
                      Text(
                        'Cəhd: ${a.attemptsUsed} / ${a.maxAttempts}'
                        '${a.attemptsLeft > 0 ? ' · qalıb ${a.attemptsLeft}' : ''}',
                        style: theme.textTheme.bodyMedium?.copyWith(
                          fontWeight: FontWeight.w700,
                          color: c.ink.withValues(alpha: 0.85),
                        ),
                      ),
                    ],
                    const SizedBox(height: 20),
                    Text(
                      'Qısa qaydalar',
                      style: theme.textTheme.titleSmall?.copyWith(fontWeight: FontWeight.w800),
                    ),
                    const SizedBox(height: 10),
                    _RuleRow(
                      icon: Icons.timer_outlined,
                      text: a.isFlexibleTiming
                          ? 'Çevik taymer: başladığınız andan ${a.durationMinutes ?? '—'} dəqiqə. Vaxt bitəndə avtomatik təhvil.'
                          : 'Sinxron taymer: hamı eyni pəncərədə. Vaxt bitəndə cavablar avtomatik təhvil verilir.',
                    ),
                    _RuleRow(
                      icon: Icons.phonelink_lock_outlined,
                      text: 'Ekran kilidlənəcək və skrinşot/ekran qeydi bloklanacaq.',
                    ),
                    _RuleRow(
                      icon: Icons.warning_amber_rounded,
                      text: (a.maxLeaveCount != null && a.maxLeaveCount! > 0)
                          ? 'Tətbiqi ${a.maxLeaveCount} dəfədən çox tərk etsəniz imtahan avtomatik bağlanacaq.'
                          : 'İmtahan zamanı tətbiqdən çıxmaq qeydə alınır.',
                    ),
                    _RuleRow(
                      icon: Icons.swipe_outlined,
                      text: a.noBackNavigation
                          ? 'Naviqasiya kilidi: cavabladıqdan sonra geriyə qayıdıb dəyişmək olmaz.'
                          : 'Suallar arasında sürüşdürə və ya naviqatordan keçə bilərsiniz.',
                    ),
                    if (a.maxAttempts > 1)
                      _RuleRow(
                        icon: Icons.replay_outlined,
                        text: 'Maksimum ${a.maxAttempts} cəhd icazə verilir.',
                      ),
                    _RuleRow(
                      icon: Icons.visibility_outlined,
                      text: a.resultsPolicy == 'manual'
                          ? 'Nəticələr admin yayımlayandan sonra görünəcək.'
                          : a.resultsPolicy == 'after_close'
                              ? 'Nəticələr imtahan bitəndən sonra açılacaq.'
                              : 'Nəticələr təhvildən dərhal sonra görünəcək.',
                    ),
                    _RuleRow(icon: Icons.flag_outlined, text: 'Şübhəli sualları bayraqla işarələyin.'),
                  ],
                ],
              ),
            ),
      bottomNavigationBar: action == null
          ? null
          : SafeArea(
              child: Container(
                padding: const EdgeInsets.fromLTRB(16, 12, 16, 14),
                decoration: BoxDecoration(
                  color: c.card,
                  border: Border(top: BorderSide(color: c.line)),
                  boxShadow: [
                    BoxShadow(
                      color: Colors.black.withValues(alpha: 0.05),
                      blurRadius: 14,
                      offset: const Offset(0, -3),
                    ),
                  ],
                ),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    if (a != null && a.windowPhase == 'open' && a.entitled && a.canStart)
                      Padding(
                        padding: const EdgeInsets.only(bottom: 8),
                        child: Text(
                          'Başladıqdan sonra vaxt sayğacı işə düşür',
                          style: TextStyle(color: c.muted, fontSize: 12, fontWeight: FontWeight.w600),
                        ),
                      ),
                    SizedBox(width: double.infinity, child: action),
                  ],
                ),
              ),
            ),
    );
  }

  String _phaseChip(OnlineExamAccess a) {
    switch (a.windowPhase) {
      case 'before':
        return 'Gözləmə';
      case 'open':
        return 'Açıqdır';
      case 'after':
        return 'Bitib';
      default:
        return a.windowPhase;
    }
  }
}

class _StepRail extends StatelessWidget {
  const _StepRail({required this.current});
  final int current;

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    const labels = ['Qeydiyyat', 'Gözləmə', 'İmtahan'];
    return Row(
      children: [
        for (var i = 0; i < labels.length; i++) ...[
          if (i > 0)
            Expanded(
              child: Padding(
                padding: const EdgeInsets.only(bottom: 18),
                child: Container(height: 2, color: i <= current ? c.brand : c.line),
              ),
            ),
          Column(
            children: [
              Container(
                width: 28,
                height: 28,
                alignment: Alignment.center,
                decoration: BoxDecoration(
                  shape: BoxShape.circle,
                  color: i < current ? c.brand : (i == current ? c.brandSoft : c.card),
                  border: Border.all(color: i <= current ? c.brand : c.line, width: 1.5),
                ),
                child: i < current
                    ? Icon(Icons.check, size: 16, color: c.onBrand)
                    : Text(
                        '${i + 1}',
                        style: TextStyle(
                          fontWeight: FontWeight.w800,
                          fontSize: 12,
                          color: i == current ? c.brand : c.muted,
                        ),
                      ),
              ),
              const SizedBox(height: 6),
              Text(
                labels[i],
                style: TextStyle(
                  fontSize: 11,
                  fontWeight: i == current ? FontWeight.w800 : FontWeight.w600,
                  color: i <= current ? c.ink : c.muted,
                ),
              ),
            ],
          ),
        ],
      ],
    );
  }
}

class _RuleRow extends StatelessWidget {
  const _RuleRow({required this.icon, required this.text});
  final IconData icon;
  final String text;

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(icon, size: 20, color: c.brand),
          const SizedBox(width: 10),
          Expanded(
            child: Text(text, style: TextStyle(color: c.ink, height: 1.4, fontSize: 14)),
          ),
        ],
      ),
    );
  }
}

class _InfoChip extends StatelessWidget {
  const _InfoChip({required this.label, required this.color});
  final String label;
  final Color color;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.14),
        borderRadius: BorderRadius.circular(999),
      ),
      child: Text(
        label,
        style: TextStyle(
          color: color,
          fontWeight: FontWeight.w700,
          fontSize: 12,
          letterSpacing: 0.15,
          height: 1.2,
        ),
      ),
    );
  }
}
