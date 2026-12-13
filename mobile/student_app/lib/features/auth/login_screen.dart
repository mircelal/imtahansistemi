import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:student_app/core/api_errors.dart';
import 'package:student_app/core/config.dart';
import 'package:student_app/design/app_icons.dart';
import 'package:student_app/design/theme.dart';
import 'package:student_app/features/auth/auth_chrome.dart';
import 'package:student_app/features/auth/auth_controller.dart';

class LoginScreen extends ConsumerStatefulWidget {
  const LoginScreen({super.key});

  @override
  ConsumerState<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends ConsumerState<LoginScreen>
    with SingleTickerProviderStateMixin {
  final _formKey = GlobalKey<FormState>();
  final _fin = TextEditingController();
  final _email = TextEditingController();
  final _password = TextEditingController();
  bool _useEmail = false;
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
    _email.dispose();
    _password.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    FocusScope.of(context).unfocus();
    if (!(_formKey.currentState?.validate() ?? false)) return;
    setState(() {
      _error = null;
      _submitting = true;
    });
    try {
      await ref.read(authStateProvider.notifier).login(
            finCode: _useEmail ? null : _fin.text.trim().toUpperCase(),
            email: _useEmail ? _email.text.trim() : null,
            password: _password.text,
          );
      if (mounted) context.go('/home');
    } catch (e) {
      if (mounted) {
        setState(() => _error = apiErrorMessage(e, fallback: 'Giriş alınmadı'));
      }
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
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
                        const AuthIconBadge(icon: AppIcons.lock),
                        const SizedBox(height: 22),
                        Text(
                          'Xoş gəlmisiniz',
                          style: Theme.of(context).textTheme.displayLarge?.copyWith(
                                color: Colors.white,
                                height: 1.08,
                                fontSize: titleSize,
                              ),
                        ),
                        const SizedBox(height: 10),
                        Text(
                          _useEmail
                              ? 'E-poçt və şifrənizlə kabinetə daxil olun.'
                              : 'Şəxsiyyət vəsiqənizdəki FIN kodu ilə daxil olun.',
                          style: Theme.of(context).textTheme.bodyLarge?.copyWith(
                                color: Colors.white.withValues(alpha: 0.86),
                                height: 1.4,
                              ),
                        ),
                        const SizedBox(height: 28),
                        _AuthSegment(
                          useEmail: _useEmail,
                          onChanged: (v) => setState(() {
                            _useEmail = v;
                            _error = null;
                          }),
                        ),
                        const SizedBox(height: 22),
                        if (_useEmail)
                          TextFormField(
                            controller: _email,
                            style: const TextStyle(color: Colors.white),
                            cursorColor: AppColors.accent,
                            keyboardType: TextInputType.emailAddress,
                            autofillHints: const [AutofillHints.email],
                            decoration: authFieldDecoration(
                              label: 'E-poçt',
                              prefixIcon: const Icon(Icons.mail_outline),
                            ),
                            validator: (v) {
                              if (v == null || v.trim().isEmpty) return 'E-poçt tələb olunur';
                              if (!v.contains('@')) return 'Düzgün e-poçt daxil edin';
                              return null;
                            },
                          )
                        else
                          TextFormField(
                            controller: _fin,
                            style: const TextStyle(color: Colors.white, letterSpacing: 1.2),
                            cursorColor: AppColors.accent,
                            textCapitalization: TextCapitalization.characters,
                            maxLength: 7,
                            autofillHints: const [AutofillHints.username],
                            inputFormatters: [
                              FilteringTextInputFormatter.allow(RegExp(r'[A-Za-z0-9]')),
                              LengthLimitingTextInputFormatter(7),
                            ],
                            decoration: authFieldDecoration(
                              label: 'FIN kodu',
                              hint: '7 simvol',
                              counterText: '',
                              prefixIcon: const Icon(Icons.badge_outlined),
                            ),
                            validator: (v) {
                              if (v == null || v.trim().length != 7) {
                                return 'FIN 7 simvol olmalıdır';
                              }
                              return null;
                            },
                          ),
                        const SizedBox(height: 14),
                        TextFormField(
                          controller: _password,
                          style: const TextStyle(color: Colors.white),
                          cursorColor: AppColors.accent,
                          obscureText: _obscure,
                          autofillHints: const [AutofillHints.password],
                          decoration: authFieldDecoration(
                            label: 'Şifrə',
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
                          onFieldSubmitted: (_) => _submit(),
                        ),
                        if (_error != null) ...[
                          const SizedBox(height: 16),
                          AuthErrorBanner(message: _error!),
                        ],
                        const SizedBox(height: 28),
                        AuthPrimaryButton(
                          label: 'Daxil ol',
                          loading: _submitting,
                          onPressed: _submit,
                        ),
                        const SizedBox(height: 12),
                        AuthSecondaryButton(
                          label: 'Qeydiyyatdan keçin',
                          onPressed: () => context.go('/register'),
                        ),
                        const SizedBox(height: 18),
                        Text(
                          'Operator / admin eyni girişlə bilet skan edə bilər',
                          textAlign: TextAlign.center,
                          style: TextStyle(
                            color: Colors.white.withValues(alpha: 0.5),
                            fontSize: 12.5,
                            height: 1.35,
                          ),
                        ),
                        const SizedBox(height: 8),
                        Center(
                          child: Text(
                            AppConfig.apiOrigin,
                            style: Theme.of(context).textTheme.bodySmall?.copyWith(
                                  color: Colors.white.withValues(alpha: 0.35),
                                ),
                          ),
                        ),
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

class _AuthSegment extends StatelessWidget {
  const _AuthSegment({required this.useEmail, required this.onChanged});

  final bool useEmail;
  final ValueChanged<bool> onChanged;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(4),
      decoration: BoxDecoration(
        color: Colors.white.withValues(alpha: 0.08),
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: Colors.white.withValues(alpha: 0.16)),
      ),
      child: Row(
        children: [
          Expanded(
            child: _SegChip(
              selected: !useEmail,
              icon: Icons.badge_outlined,
              label: 'FIN',
              onTap: () => onChanged(false),
            ),
          ),
          Expanded(
            child: _SegChip(
              selected: useEmail,
              icon: Icons.mail_outline,
              label: 'E-poçt',
              onTap: () => onChanged(true),
            ),
          ),
        ],
      ),
    );
  }
}

class _SegChip extends StatelessWidget {
  const _SegChip({
    required this.selected,
    required this.icon,
    required this.label,
    required this.onTap,
  });

  final bool selected;
  final IconData icon;
  final String label;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return AnimatedContainer(
      duration: const Duration(milliseconds: 220),
      curve: Curves.easeOutCubic,
      decoration: BoxDecoration(
        color: selected ? AppColors.accent : Colors.transparent,
        borderRadius: BorderRadius.circular(12),
      ),
      child: Material(
        color: Colors.transparent,
        child: InkWell(
          onTap: onTap,
          borderRadius: BorderRadius.circular(12),
          child: Padding(
            padding: const EdgeInsets.symmetric(vertical: 12),
            child: Row(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                Icon(icon, size: 18, color: selected ? AppColors.ink : Colors.white70),
                const SizedBox(width: 8),
                Text(
                  label,
                  style: TextStyle(
                    fontWeight: FontWeight.w700,
                    fontSize: 14,
                    color: selected ? AppColors.ink : Colors.white70,
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
