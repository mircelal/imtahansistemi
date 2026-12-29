import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:student_app/core/api_errors.dart';
import 'package:student_app/core/models.dart';
import 'package:student_app/core/repositories.dart';
import 'package:student_app/design/theme.dart';
import 'package:student_app/features/auth/auth_controller.dart';

String gradeName(int g) => '$g-${const {3: 'cü', 4: 'cü', 6: 'cı', 9: 'cu', 10: 'cu'}[g] ?? 'ci'} sinif';

final _grades = {for (var g = 1; g <= 11; g++) g: gradeName(g)};
const _sections = {'az': 'Azərbaycan', 'rus': 'Rus'};
const _languages = {'ingilis': 'İngilis', 'alman': 'Alman', 'fransiz': 'Fransız', 'rus': 'Rus'};

String studySummary(StudentProfile p) => [
      _grades[p.gradeLevel] ?? p.gradeLabel,
      _sections[p.languageSection],
      _languages[p.foreignLanguage],
    ].whereType<String>().where((s) => s.isNotEmpty).join(' · ');

class StudyChoice {
  StudyChoice(StudentProfile p)
      : grade = _grades.containsKey(p.gradeLevel) ? p.gradeLevel : null,
        section = _sections.containsKey(p.languageSection) ? p.languageSection : null,
        language = _languages.containsKey(p.foreignLanguage) ? p.foreignLanguage : null;
  int? grade;
  String? section;
  String? language;

  bool get complete => grade != null && section != null;
}

class StudyFields extends StatefulWidget {
  const StudyFields({super.key, required this.choice, this.onChanged});
  final StudyChoice choice;
  final VoidCallback? onChanged;

  @override
  State<StudyFields> createState() => _StudyFieldsState();
}

class _StudyFieldsState extends State<StudyFields> {
  Widget _field<T>(String label, T? value, Map<T, String> options, ValueChanged<T?> set) => Padding(
        padding: const EdgeInsets.only(bottom: 12),
        child: DropdownButtonFormField<T>(
          initialValue: value,
          isExpanded: true,
          decoration: InputDecoration(labelText: label),
          items: [for (final e in options.entries) DropdownMenuItem(value: e.key, child: Text(e.value))],
          onChanged: (v) {
            setState(() => set(v));
            widget.onChanged?.call();
          },
        ),
      );

  @override
  Widget build(BuildContext context) {
    final c = widget.choice;
    return Column(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        _field('Sinif', c.grade, _grades, (v) => c.grade = v),
        _field('Bölmə', c.section, _sections, (v) => c.section = v),
        _field('Xarici dil', c.language, _languages, (v) => c.language = v),
      ],
    );
  }
}

/// Sinfi və ya bölməsi boş olan şagirdə sessiyada bir dəfə seçim təklif edir.
class StudyPrompt extends ConsumerStatefulWidget {
  const StudyPrompt({super.key, required this.child});
  final Widget child;

  @override
  ConsumerState<StudyPrompt> createState() => _StudyPromptState();
}

class _StudyPromptState extends ConsumerState<StudyPrompt> {
  bool _asked = false;

  @override
  void initState() {
    super.initState();
    ref.listenManual(profileProvider, (_, next) {
      final p = next.asData?.value;
      if (_asked || p == null || !p.hasStudyFields || StudyChoice(p).complete) return;
      _asked = true;
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted) _ask(StudyChoice(p));
      });
      WidgetsBinding.instance.ensureVisualUpdate();
    }, fireImmediately: true);
  }

  Future<void> _ask(StudyChoice choice) async {
    final ok = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      backgroundColor: AppPalette.of(context).surface,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setModal) => SafeArea(
          child: SingleChildScrollView(
            padding: const EdgeInsets.fromLTRB(20, 0, 20, 16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text('Sinfinizi və bölmənizi seçin',
                    style: Theme.of(ctx).textTheme.titleLarge?.copyWith(fontWeight: FontWeight.w800)),
                const SizedBox(height: 4),
                const Text('Sizə uyğun imtahanlar və kurslar göstəriləcək.'),
                const SizedBox(height: 20),
                StudyFields(choice: choice, onChanged: () => setModal(() {})),
                FilledButton(
                  onPressed: choice.complete ? () => Navigator.pop(ctx, true) : null,
                  child: const Text('Yadda saxla'),
                ),
                TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Sonra')),
              ],
            ),
          ),
        ),
      ),
    );
    if (ok != true || !mounted) return;
    try {
      await ref.read(portalRepositoryProvider).updateProfile(
            gradeLevel: choice.grade,
            languageSection: choice.section,
            foreignLanguage: choice.language,
          );
      if (!mounted) return;
      ref.read(studyRevisionProvider.notifier).state++;
      ref.invalidate(profileProvider);
      ref.invalidate(homeFeedProvider);
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(apiErrorMessage(e, fallback: 'Saxlanılmadı'))));
      }
    }
  }

  @override
  Widget build(BuildContext context) => widget.child;
}
