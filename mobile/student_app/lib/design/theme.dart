import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:google_fonts/google_fonts.dart';
import 'package:shared_preferences/shared_preferences.dart';

/// Brand anchors shared by both themes (teal authority + gold accent).
class AppBrand {
  static const brand = Color(0xFF0B5F5C);
  static const brandDark = Color(0xFF083E3C);
  static const accent = Color(0xFFD4A017);
  static const mapPin = Color(0xFFE11D48);
}

/// Theme-aware semantic colors — always use [AppPalette.of].
@immutable
class AppPalette extends ThemeExtension<AppPalette> {
  const AppPalette({
    required this.brand,
    required this.brandDark,
    required this.brandSoft,
    required this.accent,
    required this.accentSoft,
    required this.surface,
    required this.card,
    required this.ink,
    required this.muted,
    required this.line,
    required this.danger,
    required this.success,
    required this.info,
    required this.mapPin,
    required this.onBrand,
    required this.onSoft,
    required this.warning,
    required this.heroGradient,
  });

  final Color brand;
  final Color brandDark;
  final Color brandSoft;
  final Color accent;
  final Color accentSoft;
  final Color surface;
  final Color card;
  final Color ink;
  final Color muted;
  final Color line;
  final Color danger;
  final Color success;
  final Color info;
  final Color mapPin;
  final Color onBrand;
  /// Text/icon on [brandSoft] surfaces.
  final Color onSoft;
  /// Amber status text (scheduled / pending) — readable on [accentSoft].
  final Color warning;
  final List<Color> heroGradient;

  static const light = AppPalette(
    brand: AppBrand.brand,
    brandDark: AppBrand.brandDark,
    brandSoft: Color(0xFFE6F3F2),
    accent: AppBrand.accent,
    accentSoft: Color(0xFFFFF6DE),
    surface: Color(0xFFF5F6F4),
    card: Color(0xFFFFFFFF),
    ink: Color(0xFF141816),
    muted: Color(0xFF5A635E),
    line: Color(0xFFE2E6E3),
    danger: Color(0xFFB42318),
    success: Color(0xFF0F7A4A),
    info: Color(0xFF175CD3),
    mapPin: AppBrand.mapPin,
    onBrand: Color(0xFFFFFFFF),
    onSoft: AppBrand.brand,
    warning: Color(0xFF8A6A00),
    heroGradient: [AppBrand.brandDark, AppBrand.brand],
  );

  /// Dark: elevated cards slightly lighter than surface; ink is near-white.
  /// onBrand must stay light — used on brand buttons, hero, chips, FABs.
  static const dark = AppPalette(
    brand: Color(0xFF3DB5AF),
    brandDark: Color(0xFF1F7A75),
    brandSoft: Color(0xFF1A3F3C),
    accent: Color(0xFFE8C15A),
    accentSoft: Color(0xFF3D3420),
    surface: Color(0xFF0E1211),
    card: Color(0xFF1C2421),
    ink: Color(0xFFF4F7F5),
    muted: Color(0xFFB0BAB4),
    line: Color(0xFF2E3834),
    danger: Color(0xFFFF8A80),
    success: Color(0xFF4ADE9A),
    info: Color(0xFF90B4FF),
    mapPin: Color(0xFFFF7A96),
    onBrand: Color(0xFFFFFFFF),
    onSoft: Color(0xFF7EDAD4),
    warning: Color(0xFFF0D078),
    heroGradient: [Color(0xFF0C3D3A), Color(0xFF17807A)],
  );

  static AppPalette of(BuildContext context) {
    return Theme.of(context).extension<AppPalette>() ??
        (Theme.of(context).brightness == Brightness.dark ? dark : light);
  }

  @override
  AppPalette copyWith({
    Color? brand,
    Color? brandDark,
    Color? brandSoft,
    Color? accent,
    Color? accentSoft,
    Color? surface,
    Color? card,
    Color? ink,
    Color? muted,
    Color? line,
    Color? danger,
    Color? success,
    Color? info,
    Color? mapPin,
    Color? onBrand,
    Color? onSoft,
    Color? warning,
    List<Color>? heroGradient,
  }) {
    return AppPalette(
      brand: brand ?? this.brand,
      brandDark: brandDark ?? this.brandDark,
      brandSoft: brandSoft ?? this.brandSoft,
      accent: accent ?? this.accent,
      accentSoft: accentSoft ?? this.accentSoft,
      surface: surface ?? this.surface,
      card: card ?? this.card,
      ink: ink ?? this.ink,
      muted: muted ?? this.muted,
      line: line ?? this.line,
      danger: danger ?? this.danger,
      success: success ?? this.success,
      info: info ?? this.info,
      mapPin: mapPin ?? this.mapPin,
      onBrand: onBrand ?? this.onBrand,
      onSoft: onSoft ?? this.onSoft,
      warning: warning ?? this.warning,
      heroGradient: heroGradient ?? this.heroGradient,
    );
  }

  @override
  AppPalette lerp(ThemeExtension<AppPalette>? other, double t) {
    if (other is! AppPalette) return this;
    return AppPalette(
      brand: Color.lerp(brand, other.brand, t)!,
      brandDark: Color.lerp(brandDark, other.brandDark, t)!,
      brandSoft: Color.lerp(brandSoft, other.brandSoft, t)!,
      accent: Color.lerp(accent, other.accent, t)!,
      accentSoft: Color.lerp(accentSoft, other.accentSoft, t)!,
      surface: Color.lerp(surface, other.surface, t)!,
      card: Color.lerp(card, other.card, t)!,
      ink: Color.lerp(ink, other.ink, t)!,
      muted: Color.lerp(muted, other.muted, t)!,
      line: Color.lerp(line, other.line, t)!,
      danger: Color.lerp(danger, other.danger, t)!,
      success: Color.lerp(success, other.success, t)!,
      info: Color.lerp(info, other.info, t)!,
      mapPin: Color.lerp(mapPin, other.mapPin, t)!,
      onBrand: Color.lerp(onBrand, other.onBrand, t)!,
      onSoft: Color.lerp(onSoft, other.onSoft, t)!,
      warning: Color.lerp(warning, other.warning, t)!,
      heroGradient: [
        Color.lerp(heroGradient[0], other.heroGradient[0], t)!,
        Color.lerp(heroGradient[1], other.heroGradient[1], t)!,
      ],
    );
  }
}

/// Prefer [AppPalette.of] in widgets. Static names kept for gradual migration.
class AppColors {
  static const brand = AppBrand.brand;
  static const brandDark = AppBrand.brandDark;
  static const brandSoft = Color(0xFFE6F3F2);
  static const accent = AppBrand.accent;
  static const accentSoft = Color(0xFFFFF6DE);
  static const surface = Color(0xFFF5F6F4);
  static const card = Color(0xFFFFFFFF);
  static const ink = Color(0xFF141816);
  static const muted = Color(0xFF5A635E);
  static const line = Color(0xFFE2E6E3);
  static const danger = Color(0xFFB42318);
  static const success = Color(0xFF0F7A4A);
  static const info = Color(0xFF175CD3);
  static const mapPin = AppBrand.mapPin;
}

class AppSpacing {
  static const xs = 4.0;
  static const sm = 8.0;
  static const md = 16.0;
  static const lg = 24.0;
  static const xl = 32.0;
  static const xxl = 48.0;
}

class AppRadii {
  static const sm = 10.0;
  static const md = 16.0;
  static const lg = 22.0;
  static const pill = 999.0;
}

class AppType {
  /// SF Pro–like Inter, tuned to Apple HIG sizes/tracking (AZ Latin Extended OK).
  static TextStyle inter({
    double fontSize = 17,
    FontWeight fontWeight = FontWeight.w400,
    Color? color,
    double? height,
    double? letterSpacing,
    FontStyle? fontStyle,
    List<FontFeature>? fontFeatures,
  }) {
    return GoogleFonts.inter(
      fontSize: fontSize,
      fontWeight: fontWeight,
      color: color,
      height: height,
      letterSpacing: letterSpacing,
      fontStyle: fontStyle,
      fontFeatures: fontFeatures ?? const [FontFeature.tabularFigures()],
    );
  }

  static TextTheme appleTextTheme(Color ink, Color muted) {
    // Weights: Regular 400 · Medium 500 · Semibold 600 · Bold 700 (avoid w800 “web” look)
    return TextTheme(
      displayLarge: inter(fontSize: 34, fontWeight: FontWeight.w700, color: ink, height: 1.12, letterSpacing: 0.25),
      displayMedium: inter(fontSize: 28, fontWeight: FontWeight.w700, color: ink, height: 1.14, letterSpacing: 0.2),
      displaySmall: inter(fontSize: 24, fontWeight: FontWeight.w700, color: ink, height: 1.18, letterSpacing: 0.15),
      headlineLarge: inter(fontSize: 22, fontWeight: FontWeight.w700, color: ink, height: 1.2, letterSpacing: 0.2),
      headlineMedium: inter(fontSize: 20, fontWeight: FontWeight.w600, color: ink, height: 1.22, letterSpacing: 0.15),
      headlineSmall: inter(fontSize: 17, fontWeight: FontWeight.w600, color: ink, height: 1.25, letterSpacing: -0.3),
      titleLarge: inter(fontSize: 20, fontWeight: FontWeight.w600, color: ink, height: 1.25, letterSpacing: -0.35),
      titleMedium: inter(fontSize: 17, fontWeight: FontWeight.w600, color: ink, height: 1.3, letterSpacing: -0.35),
      titleSmall: inter(fontSize: 15, fontWeight: FontWeight.w600, color: ink, height: 1.3, letterSpacing: -0.2),
      bodyLarge: inter(fontSize: 17, fontWeight: FontWeight.w400, color: ink, height: 1.35, letterSpacing: -0.35),
      bodyMedium: inter(fontSize: 15, fontWeight: FontWeight.w400, color: ink, height: 1.4, letterSpacing: -0.2),
      bodySmall: inter(fontSize: 13, fontWeight: FontWeight.w400, color: muted, height: 1.35, letterSpacing: -0.05),
      labelLarge: inter(fontSize: 17, fontWeight: FontWeight.w600, color: ink, height: 1.2, letterSpacing: -0.35),
      labelMedium: inter(fontSize: 13, fontWeight: FontWeight.w500, color: muted, height: 1.2, letterSpacing: -0.05),
      labelSmall: inter(fontSize: 11, fontWeight: FontWeight.w500, color: muted, height: 1.15, letterSpacing: 0.05),
    );
  }
}

class AppTheme {
  static ThemeData _build(AppPalette p, Brightness brightness) {
    final isDark = brightness == Brightness.dark;
    final scheme = ColorScheme.fromSeed(
      seedColor: p.brand,
      brightness: brightness,
    ).copyWith(
      primary: p.brand,
      onPrimary: p.onBrand,
      primaryContainer: p.brandSoft,
      onPrimaryContainer: p.onSoft,
      secondary: p.accent,
      onSecondary: isDark ? const Color(0xFF1A1500) : const Color(0xFF1A1500),
      secondaryContainer: p.accentSoft,
      onSecondaryContainer: p.warning,
      error: p.danger,
      onError: Colors.white,
      surface: p.surface,
      onSurface: p.ink,
      onSurfaceVariant: p.muted,
      surfaceContainerHighest: p.card,
      surfaceContainerHigh: p.card,
      surfaceContainer: isDark ? const Color(0xFF161C1A) : const Color(0xFFF0F2EF),
      outline: p.line,
      outlineVariant: p.line,
    );

    final text = AppType.appleTextTheme(p.ink, p.muted);

    final base = ThemeData(
      useMaterial3: true,
      brightness: brightness,
      colorScheme: scheme,
      scaffoldBackgroundColor: p.surface,
      extensions: [p],
      fontFamily: GoogleFonts.inter().fontFamily,
      textTheme: text,
      primaryTextTheme: text,
    );

    return base.copyWith(
      appBarTheme: AppBarTheme(
        centerTitle: false,
        elevation: 0,
        scrolledUnderElevation: 0.5,
        backgroundColor: p.surface.withValues(alpha: 0.92),
        foregroundColor: p.ink,
        surfaceTintColor: Colors.transparent,
        titleTextStyle: AppType.inter(
          fontSize: 17,
          fontWeight: FontWeight.w600,
          color: p.ink,
          letterSpacing: -0.35,
        ),
        toolbarTextStyle: AppType.inter(fontSize: 17, fontWeight: FontWeight.w400, color: p.ink),
        iconTheme: IconThemeData(color: p.ink, size: 22),
        actionsIconTheme: IconThemeData(color: p.ink, size: 22),
      ),
      navigationBarTheme: NavigationBarThemeData(
        backgroundColor: p.card.withValues(alpha: isDark ? 0.94 : 0.96),
        indicatorColor: p.brandSoft,
        elevation: 0,
        height: 62,
        labelBehavior: NavigationDestinationLabelBehavior.alwaysShow,
        surfaceTintColor: Colors.transparent,
        shadowColor: Colors.black.withValues(alpha: isDark ? 0.35 : 0.06),
        iconTheme: WidgetStateProperty.resolveWith((states) {
          final selected = states.contains(WidgetState.selected);
          return IconThemeData(
            color: selected ? p.brand : p.muted,
            size: selected ? 26 : 24,
          );
        }),
        labelTextStyle: WidgetStateProperty.resolveWith((states) {
          final selected = states.contains(WidgetState.selected);
          return AppType.inter(
            fontSize: 10,
            fontWeight: selected ? FontWeight.w600 : FontWeight.w500,
            color: selected ? p.brand : p.muted,
            letterSpacing: 0.05,
            height: 1.15,
          );
        }),
      ),
      cardTheme: CardThemeData(
        color: p.card,
        elevation: 0,
        surfaceTintColor: Colors.transparent,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(AppRadii.lg),
          side: BorderSide(color: p.line),
        ),
        margin: EdgeInsets.zero,
      ),
      filledButtonTheme: FilledButtonThemeData(
        style: FilledButton.styleFrom(
          minimumSize: const Size(44, 50),
          backgroundColor: p.brand,
          foregroundColor: p.onBrand,
          disabledBackgroundColor: p.brand.withValues(alpha: 0.35),
          disabledForegroundColor: p.onBrand.withValues(alpha: 0.7),
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
          textStyle: AppType.inter(fontWeight: FontWeight.w600, fontSize: 17, letterSpacing: -0.35),
        ),
      ),
      outlinedButtonTheme: OutlinedButtonThemeData(
        style: OutlinedButton.styleFrom(
          minimumSize: const Size(44, 50),
          foregroundColor: p.ink,
          side: BorderSide(color: p.line),
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
          textStyle: AppType.inter(fontWeight: FontWeight.w600, fontSize: 17, letterSpacing: -0.35),
        ),
      ),
      textButtonTheme: TextButtonThemeData(
        style: TextButton.styleFrom(
          foregroundColor: p.brand,
          textStyle: AppType.inter(fontWeight: FontWeight.w600, fontSize: 17, letterSpacing: -0.35),
        ),
      ),
      segmentedButtonTheme: SegmentedButtonThemeData(
        style: ButtonStyle(
          foregroundColor: WidgetStateProperty.resolveWith((states) {
            if (states.contains(WidgetState.selected)) return p.onBrand;
            return p.ink;
          }),
          backgroundColor: WidgetStateProperty.resolveWith((states) {
            if (states.contains(WidgetState.selected)) return p.brand;
            return p.card;
          }),
          side: WidgetStatePropertyAll(BorderSide(color: p.line)),
          textStyle: WidgetStatePropertyAll(
            AppType.inter(fontWeight: FontWeight.w600, fontSize: 13, letterSpacing: -0.1),
          ),
          iconColor: WidgetStateProperty.resolveWith((states) {
            if (states.contains(WidgetState.selected)) return p.onBrand;
            return p.muted;
          }),
        ),
      ),
      dropdownMenuTheme: DropdownMenuThemeData(
        textStyle: AppType.inter(color: p.ink, fontSize: 17, letterSpacing: -0.3),
        menuStyle: MenuStyle(
          backgroundColor: WidgetStatePropertyAll(p.card),
          surfaceTintColor: const WidgetStatePropertyAll(Colors.transparent),
        ),
      ),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: p.card,
        hintStyle: AppType.inter(color: p.muted, fontSize: 17, letterSpacing: -0.3),
        labelStyle: AppType.inter(color: p.muted, fontSize: 15),
        floatingLabelStyle: AppType.inter(color: p.brand, fontSize: 13, fontWeight: FontWeight.w500),
        prefixIconColor: p.muted,
        suffixIconColor: p.muted,
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: BorderSide(color: p.line),
        ),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: BorderSide(color: p.line),
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: BorderSide(color: p.brand, width: 1.5),
        ),
        contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
      ),
      chipTheme: ChipThemeData(
        backgroundColor: p.brandSoft,
        selectedColor: p.brand,
        disabledColor: p.line,
        labelStyle: AppType.inter(fontWeight: FontWeight.w500, fontSize: 13, color: p.onSoft, letterSpacing: -0.05),
        secondaryLabelStyle: AppType.inter(fontWeight: FontWeight.w500, fontSize: 13, color: p.onBrand),
        checkmarkColor: p.onBrand,
        deleteIconColor: p.muted,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(AppRadii.pill)),
        side: BorderSide.none,
        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 0),
      ),
      dividerTheme: DividerThemeData(color: p.line, thickness: 0.5, space: 1),
      snackBarTheme: SnackBarThemeData(
        backgroundColor: brightness == Brightness.dark ? const Color(0xFF2A3330) : p.ink,
        contentTextStyle: AppType.inter(color: Colors.white, fontSize: 15, letterSpacing: -0.2),
        behavior: SnackBarBehavior.floating,
      ),
      dialogTheme: DialogThemeData(
        backgroundColor: p.card,
        surfaceTintColor: Colors.transparent,
        titleTextStyle: AppType.inter(fontWeight: FontWeight.w600, fontSize: 17, color: p.ink, letterSpacing: -0.35),
        contentTextStyle: AppType.inter(fontSize: 15, color: p.muted, height: 1.4, letterSpacing: -0.2),
      ),
      bottomSheetTheme: BottomSheetThemeData(
        backgroundColor: p.card,
        surfaceTintColor: Colors.transparent,
        modalBackgroundColor: p.card,
      ),
      listTileTheme: ListTileThemeData(
        iconColor: p.muted,
        textColor: p.ink,
        subtitleTextStyle: AppType.inter(color: p.muted, fontSize: 13, letterSpacing: -0.05, height: 1.3),
        titleTextStyle: AppType.inter(color: p.ink, fontWeight: FontWeight.w500, fontSize: 17, letterSpacing: -0.35),
      ),
      progressIndicatorTheme: ProgressIndicatorThemeData(color: p.brand),
      floatingActionButtonTheme: FloatingActionButtonThemeData(
        backgroundColor: p.brand,
        foregroundColor: p.onBrand,
      ),
      iconTheme: IconThemeData(color: p.ink, size: 22),
      primaryIconTheme: IconThemeData(color: p.onBrand, size: 22),
      iconButtonTheme: IconButtonThemeData(
        style: IconButton.styleFrom(
          foregroundColor: p.ink,
          iconSize: 22,
        ),
      ),
    );
  }

  static ThemeData get light => _build(AppPalette.light, Brightness.light);
  static ThemeData get dark => _build(AppPalette.dark, Brightness.dark);
}

const _themeModeKey = 'theme_mode';

final themeModeProvider = StateNotifierProvider<ThemeModeController, ThemeMode>((ref) {
  return ThemeModeController();
});

class ThemeModeController extends StateNotifier<ThemeMode> {
  ThemeModeController() : super(ThemeMode.system) {
    _load();
  }

  Future<void> _load() async {
    final prefs = await SharedPreferences.getInstance();
    final raw = prefs.getString(_themeModeKey);
    state = switch (raw) {
      'light' => ThemeMode.light,
      'dark' => ThemeMode.dark,
      _ => ThemeMode.system,
    };
  }

  Future<void> setMode(ThemeMode mode) async {
    state = mode;
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(
      _themeModeKey,
      switch (mode) {
        ThemeMode.light => 'light',
        ThemeMode.dark => 'dark',
        ThemeMode.system => 'system',
      },
    );
  }
}
