import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:student_app/core/api_errors.dart';
import 'package:student_app/design/theme.dart';
import 'package:student_app/features/auth/auth_chrome.dart';
import 'package:student_app/features/auth/auth_controller.dart';

class RegisterScreen extends ConsumerStatefulWidget {
  const RegisterScreen({super.key});

  @override
  ConsumerState<RegisterScreen> createState() => _RegisterScreenState();
}

class _RegisterScreenState extends ConsumerState<RegisterScreen>
    with SingleTickerProviderStateMixin {
  final _formKey = GlobalKey<FormState>();
  final _fin = TextEditingController();
  final _name = TextEditingController();
  final _password = TextEditingController();
  final _email = TextEditingController();
  int? _grade;
  String? _section;
  int? _regionId;
  int? _areaId;
  bool _obscure = true;
  bool _submitting = false;
  String? _error;

  late final AnimationController _motion;
  late final Animation<double> _fade;
  late final Animation<Offset> _slide;

  @override
  void initState() {
    super.initState();
    _motion = AnimationController(vsync: this, duration: const Duration(milliseconds: 700));
    _fade = CurvedAnimation(parent: _motion, curve: Curves.easeOutCubic);
    _slide = Tween<Offset>(begin: const Offset(0, 0.05), end: Offset.zero).animate(
      CurvedAnimation(parent: _motion, curve: Curves.easeOutCubic),
    );
    _motion.forward();
  }

  @override
  void dispose() {
    _motion.dispose();
    _fin.dispose();
    _name.dispose();
    _password.dispose();
    _email.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    FocusScope.of(context).unfocus();
    if (!(_formKey.currentState?.validate() ?? false)) return;
    if (_grade == null || _section == null) {
      setState(() => _error = 'Sinif və bölməni seçin');
      return;
    }
    setState(() {
      _error = null;
      _submitting = true;
    });
    try {
      await ref.read(authStateProvider.notifier).register(
            finCode: _fin.text.trim().toUpperCase(),
            fullName: _name.text.trim(),
            password: _password.text,
            email: _email.text.trim().isEmpty ? null : _email.text.trim(),
            preferredRegionId: _regionId,
            preferredAreaId: _areaId,
            gradeLevel: _grade,
            languageSection: _section,
          );
      if (_regionId != null) {
        ref.read(filterRegionProvider.notifier).state = _regionId;
      }
      if (_areaId != null) {
        ref.read(filterAreaProvider.notifier).state = _areaId;
      }
      if (mounted) context.go('/home');
    } catch (e) {
      if (mounted) {
        setState(() => _error = apiErrorMessage(e, fallback: 'Qeydiyyat alınmadı'));
      }
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final regions = ref.watch(regionsProvider);
    final areas = _regionId == null ? null : ref.watch(areasProvider(_regionId!));

    return Scaffold(
      body: AuthAtmosphere(
        child: FadeTransition(
          opacity: _fade,
          child: SlideTransition(
            position: _slide,
            child: AuthPageBody(
              child: Form(
                key: _formKey,
                child: LayoutBuilder(
                  builder: (context, constraints) {
                    final titleSize = (constraints.maxWidth * 0.09).clamp(28.0, 38.0);
                    return ListView(
                      keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
                      children: [
                        AuthBackBar(onBack: () => context.go('/onboarding')),
                        const SizedBox(height: 24),
                        const AuthIconBadge(icon: Icons.person_add_alt_1_rounded),
                        const SizedBox(height: 22),
                        Text(
                          'Hesab yaradın',
                          style: Theme.of(context).textTheme.displayLarge?.copyWith(
                                color: Colors.white,
                                fontWeight: FontWeight.w700,
                                height: 1.05,
                                letterSpacing: -1.0,
                                fontSize: titleSize,
                              ),
                        ),
                        const SizedBox(height: 10),
                        Text(
                          'FIN kodu ilə 1 dəqiqəyə qeydiyyatdan keçin. Sonra sinfinizə və bölgənizə uyğun imtahanları görəcəksiniz.',
                          style: Theme.of(context).textTheme.titleMedium?.copyWith(
                                color: Colors.white.withValues(alpha: 0.86),
                                height: 1.4,
                                fontWeight: FontWeight.w400,
                              ),
                        ),
                        const SizedBox(height: 28),
                        const AuthSectionLabel('Şəxsiyyət'),
                        const SizedBox(height: 12),
                        TextFormField(
                          controller: _fin,
                          style: const TextStyle(color: Colors.white, letterSpacing: 1.2),
                          cursorColor: AppColors.accent,
                          textCapitalization: TextCapitalization.characters,
                          maxLength: 7,
                          inputFormatters: [
                            FilteringTextInputFormatter.allow(RegExp(r'[A-Za-z0-9]')),
                            LengthLimitingTextInputFormatter(7),
                          ],
                          decoration: authFieldDecoration(
                            label: 'FIN kodu',
                            hint: 'Məs: 1ABC2DE',
                            counterText: '',
                            prefixIcon: const Icon(Icons.badge_outlined),
                          ),
                          validator: (v) {
                            if (v == null || v.trim().length != 7) return 'FIN 7 simvol olmalıdır';
                            return null;
                          },
                        ),
                        const SizedBox(height: 12),
                        TextFormField(
                          controller: _name,
                          style: const TextStyle(color: Colors.white),
                          cursorColor: AppColors.accent,
                          textCapitalization: TextCapitalization.words,
                          decoration: authFieldDecoration(
                            label: 'Ad, soyad',
                            prefixIcon: const Icon(Icons.person_outline),
                          ),
                          validator: (v) {
                            if (v == null || v.trim().length < 2) return 'Adınızı daxil edin';
                            return null;
                          },
                        ),
                        const SizedBox(height: 12),
                        TextFormField(
                          controller: _password,
                          style: const TextStyle(color: Colors.white),
                          cursorColor: AppColors.accent,
                          obscureText: _obscure,
                          decoration: authFieldDecoration(
                            label: 'Şifrə',
                            helperText: 'Ən azı 6 simvol',
                            prefixIcon: const Icon(Icons.lock_outline),
                            suffixIcon: IconButton(
                              onPressed: () => setState(() => _obscure = !_obscure),
                              icon: Icon(
                                _obscure
                                    ? Icons.visibility_outlined
                                    : Icons.visibility_off_outlined,
                              ),
                            ),
                          ),
                          validator: (v) {
                            if (v == null || v.length < 6) return 'Şifrə ən azı 6 simvol';
                            return null;
                          },
                        ),
                        const SizedBox(height: 12),
                        TextFormField(
                          controller: _email,
                          style: const TextStyle(color: Colors.white),
                          cursorColor: AppColors.accent,
                          keyboardType: TextInputType.emailAddress,
                          decoration: authFieldDecoration(
                            label: 'E-poçt (istəyə bağlı)',
                            prefixIcon: const Icon(Icons.mail_outline),
                          ),
                          validator: (v) {
                            if (v != null && v.isNotEmpty && !v.contains('@')) {
                              return 'Düzgün e-poçt daxil edin';
                            }
                            return null;
                          },
                        ),
                        const SizedBox(height: 28),
                        const AuthSectionLabel('Təhsil'),
                        const SizedBox(height: 12),
                        DropdownButtonFormField<int>(
                          initialValue: _grade,
                          isExpanded: true,
                          menuMaxHeight: 320,
                          style: const TextStyle(color: Colors.white, fontSize: 15),
                          dropdownColor: const Color(0xFF0E3D3D),
                          iconEnabledColor: Colors.white70,
                          decoration: authFieldDecoration(
                            label: 'Sinif',
                            prefixIcon: const Icon(Icons.school_outlined),
                          ),
                          items: [
                            for (var g = 1; g <= 11; g++)
                              DropdownMenuItem(value: g, child: Text('$g-ci sinif')),
                          ],
                          validator: (v) => v == null ? 'Sinfi seçin' : null,
                          onChanged: (v) => setState(() => _grade = v),
                        ),
                        const SizedBox(height: 12),
                        DropdownButtonFormField<String>(
                          initialValue: _section,
                          isExpanded: true,
                          style: const TextStyle(color: Colors.white, fontSize: 15),
                          dropdownColor: const Color(0xFF0E3D3D),
                          iconEnabledColor: Colors.white70,
                          decoration: authFieldDecoration(
                            label: 'Bölmə',
                            prefixIcon: const Icon(Icons.translate_rounded),
                          ),
                          items: const [
                            DropdownMenuItem(value: 'az', child: Text('Azərbaycan')),
                            DropdownMenuItem(value: 'rus', child: Text('Rus')),
                          ],
                          validator: (v) => v == null ? 'Bölməni seçin' : null,
                          onChanged: (v) => setState(() => _section = v),
                        ),
                        const SizedBox(height: 28),
                        const AuthSectionLabel('Məkan'),
                        const SizedBox(height: 12),
                        regions.when(
                          data: (list) => DropdownButtonFormField<int>(
                            key: ValueKey('region-$_regionId'),
                            initialValue: _regionId,
                            isExpanded: true,
                            style: const TextStyle(color: Colors.white, fontSize: 15),
                            dropdownColor: const Color(0xFF0E3D3D),
                            iconEnabledColor: Colors.white70,
                            decoration: authFieldDecoration(
                              label: 'Bölgə',
                              prefixIcon: const Icon(Icons.map_outlined),
                            ),
                            items: list
                                .map(
                                  (r) => DropdownMenuItem(
                                    value: r.id,
                                    child: Text(r.name, overflow: TextOverflow.ellipsis),
                                  ),
                                )
                                .toList(),
                            onChanged: (v) => setState(() {
                              _regionId = v;
                              _areaId = null;
                            }),
                          ),
                          loading: () => LinearProgressIndicator(
                            color: AppColors.accent,
                            backgroundColor: Colors.white.withValues(alpha: 0.12),
                          ),
                          error: (e, _) => Text(
                            'Bölgələr yüklənmədi — sonra seçə bilərsiniz.',
                            style: TextStyle(
                              color: Colors.white.withValues(alpha: 0.55),
                              fontSize: 13,
                            ),
                          ),
                        ),
                        if (areas != null) ...[
                          const SizedBox(height: 12),
                          areas.when(
                            data: (list) => DropdownButtonFormField<int>(
                              key: ValueKey('area-$_areaId-$_regionId'),
                              initialValue: _areaId,
                              isExpanded: true,
                              style: const TextStyle(color: Colors.white, fontSize: 15),
                              dropdownColor: const Color(0xFF0E3D3D),
                              iconEnabledColor: Colors.white70,
                              decoration: authFieldDecoration(
                                label: 'Ərazi',
                                prefixIcon: const Icon(Icons.place_outlined),
                              ),
                              items: list
                                  .map(
                                    (a) => DropdownMenuItem(
                                      value: a.id,
                                      child: Text(a.name, overflow: TextOverflow.ellipsis),
                                    ),
                                  )
                                  .toList(),
                              onChanged: (v) => setState(() => _areaId = v),
                            ),
                            loading: () => LinearProgressIndicator(
                              color: AppColors.accent,
                              backgroundColor: Colors.white.withValues(alpha: 0.12),
                            ),
                            error: (_, _) => const SizedBox.shrink(),
                          ),
                        ],
                        if (_error != null) ...[
                          const SizedBox(height: 16),
                          AuthErrorBanner(message: _error!),
                        ],
                        const SizedBox(height: 28),
                        AuthPrimaryButton(
                          label: 'Hesab yarat və davam et',
                          loading: _submitting,
                          onPressed: _submit,
                        ),
                        const SizedBox(height: 12),
                        AuthSecondaryButton(
                          label: 'Artıq hesabım var — Giriş',
                          onPressed: () => context.go('/login'),
                        ),
                        const SizedBox(height: 16),
                      ],
                    );
                  },
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
