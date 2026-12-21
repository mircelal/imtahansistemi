import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:screen_protector/screen_protector.dart';
import 'package:student_app/core/api_errors.dart';
import 'package:student_app/core/config.dart';
import 'package:student_app/core/exam_lock.dart';
import 'package:student_app/core/models.dart';
import 'package:student_app/core/repositories.dart';
import 'package:student_app/design/theme.dart';
import 'package:student_app/features/exams/online_exam_result_view.dart';
import 'package:student_app/features/exams/rich_question_html.dart';
import 'package:wakelock_plus/wakelock_plus.dart';

class OnlineExamPlayerScreen extends ConsumerStatefulWidget {
  const OnlineExamPlayerScreen({super.key, required this.examId, required this.attemptId});
  final int examId;
  final int attemptId;

  @override
  ConsumerState<OnlineExamPlayerScreen> createState() => _OnlineExamPlayerScreenState();
}

class _OnlineExamPlayerScreenState extends ConsumerState<OnlineExamPlayerScreen>
    with WidgetsBindingObserver {
  OnlineAttempt? _attempt;
  final Map<String, String> _answers = {};
  final Set<int> _flagged = {};
  String? _error;
  bool _loading = true;
  bool _submitting = false;
  bool _done = false;
  bool _saving = false;
  DateTime? _lastSavedAt;
  int _secondsLeft = 0;
  int _leaveCount = 0;
  int? _leaveLimit;
  String? _closeReason;
  DateTime? _pausedAt;
  Timer? _tick;
  Timer? _autosave;
  Timer? _heartbeat;
  int _index = 0;
  double _textScale = 1.0;
  bool _warned5 = false;
  bool _warned1 = false;
  final ScrollController _navScroll = ScrollController();

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    SystemChrome.setEnabledSystemUIMode(SystemUiMode.immersiveSticky);
    SystemChrome.setSystemUIChangeCallback((visible) async {
      if (visible && !_done && mounted) {
        await SystemChrome.setEnabledSystemUIMode(SystemUiMode.immersiveSticky);
      }
    });
    _enableExamSecurity();
    _load();
  }

  Future<void> _enableExamSecurity() async {
    try {
      await ScreenProtector.preventScreenshotOn();
      await ScreenProtector.protectDataLeakageOn();
    } catch (_) {}
    try {
      await WakelockPlus.enable();
    } catch (_) {}
    await ExamLock.start();
  }

  Future<void> _disableExamSecurity() async {
    try {
      await ScreenProtector.preventScreenshotOff();
      await ScreenProtector.protectDataLeakageOff();
    } catch (_) {}
    try {
      await WakelockPlus.disable();
    } catch (_) {}
    await ExamLock.stop();
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    SystemChrome.setSystemUIChangeCallback(null);
    SystemChrome.setEnabledSystemUIMode(SystemUiMode.edgeToEdge);
    _disableExamSecurity();
    _tick?.cancel();
    _autosave?.cancel();
    _heartbeat?.cancel();
    _navScroll.dispose();
    super.dispose();
  }

  void _applyHeartbeat(Map<String, dynamic> r) {
    setState(() {
      _leaveCount = (r['leave_count'] as int?) ?? _leaveCount;
      if (r['leave_limit'] != null) _leaveLimit = r['leave_limit'] as int?;
      if (r['seconds_remaining'] != null) _secondsLeft = r['seconds_remaining'] as int;
      if (r['close_reason'] != null) _closeReason = r['close_reason'] as String?;
    });
    if (r['auto_submitted'] == true || r['disqualified'] == true) {
      _onFinished();
    }
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (_done || _attempt == null || _attempt!.status != 'in_progress') return;
    final repo = ref.read(onlineExamRepositoryProvider);
    if (state == AppLifecycleState.paused || state == AppLifecycleState.inactive) {
      _pausedAt ??= DateTime.now();
      repo.heartbeat(widget.attemptId, events: [
        {'event': 'app_paused'},
      ]).then((r) {
        if (mounted) _applyHeartbeat(r);
      }).catchError((_) {});
    } else if (state == AppLifecycleState.resumed) {
      final started = _pausedAt;
      _pausedAt = null;
      final secs = started == null ? 0 : DateTime.now().difference(started).inSeconds;
      SystemChrome.setEnabledSystemUIMode(SystemUiMode.immersiveSticky);
      repo.heartbeat(widget.attemptId, events: [
        {'event': 'app_resumed', 'leave_seconds': secs > 0 ? secs : null},
      ]).then((r) {
        if (!mounted) return;
        _applyHeartbeat(r);
      }).catchError((_) {});
    }
  }

  Future<void> _load() async {
    setState(() => _loading = true);
    try {
      final a = await ref.read(onlineExamRepositoryProvider).getAttempt(widget.attemptId);
      if (!mounted) return;
      _answers
        ..clear()
        ..addAll(a.answers.map((k, v) => MapEntry(k, v?.toString() ?? '')));
      setState(() {
        _attempt = a;
        _secondsLeft = a.secondsRemaining;
        _leaveCount = a.leaveCount;
        _leaveLimit = a.maxLeaveCount;
        _closeReason = a.closeReason;
        _done = a.status != 'in_progress';
        _loading = false;
        _error = null;
      });
      if (!_done) {
        _startTimers();
        WidgetsBinding.instance.addPostFrameCallback((_) => _scrollNavToCurrent());
      } else {
        await _disableExamSecurity();
      }
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = apiErrorMessage(e, fallback: 'Yüklənə bilmədi');
        _loading = false;
      });
    }
  }

  void _startTimers() {
    _tick?.cancel();
    _autosave?.cancel();
    _heartbeat?.cancel();
    _tick = Timer.periodic(const Duration(seconds: 1), (_) {
      if (!mounted || _done) return;
      setState(() {
        if (_secondsLeft > 0) {
          _secondsLeft -= 1;
        } else {
          _autoSubmit();
        }
      });
      _maybeWarnTime();
    });
    _autosave = Timer.periodic(const Duration(seconds: 10), (_) => _flushAnswers(silent: true));
    _heartbeat = Timer.periodic(const Duration(seconds: 20), (_) async {
      if (_done) return;
      try {
        final r = await ref.read(onlineExamRepositoryProvider).heartbeat(widget.attemptId);
        if (!mounted) return;
        _applyHeartbeat(r);
      } catch (_) {}
    });
  }

  Future<void> _flushAnswers({bool silent = false}) async {
    if (_done || _attempt == null) return;
    if (!silent) setState(() => _saving = true);
    try {
      await ref.read(onlineExamRepositoryProvider).saveAnswers(widget.attemptId, Map.from(_answers));
      if (mounted) {
        setState(() {
          _lastSavedAt = DateTime.now();
          _saving = false;
        });
      }
    } catch (_) {
      if (mounted && !silent) setState(() => _saving = false);
    }
  }

  Future<void> _autoSubmit() async {
    if (_done || _submitting) return;
    await _submit(auto: true);
  }

  void _maybeWarnTime() {
    if (_done || !mounted) return;
    if (_secondsLeft <= 60 && !_warned1) {
      _warned1 = true;
      HapticFeedback.heavyImpact();
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Son 1 dəqiqə qalıb'), duration: Duration(seconds: 4)),
      );
    } else if (_secondsLeft <= 300 && !_warned5) {
      _warned5 = true;
      HapticFeedback.mediumImpact();
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('5 dəqiqə qalıb'), duration: Duration(seconds: 3)),
      );
    }
  }

  int get _answeredCount {
    final qs = _attempt?.questions ?? [];
    var n = 0;
    for (final q in qs) {
      final v = (_answers[q.id.toString()] ?? '').trim();
      if (v.isNotEmpty) n++;
    }
    return n;
  }

  List<int> get _unansweredNumbers {
    final qs = _attempt?.questions ?? [];
    return [
      for (final q in qs)
        if ((_answers[q.id.toString()] ?? '').trim().isEmpty) q.number,
    ];
  }

  Future<void> _submit({bool auto = false}) async {
    if (_submitting || _done) return;
    if (!auto) {
      final unanswered = _unansweredNumbers;
      final flagged = _flagged.length;
      final choice = await showDialog<String>(
        context: context,
        builder: (ctx) {
          final c = AppPalette.of(ctx);
          return AlertDialog(
            title: const Text('Təhvil verilsin?'),
            content: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'Cavablanmış: $_answeredCount / ${_attempt?.questions.length ?? 0}',
                  style: const TextStyle(fontWeight: FontWeight.w700),
                ),
                if (unanswered.isNotEmpty) ...[
                  const SizedBox(height: 8),
                  Text(
                    'Boş suallar: ${unanswered.take(12).join(', ')}'
                    '${unanswered.length > 12 ? '…' : ''}',
                    style: TextStyle(color: c.warning, height: 1.35),
                  ),
                ],
                if (flagged > 0) ...[
                  const SizedBox(height: 6),
                  Text('$flagged sual işarələnib.', style: TextStyle(color: c.muted)),
                ],
                const SizedBox(height: 10),
                const Text('Təhvil verdikdən sonra cavabları dəyişmək olmaz.'),
              ],
            ),
            actions: [
              if (unanswered.isNotEmpty)
                TextButton(
                  onPressed: () => Navigator.pop(ctx, 'jump'),
                  child: const Text('Boş suala get'),
                ),
              TextButton(onPressed: () => Navigator.pop(ctx, 'cancel'), child: const Text('İmtahana qayıt')),
              FilledButton(onPressed: () => Navigator.pop(ctx, 'submit'), child: const Text('Təhvil ver')),
            ],
          );
        },
      );
      if (choice == 'jump' && unanswered.isNotEmpty) {
        final qs = _attempt?.questions ?? [];
        final idx = qs.indexWhere((q) => q.number == unanswered.first);
        if (idx >= 0) _goTo(idx);
        return;
      }
      if (choice != 'submit') return;
    }
    setState(() => _submitting = true);
    try {
      await _flushAnswers(silent: true);
      await ref.read(onlineExamRepositoryProvider).submit(widget.attemptId);
      await _onFinished();
    } catch (e) {
      setState(() => _error = apiErrorMessage(e, fallback: 'Təhvil vermək mümkün olmadı'));
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  Future<void> _onFinished() async {
    if (_done) return;
    _tick?.cancel();
    _autosave?.cancel();
    _heartbeat?.cancel();
    SystemChrome.setEnabledSystemUIMode(SystemUiMode.edgeToEdge);
    await _disableExamSecurity();
    final a = await ref.read(onlineExamRepositoryProvider).getAttempt(widget.attemptId);
    if (!mounted) return;
    setState(() {
      _attempt = a;
      _done = true;
      _leaveCount = a.leaveCount;
      _leaveLimit = a.maxLeaveCount;
      _closeReason = a.closeReason ?? _closeReason;
    });
  }

  void _goTo(int i) {
    final qs = _attempt?.questions ?? [];
    if (qs.isEmpty) return;
    final next = i.clamp(0, qs.length - 1);
    // no_back: geriyə yalnız baxmaq üçün icazə — irəli həmişə açıq
    setState(() => _index = next);
    _flushAnswers(silent: true);
    WidgetsBinding.instance.addPostFrameCallback((_) => _scrollNavToCurrent());
  }

  void _scrollNavToCurrent() {
    if (!_navScroll.hasClients) return;
    const itemW = 44.0;
    final target = (_index * itemW) - 80;
    _navScroll.animateTo(
      target.clamp(0.0, _navScroll.position.maxScrollExtent),
      duration: const Duration(milliseconds: 220),
      curve: Curves.easeOut,
    );
  }

  void _onAnswer(String qid, String val) {
    final isMulti = _attempt?.questions.any((q) => q.id.toString() == qid && q.multi) ?? false;
    if (_attempt?.noBackNavigation == true && !isMulti) {
      final prev = (_answers[qid] ?? '').trim();
      if (prev.isNotEmpty && prev != val.trim()) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Naviqasiya kilidi: cavabı dəyişmək olmaz')),
        );
        return;
      }
    }
    HapticFeedback.selectionClick();
    setState(() => _answers[qid] = val);
  }

  String _fmt(int sec) {
    final h = sec ~/ 3600;
    final m = (sec % 3600) ~/ 60;
    final s = sec % 60;
    if (h > 0) {
      return '${h.toString().padLeft(2, '0')}:${m.toString().padLeft(2, '0')}:${s.toString().padLeft(2, '0')}';
    }
    return '${m.toString().padLeft(2, '0')}:${s.toString().padLeft(2, '0')}';
  }

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    final a = _attempt;
    final total = a?.questions.length ?? 0;
    final answered = _answeredCount;

    return PopScope(
      canPop: _done,
      onPopInvokedWithResult: (didPop, _) async {
        if (didPop || _done) return;
        await showDialog<void>(
          context: context,
          builder: (ctx) => AlertDialog(
            title: const Text('İmtahandan çıxmaq olmaz'),
            content: const Text(
              'İmtahan zamanı geriyə qayıtmaq qadağandır. Cavabları təhvil verin və ya imtahanda qalın. '
              'Tətbiqi bağlamaq nəticədə qeyd olunacaq.',
            ),
            actions: [TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Anladım'))],
          ),
        );
      },
      child: Scaffold(
        appBar: AppBar(
          automaticallyImplyLeading: _done,
          title: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                _done ? 'Nəticə' : 'İmtahan',
                style: const TextStyle(fontWeight: FontWeight.w700, letterSpacing: -0.2, fontSize: 17),
              ),
              if (!_done && total > 0)
                Text(
                  '$answered / $total cavab',
                  style: TextStyle(fontSize: 12, color: c.muted, fontWeight: FontWeight.w600),
                ),
            ],
          ),
          actions: [
            if (!_done && a != null) ...[
              IconButton(
                tooltip: 'İşarələ',
                onPressed: () {
                  final q = a.questions[_index.clamp(0, a.questions.length - 1)];
                  setState(() {
                    if (_flagged.contains(q.id)) {
                      _flagged.remove(q.id);
                    } else {
                      _flagged.add(q.id);
                    }
                  });
                  HapticFeedback.lightImpact();
                },
                icon: Icon(
                  _flagged.contains(a.questions[_index.clamp(0, a.questions.length - 1)].id)
                      ? Icons.flag
                      : Icons.flag_outlined,
                  color: _flagged.contains(a.questions[_index.clamp(0, a.questions.length - 1)].id)
                      ? c.warning
                      : null,
                ),
              ),
              PopupMenuButton<String>(
                tooltip: 'Daha çox',
                onSelected: (v) {
                  if (v == 'smaller') {
                    setState(() => _textScale = (_textScale - 0.1).clamp(0.9, 1.45));
                  } else if (v == 'larger') {
                    setState(() => _textScale = (_textScale + 0.1).clamp(0.9, 1.45));
                  } else if (v == 'next_empty') {
                    final unanswered = _unansweredNumbers;
                    if (unanswered.isEmpty) {
                      ScaffoldMessenger.of(context).showSnackBar(
                        const SnackBar(content: Text('Bütün suallar cavablanıb')),
                      );
                      return;
                    }
                    final qs = a.questions;
                    final idx = qs.indexWhere((q) => q.number == unanswered.first);
                    if (idx >= 0) _goTo(idx);
                  } else if (v == 'save') {
                    _flushAnswers();
                  }
                },
                itemBuilder: (_) => const [
                  PopupMenuItem(value: 'larger', child: Text('Böyük şrift (A+)')),
                  PopupMenuItem(value: 'smaller', child: Text('Kiçik şrift (A−)')),
                  PopupMenuItem(value: 'next_empty', child: Text('Növbəti boş sual')),
                  PopupMenuItem(value: 'save', child: Text('İndi saxla')),
                ],
              ),
              Padding(
                padding: const EdgeInsets.only(right: 10),
                child: Center(
                  child: Container(
                    padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                    decoration: BoxDecoration(
                      color: _secondsLeft < 60 ? c.danger.withValues(alpha: 0.12) : c.brandSoft,
                      borderRadius: BorderRadius.circular(10),
                    ),
                    child: Text(
                      _fmt(_secondsLeft),
                      style: TextStyle(
                        fontWeight: FontWeight.w800,
                        fontSize: 15,
                        letterSpacing: 0.4,
                        fontFeatures: const [FontFeature.tabularFigures()],
                        color: _secondsLeft < 60 ? c.danger : c.brand,
                      ),
                    ),
                  ),
                ),
              ),
            ],
          ],
          bottom: !_done && total > 0
              ? PreferredSize(
                  preferredSize: const Size.fromHeight(4),
                  child: LinearProgressIndicator(
                    value: total == 0 ? 0 : answered / total,
                    minHeight: 4,
                    backgroundColor: c.line,
                    color: c.brand,
                  ),
                )
              : null,
        ),
        body: _loading
            ? const Center(child: CircularProgressIndicator())
            : a == null
                ? Center(child: Text(_error ?? 'Tapılmadı'))
                : _done
                    ? OnlineExamResultView(
                        attempt: a,
                        leaveCount: _leaveCount,
                        leaveLimit: _leaveLimit,
                        closeReason: _closeReason ?? a.closeReason,
                        answered: answered,
                        onClose: () => context.go('/exams'),
                        onLobby: () => context.go('/exams/${widget.examId}/online'),
                      )
                    : MediaQuery(
                        data: MediaQuery.of(context).copyWith(
                          textScaler: TextScaler.linear(_textScale),
                        ),
                        child: _QuizView(
                          attempt: a,
                          index: _index,
                          answers: _answers,
                          flagged: _flagged,
                          leaveCount: _leaveCount,
                          leaveLimit: _leaveLimit,
                          error: _error,
                          submitting: _submitting,
                          saving: _saving,
                          lastSavedAt: _lastSavedAt,
                          navScroll: _navScroll,
                          onIndex: _goTo,
                          onAnswer: _onAnswer,
                          onSubmit: () => _submit(),
                          onSaveNow: () => _flushAnswers(),
                        ),
                      ),
      ),
    );
  }
}

class _QuizView extends StatelessWidget {
  const _QuizView({
    required this.attempt,
    required this.index,
    required this.answers,
    required this.flagged,
    required this.leaveCount,
    this.leaveLimit,
    required this.onIndex,
    required this.onAnswer,
    required this.onSubmit,
    required this.onSaveNow,
    required this.navScroll,
    this.error,
    this.submitting = false,
    this.saving = false,
    this.lastSavedAt,
  });

  final OnlineAttempt attempt;
  final int index;
  final Map<String, String> answers;
  final Set<int> flagged;
  final int leaveCount;
  final int? leaveLimit;
  final void Function(int) onIndex;
  final void Function(String qid, String val) onAnswer;
  final VoidCallback onSubmit;
  final VoidCallback onSaveNow;
  final ScrollController navScroll;
  final String? error;
  final bool submitting;
  final bool saving;
  final DateTime? lastSavedAt;

  bool get _noBack => attempt.noBackNavigation;

  bool _answered(OnlineQuestion q) => (answers[q.id.toString()] ?? '').trim().isNotEmpty;

  /// Çoxseçimli sual: hərfi əlavə et / çıxar, nəticə sıralı («CA» → «AC»).
  static String _toggleLetter(String current, String letter) {
    final set = current.toUpperCase().split('').where((ch) => ch.trim().isNotEmpty).toSet();
    if (!set.remove(letter)) set.add(letter);
    return (set.toList()..sort()).join();
  }

  String get _leaveBannerText {
    final limit = leaveLimit;
    if (limit != null && limit > 0) {
      final remaining = (limit - leaveCount).clamp(0, limit);
      if (remaining <= 1) {
        return 'Xəbərdarlıq $leaveCount/$limit — bir də çıxsanız imtahan avtomatik bağlanacaq';
      }
      return 'Tətbiqdən çıxış: $leaveCount/$limit (qalan: $remaining)';
    }
    return 'Tətbiqdən çıxış: $leaveCount dəfə (nəticədə görünəcək)';
  }

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    final qs = attempt.questions;
    if (qs.isEmpty) return const Center(child: Text('Sual yoxdur'));
    final i = index.clamp(0, qs.length - 1);
    final q = qs[i];
    final qid = q.id.toString();
    final selected = answers[qid] ?? '';
    final isLast = i >= qs.length - 1;
    final locked = _noBack && _answered(q) && !q.multi;

    return Column(
      children: [
        if (leaveCount > 0)
          Material(
            color: c.danger.withValues(alpha: 0.12),
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
              child: Row(
                children: [
                  Icon(Icons.warning_amber_rounded, color: c.danger, size: 18),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      _leaveBannerText,
                      style: TextStyle(color: c.danger, fontSize: 12, fontWeight: FontWeight.w600, height: 1.3),
                    ),
                  ),
                ],
              ),
            ),
          ),
        if (_noBack)
          Material(
            color: c.info.withValues(alpha: 0.12),
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 6),
              child: Row(
                children: [
                  Icon(Icons.lock_outline, color: c.info, size: 16),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      'Naviqasiya kilidi: cavabladıqdan sonra dəyişmək olmaz',
                      style: TextStyle(color: c.info, fontSize: 11, fontWeight: FontWeight.w600),
                    ),
                  ),
                ],
              ),
            ),
          ),
        SizedBox(
          height: 52,
          child: ListView.builder(
            controller: navScroll,
            scrollDirection: Axis.horizontal,
            padding: const EdgeInsets.fromLTRB(12, 8, 12, 4),
            itemCount: qs.length,
            itemBuilder: (context, idx) {
              final qq = qs[idx];
              final cur = idx == i;
              final done = _answered(qq);
              final mark = flagged.contains(qq.id);
              // no_back: geriyə yalnız artıq görülən/cavablanan; irəli açıq
              final canTap = !_noBack || idx >= i || done;
              Color bg;
              Color fg;
              if (cur) {
                bg = c.brand;
                fg = c.onBrand;
              } else if (done) {
                bg = c.success.withValues(alpha: 0.18);
                fg = c.success;
              } else {
                bg = c.card;
                fg = c.muted;
              }
              return Padding(
                padding: const EdgeInsets.only(right: 6),
                child: InkWell(
                  onTap: canTap ? () => onIndex(idx) : null,
                  borderRadius: BorderRadius.circular(12),
                  child: Opacity(
                    opacity: canTap ? 1 : 0.45,
                    child: Container(
                      width: 40,
                      alignment: Alignment.center,
                      decoration: BoxDecoration(
                        color: bg,
                        borderRadius: BorderRadius.circular(12),
                        border: Border.all(color: cur ? c.brand : (mark ? c.warning : c.line), width: mark || cur ? 1.5 : 1),
                      ),
                      child: Stack(
                        alignment: Alignment.center,
                        children: [
                          Text(
                            '${qq.number}',
                            style: TextStyle(fontWeight: FontWeight.w800, fontSize: 13, color: fg),
                          ),
                          if (mark)
                            Positioned(
                              right: 4,
                              top: 4,
                              child: Icon(Icons.circle, size: 6, color: cur ? c.onBrand : c.warning),
                            ),
                        ],
                      ),
                    ),
                  ),
                ),
              );
            },
          ),
        ),
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 0, 16, 4),
          child: Row(
            children: [
              Text(
                saving
                    ? 'Saxlanılır…'
                    : (lastSavedAt != null ? 'Avtosaxlama aktivdir' : 'Cavablar avtomatik saxlanır'),
                style: TextStyle(fontSize: 11, color: c.muted, fontWeight: FontWeight.w600),
              ),
              const Spacer(),
              TextButton(
                onPressed: onSaveNow,
                style: TextButton.styleFrom(
                  visualDensity: VisualDensity.compact,
                  padding: const EdgeInsets.symmetric(horizontal: 8),
                ),
                child: const Text('İndi saxla', style: TextStyle(fontSize: 12)),
              ),
            ],
          ),
        ),
        Expanded(
          child: GestureDetector(
            onHorizontalDragEnd: (details) {
              final v = details.primaryVelocity ?? 0;
              if (v < -280 && i < qs.length - 1) {
                HapticFeedback.selectionClick();
                onIndex(i + 1);
              } else if (v > 280 && i > 0 && !_noBack) {
                HapticFeedback.selectionClick();
                onIndex(i - 1);
              }
            },
            child: ListView(
              padding: const EdgeInsets.fromLTRB(20, 8, 20, 20),
              children: [
                Row(
                  children: [
                    Text(
                      'Sual ${q.number} / ${qs.length}',
                      style: TextStyle(
                        color: c.muted,
                        fontWeight: FontWeight.w600,
                        fontSize: 13,
                        letterSpacing: 0.2,
                      ),
                    ),
                    const Spacer(),
                    if (locked)
                      _TypeChip(label: 'Kilidli', color: c.muted)
                    else if (q.qtype == 'essay')
                      _TypeChip(label: 'Açıq sual', color: c.info)
                    else if (q.qtype == 'tf')
                      _TypeChip(label: 'Doğru / Yanlış', color: c.brand)
                    else if (q.qtype == 'grid_in')
                      _TypeChip(label: 'Qısa cavab', color: c.warning),
                  ],
                ),
                const SizedBox(height: 10),
                RichQuestionHtml(
                  html: q.stem,
                  fontSize: 17.5,
                  fontWeight: FontWeight.w600,
                  color: c.ink,
                  baseUrl: AppConfig.apiOrigin,
                ),
                const SizedBox(height: 18),
                if (q.multi)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 10),
                    child: Text(
                      'Bir neçə düzgün cavab ola bilər — hamısını seçin',
                      style: TextStyle(color: c.accent, fontSize: 13, fontWeight: FontWeight.w700),
                    ),
                  ),
                if (q.qtype == 'essay' || q.qtype == 'grid_in')
                  TextFormField(
                    key: ValueKey('ans-$qid-${q.qtype}'),
                    initialValue: selected,
                    enabled: !locked,
                    maxLines: q.qtype == 'essay' ? 10 : 1,
                    textInputAction: q.qtype == 'essay' ? TextInputAction.newline : TextInputAction.done,
                    decoration: InputDecoration(
                      hintText: q.qtype == 'essay' ? 'Cavabınızı buraya yazın…' : 'Cavabı daxil edin',
                      filled: true,
                      fillColor: c.card,
                      border: OutlineInputBorder(borderRadius: BorderRadius.circular(14)),
                      contentPadding: const EdgeInsets.all(16),
                    ),
                    onChanged: locked ? null : (v) => onAnswer(qid, v),
                  )
                else
                  ...q.optionEntries.map((e) {
                    final letter = e.key.toUpperCase();
                    final label = e.value;
                    final sel = q.multi
                        ? selected.toUpperCase().contains(letter)
                        : selected.toUpperCase() == letter;
                    return Padding(
                      padding: const EdgeInsets.only(bottom: 10),
                      child: Material(
                        color: sel ? c.accentSoft : c.card,
                        borderRadius: BorderRadius.circular(14),
                        child: InkWell(
                          onTap: locked ? null : () => onAnswer(qid, q.multi ? _toggleLetter(selected, letter) : letter),
                          borderRadius: BorderRadius.circular(14),
                          child: Container(
                            constraints: const BoxConstraints(minHeight: 56),
                            padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 14),
                            decoration: BoxDecoration(
                              borderRadius: BorderRadius.circular(14),
                              border: Border.all(color: sel ? c.accent : c.line, width: sel ? 2 : 1),
                            ),
                            child: Row(
                              children: [
                                CircleAvatar(
                                  radius: 16,
                                  backgroundColor: sel ? c.accent : c.line,
                                  child: Text(
                                    letter,
                                    style: TextStyle(
                                      fontSize: 13,
                                      color: sel ? Colors.white : c.ink,
                                      fontWeight: FontWeight.w800,
                                    ),
                                  ),
                                ),
                                const SizedBox(width: 12),
                                Expanded(
                                  child: RichQuestionHtml(
                                    html: label,
                                    fontSize: 15.5,
                                    color: c.ink,
                                    baseUrl: AppConfig.apiOrigin,
                                  ),
                                ),
                                if (sel) Icon(Icons.check_circle, color: c.accent, size: 22),
                              ],
                            ),
                          ),
                        ),
                      ),
                    );
                  }),
                if (error != null) ...[
                  const SizedBox(height: 12),
                  Text(error!, style: TextStyle(color: c.danger)),
                ],
              ],
            ),
          ),
        ),
        SafeArea(
          top: false,
          child: Container(
            padding: const EdgeInsets.fromLTRB(12, 10, 12, 12),
            decoration: BoxDecoration(
              color: c.card,
              border: Border(top: BorderSide(color: c.line)),
            ),
            child: Row(
              children: [
                if (!_noBack) ...[
                  OutlinedButton(
                    style: OutlinedButton.styleFrom(minimumSize: const Size(88, 48)),
                    onPressed: i > 0 ? () => onIndex(i - 1) : null,
                    child: const Text('Əvvəlki'),
                  ),
                  const SizedBox(width: 8),
                ],
                Expanded(
                  child: isLast
                      ? FilledButton(
                          style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(48)),
                          onPressed: submitting ? null : onSubmit,
                          child: Text(submitting ? 'Göndərilir…' : 'Təhvil ver'),
                        )
                      : FilledButton(
                          style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(48)),
                          onPressed: () => onIndex(i + 1),
                          child: const Text('Növbəti'),
                        ),
                ),
                if (!isLast) ...[
                  const SizedBox(width: 8),
                  IconButton.filledTonal(
                    tooltip: 'Təhvil ver',
                    style: IconButton.styleFrom(minimumSize: const Size(48, 48)),
                    onPressed: submitting ? null : onSubmit,
                    icon: const Icon(Icons.upload_rounded),
                  ),
                ],
              ],
            ),
          ),
        ),
      ],
    );
  }
}

class _TypeChip extends StatelessWidget {
  const _TypeChip({required this.label, required this.color});
  final String label;
  final Color color;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.12),
        borderRadius: BorderRadius.circular(999),
      ),
      child: Text(label, style: TextStyle(color: color, fontSize: 11, fontWeight: FontWeight.w700)),
    );
  }
}

