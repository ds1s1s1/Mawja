/// Dark theme with the bundled IBM Plex Sans Arabic and JetBrains Mono fonts.
library;

import 'package:material_ui/material_ui.dart';

class MawjaColors {
  static const Color canvas = Color(0xFF070B12);
  static const Color surface = Color(0xFF0D1320);
  static const Color well = Color(0xFF121A2B);
  static const Color hairline = Color(0x18FFFFFF);

  static const Color primary = Color(0xFF38BDF8); // LTE Sky
  static const Color accentBlue = Color(0xFF2563EB);
  static const Color endc = Color(0xFF10B981); // 5G EN-DC Emerald
  static const Color nr = Color(0xFF22D3EE); // 5G NR Cyan
  static const Color warn = Color(0xFFF59E0B);
  static const Color danger = Color(0xFFF43F5E);
  static const Color textPrimary = Color(0xFFF1F5F9);
  static const Color textMuted = Color(0xFF94A3B8);
}

class MawjaTypography {
  static const TextStyle mono = TextStyle(
    fontFamily: 'JetBrainsMono',
    fontFeatures: [FontFeature.tabularFigures()],
  );
}

ThemeData buildMawjaTheme({bool outdoorHighContrast = false}) {
  final bg = outdoorHighContrast ? Colors.black : MawjaColors.canvas;
  final cardBg = outdoorHighContrast ? const Color(0xFF0A0F18) : MawjaColors.surface;
  final borderColor = outdoorHighContrast ? const Color(0x55FFFFFF) : MawjaColors.hairline;

  final base = ThemeData.dark(useMaterial3: true);
  return base.copyWith(
    scaffoldBackgroundColor: bg,
    textTheme: base.textTheme.apply(
      fontFamily: 'IBMPlexSansArabic',
      bodyColor: MawjaColors.textPrimary,
      displayColor: MawjaColors.textPrimary,
    ),
    colorScheme: const ColorScheme.dark(
      surface: MawjaColors.surface,
      primary: MawjaColors.primary,
      secondary: MawjaColors.endc,
      // Selected tab and segments.
      secondaryContainer: Color(0xFF1D3F8F),
      onSecondaryContainer: MawjaColors.textPrimary,
      outline: Color(0x40FFFFFF),
      outlineVariant: MawjaColors.hairline,
      error: MawjaColors.danger,
      onSurface: MawjaColors.textPrimary,
    ),
    cardTheme: CardThemeData(
      color: cardBg,
      elevation: 0,
      margin: EdgeInsets.zero,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(16),
        side: BorderSide(color: borderColor, width: 1),
      ),
    ),
    elevatedButtonTheme: ElevatedButtonThemeData(
      style: ElevatedButton.styleFrom(
        minimumSize: const Size(48, 48),
        backgroundColor: MawjaColors.accentBlue,
        foregroundColor: Colors.white,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
      ),
    ),
    outlinedButtonTheme: OutlinedButtonThemeData(
      style: OutlinedButton.styleFrom(
        minimumSize: const Size(48, 48),
        foregroundColor: MawjaColors.textPrimary,
        side: BorderSide(color: borderColor),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
      ),
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: MawjaColors.well,
      contentPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 14),
      border: OutlineInputBorder(
        borderRadius: BorderRadius.circular(12),
        borderSide: BorderSide(color: borderColor),
      ),
      enabledBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(12),
        borderSide: BorderSide(color: borderColor),
      ),
      focusedBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(12),
        borderSide: const BorderSide(color: MawjaColors.primary, width: 1.5),
      ),
    ),
  );
}
