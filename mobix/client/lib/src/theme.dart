// Building Flutter's ThemeData from the theme Python sends (mobix/theme.py).

import 'package:material_ui/material_ui.dart';

import 'parse.dart';

/// A colour scheme from a seed with plain grey surfaces (no tint of the seed).
ColorScheme neutralScheme(Color seed, Brightness b) {
  final s = ColorScheme.fromSeed(seedColor: seed, brightness: b);
  if (b == Brightness.dark) {
    return s.copyWith(
      surface: const Color(0xFF121212),
      surfaceBright: const Color(0xFF3B3B3B),
      surfaceDim: const Color(0xFF121212),
      surfaceContainerLowest: const Color(0xFF0D0D0D),
      surfaceContainerLow: const Color(0xFF1B1B1B),
      surfaceContainer: const Color(0xFF202020),
      surfaceContainerHigh: const Color(0xFF292929),
      surfaceContainerHighest: const Color(0xFF313131),
      onSurface: const Color(0xFFE7E7E7),
      onSurfaceVariant: const Color(0xFFABABAB),
      outline: const Color(0xFF8D8D8D),
      outlineVariant: const Color(0xFF3B3B3B),
      inverseSurface: const Color(0xFFE7E7E7),
      onInverseSurface: const Color(0xFF1B1B1B),
    );
  }
  return s.copyWith(
    surface: const Color(0xFFFFFFFF),
    surfaceBright: const Color(0xFFFFFFFF),
    surfaceDim: const Color(0xFFDDDDDD),
    surfaceContainerLowest: const Color(0xFFFFFFFF),
    surfaceContainerLow: const Color(0xFFF7F7F7),
    surfaceContainer: const Color(0xFFF2F2F2),
    surfaceContainerHigh: const Color(0xFFEDEDED),
    surfaceContainerHighest: const Color(0xFFE7E7E7),
    onSurface: const Color(0xFF1B1B1B),
    onSurfaceVariant: const Color(0xFF5E5E5E),
    outline: const Color(0xFF7A7A7A),
    outlineVariant: const Color(0xFFD5D5D5),
    inverseSurface: const Color(0xFF303030),
    onInverseSurface: const Color(0xFFF2F2F2),
  );
}

ColorScheme _overrideScheme(Map v, ThemeData t) {
  Color? c(String k) => parseColor(v[k], t);
  return t.colorScheme.copyWith(
    primary: c('primary'),
    onPrimary: c('on_primary'),
    primaryContainer: c('primary_container'),
    onPrimaryContainer: c('on_primary_container'),
    secondary: c('secondary'),
    onSecondary: c('on_secondary'),
    secondaryContainer: c('secondary_container'),
    onSecondaryContainer: c('on_secondary_container'),
    tertiary: c('tertiary'),
    onTertiary: c('on_tertiary'),
    tertiaryContainer: c('tertiary_container'),
    onTertiaryContainer: c('on_tertiary_container'),
    error: c('error'),
    onError: c('on_error'),
    errorContainer: c('error_container'),
    onErrorContainer: c('on_error_container'),
    surface: c('surface'),
    onSurface: c('on_surface'),
    onSurfaceVariant: c('on_surface_variant'),
    outline: c('outline'),
    outlineVariant: c('outline_variant'),
    shadow: c('shadow'),
    scrim: c('scrim'),
    inverseSurface: c('inverse_surface'),
    onInverseSurface: c('on_inverse_surface'),
    inversePrimary: c('inverse_primary'),
    surfaceTint: c('surface_tint'),
    surfaceBright: c('surface_bright'),
    surfaceDim: c('surface_dim'),
    surfaceContainer: c('surface_container'),
    surfaceContainerLow: c('surface_container_low'),
    surfaceContainerLowest: c('surface_container_lowest'),
    surfaceContainerHigh: c('surface_container_high'),
    surfaceContainerHighest: c('surface_container_highest'),
  );
}

TextTheme _textTheme(Map? v, ThemeData t) {
  if (v == null) return t.textTheme;
  TextStyle? s(String k) => parseTextStyle(v[k], t);
  return t.textTheme.copyWith(
    displayLarge: s('display_large'),
    displayMedium: s('display_medium'),
    displaySmall: s('display_small'),
    headlineLarge: s('headline_large'),
    headlineMedium: s('headline_medium'),
    headlineSmall: s('headline_small'),
    titleLarge: s('title_large'),
    titleMedium: s('title_medium'),
    titleSmall: s('title_small'),
    bodyLarge: s('body_large'),
    bodyMedium: s('body_medium'),
    bodySmall: s('body_small'),
    labelLarge: s('label_large'),
    labelMedium: s('label_medium'),
    labelSmall: s('label_small'),
  );
}

WidgetStateProperty<T?>? _wsp<T>(dynamic v, T? Function(dynamic) parse) {
  if (v == null) return null;
  if (v is Map && v.keys.every((k) => _states.containsKey(k) || k == '')) {
    final parsed = {for (final e in v.entries) e.key: parse(e.value)};
    return WidgetStateProperty.resolveWith((states) {
      for (final e in parsed.entries) {
        final st = _states[e.key];
        if (st != null && states.contains(st)) return e.value;
      }
      return parsed[''];
    });
  }
  final p = parse(v);
  return WidgetStatePropertyAll<T?>(p);
}

const _states = {
  'hovered': WidgetState.hovered,
  'focused': WidgetState.focused,
  'pressed': WidgetState.pressed,
  'dragged': WidgetState.dragged,
  'selected': WidgetState.selected,
  'scrolledUnder': WidgetState.scrolledUnder,
  'disabled': WidgetState.disabled,
  'error': WidgetState.error,
};

ButtonStyle? parseButtonStyle(dynamic v, ThemeData t) {
  if (v is! Map) return null;
  return ButtonStyle(
    foregroundColor: _wsp<Color>(v['color'], (x) => parseColor(x, t)),
    backgroundColor: _wsp<Color>(v['bgcolor'], (x) => parseColor(x, t)),
    overlayColor: _wsp<Color>(v['overlay_color'], (x) => parseColor(x, t)),
    shadowColor: _wsp<Color>(v['shadow_color'], (x) => parseColor(x, t)),
    iconColor: _wsp<Color>(v['icon_color'], (x) => parseColor(x, t)),
    elevation: _wsp<double>(v['elevation'], (x) => toD(x)),
    padding: _wsp<EdgeInsetsGeometry>(v['padding'], (x) => parseInsets(x)),
    side: _wsp<BorderSide>(v['side'], (x) => x is Map ? parseSide(x, t) : null),
    shape: _wsp<OutlinedBorder>(v['shape'], (x) => parseShape(x, t)),
    textStyle: _wsp<TextStyle>(v['text_style'], (x) => parseTextStyle(x, t)),
    iconSize: _wsp<double>(v['icon_size'], (x) => toD(x)),
    alignment: parseAlignment(v['alignment']),
    enableFeedback: v['enable_feedback'] is bool ? v['enable_feedback'] : null,
    animationDuration: v['animation_duration'] is num ? Duration(milliseconds: (v['animation_duration'] as num).toInt()) : null,
  );
}

PageTransitionsBuilder _transition(dynamic v, PageTransitionsBuilder fallback) {
  switch (v) {
    case 'fadeUpwards':
      return const FadeUpwardsPageTransitionsBuilder();
    case 'openUpwards':
      return const OpenUpwardsPageTransitionsBuilder();
    case 'zoom':
      return const ZoomPageTransitionsBuilder();
    case 'cupertino':
      return const _SlideFromRight();
    case 'predictive':
      return const PredictiveBackPageTransitionsBuilder();
    case 'fadeForwards':
      return const FadeForwardsPageTransitionsBuilder();
    case 'none':
      return const _NoTransition();
  }
  return fallback;
}

/// iOS-style: the new screen slides in from the right, the old one moves a third to the left.
class _SlideFromRight extends PageTransitionsBuilder {
  const _SlideFromRight();
  @override
  Widget buildTransitions<T>(PageRoute<T> route, BuildContext context, Animation<double> animation,
      Animation<double> secondaryAnimation, Widget child) {
    final inCurve = CurvedAnimation(parent: animation, curve: Curves.linearToEaseOut, reverseCurve: Curves.easeInToLinear);
    final outCurve = CurvedAnimation(parent: secondaryAnimation, curve: Curves.linearToEaseOut, reverseCurve: Curves.easeInToLinear);
    return SlideTransition(
      position: Tween(begin: Offset.zero, end: const Offset(-1 / 3, 0)).animate(outCurve),
      child: SlideTransition(
        position: Tween(begin: const Offset(1, 0), end: Offset.zero).animate(inCurve),
        child: DecoratedBox(
          decoration: const BoxDecoration(boxShadow: [BoxShadow(color: Color(0x22000000), blurRadius: 12)]),
          child: child,
        ),
      ),
    );
  }
}

class _NoTransition extends PageTransitionsBuilder {
  const _NoTransition();
  @override
  Widget buildTransitions<T>(PageRoute<T> route, BuildContext context, Animation<double> animation,
          Animation<double> secondaryAnimation, Widget child) =>
      child;
}

ThemeData buildTheme(dynamic value, Brightness brightness) {
  final v = value is Map ? value : const {};
  final seed = parseColor(v['color_scheme_seed'], null, Colors.blue)!;
  var t = ThemeData(
    colorScheme: neutralScheme(seed, brightness),
    fontFamily: v['font_family']?.toString(),
    brightness: brightness,
    useMaterial3: v['use_material3'] is bool ? v['use_material3'] : true,
  );
  final scheme = v['color_scheme'] is Map ? _overrideScheme(v['color_scheme'], t) : null;
  if (scheme != null) t = t.copyWith(colorScheme: scheme);

  final pt = v['page_transitions'];
  final ab = v['appbar_theme'];
  final card = v['card_theme'];
  final lt = v['list_tile_theme'];
  final fab = v['floating_action_button_theme'];
  final chip = v['chip_theme'];
  final nb = v['navigation_bar_theme'];
  final sb = v['snackbar_theme'];
  final dlg = v['dialog_theme'];
  final div = v['divider_theme'];

  t = t.copyWith(
    textTheme: _textTheme(v['text_theme'], t),
    scaffoldBackgroundColor: parseColor(v['scaffold_bgcolor'], t),
    cardColor: parseColor(v['card_bgcolor'], t),
    canvasColor: parseColor(v['canvas_color'], t),
    dividerColor: parseColor(v['divider_color'], t),
    shadowColor: scheme?.shadow,
    pageTransitionsTheme: pt is Map
        ? PageTransitionsTheme(builders: {
            TargetPlatform.android: _transition(pt['android'], const FadeUpwardsPageTransitionsBuilder()),
            TargetPlatform.iOS: _transition(pt['ios'], const _SlideFromRight()),
            TargetPlatform.linux: _transition(pt['linux'], const ZoomPageTransitionsBuilder()),
            TargetPlatform.macOS: _transition(pt['macos'], const ZoomPageTransitionsBuilder()),
            TargetPlatform.windows: _transition(pt['windows'], const ZoomPageTransitionsBuilder()),
          })
        : null,
    appBarTheme: ab is Map
        ? t.appBarTheme.copyWith(
            backgroundColor: parseColor(ab['bgcolor'], t),
            foregroundColor: parseColor(ab['color'], t),
            shadowColor: parseColor(ab['shadow_color'], t),
            elevation: toD(ab['elevation']),
            scrolledUnderElevation: toD(ab['elevation_on_scroll']),
            centerTitle: ab['center_title'] is bool ? ab['center_title'] : null,
            titleSpacing: toD(ab['title_spacing']),
            toolbarHeight: toD(ab['toolbar_height']),
            titleTextStyle: parseTextStyle(ab['title_text_style'], t),
            toolbarTextStyle: parseTextStyle(ab['toolbar_text_style'], t),
            shape: parseShape(ab['shape'], t),
            actionsPadding: parseInsets(ab['actions_padding']),
          )
        : null,
    cardTheme: card is Map
        ? CardThemeData(
            color: parseColor(card['color'], t),
            shadowColor: parseColor(card['shadow_color'], t),
            elevation: toD(card['elevation']),
            shape: parseShape(card['shape'], t),
            margin: parseInsets(card['margin']),
          )
        : null,
    listTileTheme: lt is Map ? ListTileThemeData(shape: parseShape(lt['shape'], t)) : null,
    floatingActionButtonTheme: fab is Map
        ? FloatingActionButtonThemeData(
            backgroundColor: parseColor(fab['bgcolor'], t),
            foregroundColor: parseColor(fab['foreground_color'], t),
            shape: parseShape(fab['shape'], t),
            elevation: toD(fab['elevation']),
          )
        : null,
    chipTheme: chip is Map ? ChipThemeData(shape: parseShape(chip['shape'], t)) : null,
    navigationBarTheme: nb is Map
        ? NavigationBarThemeData(
            backgroundColor: parseColor(nb['bgcolor'], t),
            indicatorColor: parseColor(nb['indicator_color'], t),
            shadowColor: parseColor(nb['shadow_color'], t),
            elevation: toD(nb['elevation']),
            height: toD(nb['height']),
          )
        : null,
    snackBarTheme: sb is Map
        ? SnackBarThemeData(
            behavior: sb['behavior'] == 'floating' ? SnackBarBehavior.floating : null,
            shape: parseShape(sb['shape'], t),
            backgroundColor: parseColor(sb['bgcolor'], t),
          )
        : null,
    dialogTheme: dlg is Map ? DialogThemeData(shape: parseShape(dlg['shape'], t)) : null,
    dividerTheme: div is Map
        ? DividerThemeData(color: parseColor(div['color'], t), thickness: toD(div['thickness']), space: toD(div['space']))
        : null,
    filledButtonTheme: v['filled_button_theme'] is Map
        ? FilledButtonThemeData(style: parseButtonStyle(v['filled_button_theme']['style'], t))
        : null,
    outlinedButtonTheme: v['outlined_button_theme'] is Map
        ? OutlinedButtonThemeData(style: parseButtonStyle(v['outlined_button_theme']['style'], t))
        : null,
    textButtonTheme: v['text_button_theme'] is Map
        ? TextButtonThemeData(style: parseButtonStyle(v['text_button_theme']['style'], t))
        : null,
    elevatedButtonTheme: v['button_theme'] is Map
        ? ElevatedButtonThemeData(style: parseButtonStyle(v['button_theme']['style'], t))
        : null,
  );
  final idt = v['input_decoration_theme'];
  if (idt is Map) {
    t = t.copyWith(
      inputDecorationTheme: t.inputDecorationTheme.copyWith(
        filled: idt['filled'] is bool ? idt['filled'] : null,
        fillColor: parseColor(idt['fill_color'], t),
        border: _themeInputBorder(idt['border'], t),
        contentPadding: parseInsets(idt['content_padding']),
        isDense: idt['dense'] is bool ? idt['dense'] : null,
        hintStyle: parseTextStyle(idt['hint_style'], t),
        labelStyle: parseTextStyle(idt['label_style'], t),
      ),
    );
  }
  return t;
}

InputBorder? parseInputBorder(dynamic v, ThemeData t) {
  if (v is! Map) return null;
  final side = v['side'] is Map ? parseSide(v['side'], t) : const BorderSide();
  if (v['_'] == 'underline') {
    return UnderlineInputBorder(borderSide: side, borderRadius: parseRadius(v['border_radius'], const BorderRadius.only(topLeft: Radius.circular(4), topRight: Radius.circular(4)))!);
  }
  return OutlineInputBorder(
      borderSide: side,
      borderRadius: parseRadius(v['border_radius'], const BorderRadius.all(Radius.circular(4)))!,
      gapPadding: toD(v['gap_padding'], 4)!);
}

/// The theme's field border: its shape at rest, the accent when focused, red on errors.
InputBorder? _themeInputBorder(dynamic v, ThemeData t) {
  final shape = parseInputBorder(v, t);
  if (shape == null) return null;
  final rest = v is Map && v['side'] is Map ? parseSide(v['side'], t) : null;
  final cs = t.colorScheme;
  final outline = shape is OutlineInputBorder;
  return WidgetStateInputBorder.resolveWith((states) {
    BorderSide side;
    if (states.contains(WidgetState.disabled)) {
      side = BorderSide(color: cs.onSurface.withValues(alpha: outline ? 0.12 : 0.38));
    } else if (states.contains(WidgetState.error)) {
      side = states.contains(WidgetState.focused) ? BorderSide(color: cs.error, width: 2.0) : BorderSide(color: cs.error);
    } else if (states.contains(WidgetState.focused)) {
      side = BorderSide(color: cs.primary, width: 2.0);
    } else if (states.contains(WidgetState.hovered)) {
      side = BorderSide(color: cs.onSurface);
    } else {
      side = rest ?? BorderSide(color: outline ? cs.outline : cs.onSurfaceVariant);
    }
    return shape.copyWith(borderSide: side);
  });
}
