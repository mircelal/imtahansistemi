import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:image_picker/image_picker.dart';
import 'package:student_app/core/api_errors.dart';
import 'package:student_app/core/date_format.dart';
import 'package:student_app/core/models.dart';
import 'package:student_app/core/repositories.dart';
import 'package:student_app/design/theme.dart';
import 'package:student_app/features/shell/main_shell.dart';

final selfCheckExamsProvider = FutureProvider.autoDispose<SelfCheckExams>((ref) {
  return ref.read(onlineExamRepositoryProvider).selfCheckExams();
});

final selfCheckFormProvider = FutureProvider.autoDispose.family<SelfCheckForm, int>((ref, examId) {
  return ref.read(onlineExamRepositoryProvider).selfCheckForm(examId);
});

class _NoteBox extends StatelessWidget {
  const _NoteBox(this.text);
  final String text;

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(color: c.accentSoft, borderRadius: BorderRadius.circular(16)),
      child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Icon(Icons.info_outline_rounded, size: 20, color: c.warning),
        const SizedBox(width: 10),
        Expanded(child: Text(text, style: TextStyle(color: c.ink, fontSize: 13, height: 1.35))),
      ]),
    );
  }
}

/// Tab kökü: şagirdin imtahanları, sonuncu alınan birinci.
class SelfCheckScreen extends ConsumerWidget {
  const SelfCheckScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final c = AppPalette.of(context);
    final async = ref.watch(selfCheckExamsProvider);
    return Scaffold(
      appBar: studentAppBar(context, 'Yoxlama'),
      body: RefreshIndicator(
        onRefresh: () => ref.refresh(selfCheckExamsProvider.future),
        child: async.when(
          loading: () => const Center(child: CircularProgressIndicator()),
          error: (e, _) => ListView(children: [
            Padding(padding: const EdgeInsets.all(24), child: Text(apiErrorMessage(e))),
          ]),
          data: (data) => ListView(
            padding: const EdgeInsets.fromLTRB(20, 8, 20, 28),
            children: [
              Text(
                'İmtahandan sonra kitabçanızdakı cavabların şəklini çəkin — sistem ilkin nəticəni göstərəcək.',
                style: TextStyle(color: c.muted, height: 1.35),
              ),
              const SizedBox(height: 12),
              _NoteBox(data.note),
              const SizedBox(height: 16),
              if (data.exams.isEmpty)
                Padding(
                  padding: const EdgeInsets.all(24),
                  child: Text(
                    'Hələ iştirak etdiyiniz imtahan yoxdur.',
                    textAlign: TextAlign.center,
                    style: TextStyle(color: c.muted),
                  ),
                ),
              for (final (i, e) in data.exams.indexed) ...[
                _ExamTile(exam: e, latest: i == 0),
                const SizedBox(height: 10),
              ],
            ],
          ),
        ),
      ),
    );
  }
}

class _ExamTile extends StatelessWidget {
  const _ExamTile({required this.exam, required this.latest});
  final SelfCheckExam exam;
  final bool latest;

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    final reason = !exam.hasAnswerKey
        ? 'Cavablar hələ yüklənməyib'
        : !exam.available
            ? 'Yoxlama ${formatDateTime(exam.availableFrom)} açılır'
            : null;
    return Material(
      color: c.card,
      borderRadius: BorderRadius.circular(18),
      child: InkWell(
        borderRadius: BorderRadius.circular(18),
        onTap: exam.available ? () => context.push('/check/${exam.examId}') : null,
        child: Container(
          padding: const EdgeInsets.all(16),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(18),
            border: Border.all(color: latest && exam.available ? c.brand : c.line),
          ),
          child: Row(children: [
            Expanded(
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                if (latest)
                  Text('Sonuncu imtahan',
                      style: TextStyle(color: c.brand, fontSize: 12, fontWeight: FontWeight.w700)),
                Text(exam.title,
                    style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w800)),
                if (exam.sittingAt != null)
                  Text(formatDateTime(exam.sittingAt), style: TextStyle(color: c.muted)),
                if (reason != null)
                  Padding(
                    padding: const EdgeInsets.only(top: 4),
                    child: Text(reason, style: TextStyle(color: c.warning, fontSize: 12)),
                  ),
              ]),
            ),
            Icon(Icons.chevron_right_rounded, color: exam.available ? c.brand : c.line),
          ]),
        ),
      ),
    );
  }
}

/// Şəkil → oxunan cavablar → əl ilə düzəliş → yoxla.
class SelfCheckExamScreen extends ConsumerStatefulWidget {
  const SelfCheckExamScreen({super.key, required this.examId});
  final int examId;

  @override
  ConsumerState<SelfCheckExamScreen> createState() => _SelfCheckExamScreenState();
}

class _SelfCheckExamScreenState extends ConsumerState<SelfCheckExamScreen> {
  final _images = <(List<int>, String)>[];
  final _choice = <int, String>{};
  final _text = <int, TextEditingController>{};
  String? _variant;
  bool _reading = false;
  bool _checking = false;

  @override
  void dispose() {
    for (final t in _text.values) {
      t.dispose();
    }
    super.dispose();
  }

  TextEditingController _ctrl(int n) => _text.putIfAbsent(n, TextEditingController.new);

  void _snack(String msg) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(msg)));
  }

  Future<void> _addPhotos(ImageSource source) async {
    final picker = ImagePicker();
    final files = source == ImageSource.camera
        ? [await picker.pickImage(source: source, maxWidth: 2000, maxHeight: 2000, imageQuality: 80)]
        : await picker.pickMultiImage(maxWidth: 2000, maxHeight: 2000, imageQuality: 80);
    for (final f in files.whereType<XFile>()) {
      if (_images.length >= 8) break;
      _images.add((await f.readAsBytes(), f.name));
    }
    if (mounted) setState(() {});
  }

  Future<void> _read(SelfCheckForm form) async {
    if (_images.isEmpty) return;
    setState(() => _reading = true);
    try {
      final r = await ref.read(onlineExamRepositoryProvider).selfCheckRead(widget.examId, _images);
      setState(() {
        if (r.variant != null && form.variants.contains(r.variant)) _variant = r.variant;
        for (final q in form.questions) {
          final v = r.answers['${q.n}'] ?? '';
          if (q.isChoice) {
            if (form.options.contains(v)) {
              _choice[q.n] = v;
            } else {
              _choice.remove(q.n);
            }
          } else {
            _ctrl(q.n).text = v;
          }
        }
      });
      _snack('Cavablar oxundu — yoxlayın və lazım olsa düzəldin');
    } catch (e) {
      _snack(apiErrorMessage(e));
    } finally {
      if (mounted) setState(() => _reading = false);
    }
  }

  Future<void> _check(SelfCheckForm form) async {
    setState(() => _checking = true);
    try {
      final answers = <String, String>{
        for (final q in form.questions)
          '${q.n}': q.isChoice ? (_choice[q.n] ?? '') : _ctrl(q.n).text.trim(),
      };
      final res = await ref.read(onlineExamRepositoryProvider).selfCheck(
            widget.examId,
            variant: _variant ?? (form.variants.isNotEmpty ? form.variants.first : null),
            answers: answers,
          );
      if (!mounted) return;
      ref.invalidate(selfCheckFormProvider(widget.examId));
      await Navigator.of(context).push(MaterialPageRoute<void>(
        builder: (_) => SelfCheckResultScreen(title: form.title, result: res),
      ));
    } catch (e) {
      _snack(apiErrorMessage(e));
    } finally {
      if (mounted) setState(() => _checking = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    final async = ref.watch(selfCheckFormProvider(widget.examId));
    return Scaffold(
      appBar: studentAppBar(context, 'Yoxlama'),
      body: async.when(
        loading: () => const Center(child: CircularProgressIndicator()),
        error: (e, _) => Center(
          child: Padding(padding: const EdgeInsets.all(24), child: Text(apiErrorMessage(e))),
        ),
        data: (form) {
          final hasEssay = form.questions.any((q) => q.isEssay);
          return ListView(
            padding: const EdgeInsets.fromLTRB(20, 8, 20, 40),
            children: [
              Text(form.title,
                  style: Theme.of(context).textTheme.titleLarge?.copyWith(fontWeight: FontWeight.w800)),
              const SizedBox(height: 12),
              _NoteBox(form.note),
              const SizedBox(height: 16),
              Text('1. Kitabçanın şəklini çəkin',
                  style: Theme.of(context).textTheme.titleSmall?.copyWith(fontWeight: FontWeight.w800)),
              const SizedBox(height: 8),
              Row(children: [
                Expanded(
                  child: OutlinedButton.icon(
                    onPressed: _images.length >= 8 ? null : () => _addPhotos(ImageSource.camera),
                    icon: const Icon(Icons.photo_camera_outlined),
                    label: const Text('Şəkil çək'),
                  ),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: OutlinedButton.icon(
                    onPressed: _images.length >= 8 ? null : () => _addPhotos(ImageSource.gallery),
                    icon: const Icon(Icons.photo_library_outlined),
                    label: const Text('Qalereya'),
                  ),
                ),
              ]),
              if (_images.isNotEmpty) ...[
                const SizedBox(height: 10),
                Wrap(spacing: 8, runSpacing: 8, children: [
                  for (final (i, _) in _images.indexed)
                    InputChip(
                      label: Text('Səhifə ${i + 1}'),
                      onDeleted: () => setState(() => _images.removeAt(i)),
                    ),
                ]),
                const SizedBox(height: 10),
                FilledButton.icon(
                  onPressed: _reading ? null : () => _read(form),
                  icon: _reading
                      ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2))
                      : const Icon(Icons.auto_awesome_outlined),
                  label: Text(_reading ? 'Oxunur…' : 'Şəkillərdən cavabları oxu'),
                ),
              ],
              const SizedBox(height: 20),
              Text('2. Cavabları yoxlayın (əllə də daxil etmək olar)',
                  style: Theme.of(context).textTheme.titleSmall?.copyWith(fontWeight: FontWeight.w800)),
              if (form.variants.length > 1) ...[
                const SizedBox(height: 8),
                Wrap(spacing: 8, children: [
                  Text('Variant:', style: TextStyle(color: c.muted)),
                  for (final v in form.variants)
                    ChoiceChip(
                      label: Text(v),
                      selected: (_variant ?? form.variants.first) == v,
                      onSelected: (_) => setState(() => _variant = v),
                    ),
                ]),
              ],
              if (hasEssay) ...[
                const SizedBox(height: 8),
                Text(
                  form.essayAiLeft > 0
                      ? 'Açıq (yazılı) cavablar süni intellektlə daha ${form.essayAiLeft} dəfə yoxlana bilər.'
                      : 'Açıq cavablar artıq 2 dəfə yoxlanıb — onların əvvəlki balı əlavə olunur.',
                  style: TextStyle(color: c.muted, fontSize: 12),
                ),
              ],
              const SizedBox(height: 8),
              for (final q in form.questions) _questionRow(context, form, q),
              const SizedBox(height: 20),
              FilledButton(
                onPressed: _checking ? null : () => _check(form),
                style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(52)),
                child: Text(_checking ? 'Yoxlanılır…' : 'Yoxla'),
              ),
            ],
          );
        },
      ),
    );
  }

  Widget _questionRow(BuildContext context, SelfCheckForm form, SelfCheckQuestion q) {
    final c = AppPalette.of(context);
    final label = SizedBox(
      width: 36,
      child: Text('${q.n}.', style: const TextStyle(fontWeight: FontWeight.w800)),
    );
    if (q.isChoice) {
      return Padding(
        padding: const EdgeInsets.symmetric(vertical: 4),
        child: Row(children: [
          label,
          Expanded(
            child: Wrap(spacing: 6, children: [
              for (final o in form.options)
                ChoiceChip(
                  label: Text(o),
                  selected: _choice[q.n] == o,
                  visualDensity: VisualDensity.compact,
                  onSelected: (sel) => setState(() => sel ? _choice[q.n] = o : _choice.remove(q.n)),
                ),
            ]),
          ),
        ]),
      );
    }
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 6),
      child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Padding(padding: const EdgeInsets.only(top: 14), child: label),
        Expanded(
          child: TextField(
            controller: _ctrl(q.n),
            minLines: q.isEssay ? 3 : 1,
            maxLines: q.isEssay ? 8 : 1,
            textCapitalization: q.isEssay ? TextCapitalization.sentences : TextCapitalization.characters,
            decoration: InputDecoration(
              hintText: q.isEssay ? 'Açıq sualın cavabı' : 'Cavab',
              hintStyle: TextStyle(color: c.muted),
              border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
              isDense: true,
            ),
          ),
        ),
      ]),
    );
  }
}

String _fmt(double v) => v == v.roundToDouble() ? v.toStringAsFixed(0) : v.toStringAsFixed(1);

class SelfCheckResultScreen extends StatelessWidget {
  const SelfCheckResultScreen({super.key, required this.title, required this.result});
  final String title;
  final SelfCheckResult result;

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    final r = result;
    return Scaffold(
      appBar: AppBar(title: const Text('Nəticə')),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(20, 8, 20, 40),
        children: [
          Text(title, style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w800)),
          const SizedBox(height: 12),
          Container(
            padding: const EdgeInsets.all(20),
            decoration: BoxDecoration(color: c.brandSoft, borderRadius: BorderRadius.circular(20)),
            child: Column(children: [
              Text('${_fmt(r.score)} / ${_fmt(r.maxScore)}',
                  style: Theme.of(context)
                      .textTheme
                      .headlineMedium
                      ?.copyWith(fontWeight: FontWeight.w900, color: c.brand)),
              Text('İlkin bal', style: TextStyle(color: c.muted)),
            ]),
          ),
          if (r.subjects.isNotEmpty) ...[
            const SizedBox(height: 12),
            for (final s in r.subjects)
              ListTile(
                dense: true,
                contentPadding: EdgeInsets.zero,
                title: Text(s.code),
                trailing: Text('${_fmt(s.earned)} / ${_fmt(s.max)}',
                    style: const TextStyle(fontWeight: FontWeight.w700)),
              ),
          ],
          const SizedBox(height: 12),
          _NoteBox(r.note),
          const SizedBox(height: 12),
          for (final q in r.questions)
            ListTile(
              dense: true,
              contentPadding: EdgeInsets.zero,
              leading: _statusIcon(c, q),
              title: Text('${q.n}. ${q.answer.isEmpty ? '—' : q.answer}',
                  maxLines: q.type == 'essay' ? 2 : 1, overflow: TextOverflow.ellipsis),
              subtitle: q.note != null ? Text(q.note!, maxLines: 3, overflow: TextOverflow.ellipsis) : null,
              trailing: Text('${_fmt(q.earned)} / ${_fmt(q.max)}'),
            ),
        ],
      ),
    );
  }

  Widget _statusIcon(AppPalette c, SelfCheckQuestionResult q) {
    if (q.status == 'essay') return Icon(Icons.edit_note_rounded, color: c.info);
    if (q.status == 'blank') return Icon(Icons.remove_circle_outline, color: c.muted);
    if (q.status == 'wrong' || q.earned <= 0) return Icon(Icons.cancel_rounded, color: c.danger);
    return Icon(Icons.check_circle_rounded, color: c.success);
  }
}
