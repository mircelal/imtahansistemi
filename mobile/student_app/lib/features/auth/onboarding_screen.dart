import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:student_app/design/theme.dart';

/// Shared atmosphere colors — keep splash in sync with these stops.
const kOnboardingGradient = LinearGradient(
  begin: Alignment.topCenter,
  end: Alignment.bottomCenter,
  colors: [
    Color(0xFF043A3A),
    Color(0xFF0A6B6B),
    Color(0xFF0E3D3D),
  ],
  stops: [0.0, 0.45, 1.0],
);

const kOnboardingTop = Color(0xFF043A3A);

class _SlideData {
  const _SlideData({
    required this.icon,
    required this.title,
    required this.description,
  });

  final IconData icon;
  final String title;
  final String description;
}

const _slides = <_SlideData>[
  _SlideData(
    icon: Icons.menu_book_rounded,
    title: 'bilgi',
    description:
        'Bölgənizdəki bütün imtahanlar bir kabinetdə. Elanları izləyin, bilet alın və nəticələrinizi bir yerdə görün.',
  ),
  _SlideData(
    icon: Icons.qr_code_2_rounded,
    title: 'Kəşf et & Bilet al',
    description:
        'Bölgə və ərazi üzrə imtahan kataloqundan seçin. Rəqəmsal admit bileti və QR kodu ilə imtahana rahat daxil olun.',
  ),
  _SlideData(
    icon: Icons.insights_outlined,
    title: 'Nəticələr & İnkişaf',
    description:
        'Nəticələrinizi izləyin, inkişaf analitikasını görün və elanlar haqqında anında bildiriş alın.',
  ),
];

class OnboardingScreen extends StatefulWidget {
  const OnboardingScreen({super.key});

  @override
  State<OnboardingScreen> createState() => _OnboardingScreenState();
}

class _OnboardingScreenState extends State<OnboardingScreen>
    with SingleTickerProviderStateMixin {
  late final PageController _pageController;
  late final AnimationController _motion;
  late final Animation<double> _fade;
  late final Animation<Offset> _slide;

  double _page = 0;

  @override
  void initState() {
    super.initState();
    _pageController = PageController();
    _pageController.addListener(_onPageScroll);

    _motion = AnimationController(vsync: this, duration: const Duration(milliseconds: 900));
    _fade = CurvedAnimation(parent: _motion, curve: Curves.easeOutCubic);
    _slide = Tween<Offset>(begin: const Offset(0, 0.06), end: Offset.zero).animate(
      CurvedAnimation(parent: _motion, curve: Curves.easeOutCubic),
    );
    _motion.forward();
  }

  void _onPageScroll() {
    final page = _pageController.page;
    if (page == null) return;
    if ((page - _page).abs() < 0.01) return;
    setState(() => _page = page);
  }

  @override
  void dispose() {
    _pageController.removeListener(_onPageScroll);
    _pageController.dispose();
    _motion.dispose();
    super.dispose();
  }

  int get _index => _page.round().clamp(0, _slides.length - 1);
  bool get _isLast => _index >= _slides.length - 1;

  Future<void> _goNext() async {
    if (_isLast) {
      if (!mounted) return;
      context.go('/register');
      return;
    }
    await _pageController.animateToPage(
      _index + 1,
      duration: const Duration(milliseconds: 420),
      curve: Curves.easeOutCubic,
    );
  }

  Future<void> _skip() async {
    await _pageController.animateToPage(
      _slides.length - 1,
      duration: const Duration(milliseconds: 480),
      curve: Curves.easeOutCubic,
    );
  }

  @override
  Widget build(BuildContext context) {
    final size = MediaQuery.sizeOf(context);
    final viewInsets = MediaQuery.viewInsetsOf(context);

    return Scaffold(
      body: Stack(
        fit: StackFit.expand,
        children: [
          const DecoratedBox(decoration: BoxDecoration(gradient: kOnboardingGradient)),
          Positioned(
            top: -size.height * 0.15,
            right: -size.width * 0.2,
            child: IgnorePointer(
              child: Container(
                width: size.width * 0.9,
                height: size.width * 0.9,
                decoration: BoxDecoration(
                  shape: BoxShape.circle,
                  gradient: RadialGradient(
                    colors: [
                      AppColors.accent.withValues(alpha: 0.22),
                      Colors.transparent,
                    ],
                  ),
                ),
              ),
            ),
          ),
          Positioned(
            bottom: size.height * 0.22,
            left: -40,
            child: IgnorePointer(
              child: Container(
                width: 180,
                height: 180,
                decoration: BoxDecoration(
                  shape: BoxShape.circle,
                  color: Colors.white.withValues(alpha: 0.04),
                ),
              ),
            ),
          ),
          SafeArea(
            child: FadeTransition(
              opacity: _fade,
              child: SlideTransition(
                position: _slide,
                child: LayoutBuilder(
                  builder: (context, constraints) {
                    final maxW = constraints.maxWidth.clamp(0.0, 480.0);
                    final hPad = (constraints.maxWidth * 0.07).clamp(20.0, 32.0);
                    final vPad = (constraints.maxHeight * 0.02).clamp(12.0, 24.0);
                    final minH = constraints.maxHeight - viewInsets.bottom;

                    return Center(
                      child: ConstrainedBox(
                        constraints: BoxConstraints(maxWidth: maxW + hPad * 2),
                        child: Padding(
                          padding: EdgeInsets.fromLTRB(hPad, vPad, hPad, vPad + 8),
                          child: SingleChildScrollView(
                            physics: const ClampingScrollPhysics(),
                            child: ConstrainedBox(
                              constraints: BoxConstraints(minHeight: minH > 0 ? minH - vPad * 2 - 8 : 0),
                              child: IntrinsicHeight(
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.stretch,
                                  children: [
                                    _TopBar(
                                      showSkip: !_isLast,
                                      onSkip: _skip,
                                    ),
                                    Expanded(
                                      child: SizedBox(
                                        height: (constraints.maxHeight * 0.48).clamp(260.0, 420.0),
                                        child: PageView.builder(
                                          controller: _pageController,
                                          itemCount: _slides.length,
                                          itemBuilder: (context, i) {
                                            final distance = (_page - i).abs().clamp(0.0, 1.0);
                                            final opacity = (1.0 - distance * 0.55).clamp(0.45, 1.0);
                                            final scale = (1.0 - distance * 0.06).clamp(0.94, 1.0);
                                            return Opacity(
                                              opacity: opacity,
                                              child: Transform.scale(
                                                scale: scale,
                                                child: _OnboardSlide(
                                                  data: _slides[i],
                                                  width: maxW,
                                                ),
                                              ),
                                            );
                                          },
                                        ),
                                      ),
                                    ),
                                    const SizedBox(height: 8),
                                    _PageDots(
                                      count: _slides.length,
                                      page: _page,
                                    ),
                                    const SizedBox(height: 20),
                                    FilledButton(
                                      style: FilledButton.styleFrom(
                                        backgroundColor: AppColors.accent,
                                        foregroundColor: AppColors.ink,
                                        minimumSize: const Size.fromHeight(54),
                                        shape: RoundedRectangleBorder(
                                          borderRadius: BorderRadius.circular(16),
                                        ),
                                        textStyle: const TextStyle(
                                          fontWeight: FontWeight.w700,
                                          fontSize: 16,
                                        ),
                                      ),
                                      onPressed: _goNext,
                                      child: Text(_isLast ? 'Başla — Qeydiyyat' : 'Davam et'),
                                    ),
                                    const SizedBox(height: 12),
                                    SizedBox(
                                      width: double.infinity,
                                      height: 54,
                                      child: OutlinedButton(
                                        style: OutlinedButton.styleFrom(
                                          foregroundColor: Colors.white,
                                          side: BorderSide(
                                            color: Colors.white.withValues(alpha: 0.35),
                                          ),
                                          shape: RoundedRectangleBorder(
                                            borderRadius: BorderRadius.circular(16),
                                          ),
                                          textStyle: const TextStyle(
                                            fontWeight: FontWeight.w600,
                                            fontSize: 16,
                                          ),
                                        ),
                                        onPressed: () => context.go('/login'),
                                        child: const Text('Artıq hesabım var'),
                                      ),
                                    ),
                                    const SizedBox(height: 14),
                                    Center(
                                      child: Text(
                                        'FIN kodu ilə təhlükəsiz giriş',
                                        style: Theme.of(context).textTheme.bodySmall?.copyWith(
                                              color: Colors.white54,
                                            ),
                                      ),
                                    ),
                                  ],
                                ),
                              ),
                            ),
                          ),
                        ),
                      ),
                    );
                  },
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _TopBar extends StatelessWidget {
  const _TopBar({required this.showSkip, required this.onSkip});

  final bool showSkip;
  final VoidCallback onSkip;

  @override
  Widget build(BuildContext context) {
    return Row(
      children: [
        Container(
          width: 44,
          height: 44,
          decoration: BoxDecoration(
            color: Colors.white.withValues(alpha: 0.12),
            borderRadius: BorderRadius.circular(14),
            border: Border.all(color: Colors.white24),
          ),
          child: const Icon(Icons.menu_book_rounded, color: Colors.white, size: 22),
        ),
        const SizedBox(width: 12),
        Expanded(
          child: Text(
            'Şagird kabineti',
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: Theme.of(context).textTheme.labelLarge?.copyWith(
                  color: Colors.white70,
                  letterSpacing: 0.3,
                ),
          ),
        ),
        AnimatedOpacity(
          opacity: showSkip ? 1 : 0,
          duration: const Duration(milliseconds: 220),
          child: TextButton(
            onPressed: showSkip ? onSkip : null,
            style: TextButton.styleFrom(
              foregroundColor: Colors.white70,
              visualDensity: VisualDensity.compact,
              padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 8),
              tapTargetSize: MaterialTapTargetSize.shrinkWrap,
            ),
            child: const Text('Keç'),
          ),
        ),
      ],
    );
  }
}

class _OnboardSlide extends StatelessWidget {
  const _OnboardSlide({required this.data, required this.width});

  final _SlideData data;
  final double width;

  @override
  Widget build(BuildContext context) {
    final titleSize = (width * 0.11).clamp(30.0, 44.0);
    final bodySize = (width * 0.042).clamp(15.0, 17.5);
    final badge = (width * 0.22).clamp(72.0, 96.0);

    return LayoutBuilder(
      builder: (context, constraints) {
        final tight = constraints.maxHeight > 0 && constraints.maxHeight < 360;
        final badgeSize = tight ? (badge * 0.82).clamp(64.0, 88.0) : badge;
        final gapAfterBadge = tight ? 14.0 : (width * 0.07).clamp(20.0, 32.0);
        final gapAfterTitle = tight ? 10.0 : 14.0;
        return Padding(
          padding: const EdgeInsets.symmetric(horizontal: 4),
          child: SingleChildScrollView(
            physics: const ClampingScrollPhysics(),
            child: ConstrainedBox(
              constraints: BoxConstraints(minHeight: constraints.maxHeight),
              child: Column(
                mainAxisAlignment: MainAxisAlignment.center,
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Container(
                    width: badgeSize,
                    height: badgeSize,
                    decoration: BoxDecoration(
                      color: AppColors.accent.withValues(alpha: 0.16),
                      borderRadius: BorderRadius.circular(badgeSize * 0.28),
                      border: Border.all(color: AppColors.accent.withValues(alpha: 0.35)),
                      boxShadow: [
                        BoxShadow(
                          color: AppColors.accent.withValues(alpha: 0.12),
                          blurRadius: 28,
                          offset: const Offset(0, 12),
                        ),
                      ],
                    ),
                    child: Icon(data.icon, color: AppColors.accent, size: badgeSize * 0.42),
                  ),
                  SizedBox(height: gapAfterBadge),
                  Text(
                    data.title,
                    style: Theme.of(context).textTheme.displayLarge?.copyWith(
                          color: Colors.white,
                          fontWeight: FontWeight.w700,
                          height: 1.05,
                          letterSpacing: -1.2,
                          fontSize: titleSize,
                        ),
                  ),
                  SizedBox(height: gapAfterTitle),
                  ConstrainedBox(
                    constraints: BoxConstraints(maxWidth: width.clamp(0, 360)),
                    child: Text(
                      data.description,
                      style: Theme.of(context).textTheme.titleMedium?.copyWith(
                            color: Colors.white.withValues(alpha: 0.88),
                            height: 1.45,
                            fontWeight: FontWeight.w400,
                            fontSize: bodySize,
                          ),
                    ),
                  ),
                ],
              ),
            ),
          ),
        );
      },
    );
  }
}

class _PageDots extends StatelessWidget {
  const _PageDots({required this.count, required this.page});

  final int count;
  final double page;

  @override
  Widget build(BuildContext context) {
    return Row(
      mainAxisAlignment: MainAxisAlignment.center,
      children: List.generate(count, (i) {
        final selected = (page - i).abs() < 0.5;
        final t = (1.0 - (page - i).abs()).clamp(0.0, 1.0);
        return AnimatedContainer(
          duration: const Duration(milliseconds: 240),
          curve: Curves.easeOutCubic,
          margin: const EdgeInsets.symmetric(horizontal: 4),
          height: 8,
          width: selected ? 22 : 8,
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(99),
            color: Color.lerp(
              Colors.white.withValues(alpha: 0.28),
              AppColors.accent,
              t,
            ),
          ),
        );
      }),
    );
  }
}
